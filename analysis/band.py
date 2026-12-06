"""Edge-aware scoring in band coordinates.

The ring's inner edge runs ~12 px above the row of 5 holes, so any background fitted
on an annulus around a hole mixes the edge gradient into the hole's baseline. Here
the image is unwrapped into band coordinates instead:

    A[d, c] = image(edge(c) + d, c)      d = distance below the inner edge (px)

and every comparison is made **along a band row** (fixed d), never across it:

1. background B[d, c] = running median of A along c (window `half` each side), with
   the tape columns masked out. The edge profile depends on d only, so it cancels;
   slow lamp gradients along the band cancel too; a ~9 px hole survives.
2. F = residual averaged over a disc of the hole radius (the matched filter).
3. noise: robust sigma of F over all columns of the same band rows (d +- 2), with
   the candidate holes excluded. SNR = F / noise.

Used by analysis.regress and the campaign scripts (analysis.pps_ring); no CLI of its own.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy import ndimage

PX_PER_MM = 3.13          # band 81 px = 25.87 mm
HOLE_RADIUS = 1.5 * PX_PER_MM   # 3 mm holes -> 4.7 px
COL_LO, COL_HI = 172, 298  # inside the copper tape


@dataclass
class Band:
    """Inner-edge polynomial row = polyval(coef, col), and the unwrap window."""
    coef: np.ndarray
    d0: int = -8      # first band row (px below the edge; negative = above it)
    d1: int = 90      # one past the last band row
    c0: int = 150
    c1: int = 320
    tape_l: np.ndarray | None = None   # left tape edge, col = polyval(tape_l, d)
    tape_r: np.ndarray | None = None   # right tape edge

    def edge(self, cols) -> np.ndarray:
        return np.polyval(self.coef, cols)

    @property
    def cols(self) -> np.ndarray:
        return np.arange(self.c0, self.c1)

    @property
    def ds(self) -> np.ndarray:
        return np.arange(self.d0, self.d1)

    def to_frame(self, d: float, c: float) -> tuple[float, float]:
        return float(self.edge(c) + d), float(c)

    def to_band(self, row: float, col: float) -> tuple[float, float]:
        return float(row - self.edge(col)), float(col)

    def to_dict(self) -> dict:
        out = {"coef": [float(x) for x in self.coef], "d0": self.d0, "d1": self.d1,
               "c0": self.c0, "c1": self.c1}
        if self.tape_l is not None:
            out["tape_l"] = [float(x) for x in self.tape_l]
            out["tape_r"] = [float(x) for x in self.tape_r]
        return out


def fit_edge(hot: np.ndarray, roi_origin: tuple[int, int], search=(175, 215),
             cols=(COL_LO, COL_HI), deg: int = 2) -> Band:
    """Inner edge from a frame where the sample is hotter than the background
    (late heating or early cooling): the strongest positive row gradient in
    `search` rows, sub-pixel by a parabola through the gradient peak, fitted with a
    polynomial over the columns inside the tape."""
    r0, c0 = roi_origin
    img = ndimage.gaussian_filter(hot.astype(np.float64), 1.0)
    g = np.diff(img, axis=0)  # g[i] is between rows r0+i and r0+i+1
    cs, rows = [], []
    for col in range(cols[0], cols[1] + 1):
        j = col - c0
        lo, hi = search[0] - r0, search[1] - r0
        seg = g[lo:hi, j]
        k = int(np.argmax(seg))
        if 0 < k < len(seg) - 1:
            a, b, c = seg[k - 1], seg[k], seg[k + 1]
            den = a - 2 * b + c
            off = 0.5 * (a - c) / den if den != 0 else 0.0
        else:
            off = 0.0
        rows.append(r0 + lo + k + 0.5 + off)
        cs.append(col)
    cs, rows = np.array(cs, float), np.array(rows, float)
    keep = np.ones(len(cs), bool)
    for _ in range(3):
        coef = np.polyfit(cs[keep], rows[keep], deg)
        res = rows - np.polyval(coef, cs)
        s = 1.4826 * np.median(np.abs(res[keep] - np.median(res[keep])))
        keep = np.abs(res) < max(3 * s, 0.5)
    return Band(coef=coef)


def unwrap(img: np.ndarray, band: Band, roi_origin: tuple[int, int]) -> np.ndarray:
    """A[d, c] by linear interpolation along each column. img may be (h, w) or
    (T, h, w); NaN outside the image."""
    r0, c0 = roi_origin
    cols = band.cols
    rows = band.edge(cols)[None, :] + band.ds[:, None]          # (nd, nc) frame rows
    rr = rows - r0
    cc = np.broadcast_to((cols - c0)[None, :], rr.shape).astype(np.float64)
    def one(im):
        return ndimage.map_coordinates(im.astype(np.float64), [rr, cc], order=1,
                                       mode="constant", cval=np.nan)
    if img.ndim == 2:
        return one(img)
    return np.stack([one(im) for im in img])


def tape_mask(band: Band) -> np.ndarray:
    return (band.cols < COL_LO) | (band.cols > COL_HI)


def fit_tapes(hot_dT: np.ndarray, band: Band, roi_origin, d_range=(4, 75), level: float = 0.5) -> Band:
    """Left/right copper-tape edges as lines col = a*d + b in band coordinates: per
    band row, where the early temperature rise first reaches `level` of that row's
    interior median, scanning outwards from the interior (the ring continues beyond each tape). The tapes are tilted by a few
    degrees, so the warm-up zone next to them is not a function of the column alone."""
    A = unwrap(hot_dT, band, roi_origin)
    cols = band.cols.astype(float)
    ds, left, right = [], [], []
    for i, d in enumerate(band.ds):
        if not d_range[0] <= d <= d_range[1]:
            continue
        row = A[i]
        inner = row[(cols >= 200) & (cols <= 270)]
        if not np.isfinite(inner).any():
            continue
        thr = level * np.nanmedian(inner)
        def crossing(idx):
            # idx runs from the interior outwards: the first drop below thr is the tape
            for a, b in zip(idx[:-1], idx[1:]):
                if np.isfinite(row[a]) and np.isfinite(row[b]) and row[a] >= thr > row[b]:
                    return cols[a] + (row[a] - thr) / (row[a] - row[b]) * (cols[b] - cols[a])
            return np.nan
        lo = np.where((cols >= 150) & (cols <= 205))[0][::-1]
        hi = np.where((cols >= 265) & (cols <= 319))[0]
        ds.append(d); left.append(crossing(lo)); right.append(crossing(hi))
    ds, left, right = map(np.asarray, (ds, left, right))
    def robust_line(y):
        ok = np.isfinite(y)
        coef = np.polyfit(ds[ok], y[ok], 1)
        for _ in range(3):
            res = y - np.polyval(coef, ds)
            ok = np.isfinite(y) & (np.abs(res) < 2.0)
            coef = np.polyfit(ds[ok], y[ok], 1)
        return coef
    band.tape_l, band.tape_r = robust_line(left), robust_line(right)
    return band


def valid_mask(hot_dT: np.ndarray, band: Band, roi_origin, frac: float = 0.6) -> np.ndarray:
    """Band pixels on bare PPS: the heated sample is much warmer than the copper tape
    (low emissivity) and the background, so keep pixels whose temperature rise
    reaches `frac` of the band's median rise, eroded by 2 px so edges of the tape and
    of the ring do not leak in. The inner-edge rows (d < 3) are kept out as well."""
    A = unwrap(hot_dT, band, roi_origin)
    core = A[(band.ds >= 10) & (band.ds <= 60)][:, ~tape_mask(band)]
    ok = np.isfinite(A) & (A > frac * np.nanmedian(core))
    ok[:, tape_mask(band)] = False
    ok = ndimage.binary_erosion(ok, iterations=2)
    ok[band.ds < 3] = False
    return ok


def _running_nanmedian(A: np.ndarray, half: int, axis: int) -> np.ndarray:
    import warnings
    pad = [(0, 0), (0, 0)]
    pad[axis] = (half, half)
    P = np.pad(A, pad, constant_values=np.nan)
    win = np.lib.stride_tricks.sliding_window_view(P, 2 * half + 1, axis=axis)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanmedian(win, axis=-1)


def along_residual(A: np.ndarray, band: Band, half: int = 20, valid: np.ndarray | None = None,
                   half_d: int = 15, bg_mask: np.ndarray | None = None) -> np.ndarray:
    """Two-pass separable background removal in band coordinates.

    Pass 1: A minus its running median along each band row (window 2*half+1 columns).
    Whatever depends on d only - the inner-edge profile, the lateral heat flow into
    the edge - cancels exactly, because the comparison never crosses band rows.
    Pass 2: the pass-1 residual minus its running median along d (window 2*half_d+1
    rows). Whatever depends on c only - the lamps' vertical stripes, the one-sided
    median next to the tilted tape - cancels. A ~9 px hole is small against both
    windows and survives. Tape and masked pixels are NaN.

    bg_mask (band shape, True = keep out of the background): known defect discs. They
    are left out of both running medians, so a strong neighbour (hole 1 next to hole 2
    at a 15 px pitch) does not bias the background, but their residual is computed."""
    A = np.array(A, dtype=np.float64)
    A[:, tape_mask(band)] = np.nan
    if valid is not None:
        A[~valid] = np.nan
    Ab = A
    if bg_mask is not None:
        Ab = A.copy()
        Ab[bg_mask] = np.nan
    R1 = A - _running_nanmedian(Ab, half, axis=1)
    if not half_d:
        return R1
    R1b = R1
    if bg_mask is not None:
        R1b = R1.copy()
        R1b[bg_mask] = np.nan
    if band.tape_l is None:
        return R1 - _running_nanmedian(R1b, half_d, axis=0)
    return R1 - _sheared_median(R1b, band, half_d)


def disc_mask(band: Band, centres_dc, radius: float = 8.0) -> np.ndarray:
    """Band-shaped mask of discs at (d, col) centres."""
    dd, cc = np.meshgrid(band.ds, band.cols, indexing="ij")
    m = np.zeros(dd.shape, dtype=bool)
    for d, c in centres_dc:
        m |= np.hypot(dd - d, cc - c) <= radius
    return m


def _sheared_median(R: np.ndarray, band: Band, half_d: int) -> np.ndarray:
    """Running median along d on lines that keep a pixel's relative position between
    the two tape edges, so a tilted tape's warm-up zone is followed, not crossed."""
    import warnings
    nd, nc = R.shape
    dd = band.ds.astype(float)[:, None] * np.ones((1, nc))
    cc = np.ones((nd, 1)) * band.cols.astype(float)[None, :]
    cl, cr = np.polyval(band.tape_l, dd), np.polyval(band.tape_r, dd)
    x = (cc - cl) / (cr - cl)
    samples = []
    for k in range(-half_d, half_d + 1):
        d2 = dd + k
        c2 = np.polyval(band.tape_l, d2) + x * (np.polyval(band.tape_r, d2) - np.polyval(band.tape_l, d2))
        rows = d2 - band.d0
        colsi = c2 - band.c0
        v = ndimage.map_coordinates(np.nan_to_num(R, nan=0.0), [rows, colsi], order=1, mode="constant", cval=0.0)
        m = ndimage.map_coordinates(np.isfinite(R).astype(float), [rows, colsi], order=1, mode="constant", cval=0.0)
        v[m < 0.99] = np.nan
        samples.append(v)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanmedian(np.stack(samples), axis=0)


