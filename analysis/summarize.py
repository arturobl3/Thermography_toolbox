"""Summarise analysis/report.py JSON lines: best map per hole, pass counts.

    .venv/bin/python -m analysis.summarize data/figures/scores_roi.jsonl [more.jsonl ...]
        [--min-band 2.5] [--json]

Prints, per session, one row per defect: the highest |SNR| seen over all windows and
maps, the map that produced it, `band` = the band-passed (compactness) SNR of that map
at the same spot, and score.py's verdict - PASS-compact (fixed criterion and band
test), PASS-not-compact (fixed criterion only, a broad plateau), fail. A cycle is only
believable when the reference-visible defect (large) passes compact in the same run.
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
    ap.add_argument("--min-band", type=float, default=2.5,
                    help="|band SNR| for a pass to count as compact")
    args = ap.parse_args(argv)

    rows = load(args.files)
    if not rows:
        print("no score rows")
        return 1
    by_session: dict[str, list[dict]] = collections.defaultdict(list)
    for row in rows:
        by_session[row["session"]].append(row)

    def compact(row: dict) -> bool:
        return row["pass"] and abs(row.get("band_snr", 0.0)) >= args.min_band

    for session, items in by_session.items():
        passes = collections.Counter()
        compact_counts = collections.Counter()
        for row in items:
            if row["pass"]:
                passes[(row["window"], row["map"])] += 1
            if compact(row):
                compact_counts[(row["window"], row["map"])] += 1
        best_map, best_count = (max(passes.items(), key=lambda kv: kv[1]) if passes else (("--", "--"), 0))
        defects = len(set(r["hole"] for r in items))
        scored = len([r for r in items if (r["window"], r["map"]) == best_map])
        print(f"== {session}: {len(items)} scored (window,map,hole); "
              f"best map {best_map[0]}/{best_map[1]} passes {best_count}/{scored} "
              f"({compact_counts.get(best_map, 0)} compact) of {defects} defects")
        best: dict[str, dict] = {}
        for row in items:
            current = best.get(row["hole"])
            if current is None or abs(row["snr"]) > abs(current["snr"]):
                best[row["hole"]] = row
        print(f"   {'hole':6} {'SNR':>6} {'band':>6} {'peak':>12} {'off':>5} {'area':>5} {'match':>6}  window/map")
        for hole in sorted(best):
            row = best[hole]
            mark = "PASS-compact" if compact(row) else ("PASS-not-compact" if row["pass"] else "fail")
            print(f'   {hole:6} {row["snr"]:+6.2f} {row.get("band_snr", 0.0):+6.2f} '
                  f'({row["peak"][0]:3d},{row["peak"][1]:3d}) '
                  f'{row["offset"]:5.1f} {row["area"]:5d} {row["matched"]:6.2f}  {row["window"]}/{row["map"]} {mark}')
        print(f"   windows/maps scored: {len({(r['window'], r['map']) for r in items})}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
