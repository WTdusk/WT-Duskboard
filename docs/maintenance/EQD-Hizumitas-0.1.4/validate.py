import sys,json,csv
from pathlib import Path
import numpy as np
sys.path.insert(0,"pack-development/eqd-hizumitas-circuit")
from calibrate_drive import HOLDOUT,levels,stimulus,spice_bank,NAM_FIT
from compare_nam import load,render,compare_holdout
from spice_calibrate import read_table,alias_probe
w=Path("build/hizumitas-input-study")
prev=Path("build/hizumitas-circuit-0.1.3")
fresh=[(.13,.43,.56,2280,.003),(.32,.61,.74,4120,.005),(.65,.26,.38,580,.032),(.91,.35,.69,2780,.11)]
new=spice_bank(w.resolve(),fresh,"fresh")
rows=[]
for tag,cases in [("new",fresh),("regression",HOLDOUT)]:
 for i,case in enumerate(cases):
  s,t,v,f,a=case
  if tag=="new": ref=new[i][-1]
  else:
   tm,*_,out=read_table(prev/"holdout-spice",f"final_{i:02}",5)
   ref=levels(np.interp(np.arange(8400)/48000,tm,out),f)
  x=stimulus(f,a,8400)
  row=[tag,s,t,v,f,a]
  for path in [prev/"stage/runtime/windows-x64/HizumitasDSP.dll",w/"HizumitasDSP.dll"]:
   dll,api=load(path)
   h=levels(render(api,(x,x),(s,t,v))[0],f)-20*np.log10(.3531215)-ref
   odd=(ref[[2,4]]-ref[0])>-45
   row.extend([round(float(h[0]),3),round(float(max(abs(h[[2,4]][odd]-h[0]),default=0)),3)])
  rows.append(row)
  print(row,flush=True)
with (w/"results.csv").open("w",newline="") as stream:
 writer=csv.writer(stream)
 writer.writerow("set sustain tone volume hz peak oldH1 oldOdd newH1 newOdd".split())
 writer.writerows(rows)
d1,old=load(prev/"stage/runtime/windows-x64/HizumitasDSP.dll")
d2,new=load(w/"HizumitasDSP.dll")
compare_holdout(w,Path("build/hizumitas-circuit-0.1.1/holdout-nam"),old,new,NAM_FIT)
print(alias_probe(new))
