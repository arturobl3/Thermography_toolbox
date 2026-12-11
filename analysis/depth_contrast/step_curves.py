"""Contrast vs ligament from the averaged step-heating maps (slide figure).

    .venv/bin/python -m analysis.depth_contrast.step_curves d10_cont240 d11_cont240 d12_cont240

Takes the same averaged contrast maps as step_map.py (runs rotated onto d10, averaged pixel by
pixel, four heating windows) and reads each blind hole's contrast as the map's mean over a
central disc (contrast.DISC_FRAC x the hole radius, at least 1 px). The noise is the same disc
read at the null sites (hole-free face points, contrast.sites): its median is subtracted from
every hole and its robust spread (1.4826 MAD) is sigma; filled markers = z > 3. D2-s2 is the
unexplained outlier (acts deeper than its probed 0.98 mm) and is marked, not hidden.

The window that maximises a hole's contrast depends on its depth, so the curves cross: the
shallow holes are strongest early, the deep ones late. window.py gives one unbiased number per
hole instead (a window set from the model's peak time).

Outputs: data/figures/depth_contrast/slides/step_contrast_vs_ligament.png and
data/figures/depth_contrast/step_contrast_vs_ligament.csv
"""

from __future__ import annotations

import argparse
import csv
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from analysis.depth_contrast.contrast import DISC_FRAC  # noqa: E402
from analysis.depth_contrast.lockin import OUT  # noqa: E402
from analysis.depth_contrast.step_map import WINDOWS, averaged_maps  # noqa: E402

TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"
RAMP = ("#9cc5f2", "#5c9fea", "#257de0", "#11427e")      # one hue, light = early -> dark = late
MARKERS = ("o", "s", "^", "D")
DIAMS = (3.0, 2.0, 1.0, 0.5)
Z_DET = 3.0
OUTLIER = "D2-s2"


