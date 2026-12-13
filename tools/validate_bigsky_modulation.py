"""Unseen pitches and intermediate amounts for a previously fixed Mod model.

prepare -> source --references and static PedalIRRender -> compare. Adoption
requires actual engine renders too. No gain/time fitting and no claim of
waveform or perceptual identity from the spectral summaries.
"""
import argparse
import json
from pathlib import Path
import numpy as np
from analyse_bigsky_ir import read_wav
from calibrate_bigsky_dynamics import write_signal
from fit_bigsky_modulation import distribution, loss

PITCHES = [431, 2389]
TYPES = [1, 6, 7, 8, 9, 10]


def prepare(root, model):
    t = np.arange(48000*32)/48000
    ramp = np.minimum(1, t/.01)*np.clip((24-t)/.01, 0, 1)
    signal = np.stack([.07*ramp*np.sin(2*np.pi*431*t),
                       .13*ramp*np.sin(2*np.pi*2389*t+.71)], axis=1)
    jobs = [dict(id=f't{typ:02d}_m{m}', type=typ, mod=m/100)
            for typ in TYPES for m in [0, 25, 50, 75, 100]]
    write_signal(root, signal, jobs, [dict(start=0, duration=24,
        purpose='Unseen pitches, unequal stereo levels and intermediate Mod positions')])
    config = json.loads((root/'jobs.json').read_text())
    config['purpose'] = 'Unseen-pitch validation after model was frozen; not fit material'
    (root/'jobs.json').write_text(json.dumps(config, indent=2)+'\n', encoding='utf-8')
    (root/'static-jobs.json').write_text(json.dumps(dict(jobs=[dict(id=str(t), type=t, mod=0) for t in TYPES]), indent=2)+'\n', encoding='utf-8')
    (root/'frozen-model.json').write_bytes(model.read_bytes())


def modulate(audio, amount, model):
    t = np.arange(len(audio))/48000
    phase = 2*np.pi*model['rate_hz']*t
    depth = float(np.interp(amount, [0, .5, 1], model['depth_ms']))
    output = np.empty_like(audio)
    for c in range(2):
        offset = c*1.2
        if model['shape'] == 'sine':
            wave = 1+np.sin(phase+offset)
        else:
            wave = (1+.52*np.sin(phase+offset)+.31*np.sin(phase*1.937+1.7+offset*1.31)
                    +.17*np.sin(phase*3.173+3.1+offset*.73))
        read = np.arange(len(audio))-depth*48*wave
        output[:, c] = np.interp(read, np.arange(len(audio)), audio[:, c], left=0, right=0)
    return output


def summary(audio):
    x = audio[6*48000:22*48000]
    spectrum = np.fft.rfft(x*np.hanning(len(x))[:, None], axis=0)
    frequency = np.fft.rfftfreq(len(x), 1/48000)
    return np.array([distribution(spectrum, frequency, pitch) for pitch in PITCHES])


def compare(root, static, output):
    if output.exists():
        raise ValueError('Choose a new report file')
    frozen = json.loads((root/'frozen-model.json').read_text())
    models = {row['type']: row['candidate'] for row in frozen['jobs']}
    rows = []
    for typ in TYPES:
        audio = np.fromfile(static/f'{typ}.f32', dtype='<f4').reshape(-1, 2).astype(float)
        for m in [0, 25, 50, 75, 100]:
            _, ref = read_wav(root/'source'/f't{typ:02d}_m{m}.wav')
            if audio.shape != ref.shape:
                raise ValueError('Different reference/render lengths')
            old = modulate(audio, m/100, dict(rate_hz=.27, depth_ms=[0, 1, 2], shape='sine'))
            new = modulate(audio, m/100, models[typ])
            target = summary(ref)
            old_loss, new_loss = loss(target, summary(old)), loss(target, summary(new))
            energy = float(np.sum(ref[6*48000:22*48000]**2))
            energy_error = lambda a: float(10*np.log10(np.sum(a[6*48000:22*48000]**2)/energy))
            row = dict(type=typ, mod=m/100, old_loss=old_loss, candidate_loss=new_loss,
                       old_energy_error_db=energy_error(old), candidate_energy_error_db=energy_error(new))
            row['improved'] = bool(new_loss < old_loss*.85 and abs(row['candidate_energy_error_db']) <= abs(row['old_energy_error_db'])+1)
            rows.append(row)
            print(typ, m/100, 'loss', round(old_loss, 4), round(new_loss, 4),
                  'energy dB', round(row['old_energy_error_db'], 3), round(row['candidate_energy_error_db'], 3),
                  'improved', row['improved'], flush=True)
    adopted = [t for t in TYPES if all(r['improved'] for r in rows if r['type'] == t and r['mod'] > 0)]
    output.write_text(json.dumps(dict(note=__doc__, pitches_hz=PITCHES, eligible_types=adopted,
        criterion='Each nonzero amount spectral distance improves >=15%, absolute energy error not worse by >1 dB',
        jobs=rows), indent=2)+'\n', encoding='utf-8')
    print('Eligible for actual engine validation:', adopted)


