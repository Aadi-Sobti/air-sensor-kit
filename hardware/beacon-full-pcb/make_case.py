"""Generates a 3D-printable case for the Help-First beacon built on the FULL board (STL files), with fit checks.

The full board (hardware/beacon-full-pcb/, 120 x 60 mm) replaces the LilyGO, the LoRa board and the driver board, so
the box can be smaller than the bench case in hardware/beacon-help-first/ (that case is unchanged). Two printed parts,
closed with 4 x M3 self-tapping screws, as before:
  * front.stl - front panel + four walls: the same front-panel parts and sizes as the bench case (screen window, light
                window, speaker grille, the green "I'm OK" and red "I need help" buttons, label recesses), the siren
                grille and SILENCE button on top, the USB-C opening in the LEFT wall (the board's USB-C is on its left
                edge), a frame for the LTE flex antenna on the right wall, and a floor cradle for the battery, which
                lies flat (the board's battery socket J1 faces down, so the pack can't sit under the board).
  * back.stl  - back plate: four posts for the full board (M2.5, H1-H4; NYLON screw at H2, next to the ESP32 antenna),
                the 915 MHz flex antenna's spot under the board, the bed-shaker jack, a recess for the safety label.

Part sizes come from hardware/beacon-help-first/make_case.py `Parts` (makers' drawings; MEASURE items still apply),
plus the full board, the Taoglas FXUB66 and Molex 211140-0100 flex antennas (datasheets, decision #58).

Run:  hardware/.venv/bin/python hardware/beacon-full-pcb/make_case.py [--preview DIR]
Needs: manifold3d, numpy; matplotlib only for --preview. All sizes in mm.
Coordinates: x right, y back (front panel inner face at y = 0), z up (inside floor at z = 0).
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

import numpy as np
from manifold3d import Manifold

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("help_first_case", HERE.parent / "beacon-help-first" / "make_case.py")
hf = importlib.util.module_from_spec(_spec)
sys.modules["help_first_case"] = hf   # its dataclasses look themselves up there
_spec.loader.exec_module(hf)          # only defines sizes and helpers; it doesn't write anything
from make_enclosure import box, cyl, write_stl  # noqa: E402  (on the path that module added)

P = hf.Parts()
xz_rounded, ycyl, xcyl = hf.xz_rounded, hf.ycyl, hf.xcyl

# ---- fit and box size ------------------------------------------------------------------------------------------------
WALL, FRONT, BACK, GAP, LED_SKIN = 2.4, 3.0, 3.0, 0.5, 0.8
W, H, D = 140.0, 126.0, 65.0          # inside (bench case: 150 x 130 x 75)
BOSS_D, SCREW_PILOT, SCREW_CLEAR, PILOT_M2 = 7.8, 2.5, 3.4, 1.6
PILOT_M25 = 2.1                       # M2.5 self-tapping into the board posts
TIE_SLOT_H, BACK_GROOVE = 3.3, 1.5

# ---- the full board on the back plate: parts facing the front, 3 mm posts, 13 mm of parts in front -----------------
BX0 = 8.3                             # board left edge (the corner bosses need 8 mm); USB-C sits 7.8 mm in from the wall
BZ1 = H - 7.0                         # board top edge 7 mm under the top wall: room for the ESP32 antenna's 6 mm overhang
BX1, BZ0 = BX0 + 120.0, BZ1 - 60.0
PCB_BACK = D - 3.0
PCB_FRONT = PCB_BACK - 1.6
PARTS_FRONT = PCB_FRONT - 13.0
HOLES = {"H1": (3.2, 56.8), "H2": (38.0, 3.0), "H3": (116.8, 3.2), "H4": (97.4, 57.0)}   # board coords (circuit.py)


def on_board(bx, by):
    """Board coordinates (mm from its top-left corner, y down) -> case (x, z)."""
    return BX0 + bx, BZ1 - by


POSTS = {h: on_board(*xy) for h, xy in HOLES.items()}
USB_Z = on_board(0, 32.0)[1]          # J8 centre (board y 32), receptacle 3.2 mm tall on the parts side
USB_Y = PCB_FRONT - 1.6
J1 = on_board(33.0, 59.8)             # battery socket J1: side entry, its mouth on the board's bottom edge, facing down
J11 = on_board(116.3, 10.05)          # LTE u.FL
WIO_IPEX = on_board(55.6, 5.6)        # the Wio-SX1262's own IPEX socket (footprint text, approximate)

# ---- front-panel parts: the bench case's parts, re-placed for the smaller box -------------------------------------
OLED_X, OLED_Z = 28.0, 58.0
LED_X0, LED_Z0 = 4.0, 80.0
SPK_X, SPK_Z = 93.1, 100.5
GREEN = (28.0, 22.0)
RED = (95.0, 40.0)
SIREN_X0, SIREN_Y0 = 8.0, 3.0
SIREN_Z0 = H - P.siren_h - 0.6
SIL = (112.0, 30.0)
JACK = (122.0, 30.0)                  # bed-shaker jack on the back plate, right of the red button's switch
BOSSES = [(3.5, 3.5), (W - 7.6, 3.5), (3.5, H - 3.5), (W - 7.6, H - 3.5)]  # the right ones stand clear of the LTE flex

# ---- battery: lying flat on the floor, under the red button's switch ---------------------------------------------
BATT_X0, BATT_Y0 = 47.0, 6.0          # 69 (x) x 56.5 (y) x 19 (z); its lead leaves the LEFT end, toward J1
BATT = (BATT_X0, BATT_Y0, 0.0, BATT_X0 + P.batt_l, BATT_Y0 + P.batt_w, P.batt_t)
STRAP_YC, STRAP_W = 45.0, 13.0          # behind the green button's body

# ---- antennas (#58) --------------------------------------------------------------------------------------------------
LTE_L, LTE_W, LTE_LEAD = 120.4, 50.4, 150.0     # Taoglas FXUB66.07.0150C: 120.4 x 50.4 x 0.2 mm, 150 mm lead
LTE_Y0, LTE_Z0 = 12.2, 3.0                       # on the right wall, back part, lead end at the top
LORA_L, LORA_W, LORA_LEAD = 38.0, 10.0, 100.0   # Molex 211140-0100: about 38 x 10 mm, 100 mm lead
LORA_X0, LORA_Z0 = 3.0, 36.0                     # on the back plate's inside face, under the board, lead end on the right


def make_front() -> Manifold:
    shell = xz_rounded(-WALL, -WALL, -FRONT, W + WALL, H + WALL, D, 5.0)
    shell -= box(0, 0, 0, W, D + 1, H)
    # screen window (chamfered outside) and 4 posts for the screen board
    shell -= box(OLED_X - P.oled_win_w / 2, -FRONT - 1, OLED_Z - P.oled_win_h / 2,
                 OLED_X + P.oled_win_w / 2, 0.5, OLED_Z + P.oled_win_h / 2)
    shell -= Manifold.batch_hull([
        box(OLED_X - P.oled_win_w / 2, -0.6, OLED_Z - P.oled_win_h / 2, OLED_X + P.oled_win_w / 2, -0.59,
            OLED_Z + P.oled_win_h / 2),
        box(OLED_X - P.oled_win_w / 2 - 2, -FRONT - 0.01, OLED_Z - P.oled_win_h / 2 - 2,
            OLED_X + P.oled_win_w / 2 + 2, -FRONT, OLED_Z + P.oled_win_h / 2 + 2)])
    for sx in (-1, 1):
        for sz in (-1, 1):
            x, z = OLED_X + sx * P.oled_hole_dx / 2, OLED_Z + sz * P.oled_hole_dz / 2
            shell += ycyl(x, z, 0, P.oled_glass_t, 4.0)
            shell -= ycyl(x, z, -FRONT + 1.0, P.oled_glass_t + 0.1, PILOT_M2)
    # speaker grille and frame
    for i in range(-8, 9):
        for j in range(-2, 3):
            x, z = SPK_X + i * 3.6, SPK_Z + j * 4.4 + (2.2 if i % 2 else 0)
            if abs(x - SPK_X) <= 29 and abs(z - SPK_Z) <= 10:
                shell -= ycyl(x, z, -FRONT - 1, 1, 2.6)
    sx0, sx1 = SPK_X - P.spk_l / 2 - GAP, SPK_X + P.spk_l / 2 + GAP
    sz0, sz1 = SPK_Z - P.spk_w / 2 - GAP, SPK_Z + P.spk_w / 2 + GAP
    for (a, b, c, d) in ((sx0 - 1.6, sz0 - 1.6, sx1 + 1.6, sz0), (sx0 - 1.6, sz1, sx1 + 1.6, sz1 + 1.6),
                         (sx0 - 1.6, sz0, sx0, sz1), (sx1, sz0, sx1 + 1.6, sz1)):
        shell += box(a, 0, b, c, 10.0, d)
    for x in (sx0 - 1.7, sx1 - 0.1):
        shell -= box(x, 4.0, SPK_Z - 4.5, x + 1.8, 10.1, SPK_Z + 4.5)
    # light window (thinned to a skin; the LED strip sticks to the inside)
    shell -= box(LED_X0 - 1, -FRONT + LED_SKIN, LED_Z0 - 1, LED_X0 + P.led_l + 1, 0.5, LED_Z0 + P.led_w + 1)
    # buttons and label recesses: "I'M OK" to the right of green (the box is too short for one under it),
    # "I NEED HELP" above red
    shell -= ycyl(GREEN[0], GREEN[1], -FRONT - 1, 1, P.green_hole)
    shell -= box(GREEN[0] + P.green_hole / 2 + 2.5, -FRONT - 1, GREEN[1] - 6.0, GREEN[0] + P.green_hole / 2 + 19.5,
                 -FRONT + 0.6, GREEN[1] + 6.0)
    shell -= ycyl(RED[0], RED[1], -FRONT - 1, 1, P.red_hole)
    shell -= box(RED[0] - 27, -FRONT - 1, RED[1] + P.red_bezel / 2 + 2, RED[0] + 27, -FRONT + 0.6,
                 RED[1] + P.red_bezel / 2 + 11)
    # siren grille over its sound port, SILENCE button (D-shaped hole) and its sticker recess, on top
    scy = SIREN_Y0 + P.siren_w / 2
    port_x = SIREN_X0 + P.siren_port_from_end
    for r, n in ((0.0, 1), (6.0, 6), (12.0, 12)):
        for i in range(n):
            a = 2 * np.pi * i / n
            shell -= cyl(port_x + r * np.cos(a), scy + r * np.sin(a), H - 1, H + WALL + 1, 3.5)
    shell -= (cyl(SIL[0], SIL[1], H - 1, H + WALL + 1, P.sil_hole)
              ^ box(SIL[0] - 10, SIL[1] - 10, H - 2, SIL[0] + 10, SIL[1] - P.sil_hole / 2 + P.sil_flat, H + WALL + 2))
    shell -= box(SIL[0] - 12.0, SIL[1] - P.sil_hole / 2 - 14.0, H + WALL - 0.6, SIL[0] + 12.0,
                 SIL[1] - P.sil_hole / 2 - 2.5, H + WALL + 1)
    # USB-C through the LEFT wall: a plug-sized opening (the receptacle's mouth is 7.8 mm inside the wall, so the
    # plug's overmold has to enter the hole)
    shell -= box(-WALL - 1, USB_Y - 4.5, USB_Z - 7.0, 1.0, USB_Y + 4.5, USB_Z + 7.0)
    # screw bosses (M3 self-tapping from the back); the right ones 4 mm off the wall, joined to it by a web
    for (x, z) in BOSSES:
        shell += ycyl(x, z, 0, D, BOSS_D)
        shell -= ycyl(x, z, 6, D + 1, SCREW_PILOT)
        if x > W / 2:   # web to the right wall, in front of the LTE antenna
            shell += box(x, 0, z - 1.0, W, LTE_Y0 - 1.0, z + 1.0)
    # siren holder: shelf, side walls up to the top wall, wire notches, front stop
    hx0, hx1 = SIREN_X0 - 0.6, SIREN_X0 + P.siren_l + 0.6
    hy1 = SIREN_Y0 + P.siren_w + 1.0
    shell += box(hx0 - 1.6, 0, SIREN_Z0 - 2.0, hx1 + 1.6, hy1, SIREN_Z0)
    for x in (hx0 - 1.6, hx1):
        shell += box(x, 0, SIREN_Z0 - 2.0, x + 1.6, hy1, H)
    shell -= cyl(SIREN_X0 + P.siren_l / 2, scy, SIREN_Z0 - 3, SIREN_Z0 + 0.1, 12.0)
    for x in (hx0 - 1.7, hx1 - 0.1):
        shell -= box(x, SIREN_Y0 + 8.0, SIREN_Z0 - 0.1, x + 1.8, hy1 + 0.1, SIREN_Z0 + 5.0)
    shell += box(hx0, 0, SIREN_Z0 - 0.1, hx1, SIREN_Y0 - 0.5, SIREN_Z0 + 4.0)
    # LTE flex antenna frame on the right wall: rails below and above the 120.4 x 50.4 mm sticker
    for z in (LTE_Z0 - 1.6, LTE_Z0 + LTE_L + 0.6):
        shell += box(W - 1.2, LTE_Y0 - 0.5, z, W, min(LTE_Y0 + LTE_W + 0.5, D - 2.5), z + 1.6)
    # battery cradle on the floor: end walls (the left one open in the middle for the lead), a front stop that grows
    # from the front panel (prints as a solid block), and strap slots through the floor with a groove underneath
    bx0, bx1 = BATT[0] - GAP, BATT[3] + GAP
    by0, by1 = BATT[1] - GAP, BATT[4] + GAP
    shell += box(bx1, by0, 0, bx1 + 1.6, by1, 10.0)
    shell += box(bx0 - 1.6, by0, 0, bx0, STRAP_YC - 10.0, 10.0) + box(bx0 - 1.6, STRAP_YC + 10.0, 0, bx0, by1, 10.0)
    shell += box(bx0 + 3.0, 0, 0, bx1 - 3.0, by0, 6.0)
    s0, s1 = (bx0 - 1.6 - 0.5 - 3.5, bx0 - 1.6 - 0.5), (bx1 + 1.6 + 0.5, bx1 + 1.6 + 4.0)
    for (a, b) in (s0, s1):
        shell -= box(a, STRAP_YC - STRAP_W / 2, -WALL - 1, b, STRAP_YC + STRAP_W / 2, 0.01)
    shell -= box(s0[0], STRAP_YC - STRAP_W / 2, -WALL - 1, s1[1], STRAP_YC + STRAP_W / 2, -WALL + BACK_GROOVE)
    return shell


def strap_path() -> Manifold:
    """The hook-and-loop strap's path: over the pack, down both ends, through the floor slots, under the floor."""
    bx0, bx1 = BATT[0] - GAP, BATT[3] + GAP
    s0, s1 = (bx0 - 1.6 - 0.5 - 3.5, bx0 - 1.6 - 0.5), (bx1 + 1.6 + 0.5, bx1 + 1.6 + 4.0)
    ya, yb = STRAP_YC - STRAP_W / 2 + 0.1, STRAP_YC + STRAP_W / 2 - 0.1
    top = P.batt_t + 0.1
    return (box(s0[0] + 0.1, ya, -WALL - 0.5, s0[1] - 0.1, yb, top + 1.5)
            + box(s1[0] + 0.1, ya, -WALL - 0.5, s1[1] - 0.1, yb, top + 1.5)
            + box(s0[0] + 0.1, ya, top, s1[1] - 0.1, yb, top + 1.5))


