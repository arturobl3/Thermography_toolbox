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
    for session, items in by_session.items():
        passes = collections.Counter()
        compact = collections.Counter()
        for row in items:
            if row["pass"]:
                passes[(row["window"], row["map"])] += 1
            if row.get("pass_compact"):
                compact[(row["window"], row["map"])] += 1
        best_map, best_count = (max(passes.items(), key=lambda kv: kv[1]) if passes else (("--", "--"), 0))
        defects = len(set(r["hole"] for r in items))
        scored = len([r for r in items if (r["window"], r["map"]) == best_map])
        print(f"== {session}: {len(items)} scored (window,map,hole); "
              f"best map {best_map[0]}/{best_map[1]} passes {best_count}/{scored} "
              f"({compact.get(best_map, 0)} of them compact) of {defects} defects")
        best: dict[str, dict] = {}
        for row in items:
            current = best.get(row["hole"])
            if current is None or abs(row["snr"]) > abs(current["snr"]):
                best[row["hole"]] = row
        print(f"   {'hole':5} {'SNR':>6} {'band':>6} {'peak':>12} {'off':>5} {'area':>5} {'match':>6}  window/map")
        for hole in sorted(best):
            row = best[hole]
            ok = row["snr"] >= args.min_snr and row["area"] >= 8 and row["offset"] <= 8
            mark = "PASS" if ok else "fail"
            if ok and not row.get("pass_compact"):
                mark = "PASS-not-compact"
            if row.get("pass_compact"):
                mark = "PASS-compact"
            print(f'   {hole:5} {row["snr"]:+6.2f} {row.get("band_snr", 0.0):+6.2f} '
                  f'({row["peak"][0]:3d},{row["peak"][1]:3d}) '
                  f'{row["offset"]:5.1f} {row["area"]:5d} {row["matched"]:6.2f}  {row["window"]}/{row["map"]} {mark}')
        print(f"   windows/maps scored: {len({(r['window'], r['map']) for r in items})}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
