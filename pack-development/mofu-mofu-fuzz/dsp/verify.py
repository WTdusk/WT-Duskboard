"""SPICE reference, circuit metrics and deadline check for the MOFU Pack."""
import argparse
import ctypes as ct
import json
import math
from pathlib import Path
import subprocess
from time import perf_counter_ns

import numpy as np
from circuit import HERE, spice

ROOT = HERE.parents[2]  # project root
SPICE = ROOT / 'third_party/ngspice/Spice64/bin/ngspice_con.exe'
GATES = {'ac_mag_db': .75, 'ac_phase_deg': 10., 'f0_db': .4, 'harm_db': 5.,
         'wave_nrms_pct': 5., 'chord_nrms_pct': 5., 'alias_dbc': -45.}
RATE = 48000
LATENCY = 28
# Separate signal/knob combinations. Held-out cases never participate in fitting.
FIT = [(.2,.5,.75,150,.025),(.45,.35,.65,400,.08),(.7,.7,.55,800,.16),
       (1,.6,.5,1600,.24),(.55,.5,.6,3200,.035)]
HOLD = [(.06,.42,.76,80,.018),(.32,.78,.65,185,.16),(.69,.28,.68,580,.051),
        (.88,.55,.58,1150,.24),(1,.91,.49,2350,.31),(.73,.41,.59,5200,.11)]
AC = [(.08,.21,.58),(.55,.62,.57),(.8,.77,.86),(1,0,.54),(.43,1,.79)]
CHORD = [(.28,.61,.73),(.86,.4,.57)]
F = ct.POINTER(ct.c_float)
CREATE = ct.CFUNCTYPE(ct.c_void_p, ct.c_double, ct.c_uint)
DESTROY = ct.CFUNCTYPE(None, ct.c_void_p)
PROCESS = ct.CFUNCTYPE(None, ct.c_void_p, ct.POINTER(F), ct.POINTER(F), ct.c_uint, F, ct.c_uint)


class Api(ct.Structure):
    _fields_ = [('abi', ct.c_uint), ('count', ct.c_uint), ('roles', ct.POINTER(ct.c_char_p)),
                ('tail', ct.c_double), ('create', CREATE), ('destroy', DESTROY), ('process', PROCESS)]


class Dsp:
    def __init__(self, path, rate=RATE, size=128):
        self.library = ct.CDLL(str(path.resolve()))
        self.library.pedal_native_get_api.argtypes = [ct.c_uint]
        self.library.pedal_native_get_api.restype = ct.POINTER(Api)
        self.api = self.library.pedal_native_get_api(1).contents
        assert self.api.abi == 1 and self.api.count == 3
        assert [self.api.roles[i] for i in range(3)] == [b'gain', b'tone', b'aux1']
        self.state = self.api.create(rate, size)
        assert self.state

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.api.destroy(self.state)

    def block(self, left, right, controls, enabled=True):
        left = np.ascontiguousarray(left, dtype=np.float32)
        right = np.ascontiguousarray(right, dtype=np.float32)
        out_left, out_right = np.empty_like(left), np.empty_like(right)
        source = (F*2)(left.ctypes.data_as(F), right.ctypes.data_as(F))
        dest = (F*2)(out_left.ctypes.data_as(F), out_right.ctypes.data_as(F))
        knobs = (ct.c_float*3)(*controls)
        start = perf_counter_ns()
        self.api.process(self.state, source, dest, len(left), knobs, enabled)
        elapsed = (perf_counter_ns()-start) / 1000
        if not np.isfinite(out_left).all() or not np.isfinite(out_right).all():
            raise ValueError('DSP returned nonfinite output')
        return out_left, out_right, elapsed


def render(dll, x, knobs, rate=RATE, size=128, latency=LATENCY):
    whole = int(latency)
    fraction = latency-whole
    x = np.pad(x, (0,whole+(32 if fraction else 0)))
    with Dsp(dll, rate, size) as dsp:
        y = np.concatenate([dsp.block(block, block, knobs)[0]
                            for offset in range(0, len(x), size) if len(block := x[offset:offset+size])])[whole:]
    if fraction:
        # Centered fractional advance for scoring the old 42.25-sample FIR.
        taps = np.sinc(np.arange(-24,25)+fraction)*np.blackman(49)
        y = np.convolve(y,taps/taps.sum(),mode='same')[:-32]
    return y