def disc_filter(R: np.ndarray, radius: float = HOLE_RADIUS) -> np.ndarray:
    """Mean of R over a disc, NaN-aware."""
    r = int(np.ceil(radius))
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    k = (np.hypot(yy, xx) <= radius).astype(np.float64)
    valid = np.isfinite(R).astype(np.float64)
    num = ndimage.convolve(np.nan_to_num(R), k, mode="constant")
    den = ndimage.convolve(valid, k, mode="constant")
    out = num / np.where(den > 0, den, np.nan)
    out[den < 0.6 * k.sum()] = np.nan
    return out


def row_noise(F: np.ndarray, band: Band, d: float, exclude_cols=(), halfwidth: float = 2.0,
              exclude_radius: float = 8.0) -> float:
    """Robust sigma of the disc-filtered residual on the band rows d +- halfwidth,
    excluding candidate columns. Neighbouring values of F are correlated over the disc,
    so this is the sigma of the matched-filter output itself, the right denominator."""
    di = np.where(np.abs(band.ds - d) <= halfwidth)[0]
    cols = band.cols
    keep = ~tape_mask(band)
    for c in exclude_cols:
        keep &= np.abs(cols - c) > exclude_radius
    vals = F[np.ix_(di, np.where(keep)[0])].ravel()
    vals = vals[np.isfinite(vals)]
    if vals.size < 20:
        return float("nan")
    return float(1.4826 * np.median(np.abs(vals - np.median(vals))))


