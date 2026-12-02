"""Heat-conduction models of the PPS ring for the hole-row analysis.

Units: mm, s. Temperatures are in units of q/k (absorbed flux over conductivity, K/mm
times mm = K per unit flux), so every model output is linear in the absorbed flux and
one scale factor converts it to camera DN.

slab_front(...)    1D slab, thickness L, front heated by q*lamp(t), linear losses
                   H = h/k (1/mm) on both faces: the sound-material response.
hole_front(...)    axisymmetric (r, z) slab with a cylindrical hole of radius a drilled
                   from the back, leaving a ligament ell under the heated face: the
                   front-face temperature over the hole (disc average, radius a) and
                   far from it.

Both use finite volumes with backward-Euler steps, which is unconditionally stable,
so steps can grow with time; lamp switching instants are hit exactly.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla

L_SAMPLE = 5.5   # mm
A_HOLE = 1.5     # mm, 3 mm holes


def lamp_schedule(times: np.ndarray, lamp: np.ndarray) -> list[tuple[float, float]]:
    """(t_on, t_off) intervals from a sampled lamp state."""
    out, on = [], None
    for t, s in zip(times, lamp):
        if s >= 0.5 and on is None:
            on = t
        elif s < 0.5 and on is not None:
            out.append((on, t))
            on = None
    if on is not None:
        out.append((on, float(times[-1]) + 1.0))
    return out


def _time_grid(t_end: float, switches: list[float], dt0: float = 0.05, growth: float = 1.08,
               dt_max: float = 2.0) -> np.ndarray:
    """Steps that restart small after every lamp switch and grow geometrically."""
    pts = sorted({0.0, *[s for s in switches if 0 < s < t_end], t_end})
    grid = [0.0]
    for a, b in zip(pts[:-1], pts[1:]):
        t, dt = a, dt0
        while t + dt < b - 1e-9:
            t += dt
            grid.append(t)
            dt = min(dt * growth, dt_max)
        grid.append(b)
    return np.array(grid)


def _integrate(M: sp.csr_matrix, src: np.ndarray, intervals, grid: np.ndarray, probe) -> np.ndarray:
    """Backward Euler on dT/dt = M T + lamp(t) * src; probe(T) -> values recorded per grid point."""
    n = M.shape[0]
    T = np.zeros(n)
    eye = sp.identity(n, format="csc")
    cache: dict[float, object] = {}
    out = [probe(T)]
    for t0, t1 in zip(grid[:-1], grid[1:]):
        dt = round(t1 - t0, 9)
        mid = 0.5 * (t0 + t1)
        on = any(a <= mid < b for a, b in intervals)
        if dt not in cache:
            cache[dt] = spla.splu((eye - dt * M).tocsc())
        T = cache[dt].solve(T + dt * src * (1.0 if on else 0.0))
        out.append(probe(T))
    return np.array(out)


def slab_front(times: np.ndarray, intervals, alpha: float, H_front: float, H_back: float,
               L: float = L_SAMPLE, nz: int = 88) -> np.ndarray:
    """Front-face temperature rise of a 1D slab at `times` (units of q/k * mm)."""
    dz = L / nz
    main = np.full(nz, -2.0)
    main[0] = -1.0 - H_front * dz
    main[-1] = -1.0 - H_back * dz
    M = sp.diags([main, np.ones(nz - 1), np.ones(nz - 1)], [0, 1, -1], format="csr") * (alpha / dz**2)
    src = np.zeros(nz)
    src[0] = alpha / dz  # q/k = 1 into the first cell
    grid = _time_grid(float(times.max()) + 1e-6, [s for iv in intervals for s in iv])
    front = _integrate(M, src, intervals, grid, lambda T: T[0])
    return np.interp(times, grid, front)


@dataclass
class HoleModel:
    ell: float                 # ligament: material left over the hole, mm
    alpha: float
    H_front: float
    H_back: float
    L: float = L_SAMPLE
    a: float = A_HOLE
    R: float = 12.0            # outer radius, adiabatic
    dr: float = 0.25
    dz: float = 0.125
    tip_deg: float = 0.0       # drill point angle (118 for a twist drill); 0 = flat bottom

    def build(self):
        nr, nz = int(round(self.R / self.dr)), int(round(self.L / self.dz))
        dr, dz = self.dr, self.dz
        r = (np.arange(nr) + 0.5) * dr
        z = (np.arange(nz) + 0.5) * dz
        RR, ZZ = np.meshgrid(r, z, indexing="ij")
        # the hole's front-most point (cone apex, or the flat bottom) is at z = ell
        if self.tip_deg > 0:
            bottom = self.ell + RR / np.tan(np.radians(self.tip_deg / 2))
        else:
            bottom = np.full_like(RR, self.ell)
        solid = ~((RR < self.a) & (ZZ > bottom))
        idx = -np.ones((nr, nz), dtype=int)
        idx[solid] = np.arange(solid.sum())
        V = 2 * np.pi * r * dr * dz                     # per radial index
        Az = 2 * np.pi * r * dr                         # axial face area
        rows, cols, vals = [], [], []
        diag = np.zeros(solid.sum())
        for i in range(nr):
            for j in range(nz):
                p = idx[i, j]
                if p < 0:
                    continue
                # radial neighbours
                for ii, face in ((i - 1, i * dr), (i + 1, (i + 1) * dr)):
                    if 0 <= ii < nr and idx[ii, j] >= 0:
                        g = self.alpha * 2 * np.pi * face * dz / dr / V[i]
                        rows.append(p); cols.append(idx[ii, j]); vals.append(g); diag[p] -= g
                for jj in (j - 1, j + 1):
                    if 0 <= jj < nz and idx[i, jj] >= 0:
                        g = self.alpha * Az[i] / dz / V[i]
                        rows.append(p); cols.append(idx[i, jj]); vals.append(g); diag[p] -= g
                if j == 0:
                    diag[p] -= self.alpha * self.H_front * Az[i] / V[i]
                if j == nz - 1:
                    diag[p] -= self.alpha * self.H_back * Az[i] / V[i]
        n = solid.sum()
        M = sp.csr_matrix((vals, (rows, cols)), shape=(n, n)) + sp.diags(diag)
        src = np.zeros(n)
        front = idx[:, 0]
        src[front] = self.alpha * Az / V                # q/k = 1 through the front face
        disc = r < self.a
        wdisc = (r * disc) / (r * disc).sum()
        return M, src, front, wdisc

    def profile_step(self, t_end: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(radii, uniform times, front-face T(r, t)) for a unit flux step at t = 0."""
        M, src, front, _w = self.build()
        tg = uniform_grid(t_end)
        grid = _time_grid(t_end + 1e-6, [])
        vals = _integrate(M, src, [(0.0, t_end + 10.0)], grid, lambda T: T[front].copy())
        nr = len(front)
        r = (np.arange(nr) + 0.5) * self.dr
        prof = np.stack([np.interp(tg, grid, vals[:, i]) for i in range(nr)])
        return r, tg, prof

    def front(self, times: np.ndarray, intervals) -> tuple[np.ndarray, np.ndarray]:
        """(T over the hole, disc-averaged; T far from it) at `times`."""
        M, src, front, wdisc = self.build()
        grid = _time_grid(float(times.max()) + 1e-6, [s for iv in intervals for s in iv])
        probe = lambda T: (float(T[front] @ wdisc), float(T[front[-1]]))  # noqa: E731
        vals = _integrate(M, src, intervals, grid, probe)
        return np.interp(times, grid, vals[:, 0]), np.interp(times, grid, vals[:, 1])


