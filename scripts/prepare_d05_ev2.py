"""Migrate the immutable EH no-fill release to the organiser's EV2 interface.

Requires klayout and pyyaml. Pass --source-dir containing the two original GDS
files from commit 42b8a0a (Tapeout/gds), and --def-bundle D05.def.tgz.
Only a rigid transform and replacement of the non-fabricated 0/0 boundary occur.
Dummy fill was drawn on functional layers: removing whole layers is unsafe.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys

import klayout.db as kdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from slot_adapter import SlotSpec
from net_audit_v2 import extract


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def region(layout, top, info):
    index = layout.find_layer(info)
    return kdb.Region(top.begin_shapes_rec(index)) if index is not None else kdb.Region()


def labels(layout, top):
    result = []
    for index in layout.layer_indices():
        it = top.begin_shapes_rec(index)
        while not it.at_end():
            if it.shape().is_text():
                text = it.shape().text.transformed(it.trans())
                result.append((layout.get_info(index).to_s(), text.string, text.x, text.y))
            it.next()
    return sorted(result)


def labelled_clusters(gds, probes=()):
    flat, ft, l2n, layers = extract(gds)
    clusters = {}
    for layer, name, x, y in labels(flat, ft) + list(probes):
        conductor = {"36/10": "met2", "42/10": "met3", "46/10": "met4", "81/10": "met5"}.get(layer)
        if conductor:
            net = l2n.probe_net(layers[conductor], kdb.DPoint(x * flat.dbu, y * flat.dbu))
            assert net is not None, f"Unconnected label {name}"
            clusters.setdefault(name, set()).add(net.cluster_id)
    return clusters, (flat, ft, l2n, layers)


def graph_signature(clusters):
    ids = set().union(*clusters.values())
    return sorted(sorted(name for name, nets in clusters.items() if i in nets) for i in ids)


def migrate(source, target, spec):
    known_sources = {
        "D05_Gelochip_nofill.gds": "101699e830862f1986895e9c1a9ac71f4b8e29a9e8a38173a1dbbc0283ed4435",
        "D05_Gelochip_FET.gds": "9bdb7eabddd68c6c3afa4c3066c07ca8546fa1b60509421503b840b0f8a7154f",
    }
    assert sha(source) == known_sources[source.name], "Input must match commit 42b8a0a"
    ly = kdb.Layout()
    ly.read(str(source))
    top = ly.top_cell()
    assert len(ly.top_cells()) == 1
    assert top.dbbox() == kdb.DBox(0, 0, 550, 550), "Input must be the original EH view"
    # The known no-fill full view has only five M2 landings in the top cell.
    assert top.shapes(ly.layer(36, 0)).size() == 5, "Refuse a filled input"
    assert top.shapes(ly.layer(30, 0)).size() == 0
    # (x,y) -> (y+10,605-x). No scaling, rerouting, or device changes.
    transform = kdb.Trans(3, False, round(10 / ly.dbu), round(605 / ly.dbu))
    expected = {ly.get_info(i).to_s(): region(ly, top, ly.get_info(i)).transformed(transform)
                for i in ly.layer_indices() if ly.get_info(i) != kdb.LayerInfo(0, 0)}
    top.shapes(ly.layer(0, 0)).clear()
    top.transform(transform)
    expected_labels = labels(ly, top)
    top.shapes(ly.layer(0, 0)).insert(kdb.DBox(0, 0, *spec.size_um).to_itype(ly.dbu))
    ly.write(str(target))

    check = kdb.Layout()
    check.read(str(target))
    ct = check.top_cell()
    assert ct.name == top.name
    assert len(check.top_cells()) == 1
    assert ct.dbbox() == kdb.DBox(0, 0, *spec.size_um)
    assert labels(check, ct) == expected_labels
    assert sorted(c.name for c in ly.each_cell()) == sorted(c.name for c in check.each_cell())
    for key, want in expected.items():
        info = kdb.LayerInfo.from_string(key)
        assert (region(check, ct, info) ^ want).is_empty(), f"Geometry changed on {key}"
    m2 = region(check, ct, kdb.LayerInfo(36, 0))
    coverage = {}
    for name, pin in spec.pins.items():
        for rect in pin["rects"]:
            box = kdb.Region(kdb.DBox(*rect).to_itype(check.dbu))
            assert (box - m2).is_empty(), f"Uncovered EV2 rectangle: {name}: {rect}"
        coverage[name] = dict(pad=pin["pad"], rectangles=len(pin["rects"]), covered=True)
    assert all(x["clear"] for x in spec.obstruction_report(m2, check.dbu))

    # Independently trace every label and every DEF rectangle into the metal graph.
    clusters, (flat, ft, l2n, layers) = labelled_clusters(target)
    original, _ = labelled_clusters(source)
    assert graph_signature(clusters) == graph_signature(original), "Connectivity changed"
    assert set(clusters) == {"VSS", "RFP", "RFN", "VOUT", "VCC", "VRECT", "VMID1", "VMID2", "N1", "N2"}, clusters
    assert clusters["VCC"] == clusters["VRECT"], "VCC must reach the rectified rail"
    if "FET" not in target.name:
        assert all(len(ids) == 1 for ids in clusters.values()), f"Split labelled net: {clusters}"
        assert len(set().union(*clusters.values())) == 9, "Shorted labelled nets"
    for name, pin in spec.pins.items():
        for x0, y0, x1, y1 in pin["rects"]:
            net = l2n.probe_net(layers["met2"], kdb.DPoint((x0+x1)/2, (y0+y1)/2))
            assert net is not None and net.cluster_id in clusters[name], f"Wrong net at {name}"
    return dict(source_sha256=sha(source), output_sha256=sha(target),
                top_cell=ct.name, cells=check.cells(), bbox_um=[0, 0, *spec.size_um],
                rigid_transform="(x,y) -> (y+10,605-x) um; no scaling",
                all_nonboundary_layers_equal_transformed_nofill_source=True,
                all_labels_preserved=True, connectivity_identical_to_source=True,
                distinct_labelled_nets=len(set().union(*clusters.values())),
                split_labels=[name for name, ids in clusters.items() if len(ids) > 1],
                pins=coverage)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", required=True, type=Path)
    parser.add_argument("--def-bundle", required=True, type=Path)
    args = parser.parse_args()
    spec = SlotSpec(args.def_bundle, "EV2")
    assert spec.size_um == (1005, 605)
    reports = {}
    package = ROOT / "Tapeout"
    for filename, output in [("D05_Gelochip_nofill.gds", "D05_Gelochip.gds"),
                             ("D05_Gelochip_FET.gds", "D05_Gelochip_FET.gds")]:
        reports[output] = migrate(args.source_dir / filename, package / "gds" / output, spec)
    shutil.copyfile(package / "gds/D05_Gelochip.gds", package / "gds/D05_Gelochip_nofill.gds")
    for destination in [package, ROOT / "tapeout_iris"]:
        if destination != package:
            for file in (package / "gds").glob("*.gds"):
                shutil.copyfile(file, destination / "gds" / file.name)
        if args.def_bundle.resolve() != (destination / "D05.def.tgz").resolve():
            shutil.copyfile(args.def_bundle, destination / "D05.def.tgz")
        for name in ["D05_Gelochip", "D05_Gelochip_FET"]:
            netlist = destination / "netlist" / f"{name}_source.spice"
            text = netlist.read_text().replace(name.upper(), name)
            assert f".subckt {name} VSS RFP RFN VOUT VCC VMID1 VMID2 N1 N2" in text
            assert f".ends {name}" in text
            netlist.write_text(text)
    report = dict(variant="EV2", def_sha256=sha(args.def_bundle), views=reports,
                  validation="KLayout geometry, labels, hierarchy, DEF coverage and metal connectivity",
                  signoff="Foundry DRC/density/antenna and netgen LVS not rerun for this revision")
    (ROOT / "tapeout_iris/doc/EV2_VALIDATION.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
