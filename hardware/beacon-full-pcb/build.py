"""Build the Help-First beacon FULL board (spin 1, KiCad 10) from design.json: schematic, board, routing, checks,
JLCPCB files.

The full board replaces the LilyGO T-SIM7080G-S3, the Waveshare LoRa module and the driver board with one 4-layer PCB.
`circuit.py` writes design.json (every part, its pins and nets, and its place on the board); this script turns it into
the KiCad project. Run it with the Python that ships inside KiCad 10 (it needs KiCad's `pcbnew` module):

    KICAD_APP=/Applications/KiCad/KiCad.app \
    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 build.py

It writes beacon-full.kicad_sch (+ one sheet per block) / .kicad_pcb / .kicad_pro, runs KiCad's ERC and DRC (with
schematic parity), and writes jlcpcb/ (Gerbers + drill zip, BOM, CPL) and pictures. It exits non-zero if a check fails.
Options: --no-route (place only), --skip-exports.
"""
import csv
import json
import math
import os
import re
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import footprints  # noqa: E402
import kigen  # noqa: E402
import pcbnew  # noqa: E402
import route  # noqa: E402

KICAD_APP = os.environ.get("KICAD_APP", "/Applications/KiCad/KiCad.app")
SHARED = os.path.join(KICAD_APP, "Contents", "SharedSupport")
CLI = os.path.join(KICAD_APP, "Contents", "MacOS", "kicad-cli")
NAME = "beacon-full"
LIB = "beacon_full"
OX, OY = 100.0, 100.0          # board's top-left corner on the KiCad page (mm)
NC_NETS = {}                   # (ref, pin) -> KiCad's "unconnected-(...)" net name, read from the netlist
LAYER = {"F.Cu": pcbnew.F_Cu, "B.Cu": pcbnew.B_Cu, "In1.Cu": pcbnew.In1_Cu, "In2.Cu": pcbnew.In2_Cu}


def P(x, y):
    return kigen.pt(OX + x, OY + y)


# ------------------------------------------------------------------------------------------------------------------
# libraries
# ------------------------------------------------------------------------------------------------------------------

def fp_dir(lib):
    return os.path.join(HERE, LIB + ".pretty") if lib == LIB else os.path.join(SHARED, "footprints", lib + ".pretty")


def custom_symbols(design):
    syms = {}
    for lib_id, s in design["symbols"].items():
        lib, name = lib_id.split(":")
        syms[lib_id] = kigen.make_symbol(lib, name, [tuple(p) if p else None for p in s["left"]],
                                         [tuple(p) if p else None for p in s["right"]], ref=s.get("ref", "U"),
                                         value=s.get("value"), footprint=s.get("footprint", ""),
                                         top=[tuple(p) if p else None for p in s.get("top", [])],
                                         bottom=[tuple(p) if p else None for p in s.get("bottom", [])],
                                         descr=s.get("descr", ""))
    # also save them as a normal KiCad symbol library, so the project opens in KiCad with its own symbols
    body = ["kicad_symbol_lib", ["version", "20231120"], ["generator", kigen.Q("prosefire_kigen")],
            ["generator_version", kigen.Q("8.0")]]
    for lib_id, s in syms.items():
        s2 = kigen._deepcopy(s)
        s2[1] = kigen.Q(lib_id.split(":")[1])
        body.append(s2)
    with open(os.path.join(HERE, LIB + ".kicad_sym"), "w") as f:
        f.write(kigen.dump(body) + "\n")
    return syms


def lib_tables(components):
    syms = sorted({c["symbol"].split(":")[0] for c in components})
    fps = sorted({c["footprint"].split(":")[0] for c in components if c["footprint"]})
    with open(os.path.join(HERE, "sym-lib-table"), "w") as f:
        f.write("(sym_lib_table\n  (version 7)\n")
        for s in syms:
            uri = "${KIPRJMOD}/%s.kicad_sym" % LIB if s == LIB else "${KICAD10_SYMBOL_DIR}/%s.kicad_sym" % s
            f.write('  (lib (name "%s")(type "KiCad")(uri "%s")(options "")(descr ""))\n' % (s, uri))
        f.write(")\n")
    with open(os.path.join(HERE, "fp-lib-table"), "w") as f:
        f.write("(fp_lib_table\n  (version 7)\n")
        for s in fps:
            uri = "${KIPRJMOD}/%s.pretty" % LIB if s == LIB else "${KICAD10_FOOTPRINT_DIR}/%s.pretty" % s
            f.write('  (lib (name "%s")(type "KiCad")(uri "%s")(options "")(descr ""))\n' % (s, uri))
        f.write(")\n")


def write_rules(design):
    """JLCPCB-safe design rules for a 4-layer board (above JLCPCB's published 4-layer minimums)."""
    r = design["rules"]
    with open(os.path.join(HERE, NAME + ".kicad_dru"), "w") as f:
        f.write("""(version 1)
(rule "JLCPCB clearance" (constraint clearance (min %(clearance)smm)))
(rule "JLCPCB track" (constraint track_width (min %(track)smm)))
(rule "JLCPCB via" (constraint via_diameter (min 0.45mm)) (constraint hole_size (min 0.2mm)))
(rule "JLCPCB annular ring" (constraint annular_width (min 0.1mm)))
(rule "JLCPCB hole to hole" (constraint hole_to_hole (min 0.25mm)))
(rule "copper to edge" (constraint edge_clearance (min 0.4mm)))
(rule "silk text" (layer "F.SilkS") (constraint text_height (min 1.0mm)) (constraint text_thickness (min 0.15mm)))
(rule "silk text, bottom" (layer "B.SilkS") (constraint text_height (min 1.0mm)) (constraint text_thickness (min 0.15mm)))
""" % r)


# ------------------------------------------------------------------------------------------------------------------
# schematic
# ------------------------------------------------------------------------------------------------------------------

