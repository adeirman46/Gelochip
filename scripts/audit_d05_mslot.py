"""Compare historical D05-local MSLOT markers with both exact layouts."""
import hashlib
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

import klayout.db as kdb


def audit(integrated, folder):
    verification = folder / "verification"
    ownership = json.loads((verification / "fab_marker_ownership.json").read_text())
    candidate = folder / "D05_Gelochip.gds"
    report = verification / "original_fab_D05_local.lyrdb"
    def digest(path):
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()

    assert digest(integrated) == ownership["integrated_gds_sha256"]
    def geometry(path):
        layout = kdb.Layout()
        layout.read(str(path))
        cell = layout.cell("D05_Gelochip")
        assert cell is not None and layout.dbu == .001
        return [kdb.Region(cell.begin_shapes_rec(layout.layer(layer, 0))).merged()
                for layer in (75, 81)]

    old_ft, old_m5 = geometry(integrated)
    new_ft, new_m5 = geometry(candidate)
    assert (old_ft ^ new_ft).is_empty() and new_ft.count() == 34
    assert (new_ft - new_m5).is_empty()
    markers = kdb.Region()
    count = 0
    rule = "MSLOT.9d_OptionB"
    for item in ET.parse(report).iter("item"):
        if item.findtext("category").strip("'") != rule:
            continue
        assert item.findtext("cell") == "D05_Gelochip"
        values = item.findall("values/value")
        assert len(values) == 1 and values[0].text.startswith("polygon: ")
        polygon = kdb.DPolygon.from_s(values[0].text.removeprefix("polygon: ")).to_itype(.001)
        region = kdb.Region(polygon)
        assert region.area() and (region - (old_ft - old_m5)).is_empty()
        assert (region - new_m5).is_empty()
        markers.insert(polygon)
        count += 1
    assert count == ownership["D05_errors"][rule] == 18
    return dict(integrated_sha256=digest(integrated), candidate_sha256=digest(candidate),
                local_report_sha256=digest(report), rule=rule, markers=count,
                historical_markers_entirely_on_exposed_fusetop=count,
                markers_fully_covered_by_candidate_m5=count,
                marker_union_area_um2=markers.merged().area()/1e6,
                candidate_exposed_fusetop_um2=(new_ft-new_m5).area()/1e6,
                scope="Historical geometry overlay only. Commercial rerun pending.")


if __name__ == "__main__":
    print(json.dumps(audit(Path(sys.argv[1]), Path("Tapeout/review/fab-v8-10")), indent=2))
