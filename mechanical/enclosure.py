"""Desk Display enclosure v3 (CadQuery) -> STEP / STL.

    python enclosure.py            # writes step/*.step, stl/*.stl

Agreed form: thin, small, screen centred. Hardware basis (v3):
  * 2.8" ILI9341 BARE panel with resistive touch, FPC folded behind the main PCB
  * main PCB = glass size, all components on its BACK side
  * ESP32-S3-WROOM-1U + adhesive FPC antenna inside the case (no antenna overhang)
  * USB-C on the RIGHT side, touch only, fold-out U kickstand on the back, all 3D printed
  * back cover: 4x M2x6 corner screws into heat-set inserts in the front shell;
    posts on the cover press PCB -> foam -> panel against the front bezel

Frame: X right, Y up (front view), Z toward the viewer.
Origin: centre of the screen (= centre of the device front), front face of the PANEL at Z = 0.

Panel: Multi-Inno MI0283QT-11 (= Adafruit 1774), from its datasheet: outline 69.30 x 50.20 x 4.0,
LCD active area 57.60 x 43.20, 8.50 from the FPC edge and 3.20 from the opposite edge -> the panel
sits 2.65 mm towards the FPC side so that the active area is centred in the case.
Board geometry (outline, screws, posts, part positions) comes from hardware/gen/design.py.
"""
import math
import os

import sys

import cadquery as cq

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "hardware", "gen"))
import design as D  # noqa: E402  (board geometry, single source of truth)

# ---------------- panel (landscape) ----------------
PANEL_W, PANEL_H, PANEL_T = D.PANEL_W, D.PANEL_H, 4.0   # MI0283QT-11 incl. touch panel
PANEL_CX = D.PANEL_CX                         # panel centre x (active area centred at x = 0)
AA_W, AA_H = 57.6, 43.2                       # LCD active area
AA_DX, AA_DY = 0.0, 0.0                       # window position = case centre

# ---------------- stack (front -> back) ----------------
FRONT_T = 1.2          # bezel plate
FOAM_T = 0.5           # foam tape panel <-> PCB
PCB_T = 1.0
PARTS_H = 3.4          # tallest part on the PCB back (WROOM-1U 3.2, USB-C 3.2)
BACK_T = 2.8
WALL = 2.0
CLR = 0.3
CORNER_R = 4.0
FRONT_CHAMFER = 0.8
LIP = 1.4              # bezel overlaps the panel edge (outside the active area)

# ---------------- derived ----------------
CAV_W = 2 * D.CAV_HALF_W                      # symmetric about the active area -> screen centred
CAV_H = 2 * D.CAV_HALF_H
OUT_W, OUT_H = CAV_W + 2 * WALL, CAV_H + 2 * WALL

Z_FRONT = FRONT_T
Z_PANEL_BACK = -PANEL_T
Z_PCB_FRONT = Z_PANEL_BACK - FOAM_T
Z_PCB_BACK = Z_PCB_FRONT - PCB_T
Z_RIM = Z_PCB_BACK - PARTS_H                  # shell back rim = back cover inner face
Z_BACK = Z_RIM - BACK_T
DEPTH = Z_FRONT - Z_BACK

PCB_X0, PCB_X1, PCB_Y0, PCB_Y1 = D.PCB_X0, D.PCB_X1, D.PCB_Y0, D.PCB_Y1

# ---------------- features ----------------
def part_xy(ref):
    """device-frame position of a part (design.py stores back-view coordinates)"""
    bx, by, _ = D.COMPONENTS[ref]["pos"]
    return -bx, by


USB_Y = part_xy("J1")[1]                      # USB-C on the right wall
USB_Z = Z_PCB_BACK - 1.6                      # receptacle on the PCB back side
LIGHT_XY = part_xy("Q2")                      # ambient-light window in the back cover
PINHOLES = [part_xy("SW1"), part_xy("SW2"), part_xy("D1")]   # RESET, BOOT, status LED
SHT_X = D.SHT_X                               # SHT31 island: bottom-wall vents
QWIIC_X = part_xy("J2")[0]                    # Qwiic cable opening, bottom wall

