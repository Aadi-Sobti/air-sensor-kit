"""Generates the 3D-printable outdoor housing (STL files) for the v1 air sensor kit.

Two printed parts, no screws inside, no tools:
  * cover.stl - the part that stays on the wall: a round body with a curved (domed) top, a drip edge and
                overhang, and a mounting plate on the back (2 keyholes for screws, 2 pairs of strap slots
                for zip ties on a pole or railing). Open at the bottom.
  * base.stl  - everything else is held by the base: a holder the dust sensor stands in (air openings
                facing down), two rails the WiFi board slides down into, a bin for the small adapter board,
                a round post the USB cable wraps around (strain relief), and an insect grille at the bottom.
                It pushes up into the cover and turns about 25 degrees until it clicks (bayonet twist lock).

Air path (PurpleAir-style: sensors at the bottom, facing down, under a rain hood). Outside air comes up through
the bottom grille into a small chamber under the dust sensor's inlet. A divider wall runs from the grille up to
the sensor's face, so the fan's exhaust leaves through a separate chamber and can't be breathed in again
(Plantower's rule). The grille is 2 mm slots: far more open area than the sensor's own inlet, so it doesn't
restrict the flow, but it keeps out wasps, spiders and beetles.

Run:  hardware/.venv/bin/python hardware/enclosure/make_enclosure.py [--preview DIR]
Needs: manifold3d (Apache-2.0), numpy (BSD); matplotlib only for --preview.
All sizes are in millimetres. Coordinates (assembled, locked): z up (z = 0 = bottom of the base), y toward the
wall, x to the right when you face the sensor. Part sizes and their sources are in README.md -> "Part sizes".
Engineering checks (strength, walls, overhangs, fit, inlet area) are in check_strength.py.
"""

from __future__ import annotations

import argparse
import math
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from manifold3d import CrossSection, JoinType, Manifold, OpType, set_circular_segments

set_circular_segments(48)  # library default, unchanged: the beacon case scripts import this module
SEG = 120  # segments per full circle for this housing's round parts (passed explicitly)
HERE = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Parts:
    """Bought parts (sources in README.md -> Part sizes). The PMS5003T body is the same as the PMS5003."""
    pms_l: float = 50.0  # inlet/outlet face is pms_l x pms_t; Plantower drawing 50.00
    pms_t: float = 21.2  # drawing 20.90; the PMS5003S drawing gives 21.20, so use the larger
    pms_tall: float = 38.0
    pms_inlet_span: tuple = (4.75, 19.25)  # 4 inlet holes, centres 6-18 mm from one end, ~2.2-2.5 mm across
    pms_inlet_area: float = 4 * math.pi * 1.25 ** 2  # 4 holes of 2.5 mm (upper bound) = 19.6 mm^2
    pms_fan_span: tuple = (26.8, 44.8)  # fan outlet, 18 mm across, centre 35.8 mm from the same end
    pms_fan_area: float = math.pi * (9.0 ** 2 - 6.0 ** 2)  # ring between the R9 rim and the R6 hub
    pms_plug_up: float = 14.0  # cable plug on the top face + the bend of its cable
    mcu_l: tuple = (57.0, 59.0)  # NodeMCU V3 LoLin: sources disagree, so check the range
    mcu_w: tuple = (30.5, 31.5)
    mcu_pcb: float = 1.6  # not published; the rails take 1.0-1.8
    mcu_front: float = 4.5  # tallest top-side part (ESP-12 can, micro-USB socket, buttons) incl. margin
    mcu_pin_free: float = 9.4  # header pins start >= 9.45 mm from each short edge (15 pins centred on 57 mm)
    header: float = 2.5  # header plastic under the board
    jumper: float = 16.5  # header plastic + Dupont housing (Pololu 1900 / 965: 14 mm housing)
    jumper_bend: float = 6.0
    jumper_top: float = 12.0  # highest wire (D1) is the 2nd pin from the top end: its housing ends ~13 mm down
    usb_mold: tuple = (10.8, 6.4, 25.6)  # micro-USB overmold (Molex 68784)
    usb_gap: float = 2.5  # board edge to the start of the overmold
    cable_d: tuple = (3.0, 5.0)  # USB cable jacket, thin to thick
    adapter: tuple = (20.0, 18.0, 9.0)  # PMS adapter board incl. header + socket (sellers: 17-20 x 11-18)


@dataclass(frozen=True)
class Fit:
    wall: float = 1.8  # cover body wall: 4 lines of a 0.4 mm nozzle (was 2.4; thinned 2026-12-20 to print faster)
    gap: float = 0.3  # radial gap between base and cover (0.6 on the diameter)
    part: float = 0.3  # gap around the dust sensor, per side
    rail: float = 0.2  # gap each side of the WiFi board in its rails
    slat: float = 1.6  # grille bar (4 lines of a 0.4 mm nozzle)
    slot: float = 2.0  # grille opening
    twist: float = 25.0  # degrees to lock
    overhang: float = 7.0  # drip edge sticks out this far past the body


P, F = Parts(), Fit()

