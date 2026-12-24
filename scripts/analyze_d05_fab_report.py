"""Map global fab markers to the actual D05 instance, including mirroring."""
import argparse
from collections import Counter
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import klayout.db as kdb


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gds',type=Path,required=True)
    parser.add_argument('--report',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    ly=kdb.Layout();ly.read(str(args.gds));target=ly.cell('D05_Gelochip')
    assert target is not None
    instances=[]
    def walk(cell,trans):
        if cell==target:
            instances.append(trans)
            return
        if target.cell_index() not in set(cell.called_cells()):
            return
        for inst in cell.each_inst():
            walk(inst.cell,trans*inst.dcplx_trans)
    walk(ly.top_cell(),kdb.DCplxTrans())
    assert len(instances)==1
    trans=instances[0];box=target.dbbox().transformed(trans)
    data=gzip.decompress(args.report.read_bytes())
    root=ET.fromstring(data);items=root.find('items')
    counts=Counter();other=Counter();local=[]
    for item in items:
        value=item.findtext('./values/value');assert value.startswith('polygon: ')
        numbers=list(map(float,re.findall(r'-?\d+(?:\.\d+)?',value.split(':',1)[1])))
        polygon=kdb.DPolygon([kdb.DPoint(*numbers[i:i+2]) for i in range(0,len(numbers),2)])
        rule=item.findtext('category').strip("'")
        if box.contains(polygon.bbox().center()):
            pb=polygon.bbox()
            assert box.left<=pb.left and box.bottom<=pb.bottom and box.right>=pb.right and box.top>=pb.top,'Marker straddles D05 boundary; manual attribution required'
            counts[rule]+=1
            copy=deepcopy(item)
            copy.find('cell').text='D05_Gelochip'
            copy.find('./values/value').text='polygon: '+polygon.transformed(trans.inverted()).to_s()
            local.append(copy)
        else:
            other[rule]+=1
    items.clear();items.extend(local)
    root.find('top-cell').text='D05_Gelochip'
    root.find('./cells/cell/name').text='D05_Gelochip'
    root.find('description').text='Historical v8-10 fab failures localized to D05; not a rerun of the corrected design.'
    ET.ElementTree(root).write(args.out/'original_fab_D05_local.lyrdb',encoding='utf-8',xml_declaration=True)
    result=dict(integrated_gds_sha256=hashlib.sha256(args.gds.read_bytes()).hexdigest(),
                report_sha256=hashlib.sha256(args.report.read_bytes()).hexdigest(),
                actual_D05_transform=str(trans),actual_D05_bbox_um=[box.left,box.bottom,box.right,box.top],
                D05_errors=dict(counts),D05_total=sum(counts.values()),other_projects_errors=dict(other),
                other_projects_total=sum(other.values()),total=sum(counts.values())+sum(other.values()),
                source='https://github.com/sscs-ose/sscs-chipathon-2026/issues/210#issuecomment-8021250629')
    (args.out/'fab_marker_ownership.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