def schematic(design, libs):
    comps = []
    for c in design["components"]:
        fields = {k: v for k, v in (("LCSC", c.get("lcsc", "")), ("MPN", c.get("mpn", ""))) if v}
        comps.append({"ref": c["ref"], "value": c["value"], "symbol": c["symbol"], "footprint": c["footprint"],
                      "in_bom": c.get("jlcpcb", False), "on_board": bool(c["footprint"]),
                      "pins": c["pins"], "sheet": c["sheet"], "fields": fields, "dnp": c.get("dnp", False)})
    notes = [(n[0], n[1]) for n in design.get("notes", [])]
    return kigen.write_hierarchy(HERE, NAME, design["title"], design["sheets"], comps, libs, notes=notes,
                                 comment="Generated by hardware/beacon-full-pcb/build.py from design.json: edit circuit.py, not this file")


# ------------------------------------------------------------------------------------------------------------------
# board
# ------------------------------------------------------------------------------------------------------------------

def text(board, x, y, size, s, justify="left", layer=pcbnew.F_SilkS, angle=0):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(s)
    t.SetPosition(P(x, y))
    t.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(size), pcbnew.FromMM(size)))
    t.SetTextThickness(pcbnew.FromMM(max(0.16, size * 0.16)))
    t.SetLayer(layer)
    if angle:
        t.SetTextAngleDegrees(angle)
    if layer == pcbnew.B_SilkS:
        t.SetMirrored(True)
    t.SetHorizJustify({"left": pcbnew.GR_TEXT_H_ALIGN_LEFT, "right": pcbnew.GR_TEXT_H_ALIGN_RIGHT,
                       "center": pcbnew.GR_TEXT_H_ALIGN_CENTER}[justify])
    t.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)
    board.Add(t)


def outline(board, pts, layer=pcbnew.Edge_Cuts, w=0.1):
    for (a, b), (c, d) in zip(pts, pts[1:] + pts[:1]):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetLayer(layer)
        s.SetStart(P(a, b))
        s.SetEnd(P(c, d))
        s.SetWidth(pcbnew.FromMM(w))
        board.Add(s)


def rule_area(board, pts, name, tracks=True, vias=True, pads=True, fills=True, footprints=False, layers=None):
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetZoneName(name)
    z.SetDoNotAllowTracks(tracks)
    z.SetDoNotAllowVias(vias)
    z.SetDoNotAllowPads(pads)
    z.SetDoNotAllowZoneFills(fills)
    z.SetDoNotAllowFootprints(footprints)
    if layers is None:
        z.SetLayerSet(pcbnew.LSET.AllCuMask())
    else:
        ls = pcbnew.LSET()
        for L in layers:
            ls.AddLayer(LAYER[L])
        z.SetLayerSet(ls)
    ol = z.Outline()
    ol.NewOutline()
    for (x, y) in pts:
        ol.Append(pcbnew.FromMM(OX + x), pcbnew.FromMM(OY + y))
    board.Add(z)
    return z


def board(design, sym_paths, sheet_uuids):
    b = pcbnew.BOARD()
    ds = b.GetDesignSettings()
    nlay = design["board"]["layers"]
    b.SetCopperLayerCount(nlay)
    ds.SetCopperLayerCount(nlay)
    for L in (pcbnew.In1_Cu, pcbnew.In2_Cu):   # plane layers: the autorouter may only drop vias through them
        b.SetLayerType(L, pcbnew.LT_POWER)
    ds.SetBoardThickness(pcbnew.FromMM(design["board"]["thickness"]))
    W, H = design["board"]["w"], design["board"]["h"]
    ds.SetAuxOrigin(P(0, H))   # drill/place origin: the board's bottom-left corner
    ds.m_MinResolvedSpokes = 1
    nets = {}

    def net(name):
        if name not in nets:
            ni = pcbnew.NETINFO_ITEM(b, name)
            b.Add(ni)
            nets[name] = ni
        return nets[name]

    sheet_title = dict((k, t) for k, t in design["sheets"])
    for c in design["components"]:
        if not c["footprint"]:
            continue
        lib, name = c["footprint"].split(":")
        fp = pcbnew.FootprintLoad(fp_dir(lib), name)
        if fp is None:
            raise SystemExit("footprint not found: " + c["footprint"])
        fp.SetFPID(pcbnew.LIB_ID(lib, name))
        fp.SetReference(c["ref"])
        fp.SetValue(c["value"])
        for k, v in (("LCSC", c.get("lcsc", "")), ("MPN", c.get("mpn", ""))):
            if v:
                fp.SetField(k, v)
                fld = fp.GetField(k)
                fld.SetVisible(False)
                fld.SetLayer(pcbnew.F_Fab)
        fp.Value().SetLayer(pcbnew.F_Fab)
        fp.Value().SetVisible(False)
        if c.get("side", "F") == "B":
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetPosition(P(c["x"], c["y"]))
        fp.SetOrientationDegrees(c["rot"])
        su, sy = sym_paths[c["ref"]]
        fp.SetPath(pcbnew.KIID_PATH("/%s/%s" % (su, sy)))
        fp.SetSheetname(sheet_title[c["sheet"]])
        fp.SetSheetfile("%s-%s.kicad_sch" % (NAME, c["sheet"]))
        if not c.get("jlcpcb", False):
            fp.SetExcludedFromBOM(True)
            fp.SetExcludedFromPosFiles(True)
        if c.get("dnp"):
            fp.SetDNP(True)
        b.Add(fp)
        for p in fp.Pads():
            if p.GetNumber() in c["pins"]:
                p.SetNet(net(c["pins"][p.GetNumber()]))
            elif (c["ref"], p.GetNumber()) in NC_NETS:
                p.SetNet(net(NC_NETS[(c["ref"], p.GetNumber())]))
        ref = fp.Reference()
        ref.SetLayer(pcbnew.F_Fab if c.get("side", "F") == "F" else pcbnew.B_Fab)
        ref.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(0.7), pcbnew.FromMM(0.7)))
        ref.SetTextThickness(pcbnew.FromMM(0.1))
    outline(b, [tuple(p) for p in design["board"]["outline"]])
    for k in design.get("keepouts", []):
        rule_area(b, [tuple(p) for p in k["pts"]], k["name"], tracks=k.get("tracks", True), vias=k.get("vias", True),
                  pads=k.get("pads", True), fills=k.get("fills", True), footprints=k.get("footprints", False),
                  layers=k.get("layers"))
    for (x, y, size, s, just) in design.get("silk", []):
        text(b, x, y, size, s, just)
    return b


