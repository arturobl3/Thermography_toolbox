"""Lock-in amplitude and phase per hole for the depth-vs-contrast sample (periodic heating).

    .venv/bin/python -m analysis.depth_contrast.lockin d13_lockin3 [--skip-cycles 3] [--harmonics 1,3]

Per pixel, over whole cycles after the first --skip-cycles (start-up transient), every frame:
    T(t) = poly_3(t) + sum_h [a_h cos(2 pi h f t) + b_h sin(2 pi h f t)]
by least squares accumulated frame by frame (the cubic absorbs the slow warm-up of the whole
sample). With a cos + b sin = A cos(w t - phi): phase phi_h = atan2(b_h, a_h), the lag behind
the first lamp switch-on (positive = later); amplitude A_h = sqrt(a_h^2 + b_h^2).

The frequency f is the one the lamps actually ran at, fitted to the ROI-mean oscillation
(scan around the requested period, read from session.txt): frames.csv labels the requested
relay state, and before the 2026-12-09 firmware fix every pattern phase ran up to 20 ms long,
so the real lamp fell behind the labels (2.3 s over d13_lockin3, which smeared its lock-in). The phase does not depend on absorptivity, emissivity or
the lamp pattern (they scale A only), so it is the texture-free observable; a hole changes it
once the thermal diffusion length sqrt(alpha / (pi h f)) reaches the ligament.

Per hole, as for the step curves (contrast.py: same alignment to d10, located spots, the same
null sites): the disc mean minus a plane fitted to the sound face around it, for the phase
(dphi, degrees) and for the amplitude relative to the plane (dA = A / A_sound - 1). The null
sites' robust spread gives z.

Also reported: the instantaneous jump at the lamp switchings (frames 1/30 s apart, too fast for
conduction) relative to A_1, i.e. reflected lamp radiation, which adds an in-phase component.

The JSON also keeps every site's raw values (holes and nulls, before the null median is
taken off) under "raw", so runs at the same period can be averaged (lockin_figure.py).

Outputs: data/figures/depth_contrast/<session>_lockin.json, _lockin.npz (maps), _lockin.png.
"""

from __future__ import annotations

import argparse
import json
import math
import sys

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from analysis.depth_contrast.contrast import (DATA, HALO_MM, WIN_MM, _euclid, align, geometry,  # noqa: E402
                                              sites)

OUT = DATA / "figures" / "depth_contrast"
DIAMS = (3.0, 2.0, 1.0, 0.5)


def requested_period(name: str) -> float | None:
    """Pattern period from session.txt's illum line (square:P:D:T or train:ON:OFF:N)."""
    for line in open(DATA / name / "session.txt"):
        if line.startswith("illum:"):
            parts = line.split(":", 1)[1].strip().split(":")
            if parts[0] == "square" and len(parts) == 4:
                return float(parts[1])
            if parts[0] == "train" and len(parts) == 4:
                return float(parts[1]) + float(parts[2])
    return None


def schedule(fr: pd.DataFrame, name: str):
    t = fr.time_s.to_numpy()
    lamp = fr.lamp_on.to_numpy()
    ons = np.where(np.diff(lamp) == 1)[0] + 1
    offs = np.where(np.diff(lamp) == -1)[0] + 1
    P = requested_period(name) or float(np.median(np.diff(t[ons])))
    return t, ons, offs, P


def true_period(tt: np.ndarray, y: np.ndarray, P: float) -> float:
    """Period maximising the fundamental's amplitude in the ROI-mean signal (cubic detrend)."""
    u = (tt - tt.mean()) / (tt.max() - tt.min())
    base = np.stack([np.ones_like(u), u, u * u, u ** 3], 1)

    def amp(per):
        w = 2 * math.pi * tt / per
        X = np.column_stack([base, np.cos(w), np.sin(w)])
        c = np.linalg.lstsq(X, y, rcond=None)[0]
        return math.hypot(c[4], c[5])
    grid = P * (1 + np.linspace(-0.02, 0.02, 401))
    a = np.array([amp(p) for p in grid])
    k = int(np.clip(np.argmax(a), 1, len(grid) - 2))
    d = 0.5 * (a[k - 1] - a[k + 1]) / (a[k - 1] - 2 * a[k] + a[k + 1])
    return float(grid[k] + d * (grid[1] - grid[0]))


