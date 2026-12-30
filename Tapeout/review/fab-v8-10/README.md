# D05 fab v8-10 correction: physical review candidate

**Selected for integrated verification. Final signoff is pending.**
Standalone physical checks pass. The split-charge startup sweep completes at TT, 27 C. Full electrical and commercial verification remain open.

## December 28 ESD corrections

The [organizer report](https://github.com/user-attachments/files/36944271/D05.drc.v1228.lyrdb.gz) and `verification/v1228_before.lyrdb` contain identical categories, cells and polygons for all six errors on c5c414b. Each RFP, RFN and VOUT cell now has a 28.5 × 3 µm M1 opening and a 36 × 3 µm M2 opening. The only polygon changes are those six cuts. The vendor original remains unchanged.

The resistor bulk connects to VDD (VCC at the top). All 224 N-well tap contacts per resistor trace to VCC. The previous substrate-only extraction was incorrect here. Only the five EV2 terminals retain pin labels. Internal connectivity is checked at the former label positions in `scripts/d05_internal_probes.json`. The resistor simulation is two-terminal, so the schematic transient does not model bulk parasitics or quantify how the openings affect ESD current capacity.

## What the fab report actually flags

The supplied report contains 277 markers across two projects. Mapping through the actual integrated instance transform, `m0 *1 965,955`, puts **35 markers in D05**, whose chip bounding box is (965,350)-(1970,955) um. The older slot-origin metadata is not the v8-10 placement; this correction preserves local EV2 coordinates and never bakes an integration translation into the block.

| Rule | D05 markers | Correction |
|---|---:|---|
| MT.2b | 7 | 0.61 um gap between the MIM upper electrode and bottom-contact metal; check all wide electrode polygons against other M5 conductors at 0.6 um |
| MSLOT.9d_OptionB | 18 | M5 covers the entire FuseTop on all 34 tiles; recognition markers and plate sizes stay unchanged |
| IO.1a2 | 6 | Physical 5 V secondary protection on RFP, RFN and VOUT; each pad is separated from the circuit by a real resistor |
| IO.3a2 | 4 | Same resistor/diode network and supply/ground wiring |

The other 242 markers belong outside D05. The full historical report and a D05-local report are archived under `verification/`; neither is represented as a rerun of this candidate.

## Historical marker overlay

All 18 D05 MSLOT.9d_OptionB polygons lie entirely on exposed FuseTop in the integrated v8-10 GDS. Their combined area is 186.5674 square micrometers. The candidate retains the same FuseTop geometry and covers all 18 polygons with M5. This supports the coverage explanation. Only a commercial rerun can confirm clearance.

Reproduce [the overlay](verification/mslot_overlay.json) from the repository root with `python scripts/audit_d05_mslot.py path/to/SSCS_2026_05.v8-10.gds`. The script verifies the historical chip hash and compares the D05 cell in local coordinates with the localized report and the proposed layout.

## Explicit spacing audit

`verification/spacing_audit.json` binds the measurements to the candidate GDS hash: minimum FuseTop-to-FuseTop spacing is **3.0 um** (published MIMTM.6 minimum **0.6 um**); minimum clearance from a connected MIM top-electrode M5 polygon to other M5 conductors is **0.61 um** (explicit check **0.6 um**). No FuseTop is uncovered by M5. The validator now rejects sub-0.6-um FuseTop gaps, with a deliberately failing close-plate regression test. These checks do not establish the commercial MSLOT.9d_OptionB rule interpretation or signoff. The GDS is unchanged.

## Configuration selection

Root `info.yaml` and `lvs_config.json` select the corrected GDS and source in this folder. The secondary ESD flags are true. The EV2 DEF is ready. DRC and LVS readiness remain false pending organizer signoff. The files under `Tapeout/gds` and `Tapeout/netlist` are historical baselines.

## Candidate files

- `D05_Gelochip.gds`, top `D05_Gelochip`, 175 cells, EV2 1005 x 605 um, DBU 1 nm.
- `D05_Gelochip_source.spice`, exactly five external ports: `RFN RFP VCC VOUT VSS`.
- GDS SHA-256: `24d1713d8df2abbc1d108d0df33001e4170be7cc8d5d22389972866a2b910628`
- Source SHA-256: `7a8d9835e87ef74c3af619f0cfc4f9e6dc72ecdd808156ffb2a4b2a50caefb31`
- No local dummy fill; organizer fill must be regenerated after replacement.

The source is a schematic reference, not an extracted netlist. Each analog pad is wired through the supplied secondary cell: ASIG5V is the external pad side; to_gate is the protected circuit side; VDD=VCC and VSS=VSS. The existing core instance connects to RFP_CORE/RFN_CORE/VOUT_CORE. There are three 87.5-ohm nominal ppolyf_u resistors (L=10 um, W=40 um) and six 400 um^2, 160 um-perimeter 6 V diodes. The geometry comes from the supplied SSCS secondary-ESD GDS, not a newly invented protection cell. Its example schematic uses a different resistor size with the same aspect ratio; the reference here uses the actual Magic generator dimensions. The reference uses the VDD bulk connection shown in the example and verified by N-well extraction. Vendor provenance, license, original schematic and resistor metadata are under `../../vendor/secondary_esd/`.

All 34 FuseTop plates, their positions, their 117/5 and 117/10 markers, their nominal capacitances and the original FEOL are preserved. Top M5 is expanded to the FuseTop footprint. The bottom Via4 row moves 0.12 um outward, M4 extends 0.02 um to retain 0.4 um enclosure, and the bottom M5 contact/link is 0.46 um wide with a 0.61 um gap. Array row links follow the new contact. Both legacy capacitor-generator copies have been updated so they cannot reintroduce the old geometry.

## Exact-file evidence

`verification/validation.json` binds these results to the candidate file hashes:

- Pinned public KLayout DRC: **0 violations**.
- Public antenna check: **0 violations**.
- Public LVS against the independent source: **match**.
- Deliberately swapped RF pad: LVS mismatch, as required.
- Deliberately bypassed protection resistor: LVS mismatch and physical-contract rejection, as required.
- Every DEF pin rectangle is covered and connected to its correct external net.
- Original FEOL preserved; all 34 ordered capacitor terminal/dimension records match.
- Full FuseTop coverage and explicit wide-M5 clearance checks pass. The old handoff fails the new coverage check, demonstrating the public-deck coverage gap.
- Changing only the bulk back to VSS fails LVS. The secondary-only logs from the old deck are historical and do not qualify the updated cells.

Use KLayout 0.30.14 with the [FOSSi GF180 verification deck](https://github.com/fossi-foundation/globalfoundries-pdk-libs-gf180mcu_fd_pv/tree/b3eb7dd810646bf8f6b570626cee62048a799c9f). The runner normalizes the Windows rule-file glob in a scratch copy. DRC runs all decks except density and antenna, with antenna run separately. Density belongs to the filled integrated chip. LVS uses the deck's cap_mim_2f0fF name, preserves the independent CDL dimensions and ordered terminal check, and enables port comparison. The older efabless 05e7b6a deck omits slot checks and incorrectly assigns these N-well resistor bulks to substrate.

## Release blockers and what must happen before sending a final handoff

1. **Validate system performance.** See [startup results](verification/electrical/startup.json) and [reproduction notes](verification/electrical/README.md). The original native diode transient failure is preserved for comparison. The converged simulation uses a separate sidewall charge calculation. This does not establish full process-model equivalence or RF performance.
2. **Check the protection supply choice and normal signal range.** The current candidate connects upper clamps to VCC, the existing pad supply. VOUT is generated above VCC; quantify upper-clamp current, cold startup, RF loading and delivered output over the intended operating range. Revalidate the input match after adding diode capacitance and series resistance. Check 30/45/60 MHz, the intended RF-power sweep and 30-kohm load. Include the real primary pads and PEX before making performance claims.
3. **Ask Mitch for a fresh integrated commercial DRC and LVS run, with fill regenerated.** Require zero D05 markers for these four rules and no new D05 errors. The old v8-10 marker database is not sufficient. Use the actual mirrored placement from the organizer's integration file and preserve all five EV2 interfaces.

The root configuration selects this pair for reruns. Require fresh integrated evidence before fabrication.

## Reproduction and gates

Recover `Tapeout/gds/D05_Gelochip.gds` and `Tapeout/netlist/D05_Gelochip_source.spice` from immutable commit `83ba9ee` into a scratch directory. The builder requires that original GDS hash and refuses an already patched input. Requires `klayout`, `pyyaml` and the KLayout executable.

```powershell
python scripts/prepare_d05_fab.py --input <baseline.gds> --source <baseline.spice> --secondary Tapeout/vendor/secondary_esd/secondary_ESD.gds --output <candidate.gds>
python scripts/validate_d05_fab.py --gds <candidate.gds> --source <candidate.spice> --baseline <baseline.gds> --out <verification-directory> --deck <pinned-public-PV-repo> --klayout <klayout-executable>
python scripts/analyze_d05_fab_report.py --gds <SSCS_2026_05.v8-10.gds> --report <SSCS_2026_05.v8-10.gf.lyrdb.gz> --out <analysis-directory>
python -m pytest tests/test_d05_source_contract.py tests/test_d05_fab_feedback.py -q
python scripts/check_d05_release.py Tapeout/review/fab-v8-10 --for-review
python scripts/check_d05_release.py Tapeout/review/fab-v8-10
```

The last command must currently exit **2**, listing the three unclosed evidence categories. `--for-review` checks physical evidence only and reports those blockers; it does not bypass the release gate. The simulator script also exits nonzero unless every scenario completes with its required measurements.

The original fab GDS is available through [the organizer's v8-10 Drive link](https://drive.google.com/file/d/1lrzVJ8u3z1fVVEZbRK9XOpkjpHnyEpRv/view). The [fab comment](https://github.com/sscs-ose/sscs-chipathon-2026/issues/210#issuecomment-8021250629) and report hash are recorded in `fab_marker_ownership.json`.
