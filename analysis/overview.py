"""Diagnostic montage: several defect maps of one session, gridded, for reading
defect positions off the image.

    python -m analysis.overview data/S3_hole_test_back --roi 200,245,200,300 \
        --frames 0,1800 --grid 5 --maps "rate:t0=800,t1=1400" "tsr:order=3,coef=2"

Time windows in the map specs are stack indices, so pass --frames 0,<end> to use
frame numbers directly.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from scipy import ndimage

from analysis import maps as M
from analysis.session import open_session
from analysis.score_defect_map import parse_roi

DEFAULT_MAPS = [
    "mean:t0=600,t1=780",
    "rate:t0=800,t1=1400",
    "tsr:order=2,coef=1",
    "tsr:order=2,coef=2",
    "pct:comp=1",
    "ppt:freq=0.05,part=phase",
]


def dog(defect_map: np.ndarray, small: float = 2.0, large: float = 10.0) -> np.ndarray:
    """Difference of Gaussians: blob-enhancing band-pass at the defect scale."""
    fine = ndimage.gaussian_filter(defect_map, small, mode="nearest")
    coarse = ndimage.gaussian_filter(defect_map, large, mode="nearest")
    return fine - coarse


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("session")
    p.add_argument("--key", default="calibrated")
    p.add_argument("--roi", default="190,300,150,320")
    p.add_argument("--frames", default="0,1800")
    p.add_argument("--maps", nargs="+", default=DEFAULT_MAPS)
    p.add_argument("--dog", type=float, nargs=2, default=[2.0, 10.0], metavar=("SMALL", "LARGE"))
    p.add_argument("--smooth", type=float, default=1.0, help="gaussian smoothing before the band-pass")
    p.add_argument("--grid", type=int, default=10, help="gridline spacing in pixels")
    p.add_argument("--clip", type=float, default=4.0, help="display clip in sigmas")
    p.add_argument("--cols", type=int, default=3)
    p.add_argument("--raw-display", action="store_true", help="show maps without band-pass")
    p.add_argument("--out", default="")
    args = p.parse_args()

    roi = parse_roi(args.roi)
    start, stop = (int(x) for x in args.frames.split(","))
    session, stack = open_session(args.session, key=args.key, roi=roi, frames=(start, stop))
    print(f"{session.dir.name} stack={stack.shape} dt={session.dt*1000:.2f} ms roi={roi}")

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = int(np.ceil(len(args.maps) / args.cols))
    fig, axes = plt.subplots(rows, args.cols, figsize=(7.5 * args.cols, 6.0 * rows), squeeze=False)
    for index, spec in enumerate(args.maps):
        ax = axes[index // args.cols][index % args.cols]
        defect_map = M.build(spec, stack, dt=session.dt)
        shown = defect_map if args.raw_display else dog(ndimage.gaussian_filter(defect_map, args.smooth), *args.dog)
        shown = shown - np.median(shown)
        sigma = 1.4826 * np.median(np.abs(shown)) or 1.0
        ax.imshow(shown, cmap="coolwarm", vmin=-args.clip * sigma, vmax=args.clip * sigma)
        ax.set_title(f"{spec}{' (DoG)' if not args.raw_display else ''} sigma={sigma:.3g}", fontsize=9)
        ax.set_xticks(np.arange(0, roi[3] - roi[2] + 1, args.grid))
        ax.set_yticks(np.arange(0, roi[1] - roi[0] + 1, args.grid))
        ax.set_xticklabels([str(roi[2] + int(t)) for t in ax.get_xticks()], fontsize=6)
        ax.set_yticklabels([str(roi[0] + int(t)) for t in ax.get_yticks()], fontsize=6)
        ax.grid(color="white", alpha=0.3, lw=0.5)
        ax.tick_params(length=2)
    for index in range(len(args.maps), rows * args.cols):
        axes[index // args.cols][index % args.cols].axis("off")
    out = Path(args.out) if args.out else Path("data/figures") / f"{session.dir.name}_overview_{roi[0]}_{roi[2]}_{roi[1]}_{roi[3]}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=120, bbox_inches="tight")
    print(f"figure: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
