"""Experimental time-domain confidence window for noisy MLS identification.

This does not certify a tail: it discards portions indistinguishable from the
late identification floor. Original derived responses are retained unchanged.
"""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from analyse_bigsky_ir import read_wav
from identify_bigsky_mls import write_matrix


def denoise(source, output):
    output.mkdir(exist_ok=False)
    reports = []
    originals = json.loads((source/'identification.json').read_text())
    trusted = []
    measurements = {}
    for original in originals:
        _, matrix = read_wav(source/(original['id']+'.wav'))
        paths = [matrix[:,0]-matrix[:,2],matrix[:,3]-matrix[:,1]]
        lag = int(np.argmax(np.abs(paths[0])))
        if lag != int(np.argmax(np.abs(paths[1]))):
            raise ValueError('Swell side-path delays disagree')
        values = [float(p[lag]) for p in paths]
        contamination = [float(max(0,np.sum(p*p)-v*v)/max(v*v,1e-30)) for p,v in zip(paths,values)]
        measurements[original['id']] = dict(delay_samples=lag,gains=values,residual_energy_ratio=contamination)
        if max(contamination)<1e-5:
            trusted.append((lag,*values))
    if len(trusted)<3 or len({r[0] for r in trusted})!=1:
        raise ValueError('Insufficient clean measurements of deterministic Swell path')
    lag = trusted[0][0]
    gains = [float(np.median([r[c+1] for r in trusted])) for c in range(2)]
    if any(g<=0 or g>4 for g in gains):
        raise ValueError('Invalid measured Swell gain')
    for original in originals:
        key = original['id']
        sr, x = read_wav(source/(key+'.wav'))
        # Swell's deterministic stereo side path is not identification noise.
        # Remove it before estimating the wet confidence and restore it without
        # attenuation afterwards. Windowing the original matrix changed this
        # measured gain with Decay/Tone and left a negative residual when the
        # runtime subtracted the original direct coefficient.
        if measurements[key]['delay_samples'] != lag:
            raise ValueError('Swell path delay changed across states')
        x[lag,0] -= gains[0]
        x[lag,3] -= gains[1]
        # Wet columns have the same excitation after removing the side path.
        # Their tiny differences are identification noise, not stereo detail.
        wet_l = (x[:,0]+x[:,2])*.5
        wet_r = (x[:,1]+x[:,3])*.5
        x = np.column_stack((wet_l,wet_r,wet_l,wet_r))
        window = 960
        count = len(x)//window
        energy = np.sum(x[:count*window].reshape(count, window, 4)**2, axis=(1, 2))
        floor = float(np.median(energy[count*3//4:]))
        # Use a smooth confidence weight and require ten consecutive windows
        # below the noise criterion before cutting the response.
        confidence = np.clip((energy/floor-1.15)/.85, 0, 1)
        last = count
        for i in range(15, count-10):
            if np.all(energy[i:i+10] < floor*1.3):
                last = i+1
                break
        weights = np.interp(np.arange(last*window), np.arange(count)*window+window/2, confidence)
        signal = x[:last*window]*weights[:, None]
        fade = min(2400, len(signal))
        signal[-fade:] *= np.linspace(1, 0, fade)[:, None]
        if lag >= len(signal):
            raise ValueError('Confidence window removed deterministic side path')
        signal[lag,0] += gains[0]
        signal[lag,3] += gains[1]
        path = output/(key+'.wav')
        write_matrix(path, signal, sr)
        report = dict(id=key, samples=len(signal), noise_window_energy=floor,
                      retained_seconds=len(signal)/sr, source_sha256=original['sha256'],
                      direct_path=dict(delay_samples=lag,gains=gains),
                      raw_side_measurement=measurements[key],
                      sha256=hashlib.file_digest(path.open('rb'), 'sha256').hexdigest(),
                      limitation='Prototype confidence window removes unidentifiable tail; not a measured convergence result')
        reports.append(report)
        print(key, report['retained_seconds'], flush=True)
    (output/'identification.json').write_text(json.dumps(reports, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path);p.add_argument('output', type=Path)
    args = p.parse_args();denoise(args.source, args.output)
