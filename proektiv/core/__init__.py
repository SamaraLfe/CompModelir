
# core/__init__.py - ctypes loader and auto-compiler for core.c (3D fast path)
import ctypes, subprocess, platform
from ctypes import c_double, c_int, POINTER
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LIB_NAME = {"Windows":"core.dll","Darwin":"libcore.dylib","Linux":"libcore.so"}[platform.system()]
LIB_PATH = ROOT / LIB_NAME

def _compile():
    cfile = ROOT / "core.c"
    if platform.system() == "Windows":
        cmd = ["gcc","-O3","-shared","-o", str(LIB_PATH), str(cfile)]
    elif platform.system() == "Darwin":
        cmd = ["cc","-O3","-shared","-fPIC","-o", str(LIB_PATH), str(cfile)]
    else:
        cmd = ["gcc","-O3","-shared","-fPIC","-o", str(LIB_PATH), str(cfile)]
    subprocess.check_call(cmd, cwd=str(ROOT))

def load_lib():
    if not LIB_PATH.exists():
        _compile()
    lib = ctypes.CDLL(str(LIB_PATH))
    lib.map_points.argtypes = [
        POINTER(c_double), POINTER(c_int), POINTER(c_double), POINTER(c_double),
        ctypes.c_int, POINTER(c_int), POINTER(c_double), POINTER(c_double)
    ]
    lib.map_points.restype = None
    return lib

_lib = None
def get_lib():
    global _lib
    if _lib is None:
        _lib = load_lib()
    return _lib

def map_points(A, charts, u, v):
    import numpy as np
    A = np.asarray(A, dtype=np.float64).reshape(9)
    charts = np.asarray(charts, dtype=np.int32).reshape(-1)
    u = np.asarray(u, dtype=np.float64).reshape(-1)
    v = np.asarray(v, dtype=np.float64).reshape(-1)
    n = charts.shape[0]
    out_ch = np.empty(n, dtype=np.int32)
    out_u = np.empty(n, dtype=np.float64)
    out_v = np.empty(n, dtype=np.float64)
    get_lib().map_points(
        A.ctypes.data_as(POINTER(c_double)),
        charts.ctypes.data_as(POINTER(c_int)),
        u.ctypes.data_as(POINTER(c_double)),
        v.ctypes.data_as(POINTER(c_double)),
        n,
        out_ch.ctypes.data_as(POINTER(c_int)),
        out_u.ctypes.data_as(POINTER(c_double)),
        out_v.ctypes.data_as(POINTER(c_double)),
    )
    return out_ch, out_u, out_v
