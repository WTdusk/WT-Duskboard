"""Source-only calibration signals; never label these independent validation.

Common controls only. Antiphase alone tests the untriggered state. A mid note
over a continuous side carrier reveals the triggered envelope; the untriggered
result must never be interpreted as a permanently bypassed stereo side path.
"""
import argparse
import json
import struct
from pathlib import Path
import numpy as np
from analyse_bigsky_ir import read_wav


def write_signal(root, signal, jobs, segments):
    root.mkdir(exist_ok=False)
    audio = np.asarray(signal, dtype='<f4').tobytes()
    (root/'input.f32').write_bytes(audio)
    fmt = struct.pack('<HHIIHH', 3, 2, 48000, 384000, 8, 32)
    payload = b'WAVEfmt '+struct.pack('<I', 16)+fmt+b'data'+struct.pack('<I', len(audio))+audio
    (root/'input.wav').write_bytes(b'RIFF'+struct.pack('<I', len(payload))+payload)
    (root/'jobs.json').write_text(json.dumps(dict(input='input.wav', output='source',
        purpose='dynamic calibration, not holdout validation', jobs=jobs), indent=2)+'\n', encoding='utf-8')
    (root/'segments.json').write_text(json.dumps(segments, indent=2)+'\n', encoding='utf-8')


def prepare_swell(root, polarity='antiphase', decay=None, tone=None, grid=None):
    signal = np.zeros((48000*44, 2))
    segments = []
    # Three levels, two pitches, two durations, long/short retrigger gaps.
    for i, (amplitude, frequency, duration) in enumerate([
            (.02, 223, 2), (.1, 223, 2), (.2, 223, 2), (.1, 997, 2),
            (.1, 223, .2), (.1, 223, .2), (.1, 223, .2), (.1, 223, 4)]):
        start = [0, 5, 10, 15, 20, 20.6, 21.2, 26][i]
        t = np.arange(round(duration*48000))/48000
        ramp = np.minimum(1, t/.005)*np.minimum(1, (duration-t)/.005)
        x = amplitude*ramp*np.sin(2*np.pi*frequency*t)
        signal[round(start*48000):round(start*48000)+len(x), 0] = x
        signal[round(start*48000):round(start*48000)+len(x), 1] = x*dict(antiphase=-1,mono=1,left=0)[polarity]
        segments.append(dict(start=start, duration=duration, amplitude=amplitude, frequency=frequency))
    jobs=[dict(id='swell_'+polarity, type=11)]
    if grid:
        bank=json.loads(grid.read_text(encoding='utf-8'))
        typ=bank['types'][11]
        jobs=[dict(id=f'swell_{polarity}_d{d}_t{t}',type=11,decay=dv,tone=tv)
              for d,dv in enumerate(typ['decay']) for t,tv in enumerate(typ['tone'])]
    for job in jobs:
        if decay is not None: job['decay']=decay
        if tone is not None: job['tone']=tone
    write_signal(root, signal, jobs, segments)


def prepare_mod(root):
    # Different steady pitches isolate frequency spreading and stereo motion.
    signal = np.zeros((48000*32, 2))
    t = np.arange(48000*24)/48000
    ramp = np.minimum(1, t/.01)*np.minimum(1, (24-t)/.01)
    signal[:len(t), 0] = .1*ramp*np.sin(2*np.pi*997*t)
    signal[:len(t), 1] = .1*ramp*np.sin(2*np.pi*1511*t)
    jobs = [dict(id=f't{typ:02d}_m{m}', type=typ, mod=m/2) for typ in range(12) for m in range(3)]
    write_signal(root, signal, jobs, [dict(start=0, duration=24, purpose='steady stereo modulation')])


def prepare_trigger(root):
    # An antiphase carrier alone does not trigger the source. Mid notes at a
    # different pitch then reveal whether its side gain also follows attack.
    signal=np.zeros((48000*36,2));t=np.arange(len(signal))/48000
    side=.02*np.sin(2*np.pi*997*t)
    signal[:,0]=side;signal[:,1]=-side
    segments=[]
    for start,duration,amplitude in [(3,2,.1),(8,2,.02),(13,.2,.1),(13.6,.2,.1),(14.2,.2,.1),(20,4,.1),(29,2,.2)]:
        n=round(duration*48000);time=np.arange(n)/48000
        note=amplitude*np.sin(2*np.pi*223*time)*np.minimum(1,time/.005)*np.minimum(1,(duration-time)/.005)
        signal[round(start*48000):round(start*48000)+n]+=note[:,None]
        segments.append(dict(start=start,duration=duration,amplitude=amplitude))
    write_signal(root,signal,[dict(id='swell_trigger',type=11)],segments)


