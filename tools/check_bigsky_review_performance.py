"""Paired old/new IR renders on one inherited CPU, with exact output comparison."""
import argparse
import ctypes
import hashlib
import json
import math
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'build/bigsky-review-performance'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUT)
    parser.add_argument('--before', type=Path, default=ROOT/'build/Release/PedalIRRender-before-bigsky-fixes.exe')
    parser.add_argument('--after', type=Path, default=ROOT/'build/Release/PedalIRRender.exe')
    parser.add_argument('--before-pack', type=Path, default=ROOT/'Pedal Pack/BigSky')
    parser.add_argument('--after-pack', type=Path, default=ROOT/'Pedal Pack/BigSky')
    parser.add_argument('--compare-algorithm', action='store_true', help='Measure differences in an intentionally different DSP path')
    parser.add_argument('--discard-audio', action='store_true', help='Remove temporary renders after exact comparison')
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(exist_ok=False)
    process_mask=ctypes.c_size_t();system_mask=ctypes.c_size_t()
    kernel=ctypes.windll.kernel32
    kernel.GetCurrentProcess.restype=ctypes.c_void_p
    process=kernel.GetCurrentProcess()
    kernel.GetProcessAffinityMask.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p]
    kernel.SetProcessAffinityMask.argtypes=[ctypes.c_void_p,ctypes.c_size_t]
    if not kernel.GetProcessAffinityMask(process,ctypes.byref(process_mask),ctypes.byref(system_mask)):
        raise RuntimeError('Cannot inspect CPU affinity')
    mask=process_mask.value & -process_mask.value
    if not kernel.SetProcessAffinityMask(process,mask): raise RuntimeError('Cannot pin paired runs')
    supplied=out/'input.f32'
    supplied.write_bytes((ROOT/'build/bigsky-acceptance-listening/input.f32').read_bytes()[:48000*8*8])
    packs=[args.before_pack.resolve(),args.after_pack.resolve()]
    banks=[pack/'ir/bank.json' for pack in packs]
    bank=json.loads(banks[0].read_text())
    binaries=[args.before.resolve(),args.after.resolve()]
    results=[]
    for repeat,types in enumerate([list(range(12)),[1,4,5,8]]):
        jobs=[]
        for t in types:
            d,s,tone,mod=bank['types'][t]['defaults']
            for sweep in [False,True]:
                jobs.append(dict(id=f't{t}_'+('sweep' if sweep else 'static'),type=t,decay=d,tone=tone,secondary=s,mod=mod,sweep=sweep))
        config=out/f'jobs-{repeat}.json';config.write_text(json.dumps(dict(jobs=jobs)))
        runs={}
        # Reverse the second pair to reduce a simple order/warmup bias.
        for variant in ([0,1] if repeat==0 else [1,0]):
            dest=out/f'pair{repeat}-{variant}'
            command=[str(binaries[variant]),str(packs[variant]),
                     str(banks[variant]),str(dest),str(supplied),str(config)]
            with (out/f'pair{repeat}-{variant}.log').open('w') as log:
                subprocess.run(command,check=True,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
            runs[variant]=dest
            print(f'Completed pair {repeat}, variant {variant}',flush=True)
        reports=[json.loads((runs[v]/'report.json').read_text())['types'] for v in [0,1]]
        if any(len(report) != len(jobs) for report in reports):
            raise RuntimeError('Missing benchmark jobs')
        for before,after in zip(*reports):
            name=before['job']['id']
            if before['job'] != after['job'] or before['allocations'] or after['allocations']:
                raise RuntimeError('Unmatched jobs or callback allocation: '+name)
            hashes=[hashlib.sha256((runs[v]/(name+'.f32')).read_bytes()).hexdigest() for v in [0,1]]
            exact=hashes[0]==hashes[1]
            if not exact and not args.compare_algorithm: raise RuntimeError('Audio changed: '+name)
            result=dict(pair=repeat,job=name,bit_exact=exact,before_ms=before['mean_block_ms'],
                        after_ms=after['mean_block_ms'],before_max_ms=before['max_block_ms'],
                        after_max_ms=after['max_block_ms'],allocations=after['allocations'],
                        before_load_seconds=before['load_seconds'],after_load_seconds=after['load_seconds'])
            if args.compare_algorithm:
                result.update(before_sha256=hashes[0],after_sha256=hashes[1],
                              energy_error_db=10*math.log10(after['energy']/before['energy']))
            else:
                result['sha256']=hashes[0]
            results.append(result)
        if args.discard_audio:
            for run in runs.values():
                for job in jobs:
                    (run/(job['id']+'.f32')).unlink()
    report=dict(cpu_mask=mask,seconds_per_job=8,block_samples=128,results=results,
                limitation='Local paired observations on one CPU; no guarantee for all DAWs or machines.')
    (out/'comparison.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2),flush=True)


if __name__=='__main__': main()
