import sys
from pathlib import Path
import numpy as np
sys.path.insert(0,"pack-development/eqd-hizumitas-circuit")
from spice_calibrate import read_table
work=Path("build/hizumitas-input-study")
data=[read_table(work,f"ac_{s}",5) for s in (.1,.3,.5,.8)]
def pole(stage):
 rows=[]
 for fc in np.geomspace(500,4000,300):
  errors=np.concatenate([y[stage][(m:=(y[0]>=350)&(y[0]<=6500))]+10*np.log10(1+(y[0][m]/fc)**2) for y in data])
  rows.append((np.std(errors),fc,10**(errors.mean()/20)))
 return min(rows)
a,b,c=map(pole,(1,3,4))
print(a,b,c)
src=Path("pack-development/eqd-hizumitas-circuit/HizumitasDSP.cpp").read_text()
for old,new in [("inputGain = 1.9379144",f"inputGain = {a[2]/(.59*22)}"),("8200.0, rate",f"{a[1]}, rate"),("q2Gain = 8.0",f"q2Gain = {b[2]}"),("q3Gain = 8.0",f"q3Gain = {c[2]}"),("q2WeakHz = 2128.5036909",f"q2WeakHz = {b[1]}"),("q3WeakHz = 550.0",f"q3WeakHz = {c[1]}")]:
 assert old in src
 src=src.replace(old,new)
(work/"HizumitasDSP.cpp").write_text(src)
