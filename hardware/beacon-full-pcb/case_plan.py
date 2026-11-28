"""Case plan for the full board: a box-level layout and fit check (no STL; the printed case in
hardware/beacon-help-first/ is unchanged).

It places every part as a box or cylinder in a proposed smaller case and checks that:
  * no two parts overlap, and every part is inside the case;
  * the LTE flex antenna (Taoglas FXUB66, decision #58) is at least 10 mm from metal and from the board;
  * the 915 MHz flex antenna (Molex 211140) is at least 10 mm from metal;
  * the ESP32 module's PCB antenna has at least 15 mm to metal parts, screw heads included. Espressif asks for 15 mm in
    all directions, the housing too; the plan can't give that toward the top and left walls (about 1 and 7 mm), so it
    prints those distances as an accepted deviation (Wi-Fi is for setup only).
It also prints each antenna's distance from the front face and the HELP button (RF exposure: the lab decides whether a
bedside box counts as "mobile", 20 cm from people).
Run:  hardware/.venv/bin/python hardware/beacon-full-pcb/case_plan.py [--png OUT.png]
Coordinates match hardware/beacon-help-first/make_case.py: x right, y back (front panel inner face at y = 0), z up
(inside floor at z = 0). Part sizes are copied from make_case.py's Parts (same sources), plus the full board.
"""
import argparse
import math
import sys

# ---- proposed inner size (current case: 150 x 130 x 75 inside, 155 x 135 x 81 outside)
W, H, D = 140.0, 126.0, 65.0
WALL, FRONT, BACK = 2.4, 3.0, 3.0

METAL = {"battery", "speaker", "siren", "red button", "green button", "boost module", "shaker jack", "screen",
         "silence button", "screw H1", "screw H3", "screw H4"}       # H2, 14 mm from the ESP32 antenna, is nylon


def box(name, x0, y0, z0, x1, y1, z1):
    return (name, "box", (x0, y0, z0, x1, y1, z1))


def ycyl(name, x, z, y0, y1, d):          # cylinder along y (through the front or back panel)
    return (name, "box", (x - d / 2, y0, z - d / 2, x + d / 2, y1, z + d / 2))


def zcyl(name, x, y, z0, z1, d):          # cylinder along z (through the top wall)
    return (name, "box", (x - d / 2, y - d / 2, z0, x + d / 2, y + d / 2, z1))


# ---- the full board on the back plate: 120 x 60 mm, parts facing the front, 3 mm standoffs, 13 mm of parts in front
BX0, BZ1 = 0.7, H - 7.0                    # USB-C edge at the left wall; top edge 7 mm under the top wall (antenna)
BX1, BZ0 = BX0 + 120.0, H - 7.0 - 60.0
PCB_BACK = D - 3.0
PCB_FRONT = PCB_BACK - 1.6
PARTS_FRONT = PCB_FRONT - 13.0

PARTS = [
    box("full board", BX0, PCB_FRONT, BZ0, BX1, PCB_BACK, BZ1),
    box("board parts", BX0, PARTS_FRONT, BZ0, BX1, PCB_FRONT, BZ1),
    # ESP32 PCB antenna: overhangs the board's top edge at its left corner (board x 6-24 mm)
    box("ESP32 antenna", BX0 + 6.0, PCB_FRONT - 3.1, BZ1, BX0 + 24.0, PCB_BACK, BZ1 + 6.0),
    box("battery", 3.0, D - 19.0, 1.0, 72.0, D, 57.5),
    # front panel parts (same parts and sizes as make_case.py)
    box("screen", 10.2, 0.0, 41.25, 45.8, 14.5, 74.75),
    box("LED strip", 4.0, -2.2, 80.0, 54.0, 0.8, 90.5),
    box("siren", 4.0, 3.0, H - 23.5 - 0.6, 51.0, 42.0, H - 0.6),
    box("speaker", 58.0, 0.0, 88.0, 128.2, 16.6, 119.0),
    ycyl("green button", 28.0, 22.0, 0.0, 33.0, 36.0),
    ycyl("red button", 95.0, 40.0, 0.0, 8.0, 38.0),
    ycyl("red button body", 95.0, 40.0, 8.0, 60.0, 32.0),
    zcyl("silence button", 112.0, 30.0, H - 22.0, H, 22.0),
    ycyl("shaker jack", 116.0, 12.0, D - 12.5, D, 12.5),
    # USB-C plug: through the LEFT wall at the board's USB-C (board y 32 mm from its top edge)
    box("USB-C plug", -WALL - 30.0, PCB_FRONT - 6.6, BZ1 - 32.0 - 6.5, 0.0, PCB_FRONT + 3.4, BZ1 - 32.0 + 6.5),
    # antennas, stuck to plastic walls (decision #58); the LTE flex on the back half of the right wall, away from the
    # button face
    box("LTE antenna (FXUB66)", W - 0.4, D - 50.4, 3.0, W, D, 3.0 + 120.4),
    box("LoRa antenna (Molex 211140)", 0.0, 18.0, 45.0, 0.4, 28.0, 83.0),
]
# M2.5 screw heads on the board's front face (about 5 mm across, 2.5 mm tall), at the board's holes H1-H4
HOLES = {"H1": (3.2, 56.8), "H2": (38.0, 3.0), "H3": (116.8, 3.2), "H4": (97.4, 57.0)}
for _h, (_bx, _by) in HOLES.items():
    PARTS.append(box("screw " + _h, BX0 + _bx - 2.5, PCB_FRONT - 2.5, BZ1 - _by - 2.5, BX0 + _bx + 2.5, PCB_FRONT,
                     BZ1 - _by + 2.5))