def make_back() -> Manifold:
    plate = xz_rounded(-WALL, -WALL, D, W + WALL, H + WALL, D + BACK, 5.0)
    lip = xz_rounded(0.3, 0.3, D - 2.0, W - 0.3, H - 0.3, D, 2.0) - box(2.0, D - 3, 2.0, W - 2.0, D + 0.01, H - 2.0)
    plate += lip
    for (x, z) in BOSSES:
        plate -= ycyl(x, z, D - 3, D + BACK + 1, SCREW_CLEAR)
        plate -= ycyl(x, z, D + BACK - 1.6, D + BACK + 1, 6.2)
        plate -= box(x - 4.5, D - 2.5, z - 4.5, x + 4.5, D + 0.01, z + 4.5)
    # board posts: 6 mm, 3 mm tall, M2.5 self-tapping (nylon at H2)
    for (x, z) in POSTS.values():
        plate += ycyl(x, z, PCB_BACK, D, 6.0)
        plate -= ycyl(x, z, PCB_BACK - 0.1, D + 1.5, PILOT_M25)
    # 915 MHz flex antenna: a shallow frame under the board on the back plate (stick-on)
    for z in (LORA_Z0 - 1.6, LORA_Z0 + LORA_W + 0.6):
        plate += box(LORA_X0 - 0.5, D - 1.0, z, LORA_X0 + LORA_L + 0.5, D, z + 1.6)
    # bed-shaker jack: hole, wall thinned to 2 mm from outside so the nut grips
    plate -= ycyl(JACK[0], JACK[1], D - 1, D + BACK + 1, P.jack_hole)
    plate -= ycyl(JACK[0], JACK[1], D + P.jack_wall, D + BACK + 1, 13.0)
    # recess on the outside for the safety label (wording is the founder's call, as on the bench case)
    plate -= box(25.0, D + BACK - 0.6, 92.0, 115.0, D + BACK + 1, 122.0)
    return plate


