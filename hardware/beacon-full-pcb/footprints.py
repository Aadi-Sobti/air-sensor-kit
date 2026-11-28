"""Project footprints for the full board (beacon_full.pretty), for parts KiCad 10's library doesn't have.

Each footprint is written from the maker's drawing, as text (KiCad's SWIG FootprintSave isn't usable headless). The
numbers and their sources are next to each one; `DESIGN.md` lists the ones to check against the part before ordering.
"""
import os

import kigen

Q = kigen.Q


def _uuid(name, *parts):
    return ["uuid", kigen.stable_uuid("fp", name, *parts)]


def _rect(name, layer, x0, y0, x1, y1, w):
    return ["fp_rect", ["start", x0, y0], ["end", x1, y1], ["stroke", ["width", w], ["type", "solid"]], ["fill", "no"],
            ["layer", Q(layer)], _uuid(name, layer, "%g,%g" % (x0, y0))]


def _text(name, kind, txt, x, y, layer, size=1.0, hide=False):
    eff = ["effects", ["font", ["size", size, size], ["thickness", round(size * 0.15, 3)]]]
    if kind == "user":
        return ["fp_text", "user", Q(txt), ["at", x, y, 0], ["layer", Q(layer)], _uuid(name, "t", txt), eff]
    prop = ["property", Q(kind), Q(txt), ["at", x, y, 0], ["layer", Q(layer)], _uuid(name, "p", kind), eff]
    if hide:
        prop.insert(5, ["hide", "yes"])
    return prop


def smd_pad(name, num, x, y, w, h, shape="rect", rot=0, paste=True, rr=0.25):
    layers = ["F.Cu", "F.Mask"] + (["F.Paste"] if paste else [])
    pad = ["pad", Q(str(num)), "smd", shape, ["at", x, y, rot] if rot else ["at", x, y], ["size", w, h],
           ["layers"] + [Q(L) for L in layers]]
    if shape == "roundrect":
        pad.append(["roundrect_rratio", rr])
    pad.append(_uuid(name, "pad", str(num), "%g,%g" % (x, y)))
    return pad


def tht_pad(name, num, x, y, d, drill, shape="circle"):
    return ["pad", Q(str(num)), "thru_hole", shape, ["at", x, y], ["size", d, d], ["drill", drill],
            ["layers", Q("*.Cu"), Q("*.Mask")], ["remove_unused_layers", "no"], _uuid(name, "pad", str(num), "%g,%g" % (x, y))]


def footprint(name, descr, pads, body, courtyard, attr="smd", extra=(), silk=True):
    """body/courtyard: (x0, y0, x1, y1) in footprint coordinates (mm). silk=False leaves the body outline off the
    silkscreen (for parts whose pads stick out past the body; they get a pin-1 mark instead)."""
    x0, y0, x1, y1 = body
    cx0, cy0, cx1, cy1 = courtyard
    items = ["footprint", Q(name), ["version", 20240108], ["generator", Q("prosefire_footprints")],
             ["layer", Q("F.Cu")], ["descr", Q(descr)], ["tags", Q(name)],
             _text(name, "Reference", "REF**", 0, y0 - 1.2, "F.SilkS"),
             _text(name, "Value", name, 0, y1 + 1.2, "F.Fab"),
             ["attr", attr],
             _rect(name, "F.Fab", x0, y0, x1, y1, 0.1)] + \
            ([_rect(name, "F.SilkS", x0 - 0.12, y0 - 0.12, x1 + 0.12, y1 + 0.12, 0.12)] if silk else []) + \
            [_rect(name, "F.CrtYd", cx0, cy0, cx1, cy1, 0.05),
             _text(name, "user", "${REFERENCE}", 0, 0, "F.Fab")]
    items += list(extra)
    items += pads
    return items


def write(lib, fp):
    os.makedirs(lib, exist_ok=True)
    with open(os.path.join(lib, fp[1] + ".kicad_mod"), "w") as f:
        f.write(kigen.dump(fp) + "\n")


# ------------------------------------------------------------------------------------------------------------------
# The footprints
# ------------------------------------------------------------------------------------------------------------------

