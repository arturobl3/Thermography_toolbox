"""PPS ring front end to the texture-free regression (analysis.regress): loads a session
in the ring's ROI, fits the band geometry, bins the rise, and re-exports the core
functions with the ROI origin filled in, so the campaign scripts call RG.<name> as before.

    .venv/bin/python -m analysis.pps_ring.regr c03_cont240 [--out-npz data/figures/pps_ring/regr]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

from analysis import band as B
from analysis import regress as _R
from analysis.pps_ring import bandscan as BS

binned = _R.binned
snr_cube = _R.snr_cube
filtered_cube = _R.filtered_cube
matched_maps = _R.matched_maps
ORIGIN = (BS.ROI[0], BS.ROI[2])


def residual_from_bins(band, valid, dT, lamp, counts):
    return _R.residual_from_bins(band, valid, dT, lamp, counts, ORIGIN)


def session_bins(name: str, n_bins: int = 48):
    """Binned temperature rise of a session plus its band geometry:
    (band, valid, dT bins (K, h, w), bin times from lamp-on, lamp fraction, counts)."""
    stack, frames = BS.load(name)
    imgs, tc, lamp, counts, first = binned(stack, frames, n_bins)
    pre = stack[:first].mean(0)
    dT = imgs - pre
    f0, l0, _ = BS.first_stretch(frames)
    early = stack[l0 + 1:l0 + 31].mean(0) - pre
    band = B.fit_tapes(early, B.fit_edge(early + pre, ORIGIN), ORIGIN)
    valid = B.valid_mask(early, band, ORIGIN)
    return band, valid, dT, tc, lamp, counts


def residual_cube(name: str, n_bins: int = 48):
    band, valid, dT, tc, lamp, counts = session_bins(name, n_bins)
    R, ref = residual_from_bins(band, valid, dT, lamp, counts)
    return band, valid, tc, lamp, counts, R, ref


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sessions", nargs="+")
    ap.add_argument("--bins", type=int, default=48)
    ap.add_argument("--out-npz", type=Path, default=Path("data/figures/pps_ring/regr"))
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    args.out_npz.mkdir(parents=True, exist_ok=True)
    sink = args.out.open("a") if args.out else None
    for name in args.sessions:
        band, valid, tc, lamp, counts, R, ref = residual_cube(name, args.bins)
        S = snr_cube(band, valid, R)
        np.savez_compressed(args.out_npz / f"{name}_regr.npz", band=band.coef, tape_l=band.tape_l,
                            tape_r=band.tape_r, valid=valid, t=tc, lamp=lamp, counts=counts, S=S, ref=ref)
        for k in range(len(tc)):
            ctrl = BS.control(S[k], band)
            hot = B.row_search(S[k], band, BS.ROW_D, sign=1, top=6)
            cold = B.row_search(S[k], band, BS.ROW_D, sign=-1, top=6)
            rec = {"session": name, "variant": "regr", "t": round(float(tc[k]), 2), "lamp": lamp[k],
                   "n": int(counts[k]), "control": ctrl, "hot": hot, "cold": cold}
            fmt = lambda L: " ".join(f"{f['col']}@{f['d']:.0f}:{f['snr']:+.1f}" for f in L)  # noqa: E731
            print(f"{name:14} t={tc[k]:8.2f} lamp={lamp[k]:.2f} n={counts[k]:5d} ctrl {ctrl['snr']:+6.1f} | hot {fmt(hot)} | cold {fmt(cold)}")
            if sink:
                sink.write(json.dumps(rec) + "\n")
    if sink:
        sink.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
