"""Figures for the per-hole contrast curves written by analysis.depth_contrast.contrast.

    .venv/bin/python -m analysis.depth_contrast.figure d10_cont240
    .venv/bin/python -m analysis.depth_contrast.figure d10_cont240 d11_cont240 d12_cont240   # mean of runs

With several sessions (same heating, so the same time bins) C(t) is averaged per site over
the runs before anything else; the null sites are the same points of the sample in every run
(contrast.py moves them with the alignment), so their spread is the noise of the mean,
texture included. Outputs are then named mean_<d10+d11+...>_*.png.

<session>_curves.png: C(t) per diameter (log time from lamp-on), one line per blind hole
coloured by ligament, the null sites' robust band (median +- 2 x 1.4826 MAD) in grey, the
lamp-off time dashed. <session>_peak.png: each hole's peak contrast (largest C - null
median inside the window) against the measured ligament; filled = detected.

Window: 2 s after lamp-on to 300 s, leaving out 3 s after lamp-off (the switching
transients). Detection: the hole's largest z (C over the null spread) in the window beats
the 95th percentile of the same maximum taken at the null sites. With ~20 null sites that
threshold is rough; the early bins are sensor-noise limited for the small holes.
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


def load(sessions):
    runs = [json.load(open(DIR / f"{s}_contrast.json")) for s in sessions]
    d = runs[0]
    for r in runs[1:]:
        if len(r["t"]) != len(d["t"]) or abs(r["t_off"] - d["t_off"]) > 0.5:
            raise SystemExit(f"{r['session']}: time bins differ from {d['session']}; average only like heats")
        if [x["id"] for x in r["sites"]] != [x["id"] for x in d["sites"]]:
            raise SystemExit(f"{r['session']}: sites differ from {d['session']}; rerun contrast.py on both")
    if len(runs) > 1:
        d = {**d, "t": np.mean([r["t"] for r in runs], 0).tolist(), "sites": []}
        for k, x in enumerate(runs[0]["sites"]):
            C = np.nanmean([np.array(r["sites"][k]["C"], float) for r in runs], 0)
            d["sites"].append({**x, "C": C})
    t = np.array(d["t"])
    out = {}
    for D in DIAMS:
        N = np.array([s["C"] for s in d["sites"] if s["kind"] == "null" and s["diameter_mm"] == D], float)
        med = np.nanmedian(N, 0)
        mad = 1.4826 * np.nanmedian(np.abs(N - med), 0)
        holes = [s for s in d["sites"] if s["kind"] == "hole" and s["diameter_mm"] == D]
        for h in holes:
            C = np.array(h["C"], float)
            h["z"] = (C - med) / mad
        out[D] = (med, mad, holes)
    return d, t, out


T_LO, T_HI, OFF_SKIP = 2.0, 300.0, 3.0


def window(t, t_off):
    return (t >= T_LO) & (t <= T_HI) & ~((t >= t_off) & (t < t_off + OFF_SKIP))


def peaks(t, t_off, out, d):
    """Per blind hole: ligament, peak contrast and its time, max z, detected flag."""
    W = window(t, t_off)
    rows = []
    for D, (med, mad, holes) in out.items():
        N = np.array([s["C"] for s in d["sites"] if s["kind"] == "null" and s["diameter_mm"] == D], float)
        zmax_null = np.nanmax(np.where(W, (N - med) / mad, -np.inf), 1)
        thr = float(np.percentile(zmax_null, 95))
        for h in holes:
            if h["through"]:
                continue
            C = np.array(h["C"], float) - med
            k = int(np.argmax(np.where(W, C, -np.inf)))
            zmax = float(np.nanmax(np.where(W, h["z"], -np.inf)))
            rows.append({"id": h["id"], "D": D, "ligament": h["ligament_mm"], "C": float(C[k]), "t": float(t[k]),
                         "z": zmax, "thr": thr, "detected": zmax > thr})
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sessions", nargs="+")
    args = ap.parse_args(argv)
    d, t, out = load(args.sessions)
    name = args.sessions[0] if len(args.sessions) == 1 else "mean_" + "+".join(x.split("_")[0] for x in args.sessions)
    cmap = plt.get_cmap("viridis")
    fig, axes = plt.subplots(2, 2, figsize=(14, 9), sharex=True, dpi=110)
    for ax, D in zip(axes.flat, DIAMS):
        med, mad, holes = out[D]
        ax.fill_between(t, 100 * (med - 2 * mad), 100 * (med + 2 * mad), color="0.85", lw=0, label="null ±2σ")
        for h in sorted([h for h in holes if not h["through"]], key=lambda h: h["ligament_mm"]):
            col = cmap(min(h["ligament_mm"], 3.0) / 3.2)
            ax.plot(t, 100 * np.array(h["C"], float), color=col, lw=1.6, label=f"{h['ligament_mm']:.2f} mm")
        ax.axvline(d["t_off"], color="0.4", ls="--", lw=1)
        ax.axhline(0, color="0.6", lw=0.6)
        ax.set_xscale("log")
        ax.set_xlim(0.4, t[-1])
        lo = 100 * np.nanmin(med - 3 * mad)
        hi = max(100 * np.nanmax([np.nanmax(np.array(h["C"], float)[t > 0.3]) for h in holes if not h["through"]]), 2)
        ax.set_ylim(min(lo, -2), hi * 1.1)
        ax.set_title(f"{D:g} mm holes")
        ax.set_ylabel("contrast C (%)")
        ax.legend(fontsize=7, ncol=2, title="ligament", title_fontsize=7)
    for ax in axes[1]:
        ax.set_xlabel("time from lamp-on (s)")
    fig.suptitle(f"{name}: hole contrast vs time (lamp off dashed)", fontsize=11)
    fig.tight_layout()
    fig.savefig(DIR / f"{name}_curves.png")

    rows = peaks(t, d["t_off"], out, d)
    fig, ax = plt.subplots(1, 2, figsize=(13, 5), dpi=110)
    mk = {3.0: "o", 2.0: "s", 1.0: "^", 0.5: "D"}
    cols = {3.0: "#257de0", 2.0: "#00a383", 1.0: "#e08a00", 0.5: "#d64f8a"}
    for D in DIAMS:
        r = [x for x in rows if x["D"] == D]
        for x in r:
            kw = dict(color=cols[D], ms=7, mfc=cols[D] if x["detected"] else "none")
            ax[0].plot(x["ligament"], x["z"], mk[D], **kw)
            ax[1].plot(x["ligament"], 100 * max(x["C"], 1e-3), mk[D], **kw)
        ax[0].plot([], [], mk[D], color=cols[D], label=f"{D:g} mm (threshold z {r[0]['thr']:.1f})")
        ax[1].plot([], [], mk[D], color=cols[D], label=f"{D:g} mm")
    ax[0].set_ylabel("max z in the window (contrast / null spread)")
    ax[1].set_ylabel("peak contrast (%); hollow = not detected")
    ax[1].set_yscale("log")
    for a in ax:
        a.set_xlabel("measured ligament (mm)")
        a.legend()
        a.grid(alpha=0.3)
    fig.suptitle(f"{name}: peak contrast vs ligament", fontsize=11)
    fig.tight_layout()
    fig.savefig(DIR / f"{name}_peak.png")
    for x in sorted(rows, key=lambda x: (-x["D"], x["ligament"])):
        print(f"{x['id']:8} D {x['D']:3g}  lig {x['ligament']:.2f}  peak C {100 * x['C']:6.2f} % at {x['t']:6.1f} s"
              f"  max z {x['z']:5.1f} (thr {x['thr']:.1f})  {'detected' if x['detected'] else '-'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
