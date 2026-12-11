"""Lock-in defect maps (phase and amplitude of the fundamental), repeats averaged.

    .venv/bin/python -m analysis.depth_contrast.lockin_map d15_lockin30 d18_lockin30 d14_lockin10 d16_lockin10

Reads the per-pixel maps lockin.py saved (<session>_lockin.npz). Sessions at the same
requested period are averaged pixel by pixel (they share the ROI; their alignments to d10
differ by < 0.1 deg, < 0.5 px, so no resampling). One row per period:
  - phase lag (deg) minus the sound-face phase smoothed with the same Gaussian-weighted
    background as defect_map.py (sigma 3 mm, holes + halo and edge strips left out);
  - amplitude contrast A / B - 1 (%), B the same smoothed sound-face amplitude.
Positive phase = the face over the hole lags the sound face. Hole outlines are those of the
first session's alignment; labels give the measured ligament (mm, T = through).

Output: data/figures/depth_contrast/lockin_map_<d15+d18+...>.png
"""

from __future__ import annotations

import argparse
import json
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Circle  # noqa: E402
from scipy import ndimage  # noqa: E402

from analysis.depth_contrast.contrast import align, geometry, sites  # noqa: E402
from analysis.depth_contrast.defect_map import SIGMA_MM, contrast_map  # noqa: E402
from analysis.depth_contrast.lockin import OUT, rel_phase_deg  # noqa: E402


def smooth_bg(img, bgmask, sigma_px):
    num = ndimage.gaussian_filter(np.where(bgmask, img, 0.0), sigma_px)
    den = ndimage.gaussian_filter(bgmask.astype(float), sigma_px)
    return np.where(den > 1e-3, num / np.maximum(den, 1e-6), np.nan)


def averaged_maps(sessions):
    """Phase and amplitude contrast maps per requested period, repeats averaged pixel by pixel.

    Returns (rows [(period, sessions, dphi, C, [noise_phase, noise_amp])], holes, sc, roi,
    face_s, sites_list) in the first session's frame; sites_list = holes + null sites (contrast.sites).
    """
    groups = {}
    for s in sessions:
        P = json.load(open(OUT / f"{s}_lockin.json"))["period_requested_s"]
        groups.setdefault(round(P, 3), []).append(s)
    first = sessions[0]
    z0 = np.load(OUT / f"{first}_lockin.npz")
    roi, face = tuple(int(v) for v in z0["roi"]), z0["face"]
    holes, inner, outer, sc = geometry(align(first))
    site_list, bgmask, face_s, _ = sites(holes, inner, outer, sc, roi)
    bg = bgmask & face
    sig = SIGMA_MM * sc

    rows = []
    for P, ss in sorted(groups.items(), key=lambda kv: -kv[0]):
        phs, amps = [], []
        for s in ss:
            z = np.load(OUT / f"{s}_lockin.npz")
            if tuple(int(v) for v in z["roi"]) != roi:
                raise SystemExit(f"{s}: ROI differs from {first}")
            phs.append(rel_phase_deg(z["phi1"], face))
            amps.append(z["A1"] / np.median(z["A1"][face]))
        ph, A = np.mean(phs, 0), np.mean(amps, 0)
        dphi = ph - smooth_bg(ph, bg, sig)
        dphi[~face_s] = np.nan
        C = contrast_map(A, bg, face_s, sig) * 100
        noise = [1.4826 * np.nanmedian(np.abs(m[bg] - np.nanmedian(m[bg]))) for m in (dphi, C)]
        rows.append((P, ss, dphi, C, noise))
    return rows, holes, sc, roi, face_s, site_list


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sessions", nargs="+")
    args = ap.parse_args(argv)
    rows, holes, sc, roi, face_s, _ = averaged_maps(args.sessions)

    r0, r1, c0, c1 = roi
    ext = (c0 - 0.5, c1 - 0.5, r1 - 0.5, r0 - 0.5)
    w = 16
    fig, axes = plt.subplots(len(rows), 2, figsize=(w, w / 2 * (r1 - r0) / (c1 - c0) * 1.25 * len(rows)), squeeze=False)
    for i, (P, ss, dphi, C, noise) in enumerate(rows):
        for j, (img, unit, nz) in enumerate(((dphi, "phase lag contrast (deg)", noise[0]), (C, "amplitude contrast (%)", noise[1]))):
            lim = max(8 * nz, float(np.nanpercentile(np.abs(img[face_s]), 99.7)) * 0.8)
            ax = axes[i, j]
            im = ax.imshow(img, cmap="RdBu_r", vmin=-lim, vmax=lim, extent=ext, interpolation="nearest")
            for h in holes:
                r, c = h["new_px"]
                ax.add_patch(Circle((c, r), h["diameter_mm"] / 2 * sc, fill=False, lw=0.5, ec="0.25",
                                    ls="-" if h["through"] else (0, (2, 1.5))))
                if j == 0:
                    lab = "T" if h["through"] else f"{h['ligament_mm']:.2f}"
                    off = (h["diameter_mm"] / 2 * sc + 5.5) if h["row"] == "outer" else -(h["diameter_mm"] / 2 * sc + 3.5)
                    ax.text(c, r + off, lab, ha="center", va="center", fontsize=5.5, color="0.15")
            ax.set_xticks([]), ax.set_yticks([])
            runs = f"{len(ss)} runs averaged" if len(ss) > 1 else ss[0]
            ax.set_title(f"period {P:g} s ({runs}): {unit}, noise σ {nz:.2g}", fontsize=9)
            cb = fig.colorbar(im, ax=ax, fraction=0.02, pad=0.01)
            cb.ax.tick_params(labelsize=7)
    fig.suptitle("lock-in defect maps, fundamental, vs the smoothed sound face; outer row 3 mm (left) and 1 mm (right), "
                 "inner row 2 mm (left) and 0.5 mm (right); labels = ligament (mm)", fontsize=10)
    fig.tight_layout()
    p = OUT / f"lockin_map_{'+'.join(s.split('_')[0] for s in args.sessions)}.png"
    fig.savefig(p, dpi=170, bbox_inches="tight")
    print(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
