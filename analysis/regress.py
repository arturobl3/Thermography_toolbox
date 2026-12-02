"""Texture-free residual cube: each pixel's time series minus its best fit by the
sound-material response.

The fixed absorptivity x emissivity texture of the face multiplies the whole thermal
response, a(x) * f(t), and the lamps' reflection adds b(x) * lamp(t). Both have the
time shape of the sound material, so per pixel

    I(x, t) - pre(x) = c(x) + b(x) * lamp(t) + a(x) * f(t) + r(x, t)

with f(t) = median over the bare band of the temperature rise, fitted by least squares
over the log-spaced time bins of the whole record (heating and cooling). The residual r
keeps whatever has another time shape: a void under the surface delays or speeds up
the local response, so it survives; the texture does not.

    .venv/bin/python -m analysis.regress c03_cont240 [--out-npz data/figures/band/regr]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

from analysis import band as B
from analysis import bandscan as BS


def binned(stack, frames, n_bins: int = 48):
    """(bin images (K, h, w), bin centre times from lamp-on (K,), lamp fraction (K,), counts)."""
    t = frames.time_s.to_numpy()
    lamp = frames.lamp_on.to_numpy().astype(float)
    first = int(np.where(lamp == 1)[0].min())
    t_on = t[first]
    rel = t - t_on
    edges = np.concatenate([[0.0], np.geomspace(0.5, rel[-1] + 1e-3, n_bins)])
    imgs, centres, lamps, counts = [], [], [], []
    for a, b in zip(edges[:-1], edges[1:]):
        sel = (rel >= a) & (rel < b)
        if sel.sum() == 0:
            continue
        imgs.append(stack[sel].mean(0))
        centres.append(float(rel[sel].mean()))
        lamps.append(float(lamp[sel].mean()))
        counts.append(int(sel.sum()))
    return np.stack(imgs), np.array(centres), np.array(lamps), np.array(counts), first


def session_bins(name: str, n_bins: int = 48):
    """Binned temperature rise of a session plus its band geometry:
    (band, valid, dT bins (K, h, w), bin times from lamp-on, lamp fraction, counts)."""
    stack, frames = BS.load(name)
    origin = (BS.ROI[0], BS.ROI[2])
    imgs, tc, lamp, counts, first = binned(stack, frames, n_bins)
    pre = stack[:first].mean(0)
    dT = imgs - pre
    f0, l0, _ = BS.first_stretch(frames)
    early = stack[l0 + 1:l0 + 31].mean(0) - pre
    band = B.fit_tapes(early, B.fit_edge(early + pre, origin), origin)
    valid = B.valid_mask(early, band, origin)
    return band, valid, dT, tc, lamp, counts


def residual_from_bins(band, valid, dT, lamp, counts):
    """Per-pixel least squares of the binned rise on [1, lamp(t), f(t)]; returns (R, f)."""
    origin = (BS.ROI[0], BS.ROI[2])
    A = B.unwrap(dT, band, origin)                      # (K, nd, nc)
    ref = np.array([np.nanmedian(a[valid]) for a in A])  # f(t): sound response
    X = np.stack([np.ones_like(ref), lamp, ref], axis=1)  # (K, 3)
    w = np.sqrt(counts / counts.max())                   # bins with more frames weigh more
    Y = A.reshape(len(A), -1)
    ok = np.isfinite(Y).all(axis=0)
    coef = np.full((3, Y.shape[1]), np.nan)
    coef[:, ok] = np.linalg.lstsq(X * w[:, None], Y[:, ok] * w[:, None], rcond=None)[0]
    R = (Y - X @ np.nan_to_num(coef)).reshape(A.shape)
    R[:, ~valid] = np.nan
    return R, ref


def residual_cube(name: str, n_bins: int = 48):
    band, valid, dT, tc, lamp, counts = session_bins(name, n_bins)
    R, ref = residual_from_bins(band, valid, dT, lamp, counts)
    return band, valid, tc, lamp, counts, R, ref


def snr_cube(band, valid, R, half: int = 20):
    """Band SNR per time bin of the residual cube."""
    out = np.full_like(R, np.nan)
    for k, r in enumerate(R):
        F = B.disc_filter(B.along_residual(r, band, half, valid))
        S = np.full_like(F, np.nan)
        for i, d in enumerate(band.ds):
            s = B.row_noise(F, band, d)
            if np.isfinite(s) and s > 0:
                S[i] = F[i] / s
        out[k] = np.where(valid, S, np.nan)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sessions", nargs="+")
    ap.add_argument("--bins", type=int, default=48)
    ap.add_argument("--out-npz", type=Path, default=Path("data/figures/band/regr"))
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


def filtered_cube(band, valid, R, half: int = 20, exclude_cols=(), exclude_radius: float = 8.0, bg_mask=None):
    """Disc-filtered, background-removed residual per bin and its per-bin noise
    (row-band sigma at the hole row, d = 12.5). bg_mask: known defect discs kept out of
    the background (band.along_residual)."""
    Fs, noise = [], []
    for r in R:
        F = B.disc_filter(B.along_residual(r, band, half, valid, bg_mask=bg_mask))
        F[~valid] = np.nan
        Fs.append(F)
        noise.append(B.row_noise(F, band, 12.5, exclude_cols=exclude_cols, exclude_radius=exclude_radius))
    return np.stack(Fs), np.array(noise)


def matched_maps(band, valid, tc, Fs, noise, template_at=(186, 44), scales=(1, 1.5, 2.25, 3.4, 5, 7.6, 11.4, 17),
                 exclude_cols=(), exclude_radius: float = 8.0):
    """Temporal matched filter: project each pixel's residual curve on the control's
    curve stretched in time by s (a void at depth z responds on a z^2/alpha time
    scale, so a deeper hole is the control's response delayed). Per-bin weights are
    1/noise^2. Returns {s: SNR map} with the SNR taken against the band-row noise of
    the projection itself, so correlated clutter is accounted for."""
    c, d = template_at
    i, j = d - band.d0, c - band.c0
    T = Fs[:, i, j]
    logt = np.log(tc)
    w = 1.0 / np.maximum(noise, 1e-6) ** 2
    out = {}
    for s in scales:
        Ts = np.interp(logt - np.log(s), logt, T, left=0.0, right=T[-1])
        norm = np.sqrt(np.sum(w * Ts ** 2))
        P = np.tensordot(w * Ts, np.nan_to_num(Fs), axes=(0, 0)) / norm
        P[~valid] = np.nan
        P[np.isnan(Fs).any(axis=0)] = np.nan
        S = np.full_like(P, np.nan)
        for k, dd in enumerate(band.ds):
            sig = B.row_noise(P, band, dd, exclude_cols=exclude_cols, exclude_radius=exclude_radius)
            if np.isfinite(sig) and sig > 0:
                S[k] = P[k] / sig
        out[s] = np.where(valid, S, np.nan)
    return out
