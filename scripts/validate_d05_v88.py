"""Run public-deck standalone checks on the exact submitted GDS.

python scripts/validate_d05_v88.py --deck outputs/d05-fix/pv --klayout PATH_TO_KLAYOUT
Requires the pinned public PV deck; output logs are kept in Tapeout/verification/v8-8.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import yaml

import klayout.db as kdb
import klayout.rdb as rdb
from d05_source_contract import check_capacitors, check_dimensions
from prepare_d05_v88 import klayout_source, ports

ROOT = Path(__file__).resolve().parents[1]
PINNED = "05e7b6adf19edf942969c1c9625f02fd87874f06"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deck", type=Path, required=True)
    parser.add_argument("--klayout", required=True)
    args = parser.parse_args()
    deck = args.deck.resolve()
    assert subprocess.check_output(["git", "-C", str(deck), "rev-parse", "HEAD"], text=True).strip() == PINNED
    assert not subprocess.check_output(["git", "-C", str(deck), "status", "--porcelain", "--untracked-files=no"], text=True).strip()
    out = ROOT / "Tapeout/verification/v8-8"
    scratch = ROOT / "outputs/d05-fix/portable-deck"
    # Windows lacks pmap/tail. Change ONLY the memory-usage log expression in a
    # disposable copy. Device extraction, comparisons and DRC rules stay intact.
    shutil.copytree(deck / "klayout", scratch, dirs_exist_ok=True)
    for path in scratch.rglob("*"):
        if path.suffix in {".lvs", ".drc"}:
            text = path.read_text()
            text = text.replace('`pmap #{Process.pid} | tail -1`[10, 40].strip', '"unavailable on Windows"')
            path.write_text(text)
    drc_dir = scratch / "drc/rule_decks"
    tables = sorted(p for p in drc_dir.glob("*.drc") if p.stem not in {"main", "tail", "layers_def", "antenna", "density"})
    master = scratch / "drc/main.drc"
    master.write_text("\n".join(p.read_text() for p in [drc_dir / "main.drc", *tables, drc_dir / "tail.drc"]))
    shutil.copyfile(drc_dir / "layers_def.drc", master.parent / "layers_def.drc")
    gds = ROOT / "Tapeout/gds/D05_Gelochip.gds"
    source = out / "D05_Gelochip_KLayout.spice"
    submitted_source = ROOT / "Tapeout/netlist/D05_Gelochip_source.spice"
    raw = submitted_source.read_text()
    # Validate the ACTUAL shuttle input before any format conversion.
    dimensions = check_dimensions(raw)
    ordered_caps = check_capacitors(raw, gds)
    bundle = ROOT / "Tapeout/D05.def.v8-8.tgz"
    with tarfile.open(bundle) as tf:
        stub = tf.extractfile("D05/project_defs/EV2/D05_EV2_stub.spice").read().decode()
    expected_ports = ports(stub, "D05_EV2")
    assert ports(raw, "D05_Gelochip") == expected_ports
    info = yaml.safe_load((ROOT / "info.yaml").read_text())
    cfg = json.loads((ROOT / info["project"]["lvs_config"]).read_text())
    resolve = lambda path: Path(path.replace("$UPRJ_ROOT", str(ROOT))).resolve()
    assert resolve(cfg["LAYOUT_FILE"]) == gds.resolve() == (ROOT / info["tapeout"]["gds_file"]).resolve()
    assert resolve(cfg["LVS_SPICE_FILES"][0]) == submitted_source.resolve() == (ROOT / info["tapeout"]["source_netlist"]).resolve()
    assert cfg["TOP_SOURCE"] == cfg["TOP_LAYOUT"] == info["tapeout"]["top_cell"] == "D05_Gelochip"
    assert info["tapeout"]["gds_sha256"] == sha(gds)
    assert {pin["name"] for pin in info["pins"]} == set(expected_ports)
    for name in ("D05_Gelochip", "D05_Gelochip_FET"):
        path = ROOT / "Tapeout/netlist" / f"{name}_source.spice"
        assert path.read_bytes() == (ROOT / "tapeout_iris/netlist" / path.name).read_bytes()
        check_dimensions(path.read_text())
        assert ports(path.read_text(), name) == expected_ports
    source.write_text(klayout_source(raw), newline="\n")
    raw_checks = dict(submitted_source_sha256=sha(submitted_source), gds_sha256=sha(gds),
        dimensional_parameters_checked=len(dimensions), all_dimensions_explicit_SI=True,
        manifest_checks=dict(info_yaml_and_lvs_config_agree=True, source_and_layout_paths_exist=True,
            top_cell="D05_Gelochip", ports=expected_ports, gds_hash_matches=True, source_mirrors_equal=True),
        sample_mos_dimensions_m=dict(length=0.28e-6, width=3e-6),
        capacitor_terminal_order="Shuttle CDL TOP (FuseTop/upper M5 contact) first, BOTTOM (M4) second",
        capacitors=ordered_caps,
        public_deck_translation="MOS SI values preserved verbatim. Capacitor order explicitly mapped to public-deck P1=BOTTOM, P2=TOP.",
        prior_validation_gap="45af283 translator supplied missing MOS suffixes. Symmetric public-deck capacitors did not prove shuttle terminal order.",
        orientation_reference=dict(repository="RTimothyEdwards/open_pdks", revision="b0092e12b440ac400e912f06af5d9c849930409d",
            path="gf180mcu/magic/gf180mcu-extract.tech", metal5_definition="device csubcircuit cap_mim_2f0_m4m5_noshield *mimcap *m4 l=c_length w=c_width"))
    (out / "source_contract.json").write_text(json.dumps(raw_checks, indent=2)+"\n", newline="\n")
    # Marker coverage must agree exactly with the original capacitor markers.
    ly = kdb.Layout()
    ly.read(str(gds))
    markers = kdb.Region(ly.top_cell().begin_shapes_rec(ly.layer(117, 10)))
    caps = kdb.Region(ly.top_cell().begin_shapes_rec(ly.layer(117, 5)))
    assert markers.count() == 34 and (markers ^ caps).is_empty()
    wrong = out / "wrong_net_control.spice"
    text = source.read_text()
    assert text.count("CIN101 RFP VMID1") == 1
    wrong.write_text(text.replace("CIN101 RFP VMID1", "CIN101 RFN VMID1"))

    common = dict(topcell="D05_Gelochip", metal_level="5LM", metal_top="11K", mim_option="B", thr=2, run_mode="flat")
    jobs = [
        ("drc", master, dict(common, input=gds, report=out / "drc.lyrdb", table_name="main", feol="true", beol="true", offgrid="true", conn_drc="true", density="false", split_deep="false", slow_via="false")),
        ("antenna", drc_dir / "antenna.drc", dict(common, input=gds, report=out / "antenna.lyrdb")),
    ]
    for name, layout, schematic in [("submitted_lvs", gds, source), ("wrong_net_lvs", gds, wrong)]:
        jobs.append((name, scratch / "lvs/gf180mcu.lvs", dict(common, input=layout, schematic=schematic,
            report=out / f"{name}.lvsdb", target_netlist=out / f"{name}.cir", mim_cap=2, lvs_sub="VSS", poly_res="1K", combine="true", schematic_simplify="true", top_lvl_pins="false", spice_net_names="true")))

    def run(job):
        name, runset, options = job
        cmd = [args.klayout, "-b", "-r", str(runset)]
        for key, value in options.items():
            cmd.extend(["-rd", f"{key}={value.as_posix() if isinstance(value, Path) else value}"])
        with (out / f"{name}.log").open("w") as log:
            status = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT).returncode
        log = (out / f"{name}.log").read_text()
        result = dict(exit_code=status, input_sha256=sha(options["input"]))
        if name in {"drc", "antenna"}:
            if status == 0 and options["report"].exists():
                db = rdb.ReportDatabase()
                db.load(str(options["report"]))
                result["violations"] = db.num_items()
        else:
            result["source_sha256"] = sha(options["schematic"])
            result["match"] = status == 0 and "INFO : Congratulations! Netlists match." in log and "Netlists don't match" not in log
        print(name, result, flush=True)
        return name, result

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = dict(pool.map(run, jobs))
    report = dict(deck_commit=PINNED, klayout_version=subprocess.check_output([args.klayout, "-b", "-v"], text=True).strip(),
        submitted_gds_sha256=sha(gds), submitted_source_sha256=sha(ROOT / "Tapeout/netlist/D05_Gelochip_source.spice"),
        public_deck_source_sha256=sha(source), checks=results,
        portability_change="Memory-usage logger only; pmap/tail expression replaced in disposable deck copy.",
        mim_recognition_markers="34 markers on 117/10, identical to 117/5; included in the submitted GDS.",
        raw_source_checks="source_contract.json: explicit SI dimensions and ordered physical plates, checked before translation",
        top_lvl_pins="false: internal named nets are not automatically promoted to external pins; source has exactly the DEF stub ports.",
        scope="Standalone public-deck verification. Shuttle-deck/chip-level LVS and density after organizer fill remain unverified.")
    (out / "signoff.json").write_text(json.dumps(report, indent=2) + "\n")
    assert results["drc"].get("violations") == 0, "DRC did not pass"
    assert results["antenna"].get("violations") == 0, "Antenna did not pass"
    assert results["submitted_lvs"]["match"], "Standalone LVS on submitted GDS did not pass"
    assert not results["wrong_net_lvs"]["match"] and results["wrong_net_lvs"]["exit_code"] == 0, "Wrong-net control must complete with mismatch"


if __name__ == "__main__":
    main()
