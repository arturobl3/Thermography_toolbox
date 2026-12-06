"""Spatio-temporal matched filter built from the hole model, scored at the pins.

    .venv/bin/python -m analysis.pps_ring.modelmf c10_cont290 c03_cont240 [--ells 1.5,2,2.5,3] [--out JSONL]

The matched filter of analysis.regress uses the control's own residual curve stretched
in time, at one pixel of the disc-filtered map. A hole under 2-3 mm of material
responds later than that and over a wider footprint, so its matched shape is different.
Here the template is the pipeline's own response to a model hole (analysis.pps_ring.inject,
calibrated eta and alpha) of ligament ell placed at the pin: the processed cube with
the hole minus the processed cube without it, over a window of +-W px and all 48 time
bins. Every position of the row band is projected on it (per-bin weights 1/noise^2),
and the SNR is the projection against the robust spread of the same projection along
its band row (hole 1 +-25 px excluded). Read at the pins h2-h5 and at the null pins of
analysis.pps_ring.pinscan, and for the injected hole itself (its SNR at the pin is the detection
power of this filter at that ligament, to compare with limit_pins_masked.jsonl).

--whiten: the same test with a different filter. The clutter is not white in time (it
repeats the sound material's slow shapes), so the projection is whitened by the
clutter's time-bin covariance S, estimated on hole-free band pixels (pins +-8 px and
hole 1 +-25 px excluded) and shrunk towards its diagonal by gamma: SNR ~ T' S^-1 F /
sqrt(T' S^-1 T), T = the model hole's curve at its centre pixel after the pipeline.
"""

from __future__ import annotations

import argparse
import json
import sys

import numpy as np
from scipy import ndimage

from analysis import band as B
from analysis.pps_ring import bandscan as BS
from analysis import inject as IJ
from analysis.pps_ring import pinscan as PS
from analysis.pps_ring import regr as RG
from analysis.pps_ring.limit import lamp_off_time

O = (BS.ROI[0], BS.ROI[2])
W = 15
HOLE1_COL = 189


def project(Fs, Tm, w):
    """sum_k w_k * correlate(F_k, T_k) / sqrt(sum_k w_k |T_k|^2): (nd, nc) map."""
    norm = np.sqrt(np.sum(w[:, None, None] * Tm ** 2))
    P = np.zeros(Fs.shape[1:])
    for k in range(len(Fs)):
        if w[k] > 0:
            P += w[k] * ndimage.correlate(np.nan_to_num(Fs[k]), Tm[k], mode="constant")
    return P / norm


def snr_at(P, band, valid_any, d, c, med_sig=None):
    """Max SNR within +-2 px of (d, c), against the robust spread of the projection along
    the band rows d-2..d+2 (cols 200..292 away from hole 1)."""
    i = int(round(d - band.d0))
    if med_sig is None:
        cols = band.cols
        keep = (cols >= 200) & (cols <= 292) & (np.abs(cols - HOLE1_COL) > 25)
        v = P[i - 2:i + 3][:, keep][valid_any[i - 2:i + 3][:, keep]]
        med = np.median(v)
        med_sig = (med, 1.4826 * np.median(np.abs(v - med)))
    med, sig = med_sig
    j = c - band.c0
    return float((np.max(P[i - 2:i + 3, j - 2:j + 3]) - med) / sig), med_sig