# ---------------------------------------------------------------------------
# Calibration against measured curves: the lamps' absorbed flux is not a step (the
# sound response rises as t^0.7, not t^0.5: lamp envelopes and reflectors keep warming
# and add long-wave IR), so the flux is fitted as a smooth shape and every model curve
# is the step response convolved with it. The system is linear, so this is exact.

DT_GRID = 0.1


def uniform_grid(t_end: float) -> np.ndarray:
    return np.arange(0.0, t_end + DT_GRID, DT_GRID)


def step_responses(alpha: float, ells, H_front: float, H_back: float, t_end: float, tip_deg: float = 118.0):
    """{ell: (S_hole, S_far)} on uniform_grid(t_end) for a unit flux switched on at 0."""
    tg = uniform_grid(t_end)
    out = {}
    for ell in ells:
        m = HoleModel(ell=ell, alpha=alpha, H_front=H_front, H_back=H_back, tip_deg=tip_deg)
        out[ell] = m.front(tg, [(0.0, t_end + 10.0)])
    return tg, out


def flux_shape(tg: np.ndarray, t_off: float, g: float, tau1: float, r: float, tau2: float) -> np.ndarray:
    """q(t): 1 at switch-on, rising by g with time constant tau1 while the lamps are on
    (envelopes warming), then an afterglow r * q(t_off) decaying with tau2."""
    q = np.where(tg < t_off, 1.0 + g * (1.0 - np.exp(-tg / tau1)), 0.0)
    q_off = 1.0 + g * (1.0 - np.exp(-t_off / tau1))
    after = tg >= t_off
    q[after] = r * q_off * np.exp(-(tg[after] - t_off) / tau2)
    return q


def convolve_step(S: np.ndarray, q: np.ndarray) -> np.ndarray:
    """Response to the flux history q given the unit-step response S (same uniform grid).
    S may be (n,) or (k, n); FFT convolution, so long records stay cheap."""
    from scipy.signal import fftconvolve
    dq = np.diff(np.concatenate([[0.0], q]))
    if S.ndim == 1:
        return fftconvolve(dq, S)[: len(q)]
    return fftconvolve(S, dq[None, :], axes=1)[:, : len(q)]
