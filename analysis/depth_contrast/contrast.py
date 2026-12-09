"""Per-hole thermal contrast curves for the depth-vs-contrast sample.

    .venv/bin/python -m analysis.depth_contrast.contrast d10_cont240 [--out data/figures/depth_contrast]

1. The session is averaged into time bins (fine during the heat, coarser in the cooling),
   inside an ROI around the holes; the pre-heat mean is subtracted, giving dT(t) in DN.
2. Each hole's signal is the mean dT over a central disc (0.7 x the hole radius, at least
   1 px) at its registered position (registration_2026-12-08.json), corrected by the hole's
   measured spot offset where spots.py could locate it (spot_offsets.json).
3. Its sound reference is a plane fitted, per time bin, to the face pixels within 8 mm of
   the hole, leaving out every hole's disc plus a 3 mm halo margin and a 1.5 mm strip along
   the ring edges. The plane's value at the hole centre is the local sound rise.
4. Contrast C(t) = (hole - sound) / sound. The same estimator run at hole-free sites on the
   face, inside the holes' angular span (beyond it the lamp gradients are steeper), gives
   the null distribution: its robust spread over sites is the noise of C(t).

The registration was measured on 2026-12-08, before the first heat d10_cont240. Overnight the
ring turned in its mount by about 0.5 deg about its centre (holes moved ~3 px along the arc, the
edges stayed put), so every other session is aligned to d10 first (align()): the hot spots of the
3 mm and 2 mm holes in the 8-20 s rise are matched window by window against d10, and a rotation
about the inner-edge centre is fitted to those shifts and applied to the holes (a translation is
degenerate with it over the holes' short arc, and the edges did not move).

Outputs: <out>/<session>_contrast.json (C(t) per hole and per null site, the time bins,
the lamp-off time) and <session>_contrast.png.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage, optimize

REPO = Path(__file__).resolve().parents[2]
DATA = REPO / "data"
DRILL = REPO / "docs" / "experiments" / "2026-12-06_depth_contrast_drilling"
REG = DRILL / "registration_2026-12-08.json"
SPOTS = DRILL / "spot_offsets.json"         # written by spots.py

LAYOUT_INNER = (-217.80855931, 294.26796281, 359.49506531)   # ring edges in the layout frame (px)
LAYOUT_OUTER = (-223.4961881, 292.4203961, 454.01621332)

REF_SESSION = "d10_cont240"     # heat recorded with the registration (same mount, same afternoon)
ALIGN_T = (8.0, 20.0)           # s after lamp-on: the window whose hot spots are matched
ALIGN_HALF = 14                 # px, half-size of the matching window around each anchor hole

DISC_FRAC = 0.7
HALO_MM = 3.0
EDGE_MM = 1.5
WIN_MM = 8.0

# bin edges in s from lamp-on; the lamp-off time is inserted as an edge
EDGES_HEAT = [0, 0.25, 0.5, 0.75, 1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30, 40, 50, 60, 75, 90,
              105, 120, 140, 160, 180, 200, 220]
EDGES_COOL = [0.5, 1, 2, 3, 5, 7.5, 10, 15, 20, 30, 40, 50, 60, 75, 90, 110, 130, 160, 190, 220, 260, 300,
              350, 400, 450, 500, 560, 620]


def similarity(src: np.ndarray, dst: np.ndarray):
    """Least-squares similarity (complex form) mapping (row, col) src -> dst."""
    zs = src[:, 1] + 1j * src[:, 0]
    zd = dst[:, 1] + 1j * dst[:, 0]
    A = np.stack([zs, np.ones_like(zs)], 1)
    (m, b), *_ = np.linalg.lstsq(A, zd, rcond=None)

    def f(p):
        z = m * (p[1] + 1j * p[0]) + b
        return np.array([z.imag, z.real])
    return f, abs(m)


def geometry(align: dict | None = None, offsets: bool = True):
    """Holes (with "new_px" = position on the camera frame) and edge circles.

    offsets: add the measured spot offsets (spots.py, spot_offsets.json) to the registered
    positions of the holes whose hot spot could be located; the others keep the registration.
    align: {"theta_rad", "t": [dy, dx], "centre": [r, c]} from align(): a rotation about centre,
    then a translation, applied to the positions and the edge circles.
    """
    reg = json.load(open(REG))
    holes = json.load(open(DRILL / "holes_as_drilled.json"))["holes"]
    src = np.array([h["px"] for h in holes], float)
    dst = np.array([reg["holes"][h["id"]] for h in holes], float)
    f, s = similarity(src, dst)
    inner = (*f(np.array(LAYOUT_INNER[:2])), LAYOUT_INNER[2] * s)
    outer = (*f(np.array(LAYOUT_OUTER[:2])), LAYOUT_OUTER[2] * s)
    move = (lambda p: p) if not align else _euclid(align)
    off = json.load(open(SPOTS))["offsets"] if offsets and SPOTS.exists() else {}
    for h in holes:
        p = np.array(reg["holes"][h["id"]], float) + np.array(off.get(h["id"], [0.0, 0.0]))
        h["new_px"] = [float(v) for v in move(p)]
        h["located"] = h["id"] in off
    inner = (*move(np.array(inner[:2])), inner[2])
    outer = (*move(np.array(outer[:2])), outer[2])
    return holes, inner, outer, reg["scale_px_per_mm"]


def _euclid(a: dict):
    th, (ty, tx), (yc, xc) = a["theta_rad"], a["t"], a["centre"]
    c, s = math.cos(th), math.sin(th)

    def f(p):
        y, x = p[0] - yc, p[1] - xc        # image coords (row down, col right)
        return np.array([yc + c * y - s * x + ty, xc + s * y + c * x + tx])
    return f


def _rise(name: str, lo: float, hi: float) -> np.ndarray:
    """Mean frame over [lo, hi) s after lamp-on minus the pre-heat mean, full frame."""
    d = DATA / name
    fr = pd.read_csv(d / "frames.csv").set_index("frame")
    nums = sorted(int(p.stem) for p in (d / "calibrated").iterdir())
    t = fr.time_s
    t0 = t[fr.index[fr.lamp_on == 1][0]]
    load = lambda sel: np.mean([np.fromfile(d / "calibrated" / f"{n}.bin", np.uint16).reshape(512, 640)
                                for n in sel], 0, dtype=np.float64)
    return (load([n for n in nums if lo <= t[n] - t0 < hi])
            - load([n for n in nums if -9.0 <= t[n] - t0 < -0.5]))


def _local_shift(a, b, r, c, h=ALIGN_HALF, m=8):
    """(dy, dx) by which window (r, c) of b is displaced relative to a (normalised least squares)."""
    A = a[r - h:r + h, c - h:c + h]
    A = (A - A.mean()) / A.std()
    Bw = b[r - h - m:r + h + m, c - h - m:c + h + m]

    def cost(p):
        B = ndimage.shift(Bw, (-p[0], -p[1]), order=3)[m:-m, m:-m]
        return float((((B - B.mean()) / B.std() - A) ** 2).mean())
    start = min(((cost((dy, dx)), dy, dx) for dy in range(-5, 6) for dx in range(-5, 6)))
    res = optimize.minimize(cost, [start[1], start[2]], method="Nelder-Mead", options={"xatol": 0.01, "fatol": 1e-7})
    return res.x, res.fun


def align(name: str) -> dict:
    """Rotation about the inner-edge centre taking the d10 hole positions to `name`'s."""
    centre = list(geometry(offsets=False)[1][:2])
    if name == REF_SESSION:
        return {"ref": REF_SESSION, "theta_rad": 0.0, "theta_deg": 0.0, "t": [0.0, 0.0], "centre": centre,
                "rms_px": 0.0, "anchors": {}}
    holes, inner, _, _ = geometry(offsets=False)
    ref, cur = _rise(REF_SESSION, *ALIGN_T), _rise(name, *ALIGN_T)
    anchors = [h for h in holes if h["diameter_mm"] >= 2 and (h["through"] or h["ligament_mm"] < 1.1)]
    P, D = [], []
    for h in anchors:
        r, c = (int(round(v)) for v in h["new_px"])
        d, _ = _local_shift(ref, cur, r, c)
        P.append(h["new_px"])
        D.append(d)
    P, D = np.array(P), np.array(D)
    yc, xc = inner[0], inner[1]
    use = np.ones(len(P), bool)
    for _ in range(3):                                  # least squares, then drop > 1.5 px outliers
        # pure rotation about the ring centre (small angle): d = theta * (x - xc, -(y - yc)).
        # A free translation is degenerate with it over the short arc the holes span, and the
        # edges did not move, so it is left out.
        g = np.stack([P[:, 1] - xc, -(P[:, 0] - yc)], 1)
        th = float((g[use] * D[use]).sum() / (g[use] ** 2).sum())
        ty = tx = 0.0
        res = np.hypot(*(D - th * g).T)
        new = res < 1.5
        if new.sum() < 4 or (new == use).all():
            break
        use = new
    # the linear model's theta has the opposite sign convention of _euclid's rotation
    return {"ref": REF_SESSION, "theta_rad": float(-th), "theta_deg": round(math.degrees(-th), 4),
            "t": [round(float(ty), 3), round(float(tx), 3)], "centre": [float(yc), float(xc)],
            "rms_px": round(float(np.sqrt((res[use] ** 2).mean())), 3),
            "anchors": {h["id"]: {"shift": [round(float(v), 2) for v in d], "resid_px": round(float(e), 2),
                                  "used": bool(u)} for h, d, e, u in zip(anchors, D, res, use)}}


