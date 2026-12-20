# Desk Display

**An ESP32 project**: a small desk display built around an **ESP32-S3** (ESP32-S3-WROOM-1U), with a 2.8" ILI9341
touch panel and an SHT31 temperature / humidity sensor, powered over USB-C. It shows the time, indoor temperature
and humidity, and Taiwan and US stock quotes with an intraday chart.

The project covers the whole device: ESP32 firmware (PlatformIO / Arduino), a 4-layer main board generated from
Python scripts (KiCad 10), and a 3D-printed enclosure (CadQuery).

![Screens, rendered on a PC from the real UI code](firmware/sim_native/out/contact_sheet.png)

| Main board (v3) | Enclosure |
|---|---|
| ![Main board, 3D view](hardware/kicad_v3/render_iso.png) | ![Enclosure: iso, front, side and back](mechanical/preview.png) |

## Folders

```
Desk Display/
├── firmware/                 ESP32-S3 firmware (PlatformIO, Arduino framework)
│   ├── src/                  main.cpp, ui, stocks (quotes), portal (Wi-Fi setup page), config.h
│   ├── sim_native/           compiles the UI for the PC and renders every screen to PNG (out/)
│   ├── diagram.json, wokwi.toml   Wokwi simulation
│   └── platformio.ini
├── hardware/
│   ├── gen/                  generator scripts (the only design source)
│   │   ├── design.py         parts, pins, nets, placement  <- edit the circuit here
│   │   ├── gen_schematic.py  -> kicad_v3/desk_display_v3.kicad_sch
│   │   ├── gen_pcb.py        -> kicad_v3/desk_display_v3.kicad_pcb (placement + autorouting, router.py)
│   │   ├── check_netlist.py  compares the schematic netlist with design.py, net by net
│   │   ├── gen_bom.py        -> bom.csv
│   │   ├── set_3d_models.py  adds 3D models missing from KiCad's library
│   │   └── build.sh          regenerate everything + ERC / DRC / Gerbers / STEP
│   ├── kicad_v3/             KiCad 10 project, schematic PDF, ERC/DRC reports, 3D renders
│   │   ├── fab/              Gerbers, drill file, part positions (pos_back.csv)
│   │   ├── cad/              per-layer PDFs, outline DXF
│   │   └── 3dmodels/         extra STEP models
│   └── bom.csv               bill of materials
└── mechanical/
    ├── enclosure.py          parametric enclosure (CadQuery) -> step/, stl/
    ├── render.py             STEP -> PNG preview
    ├── step/                 shell, back cover, kickstand, main board, assemblies
    └── stl/                  for 3D printing: shell, back_cover, kickstand
```

## Hardware (v3)

| Function | Part | Notes |
|---|---|---|
| MCU | ESP32-S3-WROOM-1U-N16R8 | 16 MB flash / 8 MB PSRAM, u.FL to an FPC antenna inside the case |
| Display | 2.8" bare panel MI0283QT-11 (ILI9341 + 4-wire resistive touch) | 50-pin 0.5 mm FPC folded behind the board into an FH12A-50S top-contact connector |
| Touch | XPT2046 | shares the SPI bus with the display |
| Backlight | 4 white LEDs, one resistor each, AO3400A low-side PWM dimming | runs from 5 V |
| Temperature / humidity | SHT31-DIS (I2C 0x44) | on a slotted island at the bottom edge, vents in the case below it |
| Ambient light | TEMT6200 phototransistor | window in the back cover, automatic brightness |
| Power | USB-C (HRO TYPE-C-31-M-12), 5.1k CC pull-downs | PTC 0.75 A + USBLC6 ESD protection |
| 3.3 V | TLV62569 buck, 5 V -> 3.3 V | a buck instead of an LDO keeps heat, and so the temperature error, down |
| Expansion | Qwiic (JST-SH 4-pin) | for an external temperature / humidity sensor |

Main board: 4 layers, 1.0 mm, all parts on the back (facing the back cover), the panel on the front.
Full list in `hardware/bom.csv`.

ESP32-S3 GPIO: SCK 12 / MOSI 11 / MISO 13 / TFT_CS 10 / DC 9 / RST 8 / backlight 7 / TOUCH_CS 14 / TOUCH_IRQ 21 /
SDA 4 / SCL 5 / light sensor 6 / LED 2 / BOOT 0 / USB 19-20.

