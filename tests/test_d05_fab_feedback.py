"""Regress fab omissions that the old public-only DRC did not catch."""
from pathlib import Path
import subprocess
import sys

import klayout.db as kdb
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from prepare_d05_fab import fix_mim, add_secondary, protected_source
from validate_d05_fab import feedback_geometry, physical_contract
from check_d05_release import assess
from simulate_d05_protection import simulation_source


@pytest.fixture(scope='module')
def original(tmp_path_factory):
    folder=tmp_path_factory.mktemp('d05_original')
    for name,path in [('original.gds','Tapeout/gds/D05_Gelochip.gds'),('original.spice','Tapeout/netlist/D05_Gelochip_source.spice')]:
        (folder/name).write_bytes(subprocess.check_output(['git','show',f'83ba9ee:{path}'],cwd=ROOT))
    return folder


def test_old_handoff_fails_fusetop_coverage(original):
    with pytest.raises(AssertionError,match='cover every FuseTop'):
        feedback_geometry(original/'original.gds')


def test_mim_patch_preserves_plate_size_and_clears_feedback(original,tmp_path):
    layout=kdb.Layout();layout.read(str(original/'original.gds'))
    top=layout.top_cell();ft=layout.layer(75,0)
    before=kdb.Region(top.begin_shapes_rec(ft))
    fix_mim(layout)
    assert (before^kdb.Region(top.begin_shapes_rec(ft))).is_empty()
    out=tmp_path/'mim.gds';layout.write(str(out))
    assert feedback_geometry(out)['fusetop_plates']==34


def test_protection_has_real_series_isolation_and_rejects_bypass(original,tmp_path):
    layout=kdb.Layout();layout.read(str(original/'original.gds'));fix_mim(layout)
    add_secondary(layout,ROOT/'Tapeout/vendor/secondary_esd/secondary_ESD.gds')
    out=tmp_path/'protected.gds';layout.write(str(out))
    source=tmp_path/'protected.spice';source.write_text(protected_source((original/'original.spice').read_text()))
    result=physical_contract(out,source,original/'original.gds')
    assert result['pad_and_protected_metal_nets_separate']
    assert len(result['resistor_well_VCC_contacts'])==3
    assert 'R1 to_gate ASIG5V VDD ppolyf_u' in source.read_text()
    layout.top_cell().shapes(layout.layer(46,0)).insert(kdb.DBox(151.5,588,153.5,594).to_itype(layout.dbu))
    layout.write(str(out))
    with pytest.raises(AssertionError,match='resistor bypassed'):
        physical_contract(out,source,original/'original.gds')


def test_wrong_pad_reference_rejected(original,tmp_path):
    layout=kdb.Layout();layout.read(str(original/'original.gds'));fix_mim(layout)
    add_secondary(layout,ROOT/'Tapeout/vendor/secondary_esd/secondary_ESD.gds')
    out=tmp_path/'protected.gds';layout.write(str(out))
    text=protected_source((original/'original.spice').read_text())
    source=tmp_path/'wrong.spice';source.write_text(text.replace('XESD_RFP VCC RFP_CORE RFP VSS','XESD_RFP VCC RFP_CORE RFN VSS'))
    with pytest.raises(AssertionError):
        physical_contract(out,source,original/'original.gds')


def test_release_gate_stays_blocked_while_review_checks_pass():
    result=assess(ROOT/'Tapeout/review/fab-v8-10')
    assert result['physical_review_ready']
    assert not result['release_ready']
    assert len(result['release_blockers'])==3


def test_release_gate_detects_modified_gds(tmp_path):
    import json
    import shutil
    source=ROOT/'Tapeout/review/fab-v8-10'
    manifest=json.loads((source/'manifest.json').read_text())
    shutil.copyfile(source/'manifest.json',tmp_path/'manifest.json')
    for entry in manifest['files']:
        target=tmp_path/entry['path'];target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source/entry['path'],target)
    with (tmp_path/'D05_Gelochip.gds').open('ab') as stream:
        stream.write(b'changed')
    with pytest.raises(AssertionError,match='File/hash mismatch'):
        assess(tmp_path)


