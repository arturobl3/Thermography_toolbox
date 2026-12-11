"""Step-heating defect maps, time-window averaged and averaged over repeat runs.

    .venv/bin/python -m analysis.depth_contrast.step_map d10_cont240 d11_cont240 d12_cont240

The step-heat counterpart of lockin_map.py. Per session: the binned rise dT (defect_map.binned,
cached in <session>_dT.npz), averaged over the heating bins inside each time window; per pixel
C = dT / B - 1 with B the sound face smoothed by the same Gaussian-weighted background as
defect_map.py (sigma 3 mm, holes + halo and edge strips left out). Each session's map is then
rotated into the reference frame (contrast.REF_SESSION, d10): the ring turned ~0.5 deg in its
mount between d10 and d11/d12 (contrast.align), ~3 px at the holes, so unlike the lock-in pairs
the step maps are resampled before averaging. Windows: shallow holes peak ~2-10 s after lamp-on,
the 1.5-2 mm ligaments ~15-60 s (window.py), so short windows early and long ones late.
Bins inside a window are averaged with equal weight.

Output: data/figures/depth_contrast/step_map_<d10+d11+...>.png
"""

from __future__ import annotations

import argparse
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Circle  # noqa: E402
from scipy import ndimage  # noqa: E402

from analysis.depth_contrast.contrast import REF_SESSION, WIN_MM, _euclid, align, geometry, sites  # noqa: E402
from analysis.depth_contrast.defect_map import SIGMA_MM, binned, contrast_map  # noqa: E402
from analysis.depth_contrast.lockin import OUT  # noqa: E402

WINDOWS = ((1.5, 5.0), (5.0, 15.0), (15.0, 40.0), (40.0, 100.0))     # s after lamp-on, heating


def averaged_maps(sessions):
    """Per window, the contrast map (%) averaged over the sessions in the reference frame.

    Returns (maps {window: (h, w)}, holes, sc, roi, face_ref, bg_ref, sites_ref) with holes and
    sites_ref (holes + null sites) in the reference (REF_SESSION) frame.
    """
    P = np.array([h["new_px"] for h in geometry(offsets=False)[0]])      # ROI from the unaligned geometry
    _, _, _, sc = geometry(offsets=False)
    pad = int(WIN_MM * sc) + 4
    roi = (max(0, int(P[:, 0].min()) - pad), min(512, int(P[:, 0].max()) + pad),
           max(0, int(P[:, 1].min()) - pad), min(640, int(P[:, 1].max()) + pad))
    r0, r1, c0, c1 = roi
    yy, xx = np.mgrid[r0:r1, c0:c1].astype(float)                       # reference-frame pixel grid
    ref_al = align(REF_SESSION)
    holes, inner, outer, sc = geometry(ref_al)
    sites_ref, bg_ref, face_ref, _ = sites(holes, inner, outer, sc, roi)

    maps = {w: [] for w in WINDOWS}
    for s in sessions:
        al = align(s)
        print(f"{s}: rotation {al['theta_deg']:+.3f} deg vs {al['ref']}, rms {al['rms_px']:.2f} px")
        t, t_off, dT = binned(s, roi, OUT)
        hs, i_s, o_s, _ = geometry(al)
        _, bgmask, face, _ = sites(hs, i_s, o_s, sc, roi)
        move = _euclid(al)                                               # reference coords -> this session
        ys, xs = move(np.array([yy.ravel(), xx.ravel()]))
        coords = [ys.reshape(yy.shape) - r0, xs.reshape(xx.shape) - c0]
        for lo, hi in WINDOWS:
            k = (t >= lo) & (t < hi) & (t < t_off)
            C = contrast_map(dT[k].astype(float).mean(0), bgmask, face, SIGMA_MM * sc) * 100
            ok = np.isfinite(C)
            Cw = ndimage.map_coordinates(np.where(ok, C, 0.0), coords, order=1, cval=0.0)
            okw = ndimage.map_coordinates(ok.astype(float), coords, order=1, cval=0.0) > 0.999
            maps[(lo, hi)].append(np.where(okw, Cw, np.nan))
    for w in WINDOWS:
        with np.errstate(all="ignore"):
            maps[w] = np.nanmean(maps[w], 0)
        maps[w][~face_ref] = np.nan
    return maps, holes, sc, roi, face_ref, bg_ref, sites_ref


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sessions", nargs="+")
    args = ap.parse_args(argv)
    maps, holes, sc, roi, face_ref, bg_ref, _ = averaged_maps(args.sessions)
    r0, r1, c0, c1 = roi

    ext = (c0 - 0.5, c1 - 0.5, r1 - 0.5, r0 - 0.5)
    w = 16
    fig, axes = plt.subplots(2, 2, figsize=(w, w / 2 * (r1 - r0) / (c1 - c0) * 2.5), squeeze=False)
    for ax, (lo, hi) in zip(axes.ravel(), WINDOWS):
        C = maps[(lo, hi)]
        v = C[face_ref & bg_ref]
        nz = 1.4826 * np.nanmedian(np.abs(v - np.nanmedian(v)))
        lim = max(8 * nz, float(np.nanpercentile(np.abs(C[face_ref]), 99.7)) * 0.8)
        im = ax.imshow(C, cmap="RdBu_r", vmin=-lim, vmax=lim, extent=ext, interpolation="nearest")
        for h in holes:
            r, c = h["new_px"]
            ax.add_patch(Circle((c, r), h["diameter_mm"] / 2 * sc, fill=False, lw=0.5, ec="0.25",
                                ls="-" if h["through"] else (0, (2, 1.5))))
            lab = "T" if h["through"] else f"{h['ligament_mm']:.2f}"
            off = (h["diameter_mm"] / 2 * sc + 5.5) if h["row"] == "outer" else -(h["diameter_mm"] / 2 * sc + 3.5)
            ax.text(c, r + off, lab, ha="center", va="center", fontsize=5.5, color="0.15")
        ax.set_xticks([]), ax.set_yticks([])
        ax.set_title(f"{lo:g}-{hi:g} s after lamp-on: contrast (%), noise σ {nz:.2g}", fontsize=9)
        cb = fig.colorbar(im, ax=ax, fraction=0.02, pad=0.01)
        cb.ax.tick_params(labelsize=7)
    names = " + ".join(args.sessions)
    fig.suptitle(f"step-heating defect maps (240 s step; {names}, aligned to {REF_SESSION}), vs the smoothed sound face; "
                 "outer row 3 mm (left) and 1 mm (right), inner row 2 mm (left) and 0.5 mm (right); labels = ligament (mm)",
                 fontsize=10)
    fig.tight_layout()
    p = OUT / f"step_map_{'+'.join(s.split('_')[0] for s in args.sessions)}.png"
    fig.savefig(p, dpi=170, bbox_inches="tight")
    print(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
