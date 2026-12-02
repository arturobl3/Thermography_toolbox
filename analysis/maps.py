"""Defect-map builders, addressed by spec strings.

A spec is `name:kw=val,kw=val`, e.g. `tsr:order=2,coef=2` or `ppt:freq=0.05,part=phase`.
Every builder takes a (T, h, w) float32 stack and returns a 2D map (h, w).
Time windows (t0, t1) are frame indices into the stack.
"""

from __future__ import annotations

import numpy as np
import torch
from pulse_method.toolbox_pulse import thermograms

_analyzer = thermograms(height=512, width=640)


def _t(d: np.ndarray, t0: int | None, t1: int | None) -> np.ndarray:
    t0 = 0 if t0 is None else int(t0)
    t1 = d.shape[0] if t1 is None else int(t1)
    return d[t0:t1]


def mean_temp(d, t0=None, t1=None):
    return _t(d, t0, t1).mean(axis=0)


def peak_temp(d, t0=None, t1=None):
    return _t(d, t0, t1).max(axis=0)


def contrast(d, t0=100, t1=400, t2=None):
    """Early brightness minus late brightness: the plain cooling-contrast map."""
    t2 = d.shape[0] if t2 is None else int(t2)
    return _t(d, t0, t1).mean(axis=0) - d[t2 - (int(t1) - int(t0)) : t2].mean(axis=0)

def rate(d, t0=800, t1=1400):
    """Cooling rate (units of the stack per frame) by least-squares slope."""
    seg = _t(d, t0, t1).astype(np.float64)
    n, rows, cols = seg.shape
    x = np.arange(n, dtype=np.float64)
    x -= x.mean()
    y = seg.reshape(n, -1)
    y -= y.mean(axis=0, keepdims=True)
    return ((x @ y) / (x @ x)).reshape(rows, cols)


def log_slope(d, t0=800, t1=1400):
    """Slope of log(T) against log(t): depth indicator without a polynomial fit."""
    seg = np.clip(_t(d, t0, t1).astype(np.float64), 1e-6, None)
    n, rows, cols = seg.shape
    lx = np.log(np.arange(1, n + 1))
    lx -= lx.mean()
    ly = np.log(seg).reshape(n, -1)
    ly -= ly.mean(axis=0, keepdims=True)
    return ((lx @ ly) / (lx @ lx)).reshape(rows, cols)

def _tsr(d, order, t0=None, t1=None):
    return _analyzer.TSR_torch(
        torch.tensor(np.ascontiguousarray(_t(d, t0, t1)), dtype=torch.float32),
        polynomial_order=int(order),
    )


def tsr(d, order=2, coef=2, t0=None, t1=None):
    coefficients, _reconstruction, _r2 = _tsr(d, order, t0, t1)
    return np.asarray(coefficients[int(coef)])


def tsr_r2(d, order=2, t0=None, t1=None):
    _c, _r, r2 = _tsr(d, order, t0, t1)
    return np.asarray(r2)


def ppt(d, freq=0.05, mode=None, mode_num=20, part="phase", t0=None, t1=None, dt=1 / 30):
    """Pulse-phase/amplitude map at a frequency in Hz, or directly at FFT index `mode`."""
    seg = np.ascontiguousarray(_t(d, t0, t1), dtype=np.float32)
    n, dt_local = seg.shape[0], float(dt)
    index = int(mode) if mode is not None else int(round(float(freq) * n * dt_local))
    index = max(1, min(index, int(mode_num) - 1))
    phase, magnitude = _analyzer.PPT_torch(torch.tensor(seg), mode_num=int(mode_num))
    pick = {"phase": phase, "magnitude": magnitude, "amp": magnitude}[part]
    return np.asarray(pick[index])


def lockin(d, freq=0.05, part="phase", t0=None, t1=None, dt=1 / 30):
    """Single-frequency correlation over the window: no FFT windowing artefacts."""
    seg = _t(d, t0, t1).astype(np.float64)
    seg = seg - seg.mean(axis=0, keepdims=True)
    t = np.arange(seg.shape[0]) * float(dt)
    cos = np.cos(2 * np.pi * float(freq) * t)
    sin = np.sin(2 * np.pi * float(freq) * t)
    re = np.tensordot(cos, seg, axes=(0, 0))
    im = np.tensordot(-sin, seg, axes=(0, 0))
    if part == "phase":
        return np.arctan2(im, re)
    if part == "amp":
        return np.hypot(re, im)
    if part == "re":
        return re
    if part == "im":
        return im
    raise ValueError(f"unknown lock-in part {part}")


def pct(d, comp=1, t0=None, t1=None):
    eof, _s = _analyzer.PCT_torch(
        torch.tensor(np.ascontiguousarray(_t(d, t0, t1)), dtype=torch.float32)
    )
    return np.asarray(eof[int(comp)])


def hos(d, stat="skew", t0=None, t1=None):
    matrix = _analyzer.HOS_torch(
        torch.tensor(np.ascontiguousarray(_t(d, t0, t1)), dtype=torch.float32)
    )
    return np.asarray(matrix[{"skew": 0, "kurtosis": 1, "m5": 2}[stat]])


def dmd(d, mode=1, truncation=10, t0=None, t1=None):
    modes, _eig = _analyzer.DMD_torch(
        torch.tensor(np.ascontiguousarray(_t(d, t0, t1)), dtype=torch.float32),
        truncation=int(truncation),
    )
    return np.abs(np.asarray(modes[int(mode)]))


BUILDERS = {
    "mean": mean_temp,
    "peak": peak_temp,
    "contrast": contrast,
    "rate": rate,
    "logslope": log_slope,
    "tsr": tsr,
    "tsr_r2": tsr_r2,
    "ppt": ppt,
    "lockin": lockin,
    "pct": pct,
    "hos": hos,
    "dmd": dmd,
}


def parse_spec(spec: str) -> tuple[str, dict]:
    """`tsr:order=2,coef=2` -> ('tsr', {'order': 2, 'coef': 2})."""
    name, _, rest = spec.partition(":")
    kwargs: dict[str, object] = {}
    for item in rest.split(",") if rest else []:
        key, _, value = item.partition("=")
        key, value = key.strip(), value.strip()
        if not key:
            continue
        try:
            kwargs[key] = int(value)
        except ValueError:
            try:
                kwargs[key] = float(value)
            except ValueError:
                kwargs[key] = value
    if name not in BUILDERS:
        raise ValueError(f"unknown map '{name}', one of {sorted(BUILDERS)}")
    return name, kwargs


def build(spec: str, d: np.ndarray, dt: float = 1 / 30) -> np.ndarray:
    """Evaluate a spec on a stack, supplying dt when the builder takes it."""
    name, kwargs = parse_spec(spec)
    builder = BUILDERS[name]
    if "dt" in builder.__code__.co_varnames and "dt" not in kwargs:
        kwargs["dt"] = dt
    out = np.asarray(builder(d, **kwargs), dtype=np.float64)
    if out.ndim != 2:
        raise ValueError(f"{spec} produced a {out.ndim}D map")
    return out
