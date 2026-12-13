"""Bracket uncertain junction saturation currents and BJT beta on fixed FIT cases."""
import json
import subprocess
import tempfile
from pathlib import Path
import numpy as np
from calibrate import CONFIG, rms
from simulate import HERE, NG, WORK, deck, run


def main():
    rows=[]
    for case in (3,4,5):
        j=CONFIG["fit"][case]
        args=j["controls"],j["frequency"],j["amp"],True
        nominal=run(*args)
        for factor in (.5,2.):
            source=deck(*args)
            for original in ("2e-18","2.5n","5e-14"):
                value=float(original.rstrip("n"))*(1e-9 if original.endswith("n") else 1)
                source=source.replace("Is="+original+" ","Is="+str(value*factor)+" ")
            for beta in (160,700):
                source=source.replace(f"Bf={beta} ",f"Bf={beta*factor} ")
            with tempfile.TemporaryDirectory(dir=WORK) as cwd:
                path=Path(cwd)
                (path/"case.cir").write_text(source)
                subprocess.run([NG,"-b","case.cir"],cwd=path,check=True,capture_output=True)
                wave=np.loadtxt(path/"data.dat")
                assert np.isfinite(wave).all() and wave[-1,0]>=.079999
            t=np.arange(.055,.079,1/48000)
            ref=np.interp(t,nominal[:,0],nominal[:,1])
            test=np.interp(t,wave[:,0],wave[:,1])
            rows.append(dict(fit_case=case,factor=factor,rms_delta_db=20*np.log10(rms(test)/rms(ref)),
                             wave_pct=100*rms(test-ref)/rms(ref)))
    (HERE/"device-sensitivity.json").write_text(json.dumps(rows,indent=2))


if __name__=="__main__":
    main()

