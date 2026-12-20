"""Generate kicad_v3/desk_display_v3.kicad_pcb: 4-layer board, parts on the back, routed.

Run with KiCad's bundled python:
    "C:/Program Files/KiCad/10.0/bin/python.exe" gen_pcb.py [--no-route]

Frames (see design.py):
  device (x, y): seen from the front, y up, origin = screen centre
  back view (bx, by) = (-x, y): seen from the back, where the parts are
  KiCad canvas (kx, ky) = (OX + x, OY - y), viewed from the top = F.Cu = the side facing the panel
Stackup: F.Cu signals / In1 GND / In2 +3V3 / B.Cu parts + signals.
"""
import math
import os
import sys
import time

import numpy as np
import pcbnew

import design as D
from router import B, F, Grid, astar, to_segments
from sexpr import find, find1, parse

FP_ROOT = "C:/Program Files/KiCad/10.0/share/kicad/footprints"
HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(HERE, "..", "kicad_v3")
NETLIST = os.path.join(OUTDIR, "desk_display_v3.net")
OUT = os.path.join(OUTDIR, "desk_display_v3.kicad_pcb")
OX, OY = 150.0, 100.0

SIG_W, SIG_CLR = 0.2, 0.15
PWR_CLR = 0.2
FAN_W = 0.3
VIA_D, VIA_DRILL = 0.5, 0.25
HOLE2HOLE = 0.25
EDGE_CLR = 0.3
PLANE_NETS = {"GND": "In1", "+3V3": "In2"}
WIDE = {"+5V": 0.4, "VBUS": 0.25, "SW": 0.3}
WIDE_CLR = {"+5V": 0.15, "VBUS": 0.15, "SW": 0.15}


def K(x, y):
    """device frame -> KiCad canvas mm"""
    return OX + x, OY - y


def V(kx, ky):
    return pcbnew.VECTOR2I(pcbnew.FromMM(kx), pcbnew.FromMM(ky))


def mmv(v):
    return pcbnew.ToMM(v.x), pcbnew.ToMM(v.y)


# ---------------------------------------------------------------- board outline (device frame)
def outline_poly():
    X0, X1, Y0, Y1 = D.PCB_X0, D.PCB_X1, D.PCB_Y0, D.PCB_Y1
    lb = D.BOSSES[0][0]                              # left boss x (-29)
    rx = D.BOSSES[2][0] - D.BOSS_CLEAR               # right notch start (33.9)
    ny = D.BOSSES[0][1] - D.BOSS_CLEAR               # 19.4
    a, b = lb - D.BOSS_CLEAR, lb + D.BOSS_CLEAR
    return [(X0, Y0), (a, Y0), (a, -ny), (b, -ny), (b, Y0), (rx, Y0), (rx, -ny), (X1, -ny),
            (X1, ny), (rx, ny), (rx, Y1), (b, Y1), (b, ny), (a, ny), (a, Y1), (X0, Y1)]


def island_rects():
    """SHT31 island: (island_rect, [slot rects]) in device frame."""
    cx = D.SHT_X
    x0, x1 = cx - 4.8, cx + 4.8                      # island 9.6 wide
    top = -17.6
    slots = [(x0 - 1.0, -23.4, x0, top),             # side slots (1.6 mm necks to the edge)
             (x1, -23.4, x1 + 1.0, top),
             (x0 + 2.5, top, x1 - 2.5, top + 1.0)]   # top slot, 2.5 mm necks at the corners
    return (x0, D.PCB_Y0, x1, top), slots


