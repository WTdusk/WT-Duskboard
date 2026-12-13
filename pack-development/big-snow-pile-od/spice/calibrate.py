"""Use FIT for adjustment; HOLD requires a matching pre-existing freeze manifest."""
import argparse
import csv
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
import numpy as np

from native import DLL, Module
from simulate import HERE, run

PLAN = HERE/"plan.json"
CONFIG = json.loads(PLAN.read_text())
RATE = 48000
DELAY = 8


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def db(x):
    return 20*np.log10(np.maximum(np.abs(x),1e-30))


def rms(x):
    return np.sqrt(np.mean(np.square(x)))


def trans_metrics(sample, ref, f):
    # Exact integer-cycle window resampled from both independent time grids.
    cycles = max(1,int(.025*f))
    t = .079 - np.arange(2048,0,-1)*cycles/(2048*f)
    x, y = sample(t), np.interp(t,ref[:,0],ref[:,1])
    ph = np.exp(-2j*np.pi*np.arange(1,6)[:,None]*f*t)
    a,b = ph@x,ph@y
    result = dict(rms_db=db(rms(x)/rms(y)),fund_db=db(a[0]/b[0]),wave_pct=100*rms(x-y)/rms(y))
    for h in range(1,5):
        if db(b[h]/b[0])>-40:
            result[f"h{h+1}_db"]=db((a[h]/a[0])/(b[h]/b[0]))
    return result


def measure(pair, module):
    i, job = pair
    c, freq, amp = job["controls"],job["frequency"],job["amp"]
    freqs = np.array(job["ac_hz"])
    t = np.arange(RATE*2)/RATE
    excitation = np.zeros_like(t)
    for f in freqs:
        excitation+=1e-6*np.sin(2*np.pi*f*t)
    out = module.render(excitation,c,block=1024)[0,RATE:]
    rows=[]
    for f in freqs:
        dsp=2j*np.mean(out*np.exp(-2j*np.pi*f*(t[RATE:]-DELAY/RATE)))/1e-6
        ref=complex(*run(c,int(f),amp)[0,1:])
        ratio=dsp/ref
        rows.append(dict(case=i,kind="ac",hz=int(f),gain_db=db(ratio),phase_deg=np.angle(ratio,deg=True)))
    t=np.arange(round(.08*RATE)+DELAY+2)/RATE
    dsp=module.render(amp*np.sin(2*np.pi*freq*t),c)[0]
    ref=run(c,freq,amp,True)
    result=trans_metrics(lambda w:np.interp(w+DELAY/RATE,t,dsp),ref,freq)
    rows.append(dict(case=i,kind="tran",hz=freq,**result))
    return rows


def summarize(rows):
    out={}
    for k,limit in CONFIG["thresholds"].items():
        points=[(abs(r[k]),r["case"],r["hz"]) for r in rows if k in r]
        if not points: continue
        worst,case,hz=max(points)
        out[k]=dict(median=float(np.median([p[0] for p in points])),worst=worst,case=case,hz=hz,
                    count=len(points),limit=limit,passed=bool(worst<=limit))
    return out


def freeze():
    files=[DLL,PLAN,HERE/"palisades.cir.in",HERE/"simulate.py",HERE/"calibrate.py",HERE.parent/"PalisadesDSP.cpp",HERE.parent/"DeviceTables.inc"]
    return {p.name:sha(p) for p in files}


def main(split):
    locked=HERE/"freeze.json"
    if split=="freeze":
        locked.write_text(json.dumps(freeze(),indent=2)); return
    if split=="hold" and json.loads(locked.read_text())!=freeze():
        raise ValueError("Freeze identity mismatch")
    module=Module()
    assert module.roles==CONFIG["controls"]
    with ThreadPoolExecutor(4) as pool:
        rows=[row for case in pool.map(lambda p:measure(p,module),enumerate(CONFIG[split])) for row in case]
    with (HERE/(split+".csv")).open("w",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=["case","kind","hz",*CONFIG["thresholds"]])
        writer.writeheader(); writer.writerows(rows)
    summary=summarize(rows)
    (HERE/(split+".json")).write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=1))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("split",choices=["fit","freeze","hold"])
    main(parser.parse_args().split)