def ghosts() -> dict[str, Manifold]:
    """Stand-ins for every part, at the sizes the checks use."""
    g = {
        "board": box(BX0, PCB_FRONT, BZ0, BX1, PCB_BACK, BZ1),
        "board parts (13 mm)": box(BX0, PARTS_FRONT, BZ0, BX1, PCB_FRONT, BZ1),
        "ESP32 antenna": box(BX0 + 6.0, PCB_FRONT - 3.1, BZ1, BX0 + 24.0, PCB_BACK, BZ1 + 6.0),
        # plugged harnesses stick out about 20 mm in front of the board: J4 (12 V loads), J5 (buttons), J9 (speaker)
        "J4 plug": box(*_fb(75.0, 53.1, 93.5, 59.94, 20.0)),
        "J5 plug": box(*_fb(43.5, 24.75, 58.5, 30.34, 20.0)),
        "J9 plug": box(*_fb(55.0, 37.1, 63.5, 43.94, 20.0)),
        # J1 faces down: the battery's plug and its wire bend need about 10 mm under the board edge
        "battery plug (J1)": box(J1[0] - 3.5, PCB_FRONT - 6.5, J1[1] - 10.0, J1[0] + 3.5, PCB_FRONT, J1[1]),
        "USB-C plug": box(-WALL - 30.0, USB_Y - 3.25, USB_Z - 6.2, BX0 - 0.5, USB_Y + 3.25, USB_Z + 6.2),
        "battery": box(*BATT),
        "siren": box(SIREN_X0, SIREN_Y0, SIREN_Z0, SIREN_X0 + P.siren_l, SIREN_Y0 + P.siren_w, SIREN_Z0 + P.siren_h),
        "speaker": box(SPK_X - P.spk_l / 2, 0.0, SPK_Z - P.spk_w / 2, SPK_X + P.spk_l / 2, P.spk_h, SPK_Z + P.spk_w / 2),
        "screen": box(OLED_X - P.oled_bw / 2, P.oled_glass_t, OLED_Z - P.oled_bh / 2, OLED_X + P.oled_bw / 2,
                      P.oled_glass_t + P.oled_back, OLED_Z + P.oled_bh / 2)
                  + box(OLED_X - 17.25, 0.0, OLED_Z - P.oled_glass_h / 2, OLED_X + 17.25, P.oled_glass_t,
                        OLED_Z + P.oled_glass_h / 2),
        "LED strip": box(LED_X0, -FRONT + LED_SKIN, LED_Z0, LED_X0 + P.led_l, -FRONT + LED_SKIN + P.led_t,
                         LED_Z0 + P.led_w),
        "green button": ycyl(GREEN[0], GREEN[1], 0.0, P.green_body_depth, P.green_body_d),
        "red button": ycyl(RED[0], RED[1], 0.0, P.red_collar_depth, P.red_behind_d)
        + ycyl(RED[0], RED[1], P.red_collar_depth, P.red_behind_depth, P.red_body_d),
        "silence button": cyl(SIL[0], SIL[1], H - 3.0, H, P.sil_nut_d) + cyl(SIL[0], SIL[1], H - P.sil_depth, H,
                                                                                 P.sil_body_d),
        "shaker jack": ycyl(JACK[0], JACK[1], D - P.jack_body_depth, D, P.jack_body_d),
        "LTE antenna": box(W - 0.4, LTE_Y0, LTE_Z0, W, LTE_Y0 + LTE_W, LTE_Z0 + LTE_L),
        "LoRa antenna": box(LORA_X0, D - 0.4, LORA_Z0, LORA_X0 + LORA_L, D, LORA_Z0 + LORA_W),
    }
    for h, (x, z) in POSTS.items():   # M2.5 screw heads on the board's front face
        g["screw " + h] = ycyl(x, z, PCB_FRONT - 2.5, PCB_FRONT, 5.0)
    return g


