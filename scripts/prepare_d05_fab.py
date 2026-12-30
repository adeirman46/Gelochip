"""Prepare a D05 fab-feedback candidate; canonical handoff stays unchanged.

Input: the immutable v8-8 D05 GDS and the supplied secondary-protection cell.
Run the validation flow before promoting outputs to Tapeout/gds.
"""
from pathlib import Path
import argparse
import hashlib
import json
import klayout.db as kdb


def fix_mim(layout):
    """Cover FuseTop fully and retain >0.6 um to its bottom-contact metal.

    Keep every FuseTop and capacitor marker unchanged. Shift the bottom Via4
    row by 0.12 um; extend M4 by 0.02 um to keep its 0.4 um enclosure.
    M5 bottom contact is 0.46 um wide, 0.61 um clear of the top plate.
    Array row links follow the new contact; pitches and device sizes stay fixed.
    """
    assert layout.dbu == 0.001
    ft, m4, m5, via = [layout.layer(*p) for p in [(75, 0), (46, 0), (81, 0), (41, 0)]]
    units = {}
    for cell in layout.each_cell():
        plates = list(cell.shapes(ft).each())
        if not plates:
            continue
        assert len(plates) == 1
        box = plates[0].bbox()
        units[cell.cell_index()] = box
        for shape in list(cell.shapes(m5).each()):
            b = shape.bbox()
            if b.center().y > box.bottom:
                shape.delete()
                cell.shapes(m5).insert(box)
            else:
                shape.delete()
                cell.shapes(m5).insert(kdb.Box(b.left, box.bottom-1070, b.right, box.bottom-610))
        for shape in list(cell.shapes(via).each()):
            if shape.bbox().top < box.bottom:
                shape.transform(kdb.Trans(0, -120))
        for shape in list(cell.shapes(m4).each()):
            b = shape.bbox()
            shape.delete()
            cell.shapes(m4).insert(kdb.Box(b.left, b.bottom-20, b.right, b.top))
    arrays = []
    for cell in layout.each_cell():
        children = [i for i in cell.each_inst() if i.cell_index in units]
        if not children:
            continue
        bottoms = [(units[i.cell_index].transformed(i.trans)).bottom for i in children]
        for shape in list(cell.shapes(m5).each()):
            b = shape.bbox()
            if b.width() > b.height():
                near = min(bottoms, key=lambda y: abs(b.top-(y-300)))
                if abs(b.top-(near-300)) <= 5:
                    shape.delete()
                    cell.shapes(m5).insert(kdb.Box(b.left, near-1070, b.right, near-610))
            else:
                # Both vertical buses retain their original top ends/ports.
                shape.delete()
                cell.shapes(m5).insert(kdb.Box(b.left, min(b.bottom,min(bottoms)-1070), b.right,b.top))
        arrays.append(cell.name)
    return dict(unit_cells=len(units), array_cells=arrays,
                fusetop_dimensions_and_locations_unchanged=True,
                top_metal_covers_fusetop=True, bottom_contact_gap_um=0.61)


