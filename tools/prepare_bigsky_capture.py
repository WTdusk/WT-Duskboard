"""Generate explicit, resumable BigSky authoring jobs from the source audit.

Special controls never enter the capture grid. Predelay is captured at zero and
implemented once in the runtime. Magneto/Nonlinear use their actual secondary
common control (Feedback), so that dimension is measured instead.
"""
import argparse
import json
from pathlib import Path

MAPPING = [(4,5,6,7),(13,14,15,16),(21,22,23,24),(29,30,31,32),
           (40,41,42,43),(50,51,52,53),(62,63,64,65),(72,73,74,75),
           (81,82,83,84),(90,91,92,93),(98,99,100,101),(107,108,109,110)]


def knots(default):
    return [0.0, default if .05 < default < .95 else .5, 1.0]


def prepare(audit):
    jobs, types = [], []
    for t, indices in zip(audit['types'], MAPPING):
        index = t['index']
        params = t['parameters']
        defaults = [params[i]['value'] for i in indices]
        decay, tone = knots(defaults[0]), knots(defaults[2])
        feedback = knots(defaults[1]) if index in (4,5) else [0.0]
        types.append(dict(index=index, name=t['name'], decay=decay, tone=tone,
                          secondary=feedback, defaults=defaults,
                          secondary_mode='feedback' if index in (4,5) else 'predelay',
                          source_parameter_indices=indices))
        for d, dv in enumerate(decay):
            for c, cv in enumerate(tone):
                for f, fv in enumerate(feedback):
                    jobs.append(dict(id=f't{index:02d}_d{d}_t{c}_s{f}', type=index,
                                     decay=dv, tone=cv, secondary=fv, mod=0.0,
                                     conditioned=index==11,
                                     amplitude=.015625 if index==11 else .25))
    return dict(output='bigsky-matrix-capture', max_seconds=120, tail_db=-70,
                sample_rate=48000, types=types, jobs=jobs)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('audit', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    data = prepare(json.loads(args.audit.read_text(encoding='utf-8-sig')))
    args.output.write_text(json.dumps(data, indent=2)+'\n', encoding='utf-8')
    print(f'{len(data["jobs"])} states, independent left/right probes, 12 types')