# ---------------------------------------------------------------- footprints
def place_fp(board, ref, c, padnet):
    lib, name = c["fp"].split(":")
    bx, by, rot = c["pos"]
    proto = pcbnew.FootprintLoad(f"{FP_ROOT}/{lib}.pretty", name)
    if proto is None:
        raise SystemExit(f"footprint not found: {c['fp']}")
    pads = list(proto.Pads())
    p0 = mmv(pads[0].GetPosition())
    i1 = max(range(len(pads)), key=lambda i: (mmv(pads[i].GetPosition())[0] - p0[0]) ** 2
             + (mmv(pads[i].GetPosition())[1] - p0[1]) ** 2)
    th = math.radians(rot)
    want = []
    for i in (0, i1):
        lx, ly = mmv(pads[i].GetPosition())
        want.append((bx + lx * math.cos(th) + ly * math.sin(th), by + lx * math.sin(th) - ly * math.cos(th)))
    kx, ky = K(-bx, by)
    for cand in (rot, -rot, 180 - rot, 180 + rot):
        fp = pcbnew.FootprintLoad(f"{FP_ROOT}/{lib}.pretty", name)
        fp.SetPosition(V(kx, ky))
        fp.SetOrientationDegrees(cand)
        board.Add(fp)                               # Flip() needs the board
        fp.Flip(V(kx, ky), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fpads = list(fp.Pads())
        got = []
        for i in (0, i1):
            px, py = mmv(fpads[i].GetPosition())
            got.append((-(px - OX), OY - py))      # canvas -> back view
        if all(abs(a[0] - b[0]) < 0.01 and abs(a[1] - b[1]) < 0.01 for a, b in zip(got, want)):
            break
        board.Remove(fp)
    else:
        raise SystemExit(f"{ref}: could not reproduce the wanted orientation {want} got {got}")
    fp.SetReference(ref)
    fp.SetValue(c["value"])
    fp.SetFPIDAsString(c["fp"])
    f = pcbnew.PCB_FIELD(fp, pcbnew.FIELD_T_USER, "MPN")
    f.SetOrdinal(fp.GetNextFieldOrdinal())
    f.SetText(c.get("mpn", ""))
    f.SetVisible(False)
    f.SetLayer(pcbnew.B_Fab)
    fp.Add(f)
    for pad in fp.Pads():
        ni = padnet.get((ref, pad.GetNumber()))
        if ni:
            pad.SetNet(ni)
    return fp


def edge_poly(board, pts, layer=pcbnew.Edge_Cuts, width=0.1):
    for a, b in zip(pts, pts[1:] + pts[:1]):
        s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
        s.SetLayer(layer)
        s.SetWidth(pcbnew.FromMM(width))
        s.SetStart(V(*K(*a)))
        s.SetEnd(V(*K(*b)))
        board.Add(s)


def rect_pts(r):
    x0, y0, x1, y1 = r
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def poly_set(pts):
    ps = pcbnew.SHAPE_POLY_SET()
    ps.NewOutline()
    for p in pts:
        ps.Append(V(*K(*p)))
    return ps


def add_zone(board, layer, net, pts, holes=(), prio=0, name=""):
    """Zone over polygon pts minus the hole polygons (boolean, so holes may touch the edge)."""
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(net)
    z.SetZoneName(name)
    z.SetAssignedPriority(prio)
    z.SetLocalClearance(pcbnew.FromMM(0.25))
    z.SetMinThickness(pcbnew.FromMM(0.2))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL if layer in (pcbnew.In1_Cu, pcbnew.In2_Cu)
                       else pcbnew.ZONE_CONNECTION_FULL)
    z.SetThermalReliefGap(pcbnew.FromMM(0.3))
    z.SetThermalReliefSpokeWidth(pcbnew.FromMM(0.35))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    ps = poly_set(pts)
    for h in holes:
        ps.BooleanSubtract(poly_set(h))
    ol = z.Outline()
    ol.RemoveAllContours()
    ol.Append(ps)
    board.Add(z)
    return z


def silk_text(board, text, x, y, size=1.0, layer=pcbnew.B_SilkS):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetPosition(V(*K(x, y)))
    t.SetLayer(layer)
    t.SetMirrored(layer in (pcbnew.B_SilkS, pcbnew.B_Fab))
    t.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(size), pcbnew.FromMM(size)))
    t.SetTextThickness(pcbnew.FromMM(size * 0.15))
    board.Add(t)


def fab_circle(board, x, y, r, layer=pcbnew.B_Fab):
    s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_CIRCLE)
    s.SetLayer(layer)
    s.SetWidth(pcbnew.FromMM(0.12))
    s.SetCenter(V(*K(x, y)))
    s.SetEnd(V(*K(x + r, y)))
    board.Add(s)


