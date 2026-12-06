"""Drilling layout for the depth-vs-contrast campaign: four sets of blind holes (3, 2, 1 and
0.5 mm) on the PPS ring face, placed on the 2026-12-06 straight-on frame, written as
vector drawings for the laser engraver plus a JSON hole table.

    .venv/bin/python -m analysis.depth_contrast.drill_layout [--out docs/experiments/2026-12-06_depth_contrast_drilling]

Geometry (measured on data/geometry/2026-12-06_straight_on.bin, the frame after the camera
was straightened): scale from the two 25.54 mm copper tapes, ring edges as circle fits.
The layout is a 2x2 block on the evenly lit arc of the face (-35 deg ... +25 deg from
straight down; the lamp-housing reflections are outside it):

    outer row (8 mm in from the outer edge):  3 mm holes 10 mm apart | 1 mm holes 6 mm apart
    inner row (8 mm in from the inner edge):  2 mm holes  8 mm apart | 0.5 mm holes 5 mm apart

Each set: ligaments 0.25 ... 3 mm in mixed order plus a through hole at the block's outer
end. The model puts a neighbour's leak at <= 0.06 % contrast at these spacings.

Outputs (all in mm):
    layout_front.svg / .dxf   as the camera sees the heated face
    layout_back.svg / .dxf    mirrored left-right: the back face, which is drilled and engraved
    hole_layout.json          per hole: diameter, ligament, angle, frame pixel, front/back mm
    layout_overlay.png        the layout on the frame (only if the frame file exists)
Layers: EDGES (ring arcs, for positioning), HOLES, CROSSES, LABELS, GUIDES (camera field
of view, edges of the evenly lit arc, suggested scale-tape spots, title).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
FRAME = REPO / "data" / "geometry" / "2026-12-06_straight_on.bin"
OUT = REPO / "docs" / "experiments" / "2026-12-06_depth_contrast_drilling"

H_PX, W_PX = 512, 640
SC = 3.5334598362421685                                      # px/mm, +-0.04
INNER = (-217.80855931, 294.26796281, 359.49506531)          # circle fit: row, col, radius (px)
OUTER = (-223.4961881, 292.4203961, 454.01621332)

MARGIN = 8.0                                                 # mm, hole centre to ring edge
ORDER = ["thru", 1.0, 3.0, 0.25, 2.0, 0.5, 1.5, 0.75]        # from the block's outer end inwards
SPACING = {3.0: 10.0, 2.0: 8.0, 1.0: 6.0, 0.5: 5.0}          # diameter: centre spacing, mm
PHI_C, GAP = -5.0, 10.0                                      # layout centre (deg), gap between blocks (mm)
CLEAN = (-35.0, 25.0)                                        # evenly lit arc, deg
TAPES = [(-40.5, 15.0), (38.0, 25.54)]                       # suggested scale strips: centre deg, length mm
TAPE_W = 3.3                                                 # mm

W_MM, H_MM = W_PX / SC, H_PX / SC


def pt(centre, R, phi):
    """Frame pixel (row, col) on the circle (centre, R px) at phi rad (0 = straight down, + = right)."""
    return centre[0] + R * math.cos(phi), centre[1] + R * math.sin(phi)


def holes() -> list[dict]:
    C_out, R_out = OUTER[:2], OUTER[2] - MARGIN * SC
    C_in, R_in = INNER[:2], INNER[2] + MARGIN * SC
    L = {D: (len(ORDER) - 1) * s for D, s in SPACING.items()}
    s0 = math.radians(PHI_C) * R_out / SC - (L[3.0] + GAP + L[1.0]) / 2   # mm along the outer row
    phi1 = (s0 + L[3.0]) * SC / R_out                                     # end of the left block
    phi2 = (s0 + L[3.0] + GAP) * SC / R_out                               # start of the right block
    out = []

    def place(D, centre, R, row_name, s_start, outer_end_left):
        n = len(ORDER)
        for k, lig in enumerate(ORDER):
            s = s_start + (k if outer_end_left else n - 1 - k) * SPACING[D]
            phi = s * SC / R
            r, c = pt(centre, R, phi)
            out.append({"id": f"D{D:g}-{'T' if lig == 'thru' else f'L{lig:g}'}", "diameter_mm": D,
                        "ligament_mm": lig, "row": row_name, "phi_deg": round(math.degrees(phi), 2),
                        "px": [round(r, 1), round(c, 1)],
                        "front_mm": [round(c / SC, 2), round(r / SC, 2)],
                        "back_mm": [round(W_MM - c / SC, 2), round(r / SC, 2)]})

    place(3.0, C_out, R_out, "outer", s0, True)
    place(1.0, C_out, R_out, "outer", s0 + L[3.0] + GAP, False)
    place(2.0, C_in, R_in, "inner", phi1 * R_in / SC - L[2.0], True)
    place(0.5, C_in, R_in, "inner", phi2 * R_in / SC, False)
    return out


# --------------------------------------------------------------------------- drawing model
# Shapes in frame mm (x right, y down, origin at the frame's top-left), mirrored on request.

def mm(rc):
    return rc[1] / SC, rc[0] / SC


def visible_span(circle):
    """phi range (deg) of the circle inside the frame."""
    ph = np.radians(np.linspace(-89, 89, 3561))
    r = circle[0] + circle[2] * np.cos(ph)
    c = circle[1] + circle[2] * np.sin(ph)
    ok = (r >= 0) & (r <= H_PX) & (c >= 0) & (c <= W_PX)
    return float(np.degrees(ph[ok].min())), float(np.degrees(ph[ok].max()))


def shapes(hs):
    S = {k: [] for k in ("EDGES", "HOLES", "CROSSES", "LABELS", "GUIDES")}
    for circ in (INNER, OUTER):
        a, b = visible_span(circ)
        S["EDGES"].append(("arc", mm(circ[:2]), circ[2] / SC, a, b))
    for h in hs:
        x, y = mm(h["px"])
        rad = h["diameter_mm"] / 2
        S["HOLES"].append(("circle", (x, y), rad))
        S["CROSSES"].append(("line", (x - rad, y), (x + rad, y)))
        S["CROSSES"].append(("line", (x, y - rad), (x, y + rad)))
        centre, R = (INNER[:2], INNER[2] + MARGIN * SC) if h["row"] == "inner" else (OUTER[:2], OUTER[2] - MARGIN * SC)
        off = (rad + 2.0) * SC * (-1 if h["row"] == "inner" else 1)
        lab = "T" if h["ligament_mm"] == "thru" else f"{h['ligament_mm']:g}"
        S["LABELS"].append(("text", mm(pt(centre, R + off, math.radians(h["phi_deg"]))), lab, 1.8))
    for D in SPACING:
        g = [h for h in hs if h["diameter_mm"] == D]
        phi = math.radians(float(np.mean([h["phi_deg"] for h in g])))
        p = pt(INNER[:2], INNER[2] - 4.5 * SC, phi) if g[0]["row"] == "inner" else pt(OUTER[:2], OUTER[2] + 5 * SC, phi)
        S["LABELS"].append(("text", mm(p), f"{D:g} mm holes, {SPACING[D]:g} mm apart", 2.5))
    # guides: field of view, edges of the evenly lit arc, suggested tapes
    S["GUIDES"].append(("poly", [(0, 0), (W_MM, 0), (W_MM, H_MM), (0, H_MM)], True))
    for a in CLEAN:
        S["GUIDES"].append(("line", mm(pt(INNER[:2], INNER[2], math.radians(a))),
                            mm(pt(OUTER[:2], OUTER[2], math.radians(a)))))
    Cm = [(i + o) / 2 for i, o in zip(INNER[:2], OUTER[:2])]
    Rm = (INNER[2] + OUTER[2]) / 2
    for phi_c, length in TAPES:
        half = length / 2 * SC / Rm
        ph = np.linspace(math.radians(phi_c) - half, math.radians(phi_c) + half, 24)
        w = TAPE_W / 2 * SC
        poly = [mm(pt(Cm, Rm - w, x)) for x in ph] + [mm(pt(Cm, Rm + w, x)) for x in ph[::-1]]
        S["GUIDES"].append(("poly", poly, True))
        S["GUIDES"].append(("text", mm(pt(Cm, Rm - w - 2.5 * SC, math.radians(phi_c))), f"tape ~{length:g} mm", 2.0))
    return S


def transform(S, mirror: bool, title: str):
    """Mirror left-right if asked (text stays readable), and add the title."""
    fx = (lambda x: W_MM - x) if mirror else (lambda x: x)
    out = {k: [] for k in S}
    for k, items in S.items():
        for it in items:
            kind = it[0]
            if kind == "arc":
                (x, y), R, a, b = it[1:]
                out[k].append(("arc", (fx(x), y), R, *((-b, -a) if mirror else (a, b))))
            elif kind == "circle":
                out[k].append(("circle", (fx(it[1][0]), it[1][1]), it[2]))
            elif kind == "line":
                out[k].append(("line", (fx(it[1][0]), it[1][1]), (fx(it[2][0]), it[2][1])))
            elif kind == "poly":
                out[k].append(("poly", [(fx(x), y) for x, y in it[1]], it[2]))
            elif kind == "text":
                out[k].append(("text", (fx(it[1][0]), it[1][1]), it[2], it[3]))
    out["GUIDES"].append(("text", (W_MM / 2, 6.0), title, 3.0))
    return out


COLORS = {"EDGES": ("#0000ff", 5), "HOLES": ("#000000", 7), "CROSSES": ("#ff0000", 1),
          "LABELS": ("#008000", 3), "GUIDES": ("#a0a0a0", 8)}


def arc_point(c, R, phi_deg):
    """Point on an arc given in drawing mm with the image convention (y down, 0 = down)."""
    p = math.radians(phi_deg)
    return c[0] + R * math.sin(p), c[1] + R * math.cos(p)


def write_svg(S, path: Path):
    f = lambda v: f"{v:.3f}"  # noqa: E731
    L = [f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" '
         f'width="{f(W_MM)}mm" height="{f(H_MM)}mm" viewBox="0 0 {f(W_MM)} {f(H_MM)}">']
    for layer, items in S.items():
        col = COLORS[layer][0]
        L.append(f'<g id="{layer}" inkscape:groupmode="layer" inkscape:label="{layer}" fill="none" '
                 f'stroke="{col}" stroke-width="0.1">')
        for it in items:
            kind = it[0]
            if kind == "arc":
                c, R, a, b = it[1:]
                x1, y1 = arc_point(c, R, a)
                x2, y2 = arc_point(c, R, b)
                L.append(f'<path d="M {f(x1)} {f(y1)} A {f(R)} {f(R)} 0 0 0 {f(x2)} {f(y2)}"/>')
            elif kind == "circle":
                L.append(f'<circle cx="{f(it[1][0])}" cy="{f(it[1][1])}" r="{f(it[2])}"/>')
            elif kind == "line":
                L.append(f'<line x1="{f(it[1][0])}" y1="{f(it[1][1])}" x2="{f(it[2][0])}" y2="{f(it[2][1])}"/>')
            elif kind == "poly":
                pts = " ".join(f"{f(x)},{f(y)}" for x, y in it[1])
                L.append(f'<{"polygon" if it[2] else "polyline"} points="{pts}"/>')
            elif kind == "text":
                L.append(f'<text x="{f(it[1][0])}" y="{f(it[1][1])}" font-size="{f(it[3])}" font-family="sans-serif" '
                         f'text-anchor="middle" dominant-baseline="central" fill="{col}" stroke="none">{it[2]}</text>')
        L.append("</g>")
    L.append("</svg>")
    path.write_text("\n".join(L) + "\n")


def write_dxf(S, path: Path):
    """AutoCAD R12 ASCII DXF, mm, y up (y_dxf = H - y)."""
    out = ["0", "SECTION", "2", "HEADER", "9", "$INSUNITS", "70", "4", "9", "$MEASUREMENT", "70", "1",
           "0", "ENDSEC", "0", "SECTION", "2", "TABLES", "0", "TABLE", "2", "LAYER", "70", str(len(S))]
    for layer in S:
        out += ["0", "LAYER", "2", layer, "70", "0", "62", str(COLORS[layer][1]), "6", "CONTINUOUS"]
    out += ["0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]
    Y = lambda y: H_MM - y  # noqa: E731
    g = lambda v: f"{v:.4f}"  # noqa: E731
    for layer, items in S.items():
        for it in items:
            kind = it[0]
            if kind == "arc":
                c, R, a, b = it[1:]
                # image phi (0 = down, + = right) -> DXF angle (CCW from +x, y up) = phi - 90
                out += ["0", "ARC", "8", layer, "10", g(c[0]), "20", g(Y(c[1])), "30", "0", "40", g(R),
                        "50", g(a - 90), "51", g(b - 90)]
            elif kind == "circle":
                out += ["0", "CIRCLE", "8", layer, "10", g(it[1][0]), "20", g(Y(it[1][1])), "30", "0", "40", g(it[2])]
            elif kind == "line":
                out += ["0", "LINE", "8", layer, "10", g(it[1][0]), "20", g(Y(it[1][1])), "30", "0",
                        "11", g(it[2][0]), "21", g(Y(it[2][1])), "31", "0"]
            elif kind == "poly":
                pts = it[1] + ([it[1][0]] if it[2] else [])
                for (x1, y1), (x2, y2) in zip(pts[:-1], pts[1:]):
                    out += ["0", "LINE", "8", layer, "10", g(x1), "20", g(Y(y1)), "30", "0",
                            "11", g(x2), "21", g(Y(y2)), "31", "0"]
            elif kind == "text":
                (x, y), s, h = it[1:]
                out += ["0", "TEXT", "8", layer, "10", g(x), "20", g(Y(y)), "30", "0", "40", g(h), "1", s,
                        "72", "1", "73", "2", "11", g(x), "21", g(Y(y)), "31", "0"]
    out += ["0", "ENDSEC", "0", "EOF"]
    path.write_text("\n".join(out) + "\n")


def write_png(hs, path: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle
    f = np.fromfile(FRAME, np.uint16).reshape(H_PX, W_PX).astype(float)
    col = {3.0: "#257de0", 2.0: "#00b894", 1.0: "#f2a600", 0.5: "#ee7fac"}
    fig, ax = plt.subplots(figsize=(15, 6.6), dpi=110)
    lo, hi = np.percentile(f[20:270], [1, 99.5])
    ax.imshow(f, cmap="gray", vmin=lo, vmax=hi)
    for h in hs:
        D = h["diameter_mm"]
        r, c = h["px"]
        ax.add_patch(Circle((c, r), max(D * SC / 2, 1.2), fill=h["ligament_mm"] == "thru", fc=col[D], ec=col[D], lw=1.3))
    for kind, *a in shapes(hs)["GUIDES"]:
        if kind == "line":
            ax.plot([a[0][0] * SC, a[1][0] * SC], [a[0][1] * SC, a[1][1] * SC], color="#ffd400", lw=1.2, ls="--")
        elif kind == "poly" and len(a[0]) > 4:
            xy = np.array(a[0] + [a[0][0]]) * SC
            ax.plot(xy[:, 0], xy[:, 1], color="#ec4647", lw=1.2, ls="--")
    for kind, *a in shapes(hs)["LABELS"]:
        ax.text(a[0][0] * SC, a[0][1] * SC, a[1], color="w", fontsize=7.5 if a[2] < 2 else 10, ha="center", va="center")
    ax.set_xlim(-0.5, W_PX - 0.5)
    ax.set_ylim(270, 20)
    ax.set_title("Depth-vs-contrast drilling layout on the 2026-12-06 straight-on frame (front face, camera view). "
                 "Number = ligament (mm), T = through hole; red = suggested tapes.", fontsize=9.5)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    hs = holes()
    S = shapes(hs)
    for name, mirror, title in (("front", False, "FRONT face (heated, camera side) - do not engrave"),
                                ("back", True, "BACK face (drill side), mirrored")):
        T = transform(S, mirror, title)
        write_svg(T, args.out / f"layout_{name}.svg")
        write_dxf(T, args.out / f"layout_{name}.dxf")
    json.dump({"frame": str(FRAME.relative_to(REPO)), "scale_px_per_mm": SC, "inner_circle_px": INNER,
               "outer_circle_px": OUTER, "margin_mm": MARGIN, "spacing_mm": {f"{k:g}": v for k, v in SPACING.items()},
               "coords": "px = frame (row, col); front_mm = (x right, y down) from the frame's top-left, camera view; "
                         "back_mm = the same mirrored left-right (back face seen from behind)",
               "holes": hs}, open(args.out / "hole_layout.json", "w"), indent=1)
    if FRAME.exists():
        write_png(hs, args.out / "layout_overlay.png")
    print(f"wrote {len(hs)} holes to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