def run_spice(folder, name, knobs, source, commands, replacements=()):
    path = folder / f'{name}.cir'
    text = '\n'.join([name, source, spice(*knobs), '.control', 'set wr_singlescale',
                      'set numdgt=15', *commands, f'wrdata {name}.tsv v(out)', 'quit', '.endc', '.end'])
    for original, substitute in replacements:
        if original not in text:
            raise ValueError(f'SPICE replacement not found: {original}')
        text = text.replace(original,substitute)
    path.write_text(text+'\n', encoding='ascii')
    result = subprocess.run([str(SPICE), '-b', path.name], cwd=folder, capture_output=True, text=True,
                            errors='replace', check=False)
    (folder / f'{name}.log').write_text(result.stdout + result.stderr, encoding='utf-8')
    if result.returncode or 'error' in result.stderr.lower() or 'timestep too small' in result.stderr.lower():
        raise RuntimeError(f'{name} SPICE failed. See {name}.log')
    data = np.loadtxt(folder / f'{name}.tsv')
    assert np.isfinite(data).all()
    return data


def db(ratio):
    return 20*math.log10(max(1e-15, ratio))


def transient(folder, name, knobs, hz, amp, chord=False, step='1.302083333u'):
    size = RATE//2
    t = np.arange(size)/RATE
    if chord:
        x = .13*(np.sin(2*np.pi*220*t)+.65*np.sin(2*np.pi*330*t))*np.exp(-4*t)
        # SPICE behavioral source uses the same analytic probe.
        source = 'Bin in 0 v=.13*(sin(2*pi*220*time)+.65*sin(2*pi*330*time))*exp(-4*time)'
    else:
        x = amp*np.sin(2*np.pi*hz*t)
        source = f'Vin in 0 sin(0 {amp} {hz})'
    data = run_spice(folder, name, knobs, source, [f'tran {step} .5 0 {step}'])
    # Apply the runtime output bandwidth to the analog reference before sampling
    # it. Directly sampling the SPICE output folds real ultrasonic harmonics.
    ratio = 16
    fine_t = np.arange(size*ratio)/(RATE*ratio)
    fine = np.interp(fine_t,data[:,0],data[:,1])
    distances = np.arange(-16*ratio,16*ratio+1)/ratio
    kernel = .92*np.sinc(.92*distances)*np.blackman(len(distances))
    reference = np.convolve(fine,kernel/kernel.sum(),mode='same')[::ratio]
    # Ignore the truncated right edge when scoring a steady state window.
    return x, reference


def band_metrics(y, ref, hz):
    # 200 ms steady-state window rounded to whole cycles for every sine in this suite.
    n = int(RATE*.2)
    y, ref = y[-n-480:-480], ref[-n-480:-480]
    a, b = np.abs(np.fft.rfft(y)), np.abs(np.fft.rfft(ref))
    idx = int(hz*n/RATE)
    harmonic = [i*idx for i in range(2, 11) if i*idx < len(b) and b[i*idx]/b[idx] >= 10**(-52/20)]
    return {'f0_db': abs(db(a[idx]/b[idx])),
            'harm_db': max([abs(db(a[j]/b[j])) for j in harmonic] or [0.]),
            'wave_nrms_pct': float(100*np.linalg.norm(y-ref) / np.linalg.norm(ref))}


def calibrate(folder, dll):
    cases = []
    for i, (*knobs,hz,amp) in enumerate(FIT):
        cases.append((knobs,hz,*transient(folder, f'fit-{i}', knobs,hz,amp)))
    # Least-squares output scaling only, using the designated fit tones.
    numerator = denominator = 0.
    for knobs,hz,x,ref in cases:
        y = render(dll,x,knobs)[-10080:-480]
        ref = ref[-10080:-480]
        numerator += float(y @ ref) / float(ref @ ref)
        denominator += float(y @ y) / float(ref @ ref)
    return {'output_scale': numerator/denominator}


