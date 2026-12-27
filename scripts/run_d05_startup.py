"""Run protected TT startup using a separate junction for sidewall charge at 27 C."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess

from simulate_d05_protection import simulation_source

REV = 'aacc04cc30ed119baaa616dff266cca7006dc3d6'


def split_charge(raw, library):
    # TLEVC=1 references 27 C. RS uses TREF=25 C and area in square meters.
    # Keep area capacitance and sidewall leakage in the native level-3 device.
    # Implement only Cjp*perimeter via the continuous area junction equation.
    for index, kind, node, resistance, cj, vj, grading in [
        (1, 'pd2nw', 'to_gate VDD', .50168, 1.4649e-10, .5, .056777),
        (2, 'nd2ps', 'VSS to_gate', .5001, 1.33e-10, .48, .01),
    ]:
        model = f'diode_{kind}_06v0'
        pattern = rf'(?im)^\.model[ \t]+{model}\b.*(?:\n\+.*)*'
        match = re.search(pattern, library)
        if not match:
            raise ValueError(model)
        block = match.group()
        for param in ('rs', 'cjsw|cjp'):
            block, count = re.subn(rf"(?i)\b(?:{param})\s*=\s*'[^']+'", param.split('|')[-1]+'=0',block)
            assert count == 1
        library = library[:match.start()] + block + library[match.end():]
        a, b = node.split()
        original = f'D{index} {node} {model} area=400p pj=160u'
        assert raw.count(original) == 1
        raw = raw.replace(original, f'Rj{index} {a} j{index} {resistance}\n'
                          f'D{index} j{index} {b} {model} area=400p pj=160u\n'
                          f'Dsw{index} j{index} {b} sw{index}')
        raw += f'.model sw{index} d(is=1e-30 cjo={cj*160e-6:.12g} vj={vj} m={grading} fc=.5 tnom=27)\n'
    return raw, library


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ['models','ngspice','out','source']:
        parser.add_argument('--'+key, type=Path, required=True)
    args=parser.parse_args()
    models=args.models.resolve()
    out=args.out.resolve()
    out.mkdir(exist_ok=True,parents=True)
    exe=args.ngspice.resolve()
    if out == models:
        raise ValueError('Use a separate scratch directory')
    (out/'startup.json').unlink(missing_ok=True)
    assert subprocess.check_output(['git','-C',models,'rev-parse','HEAD'],text=True).strip()==REV
    assert not subprocess.check_output(['git','-C',models,'status','--porcelain','--untracked-files=no'])
    lib=models/'sm141064.ngspice'
    source=simulation_source(args.source.read_text(),True)
    split, edited=split_charge(source,lib.read_text())
    local=out/'split.lib'
    include = ".lib 'sm141064.ngspice' dio"
    assert include in edited
    local.write_text(edited.replace(include, f".lib '{local.as_posix()}' dio"))
    def run(job):
        freq,gain,step,reference=job
        name=f'rf{freq}_gain{gain}_step{step}'+('_native' if reference else '')
        end,start=('0.8','0.6') if reference else ('40','30')
        amp=.31622776601683794*gain
        deck=out/(name+'.cir')
        log=out/(name+'.log')
        deck.write_text(f"""D05 {name}
.include "{(models/'design.ngspice').as_posix()}"
.lib "{lib.as_posix()}" typical
.lib "{(lib if reference else local).as_posix()}" diode_typical
.temp 27
.options reltol=1e-3 method=gear itl4=100 gmin=1e-9
VSP sp 0 SIN(0 {amp} {freq}Meg)
VSN sn 0 SIN(0 {-amp} {freq}Meg)
RSP sp RFP 25
RSN sn RFN 25
XHARV RFN RFP VCC VOUT 0 D05_Gelochip
RLOAD VOUT 0 30k
.save v(vout) v(vcc)
.tran {step}n {end}u 0 {step}n
.measure tran vout_avg AVG v(VOUT) from={start}u to={end}u
.measure tran vcc_avg AVG v(VCC) from={start}u to={end}u
.measure tran early_out AVG v(VOUT) from=0.6u to=0.8u
.measure tran early_vcc AVG v(VCC) from=0.6u to=0.8u
{source if reference else split}
.control
set num_threads=1
run
quit
.endc
.end
""")
        log.unlink(missing_ok=True)
        subprocess.run([exe,'-b','-o',log,deck],cwd=models,capture_output=True,timeout=300,check=True,
                       env={**os.environ, "OMP_THREAD_LIMIT": "1"})
        text=log.read_text()
        if "ngspice-47 done" not in text:
            raise RuntimeError(name+" requires a completed ngspice 47 run")
        vals={k:float(v) for k,v in re.findall(r'(?m)^(vout_avg|vcc_avg|early_out|early_vcc)\s*=\s*([-+\deE.]+)',text)}
        duration = re.search(r'(?m)^vout_avg.*?to=\s*([-+\deE.]+)',text)
        if not duration or float(duration[1]) < float(end)*1e-6 - 1e-12:
            raise RuntimeError(name+' did not reach its requested measurement window')
        if len(vals)!=4 or not all(map(math.isfinite,vals.values())) or re.search('aborted|Error:|Timestep too small',text,re.I):
            raise RuntimeError(name+' failed: '+text[-600:])
        print(name,vals,flush=True)
        return name,vals
    jobs=[(30,3.55,.5,True)]+[(f,g,.5,False) for g in (3.55,1) for f in (30,45,60)]+[(30,3.55,.25,False)]
    with ThreadPoolExecutor(3) as pool:
        results=dict(pool.map(run,jobs))
    base=results['rf30_gain3.55_step0.5']
    for key in ['early_out','early_vcc']:
        assert abs(base[key]-results['rf30_gain3.55_step0.5_native'][key])<.002
    for key in ['vout_avg','vcc_avg']:
        assert abs(base[key]-results['rf30_gain3.55_step0.25'][key])<.005
    report=dict(source_sha256=hashlib.sha256(args.source.read_bytes()).hexdigest(),model_commit=REV,
                simulator='ngspice-47',
                scope='TT 27 C schematic only, 30 kohm, 25 ohm per side, ideal drive. Split sidewall charge approximation. Voltages in V. Native reference stops at 0.8 us. Other runs average 30-40 us. Early averages 0.6-0.8 us.',
                results=results)
    (out/'startup.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    main()
