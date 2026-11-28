"""Small helpers to write a KiCad schematic from a netlist, and to build a KiCad board with pcbnew.

Runs under the Python that ships inside KiCad (3.9 on macOS), so keep it 3.9-compatible.

The schematic style is "label-based": every symbol sits on a grid, and each pin gets a short wire and a net label. It
is plain to read, and KiCad's ERC and netlist export treat the labels as real connections. The board is built with
KiCad's own pcbnew API, with every footprint linked to its schematic symbol so DRC's schematic-parity check can
compare the two.
"""
import math
import os
import uuid as uuidlib

# ----------------------------------------------------------------------------------------------------------------
# S-expressions
# ----------------------------------------------------------------------------------------------------------------


class Q(str):
    """A quoted string in an S-expression (an unquoted atom is a plain str)."""


def parse(text):
    """Parse KiCad's S-expression text into nested lists of str / Q."""
    pos, n = 0, len(text)
    stack = [[]]
    while pos < n:
        c = text[pos]
        if c in " \t\r\n":
            pos += 1
        elif c == "(":
            stack.append([])
            pos += 1
        elif c == ")":
            done = stack.pop()
            stack[-1].append(done)
            pos += 1
        elif c == '"':
            pos += 1
            out = []
            while text[pos] != '"':
                if text[pos] == "\\":
                    nxt = text[pos + 1]
                    out.append({"n": "\n", "t": "\t", '"': '"', "\\": "\\"}.get(nxt, nxt))
                    pos += 2
                else:
                    out.append(text[pos])
                    pos += 1
            stack[-1].append(Q("".join(out)))
            pos += 1
        else:
            start = pos
            while pos < n and text[pos] not in " \t\r\n()":
                pos += 1
            stack[-1].append(text[start:pos])
    return stack[0]


def _atom(a):
    if isinstance(a, Q):
        return '"' + a.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    if isinstance(a, float):
        s = ("%.4f" % a).rstrip("0").rstrip(".")
        return "0" if s in ("-0", "") else s
    return str(a)


def dump(node, indent=0):
    """Serialise nested lists back to KiCad-style text."""
    if not isinstance(node, list):
        return _atom(node)
    simple = all(not isinstance(x, list) for x in node)
    if simple:
        return "(" + " ".join(_atom(x) for x in node) + ")"
    tab = "\t" * (indent + 1)
    parts = []
    head = []
    for x in node:
        if isinstance(x, list):
            break
        head.append(_atom(x))
    rest = node[len(head):]
    s = "(" + " ".join(head)
    for x in rest:
        s += "\n" + tab + dump(x, indent + 1)
    return s + "\n" + "\t" * indent + ")"


def find(node, key):
    """First child list whose head is key."""
    for x in node:
        if isinstance(x, list) and x and x[0] == key:
            return x
    return None


def find_all(node, key):
    return [x for x in node if isinstance(x, list) and x and x[0] == key]


def new_uuid():
    return Q(str(uuidlib.uuid4()))


def stable_uuid(*names):
    """A UUID that stays the same between runs, so regenerated files diff cleanly."""
    return Q(str(uuidlib.uuid5(uuidlib.NAMESPACE_URL, "prosefire-beacon-full/" + "/".join(names))))


# ----------------------------------------------------------------------------------------------------------------
# Symbol libraries
# ----------------------------------------------------------------------------------------------------------------


