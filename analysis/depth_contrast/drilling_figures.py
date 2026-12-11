"""Slide figures: nominal vs measured ligament, and nominal vs measured hole diameter.

    .venv/bin/python -m analysis.depth_contrast.drilling_figures

Ligament: holes_as_drilled.json (probe sheet; error bars = standard error of the 5 + 5
readings). The two swapped 3 mm holes are plotted at the depth they were drilled to.
Diameter: hole_diameters_photo.json (all holes, phone photo, perspective-corrected) and
hole_diameters.json (microscope close-ups with the calibration slide). D3-s1's photo fit
failed and is left out.

Outputs: data/figures/depth_contrast/slides/ligament_nominal_vs_measured.png,
         data/figures/depth_contrast/slides/diameter_nominal_vs_measured.png
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
DRILL = REPO / "docs" / "experiments" / "2026-12-06_depth_contrast_drilling"
OUT = REPO / "data" / "figures" / "depth_contrast" / "slides"

TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600"]      # categorical slots 1-4, fixed order
MARKERS = ["o", "s", "^", "D"]
DIAMS = (3.0, 2.0, 1.0, 0.5)
NOMS = (0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0)

plt.rcParams.update({"font.size": 13, "axes.edgecolor": TEXT2, "axes.labelcolor": TEXT, "xtick.color": TEXT2,
                     "ytick.color": TEXT2, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.titlesize": 14, "axes.titleweight": "bold", "axes.titlecolor": TEXT, "legend.frameon": False})


def style(ax):
    ax.grid(color=GRID, lw=0.8)
    ax.set_axisbelow(True)


def ligament_figure():
    H = [h for h in json.load(open(DRILL / "holes_as_drilled.json"))["holes"] if not h["through"]]
    fig, (a, b) = plt.subplots(1, 2, figsize=(13.33, 5.6), gridspec_kw={"width_ratios": [1, 1.25]})
    dodge = {3.0: -0.27, 2.0: -0.09, 1.0: 0.09, 0.5: 0.27}      # deviation panel: categorical x, one slot per size
    idx = {n: i for i, n in enumerate(NOMS)}
    a.plot([0, 3.2], [0, 3.2], color=TEXT2, lw=1, ls="--", zorder=1)
    a.text(2.35, 2.2, "measured = nominal", color=TEXT2, fontsize=11, ha="center", va="top", rotation=45)
    b.axhspan(-0.05, 0.05, color="#f2f2f2", zorder=0)
    b.axhline(0, color=TEXT2, lw=1, ls="--", zorder=1)
    b.text(6.45, 0.052, "±0.05 mm", color=TEXT2, fontsize=11, ha="right", va="bottom")
    for k, D in enumerate(DIAMS):
        hs = [h for h in H if h["diameter_mm"] == D]
        nom = np.array([min(NOMS, key=lambda n: abs(n - h["ligament_mm"])) if h["swapped_from_target"]
                        else h["target_ligament_mm"] for h in hs])
        lig = np.array([h["ligament_mm"] for h in hs])
        se = np.array([h["ligament_se_mm"] for h in hs])
        kw = dict(color=SERIES[k], marker=MARKERS[k], ms=8, mec="white", mew=1.2, ls="none", zorder=3,
                  elinewidth=1.5, capsize=0)
        a.errorbar(nom, lig, yerr=se, label=f"{D:g} mm holes", **kw)
        b.errorbar(np.array([idx[n] for n in nom]) + dodge[D], lig - nom, yerr=se, **kw)
    for hid, txt in (("D2-s7", "D2-s7: 1.70 mm"), ("D2-s8", "D2-s8: 0.90 mm")):
        h = next(h for h in H if h["id"] == hid)
        x, y = idx[h["target_ligament_mm"]] + dodge[2.0], h["ligament_mm"] - h["target_ligament_mm"]
        b.annotate(txt, (x + 0.08, y), xytext=(x + 0.45, y), fontsize=11, color=TEXT, va="center",
                   arrowprops=dict(arrowstyle="-", color=TEXT2, lw=0.8))
    a.set(xlim=(0, 3.2), ylim=(0, 3.2), xlabel="nominal ligament (mm)", ylabel="measured ligament (mm)",
          xticks=[0, 0.5, 1, 1.5, 2, 2.5, 3], yticks=[0, 0.5, 1, 1.5, 2, 2.5, 3])
    a.set_aspect("equal")
    a.set_title("Measured vs nominal", loc="left")
    b.set(xlim=(-0.5, 6.5), xlabel="nominal ligament (mm)", ylabel="measured − nominal (mm)", xticks=range(len(NOMS)))
    b.set_xticklabels([f"{n:g}" for n in NOMS])
    b.set_title("Deviation from nominal", loc="left")
    for ax in (a, b):
        style(ax)
    dev = np.array([h["ligament_mm"] - (min(NOMS, key=lambda n: abs(n - h["ligament_mm"])) if h["swapped_from_target"]
                                         else h["target_ligament_mm"]) for h in H])
    a.legend(loc="upper left", fontsize=12, handletextpad=0.3)
    b.text(0.01, 0.99, "within each nominal: 3, 2, 1, 0.5 mm holes, left to right", transform=b.transAxes, ha="left",
           va="top", fontsize=10, color=TEXT2)
    fig.suptitle(f"Hole ligaments: mean deviation {dev.mean():+.2f} mm, sd {dev.std(ddof=1):.2f} mm over {len(dev)} blind holes",
                 x=0.01, ha="left", fontsize=15, color=TEXT, fontweight="bold")
    fig.text(0.01, 0.01, "Ligament = sheet thickness − hole depth (to the drill-point tip), 5 + 5 probe readings per hole; "
             "error bars = standard error. Two swapped 3 mm holes plotted at the depth drilled.",
             fontsize=10, color=TEXT2, ha="left")
    fig.tight_layout(rect=(0, 0.04, 1, 0.95))
    p = OUT / "ligament_nominal_vs_measured.png"
    fig.savefig(p, dpi=200, facecolor="white")
    return p


def diameter_figure():
    ph = json.load(open(DRILL / "hole_diameters_photo.json"))["holes"]
    mi = json.load(open(DRILL / "hole_diameters.json"))["holes"]
    fig, (a, b) = plt.subplots(1, 2, figsize=(13.33, 5.6), gridspec_kw={"width_ratios": [1, 1.25]})
    rng = np.random.default_rng(1)
    a.plot([0, 4.3], [0, 4.3], color=TEXT2, lw=1, ls="--", zorder=1)
    a.text(3.45, 3.3, "measured = nominal", color=TEXT2, fontsize=11, ha="center", va="top", rotation=45)
    b.axhline(0, color=TEXT2, lw=1, ls="--", zorder=1)
    xpos = {3.0: 3, 2.0: 2, 1.0: 1, 0.5: 0}
    for k, (rows, lab, key, nomkey) in enumerate(((ph, "phone photo, all holes", "d", "D"),
                                                   (mi, "microscope close-ups", "d_circle", "nominal"))):
        rows = [r for r in rows if not r.get("bad_fit")]
        nom = np.array([r[nomkey] for r in rows], float)
        d = np.array([r[key] for r in rows], float)
        off = (-0.13 if k == 0 else 0.13) + rng.uniform(-0.06, 0.06, len(d))
        kw = dict(color=SERIES[k], marker=MARKERS[k], s=70, edgecolor="white", linewidth=1.2, zorder=3)
        a.scatter(nom, d, label=lab, **kw)
        b.scatter(np.array([xpos[n] for n in nom]) + off, 100 * (d / nom - 1), **kw)
        for n in DIAMS:                                   # mean per size, as a short bar
            m = 100 * (d[nom == n].mean() / n - 1)
            b.plot([xpos[n] + (-0.13 if k == 0 else 0.13) - 0.1, xpos[n] + (-0.13 if k == 0 else 0.13) + 0.1], [m, m],
                   color=TEXT, lw=2, zorder=4, solid_capstyle="round")
    for hid, txt, side in (("D1-s4", "D1-s4: 1.42 mm", 1), ("D2-s2", "D2-s2: 2.56 mm", -1)):
        r = next(r for r in ph if r["id"] == hid)
        y = 100 * (r["d"] / r["D"] - 1)
        x = next(o for o in [xpos[r["D"]] - 0.13])
        b.annotate(txt, (x + side * 0.06 - (0.08 if side < 0 else 0), y), xytext=(x + side * 0.45, y), fontsize=11, color=TEXT,
                   va="center", ha="left" if side > 0 else "right", arrowprops=dict(arrowstyle="-", color=TEXT2, lw=0.8))
    a.set(xlim=(0, 4.3), ylim=(0, 4.3), xlabel="nominal diameter (mm)", ylabel="measured diameter (mm)",
          xticks=[0.5, 1, 2, 3], yticks=[0, 1, 2, 3, 4])
    a.set_aspect("equal")
    a.set_title("Measured vs nominal", loc="left")
    b.set(xlim=(-0.5, 3.5), xticks=[0, 1, 2, 3], xlabel="nominal diameter (mm)", ylabel="oversize (%)")
    b.set_xticklabels(["0.5", "1", "2", "3"])
    b.set_title("Oversize; bars = mean per method", loc="left")
    for ax in (a, b):
        style(ax)
    a.legend(loc="lower right", fontsize=12, handletextpad=0.3)
    fig.suptitle("Hole diameters at the drilled face: 3 mm → 3.8, 2 mm → 2.3, 1 mm → 1.05, 0.5 mm → 0.57 mm",
                 x=0.01, ha="left", fontsize=15, color=TEXT, fontweight="bold")
    fig.text(0.01, 0.01, "Opening diameter at the drilled face (circle fit to the rim). Phone photo: all holes, perspective-corrected, "
             "scaled to the 24.9 mm ring width;\n±0.2 mm on 3 mm holes, blur adds ~+0.06 mm on 0.5 mm holes (use the microscope "
             "there). Microscope: calibration slide in each image. D3-s1 (photo fit failed) left out.",
             fontsize=10, color=TEXT2, ha="left")
    fig.tight_layout(rect=(0, 0.07, 1, 0.95))
    p = OUT / "diameter_nominal_vs_measured.png"
    fig.savefig(p, dpi=200, facecolor="white")
    return p


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    print(ligament_figure())
    print(diameter_figure())


if __name__ == "__main__":
    main()