def run(name, ells, eta=0.227, alpha=0.25, W=W):
    band, valid, dT, tc, lamp, counts = RG.session_bins(name, 48)
    holes = PS.pins_frame()
    row = holes[0][1]
    pins = [(pid, r - float(band.edge(c)), c) for pid, r, c in holes]
    nulls = [(f"n{c}", row - float(band.edge(c)), c) for c in PS.NULL_ROW_COLS]
    bgm = B.disc_mask(band, [(pins[0][1], pins[0][2])], radius=8.0)

    def process(cube):
        R, _ = RG.residual_from_bins(band, valid, cube, lamp, counts)
        return RG.filtered_cube(band, valid, R, exclude_cols=[HOLE1_COL], exclude_radius=22.0, bg_mask=bgm)

    Fs0, noise = process(dT)
    w = 1.0 / np.maximum(noise, 1e-6) ** 2
    valid_any = np.isfinite(Fs0).all(axis=0)
    A = B.unwrap(dT, band, O)
    ref = np.array([np.nanmedian(a[np.ix_((band.ds >= 20) & (band.ds <= 35), (band.cols >= 200) & (band.cols <= 280))])
                    for a in A])
    tg, q, _ = IJ.fit_flux(tc, ref, lamp_off_time(name), alpha)
    out = []
    for ell in ells:
        r, C = IJ.contrast_profile(ell, alpha, tg, q)
        rec = {"session": name, "ell": ell, "eta": eta, "alpha": alpha, "W": W, "data": {}, "injected": {}}
        for pid, d, c in pins[1:]:
            dTi = IJ.inject(dT, np.zeros_like(dT[0]), tc, O, [(row, c)], r, tg, C, eta)
            Fs1, _ = process(dTi)
            i, j = int(round(d - band.d0)), c - band.c0
            Tm = np.nan_to_num((Fs1 - Fs0)[:, i - W:i + W + 1, j - W:j + W + 1])
            P0 = project(Fs0, Tm, w)
            P1 = project(Fs1, Tm, w)
            s0, ms = snr_at(P0, band, valid_any, d, c)
            s1, _ = snr_at(P1, band, valid_any, d, c, ms)
            rec["data"][pid] = round(s0, 2)
            rec["injected"][pid] = round(s1, 2)
            if pid == "h4":  # null pins with the h4 template (same row, no hole there)
                for nid, dn, cn in nulls:
                    rec["data"][nid] = round(snr_at(P0, band, valid_any, dn, cn)[0], 2)
                i0 = int(round(d - band.d0))
                cols = band.cols
                keep = (cols >= 200) & (cols <= 292) & (np.abs(cols - HOLE1_COL) > 25)
                rowv = (P0[i0 - 2:i0 + 3][:, keep] - ms[0]) / ms[1]
                rec["data"]["rowmax"] = round(float(np.max(rowv)), 2)
        print(f"{name} ell {ell:.2f}: data " + " ".join(f"{k} {v:+.1f}" for k, v in rec["data"].items())
              + " | injected " + " ".join(f"{k} {v:+.1f}" for k, v in rec["injected"].items()), flush=True)
        out.append(rec)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sessions", nargs="+")
    ap.add_argument("--ells", default="1.5,2,2.5,3")
    ap.add_argument("--W", type=int, default=W)
    ap.add_argument("--whiten", action="store_true", help="clutter-whitened temporal filter (run_whitened)")
    ap.add_argument("--gammas", default="0.3")
    ap.add_argument("--out")
    args = ap.parse_args(argv)
    ells = [float(x) for x in args.ells.split(",")]
    for name in args.sessions:
        recs = (run_whitened(name, ells, tuple(float(g) for g in args.gammas.split(","))) if args.whiten
                else run(name, ells, W=args.W))
        for rec in recs:
            if args.out:
                with open(args.out, "a") as f:
                    f.write(json.dumps(rec) + "\n")
    return 0



def clutter_cov(Fs, band, valid_any, exclude_cols, gamma):
    """Time-bin covariance (K, K) of the filtered residual over hole-free band pixels
    (d 5..35, cols 200..292, the given columns +-8 and hole 1 +-25 excluded), shrunk
    towards its diagonal by gamma."""
    dd, cc = np.meshgrid(band.ds, band.cols, indexing="ij")
    m = valid_any & (dd >= 5) & (dd <= 35) & (cc >= 200) & (cc <= 292) & (np.abs(cc - HOLE1_COL) > 25)
    for c in exclude_cols:
        m &= np.abs(cc - c) > 8
    X = Fs[:, m]
    X = X - X.mean(axis=1, keepdims=True)
    S = X @ X.T / X.shape[1]
    return (1 - gamma) * S + gamma * np.diag(np.diag(S)), int(m.sum())


def whitened_map(Fs, T, Sinv):
    """(T' S^-1 F(x)) / sqrt(T' S^-1 T) per pixel."""
    v = Sinv @ T
    return np.tensordot(v, np.nan_to_num(Fs), axes=(0, 0)) / np.sqrt(T @ v)