def add_secondary(layout, secondary):
    """Three supplied 5V resistor/diode cells, with pad-side series isolation.

    A metadata flag cannot implement this network. Cut each original M4 pin
    trunk, then route its two sides to ASIG5V and to_gate respectively.
    """
    top = layout.top_cell()
    internal = {name: name+'_CORE' for name in ['RFP', 'RFN', 'VOUT']}
    for cell in layout.each_cell():
        if cell == top:
            continue
        for li in layout.layer_indices():
            for shape in cell.shapes(li).each():
                if shape.is_text() and shape.text.string in internal:
                    text = shape.text
                    text.string = internal[text.string]
                    shape.text = text

    def box(layer, x0, y0, x1, y1):
        top.shapes(layout.layer(*layer)).insert(kdb.DBox(x0,y0,x1,y1).to_itype(layout.dbu))

    def route(layer, points, width=2):
        top.shapes(layout.layer(*layer)).insert(kdb.DPath([kdb.DPoint(*p) for p in points],width,width/2,width/2).to_itype(layout.dbu))

    def stack(x, y, low, high):
        metals = {1:(34,0),2:(36,0),3:(42,0),4:(46,0),5:(81,0)}
        vias = {1:(35,0),2:(38,0),3:(40,0),4:(41,0)}
        for level in range(low,high+1):
            box(metals[level],x-.45,y-.45,x+.45,y+.45)
        for level in range(low,high):
            box(vias[level],x-.13,y-.13,x+.13,y+.13)

    # Cell definitions are independent per signal so their pin labels remain
    # meaningful under flat extraction and cannot accidentally join by name.
    placements = []
    for name, cx in [('RFP',152.5),('RFN',252.5),('VOUT',352.5)]:
        donor = kdb.Layout()
        donor.read(str(secondary))
        # Real openings in the two solid sheets. Preserve end bridges, taps,
        # vias and labels. Work only on the in-memory donor copy.
        assert donor.dbu == .001
        root = donor.top_cell()
        for layer, opening in [(34, (-25000, 12500, 3500, 15500)),
                               (36, (-24000, 12000, 12000, 15000))]:
            shapes = root.shapes(donor.layer(layer, 0))
            metal = kdb.Region(shapes).merged()
            hole = kdb.Region(kdb.Box(*opening))
            assert (hole.sized(10000) - metal).is_empty()
            for adjacent in (layer-1, layer+1 if layer==34 else 38):
                cuts = kdb.Region(root.begin_shapes_rec(donor.layer(adjacent, 0)))
                assert (hole.sized(200) & cuts).is_empty()
            remaining = metal - hole
            assert remaining.count() == metal.count()
            for shape in list(shapes.each()):
                if not shape.is_text():
                    shape.delete()
            shapes.insert(remaining)
        for cell in donor.each_cell():
            cell.name = f'D05_ESD_{name}_'+cell.name
            for li in donor.layer_indices():
                for shape in cell.shapes(li).each():
                    if shape.is_text():
                        text=shape.text
                        text.string={'ASIG5V':name,'to_gate':internal[name],'VDD':'VCC','VSS':'VSS'}.get(text.string,text.string)
                        shape.text=text
        cell = layout.create_cell(f'D05_ESD_{name}')
        cell.copy_tree(donor.top_cell())
        top.insert(kdb.DCellInstArray(cell.cell_index(),kdb.DTrans(cx,525)))
        # Original landings and their labels remain on the external pad side.
        li=layout.layer(46,0)
        cut=kdb.Region(kdb.DBox(cx-1.1,590,cx+1.1,592).to_itype(layout.dbu))
        remaining=kdb.Region(top.shapes(li))-cut
        top.shapes(li).clear()
        top.shapes(li).insert(remaining)
        # Step away from the existing M4 core rail near the RFN cell.
        asig=(cx+37.5,539.88)
        gate=(cx-33.55,541.35)
        for x,y,lo in [(cx,596,4),(cx,588,4),(*asig,2),(*gate,2)]:
            stack(x,y,lo,5)
        route((81,0),[(cx,596),(asig[0],596),asig])
        route((81,0),[(cx,588),(gate[0],588),gate])
        # Supply links use M2, independent of the signal M5 routing above.
        stack(cx-35.84,584.59,1,2)
        stack(cx-33.54,502.75,1,2)
        placements.append(dict(pin=name,protected_net=internal[name],origin_um=[cx,525],
                               series_resistor_ohm=87.5,diode_area_um2=400,diode_perimeter_um=160))
    route((36,0),[(116.66,584.59),(452.5,584.59),(452.5,600)])
    route((36,0),[(318.96,502.75),(30,502.75),(30,600)])
    # Keep only the five EV2 port labels. The internal labels become
    # spurious top ports under flat extraction. Audit their old locations
    # using the separate c5c414b probe coordinates.
    for cell in layout.each_cell():
        if cell != top:
            for li in layout.layer_indices():
                for shape in list(cell.shapes(li).each()):
                    if shape.is_text():
                        shape.delete()
    return placements


def protected_source(text):
    original='X0 RFP RFN VCC VOUT VSS VMID1 VMID2 N1 N2 RFEH_CORE'
    assert text.count(original)==1
    text=text.replace(original,'X0 RFP_CORE RFN_CORE VCC VOUT_CORE VSS VMID1 VMID2 N1 N2 RFEH_CORE\n'+
        '\n'.join(f'XESD_{p} VCC {p}_CORE {p} VSS D05_IO_SECONDARY_5P0' for p in ['RFP','RFN','VOUT']))
    # Device sizes come from the supplied cell's Magic generator metadata,
    # not a layout-extracted schematic. Its resistor is W=40 um, L=10 um;
    # the example Xschem symbol has the same aspect ratio but other dimensions.
    return text+'''\n* 5V secondary protection: supplied SSCS cell, 4x10um-square diodes.
.subckt D05_IO_SECONDARY_5P0 VDD to_gate ASIG5V VSS
D1 to_gate VDD diode_pd2nw_06v0 area=400p pj=160u
D2 VSS to_gate diode_nd2ps_06v0 area=400p pj=160u
R1 to_gate ASIG5V VDD ppolyf_u R=87.5 l=10u w=40u
.ends D05_IO_SECONDARY_5P0
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--secondary', type=Path)
    parser.add_argument('--source', type=Path)
    args = parser.parse_args()
    assert hashlib.sha256(args.input.read_bytes()).hexdigest()=='c4e1c9be496a65e8d999ac516c6916c25a9c8d331eac0e1977efa37e3b224e9f','Use the immutable 83ba9ee full-view GDS; never patch an already patched output'
    assert args.input.resolve()!=args.output.resolve(),'Keep the immutable input separate'
    layout = kdb.Layout()
    layout.read(str(args.input))
    report = fix_mim(layout)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.secondary:
        report['secondary_source_sha256']=hashlib.sha256(args.secondary.read_bytes()).hexdigest()
        report['secondary_protection']=add_secondary(layout,args.secondary)
        assert args.source
        args.output.with_suffix('.spice').write_text(protected_source(args.source.read_text()))
    layout.write(str(args.output))
    report['input_sha256']=hashlib.sha256(args.input.read_bytes()).hexdigest()
    report['output_sha256']=hashlib.sha256(args.output.read_bytes()).hexdigest()
    args.output.with_suffix('.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__ == '__main__':
    main()