def test_simulation_translation_preserves_mos_multiplicity(original):
    translated=simulation_source((original/'original.spice').read_text())
    assert 'MA VDD1 VG1 VSS1 VB pmos_3p3 l=0.28u w=5.0u m=2' in translated
    assert 'CSTO01 VOUT VSS 1.4289858e-12' in translated
    native=simulation_source((original/'original.spice').read_text(),True)
    assert 'MA VDD1 VG1 VSS1 VB pfet_03v3 l=0.28u w=5.0u m=2' in native


def test_close_capacitor_plates_are_rejected(tmp_path):
    layout=kdb.Layout();layout.dbu=.001
    top=layout.create_cell('D05_Gelochip')
    for layer in [(75,0),(81,0)]:
        for box in [kdb.Box(0,0,5000,5000),kdb.Box(5500,0,10500,5000)]:
            top.shapes(layout.layer(*layer)).insert(box)
    path=tmp_path/'too_close.gds';layout.write(str(path))
    with pytest.raises(ValueError,match='FuseTop spacing'):
        feedback_geometry(path)


def test_selected_integration_inputs_match_verified_pair():
    import hashlib
    import json
    import yaml

    folder = ROOT / 'Tapeout/review/fab-v8-10'
    info = yaml.safe_load((ROOT / 'info.yaml').read_text())
    config = json.loads((ROOT / info['project']['lvs_config']).read_text())
    validation = json.loads((folder / 'verification/validation.json').read_text())
    startup = json.loads((folder / 'verification/electrical/startup.json').read_text())
    assert config['TOP_SOURCE'] == config['TOP_LAYOUT'] == info['tapeout']['top_cell'] == 'D05_Gelochip'
    assert config['LVS_SPICE_FILES'] == ['$UPRJ_ROOT/' + info['tapeout']['source_netlist']]
    assert config['LAYOUT_FILE'] == '$UPRJ_ROOT/' + info['tapeout']['gds_file']
    gds = ROOT / info['tapeout']['gds_file']
    source = ROOT / info['tapeout']['source_netlist']
    assert hashlib.sha256(gds.read_bytes()).hexdigest() == validation['gds_sha256'] == info['tapeout']['gds_sha256']
    assert hashlib.sha256(source.read_bytes()).hexdigest() == validation['source_sha256'] == startup['source_sha256']
    assert {p['name'] for p in info['pins'] if p.get('secondary_esd')} == {'RFP','RFN','VOUT'}
    for freq in (30,45,60):
        for gain in (1,3.55):
            name = f'rf{freq}_gain{gain}_step0.5'
            log = (folder / 'verification/electrical' / (name+'.log')).read_text()
            assert 'aborted' not in log and 'Timestep too small' not in log
            for key in ('vout_avg','vcc_avg'):
                line = next(line for line in log.splitlines() if line.startswith(key))
                assert float(line.split()[-1]) == 40e-6
                assert float(line.split()[2]) == startup['results'][name][key]


def test_esd_revision_only_removes_six_metal_rectangles():
    before=kdb.Layout()
    before.read_bytes(subprocess.check_output(['git','show','c5c414b:Tapeout/review/fab-v8-10/D05_Gelochip.gds'],cwd=ROOT))
    after=kdb.Layout()
    after.read(str(ROOT/'Tapeout/review/fab-v8-10/D05_Gelochip.gds'))
    for layer in set(before.layer_infos()+after.layer_infos()):
        def region(ly):
            return kdb.Region(ly.top_cell().begin_shapes_rec(ly.layer(layer))).merged()
        old,new=region(before),region(after)
        expected=kdb.Region()
        if layer.datatype==0 and layer.layer in (34,36):
            for x in (152500,252500,352500):
                box = (x-25000,537500,x+3500,540500) if layer.layer==34 else (x-24000,537000,x+12000,540000)
                expected.insert(kdb.Box(*box))
        assert (new-old).is_empty()
        assert ((old-new)^expected).is_empty(),str(layer)