# ---------------- kickstand ----------------
KS_W, KS_L, KS_T, KS_BAR = 56.0, 30.0, 1.8, 6.0
KS_RECESS = 2.0
HINGE_Y = -OUT_H / 2 + 16.0                   # hinge height; the stand folds UP from here
HINGE_Z = Z_BACK + KS_RECESS / 2
KNUCKLE_R = KS_RECESS / 2 + 0.7
PIN_D = 1.9                                   # 1.75 mm filament pin

# ---------------- screws: 4x M2x6 from the back into M2 heat-set inserts ----------------
BOSS_D = 5.0
INSERT_D, INSERT_L = 3.2, 3.0                 # M2 x 3 heat-set insert (OD 3.5 -> hole 3.2)
SCREW_D = 2.3                                 # clearance hole in the back cover
HEAD_D, HEAD_H = 4.2, 1.5                     # pan-head counterbore
TILT = 18.0
KS_X0 = -KS_W / 2
KNUCKLE_SEG = KS_W / 5


def rbox(cx, cy, z0, w, h, d, r):
    return cq.Workplane("XY").workplane(offset=z0).center(cx, cy).rect(w, h).extrude(d).edges("|Z").fillet(r)


def box(x0, y0, z0, w, h, d):
    return cq.Workplane("XY").box(w, h, d, centered=False).translate((x0, y0, z0))


def cyl_x(x0, y, z, length, r):
    return cq.Workplane("YZ").workplane(offset=x0).center(y, z).circle(r).extrude(length)


# ---------------------------------------------------------------- shell
SCREWS = list(D.BOSSES)                       # left pair moved in to x = -29 (clear of the FPC bend)


def shell():
    s = rbox(0, 0, Z_RIM, OUT_W, OUT_H, Z_FRONT - Z_RIM, CORNER_R)
    s = s.faces(">Z").edges().chamfer(FRONT_CHAMFER)
    s = s.cut(rbox(0, 0, Z_RIM - 1, CAV_W, CAV_H, 1 + (0 - Z_RIM), CORNER_R - WALL))   # cavity up to the panel front
    # window = active area + 0.5, 45 deg chamfer outward
    s = s.cut(cq.Workplane("XY").workplane(offset=-0.01).center(AA_DX, AA_DY).rect(AA_W + 1, AA_H + 1)
              .workplane(offset=FRONT_T + 0.02).rect(AA_W + 1 + 2 * FRONT_T, AA_H + 1 + 2 * FRONT_T).loft())
    # USB-C opening, right wall
    s = s.cut(cq.Workplane("YZ").workplane(offset=CAV_W / 2 - 1).center(USB_Y, USB_Z).slot2D(9.6, 3.8).extrude(WALL + 2))
    # Qwiic cable opening, bottom wall (JST-SH on the PCB back)
    s = s.cut(cq.Workplane("XZ").workplane(offset=CAV_H / 2 - 1).center(QWIIC_X, Z_PCB_BACK - 1.5)
              .rect(6.6, 3.4).extrude(WALL + 2))
    # vents: bottom wall under the SHT31, top wall
    zc = (Z_RIM + Z_PCB_FRONT) / 2
    for i in range(5):
        s = s.cut(cq.Workplane("XZ").workplane(offset=CAV_H / 2 - 1).center(SHT_X - 6.4 + i * 3.2, zc)
                  .slot2D(4.0, 1.4, angle=90).extrude(WALL + 2))
    for i in range(8):
        s = s.cut(cq.Workplane("XZ").workplane(offset=-(CAV_H / 2 - 1)).center(-4 + i * 3.2, zc)
                  .slot2D(4.0, 1.4, angle=90).extrude(-(WALL + 2)))
    # corner screw bosses (behind the panel only), joined to both walls, M2 insert from the back
    boss_len = (Z_PANEL_BACK - 0.3) - Z_RIM
    for x, y in SCREWS:
        sx, sy = (1 if x > 0 else -1), (1 if y > 0 else -1)
        boss = cq.Workplane("XY").workplane(offset=Z_RIM).center(x, y).circle(BOSS_D / 2).extrude(boss_len)
        web = box(x - BOSS_D / 2, min(y, sy * CAV_H / 2), Z_RIM, BOSS_D, abs(sy * CAV_H / 2 - y) + 0.01, boss_len)
        if x > 0:                             # right pair sits in the corner: join the side wall too
            web = web.union(box(min(x, sx * CAV_W / 2), y - BOSS_D / 2, Z_RIM, abs(sx * CAV_W / 2 - x) + 0.01,
                                BOSS_D, boss_len))
        s = s.union(boss).union(web)
        s = s.cut(cq.Workplane("XY").workplane(offset=Z_RIM - 0.01).center(x, y).circle(INSERT_D / 2).extrude(INSERT_L + 0.5))
        s = s.cut(cq.Workplane("XY").workplane(offset=Z_RIM).center(x, y).circle(0.9).extrude(boss_len - 0.6))
    return s


