"""Lock-in phase and amplitude contrast vs ligament from the averaged lock-in maps (slide figure).

    .venv/bin/python -m analysis.depth_contrast.lockin_curves d15_lockin30 d18_lockin30 d14_lockin10 d16_lockin10

The lock-in counterpart of step_curves.py. Takes the same maps as lockin_map.py (repeats at one
period averaged pixel by pixel; phase lag minus the smoothed sound-face phase, amplitude A/B - 1)
and reads each blind hole as the map's mean over a central disc (contrast.DISC_FRAC x the hole
radius, at least 1 px). Noise: the same disc at the null sites (hole-free face points); their
median is subtracted and their robust spread (1.4826 MAD) is sigma; filled markers = detected:
|z| > 3 for phase (it changes sign at some ligament per period, so both signs count), z > 3 for
amplitude (a hole can only raise it; negative amplitude dips are background, e.g. the ~2 mm
slot-5 holes of every diameter at 30 s, a 0.5 mm one included). D2-s2 is ringed and
left off the lines, as in step_curves.

Outputs: data/figures/depth_contrast/slides/lockin_contrast_vs_ligament.png and
data/figures/depth_contrast/lockin_contrast_vs_ligament.csv
"""

from __future__ import annotations

import argparse
import csv
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from analysis.depth_contrast.lockin import OUT  # noqa: E402
from analysis.depth_contrast.lockin_map import averaged_maps  # noqa: E402
from analysis.depth_contrast.step_curves import DIAMS, GRID, OUTLIER, TEXT, TEXT2, Z_DET, disc_mean  # noqa: E402

COLORS = ("#257de0", "#f47230", "#00b894", "#f2a600")      # categorical slots 1-4, longest period first
MARKERS = ("o", "s", "^", "D")
QUANT = (("phase", "phase lag contrast (deg)"), ("amp", "amplitude contrast (%)"))


