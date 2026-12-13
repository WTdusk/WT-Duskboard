"""Estimate per-channel IR tail-energy storage bounds without changing audio."""
import argparse
import json
from pathlib import Path
import numpy as np
from analyse_bigsky_ir import read_wav


def analyse(pack, output):
    bank = json.loads((pack / 'ir/bank.json').read_text(encoding='utf-8'))
    levels = [-90, -80, -70]
    rows = []
    for state in bank['states']:
        path = (pack / state['file']).resolve()
        if not path.is_relative_to(pack.resolve()):
            raise ValueError('Matrix outside pack')
        rate, audio = read_wav(path)
        n, channels = audio.shape
        if channels != 4 or n != state['samples'] or rate != 48000:
            raise ValueError('Unexpected matrix format')
        ends = {db: 0 for db in levels}
        for c in range(4):
            tail = np.cumsum(np.square(audio[::-1, c]), dtype=np.float64)[::-1]
            for db in levels:
                threshold = tail[0] * 10 ** (db / 10)
                # Retain through the last sample whose remaining energy exceeds the bound.
                cut = int(np.searchsorted(-tail, -threshold, side='left')) if tail[0] > 0 else 0
                ends[db] = max(ends[db], cut)
        # Keep at least .25 sec and add 20 ms safety beyond the energy bound.
        ends = {db: min(n, max(12000, cut + 960)) for db, cut in ends.items()}
        rows.append(dict(file=state['file'], type=state['type'], samples=n,
                         tail_converged=state.get('tail_converged'),
                         estimated_samples={str(db): cut for db, cut in ends.items()}))
    summary = []
    for db in levels:
        original = sum(r['samples'] for r in rows) * 16
        proposed = sum(r['estimated_samples'][str(db)] for r in rows) * 16
        summary.append(dict(per_channel_remaining_energy_db=db, original_pcm_bytes=original,
                            estimated_pcm_bytes=proposed, potential_saved_bytes=original-proposed,
                            potential_saved_percent=round(100*(original-proposed)/original, 3)))
    report = dict(note='Analysis only. Each of four paths is bounded relative to its own total energy. '
                  'Does not prove inaudibility, interpolation fidelity or arbitrary-input error. '
                  'No samples, bank or release changed; existing incomplete tails remain incomplete. '
                  'No new fade is modelled; thresholds are relative energy, not absolute dBFS.',
                  summary=summary, states=rows)
    if output.exists(): raise ValueError('Choose a new report path')
    output.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('pack', type=Path)
    p.add_argument('output', type=Path)
    a = p.parse_args()
    analyse(a.pack, a.output)
