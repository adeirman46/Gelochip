"""Fail closed on a D05 review candidate that lacks electrical/fab closure.

--for-review checks physical evidence only and explicitly reports open release
blockers. Without it, every release condition is mandatory.
"""
import argparse
import hashlib
import json
from pathlib import Path


def assess(folder):
    manifest=json.loads((folder/'manifest.json').read_text())
    for entry in manifest['files']:
        path=(folder/entry['path']).resolve()
        assert path.is_relative_to(folder.resolve()) and path.is_file()
        assert hashlib.sha256(path.read_bytes()).hexdigest()==entry['sha256'],f'File/hash mismatch: {path.name}'
    checks=json.loads((folder/'verification/validation.json').read_text())
    gds=next(e for e in manifest['files'] if e['path']=='D05_Gelochip.gds')
    source=next(e for e in manifest['files'] if e['path']=='D05_Gelochip_source.spice')
    assert checks['gds_sha256']==gds['sha256'] and checks['source_sha256']==source['sha256']
    results=checks['checks']
    assert all(r['exit_code']==0 for r in results.values())
    assert results['drc']['violations']==results['antenna']['violations']==0
    assert results['lvs']['match'] and not results['wrong_pad_lvs']['match'] and not results['bypass_lvs']['match']
    assert all(r['input_sha256']==gds['sha256'] for name,r in results.items() if name!='bypass_lvs')
    assert not results['wrong_bulk_lvs']['match']
    assert len(checks['resistor_well_VCC_contacts']) == 3 and min(checks['resistor_well_VCC_contacts']) > 0
    blockers=[]
    for key in ['electrical_validation','commercial_fab_DRC','chip_level_LVS_and_refill']:
        record=manifest[key]
        if record.get('status')!='pass' or record.get('gds_sha256')!=gds['sha256'] or record.get('source_sha256')!=source['sha256']:
            blockers.append(key+': '+record.get('reason','exact-file passing evidence missing'))
    return dict(physical_review_ready=True,release_ready=not blockers,release_blockers=blockers)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--for-review',action='store_true')
    args=p.parse_args();result=assess(args.folder)
    print(json.dumps(result,indent=2))
    if not args.for_review and not result['release_ready']:
        raise SystemExit(2)


if __name__=='__main__':
    main()
