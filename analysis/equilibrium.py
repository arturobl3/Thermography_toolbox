"""Thermal equilibrium between heats: the sample's brightness in calibrated DN.

The camera's absolute °C is biased by about -8 °C, so the level that shows whether the
sample has cooled back down is the calibrated count (the license calibration with the
sensor temperature, no conversion to °C), not the temperature channel. The lamps leave
the sample warm for minutes; starting the next heat too early compares experiments from
different starting temperatures.

    .venv/bin/python -m analysis.equilibrium /tmp/probe.bin            # one probe frame
    .venv/bin/python -m analysis.equilibrium data/c01_cont20 ...        # sessions
    .venv/bin/python -m analysis.equilibrium --ref data/d1_cooldown /tmp/probe.bin

`--probe` writes a calibrated uint16 frame (`thermography --probe 60 --dump /tmp/probe.bin`;
before 2026-12-06 it wrote a raw frame, so compare old probes with raw baselines only);
this prints its mean/median DN, and with `--ref` the difference against that session's
baseline, which is the number to watch: within about +-150 DN of the reference the
sample is back to its previous state.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

from analysis.session import den_baseline_of, read_meta

HEIGHT, WIDTH = 512, 640
TOLERANCE_DN = 150.0


def frame_stats(path: Path) -> dict:
    data = np.fromfile(path, dtype=np.uint16)
    if data.size != HEIGHT * WIDTH:
        raise SystemExit(f"{path}: {data.size} samples, expected {HEIGHT * WIDTH} (uint16 frame)")
    return {
        "kind": "probe_frame",
        "file": str(path),
        "mean_dn": round(float(data.mean()), 1),
        "median_dn": float(np.median(data)),
        "p01_dn": float(np.percentile(data, 1)),
        "p99_dn": float(np.percentile(data, 99)),
    }


def session_stats(dir: Path) -> dict:
    baseline = den_baseline_of(dir, n=150)
    meta = read_meta(dir)
    return {
        "kind": "session",
        "session": dir.name,
        "mean_dn": round(baseline, 1),
        "dn_baseline": round(baseline, 1),
        "illum": meta.get("illum"),
        "measured_fps": meta.get("measured_fps"),
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("paths", nargs="+", help="probe .bin files or session folders")
    p.add_argument("--ref", default="", help="session whose baseline is the target level")
    args = p.parse_args(argv)

    reference = None
    if args.ref:
        reference = session_stats(Path(args.ref))
    rows = []
    for text in args.paths:
        path = Path(text)
        rows.append(session_stats(path) if path.is_dir() else frame_stats(path))
    if reference:
        rows.insert(0, reference)

    for row in rows:
        parts = [f"{k}={v}" for k, v in row.items() if v is not None]
        if reference and row is not reference:
            delta = row["mean_dn"] - reference["mean_dn"]
            parts.append(f"delta_dn={delta:+.1f}")
            parts.append("EQUILIBRIUM" if abs(delta) <= TOLERANCE_DN else "NOT_SETTLED")
        print(" ".join(parts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