def rf_tracks(b, design):
    """Hand-placed 50-ohm RF traces (grounded coplanar waveguide over the In1 ground plane), each with a fence of ground
    vias along both sides."""
    for rf in design.get("rf", []):
        pts = [(OX + x, OY + y) for (x, y) in rf["pts"]]
        route.track(b, rf["net"], pts, rf["w"])
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            L = math.hypot(x1 - x0, y1 - y0)
            if L < 0.01:
                continue
            ux, uy = (x1 - x0) / L, (y1 - y0) / L
            off = rf["w"] / 2 + rf["gap"] + 0.3 + 0.35
            n = max(1, int(L / rf.get("fence", 1.5)))
            for i in range(n + 1):
                t = i / n
                if (x0, y0) == pts[0] and L * t < rf.get("fence_from", 0.0):
                    continue
                for sgn in (-1, 1):
                    vx, vy = x0 + ux * L * t - uy * off * sgn, y0 + uy * L * t + ux * off * sgn
                    if rf.get("fence_skip") and any(abs(vx - OX - sx) < 0.8 and abs(vy - OY - sy) < 0.8
                                                    for (sx, sy) in rf["fence_skip"]):
                        continue
                    via = pcbnew.PCB_VIA(b)
                    via.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(vx), pcbnew.FromMM(vy)))
                    via.SetWidth(pcbnew.FromMM(0.6))
                    via.SetDrill(pcbnew.FromMM(0.3))
                    via.SetNet(b.FindNet("GND"))
                    b.Add(via)


def hand_tracks(b, design):
    for t in design.get("tracks", []):
        route.track(b, t["net"], [(OX + x, OY + y) for (x, y) in t["pts"]], t["w"], LAYER[t.get("layer", "F.Cu")])
    for v in design.get("vias", []):
        via = pcbnew.PCB_VIA(b)
        via.SetPosition(P(v["x"], v["y"]))
        via.SetWidth(pcbnew.FromMM(v.get("d", 0.6)))
        via.SetDrill(pcbnew.FromMM(v.get("drill", 0.3)))
        via.SetNet(b.FindNet(v["net"]))
        b.Add(via)


def do_route(b, design):
    R = design["route"]
    rf_tracks(b, design)
    hand_tracks(b, design)
    for ref in R.get("escapes", []):
        route.escape_stubs(b, ref, R["escape_len"], R["escape_w"], skip=R.get("escape_skip", {}).get(ref, []),
                           long=R.get("escape_long", {}).get(ref, []), long_len=R.get("escape_long_len", 1.6))
    r = route.Router(b, pitch=R["pitch"], clearance=R["clearance"], edge_clear=R["edge_clear"],
                     via_d=design["rules"]["via_d"] + 0.0, via_drill=design["rules"]["via_drill"] + 0.0)
    for k in design.get("keepouts", []):
        xs = [p[0] for p in k["pts"]]
        ys = [p[1] for p in k["pts"]]
        box = (OX + min(xs), OY + min(ys), OX + max(xs), OY + max(ys))
        if k.get("tracks", True):
            r.keepouts.append((None, ) + box)
        if k.get("vias", True):
            r.via_keepouts.append(box)
    for box in R.get("via_keepouts", []):
        r.via_keepouts.append((OX + box[0], OY + box[1], OX + box[2], OY + box[3]))
    # planes: every SMD pad of a plane net that sits over its plane region gets a via down to it, before any signal is
    # routed; pads outside the region are joined to that copper by the router afterwards
    def inside(x, y, box):
        return box[0] <= x - OX <= box[2] and box[1] <= y - OY <= box[3]
    plane_out = {}
    for netname, cfg in R["plane_nets"].items():
        cfg = cfg or {}
        allow = cfg.get("inside")
        forbid = cfg.get("forbid", [])
        pads, out = [], []
        for fp in b.GetFootprints():
            for p in fp.Pads():
                if p.GetNetname() != netname:
                    continue
                key = fp.GetReference() + "." + p.GetNumber()
                q = p.GetPosition()
                x, y = pcbnew.ToMM(q.x), pcbnew.ToMM(q.y)
                ok = (allow is None or inside(x, y, allow)) and not any(inside(x, y, f) for f in forbid)
                if not ok:
                    out.append(key)
                elif p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD and key not in R.get("no_plane_via", []):
                    pads.append(key)
        fb = [(OX + q[0], OY + q[1], OX + q[2], OY + q[3]) for q in forbid]
        al = (OX + allow[0], OY + allow[1], OX + allow[2], OY + allow[3]) if allow else None
        made = route.via_stubs(r, netname, pads, width=R["stub_w"], per_pad=1, forbid=fb, allow=al,
                               big=R.get("big_pad_vias", {}))
        plane_out[netname] = out
        print("  plane vias %-10s %d pads, %d vias, %d pads outside the plane" % (netname, len(pads), made, len(out)))
    done = set()
    for (n, w, only) in R["wide"]:
        ok = r.route_net(n, w, only=only, use_existing=True)
        if not ok and w > 0.6:
            r.failed = [f for f in r.failed if f[0] != n]
            ok = r.route_net(n, round(w * 0.6, 2), only=only, use_existing=True)
            w = round(w * 0.6, 2)
        done.add(n)
        print("  route %-12s %.2f mm %s" % (n, w, "ok" if ok else "FAILED"))
    for n, out in plane_out.items():
        if out:
            ok = r.route_net(n, R["plane_w"].get(n, 0.4), only=out, use_existing=True)
            print("  route %-12s %d pads off its plane %s" % (n, len(out), "ok" if ok else "FAILED"))
    names = sorted({p.GetNetname() for fp in b.GetFootprints() for p in fp.Pads() if p.GetNetname()})
    for n in names:
        if n in done or n in R["plane_nets"] or n.startswith("unconnected-"):
            continue
        ok = r.route_net(n, R["signal_w"])
        if not ok:
            print("  route %-12s FAILED" % n)
    route.stitch(r, "GND", spacing=R.get("stitch", 4.0), margin=1.5)
    return r


