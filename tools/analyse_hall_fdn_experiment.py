"""Compare rendered Hall prototype outputs and create level-preserved audition WAVs."""
import argparse
import json
import struct
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RATE = 48000


def read_f32(path):
    data = np.fromfile(path, dtype='<f4')
    if len(data) % 2:
        raise ValueError(f'Not stereo float audio: {path}')
    audio = data.reshape(-1, 2)
    if not np.isfinite(audio).all():
        raise ValueError(f'Non-finite audio: {path}')
    return audio


def read_wav(path):
    blob = path.read_bytes()
    if blob[:4] != b'RIFF' or blob[8:12] != b'WAVE':
        raise ValueError(f'Not a WAV file: {path}')
    offset, fmt, data = 12, None, None
    while offset + 8 <= len(blob):
        name = blob[offset:offset + 4]
        size = struct.unpack_from('<I', blob, offset + 4)[0]
        start = offset + 8
        chunk = blob[start:start + size]
        if len(chunk) != size:
            raise ValueError(f'Truncated WAV: {path}')
        if name == b'fmt ':
            tag, channels, rate, _, _, bits = struct.unpack_from('<HHIIHH', chunk)
            if tag == 0xFFFE and size >= 40:
                tag = struct.unpack_from('<H', chunk, 24)[0]
            fmt = (tag, channels, rate, bits)
        elif name == b'data':
            data = chunk
        offset = start + size + (size & 1)
    if fmt is None or data is None or fmt[1:3] != (2, RATE):
        raise ValueError(f'Unsupported WAV format: {fmt}')
    tag, _, _, bits = fmt
    if tag == 3 and bits == 32:
        audio = np.frombuffer(data, dtype='<f4').reshape(-1, 2).astype(np.float64)
    elif tag == 1 and bits == 16:
        audio = np.frombuffer(data, dtype='<i2').reshape(-1, 2).astype(np.float64) / 32768.0
    elif tag == 1 and bits == 24:
        raw = np.frombuffer(data, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        values = raw[:, 0] | (raw[:, 1] << 8) | (raw[:, 2] << 16)
        values = (values ^ 0x800000) - 0x800000
        audio = values.reshape(-1, 2).astype(np.float64) / 8388608.0
    elif tag == 1 and bits == 32:
        audio = np.frombuffer(data, dtype='<i4').reshape(-1, 2).astype(np.float64) / 2147483648.0
    else:
        raise ValueError(f'Unsupported WAV sample format: {fmt}')
    if not np.isfinite(audio).all():
        raise ValueError(f'Non-finite WAV: {path}')
    return audio


def energy(audio):
    return float(np.sum(audio.astype(np.float64) ** 2))


def db_ratio(a, b):
    return 10.0 * np.log10(max(a, 1e-30) / max(b, 1e-30))


def envelope_metrics(reference, candidate):
    frame = RATE // 20
    count = min(len(reference), len(candidate)) // frame
    a = reference[:count * frame].reshape(count, frame, 2)
    b = candidate[:count * frame].reshape(count, frame, 2)
    ar = np.sqrt(np.mean(a.astype(np.float64) ** 2, axis=(1, 2)))
    br = np.sqrt(np.mean(b.astype(np.float64) ** 2, axis=(1, 2)))
    delta = 20 * np.log10((br + 1e-12) / (ar + 1e-12))
    corr = float(np.corrcoef(np.log(ar + 1e-12), np.log(br + 1e-12))[0, 1])
    return {'frame_ms': 50, 'log_rms_correlation': corr,
            'mean_absolute_level_error_db': float(np.mean(np.abs(delta))),
            'p90_absolute_level_error_db': float(np.percentile(np.abs(delta), 90))}


def band_energy(audio):
    frame, hop = 16384, 8192
    hz = np.fft.rfftfreq(frame, 1.0 / RATE)
    bands = [(0, 250), (250, 1000), (1000, 5000), (5000, 20001)]
    masks = [(hz >= lo) & (hz < hi) for lo, hi in bands]
    sums = np.zeros(len(bands), dtype=np.float64)
    window = np.hanning(frame)[:, None]
    for start in range(0, max(1, len(audio) - frame + 1), hop):
        block = audio[start:start + frame]
        if len(block) != frame:
            break
        spec = np.fft.rfft(block * window, axis=0)
        power = (spec.real * spec.real + spec.imag * spec.imag).sum(axis=1)
        for i, mask in enumerate(masks):
            sums[i] += float(power[mask].sum())
    return sums


def write_audition(path, audio, scale):
    samples = np.clip(audio * scale, -1.0, 1.0)
    pcm = np.round(samples * 32767.0).astype('<i2').tobytes()
    fmt = struct.pack('<HHIIHH', 1, 2, RATE, RATE * 4, 4, 16)
    body = b'fmt ' + struct.pack('<I', len(fmt)) + fmt
    body += b'data' + struct.pack('<I', len(pcm)) + pcm
    path.write_bytes(b'RIFF' + struct.pack('<I', len(body) + 4) + b'WAVE' + body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--experiment', type=Path, required=True)
    parser.add_argument('--hybrid-render', default='render-hybrid',
                        help='Hybrid render directory relative to the experiment')
    args = parser.parse_args()
    folder = args.experiment if args.experiment.is_absolute() else ROOT / args.experiment
    folder = folder.resolve()
    full = read_f32(folder / 'render-full/hall_default.f32')
    hybrid_dir = folder / args.hybrid_render
    hybrid = read_f32(hybrid_dir / 'hall_default.f32')
    short_only = read_f32(folder / 'render-short-only/hall_default.f32')
    frozen_engine = read_f32(ROOT / 'build/bigsky-acceptance-listening/engine/08_HALL.f32')
    plugin = read_wav(ROOT / 'build/bigsky-acceptance-listening/source/08_HALL.wav')
    count = min(map(len, (full, hybrid, frozen_engine, plugin)))
    full, hybrid, short_only = full[:count], hybrid[:count], short_only[:count]
    frozen_engine, plugin = frozen_engine[:count], plugin[:count]
    band_full, band_hybrid = band_energy(full), band_energy(hybrid)
    windows = [(0, 1), (1, 3), (3, 6), (6, 12), (12, 24), (24, 36)]
    tail = []
    for start, end in windows:
        a = full[int(start * RATE):min(count, int(end * RATE))]
        b = hybrid[int(start * RATE):min(count, int(end * RATE))]
        if len(a):
            ea, eb = energy(a), energy(b)
            tail.append({'seconds': [start, end], 'full_energy': energy(a),
                         'hybrid_energy': eb,
                         'hybrid_minus_full_db': None if ea < 1e-24 and eb < 1e-24
                             else db_ratio(eb, ea)})
    target_tail = full - short_only
    hybrid_tail = hybrid - short_only
    target_tail_energy, hybrid_tail_energy = energy(target_tail), energy(hybrid_tail)
    suggested_tail_gain = float(np.sqrt(target_tail_energy / max(hybrid_tail_energy, 1e-30)))
    peak = float(max(np.max(np.abs(full)), np.max(np.abs(hybrid)), np.max(np.abs(plugin))))
    scale = min(1.0, 0.95 / max(peak, 1e-12))
    write_audition(folder / 'full-ir.wav', full, scale)
    write_audition(folder / 'short-ir-fdn.wav', hybrid, scale)
    full_cpu = json.loads((folder / 'render-full/report.json').read_text())['jobs'][0]
    hybrid_cpu = json.loads((hybrid_dir / 'report.json').read_text())['jobs'][0]
    full_e, hybrid_e = energy(full), energy(hybrid)
    report = {
        'frames': count, 'duration_seconds': count / RATE, 'common_audition_scale': scale,
        'file_bytes': {'full_matrix_9': sum(p.stat().st_size for p in folder.glob('full_d*_t*.wav')),
                       'short_matrix_9': sum(p.stat().st_size for p in folder.glob('short_d*_t*.wav'))},
        'matrix_storage_reduction_percent': 100.0 * (1.0 -
            sum(p.stat().st_size for p in folder.glob('short_d*_t*.wav')) /
            sum(p.stat().st_size for p in folder.glob('full_d*_t*.wav'))),
        'energy': {'full_ir': full_e, 'short_ir_fdn': hybrid_e,
                   'hybrid_minus_full_db': db_ratio(hybrid_e, full_e),
                   'frozen_engine_minus_full_db': db_ratio(energy(frozen_engine), full_e),
                   'plugin_minus_full_db': db_ratio(energy(plugin), full_e)},
        'isolated_tail': {'target_energy': target_tail_energy,
                          'fdn_energy': hybrid_tail_energy,
                          'fdn_minus_target_db': db_ratio(hybrid_tail_energy, target_tail_energy),
                          'suggested_uniform_fdn_gain': suggested_tail_gain,
                          'suggested_gain_is_energy_match_only': True,
                          'band_energy_fdn_minus_target_db': [
                              db_ratio(h, t) for t, h in zip(band_energy(target_tail),
                                                           band_energy(hybrid_tail))]},
        '50ms_envelope_vs_full': envelope_metrics(full, hybrid),
        'band_energy_hybrid_minus_full_db': [db_ratio(h, f) for f, h in zip(band_full, band_hybrid)],
        'band_order_hz': [[0, 250], [250, 1000], [1000, 5000], [5000, 20000]],
        'tail_windows': tail,
        'cpu': {'full_ir_mean_block_ms': full_cpu['mean_block_ms'],
                'hybrid_mean_block_ms': hybrid_cpu['mean_block_ms'],
                'mean_block_reduction_percent': 100.0 * (1.0 -
                    hybrid_cpu['mean_block_ms'] / full_cpu['mean_block_ms']),
                'full_ir_max_block_ms': full_cpu['max_block_ms'],
                'hybrid_max_block_ms': hybrid_cpu['max_block_ms'],
                'allocations': [full_cpu['allocations'], hybrid_cpu['allocations']]},
        'note': 'A/B WAVs share one scale; no independent loudness matching was applied.'
    }
    (folder / 'analysis-report.json').write_text(json.dumps(report, indent=2) + chr(10))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