# ---------------------------------------------------------------- back cover
def back():
    b = rbox(0, 0, Z_BACK, OUT_W, OUT_H, BACK_T, CORNER_R)
    b = b.faces("<Z").edges().chamfer(0.6)
    # locating lip just inside the rim (keeps the cover aligned; clears the corner bosses)
    lip = rbox(0, 0, Z_RIM, CAV_W - 2 * CLR, CAV_H - 2 * CLR, 1.2, CORNER_R - WALL)
    lip = lip.cut(rbox(0, 0, Z_RIM - 1, CAV_W - 2 * CLR - 2.4, CAV_H - 2 * CLR - 2.4, 4, max(0.5, CORNER_R - WALL - 1.2)))
    for x, y in SCREWS:                       # clear boss + web region at each boss
        sy = 1 if y > 0 else -1
        y0 = y - BOSS_D / 2 - 0.4 if y > 0 else -CAV_H / 2 - 1
        lip = lip.cut(box(x - BOSS_D / 2 - 0.4, y0, Z_RIM - 1, BOSS_D + 0.8, CAV_H / 2 - abs(y) + BOSS_D / 2 + 1.4, 4))
        if x > 0:
            lip = lip.cut(box(x - BOSS_D / 2 - 0.4, y - BOSS_D / 2 - 0.4, Z_RIM - 1,
                              CAV_W / 2 - x + BOSS_D / 2 + 1.4, BOSS_D + 0.8, 4))
    lip = lip.cut(box(QWIIC_X - 4.0, -CAV_H / 2 - 1, Z_RIM - 1, 8.0, 4.0, 4))   # Qwiic connector body
    lip = lip.cut(box(CAV_W / 2 - 4.0, USB_Y - 5.5, Z_RIM - 1, 5.0, 11.0, 4))     # USB-C receptacle body
    b = b.union(lip)
    # screw holes + pan-head counterbores
    for x, y in SCREWS:
        b = b.cut(cq.Workplane("XY").workplane(offset=Z_BACK - 1).center(x, y).circle(SCREW_D / 2).extrude(BACK_T + 2))
        b = b.cut(cq.Workplane("XY").workplane(offset=Z_BACK - 1).center(x, y).circle(HEAD_D / 2).extrude(1 + HEAD_H))
    # pressure posts onto the PCB back (part-free spots, design.POSTS)
    for x, y in D.POSTS:
        b = b.union(cq.Workplane("XY").workplane(offset=Z_RIM).center(x, y).circle(1.6).extrude(PARTS_H))
    # ambient-light window and pinholes (RESET, BOOT, status LED)
    b = b.cut(cq.Workplane("XY").workplane(offset=Z_BACK - 1).center(*LIGHT_XY).circle(1.5).extrude(BACK_T + 2))
    for x, y in PINHOLES:
        b = b.cut(cq.Workplane("XY").workplane(offset=Z_BACK - 1).center(x, y).circle(0.8).extrude(BACK_T + 2))
    # kickstand recess + finger notch
    b = b.cut(rbox(0, HINGE_Y + (KS_L - KNUCKLE_R) / 2, Z_BACK - 1, KS_W + 1.2, KS_L + KNUCKLE_R + 1.2, KS_RECESS + 1, 2.5))
    b = b.cut(cq.Workplane("XY").workplane(offset=Z_BACK - 1).center(0, HINGE_Y + KS_L + 0.6).circle(5).extrude(KS_RECESS + 0.6))
    # cover knuckles (segments 1, 3, 5)
    for seg in (0, 2, 4):
        x0 = KS_X0 + seg * KNUCKLE_SEG + (0.3 if seg else 0)
        ln = KNUCKLE_SEG - (0.3 if seg else 0) - (0.3 if seg < 4 else 0)
        b = b.union(cyl_x(x0, HINGE_Y, HINGE_Z, ln, KNUCKLE_R)
                    .union(box(x0, HINGE_Y - KNUCKLE_R, HINGE_Z, ln, 2 * KNUCKLE_R, KS_RECESS)))
    for seg in (1, 3):                        # room for the stand knuckles to turn
        b = b.cut(cyl_x(KS_X0 + seg * KNUCKLE_SEG, HINGE_Y, HINGE_Z, KNUCKLE_SEG, KNUCKLE_R + 0.3))
    b = b.cut(cyl_x(KS_X0 - 1, HINGE_Y, HINGE_Z, KS_W + 2, PIN_D / 2))
    # vents inside the U opening
    for i in range(7):
        for j in range(2):
            b = b.cut(box(KS_X0 + KS_BAR + 3.5 + i * 5.2, HINGE_Y + KS_BAR + 3 + j * 4.6, Z_BACK - 1, 2.4, 2.4, BACK_T + 2))
    return b