def run_whitened(name, ells, gammas=(0.1, 0.3), eta=0.227, alpha=0.25):
    """As run(), with the temporal template taken at the injected hole's centre pixel and the
    projection whitened by the clutter's time-bin covariance."""
    band, valid, dT, tc, lamp, counts = RG.session_bins(name, 48)
    holes = PS.pins_frame()
    row = holes[0][1]
    pins = [(pid, r - float(band.edge(c)), c) for pid, r, c in holes]
    nulls = [(f"n{c}", row - float(band.edge(c)), c) for c in PS.NULL_ROW_COLS] + \
            [(f"n{c}+{k}", row + k - float(band.edge(c)), c) for c, k in PS.NULL_LOW]
    bgm = B.disc_mask(band, [(pins[0][1], pins[0][2])], radius=8.0)

    def process(cube):
        R, _ = RG.residual_from_bins(band, valid, cube, lamp, counts)
        return RG.filtered_cube(band, valid, R, exclude_cols=[HOLE1_COL], exclude_radius=22.0, bg_mask=bgm)

    Fs0, _ = process(dT)
    valid_any = np.isfinite(Fs0).all(axis=0)
    Fs0 = np.where(valid_any, Fs0, 0.0)
    A = B.unwrap(dT, band, O)
    ref = np.array([np.nanmedian(a[np.ix_((band.ds >= 20) & (band.ds <= 35), (band.cols >= 200) & (band.cols <= 280))])
                    for a in A])
    tg, q, _ = IJ.fit_flux(tc, ref, lamp_off_time(name), alpha)
    covs = {g: clutter_cov(Fs0, band, valid_any, [c for _, _, c in pins[1:]], g) for g in gammas}
    out = []
    # the control's own curve as a second template (as regress.matched_maps, s = 1)
    Tc = Fs0[:, 43 - band.d0, 186 - band.c0]
    for ell in ells:
        r, C = IJ.contrast_profile(ell, alpha, tg, q)
        for g, (S, npx) in covs.items():
            Sinv = np.linalg.inv(S)
            rec = {"session": name, "ell": ell, "gamma": g, "n_train_px": npx, "data": {}, "injected": {},
                   "data_ctrl_template": {}}
            Mc = whitened_map(Fs0, Tc, Sinv)
            for pid, d, c in pins[1:]:
                dTi = IJ.inject(dT, np.zeros_like(dT[0]), tc, O, [(row, c)], r, tg, C, eta)
                Fs1, _ = process(dTi)
                Fs1 = np.where(valid_any, np.nan_to_num(Fs1), 0.0)
                i, j = int(round(d - band.d0)), c - band.c0
                T = Fs1[:, i, j] - Fs0[:, i, j]
                M0, M1 = whitened_map(Fs0, T, Sinv), whitened_map(Fs1, T, Sinv)
                M0 = np.where(valid_any, M0, np.nan)
                s0, ms = snr_at(M0, band, valid_any, d, c)
                s1, _ = snr_at(np.where(valid_any, M1, np.nan), band, valid_any, d, c, ms)
                rec["data"][pid], rec["injected"][pid] = round(s0, 2), round(s1, 2)
                rec["data_ctrl_template"][pid] = round(snr_at(np.where(valid_any, Mc, np.nan), band, valid_any, d, c)[0], 2)
                if pid == "h4":
                    for nid, dn, cn in nulls:
                        rec["data"][nid] = round(snr_at(M0, band, valid_any, dn, cn)[0], 2)
                    i0 = int(round(d - band.d0))
                    keep = (band.cols >= 200) & (band.cols <= 292) & (np.abs(band.cols - HOLE1_COL) > 25)
                    rec["data"]["rowmax"] = round(float(np.nanmax((M0[i0 - 2:i0 + 3][:, keep] - ms[0]) / ms[1])), 2)
            print(f"{name} ell {ell:.2f} g {g}: data " + " ".join(f"{k} {v:+.1f}" for k, v in rec["data"].items())
                  + " | injected " + " ".join(f"{k} {v:+.1f}" for k, v in rec["injected"].items())
                  + " | ctrl-template " + " ".join(f"{k} {v:+.1f}" for k, v in rec["data_ctrl_template"].items()),
                  flush=True)
            out.append(rec)
    return out


if __name__ == "__main__":
    sys.exit(main())
