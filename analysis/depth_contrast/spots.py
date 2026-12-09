"""Where each drilled hole actually is: offsets of the visible hot spots from the registered layout.

    .venv/bin/python -m analysis.depth_contrast.spots d10_cont240 d11_cont240 d12_cont240

The holes were drilled by hand on engraved marks, and the registration (5 anchor holes) places
the rest from the layout, so a hole can sit ~1 mm from its registered position. For the 2 mm
holes (measurement disc 2.5 px in radius) that is enough to read the edge of the spot.

For every hole of 2 and 3 mm, a 2-D Gaussian plus offset is fitted to the excess over a 45 px
running median of the rise (5-15 s and 20-60 s after lamp-on) in each session, around the
session's aligned registered position (contrast.align). A fit is clear when its amplitude
is > AMP_MIN DN and its width 1.5-9 px (deep holes are clear only in the later window); an
offset is kept when at least MIN_CLEAR fits are clear and agree (rms spread of their offsets
< SPREAD_MAX px), and its value is their mean. Holes that fail keep the registered
position: re-centring a weak spot on its largest noise bump would bias its contrast upward.
The 1 mm and 0.5 mm spots are too weak to locate.

Output: docs/experiments/2026-12-06_depth_contrast_drilling/spot_offsets.json
({id: [d_row, d_col]} in px on the camera frame, plus the fits), read by contrast.geometry.
"""

from __future__ import annotations

import argparse
import json
import sys

import numpy as np
from scipy import ndimage, optimize

from analysis.depth_contrast.contrast import DRILL, _rise, align, geometry

WINDOWS = ((5.0, 15.0), (20.0, 60.0))
AMP_MIN = 4.0
SPREAD_MAX = 1.0
MIN_CLEAR = 3
OUT = DRILL / "spot_offsets.json"


def fit_spot(ex, r, c, R=12):
    y0, x0 = int(round(r)), int(round(c))
    w = ex[y0 - R:y0 + R + 1, x0 - R:x0 + R + 1]
    yy, xx = np.mgrid[-R:R + 1, -R:R + 1].astype(float)
    yy += y0 - r
    xx += x0 - c

    def f(p):
        return p[0] * np.exp(-((yy - p[1]) ** 2 + (xx - p[2]) ** 2) / (2 * p[3] ** 2)) + p[4]
    p = optimize.least_squares(lambda p: (f(p) - w).ravel(), [max(w.max(), 1.0), 0, 0, 4, 0],
                               bounds=([0, -8, -8, 1.5, -50], [500, 8, 8, 10, 50])).x
    return {"dy": float(p[1]), "dx": float(p[2]), "amp": float(p[0]), "sigma": float(p[3])}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sessions", nargs="+")
    args = ap.parse_args(argv)
    fits = {}
    for s in args.sessions:
        holes, *_ = geometry(align(s), offsets=False)
        for lo, hi in WINDOWS:
            dT = _rise(s, lo, hi)
            ex = dT - ndimage.median_filter(dT, size=45)
            for h in holes:
                if h["diameter_mm"] < 2:
                    continue
                fits.setdefault(h["id"], []).append({"session": s, "window": [lo, hi], **fit_spot(ex, *h["new_px"])})
    offsets, report = {}, {}
    for hid, F in fits.items():
        G = [f for f in F if f["amp"] > AMP_MIN and 1.5 < f["sigma"] < 9.0]     # the clear fits
        d = np.array([[f["dy"], f["dx"]] for f in (G or F)])
        spread = float(np.sqrt(((d - d.mean(0)) ** 2).sum(1).mean()))
        ok = len(G) >= MIN_CLEAR and spread < SPREAD_MAX
        if ok:
            offsets[hid] = [round(float(v), 2) for v in d.mean(0)]
        report[hid] = {"offset": [round(float(v), 2) for v in d.mean(0)], "spread_px": round(spread, 2),
                       "clear_fits": f"{len(G)}/{len(F)}", "used": ok}
        print(f"{hid:6s} offset {d.mean(0)[0]:+5.2f} {d.mean(0)[1]:+5.2f} px  spread {spread:4.2f}  "
              f"clear fits {len(G)}/{len(F)}  {'used' if ok else '-'}")
    json.dump({"sessions": args.sessions, "windows_s": WINDOWS, "amp_min_dn": AMP_MIN, "spread_max_px": SPREAD_MAX,
               "min_clear": MIN_CLEAR,
               "offsets": offsets, "report": report, "fits": fits}, open(OUT, "w"), indent=1)
    print(OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
