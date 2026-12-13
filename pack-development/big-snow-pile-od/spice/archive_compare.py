"""Recover archive AC from the exact DLL and signed candidate-minus-SPICE residual."""
import csv
import hashlib
import json
import zipfile
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from native import Module
from simulate import ARCHIVE, WORK, HERE, run


def old_module():
    plan = json.loads((ARCHIVE/"verify-plan.json").read_text())
    with zipfile.ZipFile(next(ARCHIVE.glob("*.zip"))) as z:
        data = z.read(next(n for n in z.namelist() if n.endswith(".dll")))
    assert hashlib.sha256(data).hexdigest() == plan["dll_sha256"]["candidate"]
    path = WORK/"reference012.dll"
    path.write_bytes(data)
    return Module(path), plan


def transfer(module, c, f, delay):
    rate = 48000
    # Integer-second analysis also supports integer frequencies outside the legacy grid.
    t = np.arange(rate*2)/rate
    x = 1e-6*np.sin(2*np.pi*f*t)
    y = module.render(x,c)[0,rate:]
    z = 2j*np.mean(y*np.exp(-2j*np.pi*f*t[rate:]))/1e-6
    return z*np.exp(2j*np.pi*f*delay/rate)


def main():
    module, plan = old_module()
    jobs = {k:p for k,kind,p in plan["jobs"] if kind=="ac"}
    with (ARCHIVE/"verify.csv").open() as stream:
        rows = [r for r in csv.DictReader(stream) if r["group"] in jobs and r["dsp"]=="candidate"]

    def compare(r):
        p = jobs[r["group"]]
        f = int(r["frequency"])
        c = [p["gain"],p["gain"],p["tone"],p["volume"],(p["voice"]-1)/5,
             (p["band"]-1)/4,p["channel"],p["boost"],.5,0,0]
        old = transfer(module,c[:8],f,16)
        ref = old / (10**(float(r["gain_db"])/20)*np.exp(1j*np.deg2rad(float(r["phase_deg"]))))
        result = dict(group=r["group"], hz=f, archived_db=20*np.log10(abs(ref)), archived_phase=np.angle(ref,deg=True))
        for resistance in (1000,4700):
            z = complex(*run(c,f,.08,rband=resistance)[0,1:])
            result[f"mag_error_{resistance}"] = 20*np.log10(abs(z/ref))
            result[f"phase_error_{resistance}"] = np.angle(z/ref,deg=True)
        return result

    with ThreadPoolExecutor(4) as pool:
        measured = list(pool.map(compare,rows))
    with (HERE/"archive-ac.csv").open("w",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=measured[0]); writer.writeheader(); writer.writerows(measured)
    print({k:np.median(np.abs([r[k] for r in measured])) for k in measured[0] if "error" in k})


if __name__ == "__main__":
    main()

