"""Prepare Chorale calibration/holdout signals and compare measured wet renders."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy import signal
from scipy.io import wavfile

from analyse_bigsky_ir import read_wav
from pack_tool import validate_ir_bank
from prepare_bigsky_capture import MAPPING
from prepare_bigsky_candidate import wav, write_json


RATE = 48000
TYPE = 2
BANDS = np.array([80, 125, 200, 315, 500, 800, 1250, 2000, 3150, 5000, 8000])
PROJECT = Path(__file__).resolve().parents[1]
COMMON = dict(zip(MAPPING[TYPE], ('decay', 'secondary', 'tone', 'mod')))


def check_snapshot(observed, job):
    factory_path = PROJECT/'build/bigsky-ir-verification/verification.json'
    factory = json.loads(factory_path.read_text(encoding='utf-8'))['types'][TYPE]['parameters']
    if len(observed) != len(factory) or len(factory) != 117:
        raise ValueError('Expected 117 source parameters')
    for i, (actual, default) in enumerate(zip(observed, factory)):
        expected = job[COMMON[i]] if i in COMMON else default['value']
        if actual['name'] != default['name'] or abs(actual['value']-expected) > 1e-7:
            raise ValueError(f"{job['id']}: unexpected source parameter {actual['name']}")


def capture_jobs(bank_path, output):
    typ = json.loads(bank_path.read_text(encoding='utf-8'))['types'][TYPE]
    jobs = [dict(id=f't02_d{i}_t{j}_s0', type=TYPE, decay=d, tone=t,
                 mod=typ['defaults'][3], secondary=0, amplitude=.25)
            for i, d in enumerate(typ['decay']) for j, t in enumerate(typ['tone'])]
    write_json(output, dict(output='capture-default-mod', max_seconds=65, tail_db=-70, jobs=jobs))


def prepare(root, bank_path, holdout):
    chorus = json.loads(bank_path.read_text(encoding='utf-8'))['types'][TYPE]
    decay, secondary, tone, mod = chorus['defaults']
    rng = np.random.default_rng(181126 if holdout else 171126)
    audio = np.zeros((RATE * 24, 2))
    if holdout:
        for start, pitches, duration, pan, level in [
            (0.1, [82.407, 123.471, 196], 2.3, -.1, .11),
            (4.2, [261.626, 329.628, 440], 1.6, .25, .05),
            (6.1, [146.832], .28, -.45, .14),
            (7.0, [195.998], .18, .2, .09),
            (9.1, [110, 164.814, 220, 277.183], 3.0, 0, .16),
        ]:
            t = np.arange(round(RATE * duration)) / RATE
            note = sum(np.sin(2*np.pi*pitch*h*t+rng.uniform(-.5,.5))
                       * np.exp(-t*(1+h*.24))/h**1.35
                       for pitch in pitches for h in range(1, 10))
            note *= np.minimum(1, t/.003)*np.minimum(1, (duration-t)/.012)
            note *= level / np.max(np.abs(note))
            index = round(start*RATE)
            audio[index:index+len(t)] += note[:, None] * [1-pan, 1+pan]
        jobs = [
            dict(id='default', decay=decay, tone=tone, mod=mod, secondary=secondary),
            dict(id='stock_zero_mod', decay=decay, tone=tone, mod=0, secondary=secondary),
            dict(id='dark_short', decay=.38, tone=.24, mod=.28, secondary=.27),
            dict(id='bright_long', decay=.86, tone=.88, mod=.83, secondary=.53),
        ]
    else:
        noise = rng.standard_normal((12*RATE, 3))
        bass = signal.sosfilt(signal.butter(2, 1100, fs=RATE, output='sos'), noise, axis=0)
        noise = noise*.40 + bass*2
        t = np.arange(len(noise))/RATE
        ramp = np.minimum(1, t/.02)*np.minimum(1, (12-t)/.02)
        audio[:len(t)] = (noise[:, :1]+.6*noise[:, 1:]) * (.033*ramp[:, None])
        jobs = [dict(id=f't{ti}_m{mi}', decay=decay, tone=position, mod=amount, secondary=0)
                for ti, position in enumerate(chorus['tone'])
                for mi, amount in enumerate([0, mod, 1])]
        jobs += [dict(id=f'd{i}_m1', decay=position, tone=tone, mod=mod, secondary=0)
                 for i, position in enumerate([0, 1])]
    for job in jobs:
        job['type'] = TYPE
    root.mkdir(parents=True, exist_ok=False)
    wav(root/'input.wav', audio)
    np.asarray(audio, dtype='<f4').tofile(root/'input.f32')
    purpose = 'Chorale independent plucks' if holdout else 'Chorale shaped-noise calibration'
    write_json(root/'jobs.json', dict(input='input.wav', output='source', purpose=purpose, jobs=jobs))


def energy(audio):
    return float(np.sum(np.square(audio, dtype=np.float64)))


def db(numerator, denominator):
    return float(10 * np.log10(max(numerator, 1e-30) / max(denominator, 1e-30)))


def spectrum(audio):
    f, density = signal.welch(audio, RATE, nperseg=8192, axis=0)
    edges = np.r_[0, np.sqrt(BANDS[:-1] * BANDS[1:]), RATE/2+1]
    return [float(np.sum(density[(f >= lo) & (f < hi)]))
            for lo, hi in zip(edges[:-1], edges[1:])]


def fit_filter(calibration, variant):
    """Common, minimum-phase EQ from broad power ratios in calibration only."""
    jobs = json.loads((calibration/'jobs.json').read_text(encoding='utf-8'))
    if jobs['purpose'] != 'Chorale shaped-noise calibration':
        raise ValueError('Expected shaped-noise fitting data')
    report_name = 'baseline.json' if variant == 'B_0_70' else 'comparison.json'
    report = json.loads((calibration/report_name).read_text(encoding='utf-8'))
    errors = np.array([row['runs'][variant]['spectral_error_db'] for row in report['jobs']])
    correction_db = np.clip(-np.median(errors, axis=0), -12, 12)
    size = 8192
    bins = np.fft.rfftfreq(size, 1/RATE)
    log_amplitude = np.interp(np.log(np.maximum(bins, BANDS[0])),
                              np.log(BANDS), correction_db) * np.log(10)/20
    cepstrum = np.fft.irfft(log_amplitude, n=size)
    cepstrum[1:size//2] *= 2
    cepstrum[size//2+1:] = 0
    response = np.fft.irfft(np.exp(np.fft.rfft(cepstrum)), n=size)[:1024]
    response[-256:] *= .5 + .5*np.cos(np.linspace(0, np.pi, 256))
    return response, correction_db


def assemble(pack, destination, calibration=None, capture=None):
    """Write a test bank for PedalIRRender with the project as asset root."""
    bank = json.loads((pack/'ir/bank.json').read_text(encoding='utf-8'))
    for path in (pack, destination):
        path.resolve().relative_to(PROJECT)
    destination.mkdir(parents=True, exist_ok=False)
    if calibration:
        variant = 'D_recaptured' if capture else 'B_0_70'
        response, correction_db = fit_filter(calibration, variant)
        write_json(destination/'calibration.json',
                   dict(variant=variant, frequencies_hz=BANDS.tolist(),
                        correction_db=correction_db.tolist()))
    for state in bank['states']:
        original = pack/state['file']
        target = destination/state['file']
        if state['type'] != TYPE:
            state['file'] = original.resolve().relative_to(PROJECT).as_posix()
            continue
        source = original
        if capture:
            source = capture/original.name
            info = json.loads(source.with_suffix('.json').read_text(encoding='utf-8'))
            typ = bank['types'][TYPE]
            measured = info['job']
            if (not info['tail_converged'] or info['source_latency_removed'] != 32
                    or info['plugin_version'] != '1.2.0' or measured['type'] != TYPE
                    or abs(measured['decay']-typ['decay'][state['d']]) > 1e-7
                    or abs(measured['tone']-typ['tone'][state['t']]) > 1e-7
                    or abs(measured['mod']-typ['defaults'][3]) > 1e-7
                    or measured['secondary'] != 0):
                raise ValueError(f'Invalid Chorale capture {source}')
            check_snapshot(info['parameters'], measured)
            state['samples'] = info['samples']
            state['tail_converged'] = info['tail_converged']
        if calibration:
            rate, matrix = read_wav(source)
            if rate != RATE or matrix.shape != (state['samples'], 4):
                raise ValueError(f'Invalid Chorale matrix {source}')
            filtered = signal.oaconvolve(matrix, response[:, None], axes=0)[:len(matrix)]
            # Keep the measured kernel duration and fade the filtered end.
            filtered[-1024:] *= (.5+.5*np.cos(np.linspace(0, np.pi, 1024)))[:, None]
            target.parent.mkdir(parents=True, exist_ok=True)
            wavfile.write(target, RATE, filtered.astype('<f4'))
        else:
            target = source
        state['file'] = target.resolve().relative_to(PROJECT).as_posix()
        state['sha256'] = hashlib.sha256(target.read_bytes()).hexdigest()
    (destination/'ir').mkdir(exist_ok=True)
    write_json(destination/'ir/bank.json', bank)


def verify(pack, candidate):
    files = validate_ir_bank(PROJECT, dict(version=1, sample_rate=RATE,
                             bank=candidate.resolve().relative_to(PROJECT).as_posix()))
    original = json.loads((pack/'ir/bank.json').read_text(encoding='utf-8'))
    test = json.loads(candidate.read_text(encoding='utf-8'))
    if original['types'] != test['types'] or len(files) != len(original['states'])+1:
        raise ValueError('Candidate changed type definitions or matrix count')
    unchanged = 0
    for old, new in zip(original['states'], test['states']):
        if old['type'] != TYPE:
            original_path = (pack/old['file']).resolve().relative_to(PROJECT).as_posix()
            if new != dict(old, file=original_path):
                raise ValueError('Unexpected change outside Chorale')
            unchanged += 1
    print(f'PASS: {len(files)-1} matrix hashes and formats; {unchanged} non-Chorale states identical')


def compare(root, renders, output, listening, job_spec):
    spec = json.loads((job_spec or root/'jobs.json').read_text(encoding='utf-8'))
    jobs = [job for job in spec['jobs'] if job['type'] == TYPE]
    if not jobs or len({folder.name for folder in renders}) != len(renders):
        raise ValueError('Expected Chorale jobs and unique render directory names')
    if listening:
        listening.mkdir(parents=True, exist_ok=False)
        rate, dry = read_wav(root/spec['input'])
        if rate != RATE:
            raise ValueError('Expected 48 kHz listening input')
        wav(listening/'00_dry_input.wav', dry)
    processing = {folder.name: json.loads((folder/'report.json').read_text(encoding='utf-8'))
                  for folder in renders}
    results = []
    for job in jobs:
        name = job['id']
        source_info = json.loads((root/'source'/f'{name}.json').read_text(encoding='utf-8'))
        if (source_info['job'] != job or source_info['plugin_version'] != '1.2.0'
                or source_info['source_latency_removed'] != 32):
            raise ValueError(f'{name}: source parameter or latency mismatch')
        check_snapshot(source_info['parameters'], job)
        rate, target = read_wav(root/'source'/f'{name}.wav')
        reference_bands = spectrum(target)
        source_windows = [energy(x) for x in np.split(target, len(target)//RATE)]
        results.append(dict(job=job,
                            source_window_db=[db(x,max(source_windows)) for x in source_windows],
                            runs={}))
        audio = {'A_source': target}
        for folder in renders:
            report = next(row for row in processing[folder.name]['types'] if row['job']['id'] == name)
            actual = np.fromfile(folder/f'{name}.f32', dtype='<f4').reshape(-1, 2)
            if (rate != RATE or actual.shape != target.shape or report['job'] != job
                    or report['allocations'] != 0 or not np.isfinite(actual).all()
                    or not np.isfinite(target).all() or min(energy(actual),energy(target)) == 0):
                raise ValueError(f'{name}: invalid render or callback allocation')
            actual_bands = spectrum(actual)
            errors = [db(a, b) for a, b in zip(actual_bands, reference_bands)]
            results[-1]['runs'][folder.name] = dict(
                energy_error_db=db(energy(actual),energy(target)),
                spectral_error_db=errors,
                spectral_mae_db=float(np.mean(np.abs(errors))),
                second_window_error_db=[db(energy(a), b) for a, b in
                                        zip(np.split(actual,len(actual)//RATE), source_windows)],
                side_fraction_error_db=db(energy(actual[:,0]-actual[:,1])/energy(actual),
                                          energy(target[:,0]-target[:,1])/energy(target)),
                monitored_callback_new=report['allocations'])
            audio[folder.name] = actual
        # Apply identical gain to the reference and all renders of this job.
        gain = min(1, .94/max(float(np.max(np.abs(x))) for x in audio.values()))
        results[-1]['shared_listening_gain'] = gain
        if listening:
            for label, value in audio.items():
                wav(listening/f'{name}_{label}.wav', value*gain)
    write_json(output, dict(band_centers_hz=BANDS.tolist(), jobs=results))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    prep = commands.add_parser('prepare')
    prep.add_argument('root', type=Path)
    prep.add_argument('bank', type=Path)
    prep.add_argument('--holdout', action='store_true')
    capture = commands.add_parser('capture-jobs')
    capture.add_argument('bank', type=Path)
    capture.add_argument('output', type=Path)
    bank = commands.add_parser('assemble')
    bank.add_argument('pack', type=Path)
    bank.add_argument('destination', type=Path)
    bank.add_argument('--calibration', type=Path)
    bank.add_argument('--capture', type=Path)
    verification = commands.add_parser('verify')
    verification.add_argument('pack', type=Path)
    verification.add_argument('candidate', type=Path)
    check = commands.add_parser('compare')
    check.add_argument('root', type=Path)
    check.add_argument('output', type=Path)
    check.add_argument('renders', nargs='+', type=Path)
    check.add_argument('--listening', type=Path)
    check.add_argument('--jobs', type=Path)
    args = parser.parse_args()
    if args.command == 'prepare':
        prepare(args.root, args.bank, args.holdout)
    elif args.command == 'capture-jobs':
        capture_jobs(args.bank, args.output)
    elif args.command == 'assemble':
        if not (args.calibration or args.capture):
            bank.error('provide --calibration, --capture, or both')
        assemble(args.pack, args.destination, args.calibration, args.capture)
    elif args.command == 'verify':
        verify(args.pack, args.candidate)
    else:
        compare(args.root, args.renders, args.output, args.listening, args.jobs)
