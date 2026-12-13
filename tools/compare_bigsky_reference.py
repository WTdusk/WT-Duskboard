"""Prepare independent stereo validation signals and compare aligned renders.

No gain fitting, time fitting or perceptual similarity claims. The source probe
removes only its reported 32-sample host latency. Both renders use factory
decay/tone/special controls, secondary=0, modulation=0 and full wet.
"""
import argparse
import json
import struct
from pathlib import Path
import numpy as np
from analyse_bigsky_ir import read_wav


def prepare(root):
    root.mkdir(exist_ok=False)
    rate = 48000
    signal = np.zeros((24*rate, 2))
    def segment(start, duration, amplitude, frequencies, noise=False):
        n = round(duration*rate)
        t = np.arange(n)/rate
        ramp = np.minimum(1, t/.01)*np.minimum(1, (duration-t)/.01)
        for c in range(2):
            if noise:
                value = np.random.default_rng(9721+c).normal(0, .25, n)
            else:
                value = sum(np.sin(2*np.pi*f*t+.19*k) for k, f in enumerate(frequencies[c]))/len(frequencies[c])
            signal[round(start*rate):round(start*rate)+n, c] = amplitude*ramp*value
    segment(0, 2, .15, [[220], [437]])
    segment(5, 2, .04, [[113, 379, 997, 3011], [167, 571, 1601, 4513]])
    segment(9, 2, .16, [[113, 379, 997, 3011], [167, 571, 1601, 4513]])
    for i in range(4):
        segment(13+i*.6, .2, .18, None, True)
    audio = np.asarray(signal, dtype='<f4').tobytes()
    (root/'input.f32').write_bytes(audio)
    fmt = struct.pack('<HHIIHH', 3, 2, rate, rate*8, 8, 32)
    payload = b'WAVEfmt '+struct.pack('<I', 16)+fmt+b'data'+struct.pack('<I', len(audio))+audio
    (root/'input.wav').write_bytes(b'RIFF'+struct.pack('<I', len(payload))+payload)
    (root/'jobs.json').write_text(json.dumps(dict(input='input.wav', output='source'), indent=2), encoding='utf-8')


def compare(root, render):
    sections = [('tone', 0, 5), ('quiet_multisine', 5, 9), ('loud_multisine', 9, 13), ('noise_bursts', 13, 17), ('tail', 17, 24)]
    result = dict(note=__doc__, types=[])
    for i in range(12):
        sr, ref = read_wav(root/'source'/f'{i}.wav')
        test = np.fromfile(render/f'{i}.f32', dtype='<f4').reshape(-1, 2)
        if test.shape != ref.shape:
            raise ValueError('Render lengths differ')
        parts = []
        for name, start, end in sections:
            a, b = ref[start*sr:end*sr], test[start*sr:end*sr]
            energy = float(np.sum(a*a))
            db = lambda x: float(10*np.log10(max(float(x), 1e-40)))
            parts.append(dict(section=name, reference_energy=energy, energy_error_db=db(np.sum(b*b)/max(energy, 1e-40)),
                              residual_db=db(np.sum((b-a)**2)/max(energy, 1e-40)),
                              reference_peak=float(np.max(np.abs(a))), peak=float(np.max(np.abs(b)))))
        result['types'].append(dict(type=i, sections=parts))
        print(i, [(p['section'], round(p['energy_error_db'], 2)) for p in parts], flush=True)
    (render/'comparison.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=['prepare', 'compare'])
    p.add_argument('root', type=Path)
    p.add_argument('render', type=Path, nargs='?')
    args = p.parse_args()
    if args.mode == 'prepare': prepare(args.root)
    else: compare(args.root, args.render)
