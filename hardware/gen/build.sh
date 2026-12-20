#!/usr/bin/env bash
# v3: regenerate schematic, netlist, routed PCB, BOM, fab outputs and the PCB STEP. Run from Git Bash.
#   ./build.sh          schematic + ERC + netlist check + BOM (fast)
#   ./build.sh --pcb    also regenerate + autoroute the PCB (several minutes), DRC, gerbers, STEP
set -e
cd "$(dirname "$0")"
K="/c/Program Files/KiCad/10.0/bin"
OUT=../kicad_v3
"$K/python.exe" gen_schematic.py
"$K/kicad-cli.exe" sch erc -o $OUT/erc.rpt $OUT/desk_display_v3.kicad_sch
"$K/kicad-cli.exe" sch export netlist -o $OUT/desk_display_v3.net $OUT/desk_display_v3.kicad_sch
"$K/kicad-cli.exe" sch export pdf -o $OUT/desk_display_v3_schematic.pdf $OUT/desk_display_v3.kicad_sch
"$K/python.exe" check_netlist.py $OUT/desk_display_v3.net
"$K/python.exe" gen_bom.py >/dev/null
if [ "$1" = "--pcb" ]; then
  "$K/python.exe" gen_pcb.py              # WARNING: overwrites any manual routing
  "$K/python.exe" set_3d_models.py
  "$K/kicad-cli.exe" pcb drc --schematic-parity -o $OUT/drc.rpt $OUT/desk_display_v3.kicad_pcb || true
  mkdir -p $OUT/fab
  "$K/kicad-cli.exe" pcb export gerbers -o $OUT/fab/ $OUT/desk_display_v3.kicad_pcb
  "$K/kicad-cli.exe" pcb export drill -o $OUT/fab/ $OUT/desk_display_v3.kicad_pcb
  "$K/kicad-cli.exe" pcb export pos --side back --units mm --format csv -o $OUT/fab/pos_back.csv $OUT/desk_display_v3.kicad_pcb
  "$K/kicad-cli.exe" pcb export step --subst-models --force --user-origin 150x100mm \
      -o ../../mechanical/step/main_pcb.step $OUT/desk_display_v3.kicad_pcb
fi