def accumulate(name: str, roi, skip: int, harmonics):
    d = DATA / name
    fr = pd.read_csv(d / "frames.csv").set_index("frame")
    nums = sorted(int(p.stem) for p in (d / "calibrated").iterdir())
    fr = fr.loc[nums]
    t, ons, offs, P_req = schedule(fr, name)
    t_on = t[ons[0]]
    r0, r1, c0, c1 = roi
    # pass 1: ROI mean per frame over the pattern, for the true lamp period
    span = (t >= t_on) & (t < t_on + len(ons) * P_req)
    ymean = np.array([np.fromfile(d / "calibrated" / f"{n}.bin", np.uint16).reshape(512, 640)[r0:r1, c0:c1].mean()
                      for n, keep in zip(nums, span) if keep])
    P = true_period(t[span] - t_on, ymean, P_req)
    f0 = 1.0 / P
    t0, t1 = t_on + skip * P, t_on + len(ons) * P          # whole cycles only
    npar = 4 + 2 * len(harmonics)
    XtX = np.zeros((npar, npar))
    XtY = np.zeros((npar, (r1 - r0) * (c1 - c0)))
    tm, ts = 0.5 * (t0 + t1), 0.5 * (t1 - t0)
    jumps_on, jumps_off = [], []
    prev = None
    switch_on, switch_off = set(ons.tolist()), set(offs.tolist())
    for i, n in enumerate(nums):
        ti = t[i]
        near = i in switch_on or i in switch_off
        if not (t0 <= ti < t1) and not near:
            prev = None
            continue
        im = np.fromfile(d / "calibrated" / f"{n}.bin", np.uint16).reshape(512, 640)[r0:r1, c0:c1].astype(np.float64)
        if near and prev is not None and t0 <= ti < t1:
            (jumps_on if i in switch_on else jumps_off).append(im - prev)
        prev = im
        if not (t0 <= ti < t1):
            continue
        u = (ti - tm) / ts
        x = [1.0, u, u * u, u ** 3]
        for h in harmonics:
            w = 2 * math.pi * h * f0 * (ti - t_on)
            x += [math.cos(w), math.sin(w)]
        x = np.array(x)
        XtX += np.outer(x, x)
        XtY += np.outer(x, im.ravel())
    coef = np.linalg.solve(XtX, XtY)
    shape = (r1 - r0, c1 - c0)
    out = {}
    for k, h in enumerate(harmonics):
        a, b = coef[4 + 2 * k], coef[5 + 2 * k]
        out[h] = (np.hypot(a, b).reshape(shape), np.arctan2(b, a).reshape(shape))
    J = {"on": np.mean(jumps_on, 0) if jumps_on else None, "off": np.mean(jumps_off, 0) if jumps_off else None}
    meta = {"period_s": P, "period_requested_s": P_req, "cycles": len(ons), "skip": skip, "fit_s": [t0 - t_on, t1 - t_on],
            "n_jumps": [len(jumps_on), len(jumps_off)]}
    return out, J, meta


def rel_phase_deg(ph, face):
    """Phase in degrees relative to the face's circular mean, wrapped to +-180 (no unwrapping)."""
    z0 = np.exp(1j * ph[face]).mean()
    return np.degrees(np.angle(np.exp(1j * (ph - np.angle(z0)))))


