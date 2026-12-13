"""Export compact BigSky auditions and verify late output beyond the short IR."""

import argparse
import json
from pathlib import Path

import numpy as np

from analyse_bigsky_ir import read_wav
from prepare_bigsky_compact import RATE, save_json


def energy(audio):
    return float(np.sum(np.square(audio, dtype=np.float64)))


def stereo(path):
    audio = np.fromfile(path, dtype='<f4').reshape(-1, 2)
    if not len(audio) or not np.isfinite(audio).all():
        raise ValueError(f'Invalid render: {path}')
    return audio


def listening(reference, rendered, output, selected_types=None):
    import soundfile

    jobs = json.loads((reference/'engine-jobs.json').read_text(encoding='utf-8'))['jobs']
    checks = json.loads((rendered/'report.json').read_text(encoding='utf-8'))['types']
    if selected_types is not None:
        jobs = [job for job in jobs if job['type'] in selected_types]
    output.mkdir(parents=True, exist_ok=False)
    if not jobs or len(checks) != len(jobs):
        raise ValueError('Expected matching compact render jobs')
    report = []
    for job, check in zip(jobs, checks):
        name = job['id']
        rate, target = read_wav(reference/'source'/f'{name}.wav')
        actual = stereo(rendered/f'{name}.f32')
        if rate != RATE or target.shape != actual.shape or check['job'] != job or check['allocations']:
            raise ValueError(f'Invalid comparison: {name}')
        if min(energy(target), energy(actual)) <= 0:
            raise ValueError(f'Silent comparison: {name}')
        shared = min(1, .94/max(float(abs(target).max()), float(abs(actual).max())))
        for label, samples in [('A_Original', target), ('B_Compact', actual)]:
            path = output/f'{name}_{label}.flac'
            soundfile.write(path, samples*shared, RATE, subtype='PCM_24')
            info = soundfile.info(path)
            if info.frames != len(target) or info.samplerate != RATE or info.channels != 2:
                raise ValueError(f'Invalid audition: {path}')
        report.append(dict(type=job['type'], name=name, monitor_allocations=check['allocations'],
                           energy_error_db=10*np.log10(energy(actual)/energy(target)),
                           shared_gain=shared))
    save_json(output/'listening-report.json', report)
    print(f'PASS {len(report)} compact auditions and matched source references')


def prepare_tail(bank_path, output):
    bank = json.loads(bank_path.read_text(encoding='utf-8'))
    output.mkdir(parents=True, exist_ok=False)
    t = np.arange(RATE//8)/RATE
    ramp = np.sin(np.pi*np.arange(len(t))/len(t))**2
    audio = np.zeros((RATE*8, 2), dtype='<f4')
    audio[:len(t), 0] = .12*ramp*(np.sin(2*np.pi*174*t)+.4*np.sin(2*np.pi*839*t))
    audio[:len(t), 1] = .10*ramp*(np.sin(2*np.pi*257*t)+.3*np.sin(2*np.pi*1789*t))
    audio.tofile(output/'input.f32')
    jobs = [dict(id=f"tail_{t['index']:02d}", type=t['index'], decay=1, tone=.7, mod=0,
                 secondary=1 if t['secondary_mode']=='feedback' else 0)
            for t in bank['types']]
    save_json(output/'jobs.json', dict(jobs=jobs))


def verify_tail(bank_path, root):
    bank = json.loads(bank_path.read_text(encoding='utf-8'))
    checks = json.loads((root/'render'/'report.json').read_text(encoding='utf-8'))['types']
    if [row['type'] for row in checks] != list(range(12)):
        raise ValueError('Expected one tail render for each type')
    results = []
    for row in checks:
        typ = row['type']
        y = stereo(root/'render'/f"tail_{typ:02d}.f32")
        maximum = max(s['samples'] for s in bank['states'] if s['type']==typ)
        # No dry input, secondary delay, or output Mod remains here. Shimmer's
        # existing pitch injection can extend input by up to roughly 90 ms.
        start = RATE//8 + maximum + (4200 if typ == 3 else 0) + 128
        late = energy(y[start:])
        if late < 1e-14 or row['allocations'] != 0:
            raise ValueError(f'Type {typ} has no generated tail or allocated')
        results.append(dict(type=typ, start_seconds=start/RATE, generated_energy=late,
                            fraction_of_total=late/energy(y), monitored_allocations=row['allocations']))
    save_json(root/'report.json', dict(types=results))
    print('PASS all twelve types produce wet audio beyond the short IR support')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='mode', required=True)
    hear = sub.add_parser('listening')
    hear.add_argument('reference', type=Path)
    hear.add_argument('render', type=Path)
    hear.add_argument('output', type=Path)
    hear.add_argument('--types', nargs='+', type=int, choices=range(12))
    for mode in ('prepare-tail', 'verify-tail'):
        tail = sub.add_parser(mode)
        tail.add_argument('bank', type=Path)
        tail.add_argument('root', type=Path)
    args = parser.parse_args()
    if args.mode == 'listening':
        listening(args.reference, args.render, args.output, args.types)
    elif args.mode == 'prepare-tail':
        prepare_tail(args.bank, args.root)
    else:
        verify_tail(args.bank, args.root)
