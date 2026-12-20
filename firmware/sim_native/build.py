"""Native UI preview: compile src/ui.cpp for the PC and render every scene to PNG.

    python build.py            -> sim_native/out/*.png + out/contact_sheet.png

Uses PlatformIO's MinGW g++ and the TFT_eSPI fonts from .pio/libdeps
(build the firmware once first so the library is downloaded).
"""
import glob
import os
import subprocess
import sys

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
FW = os.path.dirname(HERE)
GXX = os.path.expanduser("~/.platformio/packages/toolchain-gccmingw32/bin/g++.exe")
TFT = os.path.join(FW, ".pio", "libdeps", "desk_display", "TFT_eSPI")
SCALE = 2


def main():
    if not os.path.isdir(TFT):
        sys.exit("TFT_eSPI not found: run `pio run -e desk_display` once first")
    out = os.path.join(HERE, "out")
    os.makedirs(out, exist_ok=True)
    for f in glob.glob(os.path.join(out, "*")):
        os.remove(f)
    exe = os.path.join(out, "scenes.exe")
    cmd = [GXX, "-std=gnu++14", "-O1", "-w", "-I", HERE, "-I", TFT, "-I", os.path.join(FW, "src"),
           os.path.join(HERE, "scenes.cpp"), os.path.join(HERE, "TFT_eSPI.cpp"), os.path.join(FW, "src", "ui.cpp"),
           "-static", "-o", exe]
    subprocess.run(cmd, check=True, cwd=HERE, env={**os.environ, "PATH": os.path.dirname(GXX) + os.pathsep + os.environ["PATH"]})
    subprocess.run([exe], check=True, cwd=HERE)

    shots = []
    for ppm in sorted(glob.glob(os.path.join(out, "*.ppm"))):
        img = Image.open(ppm).convert("RGB").resize((320 * SCALE, 240 * SCALE), Image.NEAREST)
        png = ppm[:-4] + ".png"
        img.save(png)
        os.remove(ppm)
        shots.append((os.path.basename(png)[:-4], img))

    cols, pad, label = 3, 16, 22
    rows = (len(shots) + cols - 1) // cols
    w, h = 320 * SCALE, 240 * SCALE
    sheet = Image.new("RGB", (cols * (w + pad) + pad, rows * (h + pad + label) + pad), (40, 40, 44))
    d = ImageDraw.Draw(sheet)
    for i, (name, img) in enumerate(shots):
        x, y = pad + (i % cols) * (w + pad), pad + (i // cols) * (h + pad + label)
        d.text((x, y), name, fill=(220, 220, 220))
        sheet.paste(img, (x, y + label))
    sheet.save(os.path.join(out, "contact_sheet.png"))
    os.remove(exe)
    print("wrote", len(shots), "scenes + contact_sheet.png in", out)


if __name__ == "__main__":
    main()