def assemble(root, bank_path, result_path, output):
    if output.exists(): raise ValueError('Choose a new bank file')
    result = json.loads(result_path.read_text())
    models = {r['type']: r['candidate'] for r in json.loads((root/'frozen-model.json').read_text())['jobs']}
    # Extra conservative level screen after inspecting the unseen-pitch result.
    # The data has now informed type selection; it is not a final holdout.
    chosen = [t for t in result['eligible_types'] if all(abs(r['candidate_energy_error_db']) <= 1.5
              for r in result['jobs'] if r['type'] == t and r['mod'] > 0)]
    bank = json.loads(bank_path.read_text())
    for typ in chosen:
        model = models[typ]
        bank['types'][typ]['modulation'] = {k: model[k] for k in ['shape', 'rate_hz', 'depth_ms']}
    bank['modulation_calibration'] = dict(types=chosen, model=str(root/'frozen-model.json'),
        diagnostic_validation=str(result_path), final_holdout=False,
        note='Post-IR approximation selected by spectrum and level diagnostics, not original algorithm identification')
    bank['limitations'].append('Cloud/Reflections calibrated Mod remains a post-IR approximation; other Mod types unresolved')
    output.write_text(json.dumps(bank, indent=2)+'\n', encoding='utf-8')
    (root/'engine-jobs.json').write_text(json.dumps(dict(jobs=[dict(id=f't{t:02d}_m{m}', type=t, mod=m/100)
        for t in chosen for m in [0, 25, 50, 75, 100]]), indent=2)+'\n', encoding='utf-8')
    (root/'continuous-jobs.json').write_text(json.dumps(dict(jobs=[dict(id=str(t), type=t, sweep=True)
        for t in chosen]), indent=2)+'\n', encoding='utf-8')
    print('Bank calibrated types:', chosen)


def check_engine(root, static, render, output):
    if output.exists(): raise ValueError('Choose a new report file')
    models = {r['type']: r['candidate'] for r in json.loads((root/'frozen-model.json').read_text())['jobs']}
    report = json.loads((render/'report.json').read_text())
    rows = []
    for job in json.loads((root/'engine-jobs.json').read_text())['jobs']:
        typ, amount = job['type'], job['mod']
        core = np.fromfile(static/f'{typ}.f32', dtype='<f4').reshape(-1, 2).astype(float)
        expected = modulate(core, amount, models[typ])
        actual = np.fromfile(render/(job['id']+'.f32'), dtype='<f4').reshape(-1, 2).astype(float)
        _, ref = read_wav(root/'source'/(job['id']+'.wav'))
        if actual.shape != expected.shape or not np.isfinite(actual).all(): raise ValueError('Invalid engine output')
        error = float(np.max(np.abs(expected-actual)))
        row = dict(job=job, peak_model_error=error, candidate_loss=loss(summary(ref), summary(actual)),
            allocations=next(r['allocations'] for r in report['types'] if r['job'] == job))
        rows.append(row)
        print(job['id'], row, flush=True)
    passed = all(r['peak_model_error'] < 1e-4 and r['allocations'] == 0 for r in rows)
    output.write_text(json.dumps(dict(passed=passed, note='Actual C++ versus fixed offline model; not a fidelity score',jobs=rows),indent=2)+'\n',encoding='utf-8')
    if not passed: raise ValueError('Engine/model mismatch')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=['prepare', 'compare', 'assemble', 'engine'])
    p.add_argument('root', type=Path)
    p.add_argument('asset', type=Path)
    p.add_argument('output', type=Path, nargs='?')
    p.add_argument('--report', type=Path)
    p.add_argument('--render', type=Path)
    a = p.parse_args()
    if a.mode == 'prepare': prepare(a.root, a.asset)
    elif a.mode == 'compare': compare(a.root, a.asset, a.output)
    elif a.mode == 'assemble': assemble(a.root, a.asset, a.report, a.output)
    else: check_engine(a.root, a.asset, a.render, a.output)
