"""Offline circuit renderer. Controls use native ABI order, normalized to [0,1]."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from string import Template

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WORK = ROOT / "build" / "palisades-cal"
NG = ROOT / "third_party/ngspice/Spice64/bin/ngspice_con.exe"
ARCHIVE = ROOT / "release/Packs/EQD-Palisades-Circuit-0.1.2-Preview"
DEFAULT = [.5, .35, .5, .58, .4, .5, 0, 0, .5, 0, 0]
VOICES = [
    "* open feedback",
    "Da clip minus bat\nDb minus clip bat",
    "Da clip minus si\nDb minus clip si",
    "Da clip minus d916\nDb minus midpoint d916\nDc midpoint clip d916",
    "M1 minus minus clip clip fet\nM2 clip clip irnode irnode fet\nDi minus irnode ir\nRleak irnode minus 1g",
    "Da clip minus green\nDb minus clip green",
]


def audio(x):
    return x**(np.log(.1)/np.log(.5))


def deck(c, f, amp, transient, step=1e-6, wiring="drawing", rband=1000):
    if len(c) != 11 or not all(0 <= v <= 1 for v in c):
        raise ValueError("Expected eleven normalized controls")
    a, b, t, v, voice, band, channel, boost, level, bright, buffer = c
    drawing = wiring == "drawing"
    volume = v if drawing else audio(v)
    output = "boosted" if boost >= .5 else "od"
    if transient:
        analysis = f"tran {step} 80m 0 {step}\nwrdata data.dat v({output})"
    else:
        analysis = f"ac lin 1 {f} {f}\nwrdata data.dat v({output})"
    feedback = (10000 if drawing else 22000) + b*1e6 if channel >= .5 else 22000 + 500000*audio(a)
    return Template((HERE / "palisades.cir.in").read_text()).substitute(
        frequency=f, amp=amp, analysis=analysis, rband=rband, band_return="vcc" if drawing else "ref", feedback=feedback,
        cband=["33n","68n","220n","1u","10u"][int(band*4+.5)],
        input_node="e1" if buffer >= .5 else "jack", diodes=VOICES[int(voice*5+.5)],
        bright_cap="68n" if bright >= .5 else "150n", tone_left=max(.01, (1-t)*5000),
        tone_right=max(.01, t*5000), vol_feed=1000 if drawing else 10000,
        vol_top=max(.01, 1e5*(1-volume)), vol_bottom=max(.01, 1e5*volume),
        vol_couple="100n" if drawing else "1u", out_c="10u" if drawing else "100n",
        out_r=100 if drawing else 1000, out_pd="1meg" if drawing else "100k",
        boost_in="od" if boost >= .5 else "idle", boost_input_r=100000 if drawing else .01,
        boost_foot=4700 if drawing else .01, boost_top=max(.01,1e5*(1-level)),
        boost_bottom=max(.01,1e5*level), out_node=output)


def run(c, f, amp, transient=False, **options):
    source = deck(c, f, amp, transient, **options)
    folder = WORK / hashlib.sha256(source.encode()).hexdigest()[:20]
    folder.mkdir(exist_ok=True, parents=True)
    cache = folder / "wave.npz"
    if not cache.exists():
        (folder / "case.cir").write_text(source)
        proc = subprocess.run([NG, "-b", "case.cir"], cwd=folder,
                              capture_output=True, timeout=150)
        log = (proc.stdout + proc.stderr).decode(errors="replace")
        (folder / "ngspice.log").write_text(log, encoding="utf8")
        if proc.returncode or "aborted" in log.lower() or "error:" in log.lower():
            raise RuntimeError(str(folder) + log[-1200:])
        x = np.atleast_2d(np.loadtxt(folder / "data.dat"))
        if not np.isfinite(x).all() or (transient and x[-1,0] < .079999):
            raise ValueError(f"Incomplete analysis in {folder}")
        np.savez_compressed(cache, x=x)
        (folder / "data.dat").unlink()
    with np.load(cache) as data:
        return data["x"]


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--controls", type=json.loads, default=DEFAULT)
    p.add_argument("--frequency", type=float, default=1000)
    p.add_argument("--amp", type=float, default=.1)
    p.add_argument("--tran", action="store_true")
    p.add_argument("--wiring", choices=["drawing","assignment"], default="drawing")
    args = p.parse_args()
    print(run(args.controls, args.frequency, args.amp, args.tran, wiring=args.wiring)[-1])

