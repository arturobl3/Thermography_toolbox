"""One pre-set time window per hole, heating rise plus mirrored cooling, over several step heats.

    .venv/bin/python -m analysis.depth_contrast.window d10_cont240 d11_cont240 d12_cont240

The per-hole curves (contrast.py) are noisiest exactly where the small and shallow holes
peak, in the first seconds, and figure.py's maximum over ~50 bins lets that noise pick its
best bin. Here every hole gets one window fixed in advance from where it should peak, and
two independent copies of its early signal are averaged in it:

  heating   C_h(tau) = e(tau) / S(tau), tau = time from lamp-on
  cooling   C_c(tau) = (e_lin(t_off + tau) - e(t_off + tau)) / S(tau), tau = time from lamp-off

e = hole disc - sound plane (DN, contrast.py's signal_dn - sound_dn), S = the sound rise during
heating at the same tau, e_lin = a straight line fitted to e over the last 90 s of heating and
carried into the cooling. Conduction is linear, so switching the lamps off adds a negative
step: in the first tens of seconds after lamp-off the excess falls by the same E(tau) by which
it rose after lamp-on. Each window is [t_pk / 2, 2 t_pk] with t_pk = TIME_SCALE x the model's
peak time for the hole's diameter and measured ligament (MODEL_TPEAK); TIME_SCALE = 0.5 is what
the 3 mm holes show (measured peak times 0.48-0.56 x the model's).

Null sites (the same points of the sample in every run, see contrast.py) go through the same
windows: the robust spread of their window means is the noise of each hole's estimate,
texture included. Detection: z > Z_DET, one pre-set test per hole.

Outputs: data/figures/depth_contrast/window_<d10+d11+...>.json and .png.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

DIR = Path(__file__).resolve().parents[2] / "data" / "figures" / "depth_contrast"

# physics.HoleModel (alpha 0.25 mm^2/s, tip 118 deg, flux shape fitted on c10_cont290; 2026-12-06):
# time of peak contrast (s) under a step, per diameter, at ligaments 0.25 ... 2.0 mm
MODEL_ELL = [0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 2.5]
MODEL_TPEAK = {3.0: [10.1, 17.9, 26.8, 35.3, 49.9, 62.5, 76.0],
               2.0: [5.7, 11.9, 19.7, 28.5, 44.5, 58.2, 71.4],
               1.0: [2.7, 6.7, 13.0, 22.3, 38.5, 54.2, 68.4],
               0.5: [1.5, 4.7, 10.2, 18.1, 36.5, 51.8, 66.5]}
TIME_SCALE = 0.5
TREND_S = 90.0          # late-heating span for the excess trend carried into the cooling
OFF_GLOW_S = 0.5        # first cooling bin left out (lamp filament afterglow)
Z_DET = 3.0
DIAMS = (3.0, 2.0, 1.0, 0.5)


def t_peak(D: float, ell: float) -> float:
    return TIME_SCALE * float(np.interp(ell, MODEL_ELL, MODEL_TPEAK[D]))


def copies(run: dict, site: dict):
    """(tau, C_h, w_h), (tau, C_c, w_c): heating and mirrored-cooling contrast per bin."""
    t = np.array(run["t"])
    t_off = run["t_off"]
    w = np.array(run["counts"], float)
    e = np.array(site["signal_dn"]) - np.array(site["sound_dn"])
    S = np.array(site["sound_dn"])
    h = t < t_off
    c = t > t_off + OFF_GLOW_S
    late = h & (t > t_off - TREND_S)
    p = np.polyfit(t[late], e[late], 1)
    tau_c = t[c] - t_off
    th, Sh = t[h], S[h]
    ok = Sh > 1.0
    S_at = np.exp(np.interp(np.log(tau_c), np.log(th[ok]), np.log(Sh[ok])))
    Ch = np.where(ok, e[h] / np.where(ok, Sh, 1.0), np.nan)
    Cc = (np.polyval(p, t[c]) - e[c]) / S_at
    return (th, Ch, w[h]), (tau_c, Cc, w[c])


def wmean(tau, C, w, lo, hi):
    m = (tau >= lo) & (tau <= hi) & np.isfinite(C)
    if not m.any():                       # window narrower than the bins: the nearest bin
        k = int(np.argmin(np.abs(np.log(np.maximum(tau, 1e-3)) - np.log(np.sqrt(lo * hi)))))
        return float(C[k])
    return float((C[m] * w[m]).sum() / w[m].sum())


def estimate(runs, site_idx, lo, hi):
    """Window means: heating copy, cooling copy (each averaged over runs) and both together."""
    H, Cc = [], []
    for r in runs:
        (th, ch, wh), (tc, cc, wc) = copies(r, r["sites"][site_idx])
        H.append(wmean(th, ch, wh, lo, hi))
        Cc.append(wmean(tc, cc, wc, lo, hi))
    return float(np.mean(H)), float(np.mean(Cc)), float(np.mean(H + Cc))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sessions", nargs="+")
    args = ap.parse_args(argv)
    runs = [json.load(open(DIR / f"{s}_contrast.json")) for s in args.sessions]
    ids = [x["id"] for x in runs[0]["sites"]]
    for r in runs[1:]:
        if [x["id"] for x in r["sites"]] != ids:
            raise SystemExit(f"{r['session']}: sites differ; rerun contrast.py")
    sites = runs[0]["sites"]
    rows = []
    for k, h in enumerate(sites):
        if h["kind"] != "hole" or h["through"]:
            continue
        D, ell = h["diameter_mm"], h["ligament_mm"]
        tp = t_peak(D, ell)
        lo, hi = tp / 2, 2 * tp
        est = estimate(runs, k, lo, hi)
        nulls = np.array([estimate(runs, j, lo, hi) for j, s in enumerate(sites)
                          if s["kind"] == "null" and s["diameter_mm"] == D])
        med = np.median(nulls, 0)
        sig = 1.4826 * np.median(np.abs(nulls - med), 0)
        z = (np.array(est) - med) / sig
        rows.append({"id": h["id"], "D": D, "ligament": ell, "window_s": [round(lo, 2), round(hi, 2)],
                     "C_heat": est[0] - med[0], "C_cool": est[1] - med[1], "C": est[2] - med[2],
                     "sigma_heat": sig[0], "sigma_cool": sig[1], "sigma": sig[2],
                     "z_heat": z[0], "z_cool": z[1], "z": z[2], "detected": bool(z[2] > Z_DET),
                     "n_null": len(nulls)})
    name = "window_" + "+".join(s.split("_")[0] for s in args.sessions)
    json.dump({"sessions": args.sessions, "time_scale": TIME_SCALE, "z_det": Z_DET, "rows": rows},
              open(DIR / f"{name}.json", "w"), indent=1)

    fig, ax = plt.subplots(1, 2, figsize=(13, 5), dpi=110)
    mk = {3.0: "o", 2.0: "s", 1.0: "^", 0.5: "D"}
    cols = {3.0: "#257de0", 2.0: "#00a383", 1.0: "#e08a00", 0.5: "#d64f8a"}
    for D in DIAMS:
        R = sorted([x for x in rows if x["D"] == D], key=lambda x: x["ligament"])
        L = [x["ligament"] for x in R]
        ax[0].plot(L, [x["z"] for x in R], "-", color=cols[D], lw=0.8, alpha=0.5)
        ax[1].errorbar(L, [100 * x["C"] for x in R], yerr=[100 * x["sigma"] for x in R], fmt="none",
                       ecolor=cols[D], elinewidth=0.8, alpha=0.6)
        for x in R:
            kw = dict(color=cols[D], ms=7, mfc=cols[D] if x["detected"] else "none")
            ax[0].plot(x["ligament"], x["z"], mk[D], **kw)
            ax[1].plot(x["ligament"], 100 * x["C"], mk[D], **kw)
        ax[0].plot([], [], mk[D], color=cols[D], label=f"{D:g} mm")
    ax[0].axhline(Z_DET, color="0.4", ls="--", lw=0.8)
    ax[0].set_ylabel("z (window contrast / null spread)")
    ax[0].set_yscale("symlog", linthresh=5)
    ax[1].axhline(0, color="0.6", lw=0.6)
    ax[1].set_ylabel("window contrast (%), ±1σ from the null sites")
    for a in ax:
        a.set_xlabel("measured ligament (mm)")
        a.grid(alpha=0.3)
    ax[0].legend()
    fig.suptitle(f"{' + '.join(args.sessions)}: contrast in a pre-set window per hole "
                 f"(heating + mirrored cooling, {len(runs)} runs); filled = z > {Z_DET:g}", fontsize=10)
    fig.tight_layout()
    fig.savefig(DIR / f"{name}.png")
    print(f"{'id':8} {'D':>3} {'lig':>5} {'window s':>12} | {'heat C%':>7} {'z':>5} | {'cool C%':>7} {'z':>5} | "
          f"{'both C%':>7} {'sigma':>5} {'z':>5}")
    for x in sorted(rows, key=lambda x: (-x["D"], x["ligament"])):
        print(f"{x['id']:8} {x['D']:3g} {x['ligament']:5.2f} {x['window_s'][0]:5.1f}-{x['window_s'][1]:5.1f} | "
              f"{100 * x['C_heat']:7.2f} {x['z_heat']:5.1f} | {100 * x['C_cool']:7.2f} {x['z_cool']:5.1f} | "
              f"{100 * x['C']:7.2f} {100 * x['sigma']:5.2f} {x['z']:5.1f} {'DET' if x['detected'] else ''}")
    print(DIR / f"{name}.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
