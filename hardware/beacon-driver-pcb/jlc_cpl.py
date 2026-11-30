"""Write JLCPCB's placement file (CPL) so that JLCPCB's own footprints land on our pads.

JLCPCB places each part using the footprint from its own library, not ours, turned by the CPL's Rotation
(counter-clockwise, seen from the top). Its footprints often start at a different angle or origin from KiCad's:
on this board the SOT-23s are a half-turn apart, the AON7421 a quarter-turn, and the connectors are centred where
KiCad's start at pin 1. A plain KiCad position export would put those parts on wrong pads.

So for every JLCPCB-fitted part this script tries all four rotations of JLCPCB's footprint, fits it onto our pads
by pin number, and writes the rotation and centre that fit. It refuses to write anything if any of JLCPCB's pads
would land off the matching pad on our board.

JLCPCB's footprint data is in jlcpcb-footprints.json (read from JLCPCB's parts library; see its "source").
Pure Python, no KiCad needed:  python3 jlc_cpl.py   (build.py also calls write()).
"""
import csv
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "beacon-driver"
MAX_FIT_MM = 0.3      # worst distance between a fitted pin and our pad centre (pitch rounding in the libraries)
EDGE_MM = 0.05        # each of JLCPCB's pad centres must sit at least this far inside our matching pad


def sexp(text):
    tokens = re.findall(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+', text)
    stack = [[]]
    for t in tokens:
        if t == "(":
            stack.append([])
        elif t == ")":
            node = stack.pop()
            stack[-1].append(node)
        else:
            stack[-1].append(t[1:-1] if t.startswith('"') else t)
    return stack[0][0]


def find(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]


def rot(x, y, deg):
    """Turn (x, y) by deg counter-clockwise on screen (KiCad's convention, y grows downward)."""
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return x * c + y * s, -x * s + y * c


def pcb_pads(pcb_path):
    """Return the aux (drill/place) origin and {ref: {pad number: [pad, ...]}} in board mm (y down)."""
    pcb = sexp(open(pcb_path).read())
    ax, ay = map(float, find(find(pcb, "setup")[0], "aux_axis_origin")[0][1:3])
    parts = {}
    for fp in find(pcb, "footprint"):
        at = find(fp, "at")[0]
        fx, fy, fr = float(at[1]), float(at[2]), float(at[3]) if len(at) > 3 else 0.0
        ref = [p[2] for p in find(fp, "property") if p[1] == "Reference"][0]
        pads = {}
        for p in find(fp, "pad"):
            pa = find(p, "at")[0]
            dx, dy = rot(float(pa[1]), float(pa[2]), fr)
            prims = []
            for pr in find(p, "primitives"):
                for poly in find(pr, "gr_poly"):
                    prims.append([(float(q[1]), float(q[2])) for q in find(find(poly, "pts")[0], "xy")])
            anchor = "rect"
            for o in find(p, "options"):
                for a in find(o, "anchor"):
                    anchor = a[1]
            pads.setdefault(p[1], []).append({
                "x": fx + dx, "y": fy + dy, "angle": float(pa[3]) if len(pa) > 3 else 0.0,  # file angle is absolute
                "shape": p[3], "w": float(find(p, "size")[0][1]), "h": float(find(p, "size")[0][2]),
                "prims": prims, "anchor": anchor})
        parts[ref] = pads
    return (ax, ay), parts


def _in_poly(x, y, poly):
    inside = False
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i], poly[i - 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def _poly_edge_dist(x, y, poly):
    best = float("inf")
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i], poly[i - 1]
        dx, dy = x2 - x1, y2 - y1
        L = dx * dx + dy * dy
        t = 0.0 if L == 0 else max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / L))
        best = min(best, math.hypot(x - x1 - t * dx, y - y1 - t * dy))
    return best


