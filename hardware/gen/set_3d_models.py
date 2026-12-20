"""Attach 3D models that KiCad's library lacks (downloaded into ../kicad_v3/3dmodels) to the
routed board, in place: no re-placement or re-routing.

  ESP32-S3-WROOM-1U   Espressif kicad-libraries (github.com/espressif/kicad-libraries)
  HRO TYPE-C-31-M-12  LCSC C165948 (EasyEDA model, via easyeda2kicad)
  XKB TS-1187A        LCSC C318884
  SHT31-DIS-B         LCSC C80862
Offsets are in KiCad model units (mm, model +Y = footprint -Y), checked by render.
"""
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
PCB = os.path.join(HERE, "..", "kicad_v3", "desk_display_v3.kicad_pcb")

MODELS = {   # footprint name: (file, offset xyz, rotation z)
    "ESP32-S3-WROOM-1U": ("ESP32-S3-WROOM-1U.step", (-9.0, -9.6, 0.0), 0),
    "USB_C_Receptacle_HRO_TYPE-C-31-M-12": ("USB_C_HRO_TYPE-C-31-M-12.step", (0.0, -1.0, 0.0), 180),
    "SW_Push_1P1T_XKB_TS-1187A": ("SW_XKB_TS-1187A.step", (0.0, 0.0, 0.0), 0),
    "Sensirion_DFN-8-1EP_2.5x2.5mm_P0.5mm_EP1.1x1.7mm": ("SHT31-DIS_DFN-8.step", (0.0, 0.0, 0.0), 0),
}


def main(path=PCB):
    b = pcbnew.LoadBoard(path)
    n = 0
    for fp in b.GetFootprints():
        name = fp.GetFPID().GetLibItemName().wx_str()
        if name not in MODELS:
            continue
        f, off, rot = MODELS[name]
        ms = fp.Models()
        ms.clear()
        m = pcbnew.FP_3DMODEL()
        m.m_Filename = "${KIPRJMOD}/3dmodels/" + f
        m.m_Offset = pcbnew.VECTOR3D(*off)
        m.m_Rotation = pcbnew.VECTOR3D(0, 0, rot)
        ms.push_back(m)
        n += 1
        print(fp.GetReference(), "->", f)
    b.Save(path)
    print(n, "footprints updated")


if __name__ == "__main__":
    main(*sys.argv[1:])
