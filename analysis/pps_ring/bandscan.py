"""Scan a session in band coordinates: per cooling-time bin, the control's SNR and a
location-free search for compact blobs along the hole-row band.

    .venv/bin/python -m analysis.pps_ring.bandscan c03_cont240 [more sessions] \
        [--bins 1,4,16,64,256,1000] [--out data/figures/pps_ringscan.jsonl] [--npz DIR]

Images scored per bin (frames averaged inside the bin, time measured from lamp-off):
  dT    mean(bin) - mean(pre-heat frames): the plain temperature rise in DN.
  norm  dT / dT(first second after lamp-off): divides out the per-pixel
        absorptivity x emissivity texture, which is the clutter that limits dT maps
        once hundreds of frames are averaged.
Each is unwrapped onto the band (analysis.band), background-removed along and across
the band, disc-filtered at the hole radius and divided by the noise of its own band
rows. The control is the large hole (band d 38..50, cols 180..194); the row search
covers band rows d 6..20, i.e. 2..6.4 mm below the inner edge.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from analysis import band as B
from analysis.session import load_stack

DATA = Path(__file__).resolve().parents[2] / "data"
ROI = (170, 290, 150, 320)
CTRL_D, CTRL_C = (38, 50), (180, 194)
ROW_D = (6, 20)


def load(name: str):
    d = (DATA / name).resolve()
    stack = load_stack(d, "calibrated", roi=ROI)
    frames = pd.read_csv(d / "frames.csv")
    nums = sorted(int(p.stem) for p in (d / "calibrated").iterdir())
    frames = frames.set_index("frame").loc[nums].reset_index()
    return stack, frames


def heat_window(frames) -> tuple[int, int, float]:
    """(first lamp row, last lamp row, lamp-off time)."""
    lamp = frames.lamp_on.to_numpy()
    on = np.where(lamp == 1)[0]
    t = frames.time_s.to_numpy()
    return int(on.min()), int(on.max()), float(t[on.max() + 1])


def control(S: np.ndarray, band: B.Band) -> dict:
    di = (band.ds >= CTRL_D[0]) & (band.ds <= CTRL_D[1])
    ci = (band.cols >= CTRL_C[0]) & (band.cols <= CTRL_C[1])
    sub = S[np.ix_(di, ci)]
    if not np.isfinite(sub).any():
        return {"d": None, "col": None, "snr": float("nan")}
    k = int(np.nanargmax(np.abs(sub)))
    i, j = np.unravel_index(k, sub.shape)
    return {"d": int(band.ds[di][i]), "col": int(band.cols[ci][j]), "snr": float(sub[i, j])}


def first_stretch(frames) -> tuple[int, int, float]:
    """(first row, last row, lamp-on time) of the first continuous lamp-on stretch."""
    lamp = frames.lamp_on.to_numpy()
    on = np.where(lamp == 1)[0]
    first = int(on.min())
    off = np.where(lamp[first:] == 0)[0]
    last = first + (int(off[0]) - 1 if off.size else len(lamp) - first - 1)
    return first, last, float(frames.time_s.to_numpy()[first])


def scan(name: str, bins: list[float], npz_dir: Path | None = None, variants=("dT", "norm"),
         heat_bins: list[float] | None = None):
    stack, frames = load(name)
    first, last, t_off = heat_window(frames)
    t = frames.time_s.to_numpy()
    pre = stack[:first].mean(0)
    early = stack[last + 1:last + 31].mean(0) - pre
    origin = (ROI[0], ROI[2])
    band = B.fit_edge(early + pre, origin)
    band = B.fit_tapes(early, band, origin)
    valid = B.valid_mask(early, band, origin)
    rows = np.arange(len(t))
    out, fields = [], {}
    for var in variants:
        for a, b in zip(bins[:-1], bins[1:]):
            sel = (t - t_off >= a) & (t - t_off < b) & (rows > last)
            if sel.sum() == 0:
                continue
            img = stack[sel].mean(0) - pre
            if var == "norm":
                img = img / early
            _F, S = B.snr_field(img, band, origin, valid=valid)
            S = np.where(valid, S, np.nan)
            fields[f"{var}_{a:g}_{b:g}"] = S
            rec = {
                "session": name, "variant": var, "t0": a, "t1": b, "n": int(sel.sum()),
                "pre_frames": first, "edge_186": round(float(band.edge(186)), 2),
                "dT_median": round(float(np.median(stack[sel].mean(0) - pre)), 1),
                "control": control(S, band),
                "hot": B.row_search(S, band, ROW_D, sign=1, top=6),
                "cold": B.row_search(S, band, ROW_D, sign=-1, top=6),
            }
            out.append(rec)
    # step heating: windows measured from lamp-on, inside the first continuous on-stretch
    h_first, h_last, t_on = first_stretch(frames)
    in_heat = (rows >= h_first) & (rows <= h_last)
    surface = stack[in_heat & (t - t_on >= 0.8) & (t - t_on < 2.0)].mean(0) - pre
    for var, (a, b) in [(v, ab) for v in ("heat", "hnorm")
                        for ab in zip((heat_bins or [])[:-1], (heat_bins or [])[1:])]:
        sel = (t - t_on >= a) & (t - t_on < b) & in_heat
        if sel.sum() == 0:
            continue
        img = stack[sel].mean(0) - pre
        if var == "hnorm":   # divide out the absorptivity x emissivity texture
            img = img / surface
        _F, S = B.snr_field(img, band, origin, valid=valid)
        S = np.where(valid, S, np.nan)
        fields[f"{var}_{a:g}_{b:g}"] = S
        out.append({
            "session": name, "variant": var, "t0": a, "t1": b, "n": int(sel.sum()),
            "pre_frames": first, "edge_186": round(float(band.edge(186)), 2),
            "dT_median": round(float(np.median(img)), 1),
            "control": control(S, band),
            "hot": B.row_search(S, band, ROW_D, sign=1, top=6),
            "cold": B.row_search(S, band, ROW_D, sign=-1, top=6),
        })
    if npz_dir:
        npz_dir.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(npz_dir / f"{name}_bandS.npz", band=np.array(band.coef), valid=valid,
                            **fields)
    print(f"{name}: edge(186)={band.edge(186):.2f}, tape_l c={band.tape_l[0]:+.3f}*d{band.tape_l[1]:+.1f}, tape_r c={band.tape_r[0]:+.3f}*d{band.tape_r[1]:+.1f}")
    return out, band


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sessions", nargs="+")
    ap.add_argument("--bins", default="1,4,16,64,256,1000")
    ap.add_argument("--heat-bins", default="", help="step-heating windows from lamp-on, e.g. 4,16,64,240")
    ap.add_argument("--variants", default="dT,norm")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--npz", type=Path)
    args = ap.parse_args(argv)
    bins = [float(x) for x in args.bins.split(",")]
    sink = args.out.open("a") if args.out else None
    for name in args.sessions:
        hb = [float(x) for x in args.heat_bins.split(",")] if args.heat_bins else None
        recs, _band = scan(name, bins, args.npz, tuple(v for v in args.variants.split(",") if v), hb)
        for r in recs:
            fmt = lambda L: " ".join(f"{f['col']}@{f['d']:.0f}:{f['snr']:+.1f}" for f in L)  # noqa: E731
            c = r["control"]
            print(f"{name:14} {r['variant']:4} {r['t0']:6g}-{r['t1']:<6g} n={r['n']:5d} ctrl {c['snr']:+6.1f}"
                  f" | hot {fmt(r['hot'])} | cold {fmt(r['cold'])}")
            if sink:
                sink.write(json.dumps(r) + "\n")
    if sink:
        sink.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