def site_value(site, img, bgmask, grid, sc):
    yy, xx = grid
    r, c = site["rc"]
    dd = np.hypot(yy - r, xx - c)
    disc = dd <= max(0.7 * site["a_px"], 1.0)
    win = bgmask & (dd < WIN_MM * sc)
    if site["kind"] == "null":
        win &= dd > (site["a_px"] + HALO_MM * sc)
    A = np.stack([np.ones(win.sum()), yy[win] - r, xx[win] - c], 1)
    coef, *_ = np.linalg.lstsq(A, img[win], rcond=None)
    return float(img[disc].mean()), float(coef[0])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("session")
    ap.add_argument("--skip-cycles", type=int, default=3)
    ap.add_argument("--harmonics", default="1,3")
    args = ap.parse_args(argv)
    hs = tuple(int(h) for h in args.harmonics.split(","))

    al = align(args.session)
    h0, i0, o0, sc = geometry(offsets=False)
    P0 = np.array([h["new_px"] for h in h0])
    pad = int(WIN_MM * sc) + 4
    roi = (max(0, int(P0[:, 0].min()) - pad), min(512, int(P0[:, 0].max()) + pad),
           max(0, int(P0[:, 1].min()) - pad), min(640, int(P0[:, 1].max()) + pad))
    S0, *_ = sites(h0, i0, o0, sc, roi)
    move = _euclid(al)
    nulls = [[float(v) for v in move(np.array(x["rc"]))] for x in S0 if x["kind"] == "null" and x["diameter_mm"] == 3.0]
    holes, inner, outer, sc = geometry(al)
    S, bgmask, face, grid = sites(holes, inner, outer, sc, roi, nulls=nulls)
    print(f"{args.session}: aligned to {al['ref']}: rotation {al['theta_deg']:+.3f} deg, rms {al['rms_px']:.2f} px")

    maps, J, meta = accumulate(args.session, roi, args.skip_cycles, hs)
    A1 = maps[hs[0]][0]
    refl = {}
    for k in ("on", "off"):
        if J[k] is not None:
            refl[k] = float(np.median(J[k][face]) / np.median(A1[face]))
    print(f"  period {meta['period_s']:.4f} s (requested {meta['period_requested_s']:g} s) x {meta['cycles']} cycles, fitted {meta['fit_s'][0]:.0f}-"
          f"{meta['fit_s'][1]:.0f} s; median A1 on the face {np.median(A1[face]):.2f} DN; "
          f"switching jump / A1: on {refl.get('on', float('nan')):+.3f}, off {refl.get('off', float('nan')):+.3f}")

    res = {"session": args.session, "align": al, "roi": roi, **meta, "jump_over_A1": refl, "harmonics": {}}
    for h in hs:
        A, ph = maps[h]
        ph_deg = rel_phase_deg(ph, face)
        rows = []
        vals = []
        for s in S:
            pa, pb = site_value(s, ph_deg, bgmask, grid, sc)
            aa, ab = site_value(s, A, bgmask, grid, sc)
            vals.append((s, pa - pb, aa / ab - 1.0 if ab > 0 else np.nan))
        for D in DIAMS:
            N = np.array([(v[1], v[2]) for v in vals if v[0]["kind"] == "null" and v[0]["diameter_mm"] == D])
            med = np.median(N, 0)
            sig = 1.4826 * np.median(np.abs(N - med), 0)
            for s, dphi, dA in vals:
                if s["kind"] != "hole" or s["diameter_mm"] != D:
                    continue
                rows.append({"id": s["id"], "D": D, "ligament": s["ligament_mm"], "through": s["through"],
                             "dphi_deg": dphi - med[0], "z_phi": (dphi - med[0]) / sig[0],
                             "dA": dA - med[1], "z_A": (dA - med[1]) / sig[1],
                             "sigma_phi_deg": sig[0], "sigma_A": sig[1]})
        res["harmonics"][h] = rows
        res.setdefault("raw", {})[h] = [{"id": v[0]["id"], "kind": v[0]["kind"], "D": v[0]["diameter_mm"],
                                         "ligament": v[0]["ligament_mm"], "through": v[0]["through"],
                                         "dphi_deg": v[1], "dA": v[2]} for v in vals]
        print(f"  harmonic {h} (f = {h / meta['period_s']:.3f} Hz):")
        for x in sorted(rows, key=lambda x: (-x["D"], x["ligament"])):
            lig = "thru" if x["through"] else f"{x['ligament']:.2f}"
            print(f"    {x['id']:8} D {x['D']:3g} lig {lig:>5}  dphi {x['dphi_deg']:+7.2f} deg (z {x['z_phi']:+6.1f})"
                  f"   dA {100 * x['dA']:+7.2f} % (z {x['z_A']:+6.1f})")
    json.dump(res, open(OUT / f"{args.session}_lockin.json", "w"), indent=1)
    np.savez_compressed(OUT / f"{args.session}_lockin.npz", roi=np.array(roi), face=face,
                        **{f"A{h}": maps[h][0] for h in hs}, **{f"phi{h}": maps[h][1] for h in hs})

    r0, r1, c0, c1 = roi
    ext = (c0 - 0.5, c1 - 0.5, r1 - 0.5, r0 - 0.5)
    fig, axes = plt.subplots(len(hs), 2, figsize=(15, 2.9 * len(hs)), squeeze=False)
    from matplotlib.patches import Circle
    for i, h in enumerate(hs):
        A, ph = maps[h]
        ph_deg = rel_phase_deg(ph, face)
        for j, (img, lab) in enumerate(((ph_deg, f"phase {h}f (deg, lag +, vs face mean)"), (A / np.median(A[face]), f"amplitude {h}f / face median"))):
            img = np.where(face, img, np.nan)
            v = img[face & bgmask]
            lo, hi = np.nanpercentile(v, [1, 99])
            pad_ = 0.6 * (hi - lo)
            ax = axes[i, j]
            im = ax.imshow(img, cmap="RdBu_r", vmin=lo - pad_, vmax=hi + pad_, extent=ext, interpolation="nearest")
            for hh in holes:
                r, c = hh["new_px"]
                ax.add_patch(Circle((c, r), hh["diameter_mm"] / 2 * sc, fill=False, lw=0.5, ec="0.2",
                                    ls="-" if hh["through"] else (0, (2, 1.5))))
            ax.set_xticks([]), ax.set_yticks([])
            ax.set_title(lab, fontsize=9)
            fig.colorbar(im, ax=ax, fraction=0.02, pad=0.01)
    fig.suptitle(f"{args.session}: lock-in at period {meta['period_s']:.2f} s, cycles {args.skip_cycles + 1}..{meta['cycles']}",
                 fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / f"{args.session}_lockin.png", dpi=140)
    print(OUT / f"{args.session}_lockin.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
