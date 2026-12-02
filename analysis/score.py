"""Per-defect SNR: how far a defect stands out from its own local background.

The sample band carries strong spatial structure (curved ring, lamp stripes, edges),
so a global threshold is useless. The criterion used for pass/fail:

1. fit a plane to an annulus around the nominal position (sigma-clipped, so
   neighbouring holes and stripes do not bend it),
2. SNR = median residual inside the defect disc / robust sigma of the annulus residuals,
3. require a connected blob of the same sign of at least `min_area` pixels reaching
   the nominal position: a hole is a disc ~12 px across, not a single hot pixel.

`snr_map` (a disc-minus-annulus matched filter) is kept for peak searches and the
row detector in analysis/detect.py; it is noisier on striped scenes, so it is only
reported, never used to pass a defect.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy import ndimage


@dataclass
class Defect:
    id: str
    row: int
    col: int
    radius: float = 6.0
    note: str = ""

    def to_dict(self) -> dict:
        return {"id": self.id, "row": self.row, "col": self.col, "radius": self.radius, "note": self.note}


def load_coords(path: str | Path) -> list[Defect]:
    data = json.loads(Path(path).read_text())
    keys = {"id", "row", "col", "radius", "note"}  # coordinate files may carry more (band_d, detected)
    return [Defect(**{k: v for k, v in item.items() if k in keys}) for item in data["defects"]]


def load_exclusions(path: str | Path) -> list[tuple[int, int, float]]:
    """Extra circles kept out of every background: (row, col, radius)."""
    data = json.loads(Path(path).read_text())
    return [(item["row"], item["col"], item.get("radius", 6.0)) for item in data.get("exclude", [])]


def _annulus_plane(
    defect_map: np.ndarray,
    row: int,
    col: int,
    ring: tuple[float, float],
    exclusions: list[tuple[int, int, float]],
) -> tuple[np.ndarray, float, int]:
    """Sigma-clipped plane fitted to the annulus. Returns (coefficients, sigma, pixels)."""
    height, width = defect_map.shape
    ys, xs = np.mgrid[0:height, 0:width]
    dy = (ys - row).astype(np.float64)
    dx = (xs - col).astype(np.float64)
    dist = np.hypot(dy, dx)
    background = (dist >= ring[0]) & (dist <= ring[1])
    for ex_row, ex_col, ex_radius in exclusions:
        background &= np.hypot(ys - ex_row, xs - ex_col) > ex_radius
    bx, by, values = dx[background], dy[background], defect_map[background].astype(np.float64)
    design = np.stack([np.ones_like(bx), bx, by], axis=1)
    keep = np.ones(values.shape, dtype=bool)
    coef = np.array([np.median(values), 0.0, 0.0])
    sigma = 1.4826 * np.median(np.abs(values - np.median(values)))
    for _ in range(4):
        coef, *_ = np.linalg.lstsq(design[keep], values[keep], rcond=None)
        residual = values - design @ coef
        centre = np.median(residual)
        sigma = 1.4826 * np.median(np.abs(residual - centre))
        if sigma <= 0:
            break
        keep = np.abs(residual - centre) < 2.5 * sigma
        if keep.all():
            break
    return coef, float(sigma), int(keep.sum())


def snr(
    defect_map: np.ndarray,
    row: int,
    col: int,
    radius: float = 6.0,
    ring: tuple[float, float] = (8.0, 16.0),
    exclusions: list[tuple[int, int, float]] | None = None,
) -> tuple[float, float, int]:
    """(signed SNR, contrast, background pixels) at one point: disc median minus the
    annulus plane, in units of the annulus robust sigma."""
    height, width = defect_map.shape
    ys, xs = np.mgrid[0:height, 0:width]
    dist = np.hypot(ys - row, xs - col)
    coef, sigma, n = _annulus_plane(defect_map, row, col, ring, exclusions or [])
    patch = dist <= radius
    if patch.sum() < 3:
        return 0.0, 0.0, n
    contrast = float(np.median(defect_map[patch]) - coef[0])
    return (contrast / sigma if sigma > 0 else 0.0), contrast, n


def snr_plane(
    defect_map: np.ndarray,
    row: int,
    col: int,
    radius: float = 6.0,
    ring: tuple[float, float] = (8.0, 16.0),
    exclusions: list[tuple[int, int, float]] | None = None,
    min_area: int = 8,
    search: int = 8,
) -> dict:
    """Plane-based SNR with a blob requirement. Map pixels, not full-frame."""
    height, width = defect_map.shape
    coef, sigma, n = _annulus_plane(defect_map, row, col, ring, exclusions or [])
    ys, xs = np.mgrid[0:height, 0:width]
    dy = (ys - row).astype(np.float64)
    dx = (xs - col).astype(np.float64)
    dist = np.hypot(dy, dx)

    window = dist <= max(radius + 2, search + radius)
    residual = defect_map - (coef[0] + coef[1] * dx + coef[2] * dy)
    contrast = float(np.median(residual[dist <= radius])) if (dist <= radius).any() else 0.0
    value = contrast / sigma if sigma > 0 else 0.0

    # connected same-sign blob reaching the nominal position, within the local window
    sign = 1.0 if value >= 0 else -1.0
    above = (sign * residual >= 2.0 * sigma) & window
    labels, _count = ndimage.label(above)
    centre_label = labels[row, col]
    if centre_label == 0:  # the exact pixel is below threshold: take the strongest label in the window
        in_window = labels[window]
        in_window = in_window[in_window > 0]
        if in_window.size:
            values, counts = np.unique(in_window, return_counts=True)
            centre_label = int(values[np.argmax(counts)])
    area = int((labels == centre_label).sum()) if centre_label else 0
    peak_index = np.argmax(np.where(window, sign * residual, -np.inf))
    peak_row, peak_col = np.unravel_index(int(peak_index), residual.shape)
    band = band_pass(defect_map)
    disc = dist <= radius
    annulus = (dist >= ring[0]) & (dist <= ring[1])
    for ex_row, ex_col, ex_radius in exclusions or []:
        annulus &= np.hypot(ys - ex_row, xs - ex_col) > ex_radius
    if int(annulus.sum()) >= 16:
        samples = band[annulus]
    else:
        samples = band
    band_sigma = 1.4826 * float(np.median(np.abs(samples - np.median(samples))))
    band_snr = float(np.median(band[disc])) / band_sigma if band_sigma > 0 and disc.any() else 0.0
    return {
        "snr": value,
        "contrast": contrast,
        "sigma": sigma,
        "n_bg": n,
        "area": area,
        "band_snr": band_snr,
        "peak_row": int(peak_row),
        "peak_col": int(peak_col),
        "offset": float(np.hypot(peak_row - row, peak_col - col)),
    }


def band_pass(defect_map: np.ndarray, small: float = 2.0, large: float = 10.0) -> np.ndarray:
    """Difference of Gaussians: the map band-passed at the defect scale (a hole is a
    12 px disc, so 2 and 10 px brackets it). A broad background gradient - lamp stripes,
    the tape edge, the ring edge - is removed, so this is the compactness test: a plane
    SNR that comes from a plateau survives the plane fit but not the band-pass."""
    d = np.asarray(defect_map, dtype=np.float64)
    return ndimage.gaussian_filter(d, small, mode="nearest") - ndimage.gaussian_filter(
        d, large, mode="nearest"
    )


def snr_map(defect_map: np.ndarray, radius: int = 6, ring: tuple[int, int] = (10, 18)) -> np.ndarray:
    """Per-pixel matched-filter SNR: (disc mean - annulus mean) / sigma of the annulus.

    Boxes approximate the disc and annulus (outer box minus an inner gap box), which
    makes the whole map cheap for peak searches over a grid of positions.
    """
    d = np.asarray(defect_map, dtype=np.float64)
    inner, gap, outer = 2 * radius + 1, 2 * ring[0] - 1, 2 * ring[1] + 1
    area = lambda s: float(s * s)  # noqa: E731
    disc = ndimage.uniform_filter(d, size=inner, mode="nearest")
    gap_mean = ndimage.uniform_filter(d, size=gap, mode="nearest")
    gap_sq = ndimage.uniform_filter(d**2, size=gap, mode="nearest")
    outer_mean = ndimage.uniform_filter(d, size=outer, mode="nearest")
    outer_sq = ndimage.uniform_filter(d**2, size=outer, mode="nearest")
    ring_area = area(outer) - area(gap)
    ring_mean = (outer_mean * area(outer) - gap_mean * area(gap)) / ring_area
    ring_sq = (outer_sq * area(outer) - gap_sq * area(gap)) / ring_area
    variance = np.clip(ring_sq - ring_mean**2, 0.0, None)
    return (disc - ring_mean) / np.sqrt(np.maximum(variance, 1e-12))


def score_map(
    defect_map: np.ndarray,
    defects: list[Defect],
    ring: tuple[float, float] = (8.0, 16.0),
    min_snr: float = 3.0,
    exclusions: list[tuple[int, int, float]] | None = None,
    offset: tuple[int, int] = (0, 0),
    min_area: int = 8,
    search: int = 8,
    max_offset: float = 8.0,
    min_band: float = 2.5,
) -> list[dict]:
    """Score every defect. `defects` and `exclusions` are full-frame pixels, `offset` =
    (roi_row0, roi_col0) converts them to map pixels. Every defect's patch is excluded
    from every background, so the row of holes cannot pollute its own baseline.
    Pass = |SNR| >= min_snr, blob area >= min_area, blob reaching within max_offset.
    Pass_compact adds |band SNR| >= min_band: the plane SNR has to come from a blob at
    the defect scale, not from a broad lamp stripe or tape edge. Results keep full-frame
    coordinates.
    """
    row0, col0 = offset
    all_exclusions = [(row - row0, col - col0, radius) for row, col, radius in exclusions or []]
    all_exclusions += [(d.row - row0, d.col - col0, d.radius + 2.0) for d in defects]
    results = []
    for defect in defects:
        local_row, local_col = defect.row - row0, defect.col - col0
        metrics = snr_plane(
            defect_map, local_row, local_col, defect.radius, ring, all_exclusions, min_area, search
        )
        matched = snr_map(defect_map, int(defect.radius), (int(ring[0]), int(ring[1])))
        peak = matched[max(0, local_row - search) : local_row + search + 1, max(0, local_col - search) : local_col + search + 1]
        results.append(
            {
                "id": defect.id,
                "row": defect.row,
                "col": defect.col,
                "snr": metrics["snr"],
                "contrast": metrics["contrast"],
                "sigma": metrics["sigma"],
                "n_bg": metrics["n_bg"],
                "area": metrics["area"],
                "band_snr": metrics["band_snr"],
                "peak_row": int(row0 + metrics["peak_row"]),
                "peak_col": int(col0 + metrics["peak_col"]),
                "offset": metrics["offset"],
                "matched": float(np.max(np.abs(peak))) if peak.size else 0.0,
                "pass": (
                    abs(metrics["snr"]) >= min_snr
                    and metrics["area"] >= min_area
                    and metrics["offset"] <= max_offset
                ),
                # the fixed criterion plus the compactness test: the excess has to sit
                # in a blob at the hole scale in the band-passed map
                "pass_compact": (
                    abs(metrics["snr"]) >= min_snr
                    and metrics["area"] >= min_area
                    and metrics["offset"] <= max_offset
                    and abs(metrics["band_snr"]) >= min_band
                ),
            }
        )
    return results
