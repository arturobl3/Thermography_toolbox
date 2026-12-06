"""Score the five holes at their known positions, against null pins treated identically.

    .venv/bin/python -m analysis.pps_ring.pinscan c03_cont240 c10_cont290 ... [--out JSONL]

Positions: analysis/pps_ring/hole_coords.json (h1 measured, h2-h5 from the user's layout).
Each session's texture-free regression residual is background-removed with the
detected hole 1 kept out of the background (band.along_residual bg_mask), so this strong
neighbour (15 px from h2) cannot bias the background at h2, then disc-filtered and
matched-filtered (regress.matched_maps). Only h1 is masked: at a 15 px pitch the five
radius-8 discs merge into one span (cols 181-258), across which a separable running
median has nothing left to estimate the background from - masking them all turns the
illumination gradient into "signal" (tried, withdrawn). The undetected pins h2-h5 and
the null pins are therefore treated identically: unmasked, noise from the whole row
except hole 1. SNR = max over template
stretches within 2 px of the pin. Null pins sit where there is no hole: on the same row
right of the holes (cols 265, 280) and on a parallel row 22 px lower (cols 219-280),
away from the control and F. Their spread is the per-pin significance scale.
"""

from __future__ import annotations

import argparse
import json
import sys

import numpy as np

from analysis import band as B
from analysis.pps_ring import regr as RG

NULL_ROW_COLS = (265, 280)
NULL_LOW = ((219, 22), (235, 22), (250, 22), (265, 22), (280, 22))  # (col, rows below the hole row)


COLS = None  # override of the h2-h5 columns (--cols)


def pins_frame():
    h = json.load(open("analysis/pps_ring/hole_coords.json"))
    pins = [(p["id"], float(p["row"]), int(p["col"])) for p in h["defects"]]
    if COLS:
        pins = pins[:1] + [(pid, r, c) for (pid, r, _), c in zip(pins[1:], COLS)]
    return pins


def run(name):
    band, valid, dT, tc, lamp, counts = RG.session_bins(name, 48)
    holes = pins_frame()
    row = holes[0][1]
    nulls = [(f"n{c}", row, c) for c in NULL_ROW_COLS] + [(f"n{c}+{k}", row + k, c) for c, k in NULL_LOW]
    allp = holes + nulls
    dc = [(r - float(band.edge(c)), c) for _, r, c in allp]
    bgm = B.disc_mask(band, dc[:1], radius=8.0)        # hole 1 only
    R, _ = RG.residual_from_bins(band, valid, dT, lamp, counts)
    excl = [holes[0][2]]
    Fs, noise = RG.filtered_cube(band, valid, R, exclude_cols=excl, exclude_radius=22.0, bg_mask=bgm)
    maps = RG.matched_maps(band, valid, tc, Fs, noise, exclude_cols=excl, exclude_radius=22.0)
    out = {"session": name}
    for (pid, r, c), (d, _) in zip(allp, dc):
        i, j = int(round(d - band.d0)), c - band.c0
        vals = {s: float(np.nanmax(S[i - 2:i + 3, j - 2:j + 3])) for s, S in maps.items()}
        best = max(vals, key=vals.get)
        out[pid] = {"snr": round(vals[best], 2), "stretch": best, "d": round(d, 1)}
    i, j = int(round(43 - band.d0)), 186 - band.c0
    out["control"] = round(max(float(np.nanmax(S[i - 2:i + 3, j - 2:j + 3])) for S in maps.values()), 2)
    return out


def figure(jsonl: str, png: str) -> None:
    """SNR at h1..h5 per session against the range of the null pins."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    recs = [json.loads(line) for line in open(jsonl)]
    recs.sort(key=lambda r: r["session"])
    ids = ["h1", "h2", "h3", "h4", "h5"]
    colors = ["#257de0", "#f47230", "#00b894", "#f2a600", "#6a4ce2"]
    fig, ax = plt.subplots(figsize=(11, 4.6))
    x = np.arange(len(recs))
    nulls = np.array([[r[k]["snr"] for k in r if k.startswith("n")] for r in recs])
    ax.fill_between(x, nulls.min(1), nulls.max(1), color="0.85", step="mid", label="null pins (min..max)")
    for n, h in enumerate(ids):
        ax.plot(x + (n - 2) * 0.08, [r[h]["snr"] for r in recs], "o", color=colors[n], ms=7, label=h)
    ax.plot(x, [r["control"] for r in recs], "k_", ms=14, mew=2, label="control (large hole)")
    ax.set_yscale("symlog", linthresh=5)
    ax.set_yticks([0, 1, 2, 3, 4, 5, 10, 20, 40], ["0", "1", "2", "3", "4", "5", "10", "20", "40"])
    ax.set_xticks(x, [r["session"] for r in recs], rotation=30, ha="right", fontsize=8)
    ax.set_ylabel("matched-filter SNR at the pin")
    ax.set_title("Holes at their known positions (h2-h5: user layout), hole 1 masked from the background", fontsize=10)
    ax.grid(alpha=0.25, axis="y")
    ax.legend(fontsize=8, ncol=4, frameon=False, loc="upper left")
    fig.tight_layout()
    fig.savefig(png, dpi=130)
    print(png)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sessions", nargs="*")
    ap.add_argument("--out")
    ap.add_argument("--fig", help="only draw this PNG from --out")
    ap.add_argument("--cols", help="h2-h5 columns instead of hole_coords.json, e.g. 206,223,241,258")
    args = ap.parse_args(argv)
    global COLS
    if args.cols:
        COLS = [int(c) for c in args.cols.split(",")]
    if args.fig:
        figure(args.out, args.fig)
        return 0
    for name in args.sessions:
        rec = run(name)
        holes = " ".join(f"{k} {rec[k]['snr']:+5.1f}" for k in ("h1", "h2", "h3", "h4", "h5"))
        nulls = [rec[k]["snr"] for k in rec if k.startswith("n")]
        print(f"{name:18s} control {rec['control']:+5.1f} | {holes} | nulls {np.round(nulls, 1).tolist()}", flush=True)
        if COLS:
            rec["cols"] = COLS
        if args.out:
            with open(args.out, "a") as f:
                f.write(json.dumps(rec) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
