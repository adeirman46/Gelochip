# D05 Gelochip EV2 standalone review candidate

This is a candidate for shuttle review. It does not replace the submitted EV2 files and is not chip-level signoff. The SPICE file is specifically formatted for the pinned public KLayout deck. Use the organizer-confirmed CDL/model conventions for the shuttle and do not point the shuttle manifest at the standalone SPICE until compatibility is confirmed.

## Results

| Test | Result |
|---|---|
| Original submitted GDS + corrected SPICE | LVS mismatch, zero MIM devices extracted |
| Marker-only candidate + corrected SPICE | LVS match, five extracted MIM banks from 34 tiles |
| Marker-only candidate + intentional CIN101 wrong-net control | LVS mismatch |
| Candidate standalone DRC | Zero markers |
| Candidate standalone antenna | Zero markers |

GDS change: 34 MIM recognition shapes on 117/10, matching the existing 117/5 capacitor markers. An exact hierarchical KLayout comparison after excluding 117/10 found no difference. Routing, capacitor plates, hierarchy, and pin labels are unchanged.

Source change: converted MOS model instances to native MOS primitives with explicit units, preserving connectivity and parallel multiplicity. Encoded the 34 MIM devices using the pinned deck's native capacitor model and geometry fields at the design density of 1 fF per square micrometer. The source was derived from the existing schematic netlist and design capacitor bank definitions, not from the extracted netlist.

Top cell: D05_Gelochip. The five external interfaces remain VSS, RFP, RFN, VOUT, VCC. The source keeps the four internal nets from the original handoff as comparison ports. Source order: VSS RFP RFN VOUT VCC VMID1 VMID2 N1 N2.

## Reproduction

KLayout 0.30.0. GF180MCU public physical verification deck, revision 05e7b6adf19edf942969c1c9625f02fd87874f06:
https://github.com/efabless/globalfoundries-pdk-libs-gf180mcu_fd_pv/tree/05e7b6adf19edf942969c1c9625f02fd87874f06/klayout

Run from this package directory with the pinned deck cloned to pv and KLayout available on PATH:

```sh
klayout -b -r pv/klayout/lvs/gf180mcu.lvs \
  -rd input=D05_Gelochip_LVS_candidate.gds \
  -rd schematic=D05_Gelochip_KLayout.spice \
  -rd report=standalone.lvsdb -rd target_netlist=standalone.cir \
  -rd topcell=D05_Gelochip -rd metal_level=5LM -rd metal_top=11K \
  -rd mim_option=B -rd mim_cap=1 -rd lvs_sub=VSS -rd run_mode=flat \
  -rd thr=2 -rd poly_res=1K -rd combine=true -rd schematic_simplify=true \
  -rd top_lvl_pins=true -rd spice_net_names=true

python pv/klayout/drc/run_drc.py --path="$PWD/D05_Gelochip_LVS_candidate.gds" \
  --variant=D --topcell=D05_Gelochip --antenna --thr=2 --run_dir="$PWD/output"
```

Check for "Netlists match" in the LVS log. The tool can otherwise exit with status zero even when the netlists do not match. The supplied extracted CIR is evidence, not source input.

Submitted (unchanged) GDS SHA-256: 4a855a171f68b890279abd9a21d3b832fcc377cb766d3ecd96e0c0a7f1407fff.  
Candidate checksums: see SHA256SUMS.  
Next gate: rerun on the shuttle's deck and verify chip-level integration before updating the official handoff or marking LVS ready for tapeout.

## Repository configuration

The root `info.yaml` and root `lvs_config.json` describe the shuttle handoff,
not this candidate. The original GDS remains selected there and `lvs_ready`
remains false until shuttle review. This directory contains a separate pinned
KLayout configuration. With KLayout on PATH and the pinned deck checked out,
run `python run_lvs.py /path/to/deck /path/to/output`.