def depth_inside(pad, px, py):
    """How far (mm) the point sits inside the pad's copper; negative if outside."""
    lx, ly = rot(px - pad["x"], py - pad["y"], -pad["angle"])
    hw, hh = pad["w"] / 2, pad["h"] / 2
    shape = pad["anchor"] if pad["shape"] == "custom" else pad["shape"]
    if shape == "circle":
        d = hw - math.hypot(lx, ly)
    elif shape == "oval":
        r = min(hw, hh)
        ex, ey = max(hw - r, 0), max(hh - r, 0)
        d = r - math.hypot(max(abs(lx) - ex, 0), max(abs(ly) - ey, 0))
    else:  # rect / roundrect (corner rounding ignored: pad centres sit far from corners)
        d = min(hw - abs(lx), hh - abs(ly))
    for poly in pad["prims"]:
        if _in_poly(lx, ly, poly):
            d = max(d, _poly_edge_dist(lx, ly, poly))
    return d


def fit(our, jlc):
    """Best rotation (deg) and centre (board mm) for JLCPCB's footprint, plus the fit error and the worst pad depth."""
    alias = jlc.get("alias", {})
    pins = jlc.get("fit_pins") or sorted({n for n, _, _ in jlc["pads"] if n in our and n not in alias})
    best = None
    for deg in (0, 90, 180, 270):
        pairs = []
        for n, x, y in jlc["pads"]:
            if n in pins:
                pairs.append(((our[n][0]["x"], our[n][0]["y"]), rot(x, y, deg)))
        if not pairs:
            raise SystemExit("no shared pin numbers to fit")
        cx = sum(o[0] - j[0] for o, j in pairs) / len(pairs)
        cy = sum(o[1] - j[1] for o, j in pairs) / len(pairs)
        err = max(math.hypot(o[0] - cx - j[0], o[1] - cy - j[1]) for o, j in pairs)
        if best is None or err < best[0]:
            best = (err, deg, cx, cy)
    err, deg, cx, cy = best
    depth = float("inf")
    for n, x, y in jlc["pads"]:
        target = alias.get(n, n)
        jx, jy = rot(x, y, deg)
        cands = our.get(target, [])
        d = max((depth_inside(p, cx + jx, cy + jy) for p in cands), default=-1.0)
        depth = min(depth, d)
    return deg, cx, cy, err, depth


def write(pcb_path, design, out_csv, lib_path=os.path.join(HERE, "jlcpcb-footprints.json")):
    lib = json.load(open(lib_path))["parts"]
    (ax, ay), parts = pcb_pads(pcb_path)
    rows, problems = [], []
    for c in design["components"]:
        if not c["jlcpcb"]:
            continue
        ref, code = c["ref"], c["lcsc"]
        if code not in lib:
            problems.append("%s: no JLCPCB footprint data for %s in jlcpcb-footprints.json" % (ref, code))
            continue
        deg, cx, cy, err, depth = fit(parts[ref], lib[code])
        if err > MAX_FIT_MM or depth < EDGE_MM:
            problems.append("%s (%s): best fit at %d deg misses by %.2f mm, pad depth %.2f mm"
                            % (ref, code, deg, err, depth))
        rows.append((ref, cx - ax, ay - cy, deg, err, depth))
    if problems:
        raise SystemExit("JLCPCB placement check failed:\n  " + "\n  ".join(problems))

    def refkey(r):
        stem = r[0].rstrip("0123456789")
        return (stem, int(r[0][len(stem):] or 0))
    rows.sort(key=refkey)
    with open(out_csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for ref, x, y, deg, _, _ in rows:
            # the place origin is the board's bottom-left corner, so these are board coordinates with y up
            w.writerow([ref, "%.3fmm" % x, "%.3fmm" % y, "Top", "%d" % deg])
    worst = max(rows, key=lambda r: r[4])
    shallow = min(rows, key=lambda r: r[5])
    print("  JLCPCB placement: %d parts fitted to JLCPCB's footprints; worst pin fit %.2f mm (%s); "
          "every JLCPCB pad at least %.2f mm inside our pad (%s)"
          % (len(rows), worst[4], worst[0], shallow[5], shallow[0]))
    return rows


if __name__ == "__main__":
    design = json.load(open(os.path.join(HERE, "design.json")))
    write(os.path.join(HERE, NAME + ".kicad_pcb"), design, os.path.join(HERE, "jlcpcb", NAME + "-cpl.csv"))
    sys.exit(0)