def zones(b, design, layers=None, fill=True):
    W, H = design["board"]["w"], design["board"]["h"]
    for z in design["zones"]:
        if layers is not None and z["layer"] not in layers:
            continue
        pts = z.get("pts")
        if pts is None:
            x0, y0, x1, y1 = z.get("box", (0.3, 0.3, W - 0.3, H - 0.3))
            pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        route.add_zone_poly(b, z["net"], LAYER[z["layer"]], [(OX + x, OY + y) for (x, y) in pts],
                            clearance=z.get("clearance", 0.25), min_w=0.2, thermal_gap=0.3, spoke=z.get("spoke", 0.4),
                            priority=z.get("priority", 0), solid=z.get("solid", False),
                            holes=[[(OX + x, OY + y) for (x, y) in h] for h in z.get("holes", [])])
    if fill:
        route.fill_zones(b)


FREEROUTING = os.environ.get("FREEROUTING", "")
# Freerouting 2.6 settings for every run: no window, no usage analytics, no vias in SMD pads (it otherwise copies the
# board's own via-in-pad under the modem everywhere), and no "auto-neck" fallback (it otherwise finishes a hard board by
# shrinking tracks, power nets included, to 0.15 mm). A connection it can't route stays unrouted and DRC reports it.
FR_FLAGS = ["--gui.enabled=false", "--usage_and_diagnostic_data.disable_analytics=true",
            "--router.autorouter.via_in_pad=false", "--router.autorouter.via_touching_pad=false",
            "--router.autorouter.fallback_strategies=direct-first,fanout-retry,short-escape,open-escape,no-fanout"]


def freeroute(b, design):
    """Route with Freerouting (decision #55): lock the hand-placed copper, give Freerouting the inner planes (so it
    drops vias to them), export a Specctra DSN with per-class track widths, run the command-line router, and import
    its session. The outer-layer ground pours and stitching vias are added afterwards."""
    R = design["route"]
    rf_tracks(b, design)
    hand_tracks(b, design)
    for t in b.GetTracks():
        t.SetLocked(True)
    zones(b, design, layers=("In1.Cu", "In2.Cu"), fill=False)
    dsn = os.path.join(HERE, NAME + ".dsn")
    ses = os.path.join(HERE, NAME + ".ses")
    for f in (dsn, ses):
        if os.path.exists(f):
            os.remove(f)
    if not pcbnew.ExportSpecctraDSN(b, dsn):
        raise SystemExit("DSN export failed")
    txt = open(dsn).read()
    um = lambda mm: str(int(round(mm * 1000)))
    clr = um(R["default_clearance"])
    txt = txt.replace("(clearance 200)", "(clearance %s)" % clr)
    m = re.search(r"\(class kicad_default (.*?)\(circuit", txt, re.S)
    names = m.group(1).split()
    moved = {n for c in R["classes"].values() for n in c["nets"]}
    keep = [n for n in names if n not in moved]
    txt = txt[:m.start(1)] + "\n      ".join([" ".join(keep[i:i + 8]) for i in range(0, len(keep), 8)]) + "\n      " + txt[m.end(1):]
    extra = ""
    for cname, c in R["classes"].items():
        extra += ("    (class %s %s\n      (circuit (use_via \"Via[0-3]_600:300_um\"))\n"
                  "      (rule (width %s) (clearance %s))\n    )\n") % (cname, " ".join(c["nets"]), um(c["width"]),
                                                                       um(c["clearance"]))
    i = txt.index("  (wiring")
    j = txt.rindex("  )", 0, i)          # end of (network ...)
    txt = txt[:j] + extra + txt[j:]
    open(dsn, "w").write(txt)
    # the session is kept in the repo with a fingerprint of the DSN it answers (first line = local path, skipped), so a
    # rebuild with unchanged inputs reuses it: same board, no Freerouting needed
    import hashlib
    # (part values are left out of the fingerprint: they don't change the copper)
    geometry = re.sub(r" \(PN [^)]*\)", "", txt.split("\n", 1)[1])
    sha = hashlib.sha256((geometry + " ".join(FR_FLAGS)).encode()).hexdigest()
    shafile = os.path.join(HERE, NAME + ".ses.sha256")
    kept = os.path.join(HERE, NAME + "-routed.ses")
    if os.path.exists(kept) and os.path.exists(shafile) and open(shafile).read().strip() == sha \
            and "--reroute" not in sys.argv:
        print("  reusing %s (inputs unchanged)" % os.path.basename(kept))
        shutil.copy(kept, ses)
    else:
        if not FREEROUTING:
            raise SystemExit("inputs changed since the kept route: set FREEROUTING=/path/to/freerouting-cli")
        print("  Freerouting ...")
        p = subprocess.run([FREEROUTING, "-de", dsn, "-do", ses,
                            "--router.autorouter.max_passes=%d" % R.get("fr_passes", 60)] + FR_FLAGS,
                           capture_output=True, text=True, cwd=os.path.dirname(FREEROUTING),
                           timeout=R.get("fr_timeout_s", 1800))
        log = os.path.join(HERE, "freerouting.log")
        open(log, "w").write(p.stdout + p.stderr)
        rejected = [l for l in (p.stdout + p.stderr).splitlines() if "Unknown settings property" in l
                    or "Failed to apply" in l]
        if rejected:
            raise SystemExit("Freerouting refused a setting: " + rejected[0])
        tail = [l for l in (p.stdout + p.stderr).splitlines() if "unrouted" in l.lower()][-1:]
        print("   ", " | ".join(tail) or "(see freerouting.log)")
        if not os.path.exists(ses):
            raise SystemExit("Freerouting wrote no session file (see freerouting.log)")
        shutil.copy(ses, kept)
        open(shafile, "w").write(sha + "\n")
    if not pcbnew.ImportSpecctraSES(b, ses):
        raise SystemExit("SES import failed")