def check(folder, dll, latency=LATENCY):
    report = {'gates': GATES, 'sine': [], 'ac': [], 'chord': []}
    for i, (*knobs,hz,amp) in enumerate(HOLD):
        x, ref = transient(folder,f'holdout-{i}',knobs,hz,amp)
        y = render(dll,x,knobs,latency=latency)
        report['sine'].append({'controls': knobs, 'hz': hz, 'peak_input': amp, **band_metrics(y,ref,hz)})
    for i, knobs in enumerate(CHORD):
        x, ref = transient(folder,f'chord-{i}',knobs,0,0,True)
        y = render(dll,x,knobs,latency=latency)
        report['chord'].append({'controls': knobs, 'chord_nrms_pct': float(100*np.linalg.norm((y-ref)[:-480])/np.linalg.norm(ref[:-480]))})
    size = RATE
    for i, knobs in enumerate(AC):
        data = run_spice(folder,f'ac-{i}',knobs,'Vin in 0 DC 0 AC 1', ['ac dec 80 30 12000'])
        x = np.zeros(size, dtype=np.float32)
        x[0] = 1e-4
        y = (render(dll,x,knobs,latency=latency)-render(dll,-x,knobs,latency=latency))*.5
        spec = np.fft.rfft(y)/x[0]
        f = np.fft.rfftfreq(size, 1/RATE)
        est = np.interp(data[:,0],f,spec.real) + 1j*np.interp(data[:,0],f,spec.imag)
        ref = data[:,1]+1j*data[:,2]
        ratio = est/ref
        report['ac'].append({'controls': knobs, 'ac_mag_db': float(np.max(np.abs(20*np.log10(abs(ratio))))),
                             'ac_phase_deg': float(np.max(np.abs(np.angle(ratio,deg=True))))})
    hz, level, knobs = 7100, .2, (.9,.68,.67)
    t = np.arange(RATE)/RATE
    y = render(dll,level*np.sin(2*np.pi*hz*t),knobs,latency=latency)[-9600:]
    a = np.abs(np.fft.rfft(y))
    idx = int(hz*len(y)/RATE)
    # Exclude legitimate in-band harmonics, retaining all folded bins and other artifacts.
    peaks = np.ones(len(a), dtype=bool)
    peaks[0] = False
    for j in range(idx,len(a),idx):
        peaks[j] = False
    report['alias_dbc'] = db(np.max(a[peaks])/a[idx])
    report['worst'] = {key: max(row[key] for row in report[group]) for group in ('sine','chord','ac')
                       for key in report[group][0] if key in GATES}
    report['worst']['alias_dbc'] = report['alias_dbc']
    report['pass'] = all(value <= GATES[key] for key, value in report['worst'].items())
    return report


def realtime(dll):
    knobs = (.5,.5,.5)
    result = {}
    for mode in ('stereo','mono','bypass','hot','automation'):
        times = []
        dry_left = dry_right = np.zeros(LATENCY,dtype=np.float32)
        with Dsp(dll) as dsp:
            for i in range(240):
                t = (128*i+np.arange(128))/RATE
                left = .1*(.6*np.sin(2*np.pi*220*t)+.4*np.sin(2*np.pi*713*t))
                right = left if mode == 'mono' else .1*(.6*np.sin(2*np.pi*233*t)+.4*np.sin(2*np.pi*647*t))
                values = (1.,1.,1.) if mode == 'hot' else knobs
                if mode == 'hot':
                    left, right = left*8,right*8
                if mode == 'automation':
                    values = (1.,.05,.85) if i%3 else (0.,.9,.1)
                l,r,us = dsp.block(left,right,values,mode != 'bypass')
                if mode == 'bypass':
                    delayed_left = np.r_[dry_left,left.astype(np.float32)]
                    delayed_right = np.r_[dry_right,right.astype(np.float32)]
                    assert np.array_equal(l,delayed_left[:128]) and np.array_equal(r,delayed_right[:128])
                    dry_left, dry_right = delayed_left[128:],delayed_right[128:]
                if mode == 'mono':
                    assert np.array_equal(l,r)
                if i >= 40:
                    times.append(us)
        result[mode] = {'median_us': float(np.median(times)), 'p95_us': float(np.percentile(times,95)),
                        'max_us': max(times), 'over': sum(t > 128/RATE*1e6 for t in times), 'blocks': len(times)}
    return result