def analyse_trigger(root):
    sr,y=read_wav(root/'source/swell_trigger.wav')
    # Rectangular +/-64 Hz selection resolves the much slower 0.6 s attack.
    # Exclude the first/last 0.1 s of the whole file when interpreting the
    # acausal bandpass. Mid pitch 223 Hz and its low harmonics are outside it.
    spectrum=np.fft.rfft((y[:,0]-y[:,1])*.5)
    freq=np.fft.rfftfreq(len(y),1/sr)
    spectrum[np.abs(freq-997)>64]=0
    analytic=np.zeros(len(y),dtype=complex);analytic[:len(spectrum)]=2*spectrum
    envelope=np.abs(np.fft.ifft(analytic))/.02/1.6757733
    rows=[]
    for start in [0,3,8,13,13.6,14.2,20,29]:
        times=[.02,.05,.1,.15,.2,.3,.4,.6,.8,1.,1.5,1.9,2.2,2.5]
        values=[]
        for time in times:
            center=round((start+time)*sr)+742
            values.append(dict(offset=time,gain=float(np.median(envelope[center-120:center+120]))))
        rows.append(dict(start=start,measurements=values))
        print(start,[(r['offset'],round(r['gain'],5)) for r in values],flush=True)
    (root/'trigger-analysis.json').write_text(json.dumps(dict(note='Source side-carrier envelope under mid note triggers. Bandpass resolution about 16 ms; do not interpret fast release shape from this test.',segments=rows),indent=2),encoding='utf-8')
    np.asarray(envelope,dtype='<f4').tofile(root/'measured-side-envelope.f32')


def analyse_swell(root):
    sr, x = read_wav(root/'input.wav')
    delay = 742
    z = np.zeros(len(x)); z[delay:] = x[:-delay, 0]
    # Stationary direct path from nine independent MLS states. No gain fit.
    scale = 1.6757733
    jobs = []
    for job in json.loads((root/'jobs.json').read_text())['jobs']:
        _, y = read_wav(root/'source'/(job['id']+'.wav'))
        rows = []
        for segment in json.loads((root/'segments.json').read_text()):
            windows = []
            for offset in np.arange(.02, segment['duration']-.02, .02):
                a = round((segment['start']+offset)*sr)+delay
                b = a+round(.01*sr)
                den = float(np.dot(z[a:b], z[a:b]))
                gain = float(np.dot(z[a:b], y[a:b, 0]))/max(den, 1e-30)
                residual = float(np.linalg.norm(y[a:b, 0]-gain*z[a:b])/max(np.linalg.norm(y[a:b, 0]), 1e-20))
                common = float(np.linalg.norm(y[a:b, 0]+y[a:b, 1])/max(np.linalg.norm(y[a:b]), 1e-20))
                windows.append(dict(offset=float(offset), gain=gain/scale, residual=residual, common_ratio=common))
            rows.append(dict(**segment, windows=windows))
        windows=[w for r in rows for w in r['windows']]
        summary=dict(max_gain_error=max(abs(w['gain']-1) for w in windows),
                     max_residual=max(w['residual'] for w in windows),max_common_ratio=max(w['common_ratio'] for w in windows))
        summary['untriggered_side_validated']=summary['max_gain_error']<.02 and summary['max_residual']<.01 and summary['max_common_ratio']<.01
        jobs.append(dict(job=job,summary=summary,segments=rows))
        print(job['id'],summary,flush=True)
    (root/'attack-analysis.json').write_text(json.dumps(dict(note=__doc__, jobs=jobs), indent=2)+'\n', encoding='utf-8')


def analyse_mod(root):
    rows=[]
    for job in json.loads((root/'jobs.json').read_text())['jobs']:
        sr,y=read_wav(root/'source'/(job['id']+'.wav'))
        # After six seconds of excitation; exclude onset and end release.
        audio=y[6*sr:22*sr]
        spectrum=np.abs(np.fft.rfft(audio*np.hanning(len(audio))[:,None],axis=0))**2
        frequencies=np.fft.rfftfreq(len(audio),1/sr)
        bands=[]
        for pitch in [997,1511]:
            selected=np.abs(frequencies-pitch)<=30
            energy=np.sum(spectrum[selected],axis=1)
            distance=np.abs(frequencies[selected]-pitch)
            order=np.argsort(distance);cdf=np.cumsum(energy[order])/max(float(np.sum(energy)),1e-30)
            width=float(distance[order[np.searchsorted(cdf,.9)]])
            carrier=float(np.sum(energy[distance<=.25]))
            total=float(np.sum(energy))
            bands.append(dict(pitch_hz=pitch,carrier_energy=carrier,band_energy=total,
                              sideband_fraction=1-carrier/max(total,1e-30),radius_90pct_hz=width))
        rows.append(dict(job=job,bands=bands))
        print(job['id'],[(b['pitch_hz'],round(b['sideband_fraction'],3),b['radius_90pct_hz']) for b in bands],flush=True)
    result=dict(note='Calibration only. Spectral spreading in +/-30 Hz over seconds 6-22; includes amplitude modulation, diffusion and pitch movement. It does not uniquely identify a delay modulation algorithm.',jobs=rows)
    (root/'mod-analysis.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=['prepare-swell', 'prepare-mod', 'analyse-swell', 'analyse-mod','prepare-trigger','analyse-trigger'])
    p.add_argument('root', type=Path)
    p.add_argument('--polarity',choices=['antiphase','mono','left'],default='antiphase')
    p.add_argument('--decay',type=float)
    p.add_argument('--tone',type=float)
    p.add_argument('--grid',type=Path)
    a = p.parse_args()
    if a.mode=='prepare-swell': prepare_swell(a.root,a.polarity,a.decay,a.tone,a.grid)
    else: {'prepare-mod':prepare_mod, 'analyse-swell':analyse_swell, 'analyse-mod':analyse_mod,
           'prepare-trigger':prepare_trigger,'analyse-trigger':analyse_trigger}[a.mode](a.root)
