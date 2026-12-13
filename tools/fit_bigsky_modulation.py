"""Fit an approximate post-IR delay to source calibration, not source LFO identification.

Independent pitches and knob positions must be measured before adopting a
candidate. These spectral distances are not perceptual fidelity scores.
"""
import argparse
import json
from pathlib import Path
import numpy as np
from analyse_bigsky_ir import read_wav

EDGES = np.array([0, .25, .5, 1, 2, 4, 8, 16, 32, 64, 96.0001])
PITCHES = [997, 1511]


def distribution(spectrum, frequency, pitch):
    distance = np.abs(frequency - pitch)
    power = np.sum(np.abs(spectrum)**2, axis=1)
    values = np.array([np.sum(power[(distance >= a) & (distance < b)])
                       for a, b in zip(EDGES[:-1], EDGES[1:])])
    return values / max(np.sum(values), 1e-30)


def source_distribution(path, pitches=PITCHES):
    sr, y = read_wav(path)
    audio = y[6*sr:22*sr]
    spectrum = np.fft.rfft(audio*np.hanning(len(audio))[:, None], axis=0)
    frequency = np.fft.rfftfreq(len(audio), 1/sr)
    return np.array([distribution(spectrum, frequency, f) for f in pitches])


def model_distribution(rate, depth_ms, shape, pitches=PITCHES):
    # Baseband search; adoption still requires actual C++ audio checks.
    sr = 512
    t = 6 + np.arange(sr*16)/sr
    phase = 2*np.pi*rate*t
    if shape == 'sine':
        delays = np.stack([1+np.sin(phase), 1+np.sin(phase+1.2)], axis=1)
    else:
        offsets = np.array([0., 1.2])
        delays = (1 + .52*np.sin(phase[:, None]+offsets)
                  + .31*np.sin(phase[:, None]*1.937+1.7+offsets*1.31)
                  + .17*np.sin(phase[:, None]*3.173+3.1+offsets*.73))
    delays *= depth_ms/1000
    frequency = np.fft.fftfreq(len(t), 1/sr)
    rows = []
    for pitch in pitches:
        envelope = np.exp(-2j*np.pi*pitch*delays)
        spectrum = np.fft.fft(envelope*np.hanning(len(t))[:, None], axis=0)
        rows.append(distribution(spectrum, frequency, 0))
    return np.array(rows)


def loss(reference, candidate):
    # Equal weight per carrier, no input/output gain fitting.
    return float(np.mean(np.sum((np.sqrt(reference)-np.sqrt(candidate))**2, axis=1)))


def fit(root, output):
    if output.exists():
        raise ValueError('Choose a new report file')
    # Exclude intrinsic modulation, pitch and input-dependent cases for now.
    eligible = [1, 6, 7, 8, 9, 10]
    targets = {(typ, m): source_distribution(root/'source'/f't{typ:02d}_m{m}.wav')
               for typ in eligible for m in [1, 2]}
    best = {typ: dict(loss=float('inf')) for typ in eligible}
    for shape in ['sine', 'diffuse']:
        for rate in np.geomspace(.06, 4., 20):
            depths = np.geomspace(.025, 20., 45)
            candidates = [model_distribution(float(rate), float(depth), shape) for depth in depths]
            for typ in eligible:
                half = np.array([loss(targets[typ, 1], c) for c in candidates])
                full = np.array([loss(targets[typ, 2], c) for c in candidates])
                # Shared rate/shape and monotonically increasing depth. This
                # defines one continuous control rather than independent fits.
                values = half[:, None] + full[None, :]
                values[np.tril_indices(len(depths), -1)] = np.inf
                a, b = np.unravel_index(np.argmin(values), values.shape)
                value = float(values[a, b])
                if value < best[typ]['loss']:
                    best[typ] = dict(loss=value, rate_hz=float(rate),
                        depth_ms=[0., float(depths[a]), float(depths[b])], shape=shape)
    rows = []
    for typ in eligible:
        for m in [1, 2]:
            baseline = model_distribution(.27, float(m), 'sine')
            model = best[typ]
            candidate = model_distribution(model['rate_hz'], model['depth_ms'][m], model['shape'])
            row = dict(type=typ, mod=m/2, baseline_loss=loss(targets[typ, m], baseline),
                       source_distribution=targets[typ, m].tolist(), candidate=model,
                       candidate_loss=loss(targets[typ, m], candidate))
            rows.append(row)
            print(typ, m/2, 'old', round(row['baseline_loss'], 4), 'candidate',
                  model, 'loss', row['candidate_loss'], flush=True)
    output.write_text(json.dumps(dict(note=__doc__, edges_hz=EDGES.tolist(), pitches_hz=PITCHES,
        excluded_types=[0, 2, 3, 4, 5, 11], jobs=rows), indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    fit(args.root, args.output)