# ---------------------------------------------------------------- build
def build(route=True, priority=()):
    t0 = time.time()
    board = pcbnew.BOARD()
    board.SetCopperLayerCount(4)
    ds = board.GetDesignSettings()
    ds.SetCopperLayerCount(4)
    ds.SetBoardThickness(pcbnew.FromMM(1.0))
    ds.m_CopperEdgeClearance = pcbnew.FromMM(EDGE_CLR)
    ds.m_MinThroughDrill = pcbnew.FromMM(0.2)

    netobj, padnet = {}, {}
    root = parse(open(NETLIST, encoding="utf8").read())
    for n in find(find1(root, "nets"), "net"):
        name = find1(n, "name")[1]
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        netobj[name.lstrip("/")] = ni
        for node in find(n, "node"):
            padnet[(find1(node, "ref")[1], find1(node, "pin")[1])] = ni

    fps = {}
    for ref, c in D.COMPONENTS.items():
        if c["fp"]:
            fps[ref] = place_fp(board, ref, c, padnet)

    outline = outline_poly()
    edge_poly(board, outline)
    island, slots = island_rects()
    for s in slots:
        edge_poly(board, rect_pts(s))

    # zones: In1 GND, In2 +3V3, GND pours on F/B; the SHT31 island is left out of all of them
    hole = rect_pts((island[0] - 1.2, island[1] - 1, island[2] + 1.2, island[3] + 1.2))
    add_zone(board, pcbnew.In1_Cu, netobj["GND"], outline, [hole], 0, "GND plane")
    add_zone(board, pcbnew.In2_Cu, netobj["+3V3"], outline, [hole], 0, "3V3 plane")
    add_zone(board, pcbnew.F_Cu, netobj["GND"], outline, [hole], 0, "GND pour F")
    add_zone(board, pcbnew.B_Cu, netobj["GND"], outline, [hole], 0, "GND pour B")

    # fab helpers: FPC tail area, cover posts; silk labels
    fx0, fh = D.PCB_X0 + 0.3, D.FPC_TAIL_HALF_H
    edge_poly(board, rect_pts((fx0, -fh, D.FPC_TAIL_X, fh)), pcbnew.B_Fab, 0.1)
    silk_text(board, "FPC TAIL - no parts", (fx0 + D.FPC_TAIL_X) / 2, -fh + 1.2, 0.8, pcbnew.B_Fab)
    for (px, py) in D.POSTS:
        fab_circle(board, px, py, D.POST_R)
    silk_text(board, "DESK DISPLAY v3", 22.0, -13.0, 1.0)
    silk_text(board, "RST", 16.9, 17.4, 0.8)
    silk_text(board, "BOOT", 24.9, 17.4, 0.8)

    tb = board.GetTitleBlock()
    tb.SetTitle("Desk Display - Main Board v3")
    tb.SetRevision("B")
    tb.SetComment(0, "Generated by hardware/gen/gen_pcb.py (placement + Python grid router)")
    tb.SetComment(1, "4 layers 1.0 mm: F.Cu sig / In1 GND / In2 +3V3 / B.Cu parts+sig")

    stats = {}
    if route:
        stats = route_board(board, fps, netobj, outline, island, slots, priority)

    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    board.Save(os.path.normpath(OUT))
    print("wrote", os.path.normpath(OUT), f"({time.time() - t0:.1f}s)")
    for k, v in stats.items():
        print(f"  {k}: {v}")
    return board, stats


