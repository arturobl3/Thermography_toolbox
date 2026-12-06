"""Detection limit by injection: matched-filter SNR of model holes vs ligament.

    .venv/bin/python -m analysis.pps_ring.limit c03_cont240 --alpha 0.25 --eta 0.227 \
        --ells 0.75,1,1.25,1.5,2,2.5,3 --cols 215,245,275 [--method mf|rel] [--out FILE.jsonl]

For each ligament and each of --cols, one hole of the calibrated model (analysis.pps_ring.inject,
amplitude factor eta from the control) is added on the hole row (d = 12.5) of the binned
recording, and the full pipeline runs: texture regression, band background, disc filter,
matched filter with the control's curve. One hole per run, because a hole's thermal halo
has side lobes out to the background window, and several injected holes in one row
would fill it. Reported: SNR at the injected hole, max over template
stretches; hole 1 (col 189) is reported alongside as the real-data reference.

--method rel replaces the texture regression and matched filter by the plain relative
rise dT / median(dT) per time bin (8-200 s), with the same band background, disc
filter and row noise; SNR is the max over bins. It keeps the slow contrast the
regression treats as texture, at the price of the texture itself.
"""

from __future__ import annotations

import argparse
import json
import sys

import numpy as np
import pandas as pd

from analysis import band as B
from analysis.pps_ring import bandscan as BS
from analysis import inject as IJ
from analysis.pps_ring import regr as RG


# A hole's residual has side lobes out to the along-row background window (+-20 px), so
# the injected hole and hole 1 are kept out of the noise estimate over +-22 px. This
# favours detection, the conservative side for a negative result.
EXCL_R = 22.0


def rel_maps(band, valid, dT, tc, origin, excl, t_range=(8.0, 200.0), bg_mask=None):
    """{bin: SNR map} of the relative rise per time bin (see --method rel)."""
    A = B.unwrap(dT, band, origin)
    out = {}
    for k in np.where((tc >= t_range[0]) & (tc <= t_range[1]))[0]:
        F = B.disc_filter(B.along_residual(A[k] / np.nanmedian(A[k][valid]), band, 20, valid, bg_mask=bg_mask))
        F[~valid] = np.nan
        S = np.full_like(F, np.nan)
        for i, d in enumerate(band.ds):
            sig = B.row_noise(F, band, d, exclude_cols=excl, exclude_radius=EXCL_R)
            if np.isfinite(sig) and sig > 0:
                S[i] = F[i] / sig
        out[int(k)] = S
    return out


