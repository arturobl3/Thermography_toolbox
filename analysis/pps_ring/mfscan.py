"""Matched-filter scan of sessions: texture-free residual (analysis.pps_ring.regress), the
control's residual curve as template stretched in time, band SNR per stretch.

    .venv/bin/python -m analysis.pps_ring.mfscan c03_cont240 c09_train150 ... \
        [--out data/figures/pps_ring/mfscan.jsonl] [--template-from SESSION]

Per session and stretch it records the control's SNR, the SNR at every candidate in
--candidates (col:d), and the location-free search along the row band (d 6..20),
excluding the tape corners (cols < 180 or > 290 are flagged, not dropped).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

from analysis import band as B
from analysis.pps_ring import bandscan as BS
from analysis.pps_ring import regr as RG

NPZ = Path("data/figures/pps_ring/regr")


def run(name: str, candidates: list[tuple[int, int]], template=None):
    band, valid, tc, lamp, counts, R, ref = RG.residual_cube(name)
    Fs, noise = RG.filtered_cube(band, valid, R)
    maps = RG.matched_maps(band, valid, tc, Fs, noise)
    NPZ.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(NPZ / f"{name}_mf.npz", band=band.coef, valid=valid,
                        **{f"s{k:g}": v for k, v in maps.items()})
    recs = []
    for s, S in maps.items():
        cands = {}
        for c, d in candidates:
            i, j = d - band.d0, c - band.c0
            win = S[max(0, i - 3):i + 4, max(0, j - 3):j + 4]
            cands[f"{c}:{d}"] = float(np.nanmax(win)) if np.isfinite(win).any() else float("nan")
        recs.append({"session": name, "stretch": s, "control": BS.control(S, band),
                     "candidates": cands,
                     "row": B.row_search(S, band, BS.ROW_D, sign=1, top=8),
                     "row_cold": B.row_search(S, band, BS.ROW_D, sign=-1, top=4)})
    return recs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sessions", nargs="+")
    ap.add_argument("--candidates", default="189:12")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    cands = [tuple(int(v) for v in x.split(":")) for x in args.candidates.split(",")]
    sink = args.out.open("a") if args.out else None
    for name in args.sessions:
        for r in run(name, cands):
            fmt = lambda L: " ".join(f"{f['col']}@{f['d']:.0f}:{f['snr']:+.1f}" for f in L)  # noqa: E731
            cs = " ".join(f"{k}={v:+.1f}" for k, v in r["candidates"].items())
            print(f"{name:16} s={r['stretch']:5g} ctrl {r['control']['snr']:+6.1f} | {cs} | row {fmt(r['row'])}", flush=True)
            if sink:
                sink.write(json.dumps(r) + "\n")
    if sink:
        sink.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