class SymbolLibs:
    def __init__(self, symbol_dir, custom=None):
        self.dir = symbol_dir
        self.cache = {}
        for lib_id, sym in (custom or {}).items():   # project symbols made with make_symbol()
            lib, name = lib_id.split(":", 1)
            self.cache.setdefault(lib, {})[name] = sym

    def _lib(self, lib):
        if lib not in self.cache:
            path = os.path.join(self.dir, lib + ".kicad_sym")
            with open(path) as f:
                tree = parse(f.read())[0]
            self.cache[lib] = {x[1]: x for x in find_all(tree, "symbol")}
        return self.cache[lib]

    def flattened(self, lib_id):
        """The symbol definition for 'Lib:Name', with any 'extends' resolved, named for embedding."""
        lib, name = lib_id.split(":", 1)
        syms = self._lib(lib)
        if name not in syms:
            raise KeyError("symbol %s not found in %s" % (name, lib))
        sym = syms[name]
        ext = find(sym, "extends")
        if ext is None:
            out = _deepcopy(sym)
        else:
            base = self.flattened(lib + ":" + ext[1])
            base_name = ext[1]
            out = [x for x in _deepcopy(base) if not (isinstance(x, list) and x and x[0] == "property")]
            # derived properties replace the base ones
            props = [_deepcopy(p) for p in find_all(sym, "property")]
            idx = 2
            for p in props:
                out.insert(idx, p)
                idx += 1
            for x in out:
                if isinstance(x, list) and x and x[0] == "symbol" and isinstance(x[1], str):
                    x[1] = Q(x[1].replace(base_name.split(":")[-1] + "_", name + "_", 1))
        out[1] = Q(lib_id)
        # an exposed pad's "unspecified" pin type makes ERC warn when it joins GND; treat it as passive (the
        # project's ERC settings ignore the resulting library-mismatch note)
        for sub in find_all(out, "symbol"):
            for p in find_all(sub, "pin"):
                if p[1] == "unspecified":
                    p[1] = "passive"
        return out

    def pins(self, lib_id):
        """{number: (x, y, angle, length, type)} in library coordinates (y up), for unit 1 / body style 1."""
        sym = self.flattened(lib_id)
        pins = {}
        for sub in find_all(sym, "symbol"):
            parts = str(sub[1]).rsplit("_", 2)
            unit = int(parts[-2]) if len(parts) >= 3 and parts[-2].isdigit() else 0
            style = int(parts[-1]) if parts[-1].isdigit() else 1
            if unit not in (0, 1) or style not in (0, 1):
                continue
            for p in find_all(sub, "pin"):
                at = find(p, "at")
                num = find(p, "number")[1]
                length = float(find(p, "length")[1])
                pins[str(num)] = (float(at[1]), float(at[2]), float(at[3]) if len(at) > 3 else 0.0, length, p[1])
        return pins


def _deepcopy(x):
    if isinstance(x, list):
        return [_deepcopy(y) for y in x]
    return x


# ----------------------------------------------------------------------------------------------------------------
# Custom symbols (parts KiCad's library doesn't have: drawn from the maker's pin list)
# ----------------------------------------------------------------------------------------------------------------


def make_symbol(lib, name, left, right, ref="U", value=None, footprint="", top=(), bottom=(), descr=""):
    """A plain rectangle symbol. left/right/top/bottom: lists of (number, name, type) from top to bottom (or left to
    right), with None for a gap. Pin types: passive, input, output, bidirectional, power_in, power_out, open_collector,
    no_connect. Returns the symbol in library form, named 'lib:name'."""
    P = 2.54
    n = max(len(left), len(right), 1)
    longest = max([len(p[1]) for p in list(left) + list(right) if p] + [4])
    half_w = max(5.08, round((longest * 1.27 * 0.75 + 2.54) / P) * P)
    tb = max(len(top), len(bottom))
    half_w = max(half_w, (tb + 1) * P / 2)
    half_w = round(half_w / P) * P
    top_y = round((n - 1) * P / 2 / P) * P + P
    bot_y = top_y - (n + 1) * P
    pins = []

    def pin(num, nm, typ, x, y, ang):
        pins.append(["pin", typ, "line", ["at", x, y, ang], ["length", P],
                     ["name", Q(nm), ["effects", ["font", ["size", 1.27, 1.27]]]],
                     ["number", Q(num), ["effects", ["font", ["size", 1.27, 1.27]]]]])
    for k, p in enumerate(left):
        if p:
            pin(p[0], p[1], p[2], -half_w - P, top_y - P - k * P, 0)
    for k, p in enumerate(right):
        if p:
            pin(p[0], p[1], p[2], half_w + P, top_y - P - k * P, 180)
    for k, p in enumerate(top):
        if p:
            pin(p[0], p[1], p[2], -((len(top) - 1) * P) / 2 + k * P, top_y + P, 270)
    for k, p in enumerate(bottom):
        if p:
            pin(p[0], p[1], p[2], -((len(bottom) - 1) * P) / 2 + k * P, bot_y - P, 90)
    eff = ["effects", ["font", ["size", 1.27, 1.27]]]
    effh = ["effects", ["font", ["size", 1.27, 1.27]], ["hide", "yes"]]
    sym = ["symbol", Q(lib + ":" + name), ["pin_names", ["offset", 1.016]], ["exclude_from_sim", "no"],
           ["in_bom", "yes"], ["on_board", "yes"],
           ["property", Q("Reference"), Q(ref), ["at", 0, top_y + 2.54 + (P if top else 0), 0], eff],
           ["property", Q("Value"), Q(value or name), ["at", 0, bot_y - 2.54 - (P if bottom else 0), 0], eff],
           ["property", Q("Footprint"), Q(footprint), ["at", 0, 0, 0], effh],
           ["property", Q("Datasheet"), Q(""), ["at", 0, 0, 0], effh],
           ["property", Q("Description"), Q(descr), ["at", 0, 0, 0], effh],
           ["symbol", Q(name + "_0_1"), ["rectangle", ["start", -half_w, top_y], ["end", half_w, bot_y],
                                         ["stroke", ["width", 0.254], ["type", "default"]], ["fill", ["type", "background"]]]],
           ["symbol", Q(name + "_1_1")] + pins]
    return sym


