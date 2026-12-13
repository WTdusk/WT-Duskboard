"""Measure IR predictions against the plugin's preserved stereo reference.

Run PedalPluginProbe <BigSky.vst3> --verify <new-folder> first. Uses NumPy only.
The input is identical on both channels, so one IR per output suffices for this
test. This does not certify independent stereo input or full parameter ranges.
"""
import argparse
import json
import struct
from pathlib import Path

import numpy as np


def read_wav(path):
    raw = path.read_bytes()
    if raw[:4] != b'RIFF' or raw[8:12] != b'WAVE':
        raise ValueError(f'Not WAV: {path}')
    pos, fmt, audio = 12, None, None
    while pos + 8 <= len(raw):
        name, size = struct.unpack_from('<4sI', raw, pos)
        chunk = raw[pos+8:pos+8+size]
        if name == b'fmt ':
            fmt = struct.unpack_from('<HHIIHH', chunk)
            if fmt[0] == 0xfffe and len(chunk) >= 40:
                # WAVE_FORMAT_EXTENSIBLE carries the real format's GUID.
                fmt = (struct.unpack_from('<I', chunk, 24)[0],) + fmt[1:]
        if name == b'data':
            audio = chunk
        pos += 8 + size + size % 2
    if fmt is None or audio is None or fmt[0] != 3 or fmt[5] != 32:
        raise ValueError(f'Expected float32 WAV: {path}')
    values = np.frombuffer(audio, dtype='<f4').reshape(-1, fmt[1]).astype(np.float64)
    if not np.isfinite(values).all():
        raise ValueError(f'Nonfinite samples: {path}')
    return fmt[2], values


def db(v):
    return float(10*np.log10(max(float(v), 1e-40)))


def analyse(folder):
    manifest = json.loads((folder/'verification.json').read_text(encoding='utf-8-sig'))
    rate, signal = read_wav(folder/'input.wav')
    n = len(signal)
    size = 1 << (2*n-1).bit_length()
    spectrum = np.fft.rfft(signal[:, 0], size)
    result = {'sample_rate': rate, 'input': 'Two-second 220 Hz tone, 0.15 peak, 10 ms ramps; then silence',
              'note': 'One default setting per type; no time shift, gain fit or channel summing. '
                      'Waveform residual includes modulation and does not alone measure perceived similarity.',
              'types': []}
    for typ in manifest['types']:
        sub = folder/f'{typ["index"]:02d}'
        sr, captured = read_wav(sub/'impulse.wav')
        _, ref = read_wav(sub/'reference.wav')
        _, repeat = read_wav(sub/'repeat.wav')
        if sr != rate or captured.shape != ref.shape or ref.shape != repeat.shape:
            raise ValueError('Rate/shape mismatch')
        ir = captured/.25
        pred = np.fft.irfft(np.fft.rfft(ir, size, axis=0)*spectrum[:, None], size, axis=0)[:n]
        ref_e = np.sum(ref**2)
        item = {'type': typ['name'], 'ir_peak': float(np.max(np.abs(ir))),
                'reference_peak': float(np.max(np.abs(ref))),
                'prediction_peak': float(np.max(np.abs(pred))),
                'reference_energy_db': db(ref_e), 'prediction_energy_db': db(np.sum(pred**2)),
                'prediction_energy_relative_db': db(np.sum(pred**2)/max(ref_e, 1e-40)),
                'residual_relative_db': db(np.sum((ref-pred)**2)/max(ref_e, 1e-40)),
                'repeat_residual_relative_db': db(np.sum((repeat-captured)**2)/max(np.sum(captured**2), 1e-40)),
                'last_second_ir_energy_relative_db': db(np.sum(ir[-rate:]**2)/max(np.sum(ir**2), 1e-40))}
        result['types'].append(item)
        print(f'{typ["name"]:12} IR peak={item["ir_peak"]:.5g} '
              f'energy ratio={item["prediction_energy_relative_db"]:+.2f} dB '
              f'residual={item["residual_relative_db"]:+.2f} dB '
              f'repeat={item["repeat_residual_relative_db"]:+.2f} dB')
        # Preserve the predicted audio for listening; float32 stereo WAV.
        audio = np.asarray(pred, dtype='<f4').tobytes()
        fmt = struct.pack('<HHIIHH', 3, 2, rate, rate*8, 8, 32)
        payload = b'WAVEfmt '+struct.pack('<I',16)+fmt+b'data'+struct.pack('<I',len(audio))+audio
        (sub/'prediction.wav').write_bytes(b'RIFF'+struct.pack('<I',len(payload))+payload)
    (folder/'analysis.json').write_text(json.dumps(result, indent=2)+'\n',encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    analyse(parser.parse_args().folder)
