"""Lock-in maps of periodic-heating sessions in band coordinates.

    .venv/bin/python -m analysis.pps_ring.lockin c11_lockin120 [c04_square ...] [--harmonics 1,3]
        [--skip-cycles 1] [--npz DIR]

The phase of the temperature oscillation at the excitation frequency does not depend
on the surface's absorptivity or emissivity (both scale the amplitude only), so it is
the texture-free observable of a periodic heat. A void under the surface changes it
once the thermal diffusion length mu = sqrt(alpha / (pi f)) reaches the void: 120 s
period -> mu ~ 3 mm at alpha = 0.25 mm^2/s.

Per pixel, over whole cycles after the first --skip-cycles (the start-up transient):
    T(t) = p0 + p1 t + p2 t^2 + sum_h [a_h cos(2 pi h f t) + b_h sin(2 pi h f t)]
in least squares on 1 s bins, so the slow warm-up of the whole sample does not leak
into the phase. Phase phi_h = atan2(-b_h, a_h) (lag positive), amplitude sqrt(a^2+b^2).
Each map is unwrapped into band coordinates, background-removed along the band and
disc-filtered like the step-heating maps (analysis.band), and divided by its own
band-row noise: SNR maps. Printed: control and hole 1 values, the top maxima along the
hole row (d 6..20), and the same search on rows without known features (null).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

from analysis import band as B
from analysis.pps_ring import bandscan as BS

HOLE1 = (189, 12)
CONTROL = (186, 44)
NULL_ROWS = ((25, 36), (72, 85))


def schedule(frames) -> tuple[float, float, float, int]:
    """(first switch-on time, on seconds, period, cycles) from frames.csv."""
    t = frames.time_s.to_numpy()
    lamp = frames.lamp_on.to_numpy()
    ons = np.where(np.diff(lamp) == 1)[0] + 1
    offs = np.where(np.diff(lamp) == -1)[0] + 1
    t_on, t_off = t[ons], t[offs]
    period = float(np.median(np.diff(t_on))) if len(t_on) > 1 else float("nan")
    on_s = float(np.median(t_off[: len(t_on)] - t_on[: len(t_off)]))
    return float(t_on[0]), on_s, period, len(t_on)


def binned(stack, t, t0, t1, dt=1.0):
    edges = np.arange(t0, t1 + 1e-9, dt)
    idx = np.digitize(t, edges) - 1
    keep = (idx >= 0) & (idx < len(edges) - 1)
    K = len(edges) - 1
    out = np.zeros((K,) + stack.shape[1:])
    n = np.bincount(idx[keep], minlength=K).astype(float)
    for k in range(K):
        sel = np.where(keep & (idx == k))[0]
        if sel.size:
            out[k] = stack[sel].mean(0)
    tc = 0.5 * (edges[:-1] + edges[1:])
    good = n > 0
    return out[good], tc[good], n[good]


def fit(Y, tc, freq, harmonics):
    """Per-pixel least squares; returns {h: (amplitude, phase)}."""
    tt = (tc - tc.mean()) / (tc.max() - tc.min())
    cols = [np.ones_like(tt), tt, tt ** 2]
    for h in harmonics:
        w = 2 * np.pi * h * freq * tc
        cols += [np.cos(w), np.sin(w)]
    X = np.stack(cols, axis=1)
    flat = Y.reshape(len(Y), -1)
    coef = np.linalg.lstsq(X, flat, rcond=None)[0]
    out = {}
    for i, h in enumerate(harmonics):
        a, b = coef[3 + 2 * i], coef[4 + 2 * i]
        out[h] = (np.hypot(a, b).reshape(Y.shape[1:]), np.arctan2(-b, a).reshape(Y.shape[1:]))
    return out


def snr_map(img, band, origin, valid):
    A = B.unwrap(img[None], band, origin)[0]
    F = B.disc_filter(B.along_residual(A, band, 20, valid))
    F[~valid] = np.nan
    S = np.full_like(F, np.nan)
    for k, d in enumerate(band.ds):
        sig = B.row_noise(F, band, d, exclude_cols=(HOLE1[0],), exclude_radius=22)
        if np.isfinite(sig) and sig > 0:
            S[k] = (F[k] - np.nanmedian(F[k])) / sig
    return np.where(valid, S, np.nan)


def at(S, band, c, d, w=2):
    i, j = int(round(d - band.d0)), c - band.c0
    sub = S[i - w:i + w + 1, j - w:j + w + 1]
    k = np.nanargmax(np.abs(sub))
    return float(sub.flat[k])


def search(S, band, d_lo, d_hi, n=6, c_lo=180, c_hi=292):
    i0, i1 = d_lo - band.d0, d_hi + 1 - band.d0
    R = np.abs(S[i0:i1, c_lo - band.c0:c_hi + 1 - band.c0]).copy()
    out = []
    for _ in range(n):
        if not np.isfinite(R).any():
            break
        i, j = np.unravel_index(np.nanargmax(R), R.shape)
        out.append((round(float(S[i0 + i, c_lo - band.c0 + j]), 1), int(c_lo + j), int(d_lo + i)))
        R[:, max(0, j - 8):j + 9] = np.nan
    return out


def run(name, harmonics=(1, 3), skip=1, npz_dir=None, period=None):
    stack, frames = BS.load(name)
    t = frames.time_s.to_numpy()
    t_on, on_s, P, n = schedule(frames)
    if period:
        P = period
    origin = (BS.ROI[0], BS.ROI[2])
    f0, l0, _ = BS.first_stretch(frames)
    pre = stack[:f0].mean(0)
    early = stack[l0 + 1:l0 + 31].mean(0) - pre
    band = B.fit_tapes(early, B.fit_edge(early + pre, origin), origin)
    valid = B.valid_mask(early, band, origin)
    t0, t1 = t_on + skip * P, t_on + n * P
    Y, tc, _ = binned(stack, t, t0, t1, dt=min(1.0, P / 16))
    res = fit(Y, tc, 1.0 / P, harmonics)
    print(f"{name}: on {on_s:.0f} s / period {P:.1f} s x {n}, fitted cycles {skip + 1}..{n} "
          f"({len(tc)} bins)", flush=True)
    maps, rec = {}, {"session": name, "period": P, "on_s": on_s, "cycles": n, "skip": skip}
    for h, (amp, ph) in res.items():
        for kind, img in (("phase", ph), ("amp", amp / np.maximum(np.abs(early), 1e-6))):
            S = snr_map(img, band, origin, valid)
            key = f"{kind}{h}"
            maps[key] = S
            r = {"control": at(S, band, *CONTROL), "hole1": at(S, band, *HOLE1),
                 "row": search(S, band, 6, 20), "null": [search(S, band, lo, hi, 3) for lo, hi in NULL_ROWS]}
            rec[key] = r
            print(f"  {key:7s} control {r['control']:+6.1f}  hole1 {r['hole1']:+6.1f}  row {r['row'][:5]}"
                  f"  null {[x[0] for nn in r['null'] for x in nn]}", flush=True)
    if npz_dir:
        Path(npz_dir).mkdir(parents=True, exist_ok=True)
        np.savez_compressed(Path(npz_dir) / f"{name}_lockin.npz", band=np.array(json.dumps(band.to_dict())),
                            valid=valid, **maps)
    return rec


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sessions", nargs="+")
    ap.add_argument("--harmonics", default="1,3")
    ap.add_argument("--skip-cycles", type=int, default=1)
    ap.add_argument("--npz", default="data/figures/pps_ring/lockin")
    ap.add_argument("--out", help="append JSON lines here")
    args = ap.parse_args(argv)
    hs = tuple(int(h) for h in args.harmonics.split(","))
    for name in args.sessions:
        rec = run(name, hs, args.skip_cycles, args.npz)
        if args.out:
            with open(args.out, "a") as f:
                f.write(json.dumps(rec) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
