"""Numerical parity of identical renderer jobs before/after an engine change.

Timing is recorded for diagnosis; runs are not pinned and do not establish a
DAW real-time guarantee. Both runs must use the same audio floating-point mode.
"""
import argparse
import json
from pathlib import Path
import numpy as np


def compare(before, after, output):
    a=json.loads((before/'report.json').read_text());b=json.loads((after/'report.json').read_text())
    if a.get('audio_denormals_flushed')!=b.get('audio_denormals_flushed'):
        raise ValueError('Floating-point environments differ')
    old={r['job']['id']:r for r in a['types']};new={r['job']['id']:r for r in b['types']}
    if old.keys()!=new.keys(): raise ValueError('Different job sets')
    rows=[]
    for key,r in old.items():
        s=new[key]
        if r['job']!=s['job']: raise ValueError('Control trajectory differs')
        x=np.fromfile(before/(key+'.f32'),dtype='<f4').astype(float)
        y=np.fromfile(after/(key+'.f32'),dtype='<f4').astype(float)
        if x.shape!=y.shape or not len(x) or len(x)%2 or not np.isfinite(x).all() or not np.isfinite(y).all():
            raise ValueError('Audio format, length or finite-value failure')
        delta=y-x
        row=dict(id=key,type=s['type'],peak_error=float(np.max(np.abs(delta))),rms_error=float(np.sqrt(np.mean(delta*delta))),
                 peak=s['peak'],allocations=s['allocations'],mean_block_ms_before=r['mean_block_ms'],
                 mean_block_ms_after=s['mean_block_ms'],max_block_ms_after=s['max_block_ms'])
        rows.append(row)
        print(key,'peak error',row['peak_error'],'mean ms',row['mean_block_ms_before'],row['mean_block_ms_after'],flush=True)
    passed=all(r['peak_error']<1e-4 and r['allocations']==0 for r in rows)
    output.write_text(json.dumps(dict(note=__doc__,passed=passed,audio_denormals_flushed=b.get('audio_denormals_flushed'),jobs=rows),indent=2),encoding='utf-8')
    if not passed: raise ValueError('Engine change failed numerical parity or allocation check')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ['before','after','output']:p.add_argument(name,type=Path)
    args=p.parse_args();compare(args.before,args.after,args.output)