def bin_session(name: str, roi):
    """(times (s from lamp-on, bin means), lamp-off time, dT bins (K, h, w), pre-heat mean)."""
    d = DATA / name
    fr = pd.read_csv(d / "frames.csv").set_index("frame")
    nums = sorted(int(p.stem) for p in (d / "calibrated").iterdir())
    fr = fr.loc[nums]
    lamp = fr.lamp_on.to_numpy()
    on = np.where(lamp == 1)[0]
    t = fr.time_s.to_numpy()
    t_on = t[on[0]]
    t_off = t[on[-1] + 1] - t_on
    edges = [e for e in EDGES_HEAT if e < t_off - 1e-6] + [t_off] + [t_off + e for e in EDGES_COOL]
    edges = np.array([e for e in edges if e <= t[-1] - t_on + 1e-6])
    tt = t - t_on
    k = np.searchsorted(edges, tt, side="right") - 1          # bin index; -1 = pre-heat
    r0, r1, c0, c1 = roi
    K = len(edges) - 1
    acc = np.zeros((K, r1 - r0, c1 - c0))
    cnt = np.zeros(K)
    tsum = np.zeros(K)
    pre = np.zeros((r1 - r0, c1 - c0))
    npre = 0
    for n, ki, ti in zip(nums, k, tt):
        if ki >= K:
            continue
        im = np.fromfile(d / "calibrated" / f"{n}.bin", np.uint16).reshape(512, 640)[r0:r1, c0:c1]
        if ti < -0.5:                                  # pre-heat, away from the switch
            pre += im
            npre += 1
        elif ki >= 0:
            acc[ki] += im
            cnt[ki] += 1
            tsum[ki] += ti
    good = cnt > 0
    pre /= npre
    dT = acc[good] / cnt[good][:, None, None] - pre
    return tsum[good] / cnt[good], float(t_off), dT, pre, cnt[good]


