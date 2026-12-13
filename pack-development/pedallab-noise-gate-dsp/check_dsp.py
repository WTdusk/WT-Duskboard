import ctypes
import math
from pathlib import Path
import time

DLL_PATH = Path(__file__).resolve().parent / "runtime" / "windows-x64" / "NoiseGateDSP.dll"


class PedalHostContext(ctypes.Structure):
    _fields_ = [
        ("size", ctypes.c_uint32),
        ("bpm", ctypes.c_double),
        ("time_sig_num", ctypes.c_int32),
        ("time_sig_den", ctypes.c_int32),
        ("is_playing", ctypes.c_uint32),
        ("is_recording", ctypes.c_uint32),
        ("ppq_position", ctypes.c_double),
        ("bar_start_ppq", ctypes.c_double),
    ]


class PedalDisplayState(ctypes.Structure):
    _fields_ = [
        ("size", ctypes.c_uint32),
        ("mode", ctypes.c_uint32),
        ("flags", ctypes.c_uint32),
        ("value_primary", ctypes.c_float),
        ("value_secondary", ctypes.c_float),
        ("reference_hz", ctypes.c_float),
        ("midi_note", ctypes.c_int32),
        ("text", ctypes.c_char * 32),
        ("subtext", ctypes.c_char * 32),
    ]


CREATE_FN = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_double, ctypes.c_uint32)
DESTROY_FN = ctypes.CFUNCTYPE(None, ctypes.c_void_p)
PROC_V1_FN = ctypes.CFUNCTYPE(
    None,
    ctypes.c_void_p,
    ctypes.POINTER(ctypes.POINTER(ctypes.c_float)),
    ctypes.POINTER(ctypes.POINTER(ctypes.c_float)),
    ctypes.c_uint32,
    ctypes.POINTER(ctypes.c_float),
    ctypes.c_uint32,
)
PROC_V2_FN = ctypes.CFUNCTYPE(
    None,
    ctypes.c_void_p,
    ctypes.POINTER(ctypes.POINTER(ctypes.c_float)),
    ctypes.POINTER(ctypes.POINTER(ctypes.c_float)),
    ctypes.c_uint32,
    ctypes.POINTER(ctypes.c_float),
    ctypes.c_uint32,
    ctypes.POINTER(PedalHostContext),
)
READ_DISP_FN = ctypes.CFUNCTYPE(ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(PedalDisplayState))


class PedalNativeApiV2(ctypes.Structure):
    _fields_ = [
        ("abi_version", ctypes.c_uint32),
        ("control_count", ctypes.c_uint32),
        ("control_roles", ctypes.POINTER(ctypes.c_char_p)),
        ("tail_seconds", ctypes.c_double),
        ("create", CREATE_FN),
        ("destroy", DESTROY_FN),
        ("process", PROC_V1_FN),
        ("process_v2", PROC_V2_FN),
        ("read_display", READ_DISP_FN),
    ]


def db_to_lin(db: float) -> float:
    return 10.0 ** (db / 20.0)


def rms(buf, n: int) -> float:
    return math.sqrt(sum(buf[i] * buf[i] for i in range(n)) / max(1, n))