def silk_labels(b, design):
    """Silkscreen: the connector names and pin legends from circuit.py LABELS (top and bottom), then every test pad's
    name. Each text goes at its given spot or, if that is taken, the nearest free spot around it that clears pads,
    part outlines (courtyards, top only), holes, other text and the board edge."""
    W, H = design["board"]["w"], design["board"]["h"]

    def box_mm(bb, grow=0.0):
        return (pcbnew.ToMM(bb.GetX()) - grow, pcbnew.ToMM(bb.GetY()) - grow,
                pcbnew.ToMM(bb.GetRight()) + grow, pcbnew.ToMM(bb.GetBottom()) + grow)

    def hit(a, c):
        return not (a[2] <= c[0] or c[2] <= a[0] or a[3] <= c[1] or c[3] <= a[1])
    blocked = {pcbnew.F_SilkS: [], pcbnew.B_SilkS: []}
    for fp in b.GetFootprints():
        for pad in fp.Pads():
            bb = box_mm(pad.GetBoundingBox(), 0.2)
            if pad.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                blocked[pcbnew.F_SilkS].append(bb)
                blocked[pcbnew.B_SilkS].append(bb)
            else:
                blocked[pcbnew.B_SilkS if pad.IsOnLayer(pcbnew.B_Cu) else pcbnew.F_SilkS].append(bb)
        for item in fp.GraphicalItems():
            if item.GetLayer() in (pcbnew.F_CrtYd, pcbnew.F_SilkS) and not fp.GetReference().startswith("TP"):
                blocked[pcbnew.F_SilkS].append(box_mm(item.GetBoundingBox(), 0.05))
            if fp.GetReference().startswith("H") and item.GetLayer() == pcbnew.F_CrtYd:
                blocked[pcbnew.B_SilkS].append(box_mm(item.GetBoundingBox(), 0.05))
    for d in b.GetDrawings():
        if d.GetLayer() in blocked:
            blocked[d.GetLayer()].append(box_mm(d.GetBoundingBox(), 0.2))
    edge = (OX + 0.4, OY + 0.4, OX + W - 0.4, OY + H - 0.4)
    rings = [(0, 0)] + [(dx, dy) for r in (1.0, 1.6, 2.2, 2.8, 3.4, 4.0, 5.0)
                        for (dx, dy) in ((0, -r), (0, r), (r, 0), (-r, 0), (r, -r), (-r, -r), (r, r), (-r, r))]

    def put(s, x, y, size, layer, search=True, angle=0):
        for (dx, dy) in (rings if search else rings[:1]):
            t = pcbnew.PCB_TEXT(b)
            t.SetText(s)
            t.SetLayer(layer)
            t.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(size), pcbnew.FromMM(size)))
            t.SetTextThickness(pcbnew.FromMM(0.16))
            if angle:
                t.SetTextAngleDegrees(angle)
            if layer == pcbnew.B_SilkS:
                t.SetMirrored(True)
            t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER)
            t.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)
            t.SetPosition(kigen.pt(OX + x + dx, OY + y + dy))
            bb = box_mm(t.GetBoundingBox(), 0.0)
            if bb[0] < edge[0] or bb[1] < edge[1] or bb[2] > edge[2] or bb[3] > edge[3]:
                continue
            if any(hit(bb, k) for k in blocked[layer]):
                continue
            b.Add(t)
            blocked[layer].append(box_mm(t.GetBoundingBox(), 0.2))
            return True
        return False
    missing = []
    for lb in design.get("labels", []):
        layer = pcbnew.B_SilkS if lb.get("side") == "B" else pcbnew.F_SilkS
        if not put(lb["text"], lb["x"], lb["y"], lb.get("size", 1.0), layer, lb.get("search", True), lb.get("angle", 0)):
            missing.append(lb["text"])
    first = design.get("tp_first", [])
    tps = sorted((fp for fp in b.GetFootprints() if fp.GetReference().startswith("TP")),
                 key=lambda f: (f.GetReference() not in first, f.GetReference()))
    for fp in tps:
        c = fp.Pads()[0].GetPosition()
        if not put(fp.GetReference(), pcbnew.ToMM(c.x) - OX, pcbnew.ToMM(c.y) - OY, 1.0, pcbnew.F_SilkS):
            missing.append(fp.GetReference())
    if missing:
        print("  no silk room for:", ", ".join(missing), "(named on the assembly drawing)")
    return missing


def check_power_widths(b, design):
    """No neck-downs on power nets (Freerouting's neck-down fallback once finished this board by shrinking power tracks
    to 0.15 mm for tens of millimetres). A router-placed track on a power net must be at its class width, except where
    it enters a pin (at most 1 mm long, ending on a pad of the same net, at least 0.25 mm wide) or for a short squeeze
    (at most 3 mm, at least 70 % of the class width). Hand-placed tracks are locked and exempt."""
    want = {n: c["width"] for c in design["route"]["classes"].values() for n in c["nets"]}
    pads = {}
    for fp in b.GetFootprints():
        for pad in fp.Pads():
            pads.setdefault(pad.GetNetname(), []).append(pad)

    def on_pad(net, p):
        return any(q.HitTest(p, pcbnew.FromMM(0.05)) for q in pads.get(net, []))
    bad = {}
    for t in b.GetTracks():
        if t.GetClass() != "PCB_TRACK" or t.IsLocked():
            continue
        n = t.GetNetname()
        if n not in want:
            continue
        w, L = pcbnew.ToMM(t.GetWidth()), pcbnew.ToMM(t.GetLength())
        if w >= want[n] - 0.001:
            continue
        if L <= 0.1 or (L <= 1.0 and w >= 0.249 and (on_pad(n, t.GetStart()) or on_pad(n, t.GetEnd()))):
            continue
        if L <= 3.0 and w >= 0.7 * want[n] - 0.001:
            continue
        bad[n] = bad.get(n, 0.0) + L
    for n, L in sorted(bad.items()):
        print("  power track too narrow: %s, %.1f mm below %.2f mm" % (n, L, want[n]))
    print("  power-track width check: %s" % ("OK" if not bad else "%d nets FAIL" % len(bad)))
    return bad


