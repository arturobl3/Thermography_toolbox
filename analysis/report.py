"""One scored record per session: defect maps and peak SNR at the pinned holes.

    .venv/bin/python -m analysis.report <session> [<session> ...]
        [--coords FILE] [--align-to SESSION] [--rot N] [--shift DY DX]
        [--roi r0,r1,c0,c1] [--max-frames N] [--maps spec;spec;...] [--out FILE]

Two windows are scored per session, because a long recording is sampled fast where it
matters and slowly afterwards (--fast/--every):
  fast  the camera-rate (30 fps) rows after the lamps went off: the shallow band.
        PPT there reaches f = 0.2..0.01 Hz, modulation depth sqrt(2*alpha/2*pi*f) =
        0.4..1.8 mm with alpha(PPS) = 0.1 mm^2/s.
  tail  the decimated rows: the deep band. At 3 fps over the ~300 s cooling it carries
        f down to 1/300 = 0.003 Hz, i.e. PPT depths to ~3 mm, and it lets the
        time-domain maps (PCT, TSR) see the full 250 s a 5 mm defect needs.

Without decimation (--every 1) the tail is the last --max-frames rows of the cooling,
still at 30 fps. Frequencies above 0.42/dt are dropped: a map sampled every 3.3 s
cannot answer to 0.1 Hz.

Alignment: --align-to scores the session after aligning it to another session
(analysis.align); --rot N and --shift DY DX rotate and shift the defect maps onto the
frame the coordinates were pinned in.

Output: one JSON object per line on stdout (session header, then one per map and hole),
appended to --out when given.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

from analysis import maps as M
from analysis import score as S
from analysis.align import align_to_reference
from analysis.session import open_session

DATA_ROOT = Path(__file__).resolve().parent.parent / "data"
MAX_WINDOW = 600  # rows per scored window: keeps the PPT/PCT arrays in RAM
FREQS = (0.005, 0.01, 0.02, 0.05, 0.1, 0.2)
BASE_MAPS = ("pct:comp=1", "tsr:order=2,coef=2", "contrast:t0=100,t1=400")


def freqs_for(dt: float) -> list[float]:
    """Modulation frequencies the window can carry: below 0.42 of its Nyquist."""
    nyquist = 0.5 / dt
    return [f for f in FREQS if f < 0.42 * nyquist]


def window_specs(dt: float, max_maps: int, n_frames: int) -> list[str]:
    """Map specs for one window.

    A phase at f is only meaningful over at least ~1.2 periods, so the short fast
    window gets the high frequencies. The amplitude at sub-period f is still a usable
    cooling-rate map, which is why amp keeps the low ones: on c01_cont20 the large hole
    reached SNR +3.4 with a 121 px blob 1 px off nominal on `ppt:part=amp,freq=0.01`
    scored on 10 s of cooling.
    """
    span = n_frames * dt
    usable = freqs_for(dt)
    phase = [f for f in usable if f >= 1.2 / span]
    amp = [f for f in usable if f >= 0.08 / span]
    specs = [f"ppt:part=phase,freq={f:g}" for f in phase[:max_maps]]
    specs += [f"ppt:part=amp,freq={f:g}" for f in amp[:2]]
    return specs + list(BASE_MAPS)


def sampling(frames, fast_frames: int) -> tuple[float, float, int]:
    """(dt_fast, dt_slow, first row sampled slowly).

    A session recorded without --every has dt_fast == dt_slow == 1/30.
    """
    t = frames.time_s.to_numpy(dtype=float)
    d = np.diff(t)
    if d.size == 0:
        return 1.0 / 30.0, 1.0 / 30.0, len(t)
    dt_fast = float(np.median(d[: min(d.size, 60)]))
    first_slow = int(np.searchsorted(frames.frame.to_numpy(), fast_frames, side="left"))
    late = d[min(first_slow, d.size - 1):]
    dt_slow = float(np.median(late)) if late.size and float(np.median(late)) > 2 * dt_fast else dt_fast
    return dt_fast, dt_slow, first_slow


def windows(frames, fast_frames: int, max_frames: int, forced: str = "") -> dict[str, tuple[int, int]]:
    """{name: (first row, one past last row)} of the saved stack. `forced` = "LO,HI"
    scores exactly those rows: a square-wave run needs the 30 fps rows, which are all
    inside the modulation span, so the post-heating rule below would skip them."""
    dt_fast, dt_slow, first_slow = sampling(frames, fast_frames)
    n = len(frames)
    if forced:
        lo, hi = (int(x) for x in forced.split(","))
        return {"mod": (max(0, lo), min(hi, n))}
    lamp = frames.loc[frames.lamp_on == 1, "frame"] if "lamp_on" in frames else None
    last_lamp = int(lamp.max()) if lamp is not None and len(lamp) else -1
    start = int(np.searchsorted(frames.frame.to_numpy(), last_lamp + 1, side="left")) if last_lamp >= 0 else 0
    fast_rows = (start, min(n if dt_slow == dt_fast else first_slow, start + max_frames))
    # The tail is the deepest cooling, so keep its last rows; it must not reach back
    # into the fast-sampled rows, whose frame period is 10x shorter.
    tail_start = max(first_slow, n - max_frames) if dt_slow != dt_fast else max(0, n - max_frames)
    tail_rows = (tail_start, n)
    out = {}
    if fast_rows[1] - fast_rows[0] >= 60:
        out["fast"] = fast_rows
    if tail_rows[1] - tail_rows[0] >= 60:
        out["tail"] = tail_rows
    if not out:
        out["all"] = (max(0, n - max_frames), n)
    return out


def emit(record: dict, sink) -> None:
    line = json.dumps(record)
    print(line)
    if sink:
        sink.write(line + "\n")
        sink.flush()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sessions", nargs="+")
    ap.add_argument("--coords", default=str(Path(__file__).with_name("hole_coords.json")))
    ap.add_argument("--align-to", default="", help="align to this session before scoring")
    ap.add_argument("--rot", type=int, default=0, choices=(0, 1, 2, 3), help="N x 90 deg onto the pinned frame")
    ap.add_argument("--shift", type=int, nargs=2, metavar=("DY", "DX"), default=(0, 0))
    ap.add_argument("--roi", default="0,512,0,640", help="r0,r1,c0,c1; keep the default to score whole frames")
    ap.add_argument("--max-frames", type=int, default=MAX_WINDOW)
    ap.add_argument("--min-band", type=float, default=2.5,
                    help="|SNR| the band-passed map needs for a pass to count as compact")
    ap.add_argument("--window", default="",
                    help='score these saved rows only, "LO,HI" (the modulated 30 fps rows'
                         " of a square-wave run are inside the heating span)")
    ap.add_argument("--max-maps", type=int, default=3, help="PPT phase frequencies per window")
    ap.add_argument("--maps", default="",
                    help="map specs separated by ';' (';' inside a spec is not possible:"
                         " specs use commas for their own options); replaces the default set")
    ap.add_argument("--out", type=Path, help="append JSON lines here as well")
    args = ap.parse_args(argv)

    r0, r1, c0, c1 = (int(x) for x in args.roi.split(","))
    defects = S.load_coords(args.coords)
    exclusions = S.load_exclusions(args.coords)
    manual = [s for s in args.maps.split(";") if s]
    sink = args.out.open("a") if args.out else None

    for name in args.sessions:
        session, stack = open_session(DATA_ROOT / name, key="calibrated", roi=(r0, r1, c0, c1))
        meta = session.meta
        fast_frames = int(meta.get("fast_frames", 0) or 0)
        dt_fast, dt_slow, first_slow = sampling(session.frames, fast_frames)
        lamp = session.frames.loc[session.frames.lamp_on == 1, "frame"]
        dn = float(stack[: min(150, len(stack))].mean())
        shift = (int(args.shift[0]), int(args.shift[1]))
        confidence = None
        if args.align_to:
            dy, dx, confidence = align_to_reference(
                str(DATA_ROOT / name), str(DATA_ROOT / args.align_to),
                roi=(165, 275, 140, 290), rot=args.rot,
            )
            shift = (dy, dx)

        emit({
            "session": name,
            "kind": "session",
            "illum": meta.get("illum", "continuous" if int(meta.get("heating_duration_sec", 0) or 0) else "none"),
            "heating_duration_sec": meta.get("heating_duration_sec"),
            "fast_frames": meta.get("fast_frames"),
            "every_n": meta.get("every_n"),
            "n_saved": session.n_frames,
            "dt_fast": round(dt_fast, 5),
            "dt_slow": round(dt_slow, 5),
            "lamp_on_rows": int(session.frames.lamp_on.sum()) if "lamp_on" in session.frames else 0,
            "first_lamp_frame": int(lamp.min()) if len(lamp) else None,
            "last_lamp_frame": int(lamp.max()) if len(lamp) else None,
            "dn_baseline": round(dn, 1),
            "measured_fps": meta.get("measured_fps"),
            "rot": args.rot,
            "shift": list(shift),
            "align_confidence": None if confidence is None else round(confidence, 2),
        }, sink)

        for wname, (lo, hi) in windows(session.frames, fast_frames, args.max_frames,
                                       args.window).items():
            dt = dt_fast if hi <= first_slow else dt_slow
            specs = manual or window_specs(dt, args.max_maps, hi - lo)
            window = stack[lo:hi]
            for spec in specs:
                defect_map = M.build(spec, window, dt=dt)
                if args.rot:
                    defect_map = np.rot90(defect_map, args.rot)
                if shift != (0, 0):
                    defect_map = np.roll(defect_map, shift, axis=(0, 1))
                results = S.score_map(
                    defect_map, defects, ring=(8, 16), min_snr=3.0, exclusions=exclusions,
                    offset=(r0, c0), min_area=8, search=12, min_band=args.min_band,
                )
                for item in results:
                    emit({
                        "session": name,
                        "kind": "score",
                        "window": wname,
                        "rows": f"{lo}..{hi - 1}",
                        "n_frames": hi - lo,
                        "dt": round(dt, 5),
                        "fs": round(1.0 / dt, 3),
                        "map": spec,
                        "hole": item["id"],
                        "nominal": [item["row"], item["col"]],
                        "peak": [item["peak_row"], item["peak_col"]],
                        "offset": round(float(item["offset"]), 1),
                        "snr": round(float(item["snr"]), 2),
                        "area": int(item["area"]),
                        "contrast": float(item["contrast"]),
                        "matched": round(float(item["matched"]), 2),
                        "band_snr": round(float(item["band_snr"]), 2),
                        "pass": bool(item["pass"]),
                        "pass_compact": bool(item["pass_compact"]),
                    }, sink)
    if sink:
        sink.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