def sites(holes, inner, outer, sc, roi, nulls=None):
    """Hole sites plus null sites (hole-free face points), each with disc and plane-fit masks.

    nulls: null-site positions to use instead of drawing them (so that every session measures
    the same points of the sample: draw them on the unaligned geometry, then move them).
    """
    r0, r1, c0, c1 = roi
    yy, xx = np.mgrid[r0:r1, c0:c1].astype(float)
    ri = np.hypot(yy - inner[0], xx - inner[1])
    ro = np.hypot(yy - outer[0], xx - outer[1])
    face = (ri > inner[2] + EDGE_MM * sc) & (ro < outer[2] - EDGE_MM * sc)
    keep_out = np.zeros_like(face)
    for h in holes:
        r, c = h["new_px"]
        keep_out |= np.hypot(yy - r, xx - c) < (h["diameter_mm"] / 2 + HALO_MM) * sc
    bgmask = face & ~keep_out
    out = []
    for h in holes:
        out.append({"kind": "hole", "id": h["id"], "diameter_mm": h["diameter_mm"], "ligament_mm": h["ligament_mm"],
                    "through": h["through"], "rc": h["new_px"], "a_px": h["diameter_mm"] / 2 * sc})
    # null sites: face points at least (3 mm + halo) from every hole, on a grid
    rng = np.random.default_rng(0)
    cand = np.argwhere(bgmask)
    rng.shuffle(cand)
    phis = [math.atan2(h["new_px"][1] - inner[1], h["new_px"][0] - inner[0]) for h in holes]
    phi_lo, phi_hi = min(phis), max(phis)
    given = nulls is not None
    nulls = [tuple(n) for n in nulls] if given else []
    for r, c in ([] if given else cand):
        R, C = r + r0, c + c0
        if not face[r, c]:
            continue
        d_holes = min(np.hypot(R - h["new_px"][0], C - h["new_px"][1]) - (h["diameter_mm"] / 2 + HALO_MM) * sc
                      for h in holes)
        if d_holes < 1.5 * sc:
            continue
        if any(np.hypot(R - n[0], C - n[1]) < 3 * sc for n in nulls):
            continue
        dist_i = np.hypot(R - inner[0], C - inner[1]) - inner[2]
        dist_o = outer[2] - np.hypot(R - outer[0], C - outer[1])
        if min(dist_i, dist_o) < 5 * sc:                 # like the holes: away from the edges
            continue
        phi = math.atan2(C - inner[1], R - inner[0])     # inside the holes' angular span only:
        if not (phi_lo <= phi <= phi_hi):                # beyond it the lamp gradients are steeper
            continue
        nulls.append((R, C))
    for i, (R, C) in enumerate(nulls):
        for D in (3.0, 2.0, 1.0, 0.5):
            out.append({"kind": "null", "id": f"N{i}-D{D:g}", "diameter_mm": D, "ligament_mm": None,
                        "through": False, "rc": [float(R), float(C)], "a_px": D / 2 * sc})
    return out, bgmask, face, (yy, xx)


