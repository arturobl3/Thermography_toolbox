"""Would a longer lock-in period (60 s, 120 s) reach the 2.9 mm ligaments? Model vs measurement.

    .venv/bin/python -m analysis.depth_contrast.lockin_model

physics.HoleModel (axisymmetric slab with a drilled hole, 118 deg drill point; ligament measured
to the tip as in the probe sheet; slab 5.48 mm = mean sheet thickness; losses H = h/k = 0.033/mm
on both faces, h ~ 10 W/m2K, k ~ 0.3 W/mK) is driven by the same square waves the lamps ran (50 %
duty, cycles and skipped start-up cycles as in the runs) and analysed like lockin.py: cubic
trend + fundamental over whole cycles, phase lag over the hole (disc average) minus far field.

Calibration on the measured 30 s and 10 s phase contrasts of the 3 mm and 2 mm holes (from the
averaged maps, lockin_curves.hole_rows; D2-s2 left out): diffusivity alpha on a grid and, per
alpha, one least-squares factor eta for everything the model leaves out (optics blur, the disc
and background of the map). Then the 60 s and 120 s phase contrasts of the undetected 2.9 mm
holes are predicted and divided by the measured 30 s phase noise of the averaged maps.

Outputs: data/figures/depth_contrast/lockin_model.png, lockin_model.json
"""

from __future__ import annotations

import json
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from analysis.depth_contrast.lockin import OUT  # noqa: E402
from analysis.depth_contrast.lockin_curves import hole_rows  # noqa: E402
from analysis.depth_contrast.step_curves import OUTLIER  # noqa: E402
from analysis.physics import HoleModel  # noqa: E402

L_SHEET = 5.48
H_LOSS = 0.033
TIP = 118.0
T0 = 10.0                                   # lamp pattern starts 10 s into the recording
PROTOCOL = {10.0: (29, 2), 30.0: (10, 1), 60.0: (10, 1), 120.0: (7, 1)}     # period: (cycles, skipped)
ALPHAS = (0.2, 0.25, 0.3, 0.35, 0.4, 0.5, 0.6)
SESSIONS = ("d15_lockin30", "d18_lockin30", "d14_lockin10", "d16_lockin10")


def lockin(t, y, P, t_lo, t_hi):
    k = (t >= t_lo) & (t < t_hi)
    tt, w = t[k] - t_lo, 2 * np.pi / P
    X = np.column_stack([np.ones_like(tt), tt, tt**2, tt**3, np.cos(w * (tt + t_lo - T0)), np.sin(w * (tt + t_lo - T0))])
    c = np.linalg.lstsq(X, y[k], rcond=None)[0]
    return np.hypot(c[4], c[5]), np.degrees(np.arctan2(c[5], c[4]))


def simulate(D, ell, alpha, P, a=None):
    """(phase lag contrast deg, amplitude contrast %) of a hole under the run's square wave."""
    n, skip = PROTOCOL[P]
    iv = [(T0 + i * P, T0 + i * P + P / 2) for i in range(n)]
    t = np.arange(0.0, T0 + n * P + 1e-9, 0.1)
    m = HoleModel(ell=ell, alpha=alpha, H_front=H_LOSS, H_back=H_LOSS, L=L_SHEET, a=a or D / 2, tip_deg=TIP)
    hole, far = m.front(t, iv)
    lo, hi = T0 + skip * P, T0 + n * P
    Ah, ph = lockin(t, hole, P, lo, hi)
    Af, pf = lockin(t, far, P, lo, hi)
    return (ph - pf + 180) % 360 - 180, 100 * (Ah / Af - 1)


