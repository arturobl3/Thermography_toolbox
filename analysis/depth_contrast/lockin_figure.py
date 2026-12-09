"""Lock-in phase and amplitude contrast vs ligament, one line per excitation period.

    .venv/bin/python -m analysis.depth_contrast.lockin_figure d13_lockin3 d14_lockin10 d15_lockin30

Reads <session>_lockin.json (lockin.py), harmonic 1 of each session. Sessions at the same
requested period are averaged site by site (holes and null sites alike, from the "raw"
values) before the null median and spread are taken, so repeats give one line with smaller
error bars. Rows: phase contrast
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


def merge(runs):
    """Average runs with the same requested period site by site, then score against the nulls."""
    groups = {}
    for r in runs:
        groups.setdefault(round(r.get("period_requested_s", r["period_s"]), 3), []).append(r)
    out = []
    for P, G in sorted(groups.items()):
        if len(G) == 1 or any("raw" not in g for g in G):
            out += G
            continue
        raw = [g["raw"]["1"] for g in G]
        ids = [x["id"] for x in raw[0]]
        if any([x["id"] for x in R] != ids for R in raw):
            raise SystemExit("sites differ between runs; rerun lockin.py")
        sites = [{**raw[0][k], "dphi_deg": float(np.mean([R[k]["dphi_deg"] for R in raw])),
                  "dA": float(np.mean([R[k]["dA"] for R in raw]))} for k in range(len(ids))]
        rows = []
        for D in DIAMS:
            N = np.array([(x["dphi_deg"], x["dA"]) for x in sites if x["kind"] == "null" and x["D"] == D])
            med = np.median(N, 0)
            sig = 1.4826 * np.median(np.abs(N - med), 0)
            for x in sites:
                if x["kind"] == "hole" and x["D"] == D:
                    rows.append({**x, "dphi_deg": x["dphi_deg"] - med[0], "z_phi": (x["dphi_deg"] - med[0]) / sig[0],
                                 "dA": x["dA"] - med[1], "z_A": (x["dA"] - med[1]) / sig[1],
                                 "sigma_phi_deg": sig[0], "sigma_A": sig[1]})
        out.append({"session": "+".join(g["session"] for g in G), "period_s": float(np.mean([g["period_s"] for g in G])),
                    "harmonics": {"1": rows}})
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sessions", nargs="+")
    args = ap.parse_args(argv)
    runs = merge([json.load(open(DIR / f"{s}_lockin.json")) for s in args.sessions])
    for r in runs:
        print(f"period {r['period_s']:.0f} s ({r['session']}):")
        for x in sorted([x for x in r["harmonics"]["1"] if not x["through"]], key=lambda x: (-x["D"], x["ligament"])):
            print(f"  {x['id']:8} lig {x['ligament']:.2f}  dphi {x['dphi_deg']:+6.2f} deg (z {x['z_phi']:+6.1f})"
                  f"  dA {100 * x['dA']:+6.2f} % (z {x['z_A']:+6.1f})")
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