# ---------------------------------------------------------------- base layout (plan view)
R_CLEAR = 36.7  # base outer radius above the ring (the neck); everything above the ring fits inside it
RB = R_CLEAR + F.gap  # cover band inner radius
RIN = 38.6  # cover inner radius above the band (unchanged when the wall was thinned, so nothing inside moves)
RO = RIN + F.wall  # cover outer radius
R_RIM = RO + F.overhang
NECK_IN = R_CLEAR - 2.0
RING_OUT, RING_IN = 39.4, 37.0  # grip ring below the cover (1.0 mm inside the cover's outer wall); 2.4 thick (was 3.0)
SLAT_TOP = 5.0  # floor level the parts above are measured from (the cable rests on the grille at or below it)
GRILLE_H = 3.0  # grille bar depth (was 5; still a 2 mm slot, so the insect barrier is unchanged)
PMS_Z = SLAT_TOP + 10.0  # sensor face: a 10 mm chamber under it (PurpleAir recesses ~7 mm)
W = 1.6  # wall of holders/bins/rails: 4 lines of a 0.4 mm nozzle; inside, out of the weather (was 2.0)
SX = P.pms_l / 2 + F.part  # sleeve inner half-length (x)
SY0 = -21.7  # sleeve inner front (y)
SY1 = SY0 + P.pms_t + 2 * F.part
SLEEVE_TOP = PMS_Z + 26.0
DIV = 1.0  # divider half-thickness, centred at x = 0 (25 mm from either end of the sensor)
LEDGE = 2.3  # end ledges under the sensor (inlet holes start 4.75 mm in)
PCB_Y0 = 7.5  # WiFi board: front (parts side, facing the dust sensor)
PCB_Y1 = PCB_Y0 + P.mcu_pcb
MCU_Z = 48.0  # bottom edge of the WiFi board (USB end down)
RAIL_X = 14.0  # rail groove starts here (a 31.5 mm board's edge goes 1.75 mm into it)
RAIL_X1 = 16.0  # rail groove bottom (0.25 mm past a 31.5 mm board)
RAIL_TOP = MCU_Z + 9.0  # rails stop before the first header pin
PIL_Y0, PIL_Y1 = PCB_Y0 - F.rail - W, PCB_Y1 + F.rail + W
POST = (0.0, 22.9)  # cable post centre
POST_R = 6.5  # cable bend radius 6.5 + half the cable (~2.4 x a 3.5 mm cable)
POST_TOP = 23.0  # room for 3 turns of a 5 mm cable on the grille
CABLE_TURNS = 3
CABLE_X = -(POST_R + 2.25)  # cable leaves the post here and runs back to the notch
CABLE_SLOT = 4.5
BIN_X, BIN_Y1 = 11.0, SY0 - W  # adapter bin: inner half-width, back
BIN_Y0 = BIN_Y1 - P.adapter[2] - 0.6
BIN_TOP = 24.0
NECK_TOP = 32.0  # was 36: the click moved 4 mm down (shorter band and neck)
SHOULDER_Z, SHOULDER_R = 9.8, 39.0  # ring top, rising slightly toward the middle
# bayonet: 3 lugs (one wider, so it only fits one way), angles in the locked position
LUG_Z0, LUG_H = 14.0, 5.0
LUG_OUT = 1.5  # radial
LUG_TOP_GAP = 0.6  # above the lug: more than the shoulder gap, so drops land on the shoulder, not the lugs
LUGS = ((270.0, 16.0), (30.0, 11.0), (150.0, 11.0))  # (angle deg, arc width mm)
GROOVE_R = R_CLEAR + LUG_OUT + 0.4  # = 38.6 = RIN: leaves the full 1.8 mm wall behind each groove
# click: two flexing arms in the neck wall, each with a bump that drops into a notch in the cover
FLEX_L = 14.0  # arm length (along the wall)
FLEX_Z0 = 11.0  # arm root bottom; the arm's lower edge rises 45 deg (prints without support)
BUMP_OUT = 0.9  # bump height above the neck surface (so the arm flexes 0.9 - 0.3 = 0.6 mm)
BUMP_W = 3.5
BUMP_Z = (27.0, 31.0)
BUMPS = (82.0, 202.0)  # bump angle, locked
NOTCH_R = RB + 0.8
BAND_Z0, BAND_Z1 = 10.0, NECK_TOP + 2.0  # cover band (thick part that holds the lock)


def deg_of(arc: float, r: float) -> float:
    return math.degrees(arc / r)


# ---------------------------------------------------------------- small helpers
def box(x0, y0, z0, x1, y1, z1) -> Manifold:
    return Manifold.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])


def rounded_box(x0, y0, z0, x1, y1, z1, r) -> Manifold:
    """Shared helper (used by hardware/beacon*/)."""
    cs = CrossSection.square([x1 - x0 - 2 * r, y1 - y0 - 2 * r]).translate([r, r]).offset(r, JoinType.Round)
    return cs.extrude(z1 - z0).translate([x0, y0, z0])


def cyl(x, y, z0, z1, d) -> Manifold:
    """Shared helper (used by hardware/beacon*/): vertical cylinder by DIAMETER."""
    return Manifold.cylinder(z1 - z0, d / 2).translate([x, y, z0])