def main() -> int:
    _, rows = hole_rows(list(SESSIONS))
    meas = [r for r in rows if r["quantity"] == "phase" and r["D"] in (3.0, 2.0) and r["id"] != OUTLIER]
    sigma30 = {D: next(r["sigma"] for r in rows if r["quantity"] == "phase" and r["period_s"] == 30.0 and r["D"] == D)
               for D in (3.0, 2.0)}
    cache = {}

    def model(D, ell, al, P, a=None):
        key = (D, round(ell, 3), al, P, a)
        if key not in cache:
            cache[key] = simulate(D, ell, al, P, a)
        return cache[key]

    fits = []
    for al in ALPHAS:
        m = np.array([model(r["D"], r["ligament_mm"], al, r["period_s"])[0] for r in meas])
        y = np.array([r["value"] for r in meas])
        eta = float(m @ y / (m @ m))
        rms = float(np.sqrt(np.mean((eta * m - y) ** 2)))
        fits.append({"alpha": al, "eta": eta, "rms_deg": rms})
        print(f"alpha {al:.2f} mm2/s: eta {eta:.2f}, rms {rms:.2f} deg")
    best = min(fits, key=lambda f: f["rms_deg"])
    al, eta = best["alpha"], best["eta"]
    print(f"best: alpha {al} eta {eta:.2f} rms {best['rms_deg']:.2f} deg")

    deep = sorted({(r["D"], r["ligament_mm"], r["id"]) for r in meas if r["ligament_mm"] > 1.9})
    pred = []
    for D, ell, hid in deep:
        for P in (10.0, 30.0, 60.0, 120.0):
            for a_lab, a in (("nominal", None), ("opening", {3.0: 1.91, 2.0: 1.14}[D])):
                for f in (best, *[f for f in fits if f is not best and abs(f["rms_deg"] - best["rms_deg"]) < 0.25 * best["rms_deg"]]):
                    ph, amp = model(D, ell, f["alpha"], P, a)
                    pred.append({"id": hid, "D": D, "ligament_mm": ell, "period_s": P, "radius": a_lab,
                                 "alpha": f["alpha"], "phase_deg": f["eta"] * ph, "amp_pct": f["eta"] * amp,
                                 "z30": f["eta"] * ph / sigma30[D]})
    for p in pred:
        if p["alpha"] == al:
            mes = next((r["value"] for r in meas if r["id"] == p["id"] and r["period_s"] == p["period_s"]), None)
            print(f"{p['id']} lig {p['ligament_mm']:.2f} P {p['period_s']:>5g} s ({p['radius']:7s}): model "
                  f"{p['phase_deg']:+.2f} deg (z {p['z30']:+.1f} at the 30 s noise)"
                  + (f", measured {mes:+.2f}" if mes is not None else ""))
    json.dump({"fits": fits, "best": best, "sigma30_deg": sigma30, "predictions": pred,
               "measured": [{k: r[k] for k in ("id", "D", "ligament_mm", "period_s", "value", "sigma")} for r in meas]},
              open(OUT / "lockin_model.json", "w"), indent=1)

    # figure: phase vs ligament, measured (10, 30 s) and model (10, 30, 60, 120 s), 3 and 2 mm
    L = np.linspace(0.2, 3.0, 15)
    fig, axes = plt.subplots(1, 2, figsize=(13, 5), sharey=True)
    cols = {10.0: "#f47230", 30.0: "#257de0", 60.0: "#00b894", 120.0: "#7b5ea7"}
    for ax, D in zip(axes, (3.0, 2.0)):
        for P, c in cols.items():
            ax.plot(L, [eta * model(D, x, al, P)[0] for x in L], color=c, lw=2, label=f"model {P:g} s")
            R = [r for r in meas if r["D"] == D and r["period_s"] == P]
            if R:
                ax.errorbar([r["ligament_mm"] for r in R], [r["value"] for r in R], yerr=[2 * r["sigma"] for r in R],
                            fmt="o", color=c, mec="white", ms=8, label=f"measured {P:g} s")
        ax.axhline(0, color="#666666", ls="--", lw=1)
        ax.axhspan(-3 * sigma30[D], 3 * sigma30[D], color="#e6e6e6", zorder=0, label="±3σ (30 s maps)")
        ax.set_title(f"{D:g} mm holes", loc="left", fontweight="bold")
        ax.set_xlabel("ligament (mm)")
        ax.grid(color="#e6e6e6")
    axes[0].set_ylabel("phase lag contrast (deg)")
    axes[1].legend(fontsize=9, ncol=2)
    fig.suptitle(f"lock-in phase contrast: hole model (alpha {al} mm²/s, x{eta:.2f}) fitted to the 10 s + 30 s data, "
                 "predicted at 60 s and 120 s", fontsize=11)
    fig.tight_layout()
    fig.savefig(OUT / "lockin_model.png", dpi=150)
    print(OUT / "lockin_model.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