RED = {"red button", "red button body"}
HELP = "red button"


def gap(a, b):
    """Smallest axis-aligned distance between two boxes (0 if they touch or overlap)."""
    d = 0.0
    for k in range(3):
        lo = max(a[k], b[k])
        hi = min(a[k + 3], b[k + 3])
        if lo > hi:
            d += (lo - hi) ** 2
    return math.sqrt(d)


def overlap(a, b):
    return all(min(a[k + 3], b[k + 3]) - max(a[k], b[k]) > 0.01 for k in range(3))


def checks():
    problems = []
    named = {p[0]: p[2] for p in PARTS}
    names = list(named)
    allowed = {("full board", "board parts"), ("full board", "ESP32 antenna"), ("board parts", "ESP32 antenna"),
               ("red button", "red button body")} | {("board parts", "screw " + h) for h in HOLES}
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if (a, b) in allowed or (b, a) in allowed:
                continue
            if overlap(named[a], named[b]):
                problems.append("%s and %s overlap" % (a, b))
    for n, bx in named.items():
        if n in ("USB-C plug",):
            continue
        if bx[0] < -0.01 or bx[1] < -FRONT - 0.01 or bx[2] < -0.01 or bx[3] > W + 0.01 or bx[4] > D + 0.01 or bx[5] > H + 0.01:
            problems.append("%s sticks out of the case %s" % (n, bx))
    metal = [n for n in names if n in METAL or n in RED or n in ("full board", "board parts", "speaker")]
    for ant, need in (("LTE antenna (FXUB66)", 10.0), ("LoRa antenna (Molex 211140)", 10.0), ("ESP32 antenna", 15.0)):
        for m in metal:
            if ant == "ESP32 antenna" and m in ("full board", "board parts"):
                continue
            g = gap(named[ant], named[m])
            if g < need:
                problems.append("%s only %.1f mm from %s (want >= %.0f)" % (ant, g, m, need))
    return problems


def report():
    """Distances the lab and the reviewer will ask about (printed, not pass/fail)."""
    named = {p[0]: p[2] for p in PARTS}
    lines = []
    for ant in ("LTE antenna (FXUB66)", "LoRa antenna (Molex 211140)", "ESP32 antenna"):
        a = named[ant]
        lines.append("%s: %.0f mm behind the front face, %.0f mm from the HELP button" % (ant, a[1], gap(a, named[HELP])))
    a = named["ESP32 antenna"]
    lines.append("ESP32 antenna to the housing: %.0f mm to the top wall, %.0f mm to the left wall, %.0f mm to the back "
                 "plate (Espressif asks for 15 mm; accepted: Wi-Fi is for setup only)" % (H - a[5], a[0], D - a[4]))
    return lines


def drawing(path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    fig, axes = plt.subplots(1, 2, figsize=(15, 6.8), dpi=110)
    colors = plt.get_cmap("tab20").colors
    for ax, (i, j, title, xl, yl) in zip(axes, ((0, 2, "Front view (looking in from the front)", "x (mm)", "z (mm)"),
                                                (0, 1, "Top view (front panel at the bottom)", "x (mm)", "y (mm)"))):
        ax.add_patch(Rectangle((0, 0), W, H if j == 2 else D, fill=False, ec="k", lw=1.5))
        for k, (n, _, bx) in enumerate(PARTS):
            c = colors[k % len(colors)]
            ax.add_patch(Rectangle((bx[i], bx[j]), bx[i + 3] - bx[i], bx[j + 3] - bx[j], fc=c, ec=c, alpha=0.35))
            ax.text((bx[i] + bx[i + 3]) / 2, (bx[j] + bx[j + 3]) / 2, n, ha="center", va="center", fontsize=6.5)
        ax.set_xlim(-8, W + 8)
        ax.set_ylim(-8, (H if j == 2 else D) + 8)
        if j == 1:
            ax.invert_yaxis()
        ax.set_aspect("equal")
        ax.set_title(title, fontsize=10)
        ax.set_xlabel(xl)
        ax.set_ylabel(yl)
    fig.suptitle("Full-board case plan: %.0f x %.0f x %.0f mm inside (today's case: 150 x 130 x 75)" % (W, H, D))
    fig.tight_layout()
    fig.savefig(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--png")
    a = ap.parse_args()
    p = checks()
    for line in p:
        print("  " + line)
    print("case plan checks: %s" % ("OK" if not p else "%d problems" % len(p)))
    for line in report():
        print("  " + line)
    print("inside %.0f x %.0f x %.0f mm = %.2f L (today 1.46 L); outside about %.0f x %.0f x %.0f mm"
          % (W, H, D, W * H * D / 1e6, W + 2 * WALL, H + 2 * WALL, D + FRONT + BACK))
    if a.png:
        drawing(a.png)
    return 1 if p else 0


if __name__ == "__main__":
    sys.exit(main())
