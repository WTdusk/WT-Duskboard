"""Check prototype filter stability and independent C++/FFT transfer agreement."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np

from prepare_hall_fdn_experiment import ROOT, RATE


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--experiment',type=Path,required=True)
    parser.add_argument('--output-name',default='numerical-check')
    args=parser.parse_args()
    folder=(ROOT/args.experiment).resolve()
    if not folder.is_relative_to((ROOT/'build/hall-fdn-prototype').resolve()):raise ValueError('Invalid experiment')
    model=json.loads((folder/'model-calibrated.json').read_text())
    worst_radius=0.;minimum_margin=1.
    for d in np.linspace(0,2,41):
        for t in np.linspace(0,2,41):
            di,ti=min(int(d),1),min(int(t),1);df,tf=d-di,t-ti
            eq=np.zeros((8,5))
            for a in range(2):
                for b in range(2):
                    eq+=(df if a else 1-df)*(tf if b else 1-tf)*np.array(model['states'][(di+a)*3+ti+b]['eq'])
            # Coefficients are converted to float by the real renderer.
            eq=eq.astype(np.float32).astype(np.float64)
            for c in eq:
                radius=float(max(abs(np.roots([1,c[3],c[4]]))))
                margin=float(min(1+c[3]+c[4],1-c[3]+c[4],1-c[4]))
                if not radius<1 or margin<=0:raise AssertionError('Unstable interpolated output filter')
                worst_radius=max(worst_radius,radius);minimum_margin=min(minimum_margin,margin)
    if Path(args.output_name).name!=args.output_name or args.output_name in ('.','..'):raise ValueError('Invalid output name')
    directory=folder/args.output_name
    directory.mkdir(exist_ok=False)
    executable=ROOT/'build/Release/PedalHallPrototype.exe'
    state=model['states'][4]
    values=[]
    for name,eq in [('flat',None),('eq',state['eq'])]:
        copy={**state}
        if eq is None:copy.pop('eq',None)
        path=directory/(name+'.json');path.write_text(json.dumps({'states':[copy]})+'\n')
        output=directory/(name+'.f32')
        subprocess.run([str(executable),'impulse',str(path),'0','24',str(output)],check=True)
        try:values.append(np.fromfile(output,dtype='<f4').reshape(-1,4).astype(np.float64))
        finally:output.unlink(missing_ok=True)
    flat,actual=values
    # Independent frequency-domain application, padded to prevent circular aliasing.
    size=1 << (2*len(flat)-1).bit_length()
    z=np.exp(-2j*np.pi*np.fft.rfftfreq(size))
    response=np.ones(len(z),dtype=complex)
    for c in np.array(state['eq'],dtype=np.float32):
        response*=(c[0]+c[1]*z+c[2]*z*z)/(1+c[3]*z+c[4]*z*z)
    expected=np.fft.irfft(np.fft.rfft(flat,n=size,axis=0)*response[:,None],n=size,axis=0)[:len(flat)]
    relative=float(np.sqrt(np.sum((actual-expected)**2)/np.sum(expected**2)))
    if relative>.005:raise AssertionError(f'Filter transfer mismatch: {relative}')
    # The old three-state default impulses remain a regression oracle for flat EQ.
    baseline_path=ROOT/'build/hall-fdn-prototype/impulse-0.f32'
    baseline_error=None
    legacy_hashes_verified=0
    if baseline_path.exists():
        baseline=np.fromfile(baseline_path,dtype='<f4')
        output=directory/'legacy.f32'
        subprocess.run([str(executable),'impulse',str(ROOT/'build/hall-fdn-prototype/model.json'),'0',str(len(baseline)//4/RATE),str(output)],check=True)
        try:current=np.fromfile(output,dtype='<f4')
        finally:output.unlink(missing_ok=True)
        baseline_error=float(np.max(abs(current-baseline)))
        if baseline_error!=0:raise AssertionError('Legacy FDN changed')
    legacy_root=ROOT/'build/hall-fdn-prototype'
    hash_manifest=legacy_root/'legacy-impulse-hashes.json'
    if hash_manifest.exists():
        saved=json.loads(hash_manifest.read_text())
        legacy_model=legacy_root/'model.json'
        if hashlib.sha256(legacy_model.read_bytes()).hexdigest()!=saved['model_sha256']:raise AssertionError('Legacy model changed')
        for row in saved['impulses']:
            output=directory/f'legacy-{row["index"]}.f32'
            subprocess.run([str(executable),'impulse',str(legacy_model),str(row['index']),str(row['frames']/RATE),str(output)],check=True)
            try:
                samples=np.fromfile(output,dtype='<f4')
                samples[samples==0]=0 # Identity biquads may canonicalize signed zero.
                digest=hashlib.sha256(samples.tobytes()).hexdigest()
            finally:output.unlink(missing_ok=True)
            if digest!=row['sha256']:raise AssertionError('Legacy impulse hash changed')
            legacy_hashes_verified+=1
    report={'interpolation_positions':1681,'max_pole_radius':worst_radius,'minimum_stability_margin':minimum_margin,
            'cpp_vs_fft_relative_rms_error':relative,'legacy_max_sample_error':baseline_error,'legacy_hashes_verified':legacy_hashes_verified}
    (directory/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__': main()