def trim_dangling_stubs(b):
    """A hand-placed pin stub whose far end the router didn't use is cut back to where the router's track meets it, or
    removed if the router connected the pin directly (KiCad would warn about a dangling track end)."""
    def seg_dist(p, a, c):
        ax, ay, cx, cy, px, py = a.x, a.y, c.x, c.y, p.x, p.y
        dx, dy = cx - ax, cy - ay
        L2 = dx * dx + dy * dy
        u = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
        return math.hypot(px - ax - u * dx, py - ay - u * dy), u
    changed = 0
    for _ in range(4):
        b.BuildConnectivity()
        conn = b.GetConnectivity()
        todo = []
        for t in b.GetTracks():
            pos = pcbnew.VECTOR2I(0, 0)
            if t.GetClass() == "PCB_TRACK" and t.IsLocked() and conn.TestTrackEndpointDangling(t, False, pos):
                todo.append((t, pos))
        if not todo:
            break
        for t, pos in todo:
            far, near = (t.GetEnd(), t.GetStart()) if (t.GetEnd() - pos).EuclideanNorm() < 10 else \
                (t.GetStart(), t.GetEnd())
            best = None
            me = t.m_Uuid.AsString()
            for o in b.GetTracks():
                if o.m_Uuid.AsString() == me or o.GetNetname() != t.GetNetname():
                    continue
                for q in ((o.GetPosition(),) if o.GetClass() == "PCB_VIA" else (o.GetStart(), o.GetEnd())):
                    d, u = seg_dist(q, near, far)       # another track's end lying on this stub's axis
                    if d <= 5 and (q - near).EuclideanNorm() > 10 and (far - q).EuclideanNorm() > 10 and \
                            (best is None or u > best[0]):
                        best = (u, q)
            before = conn.GetUnconnectedCount(False)
            if best is not None:
                if far == t.GetEnd():
                    t.SetEnd(best[1])
                else:
                    t.SetStart(best[1])
            else:
                b.Remove(t)
                b.BuildConnectivity()
                if b.GetConnectivity().GetUnconnectedCount(False) > before:
                    b.Add(t)
                    continue
            changed += 1
    if changed:
        print("  trimmed %d hand-placed stub ends the router didn't use" % changed)


def prune_stitch_vias(b, before, clearance=0.2):
    """Drop any ground stitching via that ended up closer than the clearance to another net's copper."""
    clr = pcbnew.FromMM(clearance)
    others = [t for t in b.GetTracks() if t.GetNetname() != "GND"]
    pads = [p for fp in b.GetFootprints() for p in fp.Pads() if p.GetNetname() != "GND"]
    gone = 0
    for v in list(b.GetTracks()):
        if v.GetClass() != "PCB_VIA" or v.m_Uuid.AsString() in before or v.GetNetname() != "GND":
            continue
        pos, r = v.GetPosition(), v.GetWidth(pcbnew.F_Cu) // 2
        bad = any(p.HitTest(pos, r + clr) for p in pads)
        for t in others:
            if bad:
                break
            if t.GetClass() == "PCB_VIA":
                bad = (t.GetPosition() - pos).EuclideanNorm() < r + t.GetWidth(pcbnew.F_Cu) // 2 + clr
            else:
                bad = t.HitTest(pos, r + clr)
        if bad:
            b.Remove(v)
            gone += 1
    if gone:
        print("  removed %d stitching vias too close to other nets" % gone)


def widen_thin_tracks(b, design):
    """Freerouting occasionally leaves a fraction of a millimetre at 0.12 mm where a track enters a pin; bring every
    track up to the rule minimum (DRC then checks the clearances)."""
    tmin = pcbnew.FromMM(design["rules"]["track"])
    n = 0
    for t in b.GetTracks():
        if t.GetClass() == "PCB_TRACK" and t.GetWidth() < tmin:
            t.SetWidth(tmin)
            n += 1
    if n:
        print("  widened %d router segments to %.2f mm" % (n, design["rules"]["track"]))


def check_via_in_pad(b, design):
    """No via may touch a pasted SMD pad (solder would wick into the hole), except the hand-placed ground vias in the
    SIM7080G's centre/inner pads and the amplifier's exposed pad, which DESIGN.md lists."""
    allow = {tuple(a) for a in design["route"].get("via_in_pad_ok", [])}
    pads = []
    for fp in b.GetFootprints():
        for pad in fp.Pads():
            if pad.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                continue
            if not (pad.IsOnLayer(pcbnew.F_Paste) or pad.IsOnLayer(pcbnew.B_Paste)):
                continue
            pads.append((fp.GetReference(), pad.GetNumber(), pad, pad.GetBoundingBox()))
    bad = []
    for v in b.GetTracks():
        if v.GetClass() != "PCB_VIA":
            continue
        pos, r = v.GetPosition(), v.GetWidth(pcbnew.F_Cu) // 2
        for ref, num, pad, bb in pads:
            if not (bb.GetX() - r <= pos.x <= bb.GetRight() + r and bb.GetY() - r <= pos.y <= bb.GetBottom() + r):
                continue
            if pad.HitTest(pos, r):
                if v.IsLocked() and ((ref, "*") in allow or (ref, num) in allow):
                    continue
                bad.append("%s.%s (via at %.2f,%.2f)" % (ref, num, pcbnew.ToMM(pos.x) - OX, pcbnew.ToMM(pos.y) - OY))
    for x in bad[:20]:
        print("  via in pad:", x)
    print("  via-in-pad check: %s" % ("OK" if not bad else "%d FAIL" % len(bad)))
    return bad


