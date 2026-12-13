import sys
from pathlib import Path
import numpy as np
sys.path.insert(0,"pack-development/eqd-hizumitas-circuit")
from spice_calibrate import simulate,read_table
work=Path("build/hizumitas-input-study").resolve()
for s in (.1,.3,.5,.8):
 name=f"ac_{s}"
 simulate(work,name,{"sustain":s},"ac dec 24 40 12000\nwrdata "+name+".tsv db(v(c1)) db(v(sustain_w)/v(c1)) db(v(c2)/v(sustain_w)) db(v(c3)/v(c2))")
 f,*stage=read_table(work,name,5)
 print(s,[(round(f[i]),np.round(np.array(stage)[:,i],1).tolist()) for i in [np.argmin(abs(f-x)) for x in (200,700,2000,3800,6000)]])
