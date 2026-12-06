"""Figures of analysis.bandscan SNR fields: one panel per (variant, time bin), in band
coordinates (d = px below the inner edge, column), with the expected row (d = 12.5,
4 mm below the edge) and the control drawn in.

    .venv/bin/python -m analysis.pps_ring.bandfig data/figures/pps_ring/c03_cont240_bandS.npz \
        [--keys norm_4_16,norm_16_64] [--out data/figures/c03_band.png] [--clip 6]
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from analysis import band as B


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("npz", type=Path)
    ap.add_argument("--keys", default="")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--clip", type=float, default=6.0)
    ap.add_argument("--dmax", type=int, default=70)
    ap.add_argument("--marks", default="", help="col:d;col:d ... candidate marks")
    args = ap.parse_args(argv)
    z = np.load(args.npz)
    band = B.Band(coef=z["band"])
    keys = [k for k in (args.keys.split(",") if args.keys else z.files) if k not in ("band", "valid")]
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    n = len(keys)
    cols = 2 if n > 1 else 1
    rows = int(np.ceil(n / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(9 * cols, 3.9 * rows), squeeze=False)
    nd = args.dmax - band.d0
    for ax, key in zip(axes.flat, keys):
        S = z[key][:nd]
        ax.imshow(S, cmap="coolwarm", vmin=-args.clip, vmax=args.clip,
                  extent=(band.c0 - .5, band.c1 - .5, band.d0 + nd - .5, band.d0 - .5))
        ax.axhline(12.5, color="k", lw=.6, ls=":")
        ax.add_patch(matplotlib.patches.Circle((186, 44), 7, fill=False, ec="g", lw=.8))
        for m in filter(None, args.marks.split(";")):
            c, d = (float(v) for v in m.split(":"))
            ax.add_patch(matplotlib.patches.Circle((c, d), 5, fill=False, ec="k", lw=.8))
        ax.set_title(f"{args.npz.stem.replace('_bandS', '')}  {key}  (SNR, clip ±{args.clip:g})", fontsize=9)
        ax.set_xticks(range(band.c0, band.c1 + 1, 10))
        ax.set_yticks(range(-5, args.dmax + 1, 5))
        ax.tick_params(labelsize=6)
        ax.grid(alpha=.2)
        ax.set_xlabel("column", fontsize=7)
        ax.set_ylabel("d: px below inner edge", fontsize=7)
    for ax in list(axes.flat)[n:]:
        ax.axis("off")
    out = args.out or args.npz.with_suffix(".png")
    fig.savefig(out, dpi=80, bbox_inches="tight")
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