# ---------------------------------------------------------------- kickstand
def kickstand():
    z0 = Z_BACK + (KS_RECESS - KS_T) / 2
    u = rbox(0, HINGE_Y + KS_L / 2, z0, KS_W, KS_L, KS_T, 2.5)
    u = u.cut(rbox(0, HINGE_Y + KS_L / 2 + 1, z0 - 1, KS_W - 2 * KS_BAR, KS_L - 2 * KS_BAR - 2, KS_T + 2, 1.5))
    for seg in (0, 2, 4):
        u = u.cut(box(KS_X0 + seg * KNUCKLE_SEG - 0.3, HINGE_Y - KNUCKLE_R - 0.4, z0 - 1, KNUCKLE_SEG + 0.6, 2 * KNUCKLE_R + 0.8, KS_T + 2))
    for seg in (1, 3):
        u = u.union(cyl_x(KS_X0 + seg * KNUCKLE_SEG + 0.3, HINGE_Y, HINGE_Z, KNUCKLE_SEG - 0.6, KNUCKLE_R))
    return u.cut(cyl_x(KS_X0 - 1, HINGE_Y, HINGE_Z, KS_W + 2, PIN_D / 2 + 0.05))


PIVOT = (0, -OUT_H / 2, Z_BACK)


def kickstand_open_angle():
    a = math.radians(TILT)
    hy, hz = HINGE_Y - PIVOT[1], HINGE_Z - PIVOT[2]
    wy = hy * math.cos(a) + hz * math.sin(a)
    if KS_L <= wy:
        raise SystemExit(f"kickstand too short: {KS_L} <= hinge height {wy:.1f}")
    phi = math.acos(wy / KS_L)
    wz = -hy * math.sin(a) + hz * math.cos(a)
    return 180.0 - TILT - math.degrees(phi), wz - KS_L * math.sin(phi)


# ---------------------------------------------------------------- reference parts (for the assembly only)
def panel():
    return box(PANEL_CX - PANEL_W / 2, -PANEL_H / 2, Z_PANEL_BACK, PANEL_W, PANEL_H, PANEL_T)


def active_area():
    return box(AA_DX - AA_W / 2, AA_DY - AA_H / 2, -0.05, AA_W, AA_H, 0.06)


PCB_STEP = os.path.join(HERE, "step", "main_pcb.step")   # exported from KiCad (gen: export_pcb_step)


