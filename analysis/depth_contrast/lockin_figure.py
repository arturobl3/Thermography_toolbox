"""Lock-in phase and amplitude contrast vs ligament, one line per excitation period.

    .venv/bin/python -m analysis.depth_contrast.lockin_figure d13_lockin3 d14_lockin10 d15_lockin30

Reads <session>_lockin.json (lockin.py), harmonic 1 of each session. Rows: phase contrast
dphi (deg, hole - sound; positive = the hole lags the sound face) and amplitude contrast dA (%), columns: hole
diameters; error bars = 1 sigma of the null sites. Filled markers: |z| > Z_DET.
Output: data/figures/depth_contrast/lockin_<d13+d14+...>.png
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

DIR = Path(__file__).resolve().parents[2] / "data" / "figures" / "depth_contrast"
DIAMS = (3.0, 2.0, 1.0, 0.5)
Z_DET = 3.0
COLS = ["#257de0", "#00a383", "#e08a00", "#d64f8a"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sessions", nargs="+")
    args = ap.parse_args(argv)
    runs = [json.load(open(DIR / f"{s}_lockin.json")) for s in args.sessions]
    fig, axes = plt.subplots(2, 4, figsize=(17, 7.5), sharex=True, dpi=110)
    for r, col in zip(runs, COLS):
        rows = [x for x in r["harmonics"]["1"] if not x["through"]]
        lab = f"period {r['period_s']:.0f} s ({r['session']})"
        for j, D in enumerate(DIAMS):
            R = sorted([x for x in rows if x["D"] == D], key=lambda x: x["ligament"])
            L = np.array([x["ligament"] for x in R])
            for i, (key, zk, sk, scale) in enumerate((("dphi_deg", "z_phi", "sigma_phi_deg", 1.0),
                                                      ("dA", "z_A", "sigma_A", 100.0))):
                ax = axes[i, j]
                y = np.array([x[key] for x in R]) * scale
                e = np.array([x[sk] for x in R]) * scale
                z = np.array([x[zk] for x in R])
                ax.errorbar(L, y, yerr=e, color=col, lw=1.0, elinewidth=0.8, capsize=2, alpha=0.8,
                            label=lab if j == 0 and i == 0 else None)
                det = np.abs(z) > Z_DET
                ax.plot(L[det], y[det], "o", color=col, ms=6)
                ax.plot(L[~det], y[~det], "o", color=col, ms=6, mfc="white")
    for j, D in enumerate(DIAMS):
        axes[0, j].set_title(f"{D:g} mm holes")
        axes[1, j].set_xlabel("measured ligament (mm)")
        for i in range(2):
            axes[i, j].axhline(0, color="0.6", lw=0.6)
            axes[i, j].grid(alpha=0.3)
    axes[0, 0].set_ylabel("phase lag contrast (deg), ±1σ null")
    axes[1, 0].set_ylabel("amplitude contrast (%), ±1σ null")
    axes[0, 0].legend(fontsize=8)
    fig.suptitle(f"lock-in contrast vs ligament (fundamental); filled = |z| > {Z_DET:g}", fontsize=11)
    fig.tight_layout()
    name = "lockin_" + "+".join(s.split("_")[0] for s in args.sessions)
    fig.savefig(DIR / f"{name}.png")
    print(DIR / f"{name}.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
