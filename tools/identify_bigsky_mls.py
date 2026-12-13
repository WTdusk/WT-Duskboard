"""Derive experimental linear responses from the preserved periodic MLS captures.

These responses include nonlinear identification noise. This tool records that
noise rather than treating a periodic recording as a finished impulse response.
It never overwrites source recordings or updates the development bank itself.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path

import numpy as np
from analyse_bigsky_ir import read_wav


def sequence(power):
    masks = {20: 0x90000, 21: 0x140000, 22: 0x300000}
    n = (1 << power) - 1
    result = np.empty(n, dtype=np.float64)
    seed = 1
    for i in range(n):
        bit = seed & 1
        result[i] = 1 if bit else -1
        seed = (seed >> 1) ^ ((-bit) & masks[power])
        if seed == 1 and i != n-1:
            raise ValueError('MLS returned before the full period')
    if seed != 1:
        raise ValueError('MLS did not complete its period')
    return result


def write_matrix(path, signal, rate):
    audio = np.asarray(signal, dtype='<f4').tobytes()
    fmt = struct.pack('<HHIIHH', 3, 4, rate, rate*16, 16, 32)
    payload = b'WAVEfmt '+struct.pack('<I', 16)+fmt+b'data'+struct.pack('<I', len(audio))+audio
    path.write_bytes(b'RIFF'+struct.pack('<I', len(payload))+payload)


def identify(jobs_path, output):
    config = json.loads(jobs_path.read_text(encoding='utf-8-sig'))
    root = jobs_path.parent/config['output']
    output.mkdir(exist_ok=False)
    spectra = {}
    results = []
    for job in config['jobs']:
        key = job['id']
        report = json.loads((root/(key+'.json')).read_text(encoding='utf-8-sig'))
        if report['job'] != job or report['identification'] != 'periodic_noise':
            raise ValueError('Source recording differs from requested job')
        power = job['period_power']
        if power not in spectra:
            x = sequence(power)
            xf = np.fft.rfft(x)
            # Every non-DC bin of a maximal binary sequence has equal energy.
            if not np.allclose(np.abs(xf[1:])**2, len(x)+1, rtol=1e-7):
                raise ValueError('Excitation spectrum is not a maximal sequence')
            spectra[power] = xf
        sr, recorded = read_wav(root/(key+'.wav'))
        n = (1 << power)-1
        if sr != 48000 or recorded.shape != (n, 4) or report['source_latency_removed'] != 0:
            raise ValueError('Unexpected periodic matrix or latency convention')
        response = np.fft.irfft(np.fft.rfft(recorded, axis=0)/spectra[power][:, None], n, axis=0)
        response = np.roll(response, -report['source_latency_samples'], axis=0)
        # Remove DC measurement offset; DC is not excited at useful amplitude.
        response -= response.mean(axis=0)
        energy = float(np.sum(response**2))
        late = response[-sr:]
        path = output/(key+'.wav')
        write_matrix(path, response, sr)
        item = dict(id=key, samples=n, peak=float(np.max(np.abs(response))),
                    energy=energy, last_second_rms=float(np.sqrt(np.mean(late**2))),
                    last_second_energy_db=float(10*np.log10(max(np.sum(late**2)/energy, 1e-40))),
                    source_sha256=hashlib.file_digest((root/(key+'.wav')).open('rb'), 'sha256').hexdigest(),
                    sha256=hashlib.file_digest(path.open('rb'), 'sha256').hexdigest(),
                    source_report=str((root/(key+'.json')).resolve()),
                    limitation='Experimental linear estimate; includes nonlinear/time-varying noise; no tail convergence claim')
        results.append(item)
        (output/(key+'.json')).write_text(json.dumps(item, indent=2)+'\n', encoding='utf-8')
        print(key, item['peak'], item['last_second_energy_db'], flush=True)
    (output/'identification.json').write_text(json.dumps(results, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('jobs', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    identify(args.jobs, args.output)