def rcyl(x, y, z0, z1, r, r_top=None) -> Manifold:
    """Vertical cylinder or cone by radius, with this housing's segment count."""
    return Manifold.cylinder(z1 - z0, r, r if r_top is None else r_top, SEG).translate([x, y, z0])


def poly(pts) -> CrossSection:
    pts = [tuple(p) for p in pts]
    a = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]))
    return CrossSection([pts if a > 0 else pts[::-1]])


def revolve(pts, start_deg=0.0, span_deg=360.0) -> Manifold:
    """Revolve an (r, z) outline. start/span in degrees, counter-clockwise seen from above."""
    n = max(6, int(SEG * span_deg / 360.0))
    m = Manifold.revolve(poly(pts), n, span_deg)
    return m.rotate([0, 0, start_deg]) if start_deg else m


def prism_xz(pts, y0, y1) -> Manifold:
    """Extrude an outline drawn in the (x, z) plane along y from y0 to y1."""
    return poly(pts).extrude(y1 - y0).rotate([90, 0, 0]).translate([0, y1, 0])


def prism_yz(pts, x0, x1) -> Manifold:
    """Extrude an outline drawn in the (y, z) plane along x from x0 to x1."""
    return poly(pts).extrude(x1 - x0).rotate([90, 0, 90]).translate([x0, 0, 0])


def on_cylinder(m: Manifold, theta0_deg: float) -> Manifold:
    """Wrap a solid drawn in local (s = arc length, r = radius, z) onto a cylinder starting at theta0.
    The (s, r, z) -> (x, y, z) map turns the solid inside out, so it is mirrored first (s -> -s) to keep the
    faces pointing outward."""
    m = m.mirror([1, 0, 0]).refine_to_length(1.0)
    t0 = math.radians(theta0_deg)

    def f(v):
        v = np.asarray(v, dtype=np.float64)
        th = t0 - v[:, 0] / v[:, 1]
        return np.column_stack([v[:, 1] * np.cos(th), v[:, 1] * np.sin(th), v[:, 2]])

    out = m.warp_batch(f)
    assert out.volume() > 0, "wrapped solid is inside out"
    return out


def teardrop_y(x, z, r, y0, y1) -> Manifold:
    """Hole through a vertical plate (along y) with a 45 deg pointed top, so it prints without support."""
    c = poly([(x + r * math.cos(math.radians(a)), z + r * math.sin(math.radians(a))) for a in range(-135, 136, 15)]
             + [(x, z + r * math.sqrt(2))])
    return c.extrude(y1 - y0).rotate([-90, 0, 0]).translate([0, y0, 0])


def slot_y(x0, x1, z0, z1, y0, y1) -> Manifold:
    """Rectangular hole through a vertical plate (along y) with a 45 deg gable top."""
    xm, h = (x0 + x1) / 2, (x1 - x0) / 2
    return prism_xz([(x0, z0), (x1, z0), (x1, z1), (xm, z1 + h), (x0, z1)], y0, y1)


# ---------------------------------------------------------------- cover
ROOF_T = 2.25  # roof thickness, measured square to the surface (was 2.5; the roof-press check needs >= 2.21)
ROOF_BULGE = 6.0  # the outer half of the roof curves outward this much (a bell shape); 0 = straight cone
RIM_H = 2.5  # vertical face of the drip edge
R_EAVE_IN = R_RIM - 3.4  # the hollow under the drip edge reaches out to here


def roof_inner(r, z_c: float):
    """Ceiling height at radius r. Inner half: a 45 deg cone; outer half: steeper (curved), so it never
    overhangs more than 45 deg when printed upright. z_c is where a plain 45 deg cone would meet the wall."""
    r = np.asarray(r, dtype=np.float64)
    bulge = np.where(r >= R_RIM / 2, ROOF_BULGE * np.sin(np.pi * np.clip(r, 0, R_RIM) / R_RIM), ROOF_BULGE)
    return z_c + RIN - r + bulge


def roof_outer_pts(z_c: float):
    """Outer roof: the ceiling offset outward by ROOF_T (round at the tip), ending at the drip edge."""
    r = np.linspace(0.0, R_RIM + 8.0, 90)
    z = roof_inner(r, z_c)
    dz = np.gradient(z, r)
    n = np.column_stack([-dz, np.ones_like(dz)])
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    q = np.column_stack([r, z]) + ROOF_T * n
    tip = [(ROOF_T * math.cos(math.radians(a)), z[0] + ROOF_T * math.sin(math.radians(a))) for a in range(90, 45, -5)]
    q = q[q[:, 0] > tip[-1][0] + 1e-6]
    inside = q[q[:, 0] < R_RIM]
    nxt = q[len(inside)]
    last = inside[-1]
    z_rim = last[1] + (nxt[1] - last[1]) * (R_RIM - last[0]) / (nxt[0] - last[0])
    return tip + [tuple(p) for p in inside] + [(R_RIM, float(z_rim))]


def cover_levels(z_c: float):
    """(bottom of the drip edge, top of the roof) for a given cone start z_c."""
    pts = roof_outer_pts(z_c)
    return pts[-1][1] - RIM_H, pts[0][1]


