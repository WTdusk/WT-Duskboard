"""Compare the calibrated Hall prototype on a fresh musical input and interpolated settings.

Runs serialized and pinned to one available CPU. Full matrices and float renders
are temporary; final WAV pairs share a gain, with no independent normalization.
"""
import argparse
import ctypes
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

import numpy as np

from prepare_hall_fdn_experiment import ROOT, ARCHIVE, RATE, DECAY_AXIS, TONE_AXIS, parse_wav
from analyse_hall_fdn_experiment import write_audition, band_energy, db_ratio
from calibrate_hall_fdn import metrics


def pin_cpu():
    if not hasattr(ctypes,'windll'): return None
    kernel=ctypes.windll.kernel32
    kernel.GetCurrentProcess.restype=ctypes.c_void_p
    handle=kernel.GetCurrentProcess()
    mask,system=ctypes.c_size_t(),ctypes.c_size_t()
    kernel.GetProcessAffinityMask.argtypes=[ctypes.c_void_p,ctypes.POINTER(ctypes.c_size_t),ctypes.POINTER(ctypes.c_size_t)]
    kernel.SetProcessAffinityMask.argtypes=[ctypes.c_void_p,ctypes.c_size_t]
    if not kernel.GetProcessAffinityMask(handle,ctypes.byref(mask),ctypes.byref(system)): raise OSError('CPU affinity query failed')
    selected=mask.value & -mask.value
    if not kernel.SetProcessAffinityMask(handle,selected): raise OSError('CPU affinity pin failed')
    return selected