def _fb(bx0, by0, bx1, by1, depth):
    """A box in front of the board over a board-coordinate rectangle, `depth` mm deep from the board's front face."""
    x0, z1 = on_board(bx0, by0)
    x1, z0 = on_board(bx1, by1)
    return (x0, PCB_FRONT - depth, z0, x1, PCB_FRONT, z1)


ON_BOARD = {"board", "board parts (13 mm)", "ESP32 antenna", "J4 plug", "J5 plug", "J9 plug", "battery plug (J1)",
            "screw H1", "screw H2", "screw H3", "screw H4"}
METAL = {"battery", "siren", "speaker", "screen", "green button", "red button", "silence button", "shaker jack",
         "USB-C plug", "screw H1", "screw H3", "screw H4"}      # H2 is a nylon screw


def checks(front: Manifold, back: Manifold) -> list[str]:
    problems = []
    gs = ghosts()
    for name, gm in gs.items():
        for other, label in ((front, "front"), (back, "back")):
            v = (gm ^ other).volume()
            if v > 0.01:
                problems.append(f"{name} overlaps the {label} part by {v:.1f} mm^3")
    names = list(gs)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if a in ON_BOARD and b in ON_BOARD:
                continue          # parts of the board assembly may share its 13 mm zone
            v = (gs[a] ^ gs[b]).volume()
            if v > 0.01:
                problems.append(f"{a} and {b} overlap by {v:.1f} mm^3")
    v = (front ^ back).volume()
    if v > 0.01:
        problems.append(f"front and back overlap by {v:.1f} mm^3")
    sp = strap_path()
    for m, label in [(front, "front"), (back, "back")] + [(m, n) for n, m in gs.items() if n != "battery"]:
        v = (sp ^ m).volume()
        if v > 0.01:
            problems.append(f"battery strap path blocked by {label} ({v:.1f} mm^3)")
    probe = box(BATT[0] - 0.4, BATT[1] - 0.4, BATT[2], BATT[3] + 0.4, BATT[4] + 0.4, BATT[5])
    v = (probe ^ front).volume()
    if v > 0.01:
        problems.append(f"battery cradle tighter than the pack + 0.4 mm ({v:.1f} mm^3)")
    # antennas: >= 10 mm from metal (the board counts: its ground planes); the ESP32's >= 15 mm from metal
    board = gs["board"] + gs["board parts (13 mm)"]
    for ant, need, skip in (("LTE antenna", 10.0, ()), ("LoRa antenna", 10.0, ()), ("ESP32 antenna", 15.0, ON_BOARD)):
        targets = [(n, gs[n]) for n in METAL if n not in skip]
        if ant != "ESP32 antenna":
            targets.append(("board", board))
        for n, m in targets:
            gap = Manifold.min_gap(gs[ant], m, 30.0)
            if gap < need:
                problems.append(f"{ant} only {gap:.1f} mm from the {n} (want >= {need:.0f} mm)")
    # leads: the LTE antenna is on the front part and the board on the back plate, so its lead needs >= 40 mm of
    # slack to open the case; the 915 MHz antenna and the board both ride on the back plate (10 mm slack is enough)
    lte_feed = np.array([W, LTE_Y0 + LTE_W - 5.0, LTE_Z0 + LTE_L - 5.0])
    j11 = np.array([J11[0], PCB_FRONT - 1.0, J11[1]])
    lora_feed = np.array([LORA_X0 + LORA_L, D, LORA_Z0 + LORA_W / 2])
    ipex = np.array([WIO_IPEX[0], PCB_FRONT - 3.0, WIO_IPEX[1]])
    for name, a, b, lead, slack in (("LTE", lte_feed, j11, LTE_LEAD, 40.0), ("915 MHz", lora_feed, ipex, LORA_LEAD, 10.0)):
        reach = float(np.linalg.norm(a - b)) * 1.15    # 15 % for the route around parts
        if reach + slack > lead:
            problems.append(f"{name} lead: about {reach:.0f} mm to the socket; needs {slack:.0f} mm slack in {lead:.0f} mm")
    return problems