# ----------------------------------------------------------------------------------------------------------------
# Schematic writer (hierarchical: a root sheet with one child sheet per block, joined by global labels)
# ----------------------------------------------------------------------------------------------------------------

GRID = 1.27


def snap(v):
    return round(round(v / GRID) * GRID, 4)


def _effects(size=1.27, hide=False, justify=None):
    e = ["effects", ["font", ["size", size, size]]]
    if justify:
        e.append(["justify"] + justify.split())
    if hide:
        e.append(["hide", "yes"])
    return e


def _prop(name, value, x, y, angle=0, hide=False, justify=None):
    return ["property", Q(name), Q(value), ["at", x, y, angle], _effects(hide=hide, justify=justify)]


PAPER = {"A4": (297, 210), "A3": (420, 297), "A2": (594, 420), "A1": (841, 594), "A0": (1189, 841)}


def _symbol_box(pins):
    xs = [p[0] for p in pins.values()] + [0]
    ys = [-p[1] for p in pins.values()] + [0]
    return min(xs), min(ys), max(xs), max(ys)


def write_hierarchy(folder, project, title, sheets, components, libs, notes=(), company="ProseFire (placeholder name)",
                    comment=""):
    """sheets: list of (key, title). components: dicts with ref, value, symbol, footprint, fields, pins {num: net},
    sheet (key), in_bom, on_board. Every connected pin gets a short wire and a GLOBAL label, so nets join across sheets
    by name. Writes <project>.kicad_sch (root) and <project>-<key>.kicad_sch for each sheet.
    Returns ({ref: (sheet_uuid, symbol_uuid)}, {key: sheet_uuid})."""
    root = stable_uuid(project, "root")
    sheet_uuids = {k: stable_uuid(project, "sheet", k) for k, _ in sheets}
    out = {}
    tb = ["title_block", ["title", Q(title)], ["company", Q(company)]]
    if comment:
        tb.append(["comment", 1, Q(comment)])
    # ---- children
    for page, (key, stitle) in enumerate(sheets, start=2):
        comps = [c for c in components if c["sheet"] == key]
        used = {}
        for c in comps:
            used.setdefault(c["symbol"], libs.flattened(c["symbol"]))
        paper = "A3"
        body = ["kicad_sch", ["version", "20231120"], ["generator", Q("prosefire_kigen")], ["generator_version", Q("8.0")],
                ["uuid", stable_uuid(project, "child", key)], ["paper", Q(paper)],
                ["title_block", ["title", Q(stitle)], ["company", Q(company)]] + ([["comment", 1, Q(comment)]] if comment else []),
                ["lib_symbols"] + list(used.values())]
        # flow layout: rows of symbols, each cell sized to the symbol plus room for labels
        pw, ph = PAPER[paper]
        x, y, row_h = 20.0, 30.0, 0.0
        boxes = []
        for c in comps:
            pins = libs.pins(c["symbol"])
            x0, y0, x1, y1 = _symbol_box(pins)
            lab = max([len(n) for n in c["pins"].values()] + [4]) * 1.0 + 6
            cw = (x1 - x0) + 2 * lab + 6
            chh = (y1 - y0) + 16
            if x + cw > pw - 15 and x > 20.0:
                x, y, row_h = 20.0, y + row_h, 0.0
            boxes.append((c, snap(x + lab - x0 + 2), snap(y + 9 - y0)))
            x += cw
            row_h = max(row_h, chh)
        if y + row_h > ph - 15:
            body[5] = ["paper", Q("A2" if y + row_h < 400 else "A1")]
        for c, X, Y in boxes:
            su = stable_uuid(project, "sym", c["ref"])
            out[c["ref"]] = (str(sheet_uuids[key]), str(su))
            pins = libs.pins(c["symbol"])
            top = min([-p[1] for p in pins.values()] + [-2.54])
            props = [
                _prop("Reference", c["ref"], X + 2.54, snap(Y + top - 3.81), justify="left"),
                _prop("Value", c["value"], X + 2.54, snap(Y + top - 1.27), justify="left"),
                _prop("Footprint", c.get("footprint", ""), X, Y, hide=True),
                _prop("Datasheet", c.get("datasheet", "~"), X, Y, hide=True),
            ]
            for k, v in c.get("fields", {}).items():
                props.append(_prop(k, v, X, Y, hide=True))
            inst = ["symbol", ["lib_id", Q(c["symbol"])], ["at", X, Y, 0], ["unit", 1],
                    ["exclude_from_sim", "no"], ["in_bom", "yes" if c.get("in_bom", True) else "no"],
                    ["on_board", "yes" if c.get("on_board", True) else "no"], ["dnp", "yes" if c.get("dnp") else "no"],
                    ["uuid", su]] + props
            for num in pins:
                inst.append(["pin", Q(num), ["uuid", stable_uuid(project, "pin", c["ref"], num)]])
            inst.append(["instances", ["project", Q(project), ["path", Q("/%s/%s" % (root, sheet_uuids[key])),
                                                               ["reference", Q(c["ref"])], ["unit", 1]]]])
            body.append(inst)
            for num, (px, py, ang, length, ptype) in pins.items():
                sx, sy = snap(X + px), snap(Y - py)
                net = c["pins"].get(num)
                if net is None:
                    body.append(["no_connect", ["at", sx, sy], ["uuid", stable_uuid(project, "nc", c["ref"], num)]])
                    continue
                o = (ang + 180) % 360
                dx, dy = round(math.cos(math.radians(o))), -round(math.sin(math.radians(o)))
                ex, ey = snap(sx + dx * 2.54), snap(sy + dy * 2.54)
                body.append(["wire", ["pts", ["xy", sx, sy], ["xy", ex, ey]], ["stroke", ["width", 0], ["type", "default"]],
                             ["uuid", stable_uuid(project, "w", c["ref"], num)]])
                if dx > 0:
                    la, just = 0, "left"
                elif dx < 0:
                    la, just = 180, "right"
                elif dy < 0:
                    la, just = 90, "left"
                else:
                    la, just = 270, "right"
                body.append(["global_label", Q(net), ["shape", "passive"], ["at", ex, ey, la], ["fields_autoplaced", "yes"],
                             _effects(justify=just), ["uuid", stable_uuid(project, "l", c["ref"], num)],
                             ["property", Q("Intersheetrefs"), Q("${INTERSHEET_REFS}"), ["at", ex, ey, 0],
                              _effects(hide=True, justify=just)]])
        snotes = [n for (k, n) in notes if k == key]
        for k, t in enumerate(snotes):
            body.append(["text", Q(t), ["exclude_from_sim", "no"], ["at", 20.0, snap(14.0 + k * 3.81), 0],
                         _effects(size=1.524, justify="left bottom"), ["uuid", stable_uuid(project, "note", key, str(k))]])
        with open(os.path.join(folder, "%s-%s.kicad_sch" % (project, key)), "w") as f:
            f.write(dump(body) + "\n")
    # ---- root: one sheet symbol per block
    body = ["kicad_sch", ["version", "20231120"], ["generator", Q("prosefire_kigen")], ["generator_version", Q("8.0")],
            ["uuid", root], ["paper", Q("A3")], tb, ["lib_symbols"]]
    for i, (key, stitle) in enumerate(sheets):
        col, row = i % 4, i // 4
        X, Y = 30.48 + col * 95.25, 60.96 + row * 63.5
        body.append(["sheet", ["at", X, Y], ["size", 76.2, 38.1], ["exclude_from_sim", "no"], ["in_bom", "yes"],
                     ["on_board", "yes"], ["dnp", "no"], ["stroke", ["width", 0], ["type", "solid"]],
                     ["fill", ["color", 0, 0, 0, 0]], ["uuid", sheet_uuids[key]],
                     ["property", Q("Sheetname"), Q(stitle), ["at", X, snap(Y - 0.7), 0], _effects(size=1.524, justify="left bottom")],
                     ["property", Q("Sheetfile"), Q("%s-%s.kicad_sch" % (project, key)), ["at", X, snap(Y + 38.1 + 0.7), 0],
                      _effects(size=1.524, justify="left top")],
                     ["instances", ["project", Q(project), ["path", Q("/%s" % root), ["page", Q(str(i + 2))]]]]])
    for k, t in enumerate([n for (kk, n) in notes if kk is None]):
        body.append(["text", Q(t), ["exclude_from_sim", "no"], ["at", 25.4, snap(20.0 + k * 3.81), 0],
                     _effects(size=1.524, justify="left bottom"), ["uuid", stable_uuid(project, "note", "root", str(k))]])
    body.append(["sheet_instances", ["path", Q("/"), ["page", Q("1")]]])
    with open(os.path.join(folder, project + ".kicad_sch"), "w") as f:
        f.write(dump(body) + "\n")
    return out, {k: str(v) for k, v in sheet_uuids.items()}


# ----------------------------------------------------------------------------------------------------------------
# Board helpers (pcbnew)
# ----------------------------------------------------------------------------------------------------------------


def mm(v):
    import pcbnew
    return pcbnew.FromMM(v)


def pt(x, y):
    import pcbnew
    return pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
