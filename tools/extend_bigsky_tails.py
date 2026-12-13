"""Extend source tails predicted to converge within the 180 s limit.

Persistent/growing feedback is excluded. Completion requires two quiet windows,
unchanged controls and a matching prefix of the original source recording.
"""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from analyse_bigsky_ir import read_wav


def prepare(root, output):
    original=json.loads((root/'bigsky-matrix-jobs.json').read_text(encoding='utf-8'))
    slopes=json.loads((root/'bigsky-tail-limit-analysis.json').read_text(encoding='utf-8'))
    chosen=[]
    for row in slopes:
        slope=row['slope_db_per_second']
        extra=(-70-row['last_window_db'])/slope if slope<-.05 else float('inf')
        if 0<extra<55:
            chosen.append(row['id'])
    jobs=[j for j in original['jobs'] if j['id'] in chosen]
    if len(jobs)!=len(chosen) or not jobs: raise ValueError('Missing candidate jobs')
    output.write_text(json.dumps(dict(output='bigsky-extended-tails',max_seconds=180,
        tail_db=-70,sample_rate=48000,jobs=jobs),indent=2)+'\n',encoding='utf-8')
    print('Extend finite tails:',chosen)


def merge(root, bank_file, output):
    bank=json.loads(bank_file.read_text(encoding='utf-8'))
    jobs=json.loads((root/'bigsky-extended-tail-jobs.json').read_text(encoding='utf-8'))['jobs']
    report=[]
    for job in jobs:
        key=job['id'];folder=root/'bigsky-extended-tails'
        old=json.loads((root/'bigsky-matrix-capture'/(key+'.json')).read_text(encoding='utf-8-sig'))
        new=json.loads((folder/(key+'.json')).read_text(encoding='utf-8-sig'))
        if new['job']!=job or old['job']!=job or new['parameters']!=old['parameters']:
            raise ValueError('Capture controls or factory specials changed')
        if not new['tail_converged']: raise ValueError('Extended tail did not converge: '+key)
        sr,a=read_wav(root/'bigsky-matrix-capture'/(key+'.wav'))
        sr2,b=read_wav(folder/(key+'.wav'))
        if sr!=sr2 or len(b)<=len(a): raise ValueError('Tail extension did not add samples')
        prefix=a[:-old['fade_samples']]
        peak=float(np.max(np.abs(prefix-b[:len(prefix)])))
        if peak>1e-6: raise ValueError('Extended capture prefix differs: '+key)
        sha=hashlib.sha256((folder/(key+'.wav')).read_bytes()).hexdigest()
        state=next(s for s in bank['states'] if Path(s['file']).stem==key)
        state.update(file=(folder/(key+'.wav')).relative_to(root).as_posix(),samples=len(b),sha256=sha,tail_converged=True)
        report.append(dict(id=key,old_seconds=len(a)/sr,seconds=len(b)/sr,
                           matching_prefix_peak_error=peak,tail_converged=True,sha256=sha))
    bank['tail_extensions']=report
    completed={r['id'] for r in report}
    bank['limitations']=[note for note in bank.get('limitations',[])
                         if not any(note.startswith(key+':') for key in completed)]
    output.write_text(json.dumps(bank,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mode',choices=['prepare','merge'])
    p.add_argument('root',type=Path);p.add_argument('output',type=Path);p.add_argument('--bank',type=Path)
    a=p.parse_args()
    if a.mode=='prepare': prepare(a.root,a.output)
    else: merge(a.root,a.bank,a.output)