def lamp_off_time(name: str) -> float:
    f = pd.read_csv(f"data/{name}/frames.csv")
    on = np.where(f.lamp_on.to_numpy() == 1)[0]
    t = f.time_s.to_numpy()
    # first continuous stretch
    stop = on[np.where(np.diff(on) > 1)[0][0]] if (np.diff(on) > 1).any() else on.max()
    return float(t[stop + 1] - t[on.min()])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("session")
    ap.add_argument("--alpha", type=float, default=0.25)
    ap.add_argument("--eta", type=float, required=True)
    ap.add_argument("--ells", default="0.75,1,1.25,1.5,2,2.5,3")
    ap.add_argument("--cols", default="215,245,275")
    ap.add_argument("--d", type=float, default=12.5)
    ap.add_argument("--row", type=float, help="inject at this frame row instead of d below the edge "
                    "(the user's layout: holes 2-5 on hole 1's row, frame row ~206)")
    ap.add_argument("--method", choices=("mf", "rel"), default="mf")
    ap.add_argument("--mask-pins", action="store_true",
                    help="keep the detected hole discs of analysis/pps_ring/hole_coords.json (hole 1) out of the "
                         "background, as analysis.pps_ring.pinscan does")
    ap.add_argument("--out")
    ap.add_argument("--contrast-json", help="only write the model's peak contrast per ligament here")
    args = ap.parse_args(argv)
    name = args.session
    cols = [int(c) for c in args.cols.split(",")]
    band, valid, dT, tc, lamp, counts = RG.session_bins(name, 48)
    O = (BS.ROI[0], BS.ROI[2])
    A = B.unwrap(dT, band, O)
    dsel = (band.ds >= 20) & (band.ds <= 35)
    csel = (band.cols >= 200) & (band.cols <= 280)
    ref = np.array([np.nanmedian(a[np.ix_(dsel, csel)]) for a in A])
    t_off = lamp_off_time(name)
    tg, q, _fit = IJ.fit_flux(tc, ref, t_off, args.alpha)
    if args.contrast_json:
        peaks, tpk = [], []
        for ell in [float(x) for x in args.ells.split(",")]:
            _r, C = IJ.contrast_profile(ell, args.alpha, tg, q)
            k = int(np.argmax(C[0]))
            peaks.append(float(args.eta * C[0, k]))
            tpk.append(float(tg[k]))
            print(f"  ell={ell}: peak eta*C {100 * peaks[-1]:.2f}% at {tpk[-1]:.0f} s", flush=True)
        with open(args.contrast_json, "w") as f:
            json.dump({"session": name, "alpha": args.alpha, "eta": args.eta,
                       "ell": [float(x) for x in args.ells.split(",")], "peak": peaks, "t_peak": tpk}, f)
        return 0
    sink = open(args.out, "a") if args.out else None

    bgm = None
    if args.mask_pins:
        pins = [p for p in json.load(open("analysis/pps_ring/hole_coords.json"))["defects"] if p.get("detected")]
        bgm = B.disc_mask(band, [(p["row"] - float(band.edge(p["col"])), p["col"]) for p in pins])

    def mf(dTi, excl):
        if args.method == "rel":
            return rel_maps(band, valid, dTi, tc, O, excl, bg_mask=bgm)
        R, _ = RG.residual_from_bins(band, valid, dTi, lamp, counts)
        Fs, noise = RG.filtered_cube(band, valid, R, exclude_cols=excl, exclude_radius=EXCL_R, bg_mask=bgm)
        return RG.matched_maps(band, valid, tc, Fs, noise, exclude_cols=excl, exclude_radius=EXCL_R)

    def at(S, c, d, win=2):
        i, j = int(round(d - band.d0)), c - band.c0
        return float(np.nanmax(S[i - win:i + win + 1, j - win:j + win + 1]))

    base = mf(dT, [189])
    dpos = {c: (args.row - float(band.edge(c)) if args.row is not None else args.d) for c in cols}
    base_snr = {c: max(at(S, c, dpos.get(c, args.d)) for S in base.values()) for c in cols + [189]}
    print(f"{name} [{args.method}] alpha={args.alpha} eta={args.eta} t_off={t_off:.1f}; no injection: "
          + " ".join(f"{c}:{v:+.1f}" for c, v in base_snr.items()), flush=True)
    for ell in [float(x) for x in args.ells.split(",")]:
        r, C = IJ.contrast_profile(ell, args.alpha, tg, q)
        snr, h1s = {}, []
        for c in cols:
            maps = mf(IJ.inject(dT, np.zeros_like(dT[0]), tc, O, [(band.edge(c) + dpos[c], c)],
                                r, tg, C, args.eta), [c, 189])
            snr[c] = max(at(S, c, dpos[c]) for S in maps.values())
            h1s.append(max(at(S, 189, 12) for S in maps.values()))
        h1 = float(np.mean(h1s))
        print(f"  ell={ell:4}: " + " ".join(f"col{c} {v:+5.1f}" for c, v in snr.items())
              + f" | mean {np.mean(list(snr.values())):+.1f} | hole1 {h1:+.1f}", flush=True)
        if sink:
            sink.write(json.dumps({"session": name, "method": args.method, "mask_pins": args.mask_pins, "alpha": args.alpha, "eta": args.eta, "ell": ell,
                                   "snr": snr, "baseline": base_snr, "hole1": h1}) + "\n")
    if sink:
        sink.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
