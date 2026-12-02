"""Score a defect map: per-hole SNR at pinned coordinates, pass/fail exit code.

    python -m analysis.score_defect_map data/S3_hole_test_back \
        --map tsr:order=2,coef=2 --roi 200,300,150,300 --frames 250,1500

Exits 0 only when every defect in --coords reaches --min-snr (default 3).
`--maps a,b,c` scores several specs on the same stack; `--sweep` uses the
standard grid. Prints one table per map.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from analysis import maps as M
from analysis import score as S
from analysis.session import open_session

SWEEP = [
    "contrast:t0=100,t1=400",
    "rate:t0=800,t1=1400",
    "logslope:t0=800,t1=1400",
    "tsr:order=2,coef=1",
    "tsr:order=2,coef=2",
    "tsr:order=4,coef=3",
    "ppt:freq=0.02,part=phase",
    "ppt:freq=0.05,part=phase",
    "ppt:freq=0.1,part=phase",
    "ppt:freq=0.05,part=amp",
    "pct:comp=1",
    "pct:comp=2",
    "hos:stat=skew",
    "hos:stat=m5",
    "dmd:mode=1",
]


def parse_roi(text: str) -> tuple[int, int, int, int]:
    a, b, c, d = (int(x) for x in text.split(","))
    return a, b, c, d


def parse_ring(text: str) -> tuple[float, float]:
    a, b = (float(x) for x in text.split(","))
    return a, b


def plot_map(defect_map: np.ndarray, results: list[dict], title: str, out: Path, roi: tuple[int, int, int, int]):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    normalized = defect_map - np.median(defect_map)
    scale = 1.4826 * np.median(np.abs(normalized)) or 1.0
    fig, ax = plt.subplots(figsize=(1.5 * (roi[3] - roi[2]) / 10, 1.5 * (roi[1] - roi[0]) / 10))
    ax.imshow(np.clip(normalized / scale, -4, 4), cmap="coolwarm", vmin=-4, vmax=4)
    for item in results:
        row, col = item["row"] - roi[0], item["col"] - roi[2]
        ax.add_patch(
            plt.Circle((col, row), 8, fill=False, color="lime" if item["pass"] else "red", lw=1.5)
        )
        ax.annotate(f'{item["id"]} {item["snr"]:.1f}', (col, row - 10), color="white", fontsize=7, ha="center")
    ax.set_title(title, fontsize=9)
    ax.set_xlabel(f"col {roi[2]}..{roi[3]}")
    ax.set_ylabel(f"row {roi[0]}..{roi[1]}")
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=130, bbox_inches="tight")
    plt.close(fig)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("session", help="session folder, e.g. data/S3_hole_test_back")
    p.add_argument("--map", dest="map_specs", action="append", default=[], help="map spec, repeatable")
    p.add_argument("--sweep", action="store_true", help=f"score the standard grid {SWEEP}")
    p.add_argument("--key", default="calibrated", choices=["raw", "calibrated", "temperature"])
    p.add_argument("--roi", default="200,300,150,300", help="row0,row1,col0,col1 of the full frame")
    p.add_argument("--frames", default="250,1500", help="frame window [start,stop) of the stack")
    p.add_argument("--coords", default="analysis/hole_coords.json")
    p.add_argument("--ring", default="8,16", help="background annulus radii in pixels")
    p.add_argument("--min-snr", type=float, default=3.0)
    p.add_argument("--search", type=int, default=12, help="peak search radius around the nominal position")
    p.add_argument("--min-area", type=int, default=8, help="minimum blob area at 2 sigma, pixels")
    p.add_argument("--out", default="", help="PNG for the first map")
    p.add_argument("--all-sessions", action="store_true", help="print one row per defect (debug)")
    args = p.parse_args()

    roi = parse_roi(args.roi)
    ring = parse_ring(args.ring)
    start, stop = (int(x) for x in args.frames.split(","))
    defects = S.load_coords(args.coords)
    exclusions = S.load_exclusions(args.coords)
    specs = list(args.map_specs) + (SWEEP if args.sweep else [])
    if not specs:
        p.error("give --map, --sweep, or both")

    session, stack = open_session(args.session, key=args.key, roi=roi, frames=(start, stop))
    print(f"{session.dir.name} key={args.key} stack={stack.shape} dt={session.dt*1000:.2f} ms")
    print(f"coords={args.coords} defects={[d.id for d in defects]} roi={roi} frames={(start, stop)}")

    all_pass = True
    for spec in specs:
        defect_map = M.build(spec, stack, dt=session.dt)
        results = S.score_map(
            defect_map,
            defects,
            ring=ring,
            min_snr=args.min_snr,
            exclusions=exclusions,
            offset=(roi[0], roi[2]),
            min_area=args.min_area,
            search=args.search,
        )
        passed = sum(r["pass"] for r in results)
        print(f"\n== {spec}: {passed}/{len(results)} pass at |SNR| >= {args.min_snr}, blob area >= {args.min_area}")
        for item in results:
            print(
                f'  {item["id"]:<5} nominal=({item["row"]},{item["col"]}) peak=({item["peak_row"]},{item["peak_col"]}) '
                f'offset={item["offset"]:4.1f} SNR={item["snr"]:+6.2f} area={item["area"]:<4} '
                f'contrast={item["contrast"]:+9.3g} matched={item["matched"]:+5.2f} '
                f'{"PASS" if item["pass"] else "fail"}'
            )
        if all(r["pass"] for r in results):
            print(f"ALL {len(results)} DEFECTS PASS on map {spec} in {session.dir.name}")
        all_pass = all_pass or all(r["pass"] for r in results)
        if spec == specs[0]:
            out = Path(args.out) if args.out else Path("data/figures") / f"{session.dir.name}_{spec.replace(':', '_').replace(',', '-').replace('=', '')}.png"
            plot_map(defect_map, results, f"{session.dir.name} {spec}", out, roi)
            print(f"figure: {out}")
    return 0 if all_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
