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
        """Median frame period in seconds of the selected rows, from frames.csv.

        The median, not the mean: a session recorded with --every mixes 30 fps rows and
        decimated rows, and its mean period describes neither. Scored windows are chosen
        inside one sampling regime, so the median is the period that applies to them.
        """
        if self.n_frames < 2:
            return 1.0 / 30.0
        t = self.frames.time_s.to_numpy(dtype=float)
        return float(np.median(np.diff(t)))

    @property
    def lamp_frames(self) -> np.ndarray:
        """Frame indices recorded while the lamps were on (0 if no lamp column)."""
        if "lamp_on" not in self.frames:
            return np.zeros(0, dtype=int)
        return self.frames.loc[self.frames.lamp_on == 1, "frame"].to_numpy()

    def den_baseline(self, n: int = 150) -> float:
        """Mean calibrated DN over the first n frames: the brightness level used to
        judge thermal equilibrium (see den_baseline_of)."""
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
    """Mean DN over the first n frames of a session: the brightness level that shows
    whether the sample is back at its previous temperature.

    Calibrated counts, the same quantity thermography --probe prints and dumps (since
    2026-12-06 recordings save only calibrated/ by default). They track the raw level
    (slope ~1.1 over the PPS sessions) without the camera's sensor-temperature drift.
    Falls back to raw/ only for a session without calibrated/."""
    dir = Path(dir)
    key = "calibrated" if (dir / "calibrated").is_dir() else "raw"
    return float(load_stack(dir, key, n_frames=n).mean())


def frame_number(path: Path) -> int:
    digits = "".join(ch for ch in path.stem if ch.isdigit())
    return int(digits) if digits else -1


def numbered_frames(dir: Path, key: str) -> list[tuple[int, Path]]:
    """(frame number, path) of the files in a session subfolder, by number.

    The numbers are the grab indices thermography wrote, which is what the rows of
    frames.csv refer to. With --every they are not consecutive, so a stack and its
    metadata rows must be selected by number, never by position.
    """
    folder = dir / key
    if not folder.is_dir():
        raise FileNotFoundError(f"{dir} has no {key}/ folder")
    return sorted(((frame_number(p), p) for p in folder.iterdir() if p.is_file()))


def pick(items: list[tuple[int, Path]], frames: tuple[int, int] | None, n_frames: int | None):
    """Items whose frame number lies in `frames`, truncated to `n_frames`."""
    if frames is not None:
        lo, hi = frames
        items = [(n, p) for n, p in items if lo <= n < hi]
    if n_frames is not None:
        items = items[:n_frames]
    return items


def load_stack(
    dir: Path,
    key: str = "calibrated",
    roi: tuple[int, int, int, int] | None = None,
    frames: tuple[int, int] | None = None,
    n_frames: int | None = None,
) -> np.ndarray:
    """Load (T, h, w) float32 from a session subfolder.

    roi = (row0, row1, col0, col1) of the full 512x640 frame. frames = grab-index
    range [start, stop), applied to the frame numbers of the files on disk.
    """
    if key not in KEYS:
        raise ValueError(f"key must be one of {sorted(KEYS)}")
    items = pick(numbered_frames(dir, key), frames, n_frames)
    if not items:
        raise FileNotFoundError(f"no frames in {dir / key} for frames={frames}")
    numbers = [n for n, _ in items]
    paths = [p for _, p in items]

    height, width = 512, 640
    if np.fromfile(paths[0], dtype=KEYS[key]).size != height * width:
        raise ValueError(f"{paths[0]} is not {height * width} samples of {KEYS[key].__name__}")
    cache = Path("data/.cache") / f"{Path(dir).name}_{key}_{roi}_{numbers[0]}-{numbers[-1]}x{len(numbers)}.npy"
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
    """Metadata plus the requested stack; rows of frames.csv match rows of the stack."""
    dir = Path(dir).resolve()
    numbers = [n for n, _ in pick(numbered_frames(dir, key), frames, None)]
    csv = dir / "frames.csv"
    if csv.exists():
        all_frames = pd.read_csv(csv)
        keep = all_frames[all_frames.frame.isin(numbers)].reset_index(drop=True)
    else:
        keep = pd.DataFrame({"frame": numbers})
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
