"""Assemble an explicitly experimental hybrid bank with Swell provenance.

Requires preserved MLS responses, derived confidence-window IRs and separate
MLS pre-delay calibration. Does not copy assets or publish a runtime pack.
"""
import argparse
import json
from pathlib import Path
import numpy as np
from analyse_bigsky_ir import read_wav


def prepare(root, output, windowed=None):
    bank=json.loads((root/'bigsky-bank.development.json').read_text(encoding='utf-8'))
    identified=windowed or root/'bigsky-swell-mls-windowed-preserved-v2'
    reports={v['id']:v for v in json.loads((identified/'identification.json').read_text())}
    dry=[]
    for state in bank['states']:
        if state['type']!=11: continue
        key=Path(state['file']).stem
        report=reports[key]
        _,matrix=read_wav(root/'bigsky-swell-mls-derived'/(key+'.wav'))
        left=matrix[:,0]-matrix[:,2];right=matrix[:,3]-matrix[:,1]
        lag=int(np.argmax(np.abs(left)))
        if lag!=int(np.argmax(np.abs(right))): raise ValueError('Different direct L/R delays')
        dry.append((lag,float(left[lag]),float(right[lag])))
        state.update(file=(identified/(key+'.wav')).relative_to(root).as_posix(),samples=report['samples'],
                     sha256=report['sha256'],tail_converged=False,identification='MLS with confidence window')
    if len(dry)!=9 or len({row[0] for row in dry})!=1: raise ValueError('Inconsistent direct path')
    typ=bank['types'][11]
    preserved=[r.get('direct_path') for r in reports.values()]
    if all(preserved):
        if any(d!=preserved[0] for d in preserved): raise ValueError('Inconsistent restored direct path')
        typ['direct_path']=preserved[0]
    else:
        typ['direct_path']=dict(delay_samples=dry[0][0],gains=[float(np.median([r[1] for r in dry])),float(np.median([r[2] for r in dry]))])
    _,reference=read_wav(root/'bigsky-swell-mls-derived/t11_d0_t0_s0.wav')
    spectrum=np.fft.rfft(reference[:,[1,2]],axis=0)
    delays=[0.]
    calibration=[]
    for i in range(2):
        _,test=read_wav(root/f'bigsky-swell-mls-predelay-derived/swell_predelay_{i}.wav')
        correlation=np.fft.irfft(np.sum(np.fft.rfft(test[:,[1,2]],axis=0)*np.conj(spectrum),axis=1),len(reference))
        lag=int(np.argmax(correlation[:96001]))
        delays.append(lag/48)
        calibration.append(dict(position=(i+1)*.5,delay_samples=lag,delay_ms=lag/48))
    if not 0<delays[1]<delays[2]<2000: raise ValueError('Invalid Swell pre-delay measurement')
    typ['predelay_ms']=delays
    bank['limitations'].extend(['Swell MLS confidence window discards unidentifiable tail; not measured convergence',
                               'Dynamic supplement is an approximation requiring listening validation'])
    bank['swell_identification']=dict(direct_measurements=dry,predelay_calibration=calibration)
    output.write_text(json.dumps(bank,indent=2)+'\n',encoding='utf-8')
    print('Swell direct path:',typ['direct_path'],'pre-delay:',delays)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--swell-window',type=Path)
    args=p.parse_args();prepare(args.root,args.output,args.swell_window)
