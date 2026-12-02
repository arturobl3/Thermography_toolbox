"""Synthetic-hole injection: what would the pipeline report for a 3 mm back-drilled
hole with ligament ell at a given place?

The model (analysis.physics.HoleModel, 118-degree drill tip) gives the front-face
relative contrast C(r, t) = T(r, t) / T_far(t) - 1 for the session's own absorbed-flux
history q(t) (fitted to the measured sound response, see fit_flux). The texture of
the face multiplies everything, so the injected signal at pixel x is

    eta * C(|x - x0|, t) * (I(x, t) - pre(x))

added to the recorded stack, which keeps the real noise, clutter, texture and
illumination. The same measurement then runs on the modified stack. eta = 1 is the
ideal model; the detected holes calibrate it.
"""

from __future__ import annotations

import numpy as np
from scipy.optimize import least_squares

from analysis import physics as P

PX_PER_MM = 3.13


def fit_flux(t: np.ndarray, ref: np.ndarray, t_off: float, alpha: float, H: float = 0.03):
    """q(t) shape parameters such that A * (S_far conv q) + rho * lamp fits the sound curve."""
    tg = P.uniform_grid(float(t.max()) + 5)
    m = P.HoleModel(ell=P.L_SAMPLE, alpha=alpha, H_front=H, H_back=H)  # no hole: far field
    r, tg, prof = m.profile_step(float(t.max()) + 5)
    Sf = prof[-1]
    lamp = (t < t_off).astype(float)

    def model(p):
        q = P.flux_shape(tg, t_off, *p[:4])
        return q, p[4] * np.interp(t, tg, P.convolve_step(Sf, q)) + p[5] * lamp

    fit = least_squares(lambda p: (model(p)[1] - ref) / np.maximum(ref, 20), [1.0, 30, 0.2, 30, 30, 0],
                        bounds=([0, 1, 0, 1, 0, -50], [10, 1000, 1, 2000, 1e5, 50]))
    q, _ = model(fit.x)
    return tg, q, fit


def contrast_profile(ell: float, alpha: float, tg: np.ndarray, q: np.ndarray, H: float = 0.03,
                     tip_deg: float = 118.0):
    """(radii mm, C(r, t) on tg) for the flux history q."""
    m = P.HoleModel(ell=ell, alpha=alpha, H_front=H, H_back=H, tip_deg=tip_deg)
    r, tgm, prof = m.profile_step(float(tg[-1]))
    T = np.stack([P.convolve_step(row, q) for row in prof])
    far = T[-1]
    with np.errstate(divide="ignore", invalid="ignore"):
        C = np.where(far > 1e-9, T / far - 1.0, 0.0)
    return r, C


def inject(stack: np.ndarray, pre: np.ndarray, t_rel: np.ndarray, roi_origin, centres_rc,
           r_mm: np.ndarray, tg: np.ndarray, C: np.ndarray, eta: float = 1.0) -> np.ndarray:
    """Copy of stack with holes added at full-frame (row, col) centres."""
    out = stack.copy()
    h, w = stack.shape[1:]
    yy, xx = np.mgrid[0:h, 0:w]
    r0, c0 = roi_origin
    # contrast per frame and radius
    Ct = np.stack([np.interp(t_rel, tg, C[i], left=0.0, right=C[i, -1]) for i in range(len(r_mm))])  # (nr, T)
    for (row, col) in centres_rc:
        dist_mm = np.hypot(yy - (row - r0), xx - (col - c0)) / PX_PER_MM
        near = dist_mm < r_mm[-1] * 0.8
        idx = np.clip(np.searchsorted(r_mm, dist_mm[near]), 0, len(r_mm) - 1)
        rise = stack[:, near] - pre[near]
        out[:, near] += eta * Ct[idx].T * rise
    return out
