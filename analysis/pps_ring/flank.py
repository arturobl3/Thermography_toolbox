"""Is there a second hole in hole 1's right flank (h2, 15 px away)?

    .venv/bin/python -m analysis.pps_ring.flank c03_cont240 c10_cont290 ...

Hole 1 is masked out of the background (band.along_residual bg_mask). Two tests:
1. Anisotropy: hole 1's matched-filter profile to the right (along the row, toward h2)
   against its profile downward (d+, no edge there), and the same for a model hole of
   similar strength injected at a free spot of the same row (col 262, analysis.inject):
   an isolated hole's halo is about isotropic, a neighbour on one side is not.
2. Time shape: the disc-filtered residual curve at h2 against the curve on hole 1's
   downward flank at the distance where the two have the same late-time amplitude. A
   pure halo of hole 1 has one time shape; a separate hole with more material over it
   adds a later component, so the h2/flank ratio grows with time.
"""

from __future__ import annotations

import sys

import numpy as np

from analysis import band as B
from analysis.pps_ring import bandscan as BS
from analysis import inject as IJ
from analysis.pps_ring import regr as RG
from analysis.pps_ring.limit import lamp_off_time

O = (BS.ROI[0], BS.ROI[2])
ROW = 206.0


def maps_for(band, valid, dT, tc, lamp, counts, centres_dc, excl):
    bgm = B.disc_mask(band, centres_dc, 8.0)
    R, _ = RG.residual_from_bins(band, valid, dT, lamp, counts)
    Fs, noise = RG.filtered_cube(band, valid, R, exclude_cols=excl, exclude_radius=22.0, bg_mask=bgm)
    return Fs, RG.matched_maps(band, valid, tc, Fs, noise, exclude_cols=excl, exclude_radius=22.0)


def profiles(S, band, d0, c0, side):
    i0, j0 = int(round(d0 - band.d0)), c0 - band.c0
    h = [S[i0, j0 + side * k] for k in range(0, 16, 3)]
    v = [S[i0 + k, j0] if i0 + k < S.shape[0] else np.nan for k in range(0, 16, 3)]
    pk = S[i0, j0]
    return np.array(h) / pk, np.array(v) / pk, pk


def main(argv=None) -> int:
    names = (argv if argv is not None else sys.argv[1:]) or ["c03_cont240", "c10_cont290"]
    for name in names:
        band, valid, dT, tc, lamp, counts = RG.session_bins(name, 48)
        d1 = ROW - float(band.edge(189))
        Fs, maps = maps_for(band, valid, dT, tc, lamp, counts, [(d1, 189)], [189])
        h, v, pk = profiles(maps[1], band, d1, 189, +1)
        print(f"{name}: hole 1 peak {pk:.1f}")
        print("   hole 1  right (0..15 px):", " ".join(f"{x:+.2f}" for x in h))
        print("   hole 1  down  (0..15 px):", " ".join(f"{x:+.2f}" for x in v))
        # model hole of similar strength at a free spot, left flank (the right one runs into the tape)
        A = B.unwrap(dT, band, O)
        ref = np.array([np.nanmedian(a[np.ix_((band.ds >= 20) & (band.ds <= 35),
                                              (band.cols >= 200) & (band.cols <= 280))]) for a in A])
        tg, q, _ = IJ.fit_flux(tc, ref, lamp_off_time(name), 0.25)
        r, C = IJ.contrast_profile(0.5, 0.25, tg, q)
        ci = 262
        di = ROW - float(band.edge(ci))
        dTi = IJ.inject(dT, np.zeros_like(dT[0]), tc, O, [(band.edge(ci) + di, ci)], r, tg, C, 0.227)
        _, mi = maps_for(band, valid, dTi, tc, lamp, counts, [(d1, 189), (di, ci)], [189, ci])
        hi, vi, pki = profiles(mi[1], band, di, ci, -1)
        print(f"   model (ell 0.5, peak {pki:.1f}) left:", " ".join(f"{x:+.2f}" for x in hi))
        print("   model                   down:", " ".join(f"{x:+.2f}" for x in vi))
        # time shapes: h2 vs hole 1's downward flank at matched late amplitude
        i1, j1 = int(round(d1 - band.d0)), 189 - band.c0
        d2 = ROW - float(band.edge(204))
        i2, j2 = int(round(d2 - band.d0)), 204 - band.c0
        late = tc > 30
        h2c = Fs[:, i2, j2]
        best, kbest = None, None
        for k in range(4, 14):
            fc = Fs[:, i1 + k, j1]
            a = np.nansum(h2c[late] * fc[late]) / np.nansum(fc[late] ** 2)
            res = np.nansum((h2c[late] - a * fc[late]) ** 2)
            if best is None or res < best[0]:
                best, kbest = (res, a, fc), k
        _, a, fc = best
        print(f"   time shape: h2 vs hole-1 flank at d+{kbest} (scaled x{a:.2f}); bins t / h2 / flank*a:")
        for kk in range(0, len(tc), 4):
            print(f"      t={tc[kk]:7.1f}s  h2 {h2c[kk]:+.3f}  flank {a * fc[kk]:+.3f}  diff {h2c[kk] - a * fc[kk]:+.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
