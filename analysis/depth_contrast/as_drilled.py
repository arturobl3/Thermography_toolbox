"""As-drilled hole table: the layout (hole_layout.json) joined with the user's drilling
sheet (docs/PPS_holes.xlsx: one sheet per diameter, rows in layout order, five thickness
and five depth readings per hole, each hole drilled in one pass).

    .venv/bin/python -m analysis.depth_contrast.as_drilled

Ligament = mean thickness - mean depth (the depth reading is to the drill-point apex).
ligament_se_mm is the standard error from the reading scatter only; it leaves out any
systematic error of the probe-bit method. The rows are physical positions: where the
drilled ligament differs from the layout's target (the two swapped 3 mm holes), the
measured value wins and `swapped_from_target` is set.

Re-probes: a row below the eight layout rows (after a blank row) whose target ligament
matches a hole on that sheet is another set of five depth readings of that hole; they are
pooled with the first set (ligament from all readings, `depth_probes` keeps each set's mean).
"""

from __future__ import annotations

import csv
import json
import statistics as st
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SHEET = REPO / "docs" / "PPS_holes.xlsx"
DIR = REPO / "docs" / "experiments" / "2026-12-06_depth_contrast_drilling"
M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
SHEETS = {"3mm holes": 3.0, "2mm holes": 2.0, "1mm holes": 1.0, "0.5mm holes": 0.5}


def read_xlsx(path: Path) -> dict[str, dict[int, dict[str, str]]]:
    """{sheet name: {row: {column letter: cached value}}} with the standard library only."""
    z = zipfile.ZipFile(path)
    shared = [("".join(t.text or "" for t in si.iter(M + "t")))
              for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall(M + "si")]
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    target = {r.get("Id"): r.get("Target") for r in rels}
    out = {}
    for s in wb.find(M + "sheets"):
        rid = s.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
        rows = {}
        for row in ET.fromstring(z.read("xl/" + target[rid].lstrip("/").removeprefix("xl/"))).iter(M + "row"):
            cells = {}
            for c in row.findall(M + "c"):
                v = c.find(M + "v")
                if v is None:
                    continue
                cells[c.get("r").rstrip("0123456789")] = shared[int(v.text)] if c.get("t") == "s" else v.text
            rows[int(row.get("r"))] = cells
        out[s.get("name")] = rows
    return out


def main() -> int:
    layout = json.load(open(DIR / "hole_layout.json"))
    sheets = read_xlsx(SHEET)
    out = []
    for name, D in SHEETS.items():
        rows = sheets[name]
        holes = [h for h in layout["holes"] if h["diameter_mm"] == D]
        extra = {}
        for rn, r in rows.items():
            if rn > len(holes) + 1 and all(c in r for c in "AIJKLM"):
                extra.setdefault(float(r["A"]), []).append([float(r[c]) for c in "IJKLM"])
        for slot, h in enumerate(holes):
            r = rows[slot + 2]
            target = 0.0 if h["ligament_mm"] == "thru" else float(h["ligament_mm"])
            assert abs(float(r["A"]) - target) < 1e-9, (name, slot, r["A"], target)
            th = [float(r[c]) for c in "BCDEF"]
            probes = [[float(r[c]) for c in "IJKLM"]] + ([] if h["ligament_mm"] == "thru" else extra.pop(target, []))
            dp = [x for pr in probes for x in pr]
            thru = h["ligament_mm"] == "thru"
            lig = 0.0 if thru else st.mean(th) - st.mean(dp)
            se = 0.0 if thru else (st.variance(th) / len(th) + st.variance(dp) / len(dp)) ** 0.5
            rec = {"id": f"D{D:g}-s{slot + 1}", "layout_id": h["id"], "diameter_mm": D, "slot": slot + 1,
                   "row": h["row"], "through": thru, "target_ligament_mm": target,
                   "thickness_mm": round(st.mean(th), 3), "thickness_sd_mm": round(st.stdev(th), 3),
                   "depth_mm": None if thru else round(st.mean(dp), 3),
                   "depth_sd_mm": None if thru else round(st.stdev(dp), 3),
                   "depth_probes": None if thru else [round(st.mean(pr), 3) for pr in probes],
                   "ligament_mm": round(lig, 3), "ligament_se_mm": round(se, 3),
                   "swapped_from_target": (not thru) and abs(lig - target) > 0.25,
                   "phi_deg": h["phi_deg"], "px": h["px"], "front_mm": h["front_mm"], "back_mm": h["back_mm"]}
            out.append(rec)
        assert not extra, (name, "re-probe rows match no hole", list(extra))
    doc = {"source": str(SHEET.relative_to(REPO)), "layout": str((DIR / "hole_layout.json").relative_to(REPO)),
           "note": __doc__.split("\n\n")[2].strip(), "holes": out}
    json.dump(doc, open(DIR / "holes_as_drilled.json", "w"), indent=1)
    keys = ["id", "layout_id", "diameter_mm", "slot", "row", "through", "target_ligament_mm", "thickness_mm",
            "thickness_sd_mm", "depth_mm", "depth_sd_mm", "ligament_mm", "ligament_se_mm", "swapped_from_target",
            "phi_deg"]
    with open(DIR / "holes_as_drilled.csv", "w", newline="") as f:
        w = csv.DictWriter(f, keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(out)
    for h in out:
        flag = "  <- swapped" if h["swapped_from_target"] else ""
        if h["depth_probes"] and len(h["depth_probes"]) > 1:
            flag += "  re-probed: " + ", ".join(f"{h['thickness_mm'] - d:.3f}" for d in h["depth_probes"])
        print(f"{h['id']:8} {h['layout_id']:9} target {h['target_ligament_mm']:4.2f}  ligament {h['ligament_mm']:.3f}"
              f" +- {h['ligament_se_mm']:.3f}{flag}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
