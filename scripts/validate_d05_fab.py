"""Validate a D05 fab-feedback candidate against schematic and physical contracts.

The commercial fab deck is unavailable. Public DRC/LVS, explicit feedback
geometry checks and negative controls cannot replace chip-level foundry reruns.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

import klayout.db as kdb
import klayout.rdb as rdb
from prepare_d05_v88 import klayout_source, ports
from d05_source_contract import check_capacitors, check_dimensions
PINNED = 'b3eb7dd810646bf8f6b570626cee62048a799c9f'

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from slot_adapter import SlotSpec
from prepare_d05_ev2 import labelled_clusters


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def reg(layout,cell,pair):
    return kdb.Region(cell.begin_shapes_rec(layout.layer(*pair))).merged()


def feedback_geometry(gds):
    layout=kdb.Layout();layout.read(str(gds));top=layout.top_cell()
    ft=reg(layout,top,(75,0));m5=reg(layout,top,(81,0))
    uncovered=ft-m5
    assert uncovered.is_empty(),'M5 must cover every FuseTop'
    if ft.space_check(round(.6/layout.dbu)).count():
        raise ValueError('FuseTop spacing below MIMTM.6 minimum 0.6um')
    wide=m5.interacting(ft)
    # Compare each connected top-electrode polygon against other conductors.
    # This also covers wide electrodes joined by narrow routing branches.
    for polygon in wide.each():
        own=kdb.Region(polygon)
        bad=own.separation_check(m5-own,round(.6/layout.dbu))
        if bad.count():
            raise ValueError(f'Wide-M5 clearance below 0.6um: {bad.count()}')
    return dict(fusetop_plates=ft.count(),uncovered_fusetop_area_um2=uncovered.area()*layout.dbu**2,
                wide_electrode_spacing_violations=0,minimum_wide_electrode_spacing_um=.6)


def physical_contract(gds,source,baseline):
    ly=kdb.Layout();ly.read(str(gds));top=ly.top_cell()
    old=kdb.Layout();old.read(str(baseline));ot=old.top_cell()
    assert ly.dbu==.001 and len(ly.top_cells())==1 and top.name=='D05_Gelochip'
    assert top.dbbox()==kdb.DBox(0,0,1005,605)
    assert all('$' not in c.name and c.name.startswith('D05_') for c in ly.each_cell())
    for pair in [(75,0),(117,5),(117,10)]:
        assert (reg(ly,top,pair)^reg(old,ot,pair)).is_empty(),f'Capacitor plate/marker changed: {pair}'
    for pair in [(22,0),(21,0),(204,0),(30,0),(31,0),(32,0),(33,0)]:
        assert (reg(old,ot,pair)-reg(ly,top,pair)).is_empty(),f'Original FEOL removed: {pair}'
    # The organizer checks 30 um wide unslotted M1/M2. Use the first
    # (conservative) width filter before any contact or via exclusions.
    for number in (34,36):
        sheet=reg(ly,top,(number,0))
        assert sheet.sized(0,-15000,2).sized(-15000,0,2).is_empty(),f'Wide sheet on {number}/0'
    spec=SlotSpec(ROOT/'Tapeout/D05.def.v8-8.tgz','EV2')
    probes=json.loads((ROOT/'scripts/d05_internal_probes.json').read_text())
    clusters,(flat,ft,l2n,layers)=labelled_clusters(gds,probes)
    assert all(len(x)==1 for x in clusters.values()),'Split labelled net'
    for name in ['RFP','RFN','VOUT']:
        assert clusters[name].isdisjoint(clusters[name+'_CORE']),'Protection resistor bypassed'
    # Each resistor sits in its own N-well. Trace the N+ tap contacts
    # to the external VCC rail independently of the resistor extractor.
    wells=reg(ly,top,(21,0))
    bodies=reg(ly,top,(110,5)) & reg(ly,top,(30,0))
    taps=reg(ly,top,(22,0)) & reg(ly,top,(32,0)) & reg(ly,top,(33,0))
    resistor_wells=wells.interacting(bodies)
    assert resistor_wells.count()==3 and (bodies-resistor_wells).is_empty()
    tap_counts=[]
    for well in resistor_wells.each():
        contacts=taps & kdb.Region(well)
        assert not contacts.is_empty()
        for contact in contacts.each():
            point=contact.bbox().center().to_dtype(ly.dbu)
            net=l2n.probe_net(layers['met1'],point)
            assert net and net.cluster_id in clusters['VCC'], 'Wrong resistor well supply'
        tap_counts.append(contacts.count())
    for name,pin in spec.pins.items():
        for rect in pin['rects']:
            b=kdb.DBox(*rect)
            assert (kdb.Region(b.to_itype(ly.dbu))-reg(ly,top,(36,0))).is_empty()
            n=l2n.probe_net(layers['met2'],b.center())
            assert n and n.cluster_id in clusters[name],f'Wrong net on {name}'
    text=source.read_text()
    assert ports(text,'D05_Gelochip')==['RFN','RFP','VCC','VOUT','VSS']
    for name in ['RFP','RFN','VOUT']:
        assert f'XESD_{name} VCC {name}_CORE {name} VSS D05_IO_SECONDARY_5P0' in text
    assert 'X0 RFP_CORE RFN_CORE VCC VOUT_CORE VSS VMID1 VMID2 N1 N2 RFEH_CORE' in text
    assert 'D1 to_gate VDD diode_pd2nw_06v0 area=400p pj=160u' in text
    assert 'D2 VSS to_gate diode_nd2ps_06v0 area=400p pj=160u' in text
    assert 'R1 to_gate ASIG5V VDD ppolyf_u R=87.5 l=10u w=40u' in text
    cap=check_capacitors(text,gds,{p+'_CORE':p for p in ['RFP','RFN','VOUT']},probes)
    return dict(gds_sha256=sha(gds),source_sha256=sha(source),cells=ly.cells(),
                interface='EV2, 1005x605um, 1nm DBU, exact five ports and 36 DEF rectangles',
                resistor_well_VCC_contacts=tap_counts,original_FEOL_preserved=True,all_fusetop_and_capacitor_markers_unchanged=True,
                pad_and_protected_metal_nets_separate=True,
                dimensional_parameters_checked=len(check_dimensions(text)),ordered_capacitors=cap,
                feedback_geometry=feedback_geometry(gds))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for flag in ['gds','source','baseline','out','deck']:
        parser.add_argument('--'+flag,type=Path,required=True)
    parser.add_argument('--klayout',required=True)
    args=parser.parse_args()
    args.out=args.out.resolve();args.out.mkdir(parents=True,exist_ok=True)
    args.gds=args.gds.resolve();args.source=args.source.resolve()
    report=physical_contract(args.gds,args.source,args.baseline)
    deck=args.deck.resolve()
    assert subprocess.check_output(['git','-C',str(deck),'rev-parse','HEAD'],text=True).strip()==PINNED
    assert not subprocess.check_output(['git','-C',str(deck),'status','--porcelain','--untracked-files=no'],text=True).strip()
    scratch=args.out.parent/'portable-fossi'
    shutil.copytree(deck/'klayout',scratch,dirs_exist_ok=True)
    master=scratch/'drc/gf180mcu.drc'
    # Windows Ruby globbing needs forward slashes. Never edit rule bodies.
    old_glob="Dir[File.join(__dir__, 'rule_decks', '*.{rb}')]"
    new_glob="Dir[File.join(__dir__.tr(92.chr, '/'), 'rule_decks', '*.rb')]"
    assert old_glob in master.read_text(encoding='utf8')
    master.write_text(master.read_text(encoding='utf8').replace(old_glob,new_glob),encoding='utf8')
    source=args.out/'reference_native.spice'
    native=klayout_source(args.source.read_text()).replace('cap_mim_2f0_m4m5_noshield','cap_mim_2f0fF')
    native=re.sub(r'\barea=','A=',native,flags=re.I)
    native=re.sub(r'\bpj=','P=',native,flags=re.I)
    source.write_text(native)
    wrong=args.out/'wrong_pad.spice'
    wrong.write_text(native.replace('XESD_RFP VCC RFP_CORE RFP VSS','XESD_RFP VCC RFP_CORE RFN VSS'))
    assert wrong.read_text()!=native
    bridge=args.out/'bypassed_resistor.gds'
    bl=kdb.Layout();bl.read(str(args.gds))
    bl.top_cell().shapes(bl.layer(46,0)).insert(kdb.DBox(151.5,588,153.5,594).to_itype(bl.dbu))
    bl.write(str(bridge))
    try:
        physical_contract(bridge,args.source,args.baseline)
    except (AssertionError,ValueError):
        report['negative_geometry_bypass_rejected']=True
    else:
        raise AssertionError('Direct pad-to-core bypass was accepted')
    common=dict(topcell='D05_Gelochip',metal_level='5LM',metal_top='11K',mim_option='B',thr=2,run_mode='flat')
    wrong_bulk=args.out/'wrong_bulk.spice'
    wrong_bulk.write_text(native.replace('ASIG5V VDD ppolyf_u','ASIG5V VSS ppolyf_u'))
    assert wrong_bulk.read_text()!=native
    jobs=[(name,master,dict(input=args.gds,report=args.out/f'{name}.lyrdb',
                            workers=1,threads=2,decks=selection))
          for name,selection in [('drc','all,-density,-antenna'),('antenna','antenna')]]
    for name,gds,sch in [('lvs',args.gds,source),('wrong_pad_lvs',args.gds,wrong),
                         ('wrong_bulk_lvs',args.gds,wrong_bulk),('bypass_lvs',bridge,source)]:
        jobs.append((name,scratch/'lvs/gf180mcu.lvs',dict(input=gds,schematic=sch,report=args.out/f'{name}.lvsdb',target_netlist=args.out/f'{name}.cir',mim_cap=2,poly_res='1K',combine='true',spice_net_names='true')))
    def run(job):
        name,runset,opts=job;cmd=[args.klayout,'-b','-r',str(runset)]
        for key,value in (common|opts).items():
            cmd+=['-rd',f'{key}={value.as_posix() if isinstance(value,Path) else value}']
        with (args.out/f'{name}.log').open('w') as log:
            status=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT).returncode
        text=(args.out/f'{name}.log').read_text(encoding='utf8',errors='replace')
        result=dict(exit_code=status,input_sha256=sha(opts['input']))
        if name in ['drc','antenna']:
            assert 'DRC RESULT:' in text and ('MSLOT1.1' in text if name=='drc' else 'ANT.' in text)
            db=rdb.ReportDatabase();db.load(str(opts['report']));result['violations']=db.num_items()
            result['categories']={c.name():c.num_items() for c in db.each_category() if c.num_items()}
        else:
            result['match']=status==0 and 'INFO : Congratulations! Netlists match.' in text and "Netlists don't match" not in text
        print(name,result,flush=True)
        return name,result
    with ThreadPoolExecutor(max_workers=2) as pool:
        report['checks']=dict(pool.map(run,jobs))
    report.update(deck_commit=PINNED,scope='Standalone public DRC/antenna/LVS and explicit feedback contracts. Commercial fab deck, integrated fill and RF/performance closure remain separate requirements.')
    (args.out/'validation.json').write_text(json.dumps(report,indent=2)+'\n')
    assert all(x['exit_code']==0 for x in report['checks'].values())
    assert report['checks']['drc']['violations']==0 and report['checks']['antenna']['violations']==0
    assert report['checks']['lvs']['match']
    assert not report['checks']['wrong_bulk_lvs']['match']
    assert not report['checks']['wrong_pad_lvs']['match'] and not report['checks']['bypass_lvs']['match']


if __name__=='__main__':
    main()
