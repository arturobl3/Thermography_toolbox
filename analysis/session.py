"""Session loading.

A session folder (written by acquisition/camera/thermography.cpp) holds
raw/<n>.bin (uint16), calibrated/<n>.bin (uint16), temperature/<n>.bin (float32),
frames.csv and session.txt.

Only regions of interest are kept in RAM: a full session is 1800x512x640
(1.2 GB uint16), a 100x150 ROI stack is ~100 MB float32.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

KEYS = {"raw": np.uint16, "calibrated": np.uint16, "temperature": np.float32}


@dataclass
class Session:
    dir: Path
    key: str
    n_frames: int
    height: int
    width: int
    frames: pd.DataFrame
    meta: dict

    @property
    def dt(self) -> float:
        """Mean frame period in seconds, from frames.csv."""
        if self.n_frames < 2:
            return 1.0 / 30.0
        return float(self.frames.time_s.iloc[-1] - self.frames.time_s.iloc[0]) / (self.n_frames - 1)

    @property
    def lamp_frames(self) -> np.ndarray:
        """Frame indices recorded while the lamps were on (0 if no lamp column)."""
        if "lamp_on" not in self.frames:
            return np.zeros(0, dtype=int)
        return self.frames.loc[self.frames.lamp_on == 1, "frame"].to_numpy()

    def den_baseline(self, n: int = 150) -> float:
        """Mean raw DN over the first n frames: the license-free, drift-tracked
        brightness level used to judge thermal equilibrium."""
        return den_baseline_of(self.dir, n)


def read_meta(dir: Path) -> dict:
    """session.txt as a dict; values stay strings."""
    path = dir / "session.txt"
    meta: dict[str, str] = {}
    if not path.exists():
        return meta
    for line in path.read_text().splitlines():
        if ":" not in line:
            continue
        head, _, value = line.partition(":")
        meta[head.strip()] = value.strip()
    return meta


def den_baseline_of(dir: str | Path, n: int = 150) -> float:
    """Mean raw DN over the first n frames of a session: the brightness level that
    shows whether the sample is back at its previous temperature."""
    return float(load_stack(Path(dir), "raw", n_frames=n).mean())


def frame_paths(dir: Path, key: str) -> list[Path]:
    folder = dir / key
    if not folder.is_dir():
        raise FileNotFoundError(f"{dir} has no {key}/ folder")

    def num(p: Path) -> int:
        digits = "".join(ch for ch in p.stem if ch.isdigit())
        return int(digits) if digits else -1

    return sorted((p for p in folder.iterdir() if p.is_file()), key=num)


def load_stack(
    dir: Path,
    key: str = "calibrated",
    roi: tuple[int, int, int, int] | None = None,
    frames: tuple[int, int] | None = None,
    n_frames: int | None = None,
) -> np.ndarray:
    """Load (T, h, w) float32 from a session subfolder.

    roi = (row0, row1, col0, col1) of the full 512x640 frame. frames = [start, stop).
    """
    if key not in KEYS:
        raise ValueError(f"key must be one of {sorted(KEYS)}")
    paths = frame_paths(dir, key)
    start, stop = (0, len(paths)) if frames is None else (frames[0], min(frames[1], len(paths)))
    if n_frames is not None:
        stop = min(stop, start + n_frames)
    paths = paths[start:stop]
    if not paths:
        raise FileNotFoundError(f"no frames in {dir / key}")

    height, width = 512, 640
    if np.fromfile(paths[0], dtype=KEYS[key]).size != height * width:
        raise ValueError(f"{paths[0]} is not {height * width} samples of {KEYS[key].__name__}")
    cache = Path("data/.cache") / f"{Path(dir).name}_{key}_{roi}_{start}_{stop}.npy"
    if cache.exists():
        return np.load(cache)
    rows = (roi[1] - roi[0]) if roi else height
    cols = (roi[3] - roi[2]) if roi else width
    stack = np.empty((len(paths), rows, cols), dtype=np.float32)
    for i, path in enumerate(paths):
        frame = np.fromfile(path, dtype=KEYS[key]).reshape(height, width)
        if roi:
            frame = frame[roi[0] : roi[1], roi[2] : roi[3]]
        stack[i] = frame
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.save(cache, stack)
    return stack


def open_session(
    dir: str | Path,
    key: str = "calibrated",
    roi: tuple[int, int, int, int] | None = None,
    frames: tuple[int, int] | None = None,
) -> tuple[Session, np.ndarray]:
    """Metadata plus the requested stack."""
    dir = Path(dir).resolve()
    paths = frame_paths(dir, key)
    start, stop = (0, len(paths)) if frames is None else (frames[0], min(frames[1], len(paths)))
    csv = dir / "frames.csv"
    all_frames = pd.read_csv(csv) if csv.exists() else pd.DataFrame({"frame": np.arange(len(paths))})
    keep = all_frames[(all_frames.frame >= start) & (all_frames.frame < stop)].reset_index(drop=True)
    meta = read_meta(dir)
    stack = load_stack(dir, key, roi=roi, frames=frames)
    session = Session(
        dir=dir,
        key=key,
        n_frames=stack.shape[0],
        height=stack.shape[1],
        width=stack.shape[2],
        frames=keep,
        meta=meta,
    )
    return session, stack