def disc_mean(C, rc, a_px, roi):
    r0, _, c0, _ = roi
    yy, xx = np.mgrid[0:C.shape[0], 0:C.shape[1]]
    d = np.hypot(yy + r0 - rc[0], xx + c0 - rc[1])
    return float(np.nanmean(C[d <= max(DISC_FRAC * a_px, 1.0)]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sessions", nargs="+")
    args = ap.parse_args(argv)
    maps, _, _, roi, _, _, sites = averaged_maps(args.sessions)

    rows = []
    for w in WINDOWS:
        C = maps[w]
        for D in DIAMS:
            nul = np.array([disc_mean(C, s["rc"], s["a_px"], roi) for s in sites
                            if s["kind"] == "null" and s["diameter_mm"] == D])
            nul = nul[np.isfinite(nul)]
            med = float(np.median(nul))
            sig = float(1.4826 * np.median(np.abs(nul - med)))
            for s in sites:
                if s["kind"] != "hole" or s["through"] or s["diameter_mm"] != D:
                    continue
                c = disc_mean(C, s["rc"], s["a_px"], roi) - med
                rows.append({"window_s": f"{w[0]:g}-{w[1]:g}", "lo": w[0], "id": s["id"], "D": D,
                             "ligament_mm": s["ligament_mm"], "contrast_pct": c, "sigma_pct": sig,
                             "z": c / sig, "n_null": len(nul)})

    p = OUT / "step_contrast_vs_ligament.csv"
    with open(p, "w", newline="") as f:
        cols = ["window_s", "id", "D", "ligament_mm", "contrast_pct", "sigma_pct", "z", "n_null"]
        wr = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        wr.writeheader()
        for r in rows:
            wr.writerow({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()})
    print(p)

    plt.rcParams.update({"font.size": 13, "axes.edgecolor": TEXT2, "axes.labelcolor": TEXT,
                         "xtick.color": TEXT2, "ytick.color": TEXT2, "axes.spines.top": False,
                         "axes.spines.right": False})
    fig, axes = plt.subplots(1, 4, figsize=(13.33, 5.0))
    for ax, D in zip(axes, DIAMS):
        ax.grid(color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        ax.axhline(0, color=TEXT2, lw=1, ls="--")
        for w, col, mk in zip(WINDOWS, RAMP, MARKERS):
            R = sorted((r for r in rows if r["D"] == D and r["lo"] == w[0]), key=lambda r: r["ligament_mm"])
            x = np.array([r["ligament_mm"] for r in R])
            y = np.array([r["contrast_pct"] for r in R])
            z = np.array([r["z"] for r in R])
            fit = np.array([r["id"] != OUTLIER for r in R])
            ax.plot(x[fit], y[fit], color=col, lw=2, zorder=2)
            det = z > Z_DET
            ax.scatter(x[det], y[det], s=50, marker=mk, color=col, edgecolor="white", lw=1, zorder=3,
                       label=f"{w[0]:g}–{w[1]:g} s")
            ax.scatter(x[~det], y[~det], s=46, marker=mk, facecolor="white", edgecolor=col, lw=1.5, zorder=3)
            if not fit.all():
                ax.scatter(x[~fit], y[~fit], s=170, marker="o", facecolor="none", edgecolor=TEXT2, lw=1,
                           zorder=4)
        if D == 2.0:
            r = max((r for r in rows if r["id"] == OUTLIER), key=lambda r: r["contrast_pct"])
            ax.annotate(f"{OUTLIER}\n(outlier)", (r["ligament_mm"] + 0.08, r["contrast_pct"]),
                        xytext=(r["ligament_mm"] + 0.45, r["contrast_pct"] + 4), fontsize=11, color=TEXT,
                        arrowprops=dict(arrowstyle="-", color=TEXT2, lw=0.8))
        sig = [r["sigma_pct"] for r in rows if r["D"] == D]
        ax.set_title(f"{D:g} mm holes", fontsize=14, fontweight="bold", color=TEXT, loc="left")
        ax.text(0.98, 0.97, f"noise σ {min(sig):.1f}–{max(sig):.1f} %", transform=ax.transAxes, ha="right",
                va="top", fontsize=10, color=TEXT2)
        ax.set_xlim(0, 3.1)
        ax.set_xticks([0, 1, 2, 3])
        ax.set_xlabel("measured ligament (mm)")
    axes[0].set_ylabel("contrast (%)")
    top = max(r["contrast_pct"] for r in rows if r["D"] >= 2)
    for ax in axes[:2]:
        ax.set_ylim(-3, top * 1.1)
    for ax in axes[2:]:
        ax.set_ylim(-6, 8)
    axes[0].legend(title="after lamp-on", fontsize=11, title_fontsize=11, loc="upper right",
                   bbox_to_anchor=(1.0, 0.92), frameon=False, handletextpad=0.2)
    fig.suptitle("Step heating (240 s, 3 runs averaged): contrast vs ligament per hole diameter and time window",
                 fontsize=15, fontweight="bold", color=TEXT, x=0.01, ha="left")
    fig.text(0.01, 0.01, "Contrast = per-pixel rise over the smoothed sound face − 1, mean over the hole centre, from "
             "the averaged step maps (runs rotated onto d10).\nFilled: z > 3 vs hole-free face sites; hollow: not detected. "
             "Through holes not shown. Lines skip D2-s2 (probed 0.98 mm, behaves like ~1.8 mm; ringed).", fontsize=10, color=TEXT2, ha="left")
    fig.tight_layout(rect=(0, 0.07, 1, 0.94))
    p = OUT / "slides" / "step_contrast_vs_ligament.png"
    fig.savefig(p, dpi=200)
    print(p)
    for D in DIAMS:
        best = {}
        for r in rows:
            if r["D"] == D and (r["id"] not in best or r["z"] > best[r["id"]]["z"]):
                best[r["id"]] = r
        print(f"{D:g} mm:", ", ".join(f"{r['ligament_mm']:.2f}:{r['contrast_pct']:.1f}%(z{r['z']:.0f},{r['window_s']})"
                                      for r in sorted(best.values(), key=lambda r: r["ligament_mm"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