def snr_field(img: np.ndarray, band: Band, roi_origin, half: int = 20,
              valid: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """(F, S): disc-filtered along-row residual and its per-band-row SNR (noise from
    all columns of the same row band, no exclusions - for searches)."""
    A = unwrap(img, band, roi_origin)
    F = disc_filter(along_residual(A, band, half, valid))
    S = np.full_like(F, np.nan)
    for i, d in enumerate(band.ds):
        s = row_noise(F, band, d)
        if np.isfinite(s) and s > 0:
            S[i] = F[i] / s
    return F, S


def score_point(F: np.ndarray, band: Band, d: float, c: float, others=()) -> dict:
    """SNR at band position (d, c): F there over the row-band noise, with this and the
    other candidate columns excluded from the noise."""
    i = int(round(d - band.d0))
    j = int(round(c - band.c0))
    noise = row_noise(F, band, d, exclude_cols=[c, *others])
    v = F[i, j]
    return {"d": d, "col": c, "value": float(v), "noise": noise,
            "snr": float(v / noise) if noise and np.isfinite(noise) else float("nan")}


def row_search(S: np.ndarray, band: Band, d_range=(6, 22), min_sep: int = 10, sign: int = 1,
               top: int = 8, col_range=(COL_LO + 3, COL_HI - 3)) -> list[dict]:
    """Location-free search: strongest same-sign local maxima of SNR in the band rows
    d_range, at least min_sep px apart along the band."""
    di = np.where((band.ds >= d_range[0]) & (band.ds <= d_range[1]))[0]
    sub = np.nan_to_num(sign * S[di], nan=-np.inf)
    outside = (band.cols < col_range[0]) | (band.cols > col_range[1])
    sub[:, outside] = -np.inf  # next to the tape the running medians are one-sided
    best = sub.max(axis=0)  # per column
    arg = sub.argmax(axis=0)
    found = []
    order = np.argsort(-best)
    for j in order:
        if not np.isfinite(best[j]) or best[j] <= 0:
            break
        c = int(band.cols[j])
        if any(abs(c - f["col"]) < min_sep for f in found):
            continue
        found.append({"col": c, "d": float(band.ds[di[arg[j]]]), "snr": float(sign * best[j])})
        if len(found) >= top:
            break
    return sorted(found, key=lambda f: f["col"])


def save_band(band: Band, path: str | Path, note: str = "") -> None:
    Path(path).write_text(json.dumps({**band.to_dict(), "note": note}, indent=2))


def load_band(path: str | Path) -> Band:
    data = json.loads(Path(path).read_text())
    band = Band(coef=np.array(data["coef"]), d0=data["d0"], d1=data["d1"], c0=data["c0"], c1=data["c1"])
    if "tape_l" in data:
        band.tape_l, band.tape_r = np.array(data["tape_l"]), np.array(data["tape_r"])
    return band
