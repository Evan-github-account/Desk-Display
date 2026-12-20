"""Desk Display main board v3: single source of truth for schematic + PCB + BOM.

Each component: ref -> dict(
    sym   = "Lib:Symbol"            KiCad symbol
    fp    = "Lib:Footprint" | None  (None = schematic only, e.g. PWR_FLAG)
    value = str
    nets  = {pin_number: net_name}  unlisted pins get a no-connect flag
    sch   = (x, y) mm               schematic position (A3 sheet)
    mpn   = manufacturer part (for the BOM)
    pos   = (bx, by, rot)           PCB placement in BACK-VIEW mm (see below)
)

v3 hardware (agreed with the user):
  * Bare 2.8" panel Multi-Inno MI0283QT-11 (= Adafruit 1774): ILI9341 + 4-wire
    resistive touch, 50-pin 0.5 mm FPC, folded behind the main board into a
    TOP-contact FPC connector (Hirose FH12A-50S-0.5SH). SPI "serial interface II"
    (IM3..0 = 1110: separate SDI / SDO), VCI = VDDI = 3.3 V.
  * Backlight: 4 parallel white LEDs (Vf 3.2 V, 20 mA each) from 5 V through one
    resistor per LED, low-side N-MOSFET PWM on the common cathode.
  * Touch: XPT2046 on the shared SPI bus.
  * ESP32-S3-WROOM-1U-N16R8 (u.FL) + adhesive FPC antenna inside the case.
  * USB-C 5 V -> PTC -> TLV62569 buck -> 3.3 V (a buck instead of an LDO keeps
    the heat, and the temperature error, down).
  * SHT31 on a slotted island at the bottom edge + Qwiic port for an external sensor.
  * Analog ambient-light phototransistor behind a window in the back cover.
  * 4-layer 1.0 mm board: F.Cu (faces the panel) / In1 GND / In2 +3V3 / B.Cu (all parts).

Coordinates
  Device frame: X right / Y up seen from the FRONT, origin = centre of the screen's
  active area (= centre of the enclosure). The board is mounted parts-side to the back,
  so placement is written in BACK VIEW: bx = -X, by = Y (what you see with the back
  cover off). rot = footprint rotation as seen from the back (KiCad degrees, CCW).

GPIO map (unchanged from the firmware):
    IO12 TFT_SCK    IO11 TFT_MOSI   IO13 TFT_MISO   IO10 TFT_CS
    IO9  TFT_DC     IO8  TFT_RST    IO7  BL_PWM     IO14 TOUCH_CS
    IO21 TOUCH_IRQ  IO4  I2C_SDA    IO5  I2C_SCL    IO6  LIGHT_ADC
    IO2  LED_STAT   IO0  BOOT       IO19/20 native USB
"""

# ---------------------------------------------------------------- board geometry (device frame)
# Panel MI0283QT-11: outline 69.30 x 50.20, LCD active area 57.60 x 43.20, AA is 3.20 from the
# edge opposite the FPC and 8.50 from the FPC edge -> the panel sits 2.65 mm to the LEFT (FPC side)
# of the screen centre.
PANEL_W, PANEL_H = 69.3, 50.2
PANEL_CX = -2.65
PANEL_L = PANEL_CX - PANEL_W / 2          # -37.30 (FPC edge, device left)
PANEL_R = PANEL_CX + PANEL_W / 2          # +32.00
FPC_FOLD_GAP = 2.3                        # room for the FPC bend, left of the panel
CAV_HALF_W = -PANEL_L + 0.3 + FPC_FOLD_GAP   # 39.9: symmetric cavity -> screen centred
CAV_HALF_H = PANEL_H / 2 + 0.3            # 25.4

PCB_X0 = PANEL_L + 1.0                    # FPC wraps round this edge (device x)
PCB_X1 = CAV_HALF_W - 0.4                 # right edge, under the USB-C wall
PCB_Y0, PCB_Y1 = -25.0, 25.0

# Corner screw bosses (enclosure) and the matching board notches. Left bosses are moved in
# (x = -29) so the FPC bend at the left edge is clear of them.
BOSSES = [(-29.0, 22.4), (-29.0, -22.4), (CAV_HALF_W - 3.0, 22.4), (CAV_HALF_W - 3.0, -22.4)]
BOSS_CLEAR = 3.0                          # boss r 2.5 + 0.5

# Cover posts that press the board against the panel: keep these spots free of parts.
POSTS = [(-23.0, 21.5), (-17.0, -21.5), (31.5, 19.0), (31.5, -19.0)]   # device frame
POST_R = 2.0

