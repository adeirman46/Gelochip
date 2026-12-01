# D05 Gelochip: current EV2 integration handoff

Use **`Tapeout/gds/D05_Gelochip.gds`**, top cell **`D05_Gelochip`**.
The identical mirror is `tapeout_iris/gds/D05_Gelochip.gds`.

- Slot: **EV2**, 1005 x 605 um; local boundary (0,0)-(1005,605), layer 0/0.
- Organiser's slot origin on the chip: (965,1980) um. Do not bake this origin into the GDS.
- **No dummy metal or poly fill**. Integration handles fill, per Mitch's request.
- Hierarchy: 163 cells. Every circuit layer and label is preserved from the old EH no-fill view under the rigid transform `(x,y) -> (y+10,605-x)` um.
- Source: `Tapeout/netlist/D05_Gelochip_source.spice`; `.subckt` and `.ends` now use `D05_Gelochip`, matching the GDS and root LVS config exactly.
- SHA-256: `4a855a171f68b890279abd9a21d3b832fcc377cb766d3ecd96e0c0a7f1407fff`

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

VCC is the internal VRECT rail. VMID1, VMID2, N1 and N2 remain internal labelled probe nets. The source declares nine ports, of which five are bonded out. The EV2 interface issues no Metal2 blockages.

## Validation for this revision

See `tapeout_iris/doc/EV2_VALIDATION.json` and `EV2_CHECKS.txt`.
KLayout checks pass for exact boundary, hierarchy, all non-boundary geometry against the transformed original no-fill source, preserved labels, all 36 DEF rectangles, and connectivity. The full submission has nine distinct electrical nets with no split labels. All 34 MIM plates retain the expected five capacitor-bank net pairs; dangling routing metal is 0.00 um^2.

**Foundry DRC/density/antenna and netgen LVS have not been rerun on this EV2 file.** The tools/PDK are not configured in this Windows environment. Existing PDF, notebook, images and logs describe the historical EH/550 x 550 um revision; their fill densities and signoff claims do not apply to this unfilled EV2 handoff. Root readiness flags are cleared pending exact-file signoff. Process-option confirmation in issue #33 is historical context and is not reopened here.

## Reproduce the EV2 migration

Requires Python, `klayout` and `pyyaml`. Recover the original no-fill full view and FET view from commit `42b8a0a`, directory `Tapeout/gds`, into a separate source directory. The script checks their SHA-256 hashes before making changes. Use the current organiser DEF bundle:

```powershell
python scripts/prepare_d05_ev2.py --source-dir <original-EH-gds-directory> --def-bundle Tapeout/D05.def.tgz
python src/cap_net_check.py Tapeout/gds/D05_Gelochip.gds
python src/dangling_check.py Tapeout/gds/D05_Gelochip.gds
```

The migration writes both package copies, matching-case source netlists, and a fresh geometry/connectivity report. GDS serialization timestamps can change the byte hash; always use the hash recorded for the actual output. The old `run_tapeout*.py` builders and notebook remain historical EH workflows; they are not the EV2 release entry point. Automatic fill is disabled in the v2 builder.