def pololu_u3v40f12(shared):
    """Pololu U3V40F12 soldered flat on its straight 6-pin header (same as the driver board): pins OUT GND GND VIN VIN
    EN at 2.54 mm, the 15.2 x 15.2 mm module board laid over the header, parts up. Copied from the driver board."""
    name = "Pololu_U3V40F12_Flat"
    pads = [tht_pad(name, i + 1, 0, round(i * 2.54, 3), 1.7, 1.0, "rect" if i == 0 else "circle") for i in range(6)]
    # module outline (driver board's beacon.pretty): the 15.2 x 15.2 mm board lies to the -x side of the header
    body = (-13.93, -1.23, 1.27, 13.97)
    labels = [_text(name, "user", t, -2.2, round(i * 2.54, 3), "F.SilkS") for i, t in
              enumerate(["OUT", "GND", "GND", "VIN", "VIN", "EN"])]
    for lab in labels:
        lab[-1] = ["effects", ["font", ["size", 1.0, 1.0], ["thickness", 0.16]], ["justify", "right"]]
        lab[4] = _uuid(name, "lab", lab[2])
    return footprint(name, "Pololu U3V40F12 12 V boost on its own straight header, soldered flat, parts up; outline = "
                     "module board", pads, body, body, attr="through_hole", extra=labels)


def wio_sx1262(shared):
    """Seeed Wio-SX1262 (datasheet V1.1, Figure 9 "PCB Footprint" and Figure 8 pinout), top view, origin at the module
    centre. 11.6 x 11.0 mm. Edge pads 0.6 x 2.2 mm centred on the module edge, 1.27 mm pitch.
    Bottom edge, left to right: 1 RF_SW, 2 MISO, 3 MOSI, 4 SCK, 5 NRST, 6 NSS, 7 GND, 8 VCC (pin 1 centre 1.33 mm from
    the left edge). Top edge, left to right: 12 DIO1, 11 BUSY, 10 GND, 9 ANT (first centre 2.60 mm from the left edge).
    The antenna leaves through the module's own IPEX (u.FL) socket at its top-right corner; pad 9 is not used."""
    name = "Seeed_Wio-SX1262"
    pads = []
    for n in range(1, 9):
        pads.append(smd_pad(name, n, round(-5.8 + 1.33 + (n - 1) * 1.27, 3), 5.5, 0.6, 2.2))
    for k, n in enumerate((12, 11, 10, 9)):
        pads.append(smd_pad(name, n, round(-5.8 + 2.60 + k * 1.27, 3), -5.5, 0.6, 2.2))
    body = (-5.8, -5.5, 5.8, 5.5)
    pin1 = ["fp_circle", ["center", -5.0, 7.3], ["end", -4.8, 7.3], ["stroke", ["width", 0.2], ["type", "solid"]],
            ["fill", "yes"], ["layer", Q("F.SilkS")], _uuid(name, "pin1")]
    ipex = _text(name, "user", "IPEX", 3.6, -3.4, "F.Fab", 0.8)
    return footprint(name, "Seeed Wio-SX1262 LoRa module, 12 castellated pads, IPEX antenna socket on the module "
                     "(datasheet V1.1 fig. 9)", pads, body, (-6.1, -6.85, 6.1, 6.85), extra=[pin1, ipex], silk=False)


def ti_dla0010a(shared):
    """TI DLA0010A (VSON-HR, 2.0 x 3.0 mm body, 10 pins), from the TPS63802 datasheet SLVSEU9D "Example board layout"
    and outline 4223750/D (the "1.4 x 2.3 mm" in the datasheet's comparison text is a typo). Left column 1-5 top to
    bottom, 0.6 x 0.25 mm pads centred 0.9 mm left of centre, 0.5 mm pitch. Right column 10 at top down to 6: 0.9 x
    0.25 mm pads centred 0.75 mm right of centre; pin 8 (GND) is 1.3 mm long, centred 0.55 mm right of centre, and
    reaches under the package (x -0.1 to 1.2)."""
    name = "TI_DLA0010A_VSON-HR-10"
    pads = []
    for n in range(1, 6):
        pads.append(smd_pad(name, n, -0.9, round(-1.0 + 0.5 * (n - 1), 3), 0.6, 0.25, "roundrect", rr=0.2))
    for n, y in ((10, -1.0), (9, -0.5), (7, 0.5), (6, 1.0)):
        pads.append(smd_pad(name, n, 0.75, y, 0.9, 0.25, "roundrect", rr=0.2))
    pads.append(smd_pad(name, 8, 0.55, 0.0, 1.3, 0.25, "roundrect", rr=0.2))
    pin1 = ["fp_circle", ["center", -1.75, -1.0], ["end", -1.6, -1.0], ["stroke", ["width", 0.15], ["type", "solid"]],
            ["fill", "yes"], ["layer", Q("F.SilkS")], _uuid(name, "pin1")]
    return footprint(name, "TI VSON-HR DLA0010A (TPS63802), land pattern from datasheet SLVSEU9D", pads,
                     (-1.0, -1.5, 1.0, 1.5), (-1.5, -1.75, 1.5, 1.75), extra=[pin1], silk=False)


