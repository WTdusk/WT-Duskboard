"""Assemble the local evidence, including separately identified archive discrepancies."""
import csv
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from archive_compare import old_module
from calibrate import CONFIG, DLL, HERE, RATE, freeze, rms, sha, trans_metrics
from simulate import ARCHIVE, DEFAULT, NG, ROOT, WORK, deck, run


def archive_transient():
    old,plan=old_module()
    with (ARCHIVE/"verify.csv").open() as stream:
        residuals={r["group"]:r for r in csv.DictReader(stream) if r["dsp"]=="candidate"}
    rows=[]
    for group,kind,j in plan["jobs"]:
        if kind!="tr": continue
        c=[j["gain"],j["gain"],j["tone"],j["volume"],(j["voice"]-1)/5,(j["band"]-1)/4,
           j["channel"],j["boost"],.5,0,0]
        f=j["frequency"]; t=np.arange(4000)/RATE
        y=old.render(j["amp"]*np.sin(2*np.pi*f*t),c[:8])[0]
        ref=run(c,f,j["amp"],True)
        delta=trans_metrics(lambda w:np.interp(w+16/RATE,t,y),ref,f)
        archived=residuals[group]
        row=dict(group=group,voice=j["voice"],band=j["band"],hz=f,
                 old_dll_vs_rebuilt_wave_pct=delta["wave_pct"],old_dll_vs_archive_wave_pct=float(archived["wave_pct"]))
        for key in ["rms_db","fund_db","h2_db","h3_db","h4_db","h5_db"]:
            if key in delta and archived[key]:
                row["rebuilt_minus_inferred_"+key]=float(archived[key])-delta[key]
        rows.append(row)
    keys=list(dict.fromkeys(k for r in rows for k in r))
    with (HERE/"archive-tran.csv").open("w",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=keys); writer.writeheader(); writer.writerows(rows)
    return rows


