"""Prepare a reproducible BigSky Hall full-IR vs short-IR/FDN experiment."""
import argparse
import hashlib
import json
import struct
import zipfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / 'archives/bigsky-matrix-capture.zip'
DECAY_AXIS = [0.0, 0.528337061405182, 1.0]
TONE_AXIS = [0.0, 0.590551197528839, 1.0]
RATE = 48000
CHANNELS = 4
FRAME_BYTES = CHANNELS * 4


def parse_wav(blob):
    if blob[:4] != b'RIFF' or blob[8:12] != b'WAVE':
        raise ValueError('Not a RIFF/WAVE file')
    offset, fmt, audio = 12, None, None
    while offset + 8 <= len(blob):
        name = blob[offset:offset + 4]
        size = struct.unpack_from('<I', blob, offset + 4)[0]
        start = offset + 8
        chunk = blob[start:start + size]
        if len(chunk) != size:
            raise ValueError('Truncated WAV chunk')
        if name == b'fmt ':
            if size < 16:
                raise ValueError('Short WAV format chunk')
            tag, channels, rate, _, _, bits = struct.unpack_from('<HHIIHH', chunk)
            if tag == 0xFFFE and size >= 40:
                tag = struct.unpack_from('<H', chunk, 24)[0]
            fmt = (tag, channels, rate, bits)
        elif name == b'data':
            audio = chunk
        offset = start + size + (size & 1)
    if fmt != (3, CHANNELS, RATE, 32) or audio is None:
        raise ValueError(f'Expected float32 48 kHz four-channel WAV, got {fmt}')
    if not audio or len(audio) % FRAME_BYTES:
        raise ValueError('WAV data is not an integral number of frames')
    samples = np.frombuffer(audio, dtype='<f4').reshape(-1, CHANNELS)
    if not np.isfinite(samples).all():
        raise ValueError('Non-finite matrix sample')
    return samples, audio


def write_wav(path, audio):
    fmt = struct.pack('<HHIIHH', 3, CHANNELS, RATE, RATE * FRAME_BYTES, FRAME_BYTES, 32)
    body = b'fmt ' + struct.pack('<I', len(fmt)) + fmt
    body += b'data' + struct.pack('<I', len(audio)) + audio
    path.write_bytes(b'RIFF' + struct.pack('<I', len(body) + 4) + b'WAVE' + body)


