> **New fab feedback:** the v8-10 correction is a [physical review candidate](https://github.com/adeirman46/Gelochip/tree/fix/d05-fab-v8-10/Tapeout/review/fab-v8-10), not an approved release. Its DRC/antenna/LVS checks pass, but startup/RF convergence and fresh commercial chip-level checks remain open. Do not treat the historical standalone results below as clearance of the new fab report.

# D05 Gelochip: EV2 v8-8 integration handoff

Use **`Tapeout/gds/D05_Gelochip.gds`**, top cell **`D05_Gelochip`**.
The identical mirror is `tapeout_iris/gds/D05_Gelochip.gds`.

- Slot: **EV2**, 1005 x 605 um; local boundary (0,0)-(1005,605), layer 0/0.
- Organiser's slot origin on the chip: (965,1980) um. Do not bake this origin into the GDS.
- **No dummy metal or poly fill**. Integration handles fill, per Mitch's request.
- Hierarchy: 163 cells. Every circuit layer and label is preserved from the old EH no-fill view under the rigid transform `(x,y) -> (y+10,605-x)` um.
- DBU: **0.001 um**, written with KLayout Save As rescaling; physical dimensions are unchanged from the 0.005 um input.
- Source: `Tapeout/netlist/D05_Gelochip_source.spice`; top cell `D05_Gelochip`, matching the GDS and root LVS config.
- Top-level ports: **RFN RFP VCC VOUT VSS**, in the exact order of `D05_EV2_stub.spice` in the organizer's `D05.def.v8-8.tgz`.
- All 34 capacitor tiles use **mim_2p0fF**, retaining their original dimensions and connectivity.
- Shuttle source terminal order is **TOP first, BOTTOM second**. RFP/RFN connect to the Metal4 bottom plates. The storage capacitors are `VOUT VSS` (top, bottom).
- Every source MOS length/width, subcircuit default and dimensional call parameter has an explicit SI suffix, e.g. `l=0.28u w=3.0u`.
- The 34 MIM recognition markers on **117/10** from the earlier review candidate are now included in the selected GDS. Original fabrication geometry and labels are unchanged.
- SHA-256: `c4e1c9be496a65e8d999ac516c6916c25a9c8d331eac0e1977efa37e3b224e9f`

The `_nofill.gds` file is now byte-identical to the selected submission, retained as a compatibility alias. The capacitor-free `_FET.gds` file is a review aid only; its pre-existing split VOUT label remains and is recorded in the validation report. Do not submit that view.

## EV2 pin landings

All pins are Metal2 on the north edge, y=604..605 um. The table shows each complete landing band; every individual DEF rectangle within it is covered and connected to the correct net.

| Pin | Pad | x band (um) | DEF rectangles |
|---|---|---|---|
| VSS | N07 | 16.36..88.64 | 6 |
| RFP | N08 | 130.34..174.66 | 8 |
| RFN | N09 | 230.34..274.66 | 8 |
| VOUT | N10 | 330.34..374.66 | 8 |
| VCC | N11 | 416.36..488.64 | 6 |

VCC is the internal VRECT rail. VMID1, VMID2, N1 and N2 remain internal labelled nets and are not top-level source ports. The v8-8 DEF and stub contain exactly the five ports above, with no additional digital I/O controls to tie off. The EV2 interface issues no Metal2 blockages.

## Validation for this revision

See `Tapeout/verification/v8-8/geometry_interface.json` for the current hashes and checks, and `signoff.json` for standalone DRC/LVS results and limitations. KLayout checks pass for exact boundary, all original layer geometry and labels, flattened original geometry, all 36 DEF rectangles, and unchanged metal connectivity. The only added layer is 117/10, exactly matching the 34 existing 117/5 markers. The full submission has no split labels. Both package copies and the no-fill alias are identical.

The exact submitted GDS passes the pinned public KLayout deck's standalone **DRC and antenna checks with zero violations**, and **LVS matches** using native KLayout SPICE translated from the submitted source, with explicit MOS multiplicity and MIM density 2. A deliberately miswired CIN101 fails LVS. Internal labels are not automatically promoted to top-level pins; the five external pins are independently checked against the stub and physical DEF rectangles.

The source corrections following Mr. Bailey's terminal-order and scaling feedback are checked in `source_contract.json`. All 34 source devices are compared against the layout's actual ordered FuseTop/Metal4 nets and plate dimensions, not an unordered capacitor pair. All 130 explicit dimensional parameters in the full source are checked before translation. The translator preserves MOS units and explicitly maps shuttle TOP/BOTTOM order to the public deck's BOTTOM/TOP order. Regression tests reject swapped RFP, RFN and VOUT/VSS capacitor terminals, as well as missing MOS units.

The earlier `45af283` standalone result did **not** prove shuttle-source correctness: its translator supplied missing MOS units and its symmetric capacitor comparison accepted reversed terminals. This revision fixes the raw shuttle source and closes those validation gaps. The GDS is unchanged from `45af283`.

**Shuttle-deck/chip-level LVS and density after organizer fill remain pending.** Root readiness flags remain false pending organizer signoff. The source translation, run logs, extracted netlists, report databases and negative control are included for reproducibility. The extracted netlists are evidence only, never schematic inputs.

Changing the MIM option from 1 to 2 fF/um^2 doubles nominal capacitance for the unchanged plates: storage bank 40.0116024 pF, each pump bank 2.401 pF, and each injection capacitor 0.5999648 pF. Historical performance plots, PDF, notebook and fill/signoff reports are not new simulations or signoff for this process option. Historical EV2 migration reports and `Tapeout/review/ev2-lvs` remain archived evidence for the earlier files.

## Reproduce this correction

Requires Python, `klayout` and `pyyaml`. Recover all three original EV2 GDS files from commit `71f877c`, directory `Tapeout/gds`, into a separate source directory. Use the included organizer v8-8 bundle:

```powershell
python scripts/prepare_d05_v88.py --source-dir <original-EV2-gds-directory>
python scripts/validate_d05_v88.py --deck <pinned-public-PV-repository> --klayout <klayout-executable>
python src/cap_net_check.py Tapeout/gds/D05_Gelochip.gds
python src/dangling_check.py Tapeout/gds/D05_Gelochip.gds
python -m pytest tests/test_d05_source_contract.py -q
```

The public PV deck is pinned at `05e7b6adf19edf942969c1c9625f02fd87874f06` from https://github.com/efabless/globalfoundries-pdk-libs-gf180mcu_fd_pv. The validation runner copies it to a disposable directory and changes only the Linux memory-usage logger for Windows portability. GDS serialization timestamps can change the byte hash; use the report for the actual output. The old migration, `run_tapeout*.py` builders and notebook are historical workflows and must not overwrite this release. Automatic fill remains disabled.
