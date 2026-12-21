"""Regress the two shuttle-source errors that symmetric translated LVS missed."""
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from d05_source_contract import check_capacitors, check_dimensions, length_m, repair_source
from prepare_d05_v88 import klayout_source, ports

SOURCE = ROOT / "Tapeout/netlist/D05_Gelochip_source.spice"
GDS = ROOT / "Tapeout/gds/D05_Gelochip.gds"


def test_raw_source_units_and_translation():
    source = SOURCE.read_text()
    dimensions = check_dimensions(source)
    assert len(dimensions) > 100
    assert length_m("0.28u") == pytest.approx(0.28e-6)
    assert length_m("3.0u") == pytest.approx(3e-6)
    translated = klayout_source(source)
    assert "L=0.28u W=3.0u" in translated
    assert "uu" not in translated
    # Map explicitly to the public deck's opposite terminal convention.
    assert "CSTO01 VSS VOUT cap_mim_2f0" in translated
    assert "CST101 RFN N1 cap_mim_2f0" in translated


def test_missing_units_fail_before_translation():
    wrong = SOURCE.read_text().replace("l=0.28u", "l=0.28", 1)
    with pytest.raises(ValueError, match="Explicit SI suffix"):
        check_dimensions(wrong)
    with pytest.raises(ValueError, match="Explicit SI suffix"):
        klayout_source(wrong)


def test_correct_source_matches_ordered_layout_plates():
    report = check_capacitors(SOURCE.read_text(), GDS)
    assert report["tiles"] == 34
    assert report["ordered_top_bottom_match"]


@pytest.mark.parametrize("correct,wrong", [
    ("CIN101 VMID1 RFP", "CIN101 RFP VMID1"),
    ("CIN201 VMID2 RFN", "CIN201 RFN VMID2"),
    ("CST101 N1 RFN", "CST101 RFN N1"),
    ("CST201 N2 RFP", "CST201 RFP N2"),
    ("CSTO01 VOUT VSS", "CSTO01 VSS VOUT"),
])
def test_swapped_plate_order_is_rejected(correct, wrong):
    source = SOURCE.read_text()
    assert correct in source
    with pytest.raises(ValueError, match="Ordered capacitor mismatch"):
        check_capacitors(source.replace(correct, wrong, 1), GDS)


def test_mirrors_ports_and_idempotent_repair():
    for name in ("D05_Gelochip", "D05_Gelochip_FET"):
        path = ROOT / "Tapeout/netlist" / f"{name}_source.spice"
        source = path.read_text()
        assert path.read_bytes() == (ROOT / "tapeout_iris/netlist" / path.name).read_bytes()
        assert ports(source, name) == ["RFN", "RFP", "VCC", "VOUT", "VSS"]
        check_dimensions(source)
        assert repair_source(source) == source


def test_subcircuit_instance_arity_and_explicit_dimensions():
    source = SOURCE.read_text()
    definitions = {"nfet_03v3": 4, "pfet_03v3": 4}
    for line in source.splitlines():
        fields = line.split()
        if fields and fields[0].lower() == ".subckt":
            pins = []
            for field in fields[2:]:
                if "=" in field:
                    break
                pins.append(field)
            assert fields[1] not in definitions
            definitions[fields[1]] = len(pins)
    for line in source.splitlines():
        fields = line.split()
        if fields and fields[0].upper().startswith("X"):
            positional = []
            for field in fields[1:]:
                if "=" in field:
                    break
                positional.append(field)
            assert positional[-1] in definitions, line
            assert len(positional)-1 == definitions[positional[-1]], line
    assert ".options scale" not in source.lower()


def test_legacy_repair_converts_once():
    legacy = ("* EV2 MIM-B devices. Bottom node first, FuseTop node second.\n"
              "XA D G S B nfet_03v3 l=0.28 w=3.0 m=2\n"
              "CSTO01 VSS VOUT $[mim_2p0fF] l=26.73u w=26.73u\n")
    corrected = repair_source(legacy)
    assert "l=0.28u w=3.0u m=2" in corrected
    assert "CSTO01 VOUT VSS" in corrected
    assert "26.73uu" not in corrected
    assert repair_source(corrected) == corrected
