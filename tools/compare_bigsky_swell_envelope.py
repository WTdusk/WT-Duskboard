"""Compare measured early-attack candidates through the same fixed Swell IR.

No gain fitting. Both recipes have a 0.6 s characteristic rise; the cascade
matches the measured quadratic early attack rather than a one-pole onset.
Validation material used to choose a recipe is no longer a final holdout.
"""
import argparse
import json
from pathlib import Path
import numpy as np
from analyse_bigsky_ir import read_wav


def render(root, bank_file, reference, output):
    output.mkdir(exist_ok=False)
    bank=json.loads(bank_file.read_text(encoding='utf-8'))
    state=next(s for s in bank['states'] if s['type']==11 and s['d']==1 and s['t']==1)
    _,h=read_wav(root/state['file'])
    sr,x=read_wav(reference/'input.wav');_,truth=read_wav(reference/'source/11.wav')
    size=1<<(len(x)+len(h)-1).bit_length()
    mid=.5*(x[:,0]+x[:,1])
    spectra=np.fft.rfft(h,size,axis=0)
    report=[]
    for name in ['gate_one_pole_600ms','trigger_cascade_300ms']:
        triggered=name=='trigger_cascade_300ms'
        detector=0.;first=second=1. if triggered else 0.;previous=False
        shaped=np.zeros_like(x)
        for i in range(len(x)):
            amplitude=abs(mid[i]) if triggered else max(abs(x[i,0]),abs(x[i,1]))
            detector+=(amplitude-detector)*(.02 if amplitude>detector else .002)
            gate=detector>1e-4
            if triggered:
                if gate and not previous:first=second=0.
                first+=(1-first)/14400;second+=(first-second)/14400
                gain=second
            else:
                first+=(float(gate)-first)*(1/28800 if gate>first else 1/480)
                gain=first
            previous=gate
            shaped[i]=x[i]*gain
        source=np.fft.rfft(shaped,size,axis=0)
        result=np.column_stack((
            np.fft.irfft(source[:,0]*spectra[:,0]+source[:,1]*spectra[:,2],size)[:len(x)],
            np.fft.irfft(source[:,0]*spectra[:,1]+source[:,1]*spectra[:,3],size)[:len(x)]))
        np.asarray(result,dtype='<f4').tofile(output/(name+'.f32'))
        parts=[]
        for label,a,b in [('tone',0,5),('quiet_multisine',5,9),('loud_multisine',9,13),('noise_bursts',13,17),('tail',17,24)]:
            ref=truth[a*sr:b*sr];test=result[a*sr:b*sr]
            energy=max(float(np.sum(ref**2)),1e-40)
            db=lambda v:float(10*np.log10(max(float(v),1e-40)))
            parts.append(dict(section=label,energy_error_db=db(np.sum(test**2)/energy),residual_db=db(np.sum((test-ref)**2)/energy)))
        report.append(dict(recipe=name,sections=parts))
        print(name,parts,flush=True)
    (output/'report.json').write_text(json.dumps(dict(note=__doc__,recipes=report),indent=2)+chr(10),encoding='utf-8')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for field in ['root','bank','reference','output']:p.add_argument(field,type=Path)
    a=p.parse_args();render(a.root,a.bank,a.reference,a.output)
