"""Summarise analysis/report.py JSON lines: best map per hole, pass counts.

    .venv/bin/python -m analysis.summarize data/figures/scores_roi.jsonl [more.jsonl ...]
        [--min-snr 3] [--json]

Prints, per session, one row per defect with the highest |SNR| seen in any window and
map, the map that produced it, and whether it passes the pinned criterion (|SNR| >= 3
and a same-sign blob of >= 8 px within 8 px of nominal). A cycle is only believable
when the reference-visible defect (large) passes in the same run.
"""

from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path


def load(paths: list[Path]) -> list[dict]:
    rows = []
    for path in paths:
        for line in path.read_text().splitlines():
            if line.startswith("{") and '"kind": "score"' in line:
                rows.append(json.loads(line))
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("--min-snr", type=float, default=3.0)
    args = ap.parse_args(argv)

    rows = load(args.files)
    if not rows:
        print("no score rows")
        return 1

    by_session: dict[str, list[dict]] = collections.defaultdict(list)
    for row in rows:
        by_session[row["session"]].append(row)

    for session, items in by_session.items():
        passes = collections.Counter()
        for row in items:
            if row["pass"]:
                passes[(row["window"], row["map"])] += 1
        best_map, best_count = (max(passes.items(), key=lambda kv: kv[1]) if passes else (("--", "--"), 0))
        print(f"== {session}: {len(items)} scored (window,map,hole); "
              f"best map {best_map[0]}/{best_map[1]} passes {best_count}/{len([r for r in items if (r['window'],r['map'])==best_map])} "
              f"of {len(set(r['hole'] for r in items))} defects")
        best: dict[str, dict] = {}
        for row in items:
            current = best.get(row["hole"])
            if current is None or abs(row["snr"]) > abs(current["snr"]):
                best[row["hole"]] = row
        print(f"   {'hole':5} {'SNR':>6} {'peak':>12} {'off':>5} {'area':>5} {'match':>6}  window/map")
        for hole in sorted(best):
            row = best[hole]
            mark = "PASS" if row["snr"] >= args.min_snr and row["area"] >= 8 and row["offset"] <= 8 else "fail"
            print(f'   {hole:5} {row["snr"]:+6.2f} ({row["peak"][0]:3d},{row["peak"][1]:3d}) '
                  f'{row["offset"]:5.1f} {row["area"]:5d} {row["matched"]:6.2f}  {row["window"]}/{row["map"]} {mark}')
        maps = sorted({(r["window"], r["map"]) for r in items})
        print(f"   windows/maps scored: {len(maps)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