# ------------------------------------------------------------------------------------------------------------------
# checks and exports
# ------------------------------------------------------------------------------------------------------------------

def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    out = "\n".join(l for l in (p.stdout + p.stderr).splitlines() if "Fontconfig" not in l and "assert" not in l)
    return p.returncode, out


def check_drill_alignment(gerb):
    """Fail loudly if the drill file and the copper Gerber don't share an origin: every plated hole (a slot by its
    midpoint) must sit on a top-copper flash, within 0.01 mm (the drill file has 3 decimals, the Gerber 6)."""
    files = os.listdir(gerb)
    drl = [f for f in files if f.endswith("-PTH.drl")][0]
    gtl = [f for f in files if f.endswith("F_Cu.gtl")][0]
    holes = []
    for line in open(os.path.join(gerb, drl)):
        m = re.match(r"X(-?[0-9.]+)Y(-?[0-9.]+)(G85X(-?[0-9.]+)Y(-?[0-9.]+))?", line.strip())
        if m:
            x, y = float(m.group(1)), float(m.group(2))
            if m.group(3):
                x, y = (x + float(m.group(4))) / 2, (y + float(m.group(5))) / 2
            holes.append((x, y))
    fmt = open(os.path.join(gerb, gtl)).read()
    dec = int(re.search(r"%FSLAX(\d)(\d)Y", fmt).group(2))
    grid = {}
    for m in re.finditer(r"X(-?\d+)Y(-?\d+)D03", fmt):
        fx, fy = int(m.group(1)) / 10 ** dec, int(m.group(2)) / 10 ** dec
        grid.setdefault((round(fx), round(fy)), []).append((fx, fy))

    def on_flash(x, y):
        for k in ((round(x) + dx, round(y) + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
            if any(abs(fx - x) <= 0.01 and abs(fy - y) <= 0.01 for (fx, fy) in grid.get(k, ())):
                return True
        return False
    off = [h for h in holes if not on_flash(*h)]
    print("  drill check: %d plated holes, %d not on a top-copper flash" % (len(holes), len(off)))
    if off:
        raise SystemExit("drill file and Gerbers disagree, e.g. hole at %s" % (off[0],))


def exports(design):
    out = os.path.join(HERE, "jlcpcb")
    gerb = os.path.join(out, "gerbers")
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(gerb)
    pcb = os.path.join(HERE, NAME + ".kicad_pcb")
    run([CLI, "pcb", "export", "gerbers", "--layers",
         "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts",
         "--subtract-soldermask", "--no-x2", "--use-drill-file-origin", "-o", gerb + "/", pcb])
    run([CLI, "pcb", "export", "drill", "--format", "excellon", "--drill-origin", "plot", "--excellon-units", "mm",
         "--excellon-separate-th", "-o", gerb + "/", pcb])
    check_drill_alignment(gerb)
    with zipfile.ZipFile(os.path.join(out, NAME + "-gerbers.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(os.listdir(gerb)):
            z.write(os.path.join(gerb, f), f)
    pos = os.path.join(out, "pos.csv")
    run([CLI, "pcb", "export", "pos", "--side", "front", "--format", "csv", "--units", "mm", "--exclude-dnp",
         "--use-drill-file-origin", "-o", pos, pcb])
    rows = list(csv.DictReader(open(pos)))
    rotfix = {c["ref"]: c.get("jlc_rot", 0) for c in design["components"]}
    # KiCad puts a through-hole connector's origin on pin 1; JLCPCB places by the body centre. Use the centre of the
    # pads for every connector (rotations are not corrected: check them in JLCPCB's placement preview, DESIGN.md)
    shift = {}
    for fp in pcbnew.LoadBoard(pcb).GetFootprints():
        if fp.GetReference().startswith("J") and len(fp.Pads()) > 1:
            xs = [pcbnew.ToMM(q.GetPosition().x) for q in fp.Pads()]
            ys = [pcbnew.ToMM(q.GetPosition().y) for q in fp.Pads()]
            o = fp.GetPosition()
            dx, dy = (min(xs) + max(xs)) / 2 - pcbnew.ToMM(o.x), (min(ys) + max(ys)) / 2 - pcbnew.ToMM(o.y)
            if abs(dx) > 0.05 or abs(dy) > 0.05:
                shift[fp.GetReference()] = (dx, -dy)          # the placement file's y axis points up
    with open(os.path.join(out, NAME + "-cpl.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for r in rows:
            rot = (float(r["Rot"]) + rotfix.get(r["Ref"], 0)) % 360
            dx, dy = shift.get(r["Ref"], (0.0, 0.0))
            w.writerow([r["Ref"], "%.3fmm" % (float(r["PosX"]) + dx), "%.3fmm" % (float(r["PosY"]) + dy), "Top",
                        "%g" % rot])
    os.remove(pos)
    groups = {}
    for c in design["components"]:
        if not c.get("jlcpcb") or c.get("dnp"):
            continue
        key = (c["lcsc"], c["footprint"].split(":")[1])
        val = c["value"].split(" (")[0]
        g = groups.setdefault(key, {"vals": set(), "refs": []})
        g["vals"].add(val)
        g["refs"].append(c["ref"])

    def refkey(r):
        stem = r.rstrip("0123456789")
        return (stem, int(r[len(stem):] or 0))
    with open(os.path.join(out, NAME + "-bom.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for (lcsc, foot), g in sorted(groups.items(), key=lambda kv: refkey(sorted(kv[1]["refs"], key=refkey)[0])):
            w.writerow([min(g["vals"], key=len), ",".join(sorted(g["refs"], key=refkey)), foot, lcsc])
    # the order file and DESIGN.md's part table must name the same ICs and modules (a wrong modem number once slipped
    # into the BOM while the documents had the right one)
    text = open(os.path.join(HERE, "DESIGN.md")).read()
    missing = ["%s %s" % (c["ref"], c["lcsc"]) for c in design["components"]
               if c["ref"].startswith("U") and c.get("jlcpcb") and c["lcsc"] not in text]
    if missing:
        raise SystemExit("BOM LCSC numbers not in DESIGN.md's part table: " + ", ".join(missing))


def pictures():
    pcb = os.path.join(HERE, NAME + ".kicad_pcb")
    pics = os.path.join(HERE, "pictures")
    os.makedirs(pics, exist_ok=True)
    for side in ("top", "bottom"):
        run([CLI, "pcb", "render", "--side", side, "--quality", "basic", "--width", "1600", "--height", "1100",
             "--background", "opaque", "-o", os.path.join(pics, "board-%s.png" % side), pcb])
    run([CLI, "pcb", "export", "pdf", "--layers", "F.Fab,F.SilkS,Edge.Cuts", "--mode-single", "--black-and-white",
         "-o", os.path.join(HERE, NAME + "-assembly.pdf"), pcb])
    run([CLI, "sch", "export", "pdf", "-o", os.path.join(HERE, NAME + "-schematic.pdf"),
         os.path.join(HERE, NAME + ".kicad_sch")])


def main():
    args = sys.argv[1:]
    design = json.load(open(os.path.join(HERE, "design.json")))
    syms = custom_symbols(design)
    libs = kigen.SymbolLibs(os.path.join(SHARED, "symbols"), custom=syms)
    footprints.write_all(os.path.join(HERE, LIB + ".pretty"), SHARED)
    lib_tables(design["components"])
    write_rules(design)
    with open(os.path.join(HERE, NAME + ".kicad_pro"), "w") as f:
        json.dump({"board": {"design_settings": {"rules": {"min_resolved_spokes": 1},
                                                 "rule_severities": {"silk_edge_clearance": "ignore",
                                                                     "silk_overlap": "ignore",
                                                                     "lib_footprint_mismatch": "ignore",
                                                                     "lib_footprint_issues": "ignore"}}},
                   "erc": {"rule_severities": {"lib_symbol_issues": "ignore", "lib_symbol_mismatch": "ignore"}},
                   "meta": {"filename": NAME + ".kicad_pro", "version": 3}}, f, indent=2)
    sym_paths, sheet_uuids = schematic(design, libs)
    sch = os.path.join(HERE, NAME + ".kicad_sch")
    netfile = os.path.join(HERE, NAME + ".net")
    rc, out = run([CLI, "sch", "export", "netlist", "-o", netfile, sch])
    if rc:
        print(out)
        raise SystemExit("netlist export failed")
    for n in kigen.find_all(kigen.find(kigen.parse(open(netfile).read())[0], "nets"), "net"):
        nm_ = kigen.find(n, "name")[1]
        if nm_.startswith("unconnected-"):
            for node in kigen.find_all(n, "node"):
                NC_NETS[(kigen.find(node, "ref")[1], kigen.find(node, "pin")[1])] = nm_
    os.remove(netfile)
    if "--sch-only" in args:
        rc_erc, out = run([CLI, "sch", "erc", "--exit-code-violations", "-o", os.path.join(HERE, "erc.rpt"), sch])
        print("ERC:", out.strip().splitlines()[0] if out.strip() else "", "(exit %d)" % rc_erc)
        return rc_erc
    b = board(design, sym_paths, sheet_uuids)
    r = None
    if "--no-route" not in args:
        print("routing ...")
        if "--own-router" not in args:
            freeroute(b, design)
            widen_thin_tracks(b, design)
            trim_dangling_stubs(b)
            before = {t.m_Uuid.AsString() for t in b.GetTracks()}
            r = route.Router(b, pitch=0.2, clearance=0.25, edge_clear=0.55)
            route.stitch(r, "GND", spacing=design["route"].get("stitch", 4.0), margin=1.5)
            prune_stitch_vias(b, before)
            r.failed = []
        else:
            r = do_route(b, design)
            zones(b, design, layers=("In1.Cu", "In2.Cu"), fill=False)
    silk_labels(b, design)
    zones(b, design, layers=("F.Cu", "B.Cu"), fill=False)
    route.fill_zones(b)
    b.Save(os.path.join(HERE, NAME + ".kicad_pcb"))
    if r is not None and r.failed:
        print("ROUTING FAILED (%d): %s" % (len(r.failed), r.failed[:30]))
    checks_ok = True
    if "--no-route" not in args:
        bad_w, bad_v = check_power_widths(b, design), check_via_in_pad(b, design)
        checks_ok = not bad_w and not bad_v
    rc_erc, out = run([CLI, "sch", "erc", "--exit-code-violations", "-o", os.path.join(HERE, "erc.rpt"), sch])
    print("ERC:", out.strip().splitlines()[0] if out.strip() else "", "(exit %d)" % rc_erc)
    rc_drc, out = run([CLI, "pcb", "drc", "--schematic-parity", "--refill-zones", "--severity-error",
                       "--exit-code-violations", "-o", os.path.join(HERE, "drc.rpt"),
                       os.path.join(HERE, NAME + ".kicad_pcb")])
    print("DRC errors:", " | ".join(out.strip().splitlines()[:3]), "(exit %d)" % rc_drc)
    _, outw = run([CLI, "pcb", "drc", "--schematic-parity", "--severity-warning", "-o",
                   os.path.join(HERE, "drc-warnings.rpt"), os.path.join(HERE, NAME + ".kicad_pcb")])
    print("DRC warnings:", " | ".join(outw.strip().splitlines()[:1]))
    if "--skip-exports" not in args:
        exports(design)
        pictures()
    return 0 if (rc_erc == 0 and rc_drc == 0 and checks_ok) else 1


if __name__ == "__main__":
    sys.exit(main())
