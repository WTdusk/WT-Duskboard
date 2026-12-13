"""Direct Windows ABI audio tests. Run with python check_dsp.py."""
import hashlib
import json
import platform
import sys
import time
from pathlib import Path

import numpy as np

BASE = Path(__file__).resolve().parent
sys.path.insert(0,str(BASE/"spice"))
from native import Buffers, DLL, Module, P
from simulate import DEFAULT

RATES = [8000,11025,16000,22050,32000,44100,48000,88200,96000,176400,
         192000,352800,384000,705600,768000]
BLOCKS = [1,2,7,31,64,127,128,257,511,1024,2047,2048]


def check(module):
    rng=np.random.default_rng(289)
    clean=rng.normal(0,.13,(2,4099)).astype("f")
    dirty=clean.copy()
    dirty[0,[11,122,400]]=[np.nan,np.inf,-np.inf]
    sanitized=np.nan_to_num(dirty,nan=0,posinf=0,neginf=0)
    expected=np.zeros_like(clean)
    delay=module.lib.pedal_native_latency_48k()
    assert delay==8
    expected[:,delay:]=sanitized[:,:-delay]
    for rate in RATES:
        ref=module.render(sanitized,DEFAULT,rate,2048)
        assert np.isfinite(ref).all() and np.max(abs(ref[:,-256:]))>.001
        for block in BLOCKS:
            wet=module.render(dirty,DEFAULT,rate,block,inplace=True)
            np.testing.assert_array_equal(wet,ref)
            dry=module.render(dirty,DEFAULT,rate,block,enabled=False,inplace=True)
            np.testing.assert_array_equal(dry,expected)
    stress=clean.copy()
    stress[:,1:21]=np.finfo("f").max
    for c in [[0]*11,[1]*11,[np.nan,np.inf,-np.inf]*3+[np.nan,np.inf]]:
        for rate in (8000,48000,768000):
            out=module.render(stress,c,rate,127)
            assert np.isfinite(out).all() and np.max(np.abs(out))<=32
    # Each stereo lane must match the same lane run without the other input.
    for i in range(2):
        solo=np.zeros_like(clean); solo[i]=clean[i]
        np.testing.assert_array_equal(module.render(solo,DEFAULT)[i],module.render(clean,DEFAULT)[i])
    return len(RATES)*len(BLOCKS)


def bench(module):
    rng=np.random.default_rng(312)
    ins=rng.normal(0,.1,(2,128)).astype("f")
    out=np.empty_like(ins)
    a=Buffers(*(v.ctypes.data_as(P) for v in ins))
    b=Buffers(*(v.ctypes.data_as(P) for v in out))
    c=np.array([.8,.8,.65,.7,.8,.75,1,1,.75,1,1],dtype="f")
    params=c.ctypes.data_as(P)
    inst=module.api.create(48000,128)
    times=[]
    try:
        for frame in range(1400):
            start=time.perf_counter_ns()
            module.api.process(inst,a,b,128,params,1)
            end=time.perf_counter_ns()
            if frame>=200: times.append((end-start)/1000)
        assert np.isfinite(out).all()
        # Change every control, bypass state, and callback length on the same instance.
        for frame in range(500):
            c[:]=rng.uniform(0,1,11)
            frames=int(rng.integers(1,129))
            module.api.process(inst,a,b,frames,params,frame%3!=0)
            assert np.isfinite(out[:,:frames]).all()
    finally:
        module.api.destroy(inst)
    return dict(median_us=np.median(times),p95_us=np.percentile(times,95),period_us=128e6/48000,
                callbacks=len(times),processor=platform.processor())


def alias(module):
    rows=[]
    f=6100
    for rate in [48000,96000,192000]:
        t=np.arange(rate)/rate
        c=[.8,.75,.6,.72,.4,.75,1,0,.5,1,1]
        y=module.render(.24*np.sin(2*np.pi*f*t),c,rate,256)[0,rate//2:]
        spectrum=np.abs(np.fft.rfft(y.astype("d")))
        def relative(hz):
            return 20*np.log10(max(spectrum[int(hz/2)],1e-30)/spectrum[int(f/2)])
        def fold(h):
            return abs((h*f+rate/2)%rate-rate/2)
        first=next(h for h in range(2,40) if h*f>rate/2)
        rows.append(dict(rate=rate,fifth_hz=fold(5),fifth_folded=bool(5*f>rate/2),
                         fifth_dbc=relative(fold(5)),first_folded_order=first,
                         first_folded_hz=fold(first),first_folded_dbc=relative(fold(first))))
    return rows


if __name__=="__main__":
    module=Module()
    assert module.api.version==1 and module.roles==json.loads((BASE/"spice/plan.json").read_text())["controls"]
    result=dict(dll_sha256=hashlib.sha256(DLL.read_bytes()).hexdigest(),rate_block_pairs=check(module),
                rates=RATES,blocks=BLOCKS,benchmark=bench(module),alias=alias(module),passed=True)
    (BASE/"spice/runtime.json").write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))

