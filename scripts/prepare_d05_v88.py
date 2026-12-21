"""Save the EV2 handoff at 1 nm DBU and match the organizer's v8-8 stub.

Usage: python scripts/prepare_d05_v88.py --source-dir ORIGINAL_GDS_DIRECTORY
The source directory must contain the three pre-conversion main-branch GDSs.
The historical source files and review candidates are not release builders.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import tarfile

import klayout.db as kdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from slot_adapter import SlotSpec
from prepare_d05_ev2 import labelled_clusters, graph_signature
from d05_source_contract import check_dimensions, length_m, repair_source


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ports(text, name):
    logical = re.sub(r"\n\s*\+", " ", text)
    matches = re.findall(r"^\.subckt\s+" + re.escape(name) + r"\s+([^\n]+)", logical, re.M | re.I)
    assert len(matches) == 1, (name, matches)
    return matches[0].split()


def labels(cell, layer, scale):
    return sorted(
        s.text.transformed(kdb.ICplxTrans(scale, 0, False, 0, 0)).to_s()
        for s in cell.shapes(layer).each() if s.is_text())


def save_as(source, target, spec):
    old = kdb.Layout()
    old.read(str(source))
    assert old.dbu == 0.005, "Expected the original 5 nm handoff"
    options = kdb.SaveLayoutOptions()
    options.dbu = 0.001  # Save As: the writer rescales coordinates, not physical dimensions.
    written = old.dup()
    for cell in written.each_cell():
        for shape in list(cell.shapes(written.layer(117, 5)).each()):
            cell.shapes(written.layer(117, 10)).insert(shape)
    added_markers = kdb.Region(written.top_cell().begin_shapes_rec(written.layer(117, 10))).count()
    assert added_markers == (0 if "_FET" in source.name else 34)
    written.write(str(target), options)
    new = kdb.Layout()
    new.read(str(target))
    assert new.dbu == 0.001
    assert old.top_cell().name == new.top_cell().name
    assert len(new.top_cells()) == 1
    assert new.top_cell().dbbox() == kdb.DBox(0, 0, *spec.size_um)
    assert sorted(c.name for c in old.each_cell()) == sorted(c.name for c in new.each_cell())
    assert set(new.get_info(i).to_s() for i in new.layer_indices()) <= set(old.get_info(i).to_s() for i in old.layer_indices()) | {"117/10"}
    scale = kdb.ICplxTrans(5, 0, False, 0, 0)
    for oc in old.each_cell():
        nc = new.cell(oc.name)
        assert oc.child_instances() == nc.child_instances(), oc.name
        for oi in old.layer_indices():
            info = old.get_info(oi)
            ni = new.find_layer(info)
            assert ni is not None
            assert (kdb.Region(oc.shapes(oi)).transformed(scale) ^ kdb.Region(nc.shapes(ni))).is_empty(), (oc.name, info)
            assert labels(oc, oi, 5) == labels(nc, ni, 1), (oc.name, info)
    # Also compare flattened geometry, so hierarchy placement errors cannot hide
    # behind otherwise identical cell definitions.
    for oi in old.layer_indices():
        ni = new.find_layer(old.get_info(oi))
        before = kdb.Region(old.top_cell().begin_shapes_rec(oi)).transformed(scale)
        after = kdb.Region(new.top_cell().begin_shapes_rec(ni))
        assert (before ^ after).is_empty(), old.get_info(oi)
    if added_markers:
        markers = kdb.Region(new.top_cell().begin_shapes_rec(new.layer(117, 10)))
        caps = kdb.Region(new.top_cell().begin_shapes_rec(new.layer(117, 5)))
        assert markers.count() == 34 and (markers ^ caps).is_empty()
    old_clusters, _ = labelled_clusters(source)
    new_clusters, (flat, top, l2n, layers) = labelled_clusters(target)
    assert graph_signature(old_clusters) == graph_signature(new_clusters)
    m2 = kdb.Region(top.shapes(flat.layer(36, 0)))
    count = 0
    for name, pin in spec.pins.items():
        for rect in pin["rects"]:
            assert (kdb.Region(kdb.DBox(*rect).to_itype(flat.dbu)) - m2).is_empty(), name
            x0, y0, x1, y1 = rect
            net = l2n.probe_net(layers["met2"], kdb.DPoint((x0+x1)/2, (y0+y1)/2))
            assert net is not None and net.cluster_id in new_clusters[name], name
            count += 1
    assert all(x["clear"] for x in spec.obstruction_report(m2, flat.dbu))
    return dict(source_sha256=sha(source), output_sha256=sha(target), dbu_um=new.dbu,
                bbox_um=[0, 0, *spec.size_um], cells=new.cells(),
                all_original_layer_geometry_and_labels_equal=True, metal_connectivity_equal=True,
                added_mim_recognition_markers_117_10=added_markers,
                def_rectangles_covered_and_correct_net=count,
                split_labels=sorted(n for n, ids in new_clusters.items() if len(ids) != 1))


def klayout_source(source):
    """Translate the submitted CDL to the public deck's native primitive names.

    Device nodes and dimensions come only from source, never the extraction.
    Shuttle MOS dimensions must already carry SI suffixes. Never repair them
    in the translator: missing units must fail validation of the actual source.
    """
    check_dimensions(source)
    result = []
    for line in source.splitlines():
        fields = line.split()
        if fields and fields[0].upper().startswith("X") and len(fields) > 5 and fields[5] in {"nfet_03v3", "pfet_03v3"}:
            params = dict(f.split("=", 1) for f in fields[6:])
            for i in range(int(params.get("m", "1"))):
                result.append(f"M{fields[0][1:]}_{i+1} {' '.join(fields[1:6])} L={params['l']} W={params['w']}")
        elif fields and fields[0].upper().startswith("C"):
            assert fields[3] == "$[mim_2p0fF]", line
            params = dict(f.lower().split("=", 1) for f in fields[4:])
            length, width = (length_m(params[p])*1e6 for p in ("l", "w"))
            # Shuttle: TOP BOTTOM. Public deck: P1=BOTTOM P2=TOP.
            result.append(f"{fields[0]} {fields[2]} {fields[1]} cap_mim_2f0_m4m5_noshield L={length:g}u W={width:g}u C={length*width*2e-15:.12g}")
        else:
            result.append(line)
    return "\n".join(result) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", required=True, type=Path)
    args = parser.parse_args()
    package = ROOT / "Tapeout"
    bundle = package / "D05.def.v8-8.tgz"
    spec = SlotSpec(bundle, "EV2")
    with tarfile.open(bundle) as tf:
        stub = tf.extractfile("D05/project_defs/EV2/D05_EV2_stub.spice").read().decode()
        deftxt = tf.extractfile("D05/project_defs/EV2/D05_EV2.def").read().decode()
    expected = ports(stub, "D05_EV2")
    assert set(expected) == set(spec.pins) == set(re.findall(r"^- (\S+) \+ NET", deftxt, re.M))
    assert len(expected) == 5
    report = dict(def_sha256=sha(bundle), expected_ports=expected, views={}, source_netlists={})
    for name in ["D05_Gelochip", "D05_Gelochip_FET"]:
        path = package / "netlist" / f"{name}_source.spice"
        text = path.read_text()
        text = re.sub(r"(?im)^\.subckt " + name + r" .*$", f".subckt {name} {' '.join(expected)}", text)
        text = text.replace("mim_1p0fF", "mim_2p0fF").replace("1 fF/um^2 design density.", "2 fF/um^2 shuttle option; original plate dimensions retained.")
        text = repair_source(text)
        assert ports(text, name) == expected
        assert "X0 RFP RFN VCC VOUT VSS VMID1 VMID2 N1 N2 RFEH_CORE" in text
        path.write_text(text, newline="\n")
        caps = re.findall(r"^C\S+ .*\$\[mim_2p0fF\]", text, re.M)
        assert len(caps) == (0 if name.endswith("_FET") else 34)
        report["source_netlists"][path.name] = dict(sha256=sha(path), ports=expected, mim_2p0fF_devices=len(caps))
    for filename in ["D05_Gelochip.gds", "D05_Gelochip_nofill.gds", "D05_Gelochip_FET.gds"]:
        report["views"][filename] = save_as(args.source_dir / filename, package / "gds" / filename, spec)
    shutil.copyfile(package / "gds/D05_Gelochip.gds", package / "gds/D05_Gelochip_nofill.gds")
    report["views"]["D05_Gelochip_nofill.gds"]["output_sha256"] = sha(package / "gds/D05_Gelochip_nofill.gds")
    for filename in ["D05.def.v8-8.tgz", "D05.def.tgz"]:
        if filename != bundle.name:
            shutil.copyfile(bundle, package / filename)
        shutil.copyfile(bundle, ROOT / "tapeout_iris" / filename)
    for folder, pattern in [("gds", "*.gds"), ("netlist", "D05*_source.spice")]:
        for path in (package / folder).glob(pattern):
            shutil.copyfile(path, ROOT / "tapeout_iris" / folder / path.name)
    verification = package / "verification/v8-8"
    verification.mkdir(parents=True, exist_ok=True)
    (verification / "D05_Gelochip_KLayout.spice").write_text(klayout_source((package / "netlist/D05_Gelochip_source.spice").read_text()), newline="\n")
    report["scope"] = "Save As DBU, exact stub ports, device model, physical preservation and DEF connectivity. See signoff.json for standalone LVS/DRC scope."
    (verification / "geometry_interface.json").write_text(json.dumps(report, indent=2) + "\n")
    digest = sha(package / "gds/D05_Gelochip.gds")
    metadata = ROOT / "info.yaml"
    text = re.sub(r"(?m)^  gds_sha256: .*", f"  gds_sha256: {digest}", metadata.read_text())
    text = re.sub(r"(?m)^  validation_report: .*", "  validation_report: Tapeout/verification/v8-8/geometry_interface.json", text)
    metadata.write_text(text)
    for readme in [package / "README.md", ROOT / "tapeout_iris/README.md"]:
        text = re.sub(r"(?m)^- SHA-256: .*", f"- SHA-256: `{digest}`", readme.read_text())
        readme.write_text(text)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
