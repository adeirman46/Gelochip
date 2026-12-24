"""Compare baseline and protected shuttle sources with official GF180 models.

Schematic transient only: no PEX, primary pad model or matching-network loss.
The declared matched-source voltage gain is an explicit scenario, not a claim
that a physical matching network has been designed for the protected input.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import hashlib
from pathlib import Path
import re
import subprocess


def simulation_source(raw, native_model_names=False):
    lines=[]
    for line in raw.splitlines():
        f=line.split()
        if f and f[0].upper().startswith('X') and len(f)>5 and f[5] in ['nfet_03v3','pfet_03v3']:
            # Use primitive MOS instances so explicit multiplicity is retained;
            # the upstream fets_mm wrapper does not forward its m parameter.
            f[0]='M'+f[0][1:]
            if not native_model_names:
                f[5]={'nfet_03v3':'nmos_3p3','pfet_03v3':'pmos_3p3'}[f[5]]
            line=' '.join(f)
        elif f and f[0].upper().startswith('C'):
            assert f[3]=='$[mim_2p0fF]'
            from d05_source_contract import length_m
            p=dict(x.split('=') for x in f[4:])
            line=' '.join(f[:3])+f' {length_m(p["l"])*length_m(p["w"])*2e-3:.12g}'
        elif f and f[0].upper().startswith('D'):
            if not native_model_names:
                line=line.replace('diode_pd2nw_06v0','pn_6p0').replace('diode_nd2ps_06v0','np_6p0')
        elif f and f[0].upper().startswith('R'):
            # The three-terminal LVS resistor's well terminal is not a DC
            # conduction terminal. Parasitic bulk capacitance needs later PEX.
            assert f[4]=='ppolyf_u'
            line=' '.join(f[:3])+' 87.5'
        lines.append(line)
    return '\n'.join(lines)+'\n'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline',type=Path,required=True)
    parser.add_argument('--candidate',type=Path,required=True)
    parser.add_argument('--models',type=Path,required=True)
    parser.add_argument('--ngspice',required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    models=args.models.resolve()
    native_names=bool(re.search(r'(?im)^\s*\.model\s+nfet_03v3\.',(models/'sm141064.ngspice').read_text()))
    def run(job):
        name,path,gain=job
        deck=args.out/f'{name}.spice'
        prefix=f'''D05 schematic protection regression {name}
.include "{(models/'design.ngspice').as_posix()}"
.lib "{(models/'sm141064.ngspice').as_posix()}" typical
.lib "{(models/'sm141064.ngspice').as_posix()}" diode_typical
.temp 27
.options reltol=1e-3 method=gear itl4=100 gmin=1e-9
VSP sp 0 SIN(0 {0.31622776601683794*gain} 30Meg)
VSN sn 0 SIN(0 {-0.31622776601683794*gain} 30Meg)
RSP sp RFP 25
RSN sn RFN 25
XHARV RFN RFP VCC VOUT 0 D05_Gelochip
RLOAD VOUT 0 30k
.tran 0.5n 40u 0 0.5n
.measure tran VOUT_AVG AVG v(VOUT) from=30u to=40u
.measure tran VCC_AVG AVG v(VCC) from=30u to=40u
'''
        deck.write_text(prefix+simulation_source(path.read_text(),native_names)+'\n.end\n')
        log=args.out/f'{name}.log'
        try:
            done=subprocess.run([args.ngspice,'-b','-o',str(log.resolve()),str(deck.resolve())],cwd=models,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=60)
            code=done.returncode
        except subprocess.TimeoutExpired:
            code=None
        text=log.read_text(errors='replace')
        vals={k.lower():float(v) for k,v in re.findall(r'(?im)^(vout_avg|vcc_avg)\s*=\s*([-+\deE.]+)',text)}
        record=dict(exit_code=code,source_voltage_gain=gain,measurements=vals,
                    status='pass' if code==0 and len(vals)==2 else ('blocked_timeout' if code is None else 'blocked_convergence'),
                    source_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        print(name,record,flush=True)
        return name,record
    jobs=[(name+'_'+scenario,path,gain) for name,path in [('baseline',args.baseline),('protected',args.candidate)] for scenario,gain in [('unmatched',1),('gain_3p55',3.55)]]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=dict(pool.map(run,jobs))
    report=dict(scope='Schematic TT/27C, 30MHz, 30kohm, 25ohm per source. No primary pads, PEX or matching-network losses.',
                solver_options='reltol=1e-3 method=gear itl4=100 gmin=1e-9; 0.5ns max step',
                diode_mapping=('Maintained upstream native device names; area and perimeter unchanged' if native_names else 'Archived upstream: diode_nd2ps_06v0/diode_pd2nw_06v0 -> np_6p0/pn_6p0, area and perimeter unchanged'),
                simulator=subprocess.check_output([args.ngspice,'--version-small'],text=True).strip(),
                model_commit=subprocess.check_output(['git','-C',str(models),'rev-parse','HEAD'],text=True).strip(),
                results=results)
    (args.out/'simulation.json').write_text(json.dumps(report,indent=2)+'\n')
    assert all(x['exit_code']==0 and len(x['measurements'])==2 for x in results.values()),'Simulation failed'


if __name__=='__main__':
    main()