# ---------------------------------------------------------------- routing
def route_board(board, fps, netobj, outline, island, slots, priority=()):
    poly = [K(*p) for p in outline]
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    grid = Grid(min(xs) - 1, min(ys) - 1, max(xs) + 1, max(ys) + 1, 0.05)
    g = grid.g
    xx, yy = np.meshgrid(grid.x0 + g * np.arange(grid.W), grid.y0 + g * np.arange(grid.H))

    inside = np.zeros_like(xx, bool)                 # even-odd point in polygon
    for (ax, ay), (bx_, by_) in zip(poly, poly[1:] + poly[:1]):
        if ay == by_:
            continue
        lo, hi = min(ay, by_), max(ay, by_)
        inside ^= (yy >= lo) & (yy < hi) & (xx < ax + (yy - ay) * (bx_ - ax) / (by_ - ay))
    for s in slots:
        (ax, ay), (bx_, by_) = K(s[0], s[3]), K(s[2], s[1])
        inside &= ~((xx >= ax) & (xx <= bx_) & (yy >= ay) & (yy <= by_))
    grid.inside = inside

    # island: no vias inside (the planes are cut out there)
    (ix0, iy0), (ix1, iy1) = K(island[0], island[3]), K(island[2], island[1])
    grid.no_via |= (xx >= ix0 - 1.3) & (xx <= ix1 + 1.3) & (yy >= iy0 - 1.3) & (yy <= iy1 + 1)

    # ESP32 module underside: no B.Cu tracks, no vias (except the module's own GND pad)
    bb = fps["U1"].GetCourtyard(pcbnew.B_CrtYd).BBox()
    mx0, my0, mx1, my1 = (pcbnew.ToMM(v) for v in (bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom()))
    under = (xx > mx0 + 2.0) & (xx < mx1 - 2.0) & (yy > my0 + 2.0) & (yy < my1 - 2.0)
    grid.no_track[B] |= under
    grid.no_via |= under

    nid = {name: i + 1 for i, name in enumerate(sorted(netobj))}

    pad_info = []        # (ref, pad, netname, layers, rect, is_pth)
    for ref, fp in fps.items():
        for pad in fp.Pads():
            nn = pad.GetNetname().lstrip("/")
            bbx = pad.GetBoundingBox()
            r = tuple(pcbnew.ToMM(v) for v in (bbx.GetLeft(), bbx.GetTop(), bbx.GetRight(), bbx.GetBottom()))
            attr = pad.GetAttribute()
            layers = [L for L, lid in ((F, pcbnew.F_Cu), (B, pcbnew.B_Cu)) if pad.IsOnLayer(lid)]
            if attr == pcbnew.PAD_ATTRIB_NPTH:
                for L in (F, B):
                    grid.mark_rect(grid.own[L], *r, -1)
                continue
            val = nid.get(nn, -1) if nn else -1          # unconnected pad: foreign to everything
            for L in layers:
                grid.mark_rect(grid.own[L], *r, val)
                grid.mark_rect(grid.core[L], *r, val, grow=-0.026)
            pad_info.append((ref, pad, nn, layers, r, attr == pcbnew.PAD_ATTRIB_PTH))

    def pad_cells(L, r, blk_L):
        ia, ib, ja, jb = grid.rect_cells(*r, grow=-0.026)     # centres inside the pad only
        sub = ~blk_L[ja:jb + 1, ia:ib + 1]
        js, is_ = np.nonzero(sub)
        return [(L, int(i) + ia, int(j) + ja) for j, i in zip(js, is_)]

    def add_track(L, a, b, w, netname):
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(V(*grid.xy(*a)))
        t.SetEnd(V(*grid.xy(*b)))
        t.SetWidth(pcbnew.FromMM(w))
        t.SetLayer(pcbnew.F_Cu if L == F else pcbnew.B_Cu)
        t.SetNet(netobj[netname])
        board.Add(t)
        grid.mark_seg(L, grid.xy(*a), grid.xy(*b), w / 2, nid[netname])
        ja, ia, m = grid.seg_mask(grid.xy(*a), grid.xy(*b), max(0.0, w / 2 - g))
        grid.core[L, ja:ja + m.shape[0], ia:ia + m.shape[1]][m] = nid[netname]

    holes = np.zeros((grid.H, grid.W), bool)          # drill centres so far
    for ref, fp in fps.items():
        for pad in fp.Pads():
            if pad.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                px, py = mmv(pad.GetPosition())
                d = max(pcbnew.ToMM(pad.GetDrillSize().x), pcbnew.ToMM(pad.GetDrillSize().y))
                ja, ia, m = grid.seg_mask((px, py), (px, py), d / 2 + VIA_DRILL / 2 + HOLE2HOLE)
                holes[ja:ja + m.shape[0], ia:ia + m.shape[1]] |= m
    orig_via_mask = grid.via_mask

    def via_mask(net, via_r, clr, edge_clr, blk_extra=None):
        return orig_via_mask(net, via_r, clr, edge_clr, holes)
    grid.via_mask = via_mask

    def add_via(c, netname):
        ja, ia, m = grid.seg_mask(grid.xy(*c), grid.xy(*c), VIA_DRILL + HOLE2HOLE)
        holes[ja:ja + m.shape[0], ia:ia + m.shape[1]] |= m
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(V(*grid.xy(*c)))
        v.SetViaType(pcbnew.VIATYPE_THROUGH)
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        v.SetDrill(pcbnew.FromMM(VIA_DRILL))
        v.SetWidth(pcbnew.FromMM(VIA_D))
        v.SetNet(netobj[netname])
        board.Add(v)
        for L in (F, B):
            grid.mark_circle(L, grid.xy(*c), VIA_D / 2, nid[netname])
            ja, ia, m = grid.seg_mask(grid.xy(*c), grid.xy(*c), VIA_D / 2 - g)
            grid.core[L, ja:ja + m.shape[0], ia:ia + m.shape[1]][m] = nid[netname]

    def commit(path, blk, w, netname):
        for s in to_segments(path, blk):
            if s[0] == "seg":
                add_track(s[1], s[2], s[3], w, netname)
            else:
                add_via(s[1], netname)

    stats = dict(fanout=0, fanout_fail=[], routed=0, failed=[])

    # ---- 1. plane fanout: every SMD pad on GND / +3V3 gets a via next to it (or joins fanout copper) ----
    pth_keys = {(p[0], p[1].GetNumber()) for p in pad_info if p[5]}
    fan = {n: np.zeros((grid.H, grid.W), bool) for n in PLANE_NETS}   # fanout tracks + vias per plane net
    isl = grid.no_via & ~under                                         # island area (+ margin)
    order = sorted([p for p in pad_info if p[2] in PLANE_NETS and not p[5] and (p[0], p[1].GetNumber()) not in pth_keys],
                   key=lambda p: (p[0] != "J3", p[0], p[1].GetNumber()))
    for ref, pad, nn, layers, r, th in order:
        net = nid[nn]
        cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
        c0x, c0y = grid.ix(cx), grid.iy(cy)
        on_island = bool(isl[c0y, c0x])
        maxd = int((14.0 if on_island else 2.6) / g)
        fw = 0.25 if on_island else FAN_W
        blk = grid.block_mask(net, fw / 2, SIG_CLR, EDGE_CLR)
        vok = grid.via_mask(net, VIA_D / 2, SIG_CLR, EDGE_CLR)
        win = np.ones((grid.H, grid.W), bool)
        win[max(0, c0y - maxd):c0y + maxd + 1, max(0, c0x - maxd):c0x + maxd + 1] = False
        local = [b_ | win for b_ in blk]
        L = layers[0]
        src = pad_cells(L, r, local[L])
        if not src:
            stats["fanout_fail"].append(f"{ref}.{pad.GetNumber()}")
            continue
        pr = set((i, j) for (_, i, j) in src)
        fm = fan[nn]

        def goal(Lg, i, j, _vok=vok, _fm=fm, _pr=pr, _L=L):
            if (i, j) in _pr:
                return False
            return (Lg == _L and _fm[j, i]) or (Lg == _L and _vok[j, i])

        path = astar(grid, local, None, src, goal, (c0x, c0x, c0y, c0y) if False else None,
                     max_expand=400000 if on_island else 150000)
        if path is None:
            stats["fanout_fail"].append(f"{ref}.{pad.GetNumber()}")
            continue
        end = (path[-1][1], path[-1][2])
        joined = bool(fm[end[1], end[0]])        # reached earlier fanout copper -> no new via
        if len(path) > 1:
            for s_ in to_segments(path, local):
                if s_[0] == "seg":
                    add_track(s_[1], s_[2], s_[3], fw, nn)
                    # "joinable" cells: well inside the copper, so a track ending there overlaps it
                    ja, ia, m = grid.seg_mask(grid.xy(*s_[2]), grid.xy(*s_[3]), max(0.0, fw / 2 - g))
                    fm[ja:ja + m.shape[0], ia:ia + m.shape[1]] |= m
        if not joined:
            add_via(end, nn)
            ja, ia, m = grid.seg_mask(grid.xy(*end), grid.xy(*end), VIA_D / 2 - g)
            fm[ja:ja + m.shape[0], ia:ia + m.shape[1]] |= m
            stats["plane_vias"] = stats.get("plane_vias", 0) + 1
        stats["fanout"] += 1
    print(f"  fanout done: {stats['fanout']} pads, failed {stats['fanout_fail']}", flush=True)

    # ---- 2. signal nets ----
    sig = {}
    for ref, pad, nn, layers, r, th in pad_info:
        if not nn or nn in PLANE_NETS or nn.startswith("unconnected"):
            continue
        sig.setdefault(nn, []).append((ref, pad, layers, r))

    def centre(t):
        return (t[3][0] + t[3][2]) / 2, (t[3][1] + t[3][3]) / 2

    def span(n):
        cs = [centre(t) for t in sig[n]]
        return max(c[0] for c in cs) - min(c[0] for c in cs) + max(c[1] for c in cs) - min(c[1] for c in cs)

    order = sorted(sig, key=lambda n: (n not in priority, n not in ("USB_DP", "USB_DN"), n in WIDE, span(n)))
    for nn in order:
        net = nid[nn]
        w = WIDE.get(nn, SIG_W)
        clr = WIDE_CLR.get(nn, SIG_CLR)
        terms = list(sig[nn])
        connected = [terms.pop(0)]
        while terms:
            terms.sort(key=lambda t: min(abs(centre(t)[0] - centre(c)[0]) + abs(centre(t)[1] - centre(c)[1])
                                         for c in connected))
            tgt = terms.pop(0)
            # pads stacked on an already connected pad (USB-C A4/B9 etc.) are connected already
            if any(max(tgt[3][0], c[3][0]) < min(tgt[3][2], c[3][2]) and max(tgt[3][1], c[3][1]) < min(tgt[3][3], c[3][3])
                   for c in connected):
                connected.append(tgt)
                continue
            blk = grid.block_mask(net, w / 2, clr, EDGE_CLR)
            vok = grid.via_mask(net, VIA_D / 2, clr, EDGE_CLR)
            tset = set()
            for L in tgt[2]:
                tset.update(pad_cells(L, tgt[3], blk[L]))
            src = []
            for L in (F, B):
                js, is_ = np.nonzero((grid.core[L] == net) & ~blk[L])
                src += [(L, int(i), int(j)) for j, i in zip(js, is_)]
            # sources = copper of the connected terminals and tracks; drop unconnected pads of the net
            conn_rects = [c[3] for c in connected]

            def is_unconnected_pad(L, i, j):
                x, y = grid.xy(i, j)
                for t in terms + [tgt]:
                    r = t[3]
                    if r[0] - 0.05 <= x <= r[2] + 0.05 and r[1] - 0.05 <= y <= r[3] + 0.05:
                        return True
                return False

            src = [s for s in src if s not in tset and not is_unconnected_pad(*s)]
            if not tset or not src:
                stats["failed"].append(f"{nn}:{tgt[0]}.{tgt[1].GetNumber()} (no access)")
                connected.append(tgt)
                continue
            ia, ib, ja, jb = grid.rect_cells(*tgt[3])
            path = astar(grid, blk, vok, src, lambda L, i, j: (L, i, j) in tset, (ia, ib, ja, jb))
            if path is None:
                stats["failed"].append(f"{nn}:{tgt[0]}.{tgt[1].GetNumber()}")
            else:
                commit(path, blk, w, nn)
                stats["routed"] += 1
            connected.append(tgt)
        print(f"  {nn:10s} done", flush=True)
    return stats


if __name__ == "__main__":
    if "--no-route" in sys.argv:
        build(route=False)
        raise SystemExit
    priority = []
    for attempt in range(1, 5):
        print(f"=== routing pass {attempt}, priority {priority}", flush=True)
        board, stats = build(True, tuple(priority))
        failed = sorted({f.split(":")[0] for f in stats["failed"]})
        if not failed and not stats["fanout_fail"]:
            break
        new = [n for n in failed if n not in priority]
        if not new:
            break
        priority = new + priority