def main():
    assert freeze()==json.loads((HERE/"freeze.json").read_text())
    fit,hold=CONFIG["fit"],CONFIG["hold"]
    for key in ("controls","amp","frequency","ac_hz"):
        def group(cases):
            return {tuple(j[key]) if isinstance(j[key],list) else j[key] for j in cases}
        assert group(fit).isdisjoint(group(hold))
    sensitivity=[]
    for i,j in enumerate(hold):
        if j["frequency"]!=max(x["frequency"] for x in hold): continue
        args=(j["controls"],j["frequency"],j["amp"],True)
        normal=run(*args); fine=run(*args,step=.25e-6)
        change=trans_metrics(lambda t:np.interp(t,normal[:,0],normal[:,1]),fine,j["frequency"])
        sensitivity.append(dict(case=i,frequency=j["frequency"],**change))
    with (HERE/"archive-ac.csv").open() as stream:
        archive=list(csv.DictReader(stream))
    ar={}
    for r in (1000,4700):
        for measure in ("mag","phase"):
            v=np.abs([float(j[f"{measure}_error_{r}"]) for j in archive])
            ar[f"{measure}_{r}"]=dict(median=np.median(v),worst=np.max(v))
    atr=archive_transient()
    tr={k:max(abs(r[k]) for r in atr if k in r) for k in set().union(*(r.keys() for r in atr)) if k.startswith("rebuilt_minus_")}
    with tempfile.TemporaryDirectory(dir=WORK) as temp:
        smoke=subprocess.run([NG,"-b",ROOT/"tools/spice/smoke.cir"],cwd=temp,capture_output=True,check=True)
    import re
    log=smoke.stdout.decode(errors="replace")
    rc={k:float(re.search(k+r"\s*=\s*([\d.eE+-]+)",log)[1]) for k in ("cutoff_gain","step_1tau")}
    assert abs(rc["cutoff_gain"]-2**-.5)<1e-5 and abs(rc["step_1tau"]-(1-np.exp(-1)))<1e-5
    runtime=json.loads((HERE/"runtime.json").read_text())
    assert runtime["dll_sha256"]==sha(DLL)
    fit_summary=json.loads((HERE/"fit.json").read_text())
    hold_summary=json.loads((HERE/"hold.json").read_text())
    coverage={}
    for name,cases in [("fit",fit),("hold",hold)]:
        coverage[name]={key:sorted({c["controls"][n] for c in cases if n!=8 or c["controls"][7]==1})
                        for n,key in enumerate(CONFIG["controls"])}
    default_source=deck(DEFAULT,1000,.1,False)
    run(DEFAULT,1000,.1)
    import hashlib
    dc=np.loadtxt(WORK/hashlib.sha256(default_source.encode()).hexdigest()[:20]/"dc.dat")[1:]
    result=dict(status="Independent rebuilt-reference HOLD passed; historic 0.1.2 reproduction remains partial",
                overall_accepted=False,simulator="ngspice 47",smoke=rc,freeze=freeze(),
                locked_plan="plan.json",fit_rows="fit.csv",hold_rows="hold.csv",control_coverage_normalized=coverage,
                reference="Local EQD-Palisades.pdf page 1, combined with assignment supply filter, VREF bandwidth return and secondary boost decoupling.",
                device_assumptions="Estimated devices, 7.8 mA dual-opamp quiescent current chosen to recover the documented 8.04 V operating rail, green LED junction parameters fitted to historical AC and Voice 6 transient. Diode I-V and loaded Darlington table swept offline; no recovered original element model files.",
                differences_from_assignment=["Drawing shows 22k in A, 10k in B; B100k Volume fed via 1k, 100n coupling into Q4; 100 ohm/10u Q4 output with 1M pulldown; 100k boost input and 4.7k below the boost pot.",
                  "Voice 6 uses antiparallel green LEDs. The IR diode is in the Voice 5 MOSFET branch. simulate.py also renders the assignment output-stage variant."],
                device_sensitivity=json.loads((HERE/"device-sensitivity.json").read_text()),dc_volts=dict(zip(["VCC","VREF","drive_plus","drive_out","tone_out","output_emitter","boost_collector"],dc)),
                build_script="../build_dsp.cmd",msvc_command=next(x for x in (HERE.parent/"build_dsp.cmd").read_text().splitlines() if x.startswith("cl ")),
                runtime=runtime,fit=fit_summary,hold=hold_summary,hold_passed=all(r["passed"] for r in hold_summary.values()),
                fit_changes="Replaced independent high-pass approximations with a coupled volume/follower network, modeled the VREF return currents, solved the bounded tone amplifier, and included junction capacitance from the FIT circuit models. fit-initial.csv retains the preliminary results.",
                transient_method="48 kHz. From DC operating point, source sine at t=0. Last complete cycles in 25 ms ending at 79 ms, sampled at 2048 comparison instants. Fixed 8-sample compensation. No gain or phase fitting. Raw waveform residual includes DC. Harmonics relative to fundamental, reference > -40 dBc.",
                ac_method="SPICE small-signal OP. DLL coherent multisine, 1 uV per frequency, discard first second, evaluate second second.",
                step_sensitivity=dict(nominal_us=1,tight_us=.25,highest_hold_cases=sensitivity),
                archive=dict(ac=ar,transient=tr,ac_rows="archive-ac.csv",transient_rows="archive-tran.csv",
                             old_dll_sha256=sha(WORK/"reference012.dll"),reproduced=False,
                             interpretation="Signed candidate-minus-SPICE errors combined with exact archived DLL output. Uses reconstructed stimulus/window conventions. Archived waveform phases and samples were not retained. Old-DLL waveform nRMS against each reference is reported separately."),
                compatibility="ABI v1. PedalNativeAbi.h, PackControlRoles.h, PackLibrary.cpp and pack_tool.py allow 32 slots. NativePedal.cpp requires exact control count and role order. Eleven-control manifest needed when packaging; original 8-slot manifest rejects this DLL.")
    (HERE/"calibration-report.json").write_text(json.dumps(result,indent=2,allow_nan=False))
    print(json.dumps(dict(archive=ar,step=sensitivity,archive_transient=tr),indent=2))


if __name__=="__main__":
    main()

