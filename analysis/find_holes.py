"""Find candidate defect blobs in a map, for pinning hole coordinates.

Band-passes the map (map minus median filter) to remove the ring's curvature and
the lamp's illumination gradient, then lists local extrema with their separation.
Coordinates are printed in full-frame space so they can be pasted into
analysis/hole_coords.json.

    python -m analysis.find_holes data/S3_hole_test_back --map tsr:order=2,coef=2 \
        --roi 190,320,140,340 --polarity both --top 30
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from scipy import ndimage

from analysis import maps as M
from analysis.session import open_session
from analysis.score_defect_map import parse_roi


def bandpass(defect_map: np.ndarray, size: int = 15) -> np.ndarray:
    return defect_map - ndimage.median_filter(defect_map, size=size, mode="nearest")


def candidates(band: np.ndarray, polarity: str, min_distance: int, top: int) -> list[dict]:
    footprint = np.ones((2 * min_distance + 1, 2 * min_distance + 1), dtype=bool)
    found: list[dict] = []
    for sign, name in ((1, "bright"), (-1, "dark")):
        if polarity not in ("both", name):
            continue
        surface = sign * band
        local_max = ndimage.maximum_filter(surface, footprint=footprint, mode="nearest")
        hits = np.argwhere((surface == local_max) & (surface > 2.5 * (1.4826 * np.median(np.abs(band)))))
        values = surface[hits[:, 0], hits[:, 1]]
        order = np.argsort(-values)
        for index in order[:top]:
            row, col = hits[index]
            found.append({"polarity": name, "row": int(row), "col": int(col), "strength": float(values[index])})
    return found


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("session")
    p.add_argument("--map", default="tsr:order=2,coef=2")
    p.add_argument("--key", default="calibrated")
    p.add_argument("--roi", default="190,320,140,340")
    p.add_argument("--frames", default="250,1500")
    p.add_argument("--band", type=int, default=15, help="median-filter size for the band-pass")
    p.add_argument("--min-distance", type=int, default=7)
    p.add_argument("--polarity", default="both", choices=["bright", "dark", "both"])
    p.add_argument("--top", type=int, default=25)
    p.add_argument("--out", default="", help="PNG (default data/figures/<session>_find_<map>.png)")
    args = p.parse_args()

    roi = parse_roi(args.roi)
    start, stop = (int(x) for x in args.frames.split(","))
    session, stack = open_session(args.session, key=args.key, roi=roi, frames=(start, stop))
    defect_map = M.build(args.map, stack, dt=session.dt)
    band = bandpass(defect_map, args.band)
    found = candidates(band, args.polarity, args.min_distance, args.top)

    print(f"{session.dir.name} map={args.map} roi={roi} band={args.band}")
    print(f"{len(found)} candidates (row/col are full-frame pixels):")
    for item in found:
        print(f'  {item["polarity"]:<7} row={roi[0] + item["row"]:<4} col={roi[2] + item["col"]:<4} strength={item["strength"]:+.3f}')

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    scale = 1.4826 * np.median(np.abs(band)) or 1.0
    fig, axes = plt.subplots(1, 2, figsize=(14, 7))
    axes[0].imshow(defect_map, cmap="viridis")
    axes[0].set_title(f"{args.map} (raw)")
    axes[1].imshow(np.clip(band / scale, -5, 5), cmap="coolwarm", vmin=-5, vmax=5)
    axes[1].set_title(f"band-passed, sigma={scale:.3g} (markers = candidates)")
    for index, item in enumerate(found[: args.top]):
        color = "lime" if item["polarity"] == "bright" else "red"
        axes[1].add_patch(plt.Circle((item["col"], item["row"]), 6, fill=False, color=color, lw=1.2))
        axes[1].annotate(str(index), (item["col"] + 6, item["row"] - 6), color=color, fontsize=7)
    for ax in axes:
        ax.set_xlabel(f"col {roi[2]}..{roi[3]}")
        ax.set_ylabel(f"row {roi[0]}..{roi[1]}")
    out = Path(args.out) if args.out else Path("data/figures") / (
        f'{session.dir.name}_find_{args.map.replace(":", "_").replace(",", "-").replace("=", "")}.png'
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=120, bbox_inches="tight")
    print(f"figure: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