def simcom_sim7080g(shared):
    """SIMCom SIM7080G, top view, origin at the module centre; module 15.7 (x) x 17.6 (y) mm.

    From SIMCom "SIM7080G Hardware Design" V1.03, Fig 3 (pin assignment, top view) and Fig 5 (recommended footprint):
    * 42 edge pads, 0.6 x 1.6 mm with round ends (R0.30), centred on the module edge (x = +/-7.85, y = +/-8.8),
      1.10 mm pitch. Left column 1-12 top to bottom (pin 1 at y = -6.05); bottom row 13-21 left to right (x = -4.4 to
      +4.4); right column 22-33 bottom to top; top row 34-42 right to left.
    * 26 inner pads, 0.9 x 1.1 mm (long side pointing outward), 1.40 mm pitch: left column 43-50 at x = -5.35 (y =
      -4.9 to +4.9); bottom row 51-57 at y = +6.3 (x = -4.2 to +4.2); right column 58-62 at x = +5.35 (y = +4.9 up to
      -0.7); top row 63-68 at y = -6.3 (x = +2.8 down to -4.2).
    * 9 centre ground pads 2.6 x 3.1 mm on a 2.90 (x) x 3.40 (y) grid; pad 69 (top left) has the 45-degree corner
      (Fig 5 detail A: 1.57 / 2.07 mm flats).
    Pad positions were measured on Fig 5 (21.6 px/mm at 300 dpi) and agree within 0.05 mm with an independent community
    KiCad board (dgtecwise/sim7080_dev_board), used only as a cross-check. CHECK AGAINST A REAL MODULE (1:1 print)."""
    name = "SIMCom_SIM7080G"
    pads = []
    paste = []

    def window(x, y, w, h, tag):     # a solder-paste opening drawn on F.Paste (the pad itself has no paste)
        paste.append(["fp_rect", ["start", round(x - w / 2, 3), round(y - h / 2, 3)],
                      ["end", round(x + w / 2, 3), round(y + h / 2, 3)], ["stroke", ["width", 0], ["type", "solid"]],
                      ["fill", "yes"], ["layer", Q("F.Paste")], _uuid(name, "paste", tag)])
    via_pads = {45, 63, 66, 67}     # inner ground pads that carry a hand-placed via (circuit.py hand_copper)

    def inner(n, x, y, w, h):
        """Inner pad without paste, plus windows per SIMCom HD Fig 36 (reduced paste for an LGA): 2 x 2 windows, or,
        around a via, two strips at the pad's ends that stay 0.33 mm from the via's centre."""
        pads.append(smd_pad(name, n, x, y, w, h, paste=False))
        if n in via_pads:
            if w > h:
                for sx in (-1, 1):
                    window(x + sx * 0.44, y, 0.22, h - 0.1, "%d%d" % (n, sx))
            else:
                for sy in (-1, 1):
                    window(x, y + sy * 0.44, w - 0.1, 0.22, "%d%d" % (n, sy))
        else:
            for sx in (-1, 1):
                for sy in (-1, 1):
                    window(x + sx * w / 4, y + sy * h / 4, w / 2 - 0.1, h / 2 - 0.1, "%d%d%d" % (n, sx, sy))

    def edge(n, x, y, vertical):
        p = ["pad", Q(str(n)), "smd", "roundrect", ["at", x, y], ["size", 0.6, 1.6] if vertical else ["size", 1.6, 0.6],
             ["layers", Q("F.Cu"), Q("F.Mask"), Q("F.Paste")], ["roundrect_rratio", 0.5], _uuid(name, "pad", str(n))]
        pads.append(p)
    for k in range(12):
        edge(1 + k, -7.85, round(-6.05 + 1.1 * k, 3), False)
        edge(22 + k, 7.85, round(6.05 - 1.1 * k, 3), False)
    for k in range(9):
        edge(13 + k, round(-4.4 + 1.1 * k, 3), 8.8, True)
        edge(34 + k, round(4.4 - 1.1 * k, 3), -8.8, True)
    for k in range(8):
        inner(43 + k, -5.35, round(-4.9 + 1.4 * k, 3), 1.1, 0.9)
    for k in range(7):
        inner(51 + k, round(-4.2 + 1.4 * k, 3), 6.3, 0.9, 1.1)
    for k in range(5):
        inner(58 + k, 5.35, round(4.9 - 1.4 * k, 3), 1.1, 0.9)
    for k in range(6):
        inner(63 + k, round(2.8 - 1.4 * k, 3), -6.3, 0.9, 1.1)
    centre = {69: (-2.9, -3.4), 70: (-2.9, 0.0), 71: (-2.9, 3.4), 72: (0.0, 3.4), 73: (2.9, 3.4), 74: (2.9, 0.0),
              75: (2.9, -3.4), 76: (0.0, -3.4), 77: (0.0, 0.0)}
    for n, (x, y) in centre.items():
        p = ["pad", Q(str(n)), "smd", "roundrect", ["at", x, y], ["size", 2.6, 3.1],
             ["layers", Q("F.Cu"), Q("F.Mask")], ["roundrect_rratio", 0]]
        if n == 69:
            p += [["chamfer_ratio", round(1.03 / 2.6, 3)], ["chamfer", "top_left"]]
        p.append(_uuid(name, "pad", str(n)))
        pads.append(p)
        # Fig 36: 2 x 2 windows (about 31 % of the pad), clear of the centred ground via; pad 69's top-left window is
        # smaller so it stays inside the chamfered corner
        for sx in (-1, 1):
            for sy in (-1, 1):
                if n == 69 and sx < 0 and sy < 0:
                    window(x - 0.55, y - 0.6, 0.55, 0.75, "%d%d%d" % (n, sx, sy))
                else:
                    window(x + sx * 0.6, y + sy * 0.75, 0.65, 0.95, "%d%d%d" % (n, sx, sy))
    body = (-7.85, -8.8, 7.85, 8.8)
    pin1 = ["fp_circle", ["center", -9.2, -6.05], ["end", -9.0, -6.05], ["stroke", ["width", 0.2], ["type", "solid"]],
            ["fill", "yes"], ["layer", Q("F.SilkS")], _uuid(name, "pin1")]
    forbid = _rect(name, "Dwgs.User", 4.7, -7.7, 6.9, -2.4, 0.1)
    note = _text(name, "user", "SIMCom 'forbidden area'", 5.8, -1.6, "Dwgs.User", 0.5)
    corners = []
    for (sx, sy) in ((-1, -1), (1, -1), (1, 1), (-1, 1)):   # silk corner marks clear of the edge pads
        x, y = sx * 9.0, sy * 9.95
        corners.append(["fp_line", ["start", x, y], ["end", x - sx * 1.5, y], ["stroke", ["width", 0.12], ["type", "solid"]],
                        ["layer", Q("F.SilkS")], _uuid(name, "c", str(sx), str(sy), "h")])
        corners.append(["fp_line", ["start", x, y], ["end", x, y - sy * 1.5], ["stroke", ["width", 0.12], ["type", "solid"]],
                        ["layer", Q("F.SilkS")], _uuid(name, "c", str(sx), str(sy), "v")])
    return footprint(name, "SIMCom SIM7080G LTE-M/NB-IoT module, LCC+LGA 77 pads, 17.6 x 15.7 mm (HD V1.03 fig 3/5)",
                     pads, body, (-9.15, -10.1, 9.15, 10.1), extra=[pin1, forbid, note] + corners + paste, silk=False)


ALL = [pololu_u3v40f12, wio_sx1262, ti_dla0010a, simcom_sim7080g]


def write_all(lib, shared):
    for f in ALL:
        write(lib, f(shared))