def report() -> list[str]:
    gs = ghosts()
    lines = []
    for ant in ("LTE antenna", "LoRa antenna", "ESP32 antenna"):
        b = gs[ant].bounding_box()
        lines.append(f"{ant}: {b[1]:.0f} mm behind the front face, "
                     f"{Manifold.min_gap(gs[ant], gs['red button'], 200.0):.0f} mm from the HELP button")
    b = gs["ESP32 antenna"].bounding_box()
    lines.append(f"ESP32 antenna to the housing: {H - b[5]:.0f} mm to the top wall, {b[0]:.0f} mm to the left wall, "
                 f"{D - b[4]:.0f} mm to the back plate (Espressif asks for 15 mm; accepted: Wi-Fi is for setup only)")
    bl = np.linalg.norm(np.array([BATT[0], P.batt_t / 2]) - np.array([J1[0], J1[1] - 6.0]))
    lines.append(f"battery lead: about {bl * 1.2:.0f} mm from the pack's left end to J1 (MEASURE the pack's lead)")
    return lines


def render(front: Manifold, back: Manifold, out: Path) -> None:
    import matplotlib.pyplot as plt
    from preview import _draw, _tris  # hardware/enclosure/preview.py

    out.mkdir(parents=True, exist_ok=True)
    gs = ghosts()
    white, grey = np.array([0.93, 0.93, 0.9]), np.array([0.6, 0.62, 0.66])
    palette = [np.array(c) for c in ((0.25, 0.6, 0.35), (0.35, 0.55, 0.85), (0.9, 0.7, 0.2), (0.6, 0.3, 0.7),
                                     (0.95, 0.95, 0.5), (0.3, 0.75, 0.3), (0.85, 0.2, 0.2))]
    gt = [(_tris(m), palette[i % len(palette)], 0.8) for i, m in enumerate(gs.values())]
    fig = plt.figure(figsize=(14, 10), dpi=100)
    _draw(fig.add_subplot(221, projection="3d"), [(_tris(front), white, 1)], 15, -75,
          "Front: screen, speaker, light, buttons")
    _draw(fig.add_subplot(222, projection="3d"), [(_tris(back), grey, 1)], 25, 110, "Back plate (inside face)")
    _draw(fig.add_subplot(223, projection="3d"), [(_tris(front), white, 0.35)] + gt, 25, 110,
          "Parts inside the front part")
    _draw(fig.add_subplot(224, projection="3d"), [(_tris(front), white, 1)], 60, -60, "Top: siren grille, SILENCE")
    fig.tight_layout()
    fig.savefig(out / "case-overview.png")
    plt.close(fig)
    sections(front, back, gs, out / "case-sections.png")