def hole_rows(sessions):
    """(groups, rows): one row per period x quantity x blind hole, read from the averaged maps."""
    groups, _, _, roi, _, sites = averaged_maps(sessions)

    rows = []
    for P, ss, dphi, C, _ in groups:
        for q, img in (("phase", dphi), ("amp", C)):
            for D in DIAMS:
                nul = np.array([disc_mean(img, s["rc"], s["a_px"], roi) for s in sites
                                if s["kind"] == "null" and s["diameter_mm"] == D])
                nul = nul[np.isfinite(nul)]
                med = float(np.median(nul))
                sig = float(1.4826 * np.median(np.abs(nul - med)))
                for s in sites:
                    if s["kind"] != "hole" or s["through"] or s["diameter_mm"] != D:
                        continue
                    v = disc_mean(img, s["rc"], s["a_px"], roi) - med
                    rows.append({"period_s": P, "runs": "+".join(x.split("_")[0] for x in ss), "quantity": q,
                                 "id": s["id"], "D": D, "ligament_mm": s["ligament_mm"], "value": v,
                                 "sigma": sig, "z": v / sig, "n_null": len(nul)})

    return groups, rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sessions", nargs="+")
    args = ap.parse_args(argv)
    groups, rows = hole_rows(args.sessions)

    p = OUT / "lockin_contrast_vs_ligament.csv"
    with open(p, "w", newline="") as f:
        cols = ["period_s", "runs", "quantity", "id", "D", "ligament_mm", "value", "sigma", "z", "n_null"]
        wr = csv.DictWriter(f, fieldnames=cols)
        wr.writeheader()
        for r in rows:
            wr.writerow({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()})
    print(p)

    plt.rcParams.update({"font.size": 13, "axes.edgecolor": TEXT2, "axes.labelcolor": TEXT,
                         "xtick.color": TEXT2, "ytick.color": TEXT2, "axes.spines.top": False,
                         "axes.spines.right": False})
    periods = [g[0] for g in groups]
    fig, axes = plt.subplots(2, 4, figsize=(13.33, 8.6))
    for i, (q, ylab) in enumerate(QUANT):
        for j, D in enumerate(DIAMS):
            ax = axes[i, j]
            ax.grid(color=GRID, lw=0.8)
            ax.set_axisbelow(True)
            ax.axhline(0, color=TEXT2, lw=1, ls="--")
            for P, col, mk in zip(periods, COLORS, MARKERS):
                R = sorted((r for r in rows if r["D"] == D and r["quantity"] == q and r["period_s"] == P),
                           key=lambda r: r["ligament_mm"])
                x = np.array([r["ligament_mm"] for r in R])
                y = np.array([r["value"] for r in R])
                z = np.array([r["z"] for r in R])
                z = np.abs(z) if q == "phase" else z
                fit = np.array([r["id"] != OUTLIER for r in R])
                ax.plot(x[fit], y[fit], color=col, lw=2, zorder=2)
                det = z > Z_DET
                ax.scatter(x[det], y[det], s=50, marker=mk, color=col, edgecolor="white", lw=1, zorder=3,
                           label=f"{P:g} s period")
                ax.scatter(x[~det], y[~det], s=46, marker=mk, facecolor="white", edgecolor=col, lw=1.5, zorder=3)
                if not fit.all():
                    ax.scatter(x[~fit], y[~fit], s=170, marker="o", facecolor="none", edgecolor=TEXT2, lw=1,
                               zorder=4)
            sig = [r["sigma"] for r in rows if r["D"] == D and r["quantity"] == q]
            unit = "°" if q == "phase" else " %"
            ax.text(0.98, 0.97, f"noise σ {min(sig):.2g}{unit}" if max(sig) - min(sig) < 0.005 * max(sig) else f"noise σ {min(sig):.2g}–{max(sig):.2g}{unit}", transform=ax.transAxes,
                    ha="right", va="top", fontsize=10, color=TEXT2)
            if i == 0:
                ax.set_title(f"{D:g} mm holes", fontsize=14, fontweight="bold", color=TEXT, loc="left")
            ax.set_xlim(0, 3.1)
            ax.set_xticks([0, 1, 2, 3])
            if i == 1:
                ax.set_xlabel("measured ligament (mm)")
            if j == 0:
                ax.set_ylabel(ylab)
        # shared y within the 3/2 mm pair and within the 1/0.5 mm pair, as in step_curves
        for pair in ((0, 1), (2, 3)):
            v = [r["value"] for r in rows if r["quantity"] == q and r["D"] in [DIAMS[k] for k in pair]]
            lo, hi = min(min(v), 0), max(max(v), 0)
            pad = 0.08 * (hi - lo)
            for k in pair:
                axes[i, k].set_ylim(lo - pad, hi + pad * 1.8)
    if len(periods) > 1:
        axes[0, 0].legend(fontsize=11, loc="upper right", bbox_to_anchor=(1.0, 0.9), frameon=False,
                          handletextpad=0.2)
    runs = "; ".join(f"{g[0]:g} s: {len(g[1])} run{'s' if len(g[1]) > 1 else ''}" for g in groups)
    fig.suptitle(f"Lock-in (square-wave heating, {runs} averaged): contrast vs ligament per hole diameter",
                 fontsize=15, fontweight="bold", color=TEXT, x=0.01, ha="left")
    fig.text(0.01, 0.01, "Phase: lag of the fundamental over the hole minus the smoothed sound-face phase; amplitude: "
             "A / smoothed sound-face A − 1;\nmean over the hole centre, from the averaged lock-in maps. "
             "Filled: phase |z| > 3, amplitude z > 3 vs hole-free face sites; hollow: not detected. Through holes not shown.\nRinged: one 2 mm hole that behaves deeper than its probed depth, left off the line.",
             fontsize=10, color=TEXT2, ha="left")
    fig.tight_layout(rect=(0, 0.06, 1, 0.95))
    p = OUT / "slides" / "lockin_contrast_vs_ligament.png"
    fig.savefig(p, dpi=200)
    print(p)
    for P in periods:
        for q, _ in QUANT:
            det = [r for r in rows if r["period_s"] == P and r["quantity"] == q and abs(r["z"]) > Z_DET]
            print(f"{P:g} s {q}:", ", ".join(f"{r['id']}({r['ligament_mm']:.2f}) {r['value']:+.2f} z{r['z']:+.1f}"
                                            for r in sorted(det, key=lambda r: (-r["D"], r["ligament_mm"]))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
