"""Rough print estimate (grams of filament and print time) for the housing STLs, without a slicer.

It slices each part every layer the way a slicer roughly does: N wall lines around every outline, solid top and
bottom skins, sparse infill in what's left. Time comes from ASSUMED speeds for a 0.4 mm nozzle (below): an ordinary
printer by default, or a fast one (--fast). Use it to COMPARE designs and settings. A real slicer with your printer's
profile gives the true numbers (accelerations, travel and cooling stops make real prints slower than this).

Run:  hardware/.venv/bin/python hardware/enclosure/print_estimate.py [--layer 0.28] [--fast] [stl ...]
      (default: stl/cover.stl and stl/base.stl)
"""

from __future__ import annotations

import argparse
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from manifold3d import CrossSection, JoinType, Manifold, Mesh, OpType

HERE = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Settings:
    """The README's print settings. Speeds are assumptions: moderate speeds for an ordinary bed-slinger printer."""
    layer: float = 0.2
    width: float = 0.45  # extrusion width
    walls: int = 4
    top: int = 5
    bottom: int = 5
    infill: float = 0.25  # gyroid
    v_outer: float = 25.0  # mm/s, outside wall line
    v_wall: float = 45.0  # inner wall lines
    v_solid: float = 40.0  # top/bottom skin and gap fill
    v_infill: float = 80.0
    per_layer_s: float = 2.0  # travel, retraction, layer change
    max_flow: float = 1e9  # mm^3/s the hot end can melt (no limit at the ordinary speeds)
    density: float = 1.07  # ASA g/cm^3
    filament_d: float = 1.75


# Assumed fast CoreXY printer: much higher speeds, limited by how fast the hot end can melt ASA.
FAST = dict(v_outer=150.0, v_wall=250.0, v_solid=150.0, v_infill=250.0, per_layer_s=1.0, max_flow=15.0)


def load_stl(path: Path) -> Manifold:
    data = path.read_bytes()
    n = struct.unpack("<I", data[80:84])[0]
    rec = np.frombuffer(data[84:84 + 50 * n], dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    v = rec["v"].reshape(-1, 3)
    uniq, idx = np.unique(v, axis=0, return_inverse=True)
    return Manifold(Mesh(vert_properties=uniq.astype(np.float32), tri_verts=idx.reshape(-1, 3).astype(np.uint32)))


def perimeter(cs: CrossSection) -> float:
    total = 0.0
    for p in cs.to_polygons():
        p = np.asarray(p)
        total += float(np.linalg.norm(p - np.roll(p, -1, axis=0), axis=1).sum())
    return total


def estimate(m: Manifold, s: Settings = Settings()) -> dict:
    bb = m.bounding_box()
    zs = np.arange(bb[2] + s.layer / 2, bb[5], s.layer)
    layers = [m.slice(float(z)) for z in zs]
    inner = [cs.offset(-s.walls * s.width, JoinType.Round) if not cs.is_empty() else CrossSection() for cs in layers]
    a_wall = a_skin = a_infill = 0.0
    t = 0.0
    n = len(layers)
    for i, cs in enumerate(layers):
        if cs.is_empty():
            continue
        A = cs.area()
        if i - s.bottom < 0 or i + s.top >= n:
            core = CrossSection()  # first and last layers are solid
        else:
            core = CrossSection.batch_boolean(inner[i - s.bottom:i + s.top + 1], OpType.Intersect)
        Ai = inner[i].area()
        Ac = min(core.area(), Ai)
        wall, skin, infill = A - Ai, Ai - Ac, Ac
        a_wall += wall
        a_skin += skin
        a_infill += infill
        L_outer = perimeter(cs)
        L_walls = wall / s.width
        line = s.width * s.layer  # mm^2 per line

        def run(length, v):
            return length / min(v, s.max_flow / line)

        t += run(L_outer, s.v_outer) + run(max(L_walls - L_outer, 0.0), s.v_wall)
        t += run(skin / s.width, s.v_solid) + run(infill * s.infill / s.width, s.v_infill) + s.per_layer_s
    vol = (a_wall + a_skin + a_infill * s.infill) * s.layer  # mm^3 of plastic
    return {"layers": n, "solid_cm3": m.volume() / 1000, "plastic_cm3": vol / 1000,
            "grams": vol / 1000 * s.density, "metres": vol / (np.pi * (s.filament_d / 2) ** 2) / 1000,
            "hours": t / 3600}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("stl", nargs="*", type=Path, default=[HERE / "stl" / "cover.stl", HERE / "stl" / "base.stl"])
    ap.add_argument("--layer", type=float, default=0.2, help="layer height, mm")
    ap.add_argument("--fast", action="store_true", help="assume a fast CoreXY printer")
    args = ap.parse_args()
    s = Settings(layer=args.layer, **(FAST if args.fast else {}))
    print(f"{args.layer} mm layers, {'fast' if args.fast else 'ordinary'} printer (assumed speeds)")
    tot_g = tot_h = 0.0
    for p in args.stl:
        r = estimate(load_stl(p), s)
        tot_g += r["grams"]
        tot_h += r["hours"]
        print(f"{p.name:12s} {r['layers']:4d} layers, solid {r['solid_cm3']:6.1f} cm^3 -> printed {r['grams']:5.0f} g "
              f"({r['metres']:4.1f} m of 1.75 mm filament), about {r['hours']:.1f} h")
    print(f"{'total':12s} {tot_g:.0f} g, about {tot_h:.1f} h (estimate; check in your slicer)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
