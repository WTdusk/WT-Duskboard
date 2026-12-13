"""Characterize the feedback elements and the loaded boost transistor with ngspice."""
from pathlib import Path
import subprocess
import numpy as np
from simulate import DEFAULT, HERE, WORK, NG, VOICES, deck


def sweep(name, circuit):
    cwd = WORK / name
    cwd.mkdir(exist_ok=True, parents=True)
    (cwd/"table.cir").write_text(circuit)
    p = subprocess.run([NG,"-b","table.cir"],cwd=cwd,capture_output=True,check=True)
    if b"aborted" in p.stderr.lower():
        raise ValueError(p.stderr)
    return np.loadtxt(cwd/"table.dat")


def main():
    source = deck(DEFAULT,440,.1,False)
    models = source[source.index(".model rect"):source.index(".control")]
    arrays = []
    for i, voice in enumerate(VOICES):
        values = sweep(f"diodes{i}", "Feedback current vs voltage\nVs clip 0 0\nVm minus 0 0\n"+
                       voice+"\n"+models+""".control
set wr_singlescale
set numdgt=12
dc Vs -4 4 .002
wrdata table.dat i(Vm)
quit
.endc
.end
""")
        arrays.append(values[:,1])
    # Nominal DC collector and base voltages are measured at the assembled circuit OP.
    c = DEFAULT.copy()
    c[7] = 1
    s = deck(c,440,.1,False)
    dc = sweep("boost-op",s.replace("wrdata dc.dat v(vcc) v(ref) v(plus) v(clip) v(toneout) v(e4) v(coll)",
                                     "wrdata table.dat v(vboost) v(b5) v(coll)").replace("wrdata data.dat", "*"))
    rail, base, collector = dc[-3:]
    values = sweep("boost-curve",f"""Loaded Darlington with coupling caps at OP voltage
Vs src 0 0
Vbase offset src {base}
Rin offset b5 100k
Vcc vcc 0 {rail}
Vload bias 0 {collector}
Rload bias coll 102k
Rc vcc coll 10k
Rf coll b5 10meg
Re em 0 1k
Qa coll b5 be darlington
Qb coll be em darlington
{models}
.control
set wr_singlescale
set numdgt=12
dc Vs -4 4 .002
wrdata table.dat v(coll) i(Vbase)
quit
.endc
.end
""")
    arrays.extend([values[:,1]-collector, -values[:,2]])
    names = ["voice"+str(i) for i in range(6)]+["boostVoltage","boostCurrent"]
    lines = ["// Generated from ngspice by spice/device_tables.py. Grid -4..4 V in 2 mV steps."]
    for name, array in zip(names,arrays):
        assert len(array)==4001 and np.isfinite(array).all()
        lines.append("static constexpr double "+name+"[] = {")
        lines += [", ".join(f"{n:.9g}" for n in array[i:i+8])+"," for i in range(0,len(array),8)]
        lines.append("};")
    (HERE.parent/"DeviceTables.inc").write_text("\n".join(lines)+"\n")


if __name__=="__main__":
    main()