def reference(folder):
    knobs = (.52,.43,.64)
    data = run_spice(folder,'dc',knobs,'Vin in 0 0', ['op','print v(b1) v(q1) v(e1) v(b2) v(q2) v(e2)',
                    'print v(b3) v(q3) v(e3) v(b4) v(q4) v(e4)'])
    _, coarse = transient(folder,'step-coarse',knobs,690,.17,step='2.604166667u')
    _, fine = transient(folder,'step-fine',knobs,690,.17)
    nominal = run_spice(folder,'nominal-ac',knobs,'Vin in 0 DC 0 AC 1',['ac dec 10 30 12000'])
    nominal = nominal[:,1]+1j*nominal[:,2]
    result = {'dc_output_v': float(data[-1]), 'step': band_metrics(coarse,fine,690), 'sensitivity': {}}
    for name, replacements in {
        'supply_8p3': [('Vcc 9v 0 9','Vcc 9v 0 8.3')],
        'diodes_half_is': [('IS=2.52e-9','IS=1.26e-9')],
        'bjt_bf_400': [('BF=650','BF=400')],
        'source_47k_load_10k': [('Rsrc in jack 10000','Rsrc in jack 47000'),('Rload out 0 1000000','Rload out 0 10000')],
    }.items():
        probe = run_spice(folder,name,knobs,'Vin in 0 DC 0 AC 1',['ac dec 10 30 12000'],replacements)
        error = 20*np.log10(np.abs((probe[:,1]+1j*probe[:,2])/nominal))
        result['sensitivity'][name] = {'min_gain_db': float(error.min()),'max_gain_db': float(error.max())}
    return result


def abi(dll):
    rates = [8000,32000,44100,48000,96000,192000,768000]
    knobs = (.54,.61,.69)
    rng = np.random.default_rng(43)
    for rate in rates:
        t = np.arange(3011)/rate
        x = .23*np.sin(2*np.pi*450*t)
        whole = render(dll,x,knobs,rate,128)
        assert np.array_equal(whole,render(dll,x,knobs,rate,17))
        with Dsp(dll,rate) as dsp:
            assert dsp.library.pedal_native_latency_48k() == LATENCY
            l, r, _ = dsp.block(np.zeros(128),np.zeros(128),knobs)
            assert max(np.max(np.abs(l)),np.max(np.abs(r))) < 1e-5
            dry_l = rng.normal(0,.1,128).astype(np.float32)
            dry_r = rng.normal(0,.1,128).astype(np.float32)
            l, r, _ = dsp.block(dry_l,dry_r,knobs,False)
            assert np.array_equal(l[LATENCY:],dry_l[:-LATENCY])
            assert np.array_equal(r[LATENCY:],dry_r[:-LATENCY])
            l, r, _ = dsp.block(np.full(128,float('nan')),np.full(128,float('inf')),(float('nan'),-1,5))
            assert np.array_equal(l[:LATENCY],dry_l[-LATENCY:])
            assert np.array_equal(r[:LATENCY],dry_r[-LATENCY:])
    with Dsp(dll) as dsp:
        for rate in (-1,4000,900000,float('inf'),float('nan')):
            assert not dsp.api.create(rate,128)
    return {'rates': rates,'latency': LATENCY,'block_sizes': [17,128],'pass': True}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=('fit','check','realtime','abi','reference'))
    p.add_argument('dll', type=Path)
    p.add_argument('folder', type=Path)
    p.add_argument('--latency',type=float,default=LATENCY)
    p.add_argument('--report-only',action='store_true')
    args = p.parse_args()
    folder = args.folder.resolve()
    folder.mkdir(parents=True,exist_ok=True)
    results = {'fit': calibrate, 'check': lambda d,l: check(d,l,args.latency), 'realtime': lambda d,l: realtime(l),
               'abi': lambda d,l: abi(l), 'reference': lambda d,l: reference(d)}[args.mode](folder,args.dll)
    (folder / (args.mode+'.json')).write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(results if args.mode != 'check' else results['worst'],indent=2))
    if not args.report_only and not results.get('pass',True):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
