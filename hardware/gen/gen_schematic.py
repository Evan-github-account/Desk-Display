"""Generate desk_display.kicad_sch from design.py.

Connections are made with net labels placed on every pin end (no wires),
which keeps the generator simple and the schematic easy to read per block.
"""
import copy
import os
import uuid

from sexpr import Sym, dump, find, find1, parse
from design import COMPONENTS

KICAD_SYM = "C:/Program Files/KiCad/10.0/share/kicad/symbols"
OUT = os.path.join(os.path.dirname(__file__), "..", "kicad_v3", "desk_display_v3.kicad_sch")
PROJECT = "desk_display_v3"
ROOT_UUID = str(uuid.uuid5(uuid.NAMESPACE_URL, "desk-display-v3-root"))

_uid_n = 0


def uid():
    global _uid_n
    _uid_n += 1
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"desk-display-v3-{_uid_n}"))


_libs = {}


def lib_symbol(lib_id):
    """Return a flattened copy of a library symbol, named lib_id."""
    lib, name = lib_id.split(":")
    if lib not in _libs:
        root = parse(open(f"{KICAD_SYM}/{lib}.kicad_sym", encoding="utf8").read())
        _libs[lib] = {s[1]: s for s in find(root, "symbol")}
    syms = _libs[lib]
    s = copy.deepcopy(syms[name])
    ext = find1(s, "extends")
    if ext:
        base = copy.deepcopy(syms[ext[1]])
        props = find(s, "property")
        body = [x for x in base[2:] if not (isinstance(x, list) and x[0] == "property")]
        for child in body:
            if isinstance(child, list) and child[0] == "symbol":
                child[1] = child[1].replace(ext[1] + "_", name + "_", 1)
        s = [Sym("symbol"), name] + props + body
    s[1] = lib_id
    return s


def pins_of(sym):
    out = []
    for child in sym:
        if isinstance(child, list) and child[0] == "symbol":
            if child[1].endswith("_2"):  # alternate body style
                continue
            for p in find(child, "pin"):
                at = find1(p, "at")
                out.append((str(find1(p, "number")[1]), float(at[1]), float(at[2]), int(float(at[3]))))
    return out


def prop(name, value, x, y, hide=False, angle=0):
    eff = [Sym("effects"), [Sym("font"), [Sym("size"), 1.27, 1.27]]]
    if hide:
        eff.append([Sym("hide"), Sym("yes")])
    return [Sym("property"), name, value, [Sym("at"), x, y, angle], eff]


def r(v):
    return round(v, 2)


def main():
    lib_syms, items = {}, []
    for ref, c in COMPONENTS.items():
        sym = lib_symbol(c["sym"])
        lib_syms[c["sym"]] = sym
        X, Y = c["sch"]
        pins = pins_of(sym)
        ys = [p[2] for p in pins] or [0]
        top, bot = Y - max(ys), Y - min(ys)
        fp = c["fp"] or ""
        inst = [Sym("symbol"), [Sym("lib_id"), c["sym"]], [Sym("at"), X, Y, 0], [Sym("unit"), 1],
                [Sym("exclude_from_sim"), Sym("no")],
                [Sym("in_bom"), Sym("no" if ref.startswith("#") else "yes")],
                [Sym("on_board"), Sym("no" if c["fp"] is None else "yes")],
                [Sym("dnp"), Sym("no")], [Sym("uuid"), uid()],
                prop("Reference", ref, X + 2.54, r(top - 2.54), hide=ref.startswith("#")),
                prop("Value", c["value"], X + 2.54, r(bot + 2.54)),
                prop("Footprint", fp, X, Y, hide=True),
                prop("Datasheet", "", X, Y, hide=True),
                prop("MPN", c.get("mpn", ""), X, Y, hide=True)]
        seen = set()
        for num, px, py, _ in pins:
            if num not in seen:
                inst.append([Sym("pin"), num, [Sym("uuid"), uid()]])
                seen.add(num)
        inst.append([Sym("instances"), [Sym("project"), PROJECT,
                     [Sym("path"), "/" + ROOT_UUID, [Sym("reference"), ref], [Sym("unit"), 1]]]])
        items.append(inst)

        # labels / no-connects on pin ends
        done = set()
        for num, px, py, ang in pins:
            sx, sy = r(X + px), r(Y - py)
            if (sx, sy) in done:
                continue
            done.add((sx, sy))
            net = c["nets"].get(num)
            if net is None:
                items.append([Sym("no_connect"), [Sym("at"), sx, sy], [Sym("uuid"), uid()]])
                continue
            la = {0: 180, 180: 0, 90: 270, 270: 90}[ang]
            just = "left" if la in (0, 90) else "right"
            items.append([Sym("label"), net, [Sym("at"), sx, sy, la],
                          [Sym("effects"), [Sym("font"), [Sym("size"), 1.27, 1.27]], [Sym("justify"), Sym(just)]],
                          [Sym("uuid"), uid()]])

    notes = [
        ((25.4, 30.48), "USB-C 5V INPUT / PROTECTION"),
        ((101.6, 30.48), "5V -> 3V3 BUCK (TLV62569, 1.5 MHz)"),
        ((170.18, 30.48), "ESP32-S3-WROOM-1U + RESET/BOOT"),
        ((304.8, 30.48), "MI0283QT-11 2.8in PANEL FPC (FH12A-50S top contact)"),
        ((304.8, 35.56), "IM3..0 = 1110 -> 4-wire SPI interface II, VCI = VDDI = 3V3"),
        ((289.56, 228.6), "BACKLIGHT: 4 LEDs, 20 mA each from 5 V, low-side PWM"),
        ((243.84, 172.72), "RESISTIVE TOUCH (XPT2046)"),
        ((50.8, 134.62), "SHT31 TEMP/RH (on the slotted board island)"),
        ((139.7, 144.78), "QWIIC (external I2C sensor)"),
        ((200.66, 144.78), "AMBIENT LIGHT (window in back cover)"),
    ]
    for (x, y), t in notes:
        items.append([Sym("text"), t, [Sym("exclude_from_sim"), Sym("no")], [Sym("at"), x, y, 0],
                      [Sym("effects"), [Sym("font"), [Sym("size"), 2, 2], [Sym("bold"), Sym("yes")]],
                       [Sym("justify"), Sym("left")]], [Sym("uuid"), uid()]])

    doc = [Sym("kicad_sch"), [Sym("version"), 20231120], [Sym("generator"), "desk_display_gen"],
           [Sym("uuid"), ROOT_UUID], [Sym("paper"), "A3"],
           [Sym("title_block"), [Sym("title"), "Desk Display - Main Board"], [Sym("rev"), "B"],
            [Sym("comment"), 1, "v3: ESP32-S3-WROOM-1U + bare 2.8in ILI9341 panel (FPC) + XPT2046 + SHT31, USB-C"],
            [Sym("comment"), 2, "Generated by hardware/gen/gen_schematic.py - edit design.py, not this file"]],
           [Sym("lib_symbols")] + list(lib_syms.values())] + items + \
          [[Sym("sheet_instances"), [Sym("path"), "/", [Sym("page"), "1"]]]]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf8", newline="\n") as f:
        f.write(dump(doc) + "\n")
    print("wrote", os.path.normpath(OUT))


if __name__ == "__main__":
    main()