def cover_outline(z_c: float):
    z_rim, _ = cover_levels(z_c)
    outer = [(RB + 0.8, BAND_Z0), (RO, BAND_Z0), (RO, z_rim - F.overhang), (R_RIM, z_rim)]
    outer += roof_outer_pts(z_c)[::-1]
    # inside: the ceiling, which also runs out under the drip edge (keeps that ring hollow)
    rr = np.linspace(0.0, R_EAVE_IN, 50)
    ceiling = [(float(a), float(b)) for a, b in zip(rr, roof_inner(rr, z_c))]
    peak = ceiling[-1][1]
    inner = ceiling + [(RIN, peak - (R_EAVE_IN - RIN)), (RIN, BAND_Z1 + (RIN - RB)), (RB, BAND_Z1),
                       (RB, BAND_Z0 + 0.8)]
    return outer + inner


Z_C = None  # set by layout(): cone start, from the stand-in parts


def mount_plate(z_c: float) -> Manifold:
    """Flat back plate with keyholes, strap slots and two rails that touch the wall (or hug a pole)."""
    z_rim, _ = cover_levels(z_c)
    top = z_rim + RIM_H
    py0, py1, wall = 46.0, 46.0 + PLATE_T, 54.0
    # plate with a sloped top so rain runs off backwards
    plate = prism_yz([(py0, BAND_Z0), (py1, BAND_Z0), (py1, top - 2.5), (py0 + 2.5, top - 0.2), (py0, top)],
                     -PLATE_X, PLATE_X)
    for sx in (-1, 1):
        x0, x1 = sorted((sx * (PLATE_X - 4.0), sx * PLATE_X))
        plate += prism_yz([(py1 - 0.5, BAND_Z0), (wall, BAND_Z0), (wall, top - (wall - py0) - 1),
                           (py1 - 0.5, top - (py1 - py0) - 0.5)], x0, x1)
    # the strap bridges (between each pair of slots) keep the old 5 mm, as pads on the back with 45 deg ends
    for zs in STRAPS:
        z0, z1 = zs - 3.0, zs + 10.0 + 4.5 + 3.0
        plate += prism_yz([(py1 - 0.5, z0), (py1 + STRAP_PAD, z0 + STRAP_PAD + 0.5), (py1 + STRAP_PAD, z1),
                           (py1 - 0.5, z1 + STRAP_PAD + 0.5)], -8.0, 8.0)
        x0, x1 = sorted((sx * 12.5, sx * 15.5))  # webs from the body to the plate
        plate += prism_yz([(34.0, BAND_Z0), (py0 + 0.5, BAND_Z0), (py0 + 0.5, top - 0.5), (34.0, top - 0.5)], x0, x1)
    # keyholes for #8 / 4 mm pan-head screws: big hole below, slot above (hang it, then it slides down)
    for zk in KEYHOLES:
        plate -= teardrop_y(0, zk, 5.0, py0 - 1, wall + 1)
        plate -= slot_y(-2.3, 2.3, zk, zk + 8.0, py0 - 1, wall + 1) + teardrop_y(0, zk + 8.0, 2.3, py0 - 1, wall + 1)
    # strap slots for zip ties up to 9 mm wide: the strap goes in one slot, across the front, out the other
    for zs in STRAPS:
        for sx in (-1, 1):
            plate -= slot_y(*sorted((sx * 8.0, sx * 12.5)), zs, zs + 10.0, py0 - 1, wall + 1)
    return plate


MARK_Z = 24.0  # alignment marks on the cover, above the grooves
PLATE_X = 21.0  # half-width of the back plate
PLATE_T = 3.0  # back plate (was 5.0); the screw heads still stand 9 mm out from the wall
STRAP_PAD = 2.0  # extra behind the strap bridges, so they stay 5 mm thick
KEYHOLES = (33.0, 69.0)  # big-hole centres; the slot runs 8 mm up from each
STRAPS = (14.0, 50.0)  # strap slot bottoms (slots are 10 mm tall)


def make_cover(z_c: float) -> Manifold:
    body = revolve(cover_outline(z_c))
    # keep the plate and webs out of the inside (they end 0.3 mm into the wall)
    inside = Manifold.cylinder(z_c - BAND_Z0 + 1, RIN + 0.3, -1, SEG).translate([0, 0, BAND_Z0])
    body += mount_plate(z_c) - inside
    cuts = []
    gtop = LUG_Z0 + LUG_H + LUG_TOP_GAP
    groove = [(RB - 0.5, LUG_Z0), (GROOVE_R, LUG_Z0), (GROOVE_R, gtop), (RB - 0.5, gtop + GROOVE_R - RB + 0.5)]
    entry = [(RB - 0.5, BAND_Z0 - 1), (GROOVE_R, BAND_Z0 - 1), (GROOVE_R, gtop), (RB - 0.5, gtop + GROOVE_R - RB + 0.5)]
    for ang, w in LUGS:
        dw = deg_of(w, R_CLEAR)
        de = deg_of(w + 1.0, R_CLEAR)
        cuts.append(revolve(groove, ang - F.twist - de / 2, F.twist + de))  # lug path while turning
        cuts.append(revolve(entry, ang - F.twist - de / 2, de))  # straight-in channel
    ntop = BUMP_Z[1] + 1.0
    notch = [(RB - 0.5, BAND_Z0 - 1), (NOTCH_R, BAND_Z0 - 1), (NOTCH_R, ntop), (RB - 0.5, ntop + NOTCH_R - RB + 0.5)]
    for ang in BUMPS:
        dn = deg_of(BUMP_W + 0.6, R_CLEAR)
        cuts.append(revolve(notch, ang - dn / 2, dn))  # click notch (locked)
        cuts.append(revolve(notch, ang - F.twist - dn / 2, dn))  # bump comes up here
    # alignment marks on the front of the band: a bar where you push in, a triangle where it locks
    cuts.append(mark_bar(270.0 - F.twist, RO, MARK_Z, MARK_Z + 8))  # above the lug grooves
    cuts.append(mark_triangle(270.0, RO, MARK_Z, down=True))
    return body - Manifold.batch_boolean(cuts, OpType.Add)


