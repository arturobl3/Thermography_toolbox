"""Figures for the band/matched-filter analysis.

    .venv/bin/python -m analysis.pps_ring.mffig            # writes data/figures/pps_ring/*.png

1. mf_combined.png  mean over the long heats of the matched-filter SNR (max over
                    template stretches), band coordinates, with the expected row.
2. mf_frame.png     the same map resampled into frame coordinates over a heated frame
                    of c10_cont290, with the features marked.
3. mf_sessions.png  one panel per session, matched filter at stretch 1.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from analysis import band as B

DIR = Path("data/figures/pps_ring")
LONG = ["c02_cont60", "c03_cont240", "c04_square", "c05_train", "c06_lowsquare", "c09_train150", "c10_cont290"]
ALL = ["S3_hole_test_back", "c01_cont20", "c07_cont10"] + LONG
MARKS = {"control (large hole)": (186, 43), "hole 1": (189, 12), "F": (224, 66)}


def load(name):
    z = np.load(DIR / "regr" / f"{name}_mf.npz")
    return B.Band(coef=z["band"]), np.stack([z[k] for k in z.files if k.startswith("s")])


def main() -> int:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle

    bands, stacks = zip(*[load(n) for n in LONG])
    band = bands[0]
    mean = np.nanmean(np.stack(stacks), axis=0)        # (stretch, nd, nc)
    best = np.nanmax(mean, axis=0)
    np.save(DIR / "mf_combined.npy", best)
    nd = 80
    fig, ax = plt.subplots(figsize=(12, 6))
    im = ax.imshow(best[:nd], cmap="coolwarm", vmin=-6, vmax=6,
                   extent=(band.c0 - .5, band.c1 - .5, band.d0 + nd - .5, band.d0 - .5))
    ax.axhline(12.5, color="k", ls=":", lw=.7)
    for label, (c, d) in MARKS.items():
        ax.add_patch(Circle((c, d), 7, fill=False, ec="k", lw=.8))
        ax.text(c + 8, d - 3, label, fontsize=8)
    ax.set_title(f"matched-filter SNR, mean over {len(LONG)} long heats, max over stretches\n"
                 "band coordinates: d = px below the ring's inner edge; dotted: 4 mm (12.5 px)", fontsize=9)
    ax.set_xlabel("column")
    ax.set_ylabel("d (px)")
    fig.colorbar(im, ax=ax, shrink=.8)
    fig.savefig(DIR / "mf_combined.png", dpi=90, bbox_inches="tight")

    # frame coordinates over a heated frame of c10
    from analysis.session import load_stack
    frame = load_stack(Path("data/c10_cont290").resolve(), "calibrated", roi=(170, 290, 150, 320),
                       frames=(8700, 8701))[0]
    rows, cols = np.mgrid[170:290, 150:320]
    d = rows - band.edge(cols)
    di = np.clip(np.round(d - band.d0).astype(int), 0, best.shape[0] - 1)
    Sf = best[di, cols - band.c0]
    Sf[(d < band.d0) | (d >= band.d1)] = np.nan
    fig, axs = plt.subplots(1, 2, figsize=(18, 6))
    lo, hi = np.percentile(frame[30:95, 30:140], [1, 99.5])
    axs[0].imshow(frame, cmap="inferno", vmin=lo, vmax=hi, extent=(149.5, 319.5, 289.5, 169.5))
    axs[0].set_title("c10_cont290 frame 8700 (end of the 290 s heat), calibrated DN", fontsize=9)
    axs[1].imshow(Sf, cmap="coolwarm", vmin=-6, vmax=6, extent=(149.5, 319.5, 289.5, 169.5))
    axs[1].set_title("combined matched-filter SNR in frame coordinates", fontsize=9)
    cc = np.arange(172, 299)
    for ax in axs:
        ax.plot(cc, band.edge(cc), "w-", lw=.5)
        ax.plot(cc, band.edge(cc) + 12.5, "w:", lw=.7)
        for label, (c, dd) in MARKS.items():
            r = band.edge(c) + dd
            ax.add_patch(Circle((c, r), 7, fill=False, ec="c", lw=.9))
            ax.text(c + 8, r - 4, f"{label} ({r:.0f},{c})", color="c", fontsize=8)
        ax.set_xticks(range(150, 321, 10))
        ax.set_yticks(range(170, 291, 10))
        ax.tick_params(labelsize=6)
        ax.grid(alpha=.2)
    fig.savefig(DIR / "mf_frame.png", dpi=90, bbox_inches="tight")

    # per session
    fig, axs = plt.subplots(5, 2, figsize=(18, 20))
    for ax, name in zip(axs.flat, ALL):
        bd, st = load(name)
        ax.imshow(st[0][:nd], cmap="coolwarm", vmin=-8, vmax=8,
                  extent=(bd.c0 - .5, bd.c1 - .5, bd.d0 + nd - .5, bd.d0 - .5))
        ax.axhline(12.5, color="k", ls=":", lw=.6)
        ax.add_patch(Circle((189, 12), 7, fill=False, ec="k", lw=.7))
        ax.set_title(f"{name}: matched filter (stretch 1)", fontsize=9)
        ax.tick_params(labelsize=6)
    fig.savefig(DIR / "mf_sessions.png", dpi=70, bbox_inches="tight")
    print("written:", *(DIR / n for n in ("mf_combined.png", "mf_frame.png", "mf_sessions.png")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