### Regenerating and checking

Run in Git Bash (needs KiCad 10; its path is set in `build.sh`):

```bash
bash hardware/gen/build.sh          # schematic + ERC + netlist check + BOM (fast)
bash hardware/gen/build.sh --pcb    # also regenerate and autoroute the PCB, DRC, Gerbers, board STEP
                                    # (several minutes; overwrites any manual routing)
```

Current status:

- ERC: 0 errors, 0 warnings; the schematic matches `design.py`.
- The PCB is fully routed and DRC finds no unconnected pads. The remaining 41 DRC items are all silkscreen
  (silk over copper, overlapping silk, silk too close to the board edge). They don't affect the circuit;
  move the text in KiCad before ordering boards.
- Gerbers and the drill file are in `hardware/kicad_v3/fab/`.

## Firmware (ESP32-S3)

```bash
cd firmware
pio run -t upload      # flash over USB-C (the ESP32-S3's native USB)
pio device monitor
```

On first start, or when the saved Wi-Fi can't be reached:

1. Calibrate the touch screen (tap the four corners as shown).
2. The ESP32 opens a hotspot, **DeskDisplay-Setup**. Join it with a phone and the setup page opens by itself
   (or open `http://192.168.4.1`).
3. Choose the Wi-Fi network, enter the password, the stock lists and a Finnhub API key, then save. The device restarts.

Once online, the same page is at **http://deskdisplay.local** on your network (if `.local` names don't work,
use the IP address shown by your router). Hold BOOT while powering up to force setup mode and recalibrate touch.

> The setup page has no password on the local network: fine at home, but take care on shared networks.

Screens and controls:

- Pages: clock (large time + temperature / humidity) -> Taiwan stocks -> US stocks, cycling automatically;
  a market with no stocks set is skipped.
- Tap the header = back to the clock; tap anywhere else = next page; long-press 1 s = brightness mode
  (auto / full / night).
- **Taiwan stocks**: public TWSE real-time API (no key). Format `tse_2330:TSMC`, `otc_6488:GWC`;
  `tse_t00` = TAIEX. Updated every 15 s while the market is open.
- **US stocks**: Finnhub (free key), updated every minute while the market is open. The free plan has no
  indices, so use SPY / QQQ instead.
- Colours: Taiwan red = up, green = down; US green = up, red = down (change in `config.h`).
- The built-in fonts have no Chinese characters, so stock labels must use English letters and digits.
- Temperature: the board warms up slightly. After 30 minutes of running, compare with a reference
  thermometer and put the difference in `TEMP_OFFSET_C` in `config.h`.

### Simulation

- **Wokwi**: install the Wokwi Simulator extension in VS Code, build with `pio run -e wokwi`, then
  F1 -> *Wokwi: Start Simulator*. For US quotes, set the `FINNHUB_KEY` environment variable before building.
- **Screen previews on the PC**: build the firmware once (to download TFT_eSPI), then run
  `python firmware/sim_native/build.py`. The images go to `firmware/sim_native/out/`.

## Enclosure

```bash
cd mechanical
python enclosure.py                                                  # regenerate step/*.step and stl/*.stl (needs CadQuery)
python render.py step/assembly.step preview.png --views iso,front,side,back
```

Three printed parts: `stl/shell.stl` (front shell), `stl/back_cover.stl` (back cover) and `stl/kickstand.stl`
(fold-out U-shaped stand). USB-C is on the right side; the Qwiic cable leaves through an opening at the bottom.

Assembly, front to back: front shell -> display panel -> 0.5 mm double-sided foam -> main board (fold the FPC
around the left edge and plug it in on the back) -> back cover (4 M2x6 screws into M2 heat-set inserts in the
front shell; posts on the cover press the board and panel against the front bezel) -> kickstand (a ~60 mm piece
of 1.75 mm PLA filament is the hinge pin).

Hardware needed: 4 M2x3 heat-set inserts, 4 M2x6 screws, 0.5 mm double-sided foam, a 2.4 GHz FPC antenna
(u.FL, ~80 mm cable).