def mark_triangle(ang, r, z0, down: bool) -> Manifold:
    """Debossed 0.6 mm triangle (6 mm) on a cylinder at angle ang. down=True points down."""
    pts = [(-3.0, z0 + 6), (3.0, z0 + 6), (0.0, z0)] if down else [(-3.0, z0), (3.0, z0), (0.0, z0 + 6)]
    tri = poly(pts).extrude(2.0).rotate([90, 0, 0]).translate([0, -r + 0.6, 0])  # cuts 0.6 mm into the surface
    return tri.rotate([0, 0, ang + 90])


def mark_bar(ang, r, z0, z1) -> Manifold:
    return box(-0.8, -r - 1.4, z0, 0.8, -r + 0.6, z1).rotate([0, 0, ang + 90])


# ---------------------------------------------------------------- base
def flexure_slot(root_deg: float) -> Manifold:
    """Slot that frees one click arm from the neck wall. Drawn in (s, r, z) then wrapped onto the wall."""
    L, z0, top = FLEX_L, FLEX_Z0, NECK_TOP + 1.0
    sl = poly([(0, z0 - 1.0), (L, z0 + L - 1.0), (L + 1.0, z0 + L - 1.0), (L + 1.0, top), (L, top), (L, z0 + L),
               (0, z0)])
    m = sl.extrude(4.0).translate([0, 0, NECK_IN - 1.0])  # (s, z, r)
    m = m.transform([[1, 0, 0, 0], [0, 0, 1, 0], [0, 1, 0, 0]])  # -> (s, r, z)
    return on_cylinder(m, root_deg)


def bump(ang_deg: float) -> Manifold:
    r0, r1, h = R_CLEAR - 0.3, R_CLEAR + BUMP_OUT, BUMP_W / 2
    z0, z1 = BUMP_Z
    pts = []
    for (s, r) in ((-h, r0), (h, r0), (-0.6, r1), (0.6, r1)):
        lift = (r - r0)  # 45 deg underside
        pts += [(s, r, z0 + lift), (s, r, z1)]
    m = Manifold.hull_points(pts)
    return on_cylinder(m, ang_deg)


def lug(ang: float, w: float) -> Manifold:
    d = deg_of(w, R_CLEAR)
    z0, z1, ro = LUG_Z0 + 0.2, LUG_Z0 + LUG_H, R_CLEAR + LUG_OUT
    return revolve([(NECK_IN + 0.5, z0), (ro, z0), (ro, z1), (NECK_IN + 0.5, z1 + ro - NECK_IN - 0.5)], ang - d / 2, d)