# FPC tail lies flat on the board back here (no parts): device x from the left edge to FPC_TAIL_X.
FPC_TAIL_X = -20.0
FPC_TAIL_HALF_H = 18.6

# SHT31 island (device frame): slots on three sides, four necks
SHT_X, SHT_Y = 2.0, -21.5

R0603 = "Resistor_SMD:R_0603_1608Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
SOT23 = "Package_TO_SOT_SMD:SOT-23"


def R(value, a, b, sch, pos, mpn=None):
    return dict(sym="Device:R", fp=R0603, value=value, nets={"1": a, "2": b},
                sch=sch, pos=pos, mpn=mpn or f"0603 {value} 1%")


def C(value, a, b, sch, pos, fp=C0603):
    size = "0805" if fp == C0805 else "0603"
    return dict(sym="Device:C", fp=fp, value=value, nets={"1": a, "2": b},
                sch=sch, pos=pos, mpn=f"{size} {value} X5R/X7R >=10V")


ESP_NETS = {
    "1": "GND", "40": "GND", "41": "GND",
    "2": "+3V3",
    "3": "EN",
    "27": "BOOT",
    "13": "USB_DN", "14": "USB_DP",
    "20": "TFT_SCK", "19": "TFT_MOSI", "21": "TFT_MISO", "18": "TFT_CS",
    "17": "TFT_DC", "12": "TFT_RST", "7": "BL_PWM",
    "22": "TOUCH_CS", "23": "TOUCH_IRQ",
    "4": "I2C_SDA", "5": "I2C_SCL",
    "6": "LIGHT_ADC",
    "38": "LED_STAT",
}

# MI0283QT-11 FPC (datasheet p.10). Pin 1 = LEDK ... pin 50 = GND.
FPC_NETS = {"1": "BL_K", "2": "BL_A1", "3": "BL_A2", "4": "BL_A3", "5": "BL_A4",
            "6": "GND", "7": "+3V3", "8": "+3V3", "9": "+3V3",          # IM0..IM3 = 0,1,1,1
            "10": "TFT_RST",
            "33": "TFT_MISO", "34": "TFT_MOSI",
            "35": "+3V3",                                               # RDX unused -> VDDI
            "36": "TFT_DC",                                             # WRX(D/CX)
            "37": "TFT_SCK",                                            # D/CX(SCL)
            "38": "TFT_CS",
            # 39 TE: not used
            "40": "+3V3", "41": "+3V3", "42": "+3V3",                   # VDDI, VDDI, VCI
            "43": "GND",
            "44": "TP_XP", "45": "TP_YP", "46": "TP_XN", "47": "TP_YN",
            "48": "GND", "49": "GND", "50": "GND", "MP": "GND"}
for p in range(11, 33):                                                 # VSYNC HSYNC DOTCLK DE DB17..DB0
    FPC_NETS[str(p)] = "GND"

