"""Build a portable short-IR and algorithmic-tail BigSky pack from a v1 bank."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil

import numpy as np
from scipy.io import wavfile

from pack_tool import validate
from prepare_hall_fdn_experiment import write_wav


RATE = 48000
FRAME = 2400
LOW_BINS = 65
BASE_LINES = np.array([683, 887, 1039, 1289, 1499, 1723, 1949, 2213])
# Seconds of measured attack, crossfade seconds, size of the diffuse network.
# The longer Magneto and Nonlinear fronts retain the first distinct taps and
# the longest gated/reverse attack respectively.
RECIPES = {
    'BLOOM':       (.48, .13, 1.42),
    'CLOUD':       (.24, .10, 1.57),
    'CHORALE':     (.24, .08, 1.13),
    'SHIMMER':     (.24, .08, 1.17),
    'MAGNETO':    (1.77, .16, 1.00),
    'NONLINEAR':  (2.24, .19,  .83),
    'REFLECTIONS': (.44, .12,  .85),
    'ROOM':        (.19, .07,  .49),
    'HALL':        (.21, .08, 1.24),
    'PLATE':       (.18, .07,  .69),
    'SPRING':      (.29, .09,  .52),
    'SWELL':       (.33, .10, 1.02),
}
# (Measured front, fade, first algorithmic tap delay), in seconds by Decay knot.
ADAPTIVE_FRONTS = {
    'MAGNETO': ((.30, .06, .067), (.66, .12, .133), (1.77, .16, .503)),
    'NONLINEAR': ((.32, .07, None), (1.06, .13, None), (2.24, .19, None)),
}
# The shortest Magneto loop stacks coherent repeats rapidly. Fit its late
# output gain against the source at the middle and maximum Feedback knots.
MAGNETO_SHORT_TAIL_GAIN = (1., .26, .16)


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False)+'\n', encoding='utf-8')


def tail_energy(audio, fade_start, window, direct):
    """Estimate missing energy and decay in two wide bands, in bounded batches."""
    power_rows = []
    for start in range(fade_start, len(audio), FRAME * 96):
        chunk = np.array(audio[start:start + FRAME * 96], dtype=np.float32)
        for channel, (sample, gain) in direct.items():
            if start <= sample < start + len(chunk):
                chunk[sample-start, channel] -= gain
        covered = min(len(chunk), max(0, len(window) - (start - fade_start)))
        if covered:
            w = window[start-fade_start:start-fade_start+covered]
            chunk[:covered] *= np.sqrt(1-w*w)[:, None]
        remainder = len(chunk) % FRAME
        if remainder:
            chunk = np.pad(chunk, ((0, FRAME - remainder), (0, 0)))
        spec = np.fft.rfft(chunk.reshape(-1, FRAME, 4), axis=1)
        energy = (np.square(abs(spec)) / FRAME).sum(axis=2)
        power_rows.append(np.column_stack([2*energy[:, :LOW_BINS].sum(axis=1)-energy[:, 0],
                                          2*energy[:, LOW_BINS:].sum(axis=1)-energy[:, -1]]))
    if not power_rows:
        return np.zeros((1, 2))
    return np.concatenate(power_rows)


def fit_t60(power):
    # Ignore near-floor frames, and use the late portion of the energy decay
    # curve. True sustained source states reach the explicit finite cap.
    if power.sum() < 1e-12:
        return .15
    decay = np.cumsum(power[::-1])[::-1]
    db = 10*np.log10(np.maximum(decay/decay[0], 1e-12))
    frame_seconds = FRAME / RATE
    mask = (db <= -5) & (db >= -30)
    if np.count_nonzero(mask) < 4:
        mask = (db <= -1) & (db >= -45)
    if np.count_nonzero(mask) < 3:
        return float(np.clip(frame_seconds*np.count_nonzero(db > -45), .10, 90))
    slope = np.polyfit(np.arange(len(db))[mask]*frame_seconds, db[mask], 1)[0]
    return float(np.clip(-60/min(slope, -.1), .05, 90))


def fit_tail(audio, front, window, topology, direct):
    start = front-len(window)
    energy = tail_energy(audio, start, window, direct)
    t60 = np.array([fit_t60(energy[:, i]) for i in range(2)])
    echo = topology['mode'] == 'echo'
    echo_samples = 4800
    if echo:
        peak = np.linalg.norm(audio[:min(len(audio), round(.63*RATE))], axis=1)
        threshold = max(float(peak.max()) * .50, 1e-5)
        found = np.flatnonzero(peak >= threshold)
        if len(found):
            echo_samples = int(np.clip(found[0], .035*RATE, .58*RATE))
    mean_loop = echo_samples if echo else (2*(BASE_LINES*topology['scale']/2).astype(int)+1).mean()
    loop_gain_squared = np.exp(-2*6.90775528 * mean_loop / (RATE*t60))
    excitation = 2 if echo else .5
    bandwidth = np.array([.065, .935])
    gain = np.sqrt(np.maximum(0, energy.sum(axis=0)) * (1-loop_gain_squared) / (excitation*bandwidth))
    # A broad square-root fit leaves headroom for coherent early/tail overlap
    # and for frequency response differences between the fitted split and shelf.
    gain = np.minimum(gain * [1.00, .82], 4)
    return dict(t60=t60.tolist(), gain=gain.tolist(), echo_samples=echo_samples)


def make(source, output, report_path, adaptive=False):
    manifest, assets, _ = validate(source)
    old = json.loads((source/manifest['ir']['bank']).read_text(encoding='utf-8'))
    if old['version'] != 1 or {t['name'] for t in old['types']} != set(RECIPES):
        raise ValueError('Expected a full BigSky v1 bank')
    output.mkdir(parents=True, exist_ok=False)
    matrix_root = output/'ir/matrices'
    matrix_root.mkdir(parents=True)
    manifest['pack_version'] = '0.3.0' if adaptive else '0.2.0'
    manifest['name'] = 'BigSky IR Hybrid (Compact Adaptive Preview)' if adaptive else 'BigSky IR Hybrid (Compact Preview)'
    bank_version = 3 if adaptive else 2
    (output/'Runtime Notes.txt').write_text(
        'BigSky IR Hybrid — Compact Preview\n'
        '12 种混响。短立体声 IR 保存起音和反射，反馈网络实时生成长尾。\n'
        'Chorale 共振、Spring 弹簧及 Nonlinear 门控或反转的起音保留在短 IR。\n'
        'Magneto 尾部采用按 Time/Feedback 变化的交叉回声。Swell 渐入和 Shimmer 移调沿用现有处理。\n'
        '本版优先控制体积。长尾质感、极端反馈、旋钮扫动中的尾音和原机有区别。\n'
        f'宿主设置与 0.70 工程兼容。Compact 运行包需要支持 v{bank_version} Bank 的 Pedal Lab。\n',
        encoding='utf-8')
    for asset in assets:
        relative = asset.relative_to(source)
        if relative.parts[0] == 'ir' or relative.name == 'Runtime Notes.txt':
            continue
        target = output/relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(asset, target)

    bank = dict(old, version=bank_version, fidelity='compact-hybrid', states=[],
                limitations=['Algorithmic late field, capped feedback and approximate modulation.',
                             'Tail history responds to the current feedback settings.'])
    fit_report = []
    for typ in bank['types']:
        length, width, scale = RECIPES[typ['name']]
        echo = typ['name'] == 'MAGNETO'
        delay = .13 if echo else (BASE_LINES.min()*scale/RATE)
        plan = ADAPTIVE_FRONTS.get(typ['name']) if adaptive else None
        if plan is not None and len(plan) != len(typ['decay']):
            raise ValueError(f"{typ['name']} decay grid differs from the measured front plan")
        if plan is not None and echo and len(typ['secondary']) != len(MAGNETO_SHORT_TAIL_GAIN):
            raise ValueError('Magneto Feedback grid differs from the calibrated tail plan')
        curves = plan or ((length, width, delay),)
        onsets = [max(0, round((front-fade-(delay if tap is None else tap))*RATE))
                  for front, fade, tap in curves]
        typ['late'] = dict(mode='echo' if echo else 'diffuse', scale=scale,
                           onset=onsets if plan is not None else onsets[0])
        fronts = [round(seconds*RATE) for seconds, _, _ in curves]
        windows = [(.5+.5*np.cos(np.linspace(0, np.pi, round(fade*RATE)))).astype(np.float32)
                   for _, fade, _ in curves]
        direct = {}
        if 'direct_path' in typ:
            path = typ['direct_path']
            direct = {channel*3: (path['delay_samples'], gain)
                      for channel, gain in enumerate(path['gains']) if gain}
        for state in old['states']:
            if state['type'] != typ['index']:
                continue
            row = state['d'] if plan is not None else 0
            front, window = fronts[row], windows[row]
            original = source/state['file']
            rate, audio = wavfile.read(original, mmap=True)
            if rate != RATE or audio.shape != (state['samples'], 4):
                raise ValueError(f'Matrix differs from manifest: {original}')
            samples = min(front, len(audio))
            short = np.array(audio[:samples], dtype='<f4')
            start = front-len(window)
            if samples > start:
                short[start:] *= window[:samples-start, None]
            for channel, (sample, gain) in direct.items():
                if start <= sample < samples:
                    short[sample, channel] += gain*(1-window[sample-start])
            late = fit_tail(audio, front, window, typ['late'], direct)
            if plan is not None and echo and row == 0:
                late['gain'] = [gain*MAGNETO_SHORT_TAIL_GAIN[state['s']] for gain in late['gain']]
            target = matrix_root/original.name
            write_wav(target, short.tobytes())
            bank['states'].append(dict(type=state['type'], d=state['d'], t=state['t'], s=state['s'],
                                       file=target.relative_to(output).as_posix(), samples=samples,
                                       sha256=hashlib.sha256(target.read_bytes()).hexdigest(), late=late))
            fit_report.append(dict(file=target.name, type=typ['name'], before_bytes=original.stat().st_size,
                                   after_bytes=target.stat().st_size, **late))
            del audio
        print(f"Prepared {typ['name']}", flush=True)

    save_json(output/manifest['ir']['bank'], bank)
    save_json(output/'pack.json', manifest)
    validate(output)
    report = {field: sum(row[field] for row in fit_report) for field in ('before_bytes', 'after_bytes')}
    report.update(pack_bytes=sum(path.stat().st_size for path in output.rglob('*') if path.is_file()),
                  states=fit_report)
    save_json(report_path, report)
    print({k: v for k, v in report.items() if k != 'states'}, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('--adaptive-fronts', action='store_true')
    args = parser.parse_args()
    make(args.source.resolve(strict=True), args.output.resolve(), args.report, args.adaptive_fronts)
