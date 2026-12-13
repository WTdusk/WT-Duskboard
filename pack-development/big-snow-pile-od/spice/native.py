"""Stereo planar ABI v1 harness shared by calibration and safety checks."""
import ctypes as ct
from pathlib import Path
import numpy as np

DLL = Path(__file__).resolve().parents[1] / "runtime/windows-x64/PalisadesDSP.dll"
P = ct.POINTER(ct.c_float)
Buffers = P * 2
Create = ct.CFUNCTYPE(ct.c_void_p, ct.c_double, ct.c_uint32)
Destroy = ct.CFUNCTYPE(None, ct.c_void_p)
Process = ct.CFUNCTYPE(None, ct.c_void_p, ct.POINTER(P), ct.POINTER(P), ct.c_uint32, P, ct.c_uint32)


class Api(ct.Structure):
    _fields_ = [("version",ct.c_uint32), ("count",ct.c_uint32), ("roles",ct.POINTER(ct.c_char_p)),
                ("tail",ct.c_double), ("create",Create), ("destroy",Destroy), ("process",Process)]


class Module:
    def __init__(self, path=DLL):
        self.lib = ct.CDLL(str(path))
        get = self.lib.pedal_native_get_api
        get.argtypes = [ct.c_uint32]
        get.restype = ct.POINTER(Api)
        self.api = get(1).contents
        self.roles = [self.api.roles[i].decode() for i in range(self.api.count)]

    def render(self, x, c, rate=48000, block=128, enabled=True, inplace=False):
        stereo = np.array([x,x] if np.ndim(x)==1 else x, dtype="f", order="C")
        y = stereo if inplace else np.empty_like(stereo)
        controls = np.ascontiguousarray(c, dtype="f")
        assert len(controls) == self.api.count
        inst = self.api.create(rate,block)
        assert inst
        try:
            for i in range(0,stereo.shape[1],block):
                ins = Buffers(*(a[i:].ctypes.data_as(P) for a in stereo))
                outs = Buffers(*(a[i:].ctypes.data_as(P) for a in y))
                self.api.process(inst,ins,outs,min(block,stereo.shape[1]-i),controls.ctypes.data_as(P),enabled)
        finally:
            self.api.destroy(inst)
        return y

