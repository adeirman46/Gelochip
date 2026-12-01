# D05 Gelochip: current integration handoff

Hi Mitch @d-m-bailey, thanks for flagging these. I've updated the D05 handoff on `main`:

- Used the **EV2** block from the new DEF bundle: **1005 x 605 um**, with the five Metal2 pins on the north edge (N07-N11).
- Matched the case exactly: the GDS top cell and SPICE `.subckt` / `.ends` are now **`D05_Gelochip`**.
- Removed all locally added dummy metal/poly fill from the selected submission. The circuit geometry is preserved from the no-fill view; fill is left to chip-level integration.

Final GDS: [Tapeout/gds/D05_Gelochip.gds](https://github.com/adeirman46/Gelochip/blob/main/Tapeout/gds/D05_Gelochip.gds)
Source netlist: [Tapeout/netlist/D05_Gelochip_source.spice](https://github.com/adeirman46/Gelochip/blob/main/Tapeout/netlist/D05_Gelochip_source.spice)

SHA-256:
```text
4a855a171f68b890279abd9a21d3b832fcc377cb766d3ecd96e0c0a7f1407fff
```

The copy under `tapeout_iris/gds/` is identical. KLayout checks pass for the EV2 boundary, all 36 DEF pin rectangles and their connectivity, preserved hierarchy/circuit geometry, nine distinct labelled electrical nets, capacitor connections, and no dangling routing metal.

Fresh foundry DRC/antenna and netgen LVS have **not** been rerun on this EV2 file; the previous signoff was for the older EH revision. The exact-file checks and this limitation are recorded in [the updated package README](https://github.com/adeirman46/Gelochip/blob/main/tapeout_iris/README.md).

Thank you!
