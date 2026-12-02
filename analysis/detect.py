"""Locate a row of N equal-sized holes by matched filtering.

Holes are discs of ~6 px radius (the large reference hole spans ~12 px) and the
row is a straight, equally spaced line, so the detector:

1. turns a defect map into a per-pixel SNR map - (disc mean - annulus mean) / local
   sigma, the same operation score.snr does at a single point, computed for every
   pixel at once,
2. scores every (start, angle, spacing) line of N points by the mean of the point
   SNRs, requiring a consistent sign, and prints the best lines with their points
   in full-frame coordinates.

    python -m analysis.detect data/S3_hole_test_back --map pct:comp=1 \
        --roi 195,280,150,320 --n 5 --spacing 12,30,2 --sign -1
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy import ndimage

from analysis import maps as M
from analysis.score import snr_map
from analysis.session import open_session
from analysis.score_defect_map import parse_roi


@dataclass
class Row:
    start: tuple[int, int]
    angle_deg: float
    spacing: float
    score: float
    points: list[tuple[int, int]] = field(default_factory=list)
    snrs: list[float] = field(default_factory=list)



def score_lines(
    snrs: np.ndarray,
    n: int,
    spacings: list[int],
    angles: list[float],
    sign: int = 0,
    border: int = 12,
    top: int = 5,
) -> list[Row]:
    """Mean-SNR matched filter over all (start, angle, spacing) lines of n points."""
    height, width = snrs.shape
    smooth = ndimage.uniform_filter(snrs, size=9, mode="nearest")  # a hole is ~12 px wide
    reach = int(max(spacings) * (n - 1)) + 4
    pad = np.full((height + 2 * reach, width + 2 * reach), -np.inf)
    pad[reach : reach + height, reach : reach + width] = smooth

    results: list[Row] = []
    for spacing in spacings:
        for angle in angles:
            dy = np.sin(np.radians(angle)) * spacing
            dx = np.cos(np.radians(angle)) * spacing
            offsets = [(int(round(dy * k)), int(round(dx * k))) for k in range(n)]
            total = np.zeros((height, width))
            valid = np.ones((height, width), dtype=bool)
            for r_off, c_off in offsets:
                window = pad[reach + r_off : reach + r_off + height, reach + c_off : reach + c_off + width]
                total += window
                valid &= np.isfinite(window)
            surface = np.where(valid, total / n, -np.inf)
            rows_idx, cols_idx = np.mgrid[0:height, 0:width]
            outside = (rows_idx < border) | (rows_idx >= height - border) | (cols_idx < border) | (cols_idx >= width - border)
            surface[outside] = -np.inf
            if sign:
                surface = np.where(surface * sign > 0, surface, -np.inf)
            order = np.argsort(-surface.ravel())[:top]
            for index in order:
                row0, col0 = np.unravel_index(int(index), surface.shape)
                if not np.isfinite(surface[row0, col0]):
                    continue
                points = [(int(row0 + r), int(col0 + c)) for r, c in offsets]
                point_snrs = [float(snrs[r, c]) for r, c in points]
                if sign and any(p * sign <= 0 for p in point_snrs):
                    continue
                results.append(
                    Row((int(row0), int(col0)), float(angle), float(spacing), float(surface[row0, col0]), points, point_snrs)
                )
    results.sort(key=lambda item: abs(item.score), reverse=True)
    return results


def dedupe(rows: list[Row], min_distance: int = 8, keep: int = 12) -> list[Row]:
    kept: list[Row] = []
    for item in rows:
        r0, c0 = item.start
        if any(abs(r0 - k.start[0]) < min_distance and abs(c0 - k.start[1]) < min_distance for k in kept):
            continue
        kept.append(item)
        if len(kept) >= keep:
            break
    return kept


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("session")
    p.add_argument("--map", default="pct:comp=1")
    p.add_argument("--key", default="calibrated")
    p.add_argument("--roi", default="195,280,150,320")
    p.add_argument("--frames", default="0,1800")
    p.add_argument("--radius", type=int, default=6)
    p.add_argument("--ring", default="10,18")
    p.add_argument("--n", type=int, default=5)
    p.add_argument("--spacing", default="12,30,2", help="lo,hi,step in pixels")
    p.add_argument("--angle-step", type=float, default=5.0)
    p.add_argument("--sign", type=int, default=0, choices=[0, 1, -1], help="require this SNR sign along the row")
    p.add_argument("--top", type=int, default=12)
    p.add_argument("--out", default="")
    args = p.parse_args()

    roi = parse_roi(args.roi)
    start, stop = (int(x) for x in args.frames.split(","))
    ring = tuple(int(x) for x in args.ring.split(","))
    lo, hi, step = (int(x) for x in args.spacing.split(","))
    session, stack = open_session(args.session, key=args.key, roi=roi, frames=(start, stop))
    defect_map = M.build(args.map, stack, dt=session.dt)
    snrs = snr_map(defect_map, args.radius, ring)
    angles = list(np.arange(0, 180, args.angle_step))
    spacings = list(range(lo, hi + 1, step))
    found = dedupe(score_lines(snrs, args.n, spacings, angles, sign=args.sign, top=5), keep=args.top)

    print(f"{session.dir.name} map={args.map} roi={roi} radius={args.radius} ring={ring} n={args.n} sign={args.sign}")
    print(f"rows of {args.n} (points = full-frame pixels), best first:")
    for item in found:
        snr_text = " ".join(f"{v:+.1f}" for v in item.snrs)
        print(f"  score={item.score:+.2f} angle={item.angle_deg:5.1f} spacing={item.spacing:4.1f} snrs=[{snr_text}]")
        print(f'      points={[(roi[0] + r, roi[2] + c) for r, c in item.points]}')

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(17, 8))
    for ax, data, title in ((axes[0], defect_map, f"{args.map} raw"), (axes[1], snrs, "per-pixel SNR = (disc - annulus)/sigma")):
        span = 3.0 * (1.4826 * np.median(np.abs(data - np.median(data)))) or 1.0
        ax.imshow(data, cmap="coolwarm", vmin=np.median(data) - span, vmax=np.median(data) + span)
        ax.set_title(title, fontsize=9)
        ax.set_xticks(np.arange(0, roi[3] - roi[2] + 1, 10))
        ax.set_yticks(np.arange(0, roi[1] - roi[0] + 1, 10))
        ax.set_xticklabels([str(roi[2] + int(t)) for t in ax.get_xticks()], fontsize=6)
        ax.set_yticklabels([str(roi[0] + int(t)) for t in ax.get_yticks()], fontsize=6)
        ax.grid(color="white", alpha=0.25, lw=0.5)
    for item in found[:3]:
        pts = np.array(item.points)
        axes[1].plot(pts[:, 1], pts[:, 0], "-o", color="lime", ms=4, lw=1)
    out = Path(args.out) if args.out else Path("data/figures") / (
        f"{session.dir.name}_detect_{args.map.replace(':', '_').replace(',', '-').replace('=', '')}.png"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=120, bbox_inches="tight")
    print(f"figure: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