def measure(site, dT, bgmask, grid, sc):
    yy, xx = grid
    r, c = site["rc"]
    d = np.hypot(yy - r, xx - c)
    disc = d <= max(DISC_FRAC * site["a_px"], 1.0)
    win = bgmask & (d < WIN_MM * sc)
    if site["kind"] == "null":                         # the null's own disc + halo is not background
        win &= d > (site["a_px"] + HALO_MM * sc)
    A = np.stack([np.ones(win.sum()), yy[win] - r, xx[win] - c], 1)
    sig = dT[:, disc].mean(1)
    coef, *_ = np.linalg.lstsq(A, dT[:, win].T, rcond=None)
    snd = coef[0]
    return sig, snd


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("session")
    ap.add_argument("--out", type=Path, default=DATA / "figures" / "depth_contrast")
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    al = align(args.session)
    h0, i0, o0, sc = geometry(offsets=False)
    P0 = np.array([h["new_px"] for h in h0])
    pad = int(WIN_MM * sc) + 4
    roi = (max(0, int(P0[:, 0].min()) - pad), min(512, int(P0[:, 0].max()) + pad),
           max(0, int(P0[:, 1].min()) - pad), min(640, int(P0[:, 1].max()) + pad))
    # null sites drawn once on the d10 geometry, then moved with the sample
    S0, *_ = sites(h0, i0, o0, sc, roi)
    move = _euclid(al)
    nulls = [move(np.array(x["rc"])) for x in S0 if x["kind"] == "null" and x["diameter_mm"] == 3.0]
    holes, inner, outer, sc = geometry(al)
    print(f"{args.session}: aligned to {al['ref']}: rotation {al['theta_deg']:+.3f} deg, "
          f"shift ({al['t'][0]:+.2f}, {al['t'][1]:+.2f}) px, rms {al['rms_px']:.2f} px over "
          f"{sum(a['used'] for a in al['anchors'].values())}/{len(al['anchors'])} anchors")
    tc, t_off, dT, pre, counts = bin_session(args.session, roi)
    S, bgmask, face, grid = sites(holes, inner, outer, sc, roi, nulls=[[float(v) for v in n] for n in nulls])
    res = []
    for s in S:
        sig, snd = measure(s, dT, bgmask, grid, sc)
        C = sig / np.where(snd > 1.0, snd, np.nan) - 1.0
        res.append({**s, "signal_dn": sig.round(3).tolist(), "sound_dn": snd.round(3).tolist(),
                    "C": [None if not math.isfinite(v) else round(float(v), 6) for v in C]})
    json.dump({"session": args.session, "t": tc.round(4).tolist(), "t_off": t_off, "counts": counts.tolist(),
               "roi": roi, "scale_px_per_mm": sc, "align": al, "sites": res}, open(args.out / f"{args.session}_contrast.json", "w"))
    print(f"{args.session}: {len(tc)} bins, lamp off at {t_off:.1f} s, {sum(s['kind'] == 'null' for s in S) // 4} null sites")
    return 0


if __name__ == "__main__":
    sys.exit(main())
