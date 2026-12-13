"""Fit an isolated Hall prototype from verified archive matrices, never the runtime Bank.

Requires NumPy and build/Release/PedalHallPrototype.exe. Only one temporary
four-channel impulse is retained at a time; archive matrices stay in memory.
"""
import argparse
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

import numpy as np

from prepare_hall_fdn_experiment import ROOT, ARCHIVE, RATE, DECAY_AXIS, TONE_AXIS, parse_wav, write_wav

FREQUENCIES = np.geomspace(40, 18000, 96)
PEAKS = [90, 250, 700, 1800, 4500, 10000]


def sos(values):
    """Six broad peaking filters and two lowpasses; normalized b0,b1,b2,a1,a2."""
    sections = []
    for freq, db in zip(PEAKS, values[1:7]):
        a = 10 ** (db / 40)
        w = 2 * np.pi * freq / RATE
        alpha = np.sin(w) / 1.4
        c = np.cos(w)
        sections.append(np.array([1 + alpha*a, -2*c, 1-alpha*a, -2*c, 1-alpha/a]) / (1+alpha/a))
    w = 2*np.pi*np.exp(values[7])/RATE
    c, alpha = np.cos(w), np.sin(w)/np.sqrt(2)
    lp = np.array([(1-c)/2, 1-c, (1-c)/2, -2*c, 1-alpha]) / (1+alpha)
    sections.extend([lp.copy(), lp.copy()])
    sections[0][:3] *= 10 ** (values[0]/20)
    return np.array(sections)


def response_db(sections, frequencies=FREQUENCIES):
    z = np.exp(-2j*np.pi*frequencies/RATE)
    h = np.ones(len(z), dtype=complex)
    for b0,b1,b2,a1,a2 in sections:
        h *= (b0+b1*z+b2*z*z)/(1+a1*z+a2*z*z)
    return 20*np.log10(np.maximum(abs(h), 1e-12))