def make_base(with_bumps: bool = True) -> Manifold:
    # ring top: the cover's bottom edge rests on it (0.27 mm gap); sloped so water runs out of the joint
    ring = revolve([(RING_IN, 0.0), (RING_OUT, 0.0), (RING_OUT, 9.2), (SHOULDER_R, SHOULDER_Z - 0.2),
                    (R_CLEAR, SHOULDER_Z), (R_CLEAR, NECK_TOP),
                    (NECK_IN, NECK_TOP), (NECK_IN, 9.7), (RING_IN, 9.7 - (RING_IN - NECK_IN))])  # 45 deg step inside
    parts = [ring]
    # grip ribs on the ring
    for k in range(36):
        a = k * 10.0 + 5.0
        if abs(((a - 103.0 + 180) % 360) - 180) < 12 or abs(((a - 270.0 + 180) % 360) - 180) < 10:
            continue  # cable notch and the alignment mark
        rib = prism_yz([(-RING_OUT + 0.3, 0), (-RING_OUT - 0.8, 0), (-RING_OUT - 0.8, 7.0), (-RING_OUT + 0.3, 8.1)],
                       -1.0, 1.0)
        parts.append(rib.rotate([0, 0, a + 90]))
    # grille: bars along y (one of them is the divider line at x = 0), two cross bars, clipped to the ring
    pitch = F.slat + F.slot
    bars = [box(k * pitch - F.slat / 2, -40, 0, k * pitch + F.slat / 2, 40, GRILLE_H) for k in range(-11, 12)]
    bars += [box(-40, yc - F.slat / 2, 0, 40, yc + F.slat / 2, GRILLE_H) for yc in (-6.0, 17.0)]
    grille = Manifold.batch_boolean(bars, OpType.Add) ^ Manifold.cylinder(GRILLE_H, RING_IN + 0.2, -1, SEG)
    parts.append(grille)
    # dust sensor holder: four walls from the grille up, ledges at both ends, divider in the middle
    sleeve = box(-SX - W, SY0 - W, 0, SX + W, SY1 + W, SLEEVE_TOP) - box(-SX, SY0, -1, SX, SY1, SLEEVE_TOP + 1)
    # windows above the sensor's face (less plastic, and a finger gets in to lift the sensor out). Gable tops
    # print without support; everything below the sensor's face stays closed, so the two air chambers are unchanged.
    wz0 = PMS_Z + 3.0
    for xa, xb in ((-SX + 6.0, -DIV - 2.0), (DIV + 2.0, SX - 6.0)):  # back wall, either side of the middle
        sleeve -= slot_y(xa, xb, wz0, wz0 + 9.0, SY1 - 1, SY1 + W + 1)
    for sx in (-1, 1):  # both ends
        sleeve -= slot_y(SY0 + 4.0, SY1 - 4.0, wz0, wz0 + 9.0, -1, 1).rotate([0, 0, 90]).translate(
            [sx * (SX + W / 2), 0, 0])
    for sx in (-1, 1):  # end ledges with a 45 deg underside
        x_in, x_out = sx * (SX - LEDGE), sx * SX
        parts.append(prism_xz([(x_out, PMS_Z - LEDGE - 2.0), (x_out, PMS_Z), (x_in, PMS_Z), (x_in, PMS_Z - 1.5),
                               (x_out - sx * 0.01, PMS_Z - LEDGE - 1.8)], SY0 - 0.1, SY1 + 0.1))
    parts.append(sleeve)
    parts.append(box(-DIV, SY0 - 0.1, 0, DIV, SY1 + 0.1, PMS_Z))  # divider, grille to sensor face
    # adapter bin in front of the holder
    parts.append(box(-BIN_X - W, BIN_Y0 - W, 0, BIN_X + W, BIN_Y1 + 0.1, BIN_TOP)
                 - box(-BIN_X, BIN_Y0, -1, BIN_X, BIN_Y1, BIN_TOP + 1))
    # WiFi board rails: two pillars with a groove; a 45 deg corbel widens the seat under each bottom corner
    for sx in (-1, 1):
        xa, xb = sorted((sx * RAIL_X, sx * (RAIL_X1 + 2.3)))
        pil = box(xa, PIL_Y0, 0, xb, PIL_Y1, RAIL_TOP)
        g0, g1 = sorted((sx * RAIL_X, sx * RAIL_X1))
        pil -= box(g0, PCB_Y0 - F.rail, MCU_Z, g1, PCB_Y1 + F.rail, RAIL_TOP + 1)
        seat = [(sx * RAIL_X, MCU_Z - 4.5), (sx * RAIL_X, MCU_Z), (sx * 11.0, MCU_Z), (sx * 11.0, MCU_Z - 1.5)]
        pil += prism_xz(seat,
                        PIL_Y0, PIL_Y1)
        parts.append(pil)
    # cable post with a cap (45 deg underside), on the grille
    px, py = POST
    parts.append(rcyl(px, py, 0, POST_TOP, POST_R) + rcyl(px, py, POST_TOP - 2.5, POST_TOP, POST_R, POST_R + 2.5)
                 + rcyl(px, py, POST_TOP, POST_TOP + 2.0, POST_R + 2.5))
    base = Manifold.batch_boolean(parts, OpType.Add)
    # keep everything inside the neck radius (bin corners etc.), then add the lugs
    clip = (Manifold.cylinder(NECK_TOP + 40, R_CLEAR, -1, SEG).translate([0, 0, 9.0])
            + Manifold.cylinder(9.5, RING_OUT + 1.0, -1, SEG))
    base = base ^ clip
    base += Manifold.batch_boolean([lug(a, w) for a, w in LUGS], OpType.Add)
    # cable slot: a 4.5 mm gap in the grille from the post to the edge, through the ring, open underneath
    nx0, nx1 = CABLE_X - CABLE_SLOT / 2, CABLE_X + CABLE_SLOT / 2
    cut = box(nx0, py, -1, nx1, 45, SLAT_TOP + 0.01)
    cut += prism_xz([(nx0, -1), (nx1, -1), (nx1, 8.3), (CABLE_X, 8.3 + CABLE_SLOT / 2), (nx0, 8.3)], 30, 45)
    base -= cut
    # click arms
    for ang in BUMPS:
        root = ang + deg_of(BUMP_W / 2 + 0.3, R_CLEAR) - deg_of(FLEX_L, R_CLEAR)
        base -= flexure_slot(root)
        if with_bumps:
            base += bump(ang)
    base -= mark_triangle(270.0, RING_OUT, 1.0, down=False)
    return base


# ---------------------------------------------------------------- stand-in parts (for fit checks)
def pms_box(z_lift: float = 0.0) -> Manifold:
    return box(-P.pms_l / 2, SY0 + F.part, PMS_Z + z_lift, P.pms_l / 2, SY0 + F.part + P.pms_t,
               PMS_Z + P.pms_tall + z_lift)