def sections(front, back, gs, path: Path) -> None:
    """Top-down cuts through the closed case at several heights."""
    import matplotlib.pyplot as plt
    from matplotlib.patches import PathPatch
    from matplotlib.path import Path as MPath

    cuts = [(10.0, "battery, green button"), (40.0, "red button, screen, LoRa antenna"),
            (62.0, "board, J1 plug, posts"), (87.0, "board, USB-C, light"), (110.0, "siren, speaker, board"),
            (122.0, "ESP32 antenna, siren, SILENCE")]
    colors = plt.get_cmap("tab20").colors
    fig, axes = plt.subplots(2, 3, figsize=(16, 9), dpi=110)

    def patch(ax, m, z, fc, ec, alpha, label=None):
        cs = m.slice(z)
        if cs.is_empty():
            return
        polys = [p for p in cs.to_polygons() if len(p) >= 3]
        mp = MPath.make_compound_path(*[MPath(np.vstack([p, p[:1]]), closed=True) for p in polys])
        ax.add_patch(PathPatch(mp, fc=fc, ec=ec, alpha=alpha, lw=0.8))
        if label:
            b = cs.bounds()
            ax.text((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, label, ha="center", va="center", fontsize=6)

    for ax, (z, what) in zip(axes.flat, cuts):
        patch(ax, front, z, (0.85, 0.85, 0.82), "k", 1.0)
        patch(ax, back, z, (0.6, 0.62, 0.66), "k", 1.0)
        for i, (name, m) in enumerate(gs.items()):
            patch(ax, m, z, colors[i % len(colors)], colors[i % len(colors)], 0.55, name)
        ax.set_title(f"{z:.0f} mm up: {what}", fontsize=9)
        ax.set_xlim(-6, W + 6)
        ax.set_ylim(D + BACK + 4, -FRONT - 6)
        ax.set_aspect("equal")
        ax.text(W / 2, -FRONT - 3, "front panel", ha="center", va="center", fontsize=7)
        ax.text(W / 2, D + BACK + 2, "back plate", ha="center", va="center", fontsize=7)
    fig.suptitle(f"Full-board case, top-down cuts: {W:.0f} x {H:.0f} x {D:.0f} mm inside. Light grey: front part; "
                 "dark grey: back plate; coloured: parts", fontsize=10)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=HERE / "stl")
    ap.add_argument("--preview", type=Path, help="write PNG previews into this folder")
    args = ap.parse_args()
    front, back = make_front(), make_back()
    problems = checks(front, back)
    for p in problems:
        print("PROBLEM:", p)
    args.out.mkdir(parents=True, exist_ok=True)
    write_stl(hf.for_printing(front, 90), args.out / "front.stl", "help-first full-board beacon front")
    write_stl(hf.for_printing(back, -90), args.out / "back.stl", "help-first full-board beacon back")
    bb = (front + back).bounding_box()
    print(f"assembled: {bb[3]-bb[0]:.1f} wide x {bb[4]-bb[1]:.1f} deep x {bb[5]-bb[2]:.1f} tall mm "
          f"({W * H * D / 1e6:.2f} L inside; the bench case is 1.46 L)")
    for name, m in (("front", front), ("back", back)):
        print(f"{name}: solid volume {m.volume()/1000:.1f} cm^3, genus {m.genus()}, {m.num_tri()} triangles")
    for line in report():
        print("  " + line)
    print("fit checks:", "OK" if not problems else f"{len(problems)} problem(s)")
    if args.preview:
        render(front, back, args.preview)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
