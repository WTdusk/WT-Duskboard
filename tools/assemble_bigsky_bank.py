"""Assemble measured development assets, preserving capture provenance and limits.

This does not publish a runtime pack. Non-converged tails remain visible in the
report and must be resolved before a production delivery is approved.
"""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from analyse_bigsky_ir import read_wav


def assemble(jobs_path, output):
    config=json.loads(jobs_path.read_text(encoding='utf-8-sig'))
    root=jobs_path.parent
    captures=root/config['output']
    bank=dict(version=1,sample_rate=48000,matrix_channels='LL,RL,LR,RR',
              fidelity='prototype',types=config['types'],states=[],limitations=[])
    for job in config['jobs']:
        report=json.loads((captures/(job['id']+'.json')).read_text(encoding='utf-8-sig'))
        if report['job']!=job: raise ValueError(f'Capture settings differ: {job["id"]}')
        path=captures/(job['id']+'.wav')
        # Decode and inspect every matrix, rather than trusting filenames/counts.
        sr,audio=read_wav(path)
        if sr!=48000 or audio.shape!=(report['samples'],4): raise ValueError('Matrix shape mismatch')
        parts=job['id'].split('_')
        bank['states'].append(dict(type=job['type'],d=int(parts[1][1:]),t=int(parts[2][1:]),s=int(parts[3][1:]),
                                   file=path.relative_to(root).as_posix(),samples=report['samples'],
                                   sha256=hashlib.file_digest(path.open('rb'),'sha256').hexdigest(),
                                   tail_converged=report['tail_converged']))
        if not report['tail_converged']: bank['limitations'].append(job['id']+': tail did not reach -70 dB within 120 s')
    calibrations=[]
    for t in bank['types']:
        index=t['index']
        if index in (4,5): continue
        folder=root/'bigsky-predelay-capture'
        _,reference=read_wav(folder/f'cal_t{index:02d}_p0.wav')
        delays=[0.]
        for point in (1,2):
            _,signal=read_wav(folder/f'cal_t{index:02d}_p{point}.wav')
            length=1<<(len(reference)+len(signal)-1).bit_length()
            x=np.fft.rfft(reference,length,axis=0);y=np.fft.rfft(signal,length,axis=0)
            correlation=np.fft.irfft(np.sum(y*np.conj(x),axis=1),length)
            lag=int(np.argmax(correlation[:96001]))
            n=min(len(reference),len(signal)-lag)
            residual=float(np.sum((signal[lag:lag+n]-reference[:n])**2)/max(np.sum(signal**2),1e-30))
            delays.append(lag/48.)
            calibrations.append(dict(type=index,position=point*.5,delay_ms=lag/48.,residual_db=float(10*np.log10(max(residual,1e-40)))))
        t['predelay_ms']=delays
    output.write_text(json.dumps(bank,indent=2)+'\n',encoding='utf-8')
    (output.parent/'bigsky-predelay-analysis.json').write_text(json.dumps(calibrations,indent=2)+'\n',encoding='utf-8')
    print(f'{len(bank["states"])} inspected stereo matrices; {len(bank["limitations"])} unresolved tail limits')
    for c in calibrations: print(c)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('jobs',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args();assemble(args.jobs,args.output)
