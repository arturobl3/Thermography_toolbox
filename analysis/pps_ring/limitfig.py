"""Figure of the injection detection limit (analysis.pps_ring.limit output).

    .venv/bin/python -m analysis.pps_ring.limitfig [data/figures/pps_ring/limit.jsonl] [--out PNG]

Left: SNR of one model hole injected on the hole row vs its ligament, per session and
method (median over the injected columns, band = min..max), with the real hole 1's
SNR in the same pipeline and the blind-search threshold. Right: the model's peak
relative contrast over the hole vs ligament (eta from the control), the quantity the
SNR is built from.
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

COLORS = ["#257de0", "#f47230", "#00b894", "#6a4ce2"]
THRESHOLD = 5.0  # blind search along the row: null maxima reach 3-5 in one session


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("jsonl", nargs="?", default="data/figures/pps_ring/limit.jsonl")
    ap.add_argument("--out", default="data/figures/pps_ring/limit.png")
    ap.add_argument("--contrast", default="data/figures/pps_ring/model_contrast.json")
    args = ap.parse_args(argv)
    rows = [json.loads(line) for line in open(args.jsonl)]
    groups = defaultdict(list)
    for r in rows:
        groups[(r["session"], r.get("method", "mf"))].append(r)
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(12, 4.8), gridspec_kw={"width_ratios": [1.5, 1]})
    sessions = sorted({k[0] for k in groups})
    for (sess, meth), rs in sorted(groups.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        rs = sorted(rs, key=lambda r: r["ell"])
        ell = np.array([r["ell"] for r in rs])
        v = np.array([list(r["snr"].values()) for r in rs])
        c = COLORS[sessions.index(sess) % len(COLORS)]  # colour = session, line style = method
        ls = "-" if meth == "mf" else "--"
        label = f"{sess} ({'regression + matched filter' if meth == 'mf' else 'relative rise'})"
        ax.plot(ell, np.median(v, 1), ls, color=c, lw=2, marker="o", ms=5, label=label)
        ax.fill_between(ell, v.min(1), v.max(1), color=c, alpha=0.12, lw=0)
        h1 = rs[0]["baseline"].get("189")
        if h1 is not None and meth == "mf":
            ax.axhline(h1, color=c, lw=1, ls=":")
            ax.text(0.45, h1, f"hole 1 measured, {sess}", color="0.3", fontsize=8, va="bottom", ha="left")
    ax.axhline(THRESHOLD, color="0.4", lw=1)
    ax.text(4.0, THRESHOLD + 0.2, "blind row search threshold", color="0.3", fontsize=8, ha="right")
    ax.set_xlabel("ligament over the hole, mm")
    ax.set_ylabel("SNR of an injected 3 mm hole")
    ax.set_title("Injected model hole on the row (d = 12.5 px), one per run", fontsize=10)
    ax.grid(alpha=0.25)
    ax.legend(fontsize=8, loc="upper right", frameon=False)
    try:
        mc = json.load(open(args.contrast))
        e = np.array(mc["ell"])
        bx.semilogy(e, 100 * np.array(mc["peak"]), "-o", color=COLORS[0], lw=2, ms=5)
        for x, y, t in zip(e, mc["peak"], mc["t_peak"]):
            bx.text(x, 100 * y * 1.12, f"{t:.0f} s", fontsize=7, ha="center", color="0.3")
        bx.set_title(f"Model peak contrast (eta {mc['eta']}, alpha {mc['alpha']} mm²/s)", fontsize=10)
    except FileNotFoundError:
        bx.set_axis_off()
    bx.set_xlabel("ligament over the hole, mm")
    bx.set_ylabel("peak ΔT contrast over the hole, % of ΔT")
    bx.grid(alpha=0.25, which="both")
    fig.tight_layout()
    fig.savefig(args.out, dpi=130)
    print(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