def main_pcb():
    """Real PCB (KiCad STEP export, if present) placed in the case, else an outline placeholder."""
    if os.path.exists(PCB_STEP):
        # exported with --user-origin at the screen centre: x/y already in device coords,
        # board bottom (B.Cu side) at z = 0 -> shift to the back face of the board
        pcb = cq.importers.importStep(PCB_STEP)
        return pcb.translate((0, 0, Z_PCB_BACK)), True
    pts = [(PCB_X0, PCB_Y0), (PCB_X1, PCB_Y0), (PCB_X1, PCB_Y1), (PCB_X0, PCB_Y1)]
    pcb = cq.Workplane("XY").workplane(offset=Z_PCB_BACK).polyline(pts).close().extrude(PCB_T)
    for x, y in SCREWS:
        pcb = pcb.cut(box(x - 3, y - 3 if y > 0 else y - 3, Z_PCB_BACK - 1, 6 if x < 0 else 10, 6, PCB_T + 2))
    return pcb, False


def placeholders():
    fpc = box(-CAV_W / 2 + 0.3, -12, Z_PCB_BACK - 0.3, 1.6, 24, Z_PANEL_BACK - Z_PCB_BACK + 0.3)
    ant = box(-26, CAV_H / 2 - 0.9, Z_RIM + 0.4, 30, 0.2, PARTS_H - 0.6)   # FPC antenna on the inner top wall
    return fpc, ant


# ---------------------------------------------------------------- export
def main():
    os.makedirs(os.path.join(HERE, "step"), exist_ok=True)
    os.makedirs(os.path.join(HERE, "stl"), exist_ok=True)
    for d, names in (("step", ["stand.step"]), ("stl", ["stand.stl", "spacer.stl"])):
        for n in names:
            p = os.path.join(HERE, d, n)
            if os.path.exists(p):
                os.remove(p)

    parts = {"shell": shell(), "back_cover": back(), "kickstand": kickstand()}
    for name, shp in parts.items():
        cq.exporters.export(shp, os.path.join(HERE, "step", f"{name}.step"))
        cq.exporters.export(shp, os.path.join(HERE, "stl", f"{name}.stl"), tolerance=0.05, angularTolerance=0.2)
        print("exported", name)

    beta, tip_z = kickstand_open_angle()
    pcb, real = main_pcb()
    fpc, ant = placeholders()
    dev = cq.Assembly(name="device")
    dev.add(parts["shell"], name="shell", color=cq.Color(0.93, 0.93, 0.92))
    dev.add(parts["back_cover"], name="back_cover", color=cq.Color(0.80, 0.81, 0.83))
    dev.add(parts["kickstand"], name="kickstand", color=cq.Color(0.55, 0.57, 0.6),
            loc=cq.Location(cq.Vector(0, HINGE_Y, HINGE_Z)) * cq.Location(cq.Vector(), cq.Vector(1, 0, 0), -beta)
            * cq.Location(cq.Vector(0, -HINGE_Y, -HINGE_Z)))
    dev.add(panel(), name="panel", color=cq.Color(0.15, 0.15, 0.18))
    dev.add(active_area(), name="active_area", color=cq.Color(0.05, 0.1, 0.2))
    dev.add(pcb, name="main_pcb", color=None if real else cq.Color(0.1, 0.4, 0.2))
    dev.add(fpc, name="panel_fpc", color=cq.Color(0.85, 0.55, 0.1))
    dev.add(ant, name="fpc_antenna", color=cq.Color(0.85, 0.55, 0.1))

    up = cq.Assembly(name="desk_display_upright")
    up.add(dev, name="device")
    up.save(os.path.join(HERE, "step", "assembly_upright.step"))
    desk = cq.Assembly(name="desk_display_on_desk")
    desk.add(dev, name="device", loc=cq.Location(cq.Vector(*PIVOT)) * cq.Location(cq.Vector(), cq.Vector(1, 0, 0), -TILT)
             * cq.Location(cq.Vector(*[-c for c in PIVOT])))
    desk.save(os.path.join(HERE, "step", "assembly.step"))
    print("exported assemblies")
    print("outer size %.1f x %.1f x %.1f mm (W x H x D)" % (OUT_W, OUT_H, DEPTH))
    print("bezel: left/right %.1f mm, top/bottom %.1f mm (window edge to outer edge)"
          % ((OUT_W - AA_W - 1) / 2, (OUT_H - AA_H - 1) / 2))
    print("kickstand opens %.1f deg" % beta)
    print("screws at", SCREWS, "; real PCB model:", real)


if __name__ == "__main__":
    main()