def mcu_boxes(length: float, width: float, reversed_: bool = False) -> dict[str, Manifold]:
    """Board standing USB end down in the rails, parts toward the dust sensor (or turned round)."""
    x0, x1 = -width / 2, width / 2
    z0, z1 = MCU_Z, MCU_Z + length
    pcb = box(x0, PCB_Y0, z0, x1, PCB_Y1, z1)
    m = P.mcu_pin_free
    if not reversed_:
        front = box(x0 + 2.5, PCB_Y0 - P.mcu_front, z0 + 0.5, x1 - 2.5, PCB_Y0, z1)  # parts (clear of the rails)
        pins = box(x0, PCB_Y1, z0 + m, x1, PCB_Y1 + P.jumper + P.jumper_bend, z1 - P.jumper_top)
        yc = PCB_Y0 - 1.5
    else:
        front = box(x0 + 2.5, PCB_Y1, z0 + 0.5, x1 - 2.5, PCB_Y1 + P.mcu_front, z1)
        pins = box(x0, PCB_Y0 - P.jumper - P.jumper_bend, z0 + m, x1, PCB_Y0, z1 - P.jumper_top)
        yc = PCB_Y1 + 1.5
    a, b, c = P.usb_mold
    plug = box(-a / 2, yc - b / 2, z0 - P.usb_gap - c, a / 2, yc + b / 2, z0 - P.usb_gap)
    return {"WiFi board": pcb + front, "jumper wires": pins, "USB plug": plug}


def cable_loops() -> Manifold:
    """Three turns of a thick (5 mm) cable around the post, resting on the grille."""
    px, py = POST
    d, h = P.cable_d[1], CABLE_TURNS * P.cable_d[1]
    outer = rcyl(px, py, SLAT_TOP, SLAT_TOP + h, POST_R + d)
    return outer - rcyl(px, py, SLAT_TOP - 1, SLAT_TOP + h + 1, POST_R + 0.05)


def ghosts() -> dict[str, Manifold]:
    g = {"dust sensor": pms_box(),
         "sensor plug": box(-12, SY0 + 3, PMS_Z + P.pms_tall, 12, SY1 - 3, PMS_Z + P.pms_tall + P.pms_plug_up),
         "adapter board": box(-P.adapter[0] / 2, BIN_Y0 + 0.2, SLAT_TOP, P.adapter[0] / 2,
                              BIN_Y0 + 0.2 + P.adapter[2], SLAT_TOP + P.adapter[1]),
         "cable loops": cable_loops()}
    g.update(mcu_boxes(P.mcu_l[1], P.mcu_w[1]))
    return g


def required_cone_start(gh: dict[str, Manifold], clearance: float = 2.0) -> float:
    """Lowest cone start z_c so the inner 45 deg cone stays `clearance` above every stand-in part."""
    worst = -1e9
    for m in gh.values():
        v = np.asarray(m.to_mesh().vert_properties)[:, :3]
        r = np.hypot(v[:, 0], v[:, 1])
        worst = max(worst, float(np.max(v[:, 2] + r)) - RIN + clearance)
    return math.ceil(worst)


def layout() -> float:
    global Z_C
    if Z_C is None:
        Z_C = float(required_cone_start(ghosts()))
    return Z_C


def build() -> dict[str, Manifold]:
    z_c = layout()
    return {"cover": make_cover(z_c), "base": make_base()}


# ---------------------------------------------------------------- fit checks
def at_insert(m: Manifold, dz: float = 0.0, extra_deg: float = 0.0) -> Manifold:
    """The base turned back to where it goes in (and optionally dz lower)."""
    return m.rotate([0, 0, -F.twist + extra_deg]).translate([0, 0, -dz])


