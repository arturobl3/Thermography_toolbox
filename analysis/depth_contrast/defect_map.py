"""Contrast maps of the depth-vs-contrast sample at a few times after lamp-on.

    .venv/bin/python -m analysis.depth_contrast.defect_map d10_cont240 [--times 3,10,25,60] [--zoom]

Per pixel: C = dT / B - 1, where dT is the time-binned rise over the pre-heat mean
(contrast.bin_session) and B the sound-face rise, a Gaussian-weighted average (sigma 3 mm)
of the face pixels outside every hole's disc + 3 mm halo and the edge strips: the same
background the per-hole curves use, here smoothed instead of plane-fitted. Pixels off the
face and in the 1.5 mm edge strips are blank. The registered hole outlines (aligned to the session, see contrast.align) are drawn on a copy of each panel; the
map itself does not use them except to leave the holes out of B.

Output: <out>/<session>_maps.png, plus the binned dT cached in <out>/<session>_dT.npz
(reused on the next run).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Circle
from scipy import ndimage

from analysis.depth_contrast.contrast import DATA, WIN_MM, align, bin_session, geometry, sites

SIGMA_MM = 3.0


def binned(session: str, roi, out: Path):
    cache = out / f"{session}_dT.npz"
    if cache.exists():
        z = np.load(cache)
        if tuple(z["roi"]) == tuple(roi):
            return z["t"], float(z["t_off"]), z["dT"]
    t, t_off, dT, _, _ = bin_session(session, roi)
    np.savez_compressed(cache, t=t, t_off=t_off, dT=dT.astype(np.float32), roi=np.array(roi))
    return t, t_off, dT


def contrast_map(img, bgmask, face, sigma_px):
    w = bgmask.astype(float)
    num = ndimage.gaussian_filter(np.where(bgmask, img, 0.0), sigma_px)
    den = ndimage.gaussian_filter(w, sigma_px)
    B = num / np.maximum(den, 1e-6)
    C = img / np.where(den > 1e-3, B, np.nan) - 1.0
    C[~face] = np.nan
    return C


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("session")
    ap.add_argument("--times", default="3,10,25,60", help="s after lamp-on (nearest bin)")
    ap.add_argument("--zoom", action="store_true", help="only the 1 mm / 0.5 mm half (writes _maps_zoom.png)")
    ap.add_argument("--out", type=Path, default=DATA / "figures" / "depth_contrast")
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)

    P = np.array([h["new_px"] for h in geometry(offsets=False)[0]])      # ROI from the unaligned geometry
    holes, inner, outer, sc = geometry(align(args.session))
    pad = int(WIN_MM * sc) + 4
    roi = (max(0, int(P[:, 0].min()) - pad), min(512, int(P[:, 0].max()) + pad),
           max(0, int(P[:, 1].min()) - pad), min(640, int(P[:, 1].max()) + pad))
    t, t_off, dT = binned(args.session, roi, args.out)
    _, bgmask, face, _ = sites(holes, inner, outer, sc, roi)
    r0, r1, c0, c1 = roi
    if args.zoom:                                   # the 1 mm / 0.5 mm half
        cz = int(min(h["new_px"][1] for h in holes if h["diameter_mm"] <= 1.0) - 6 * sc)
        cut = cz - c0
        dT, bgmask, face, c0 = dT[:, :, cut:], bgmask[:, cut:], face[:, cut:], cz

    times = [float(s) for s in args.times.split(",")]
    n = len(times)
    w = 15 if not args.zoom else 12
    fig, axes = plt.subplots(n, 2, figsize=(w, w / 2 * (r1 - r0) / (c1 - c0) * 1.12 * n), squeeze=False)
    ext = (c0 - 0.5, c1 - 0.5, r1 - 0.5, r0 - 0.5)
    for i, tq in enumerate(times):
        k = int(np.argmin(np.abs(t - tq)))
        C = contrast_map(dT[k].astype(float), bgmask, face, SIGMA_MM * sc) * 100
        vals = C[face & bgmask]
        lim = max(3.0, float(np.nanpercentile(np.abs(vals - np.nanmedian(vals)), 99.5)) * 1.6)
        phase = "heating" if t[k] < t_off else f"cooling, {t[k] - t_off:.0f} s after lamp-off"
        for j, ax in enumerate(axes[i]):
            im = ax.imshow(C, cmap="RdBu_r", vmin=-lim, vmax=lim, extent=ext, interpolation="nearest")
            ax.set_xticks([]), ax.set_yticks([])
            if j == 1:
                for h in holes:
                    r, c = h["new_px"]
                    ax.add_patch(Circle((c, r), h["diameter_mm"] / 2 * sc, fill=False, lw=0.6,
                                        ec="0.15", ls="-" if h["through"] else (0, (2, 1.5))))
                    lab = "T" if h["through"] else f"{h['ligament_mm']:.2f}"
                    off = (h["diameter_mm"] / 2 * sc + 5.5) if h["row"] == "outer" else -(h["diameter_mm"] / 2 * sc + 3.5)
                    if c >= c0:
                        ax.text(c, r + off, lab, ha="center", va="center", fontsize=5.5 if not args.zoom else 7,
                                color="0.15")
        axes[i, 0].set_ylabel(f"t = {t[k]:.1f} s\n({phase})", fontsize=9)
        cb = fig.colorbar(im, ax=axes[i].tolist(), fraction=0.015, pad=0.01)
        cb.set_label("contrast (%)", fontsize=8)
        cb.ax.tick_params(labelsize=7)
    axes[0, 0].set_title("contrast map", fontsize=10)
    axes[0, 1].set_title("same, with registered holes (ligament mm; T = through; dashed = blind)", fontsize=10)
    rows = ("outer row 1 mm, inner row 0.5 mm" if args.zoom else
            "outer row 3 mm (left) and 1 mm (right), inner row 2 mm (left) and 0.5 mm (right)")
    fig.suptitle(f"{args.session}: per-pixel contrast vs the smoothed sound face (lamp off at {t_off:.0f} s); {rows}",
                 fontsize=10)
    p = args.out / f"{args.session}_maps{'_zoom' if args.zoom else ''}.png"
    fig.savefig(p, dpi=170, bbox_inches="tight")
    print(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