def spectrum(audio):
    size, hop = 16384, 8192
    power = np.zeros(size//2+1)
    window = np.hanning(size)[:, None]
    padded = np.pad(audio, ((0, max(0, size-len(audio))), (0,0)))
    for start in range(0, len(padded)-size+1, hop):
        fft = np.fft.rfft(padded[start:start+size]*window, axis=0)
        power += (abs(fft)**2).sum(axis=1)
    hz = np.fft.rfftfreq(size, 1/RATE)
    return np.array([np.mean(power[(hz >= f/2**(1/6)) & (hz <= f*2**(1/6))])
                     for f in FREQUENCIES])


def fit_eq(target, raw):
    a, b = spectrum(target), spectrum(raw)
    floor = max(a.max(), b.max())*1e-9
    wanted = np.clip(10*np.log10(np.maximum(a,floor)/np.maximum(b,floor)), -72, 30)
    weights = np.clip(a/max(a.max(), 1e-30), .001, 1)**.15
    lower = np.array([-48]+[-24]*6+[np.log(600)])
    upper = np.array([24]+[24]*6+[np.log(22000)])
    p = np.array([np.median(wanted)]+[0.]*6+[np.log(7000)])
    # Damped finite-difference Gauss-Newton; no SciPy dependency.
    def residual(x):
        return np.r_[(response_db(sos(x))-wanted)*weights, x[1:7]*.06]
    loss = float(np.sum(residual(p)**2))
    damping = .1
    for _ in range(100):
        r = residual(p)
        jac = np.column_stack([(residual(p+np.eye(8)[i]*1e-3)-r)/1e-3 for i in range(8)])
        step = np.linalg.solve(jac.T@jac+damping*np.eye(8), -jac.T@r)
        candidate = np.clip(p+step, lower, upper)
        trial = float(np.sum(residual(candidate)**2))
        if trial < loss:
            p, loss, damping = candidate, trial, max(1e-6,damping*.5)
        else:
            damping *= 4
        if np.max(abs(step)) < 1e-5:
            break
    return sos(p), {'parameters':p.tolist(), 'weighted_rms_db':float(np.sqrt(loss/len(wanted))),
                    'frequencies_hz':FREQUENCIES.tolist(), 'target_correction_db':wanted.tolist()}


def decay_times(audio):
    frame, hop = 4800, 4800
    window = np.hanning(frame)[:,None]
    hz = np.fft.rfftfreq(frame, 1/RATE)
    masks = [(hz>=lo)&(hz<hi) for lo,hi in [(0,250),(250,1000),(1000,5000),(5000,24001)]]
    rows = []
    for start in range(0,len(audio)-frame+1,hop):
        power = (abs(np.fft.rfft(audio[start:start+frame]*window,axis=0))**2).sum(axis=1)
        rows.append([power[m].sum() for m in masks])
    power = np.asarray(rows)
    times = (np.arange(len(rows))+.5)*hop/RATE
    values=[]
    for band in range(4):
        db = 10*np.log10(np.maximum(power[:,band],1e-30)/max(power[:,band].max(),1e-30))
        use = (times>.25)&(db<-5)&(db>-25)
        if use.sum()<4:
            use=(times>.1)&(db<-3)&(db>-35)
        slope = float(np.polyfit(times[use],db[use],1)[0]) if use.sum()>=3 else -60
        values.append(float(np.clip(-60/min(slope,-.5),.1,120)))
    return np.array(values)


def metrics(reference, hybrid):
    a,b=spectrum(reference),spectrum(hybrid)
    audible=a>a.max()*1e-6
    db=10*np.log10(np.maximum(b,1e-30)/np.maximum(a,1e-30))
    def ratio(x,y): return float(10*np.log10(max(np.sum(x*x),1e-30)/max(np.sum(y*y),1e-30)))
    frame=2400
    n=min(len(reference),len(hybrid))//frame
    channels=reference.shape[1]
    ar=np.mean(reference[:n*frame].reshape(n,frame,channels)**2,axis=(1,2))
    br=np.mean(hybrid[:n*frame].reshape(n,frame,channels)**2,axis=(1,2))
    active=ar>ar.max()*1e-6
    return {'energy_error_db':ratio(hybrid,reference),
            'audible_spectrum_mean_abs_db':float(np.mean(abs(db[audible]))),
            'audible_spectrum_p90_abs_db':float(np.percentile(abs(db[audible]),90)),
            'active_50ms_envelope_mean_abs_db':float(np.mean(abs(10*np.log10(np.maximum(br[active],1e-30)/ar[active])))),
            'reference_t60':decay_times(reference).tolist() if channels==4 else None,
            'candidate_t60':decay_times(hybrid).tolist() if channels==4 else None,
            'transition_energy_error_db':ratio(hybrid[4800:14400],reference[4800:14400]),
            'spectrum_error_db':db.tolist()}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--short-samples',type=int,default=8192)
    parser.add_argument('--shelf-damping',action='store_true')
    args=parser.parse_args()
    folder=(ROOT/args.output).resolve()
    base=(ROOT/'build/hall-fdn-prototype').resolve()
    if not folder.is_relative_to(base) or folder==base: raise ValueError('Output outside experiment root')
    folder.mkdir(exist_ok=False)
    count=args.short_samples
    if not 4096<=count<=24000: raise ValueError('Short length must be 4096..24000')
    fade=count//4
    delay=count-fade-1493
    model={'early_samples':count,'decay_axis':DECAY_AXIS,'tone_axis':TONE_AXIS,'states':[]}
    report={'short_samples':count,'fade_samples':fade,'delay_samples':delay,'states':[],
            'method':'Archive impulse response fitting only; musical renders are validation, not optimization.',
            'full_bytes':0,'short_bytes':0}
    modelpath=folder/'model-calibrated.json'
    temp=folder/'temporary-impulse.f32'
    def impulse(index,duration):
        modelpath.write_text(json.dumps(model,indent=2)+'\n',encoding='utf-8')
        subprocess.run([str(ROOT/'build/Release/PedalHallPrototype.exe'),'impulse',str(modelpath),str(index),str(duration),str(temp)],check=True)
        try: return np.fromfile(temp,dtype='<f4').reshape(-1,4).astype(np.float64)
        finally: temp.unlink(missing_ok=True)
    with zipfile.ZipFile(ARCHIVE) as archive:
        manifest={r['file']:r for r in json.loads(archive.read('_archive_manifest.json'))['files']}
        for di in range(3):
            for ti in range(3):
                index=di*3+ti
                key=f't08_d{di}_t{ti}_s0.wav'
                blob=archive.read(key)
                sha=hashlib.sha256(blob).hexdigest()
                if sha!=manifest[key]['sha256'] or len(blob)!=manifest[key]['bytes']: raise ValueError('Archive mismatch')
                reference,_=parse_wav(blob)
                reference=reference.astype(np.float64)
                early=reference[:count].copy()
                early[-fade:]*=(.5+.5*np.cos(np.linspace(0,np.pi,fade)))[:,None]
                name=f'short_d{di}_t{ti}.wav'
                write_wav(folder/name,early.astype('<f4').tobytes())
                residual=reference.copy();residual[:count]-=early
                duration=len(reference)/RATE
                desired=decay_times(residual)
                # Output spectral fitting is separate from feedback decay calibration.
                state={'t60':desired.tolist(),'output':[1.]*4,'ir_file':name,'shelf_damping':args.shelf_damping}
                model['states'].append(state)
                trace=[]
                for iteration in range(3):
                    raw=impulse(index,duration)
                    actual=decay_times(raw)
                    trace.append({'t60_parameters':state['t60'],'measured_t60':actual.tolist()})
                    if iteration<2:
                        state['t60']=np.clip(np.array(state['t60'])*(desired/actual)**.65,.08,120).tolist()
                aligned=np.zeros_like(reference)
                aligned[delay:]=raw[:len(reference)-delay]
                sections,eqreport=fit_eq(residual,aligned)
                state['eq']=sections.tolist()
                actual=impulse(index,duration)
                candidate=np.zeros_like(reference);candidate[:count]=early
                candidate[delay:]+=actual[:len(reference)-delay]
                measured=metrics(reference,candidate)
                report['states'].append({'grid':[di,ti],'source_sha256':sha,'decay_calibration':trace,'eq_fit':eqreport,'metrics':measured})
                report['full_bytes']+=len(blob);report['short_bytes']+=(folder/name).stat().st_size
                (folder/'calibration-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
                print(f'd{di}_t{ti}: energy={measured["energy_error_db"]:+.2f} dB, spectral MAE={measured["audible_spectrum_mean_abs_db"]:.2f} dB, transition={measured["transition_energy_error_db"]:+.2f} dB',flush=True)
    jobs=[{'id':f'hall_d{di}_t{ti}','decay':d,'tone':t,'fdn_enabled':True,'fdn_delay_samples':delay}
          for di,d in enumerate(DECAY_AXIS) for ti,t in enumerate(TONE_AXIS)]
    jobs.append({'id':'hall_sweep','decay':.5,'tone':.5,'sweep':True,'fdn_enabled':True,'fdn_delay_samples':delay})
    (folder/'jobs-grid.json').write_text(json.dumps({'jobs':jobs},indent=2)+'\n',encoding='utf-8')
    (folder/'jobs-default.json').write_text(json.dumps({'jobs':[{**jobs[4],'id':'hall_default'}]},indent=2)+'\n',encoding='utf-8')
    print('Calibration complete; validate with the C++ renderer and an independent musical input.',flush=True)


if __name__=='__main__': main()