def fit_checks(cover: Manifold, base: Manifold) -> list[tuple[str, bool, str]]:
    """(name, ok, detail). Overlap volumes in mm^3; 0.01 = numerical noise."""
    res = []
    tol = 0.01
    gh = ghosts()
    for name, g in gh.items():
        for other, label in ((base, "base"), (cover, "cover")):
            v = (g ^ other).volume()
            res.append((f"{name} clear of the {label}", v < tol, f"overlap {v:.2f} mm^3"))
    b = mcu_boxes(P.mcu_l[0], P.mcu_w[0])["WiFi board"]
    v = (b ^ base).volume()
    res.append((f"smallest board ({P.mcu_l[0]:.0f} x {P.mcu_w[0]:.1f}) clear of the base", v < tol,
                f"overlap {v:.2f} mm^3"))
    for w in P.mcu_w:  # pushed hard to one side, the far edge must still be in its rail
        far = w - RAIL_X1 - RAIL_X
        res.append((f"{w:.1f} mm board stays in both rails when pushed to one side", far >= 0.4,
                    f"far edge {far:.2f} mm into its rail (near edge {RAIL_X1 - RAIL_X:.2f} mm)"))
    v = (cover ^ base).volume()
    res.append(("base clear of the cover when locked", v < tol, f"overlap {v:.2f} mm^3"))
    plain = make_base(with_bumps=False)
    worst = 0.0
    for dz in np.arange(0.0, 41.0, 2.0):
        worst = max(worst, (cover ^ at_insert(plain, dz)).volume())
    res.append(("base slides straight in (0-40 mm)", worst < tol, f"worst overlap {worst:.2f} mm^3"))
    worst = 0.0
    for a in np.linspace(0, F.twist, 11):
        worst = max(worst, (cover ^ at_insert(plain, 0.0, a)).volume())
    res.append((f"base turns {F.twist:.0f} deg to lock", worst < tol, f"worst overlap {worst:.2f} mm^3"))
    ends = [(cover ^ at_insert(base, dz)).volume() for dz in np.arange(0.0, 41.0, 2.0)]
    ends.append((cover ^ at_insert(base, 0.0, F.twist)).volume())
    mid = min((cover ^ at_insert(base, 0.0, a)).volume() for a in np.linspace(3.0, F.twist - 3.0, 5))
    flex = R_CLEAR + BUMP_OUT - RB
    res.append(("click: bumps free going in and when locked, pressed in while turning",
                max(ends) < tol and mid > tol,
                f"overlap going in / locked {max(ends):.2f} mm^3; while turning {mid:.1f} mm^3 = the arms flexing "
                f"{flex:.1f} mm"))
    blocked = min((cover ^ at_insert(plain, 6.0, k)).volume() for k in (120.0, 240.0))
    res.append(("keyed: it can't go in turned 120/240 deg", blocked > 1.0,
                f"min overlap when wrong {blocked:.1f} mm^3"))
    for name, g in mcu_boxes(P.mcu_l[1], P.mcu_w[1], reversed_=True).items():
        v = (g ^ base).volume() + (g ^ cover).volume()
        res.append((f"{name} turned round also fits (no wrong way)", v < tol, f"overlap {v:.2f} mm^3"))
    for flip in (False, True):
        inlet = P.pms_inlet_span if not flip else tuple(P.pms_l - x for x in P.pms_inlet_span[::-1])
        fan = P.pms_fan_span if not flip else tuple(P.pms_l - x for x in P.pms_fan_span[::-1])
        d0, d1 = P.pms_l / 2 - DIV, P.pms_l / 2 + DIV
        clear_in = d1 <= inlet[0] or d0 >= inlet[1]
        clear_fan = d1 <= fan[0] or d0 >= fan[1]
        led = LEDGE - F.part
        res.append((f"divider and ledges miss the inlet and fan ({'turned round' if flip else 'as drawn'})",
                    clear_in and clear_fan and led < min(inlet[0], P.pms_l - inlet[1], fan[0], P.pms_l - fan[1]),
                    f"divider {d0:.1f}-{d1:.1f} mm from the end; inlet {inlet[0]:.2f}-{inlet[1]:.2f}, "
                    f"fan {fan[0]:.1f}-{fan[1]:.1f}; ledges {led:.1f} mm"))
    return res


# ---------------------------------------------------------------- output
def write_stl(m: Manifold, path: Path, name: str) -> None:
    mesh = m.to_mesh()
    v = np.asarray(mesh.vert_properties)[:, :3].astype(np.float32)
    tri = v[np.asarray(mesh.tri_verts).astype(np.int64)]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    rec = np.zeros(len(tri), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec["n"], rec["v"] = n.astype(np.float32), tri
    with open(path, "wb") as fh:
        fh.write(name.encode().ljust(80, b" ")[:80])
        fh.write(struct.pack("<I", len(tri)))
        fh.write(rec.tobytes())


def for_printing(m: Manifold) -> Manifold:
    """Both parts print the way they are used (open side down on the bed, no supports)."""
    bb = m.bounding_box()
    return m.translate([-(bb[0] + bb[3]) / 2, -(bb[1] + bb[4]) / 2, -bb[2]])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=HERE / "stl")
    ap.add_argument("--preview", type=Path, help="write PNG previews into this folder")
    args = ap.parse_args()
    parts = build()
    cover, base = parts["cover"], parts["base"]
    res = fit_checks(cover, base)
    for name, ok, detail in res:
        print(f"  {'ok  ' if ok else 'FAIL'} {name}: {detail}")
    args.out.mkdir(parents=True, exist_ok=True)
    for old in ("shell.stl", "insert.stl"):
        (args.out / old).unlink(missing_ok=True)
    write_stl(for_printing(cover), args.out / "cover.stl", "air sensor outdoor housing - cover")
    write_stl(for_printing(base), args.out / "base.stl", "air sensor outdoor housing - base")
    bb = cover.bounding_box()
    z_rim, z_top = cover_levels(Z_C)
    print(f"cover: {bb[3]-bb[0]:.1f} x {bb[4]-bb[1]:.1f} x {bb[5]-bb[2]:.1f} mm (body {2*RO:.0f} mm across, "
          f"drip edge {2*R_RIM:.0f} mm across); whole unit {z_top:.1f} mm tall")
    for name, m in parts.items():
        print(f"{name}: solid volume {m.volume()/1000:.1f} cm^3, genus {m.genus()}, {m.num_tri()} triangles")
    bad = [n for n, ok, _ in res if not ok]
    print("fit checks:", "OK" if not bad else f"{len(bad)} problem(s)")
    if args.preview:
        sys.path.insert(0, str(HERE))
        from preview import render

        render(parts, ghosts(), args.preview)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