COMPONENTS = {
    # ---------------- USB-C input + protection (device right edge) ----------------
    "J1": dict(sym="Connector:USB_C_Receptacle_USB2.0_16P",
               fp="Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
               value="USB-C", mpn="HRO TYPE-C-31-M-12 (LCSC C165948)",
               nets={"A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND", "SH": "GND",
                     "A4": "VBUS", "A9": "VBUS", "B4": "VBUS", "B9": "VBUS",
                     "A5": "CC1", "B5": "CC2",
                     "A6": "USB_DP", "B6": "USB_DP", "A7": "USB_DN", "B7": "USB_DN"},
               sch=(40.64, 66.04), pos=(-35.6, 0.0, -90)),
    "R1": R("5.1k", "CC1", "GND", (68.58, 50.8), (-28.6, -6.6, 90)),
    "R2": R("5.1k", "CC2", "GND", (76.2, 50.8), (-26.9, -6.6, 90)),
    "F1": dict(sym="Device:Polyfuse", fp="Fuse:Fuse_1206_3216Metric", value="750mA",
               nets={"1": "VBUS", "2": "+5V"}, mpn="1206 PTC 0.75A hold 6V (e.g. BSMD1206-075-6V)",
               sch=(88.9, 50.8), pos=(-27.8, 6.4, 0)),
    "U2": dict(sym="Power_Protection:USBLC6-2SC6", fp=SOT23 + "-6", value="USBLC6-2SC6",
               nets={"1": "USB_DN", "6": "USB_DN", "3": "USB_DP", "4": "USB_DP",
                     "2": "GND", "5": "+5V"},
               mpn="ST USBLC6-2SC6", sch=(68.58, 81.28), pos=(-27.6, 0.4, 0)),

    # ---------------- 5V -> 3V3 buck ----------------
    "U3": dict(sym="Regulator_Switching:TLV62569DBV", fp="Package_TO_SOT_SMD:SOT-23-5",
               value="TLV62569DBV", nets={"4": "+5V", "1": "+5V", "2": "GND", "3": "SW", "5": "FB"},
               mpn="TI TLV62569DBVR (2 A sync buck)", sch=(127.0, 55.88), pos=(-20.0, 9.6, 0)),
    "L1": dict(sym="Device:L", fp="Inductor_SMD:L_1008_2520Metric", value="2.2uH",
               nets={"1": "SW", "2": "+3V3"}, mpn="2520 2.2uH >=1.5A (e.g. Murata DFE252012F-2R2M)",
               sch=(147.32, 50.8), pos=(-15.6, 11.0, 90)),
    "C1": C("10uF", "+5V", "GND", (109.22, 66.04), (-23.4, 11.8, 90), C0805),
    "C2": C("22uF", "+3V3", "GND", (160.02, 66.04), (-13.0, 11.0, 90), C0805),
    "R14": R("100k", "+3V3", "FB", (147.32, 71.12), (-15.6, 7.2, 0)),
    "R15": R("22.1k", "FB", "GND", (147.32, 83.82), (-15.6, 5.6, 0)),
    "#FLG1": dict(sym="power:PWR_FLAG", fp=None, value="PWR_FLAG", nets={"1": "+5V"},
                  sch=(101.6, 43.18)),
    "#FLG2": dict(sym="power:PWR_FLAG", fp=None, value="PWR_FLAG", nets={"1": "GND"},
                  sch=(127.0, 76.2)),
    "#FLG3": dict(sym="power:PWR_FLAG", fp=None, value="PWR_FLAG", nets={"1": "+3V3"},
                  sch=(160.02, 43.18)),

    # ---------------- ESP32-S3 ----------------
    "U1": dict(sym="RF_Module:ESP32-S3-WROOM-1", fp="RF_Module:ESP32-S3-WROOM-1U",
               value="ESP32-S3-WROOM-1U-N16R8", nets=ESP_NETS,
               mpn="Espressif ESP32-S3-WROOM-1U-N16R8 + 2.4 GHz FPC antenna (IPEX/u.FL, ~80 mm cable)",
               sch=(236.22, 104.14), pos=(0.0, 14.7, 0)),
    "C3": C("10uF", "+3V3", "GND", (193.04, 55.88), (-11.4, 21.6, 90), C0805),
    "C4": C("100nF", "+3V3", "GND", (200.66, 55.88), (-11.4, 24.1, 0)),
    "R3": R("10k", "+3V3", "EN", (180.34, 78.74), (-11.6, 18.4, 0)),
    "C5": C("1uF", "EN", "GND", (187.96, 91.44), (-11.6, 16.8, 0)),
    "SW1": dict(sym="Switch:SW_Push", fp="Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A", value="RESET",
                nets={"1": "EN", "2": "GND"}, mpn="XKB TS-1187A-B-A-B (5.1x5.1x1.5 mm)",
                sch=(180.34, 104.14), pos=(-16.9, 21.4, 0)),
    "SW2": dict(sym="Switch:SW_Push", fp="Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A", value="BOOT",
                nets={"1": "BOOT", "2": "GND"}, mpn="XKB TS-1187A-B-A-B (5.1x5.1x1.5 mm)",
                sch=(180.34, 121.92), pos=(-24.9, 21.4, 0)),
    "D1": dict(sym="Device:LED", fp="LED_SMD:LED_0603_1608Metric", value="BLUE",
               nets={"1": "GND", "2": "LED_STAT_R"}, mpn="0603 LED blue",
               sch=(292.1, 137.16), pos=(-32.0, 14.0, 90)),
    "R13": R("1k", "LED_STAT", "LED_STAT_R", (279.4, 129.54), (-32.0, 11.0, 90)),

    # ---------------- Panel FPC + decoupling ----------------
    "J3": dict(sym="Connector_Generic_MountingPin:Conn_01x50_MountingPin",
               fp="Connector_FFC-FPC:Hirose_FH12-50S-0.5SH_1x50-1MP_P0.50mm_Horizontal",
               value="TFT FPC 50p", nets=FPC_NETS,
               mpn="Hirose FH12A-50S-0.5SH(55) TOP contact (same land pattern as FH12)",
               sch=(373.38, 147.32), pos=(17.4, 0.0, 90)),
    "C7": C("1uF", "+3V3", "GND", (337.82, 60.96), (11.4, 9.4, 90)),
    "C8": C("100nF", "+3V3", "GND", (345.44, 60.96), (11.4, 6.2, 90)),

    # ---------------- Backlight: 4 x (5V - R - LED) -> common cathode -> N-FET ----------------
    "R8": R("82R", "+5V", "BL_A1", (299.72, 241.3), (7.2, -11.4, 90)),
    "R9": R("82R", "+5V", "BL_A2", (307.34, 241.3), (8.8, -11.4, 90)),
    "R10": R("82R", "+5V", "BL_A3", (314.96, 241.3), (10.4, -11.4, 90)),
    "R11": R("82R", "+5V", "BL_A4", (322.58, 241.3), (12.0, -11.4, 90)),
    "Q1": dict(sym="Transistor_FET:AO3400A", fp=SOT23, value="AO3400A",
               nets={"3": "BL_K", "2": "GND", "1": "BL_PWM"}, mpn="AOS AO3400A N-MOSFET",
               sch=(345.44, 266.7), pos=(11.0, -16.2, 0)),
    "R16": R("100k", "BL_PWM", "GND", (325.12, 276.86), (7.4, -16.4, 90)),

    # ---------------- Touch controller ----------------
    "U5": dict(sym="Driver_Display:XPT2046QF", fp="Package_DFN_QFN:QFN-16-1EP_4x4mm_P0.65mm_EP2.1x2.1mm",
               value="XPT2046", mpn="XPTEK XPT2046 QFN-16 (or TI TSC2046IRGVR)",
               nets={"2": "TFT_MOSI", "3": "TOUCH_CS", "4": "TFT_SCK", "5": "+3V3",
                     "6": "TP_XP", "7": "TP_YP", "8": "TP_XN", "9": "TP_YN",
                     "10": "GND", "11": "GND", "12": "GND", "13": "TP_VREF",
                     "14": "+3V3", "15": "TOUCH_IRQ", "16": "TFT_MISO"},
               sch=(276.86, 203.2), pos=(12.6, 18.4, 0)),
    "C9": C("100nF", "+3V3", "GND", (254.0, 182.88), (12.6, 22.6, 0)),
    "C10": C("100nF", "TP_VREF", "GND", (254.0, 223.52), (16.4, 22.4, 90)),

    # ---------------- Sensors ----------------
    "U4": dict(sym="Sensor_Humidity:SHT31-DIS",
               fp="Sensor_Humidity:Sensirion_DFN-8-1EP_2.5x2.5mm_P0.5mm_EP1.1x1.7mm",
               value="SHT31-DIS", mpn="Sensirion SHT31-DIS-B2.5KS",
               nets={"1": "I2C_SDA", "4": "I2C_SCL", "2": "GND", "5": "+3V3",
                     "7": "GND", "8": "GND", "9": "GND"},          # 6 nRESET: internal pull-up, left open
               sch=(83.82, 157.48), pos=(-2.0, -22.2, 0)),
    "C6": C("100nF", "+3V3", "GND", (68.58, 175.26), (-4.6, -19.8, 0)),
    "R5": R("4.7k", "+3V3", "I2C_SDA", (114.3, 144.78), (-6.6, -14.6, 90)),
    "R6": R("4.7k", "+3V3", "I2C_SCL", (121.92, 144.78), (-5.0, -14.6, 90)),
    "J2": dict(sym="Connector_Generic_MountingPin:Conn_01x04_MountingPin",
               fp="Connector_JST:JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal",
               value="Qwiic", mpn="JST SM04B-SRSS-TB",
               nets={"1": "GND", "2": "+3V3", "3": "I2C_SDA", "4": "I2C_SCL", "MP": "GND"},
               sch=(149.86, 162.56), pos=(-14.0, -21.8, 0)),
    "Q2": dict(sym="Device:Q_Photo_NPN", fp="LED_SMD:LED_0805_2012Metric", value="TEMT6200FX01",
               nets={"1": "+3V3", "2": "LIGHT_ADC"},
               mpn="Vishay TEMT6200FX01 ambient-light phototransistor 0805 (pad 1 = collector)",
               sch=(213.36, 157.48), pos=(19.0, 23.0, 0)),
    "R12": R("10k", "LIGHT_ADC", "GND", (213.36, 177.8), (19.0, 20.6, 0)),
}


def nets():
    out = {}
    for ref, c in COMPONENTS.items():
        for pin, n in c["nets"].items():
            out.setdefault(n, []).append((ref, pin))
    return out


if __name__ == "__main__":
    for n, pins in sorted(nets().items()):
        print(f"{n:12s} {len(pins):2d}  " + " ".join(f"{r}.{p}" for r, p in pins))