def input_audio():
    # Frozen independently of the impulse fit. Unequal stereo, bass, broadband
    # attacks, sustained detuned tones and a long quiet tail expose coloration.
    rng=np.random.default_rng(381792)
    audio=np.zeros((RATE*96,2),dtype=np.float32)
    for start,freq,duration in [(0.,82.407,2.7),(2.4,110.,1.8),(4.2,246.942,2.1),(6.6,391.995,.21),(7.,329.628,.17),(7.5,196.,3.)]:
        t=np.arange(round(duration*RATE))/RATE
        for channel in range(2):
            note=sum(np.sin(2*np.pi*freq*h*(1+channel*.0009)*t+rng.uniform(-.1,.1))*np.exp(-t*(.7+.19*h))/h**1.35 for h in range(1,13))
            note+=rng.normal(0,.2,len(t))*np.exp(-t*80)
            note*=np.minimum(1,t/.002)*np.minimum(1,(duration-t)/.025)
            offset=round(start*RATE)
            audio[offset:offset+len(t),channel]+=note*(.8 if channel else 1.)
    audio*=.18/np.max(abs(audio))
    return audio


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--experiment',type=Path,required=True)
    args=parser.parse_args()
    folder=(ROOT/args.experiment).resolve()
    if not folder.is_relative_to((ROOT/'build/hall-fdn-prototype').resolve()): raise ValueError('Invalid experiment')
    result=folder/'validation'
    result.mkdir(exist_ok=False)
    cpu=pin_cpu()
    model=json.loads((folder/'model-calibrated.json').read_text())
    calibration=json.loads((folder/'calibration-report.json').read_text())
    delay=calibration['delay_samples']
    full={**model,'states':[],'early_samples':0}
    temporary=[]
    source_digest=hashlib.sha256((folder/'model-calibrated.json').read_bytes()).hexdigest()
    report={'model_sha256':source_digest,'cpu_affinity_mask':cpu,'sample_rate':RATE,'block_size':128,
            'input_seed':381792,'input_seconds':96,'note':'Impulse fit held fixed before musical comparison. Reference is captured full IR, not a fresh original-plugin render. CPU numbers are offline, single-core, not DAW guarantees.', 'jobs':[]}
    inputpath=result/'input.f32'
    try:
        with zipfile.ZipFile(ARCHIVE) as archive:
            manifest={r['file']:r for r in json.loads(archive.read('_archive_manifest.json'))['files']}
            for di in range(3):
                for ti in range(3):
                    key=f't08_d{di}_t{ti}_s0.wav';blob=archive.read(key)
                    if hashlib.sha256(blob).hexdigest()!=manifest[key]['sha256']: raise ValueError('Source hash mismatch')
                    matrix,_=parse_wav(blob)
                    name=f'temporary-full-d{di}-t{ti}.wav'
                    path=folder/name
                    if path.exists():raise FileExistsError(path)
                    path.write_bytes(blob)
                    temporary.append(path)
                    full['states'].append({'t60':[2.]*4,'output':[1.]*4,'ir_file':name})
                    full['early_samples']=max(full['early_samples'],len(matrix))
        fullpath=folder/'model-validation-full.json';fullpath.write_text(json.dumps(full,indent=2)+'\n')
        signal=input_audio();signal.astype('<f4').tofile(inputpath)
        write_audition(result/'dry.wav',signal,1.)
        jobs=json.loads((folder/'jobs-grid.json').read_text())['jobs']
        jobs[-1]['id']='hall_sweep'
        for di in range(2):
            for ti in range(2):
                jobs.append({'id':f'hall_mid_d{di}_t{ti}','decay':float((DECAY_AXIS[di]+DECAY_AXIS[di+1])/2),
                             'tone':float((TONE_AXIS[ti]+TONE_AXIS[ti+1])/2),'fdn_enabled':True,'fdn_delay_samples':delay})
        executable=ROOT/'build/Release/PedalHallPrototype.exe'
        for index,job in enumerate(jobs):
            audio=[];perf=[]
            for kind,config in [('full',fullpath),('hybrid',folder/'model-calibrated.json')]:
                jobpath=result/'current-job.json'
                jobpath.write_text(json.dumps({'jobs':[{**job,'fdn_enabled':kind=='hybrid'}]})+'\n')
                dest=result/f'temporary-render-{index}-{kind}'
                subprocess.run([str(executable),'render',str(config),str(jobpath),str(inputpath),str(dest)],check=True)
                output=dest/(job['id']+'.f32')
                try: audio.append(np.fromfile(output,dtype='<f4').reshape(-1,2))
                finally:output.unlink(missing_ok=True)
                perf.append(json.loads((dest/'report.json').read_text())['jobs'][0])
                (dest/'report.json').unlink();dest.rmdir()
            reference,candidate=audio
            measured=metrics(reference,candidate)
            # A musical signal is not an impulse: its rises cannot estimate T60,
            # and its first 100–300 ms are not an isolated IR transition test.
            for key in ('reference_t60','candidate_t60','transition_energy_error_db'):
                measured.pop(key,None)
            measured['band_energy_error_db']=[float(db_ratio(b,a)) for a,b in zip(band_energy(reference),band_energy(candidate))]
            measured['reference_side_mid_db']=float(db_ratio(np.sum((reference[:,0]-reference[:,1])**2),np.sum((reference[:,0]+reference[:,1])**2)))
            measured['candidate_side_mid_db']=float(db_ratio(np.sum((candidate[:,0]-candidate[:,1])**2),np.sum((candidate[:,0]+candidate[:,1])**2)))
            measured['candidate_peak']=float(np.max(abs(candidate)))
            measured['candidate_max_sample_step']=float(np.max(abs(np.diff(candidate,axis=0))))
            report['jobs'].append({'job':job,'metrics':measured,'cpu':{'full':perf[0],'hybrid':perf[1]}})
            if index in (4,8,9):
                scale=min(1.,.95/max(float(np.max(abs(reference))),float(np.max(abs(candidate))),1e-12))
                for kind,output in [('full',reference),('hybrid',candidate)]:
                    write_audition(result/(job['id']+'-'+kind+'.wav'),output,scale)
            (result/'report.json').write_text(json.dumps(report,indent=2)+'\n')
            print(f'{job["id"]}: energy={measured["energy_error_db"]:+.2f} dB, spectral MAE={measured["audible_spectrum_mean_abs_db"]:.2f} dB, active-envelope MAE={measured["active_50ms_envelope_mean_abs_db"]:.2f} dB',flush=True)
        if hashlib.sha256((folder/'model-calibrated.json').read_bytes()).hexdigest()!=source_digest:raise ValueError('Model changed during validation')
    finally:
        for path in temporary:path.unlink(missing_ok=True)
        inputpath.unlink(missing_ok=True)
        (result/'current-job.json').unlink(missing_ok=True)
    print('Validation complete; full matrix copies and float renders removed.',flush=True)


if __name__=='__main__': main()