def estimate_t60(samples):
    frame, hop = 4800, 2400
    window = np.hanning(frame).astype(np.float64)[:, None]
    hz = np.fft.rfftfreq(frame, 1.0 / RATE)
    ranges = [(0, 250), (250, 1000), (1000, 5000), (5000, 24001)]
    masks = [(hz >= lo) & (hz < hi) for lo, hi in ranges]
    times, rows = [], [[] for _ in ranges]
    limit = min(len(samples), RATE * 12)
    for start in range(0, max(1, limit - frame + 1), hop):
        block = samples[start:start + frame].astype(np.float64, copy=False)
        if len(block) != frame:
            break
        spec = np.fft.rfft(block * window, axis=0)
        power = (spec.real * spec.real + spec.imag * spec.imag).sum(axis=1)
        times.append((start + frame * 0.5) / RATE)
        for i, mask in enumerate(masks):
            rows[i].append(float(power[mask].sum()))
    times = np.asarray(times)
    result = []
    for row in rows:
        power = np.asarray(row)
        db = 10.0 * np.log10(np.maximum(power, power.max() * 1e-14) / power.max())
        use = (db <= -3.0) & (db >= -25.0) & (times >= 0.08)
        if int(use.sum()) < 5:
            use = (db <= -1.0) & (db >= -18.0) & (times >= 0.04)
        if int(use.sum()) < 3:
            slope = -30.0
        else:
            slope = float(np.polyfit(times[use], db[use], 1)[0])
        t60 = min(12.0, max(0.08, -60.0 / slope)) if slope < -0.05 else 12.0
        result.append({'t60_seconds': t60, 'slope_db_per_second': slope,
                       'fit_points': int(use.sum())})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True,
                        help='New experiment folder under build/hall-fdn-prototype')
    parser.add_argument('--short-samples', type=int, default=4096)
    parser.add_argument('--refit-existing', action='store_true',
                        help='Re-estimate decay from an existing experiment folder')
    args = parser.parse_args()
    output = args.output if args.output.is_absolute() else ROOT / args.output
    output = output.resolve()
    base = (ROOT / 'build/hall-fdn-prototype').resolve()
    if not output.is_relative_to(base) or output == base:
        raise ValueError('Output must be a child of build/hall-fdn-prototype')
    if output.exists():
        if not args.refit_existing:
            raise FileExistsError(f'Output already exists: {output}')
        report_path = output / 'preparation-report.json'
        model_path = output / 'model-short-fdn.json'
        report = json.loads(report_path.read_text())
        model = json.loads(model_path.read_text())
        for state, model_state in zip(report['states'], model['states']):
            samples, _ = parse_wav((output / state['full_file']).read_bytes())
            state['bands'] = estimate_t60(samples)
            model_state['t60'] = [band['t60_seconds'] for band in state['bands']]
            print(state['grid'], model_state['t60'], flush=True)
        for band in range(4):
            states = []
            for state in model['states']:
                band_output = [0.0] * 4
                band_output[band] = 1.0
                states.append({**state, 'output': band_output})
            basis = {**model, 'states': states}
            (output / f'model-short-fdn-band-{band}.json').write_text(
                json.dumps(basis, indent=2) + chr(10))
        report['note'] = 'FDN T60 values are refreshed band-decay fits; output gains remain unity.'
        report_path.write_text(json.dumps(report, indent=2) + chr(10))
        model_path.write_text(json.dumps(model, indent=2) + chr(10))
        return
    short_samples = args.short_samples
    if short_samples < 256 or short_samples > RATE:
        raise ValueError('Short IR must be 256 samples to one second')
    output.mkdir(parents=True)
    with zipfile.ZipFile(ARCHIVE) as archive:
        manifest = {r['file']: r for r in json.loads(archive.read('_archive_manifest.json'))['files']}
        states, max_full = [], 0
        for di in range(3):
            for ti in range(3):
                key = f't08_d{di}_t{ti}_s0.wav'
                row = manifest[key]
                blob = archive.read(key)
                digest = hashlib.sha256(blob).hexdigest()
                if len(blob) != row['bytes'] or digest != row['sha256']:
                    raise ValueError(f'Archive manifest mismatch: {key}')
                samples, audio = parse_wav(blob)
                count = len(samples)
                max_full = max(max_full, count)
                stem = f'd{di}_t{ti}'
                full_name, short_name = f'full_{stem}.wav', f'short_{stem}.wav'
                (output / full_name).write_bytes(blob)
                write_wav(output / short_name, audio[:short_samples * FRAME_BYTES])
                fits = estimate_t60(samples)
                states.append({'grid': [di, ti], 'decay': DECAY_AXIS[di],
                               'tone': TONE_AXIS[ti], 'full_file': full_name,
                               'short_file': short_name, 'full_samples': count,
                               'full_bytes': len(blob),
                               'short_bytes': short_samples * FRAME_BYTES + 44,
                               'sha256': digest, 'bands': fits})
                print(f'{key}: {count} samples, {len(blob)} bytes', flush=True)
    common = {'decay_axis': DECAY_AXIS, 'tone_axis': TONE_AXIS}
    full_states = [{'t60': [2.0] * 4, 'output': [1.0] * 4,
                    'ir_file': s['full_file']} for s in states]
    short_states = [{'t60': [b['t60_seconds'] for b in s['bands']],
                     'output': [1.0] * 4, 'ir_file': s['short_file']} for s in states]
    def save_json(name, data):
        (output / name).write_text(json.dumps(data, indent=2) + chr(10))
    save_json('model-full.json', {'early_samples': max_full, 'states': full_states, **common})
    save_json('model-short-fdn.json', {'early_samples': short_samples, 'states': short_states, **common})
    for band in range(4):
        states = []
        for state in short_states:
            band_output = [0.0] * 4
            band_output[band] = 1.0
            states.append({**state, 'output': band_output})
        save_json(f'model-short-fdn-band-{band}.json',
                  {'early_samples': short_samples, 'states': states, **common})
    job = {'id': 'hall_default', 'decay': DECAY_AXIS[1], 'tone': TONE_AXIS[1],
           'fdn_enabled': False}
    save_json('jobs-full.json', {'jobs': [job]})
    save_json('jobs-hybrid.json', {'jobs': [{**job, 'fdn_enabled': True,
              'fdn_delay_samples': max(0, short_samples - 1493)}]})
    report = {'source_archive': str(ARCHIVE.relative_to(ROOT)), 'matrix_count': len(states),
              'sample_rate': RATE, 'short_samples': short_samples,
              'short_seconds': short_samples / RATE,
              'short_total_bytes': sum(s['short_bytes'] for s in states),
              'full_total_bytes': sum(s['full_bytes'] for s in states),
              'full_max_samples': max_full, 'states': states,
              'note': 'FDN T60 values are initial band-decay estimates; output gains remain unity.'}
    save_json('preparation-report.json', report)
    print(f'Prepared {output}')
    print(f'IR bytes full={report["full_total_bytes"]}, short={report["short_total_bytes"]}')


if __name__ == '__main__':
    main()