def run_test():
    lib = ctypes.CDLL(str(DLL_PATH))
    get_api = lib.pedal_native_get_api
    get_api.argtypes = [ctypes.c_uint32]
    get_api.restype = ctypes.POINTER(PedalNativeApiV2)

    lat_fn = lib.pedal_native_latency_48k
    lat_fn.argtypes = []
    lat_fn.restype = ctypes.c_uint32
    assert lat_fn() == 0

    api = get_api(2).contents
    assert api.abi_version == 2
    assert api.control_count == 1
    assert api.control_roles[0] == b"param1"

    api_v1 = get_api(1).contents
    assert api_v1.abi_version == 1

    # 1. Seven sample rates + variable block sizes + in-place + NaN/Inf recovery
    for sr in [8000.0, 32000.0, 44100.0, 48000.0, 96000.0, 192000.0, 768000.0]:
        inst = api.create(sr, 2048)
        assert inst
        try:
            ctx = PedalHostContext(ctypes.sizeof(PedalHostContext), 120.0, 4, 4, 0, 0, 0.0, 0.0)
            ctrls = (ctypes.c_float * 1)(0.5)
            for n in [1, 13, 64, 128, 513, 2048]:
                buf_l = (ctypes.c_float * n)(*[0.2 * math.sin(2.0 * math.pi * 440.0 * i / sr) for i in range(n)])
                buf_r = (ctypes.c_float * n)(*[0.2 * math.sin(2.0 * math.pi * 440.0 * i / sr) for i in range(n)])
                if n == 64:
                    buf_l[0] = float("nan")
                    buf_l[1] = float("inf")
                    buf_r[2] = float("-inf")
                in_ptrs = (ctypes.POINTER(ctypes.c_float) * 2)(buf_l, buf_r)
                api.process_v2(inst, in_ptrs, in_ptrs, n, ctrls, 1, ctypes.byref(ctx))
                for i in range(n):
                    assert math.isfinite(buf_l[i]) and math.isfinite(buf_r[i])
        finally:
            api.destroy(inst)

    # 2. Functional single-knob gating test @ 48 kHz
    sr = 48000.0
    inst = api.create(sr, 512)
    try:
        ctx = PedalHostContext(ctypes.sizeof(PedalHostContext), 120.0, 4, 4, 1, 0, 0.0, 0.0)
        # Gate = -40 dB -> norm = 40 / 70
        ctrls = (ctypes.c_float * 1)(40.0 / 70.0)
        out_l = (ctypes.c_float * 128)()
        out_r = (ctypes.c_float * 128)()

        # 2a. Quiet noise floor (-60 dB) attenuated deeply
        amp_quiet = db_to_lin(-60.0)
        for block in range(90):
            in_l = (ctypes.c_float * 128)(*[amp_quiet * math.sin(2.0 * math.pi * 440.0 * (block * 128 + i) / sr) for i in range(128)])
            in_ptrs = (ctypes.POINTER(ctypes.c_float) * 2)(in_l, in_l)
            out_ptrs = (ctypes.POINTER(ctypes.c_float) * 2)(out_l, out_r)
            api.process_v2(inst, in_ptrs, out_ptrs, 128, ctrls, 1, ctypes.byref(ctx))
        atten_db = 20.0 * math.log10(max(rms(out_l, 128), 1e-12) / max(rms(in_l, 128), 1e-12))
        assert atten_db < -50.0, f"Expected >50 dB attenuation, got {atten_db:.2f} dB"

        # 2b. Loud note (-12 dB) opens rapidly and transparently
        amp_loud = db_to_lin(-12.0)
        for block in range(20):
            in_l = (ctypes.c_float * 128)(*[amp_loud * math.sin(2.0 * math.pi * 220.0 * (block * 128 + i) / sr) for i in range(128)])
            in_ptrs = (ctypes.POINTER(ctypes.c_float) * 2)(in_l, in_l)
            out_ptrs = (ctypes.POINTER(ctypes.c_float) * 2)(out_l, out_r)
            api.process_v2(inst, in_ptrs, out_ptrs, 128, ctrls, 1, ctypes.byref(ctx))
        pass_db = 20.0 * math.log10(max(rms(out_l, 128), 1e-12) / max(rms(in_l, 128), 1e-12))
        assert abs(pass_db) < 0.05, f"Expected transparent pass, got {pass_db:.4f} dB"

        # 2c. Gate at 0.0 (fully CCW) passes quiet signal transparently
        ctrls_off = (ctypes.c_float * 1)(0.0)
        for block in range(20):
            in_l = (ctypes.c_float * 128)(*[amp_quiet * math.sin(2.0 * math.pi * 440.0 * (block * 128 + i) / sr) for i in range(128)])
            in_ptrs = (ctypes.POINTER(ctypes.c_float) * 2)(in_l, in_l)
            out_ptrs = (ctypes.POINTER(ctypes.c_float) * 2)(out_l, out_r)
            api.process_v2(inst, in_ptrs, out_ptrs, 128, ctrls_off, 1, ctypes.byref(ctx))
        assert max(abs(out_l[i] - in_l[i]) for i in range(128)) < 1e-6

        # 2d. Bypass matches dry exactly
        for block in range(15):
            in_l = (ctypes.c_float * 128)(*[amp_quiet * math.sin(2.0 * math.pi * 440.0 * (block * 128 + i) / sr) for i in range(128)])
            in_ptrs = (ctypes.POINTER(ctypes.c_float) * 2)(in_l, in_l)
            out_ptrs = (ctypes.POINTER(ctypes.c_float) * 2)(out_l, out_r)
            api.process_v2(inst, in_ptrs, out_ptrs, 128, ctrls, 0, ctypes.byref(ctx))
        assert max(abs(out_l[i] - in_l[i]) for i in range(128)) < 1e-7

        # 3. CPU benchmark
        in_l = (ctypes.c_float * 128)(*[0.25 * math.sin(2.0 * math.pi * 330.0 * i / sr) for i in range(128)])
        in_ptrs = (ctypes.POINTER(ctypes.c_float) * 2)(in_l, in_l)
        out_ptrs = (ctypes.POINTER(ctypes.c_float) * 2)(out_l, out_r)
        t0 = time.perf_counter()
        for _ in range(1000):
            api.process_v2(inst, in_ptrs, out_ptrs, 128, ctrls, 1, ctypes.byref(ctx))
        dt_us = (time.perf_counter() - t0) * 1e6 / 1000.0
        print(f"BENCH: 48 kHz / 128 frames stereo avg = {dt_us:.2f} us (budget 2667 us)")
        assert dt_us < 200.0
    finally:
        api.destroy(inst)

    print("PASS: Single-knob NoiseGateDSP 7 sample rates, ABI v1/v2, 0 latency, gating/bypass & perf")


if __name__ == "__main__":
    run_test()
