import ctypes
import math
from pathlib import Path
import struct

DLL_PATH = Path(__file__).resolve().parent / "build" / "Release" / "TunerDSP.dll"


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


def run_test():
    lib = ctypes.CDLL(str(DLL_PATH))
    get_api = lib.pedal_native_get_api
    get_api.argtypes = [ctypes.c_uint32]
    get_api.restype = ctypes.POINTER(PedalNativeApiV2)

    api = get_api(2).contents
    assert api.abi_version == 2, f"Expected ABI 2, got {api.abi_version}"
    assert api.control_count == 2
    assert api.control_roles[0] == b"param1"
    assert api.control_roles[1] == b"sw1"

    # Also verify v1 backward compatibility
    api_v1 = get_api(1).contents
    assert api_v1.abi_version == 1

    # 1. Seven sample rates (8 - 768 kHz) + variable block sizes + in-place + NaN recovery
    for sr in [8000.0, 32000.0, 44100.0, 48000.0, 96000.0, 192000.0, 768000.0]:
        inst = api.create(sr, 2048)
        assert inst
        try:
            ctx = PedalHostContext(ctypes.sizeof(PedalHostContext), 120.0, 4, 4, 0, 0, 0.0, 0.0)
            ctrls = (ctypes.c_float * 2)(0.5, 1.0)  # A4=440Hz, Thru=1
            for n in [1, 13, 64, 128, 513, 2048]:
                buf_l = (ctypes.c_float * n)(*[0.25 * math.sin(2.0 * math.pi * 440.0 * i / sr) for i in range(n)])
                buf_r = (ctypes.c_float * n)(*[0.25 * math.sin(2.0 * math.pi * 440.0 * i / sr) for i in range(n)])
                if n == 64:
                    buf_l[0] = float("nan")
                    buf_l[1] = float("inf")
                in_ptrs = (ctypes.POINTER(ctypes.c_float) * 2)(buf_l, buf_r)
                api.process_v2(inst, in_ptrs, in_ptrs, n, ctrls, 1, ctypes.byref(ctx))
                for i in range(n):
                    assert math.isfinite(buf_l[i]) and math.isfinite(buf_r[i])
        finally:
            api.destroy(inst)

    # 2. Pitch accuracy across guitar/bass range @ 48 kHz
    sr = 48000.0
    inst = api.create(sr, 512)
    try:
        ctx = PedalHostContext(ctypes.sizeof(PedalHostContext), 120.0, 4, 4, 1, 0, 0.0, 0.0)
        disp = PedalDisplayState()
        for freq, expected_note in [(30.8677, b"B0"), (82.4069, b"E2"), (110.0, b"A2"), (277.1826, b"C#4"), (440.0, b"A4")]:
            ctrls = (ctypes.c_float * 2)(0.5, 0.0)  # A4=440Hz, Mute
            total = int(sr * 0.35)
            out_l = (ctypes.c_float * 128)()
            out_r = (ctypes.c_float * 128)()
            for start in range(0, total, 128):
                n = min(128, total - start)
                in_l = (ctypes.c_float * n)(*[0.3 * math.sin(2.0 * math.pi * freq * (start + i) / sr) for i in range(n)])
                in_r = (ctypes.c_float * n)(*in_l)
                in_ptrs = (ctypes.POINTER(ctypes.c_float) * 2)(in_l, in_r)
                out_ptrs = (ctypes.POINTER(ctypes.c_float) * 2)(out_l, out_r)
                api.process_v2(inst, in_ptrs, out_ptrs, n, ctrls, 1, ctypes.byref(ctx))
            assert api.read_display(inst, ctypes.byref(disp)) == 1
            assert disp.mode == 3
            assert (disp.flags & 1) != 0, f"Expected valid signal for {freq} Hz"
            assert (disp.flags & 2) != 0, "Expected MUTED flag"
            assert disp.text == expected_note, f"Freq {freq}: got {disp.text}, expected {expected_note}"
            assert abs(disp.value_primary) < 1.0, f"Freq {freq}: cents error {disp.value_primary}"
            # Verify muted output
            assert max(abs(out_l[i]) for i in range(128)) < 1e-6

        # 3. Verify A4=432 Hz reference shift (432 Hz -> A4 with ~0 cents)
        ctrls_432 = (ctypes.c_float * 2)(0.1, 1.0)  # 430 + 0.1*20 = 432 Hz, Thru=1
        total = int(sr * 0.35)
        for start in range(0, total, 128):
            n = min(128, total - start)
            in_l = (ctypes.c_float * n)(*[0.3 * math.sin(2.0 * math.pi * 432.0 * (start + i) / sr) for i in range(n)])
            in_ptrs = (ctypes.POINTER(ctypes.c_float) * 2)(in_l, in_l)
            out_ptrs = (ctypes.POINTER(ctypes.c_float) * 2)(out_l, out_r)
            api.process_v2(inst, in_ptrs, out_ptrs, n, ctrls_432, 1, ctypes.byref(ctx))
        assert api.read_display(inst, ctypes.byref(disp)) == 1
        assert disp.text == b"A4"
        assert abs(disp.value_primary) < 2.0
        assert (disp.flags & 2) == 0, "Thru mode should not set MUTED flag"
        assert max(abs(out_l[i]) for i in range(128)) > 0.2, "Thru mode should pass audio"
    finally:
        api.destroy(inst)

    print("PASS: TunerDSP 7 sample rates, ABI v1/v2, YIN pitch accuracy, Mute/Thru/Bypass")


if __name__ == "__main__":
    run_test()
