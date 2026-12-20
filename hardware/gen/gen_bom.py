"""Write ../bom.csv (v3) grouped by value + footprint, plus the off-board parts."""
import csv
import os

from design import COMPONENTS

rows = {}
for ref, c in COMPONENTS.items():
    if not c["fp"]:
        continue
    k = (c["value"], c["fp"], c.get("mpn", ""))
    rows.setdefault(k, []).append(ref)
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bom.csv")
with open(out, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["Qty", "References", "Value", "Footprint", "Part / MPN"])
    for (v, fp, mpn), refs in sorted(rows.items(), key=lambda r: r[1][0]):
        w.writerow([len(refs), " ".join(sorted(refs)), v, fp.split(":")[1], mpn])
    for row in [
        [1, "-", "2.8in TFT panel", "-", "Multi-Inno MI0283QT-11 / Adafruit 1774 (ILI9341 + resistive touch, 50p FPC)"],
        [1, "-", "Wi-Fi antenna", "-", "2.4 GHz adhesive FPC antenna, IPEX/u.FL MHF1, ~80 mm cable"],
        [1, "-", "Foam tape", "-", "0.5 mm double-sided foam, panel <-> PCB"],
        [4, "-", "M2x6 screw", "-", "M2 x 6 pan head"],
        [4, "-", "M2 insert", "-", "M2 x 3 heat-set insert, OD 3.5"],
        [1, "-", "Hinge pin", "-", "1.75 mm PLA filament, ~60 mm"],
    ]:
        w.writerow(row)
print(open(out, encoding="utf-8-sig").read())
