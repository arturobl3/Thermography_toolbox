"""Per-position evidence along the hole row: what the data show at every column, and
the largest ligament a hole there could have and still be seen.

    .venv/bin/python -m analysis.pps_ring.rowfig [--dense data/figures/pps_ring/limit_dense.jsonl]
        [--sessions c03_cont240,c10_cont290,...] [--out data/figures/pps_ring/row_limit.png]

Top: matched-filter SNR along the row (max over d 10..15 and template stretches) for
each session and for the stack of the long heats (sum / sqrt(N)), from
data/figures/pps_ring/regr/<session>_mf.npz. Bottom: from analysis.pps_ring.limit injections at
dense columns, the ligament at which an injected model hole drops to SNR 5 (blind) and
4 (known column), interpolated in the ligament per column. Holes 2-5 sit somewhere on
this row; wherever they are, a hole with less material over it than the bottom curve
would have produced a peak above the threshold in the top panel.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647", "#8c6d46"]
D0, C0 = -8, 150  # band origin of the saved maps
LONG = ["c02_cont60", "c03_cont240", "c04_square", "c05_train", "c06_lowsquare", "c09_train150",
        "c10_cont290", "c11_lockin120", "c12_train290x3"]


def row_profile(name, d_lo=10, d_hi=15):
    z = np.load(f"data/figures/pps_ring/regr/{name}_mf.npz")
    S = np.stack([z[k] for k in z.files if k.startswith("s")])
    return np.nanmax(S[:, d_lo - D0:d_hi + 1 - D0, :], axis=(0, 1)), S


def crossing(ells, snr, level):
    """Ligament where SNR(ell) falls through `level` (linear in ell). Below the smallest
    ligament tried, returns -ells[0] (a marker: "less than this")."""
    ells, snr = np.asarray(ells), np.asarray(snr)
    if snr[0] < level:
        return -float(ells[0])
    for k in range(1, len(ells)):
        if snr[k] < level:
            return float(ells[k - 1] + (snr[k - 1] - level) * (ells[k] - ells[k - 1]) / (snr[k - 1] - snr[k]))
    return float(ells[-1])  # still above at the largest ligament tried


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dense", default="data/figures/pps_ring/limit_dense.jsonl")
    ap.add_argument("--sessions", default=",".join(LONG))
    ap.add_argument("--out", default="data/figures/pps_ring/row_limit.png")
    ap.add_argument("--json", default="data/figures/pps_ring/row_limit.json")
    args = ap.parse_args(argv)
    sessions = [s for s in args.sessions.split(",") if s]
    cols = np.arange(C0, C0 + 170)
    fig, (ax, bx) = plt.subplots(2, 1, figsize=(11, 7.5), sharex=True)
    profiles = {}
    for n, s in enumerate(sessions):
        try:
            p, S = row_profile(s)
        except FileNotFoundError:
            continue
        profiles[s] = p
        ax.plot(cols, p, color=COLORS[n % len(COLORS)], lw=1.2, alpha=0.8, label=s)
    # stack: per stretch sum over sessions / sqrt(N), then max over stretches and rows
    Ss = [np.stack([np.load(f"data/figures/pps_ring/regr/{s}_mf.npz")[k]
                    for k in np.load(f"data/figures/pps_ring/regr/{s}_mf.npz").files if k.startswith("s")])
          for s in profiles]
    St = np.nansum(Ss, axis=0) / np.sqrt(len(Ss))
    # the clutter is partly common to all heats, so the sum is renormalised by its own robust
    # row noise (hole 1 and the tape corner excluded), as in the stacked search
    keep = (np.abs(cols - 189) > 22) & (cols > 180) & (cols < 295)
    for k in range(St.shape[0]):
        for i in range(St.shape[1]):
            v = St[k, i, keep]
            v = v[np.isfinite(v)]
            if v.size > 20:
                med = np.median(v)
                St[k, i] = (St[k, i] - med) / (1.4826 * np.median(np.abs(v - med)))
            else:
                St[k, i] = np.nan
    stack_p = np.nanmax(St[:, 10 - D0:16 - D0, :], axis=(0, 1))
    ax.plot(cols, stack_p, color="0.1", lw=2.2, label=f"stack of {len(Ss)}, renormalised")
    ax.axhline(5, color="0.4", lw=1)
    ax.text(296, 5.15, "blind threshold 5", ha="right", fontsize=8, color="0.3")
    for c, lab in [(189, "hole 1"), (177, "tape"), (204, "h2"), (219, "h3"), (235, "h4"), (250, "h5")]:
        ax.axvline(c, color="0.6", lw=0.8, ls=":")
        ax.text(c + 1, ax.get_ylim()[0] + 0.3, lab, fontsize=8, color="0.3")
    ax.set_xlim(172, 298)
    ax.set_ylabel("matched-filter SNR, row d 10–15")
    ax.set_title("Data along the hole row (h2-h5: user layout, frame row 206): only hole 1 stands out", fontsize=10)
    for c in (204, 219, 235, 250):
        bx.axvline(c, color="0.6", lw=0.8, ls=":")
    ax.grid(alpha=0.25)
    ax.legend(fontsize=7, ncol=3, frameon=False, loc="upper right")

    rows = [json.loads(line) for line in open(args.dense)]
    by = defaultdict(lambda: defaultdict(dict))  # session -> col -> ell -> snr
    for r in rows:
        for c, v in r["snr"].items():
            by[r["session"]][int(c)][r["ell"]] = v
    table = {}
    for n, (s, d) in enumerate(sorted(by.items())):
        cs = sorted(d)
        l5, l4 = [], []
        for c in cs:
            e = sorted(d[c])
            l5.append(crossing(e, [d[c][x] for x in e], 5.0))
            l4.append(crossing(e, [d[c][x] for x in e], 4.0))
        color = COLORS[sessions.index(s) % len(COLORS)] if s in sessions else COLORS[n]
        a5, a4 = np.array(l5), np.array(l4)
        bx.plot(cs, np.abs(a5), "-o", color=color, lw=2, ms=4, label=f"{s}: SNR 5 (blind)")
        bx.plot(cs, np.abs(a4), "--", color=color, lw=1.5, label=f"{s}: SNR 4 (known column)")
        low = a5 < 0
        if low.any():
            bx.plot(np.array(cs)[low], np.abs(a5[low]), "v", color=color, ms=9,
                    label=f"{s}: not seen even at the smallest ligament tried")
        table[s] = {"cols": cs, "ell_snr5": l5, "ell_snr4": l4}
    bx.axhspan(0.5, 1.5, color="0.85", zorder=0)
    bx.text(173, 1.45, "hole 1's ligament (0.5–1.5 mm)", fontsize=8, color="0.3", va="top")
    bx.set_ylim(0.4, 3.1)  # head room for the legend
    bx.set_ylabel("largest detectable ligament, mm")
    bx.set_xlabel("frame column on the hole row")
    bx.set_title("Injected model hole at each column: a hole with less material over it would be seen", fontsize=10)
    bx.grid(alpha=0.25)
    bx.legend(fontsize=7, ncol=2, frameon=False, loc="upper right")
    fig.tight_layout()
    fig.savefig(args.out, dpi=130)
    json.dump({"profiles": {s: [None if not np.isfinite(v) else round(float(v), 2) for v in p]
                            for s, p in profiles.items()},
               "stack": [None if not np.isfinite(v) else round(float(v), 2) for v in stack_p],
               "cols": cols.tolist(), "limits": table}, open(args.json, "w"))
    print(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
