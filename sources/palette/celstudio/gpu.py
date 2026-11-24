"""Thin DirectCompute adapter. The CPU image engine remains the fallback."""
import ctypes
from functools import lru_cache
from pathlib import Path
import sys
from threading import local

import numpy as np


ACCELERATION = ("Automatic", "Prefer GPU", "CPU only")
BLOCK_PIXELS = 1 << 20
MAX_IMAGE_PIXELS = 1 << 24
AUTO_MIN_PIXELS = 256 * 1024
_thread = local()


class GpuUnavailable(Exception):
    pass


@lru_cache(maxsize=1)
def library():
    if sys.platform != "win32":
        return None
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    try:
        api = ctypes.CDLL(str(root / "native" / "gpu.dll"))
    except OSError:
        return None
    pointer, uint = ctypes.c_void_p, ctypes.c_uint32
    signatures = {
        "cel_gpu_create": ([ctypes.POINTER(pointer)], ctypes.c_int32),
        "cel_gpu_destroy": ([pointer], None),
        "cel_gpu_name": ([pointer], ctypes.c_wchar_p),
        "cel_gpu_set_source": ([pointer, pointer, uint], ctypes.c_int32),
        "cel_gpu_set_palette": ([pointer, pointer, uint], ctypes.c_int32),
        "cel_gpu_match": ([pointer, uint, uint, uint, pointer, uint, pointer], ctypes.c_int32),
    }
    try:
        for name, (parameters, result) in signatures.items():
            function = getattr(api, name)
            function.argtypes, function.restype = parameters, result
    except AttributeError:
        return None
    return api


def require_success(code):
    if code < 0:
        raise GpuUnavailable(f"DirectCompute returned 0x{code & 0xffffffff:08X}.")


class Mapper:
    def __init__(self):
        self.api = library()
        self.handle = ctypes.c_void_p()
        self.source = None
        if self.api is None:
            raise GpuUnavailable("DirectCompute library unavailable.")
        require_success(self.api.cel_gpu_create(ctypes.byref(self.handle)))
        self.name = self.api.cel_gpu_name(self.handle) or "DirectCompute"

    def close(self):
        if self.handle:
            self.api.cel_gpu_destroy(self.handle)
            self.handle = ctypes.c_void_p()
            self.source = None

    def __del__(self):
        self.close()

    def prepare(self, rgba, colors):
        # Immutable frame-cache arrays keep their GPU copy across preview changes.
        if rgba is not self.source:
            source = np.ascontiguousarray(rgba)
            require_success(self.api.cel_gpu_set_source(self.handle, source.ctypes.data,
                                                        source.shape[0] * source.shape[1]))
            self.source = rgba if not rgba.flags.writeable else None
        rgb = colors.astype(np.uint32)
        packed = rgb[:, 0] | (rgb[:, 1] << 8) | (rgb[:, 2] << 16)
        require_success(self.api.cel_gpu_set_palette(self.handle, packed.ctypes.data, len(packed)))

    def match(self, start, count, offsets, paired):
        result = np.empty(count, dtype=np.uint32)
        channels = offsets.shape[-1] if offsets is not None else 0
        data = offsets.ctypes.data if offsets is not None else None
        require_success(self.api.cel_gpu_match(self.handle, start, count, channels, data,
                                               paired, result.ctypes.data))
        return result


def thread_mapper():
    if not hasattr(_thread, "mapper"):
        try:
            _thread.mapper = Mapper()
        except GpuUnavailable as error:
            _thread.mapper = None
            _thread.unavailable = str(error)
    if _thread.mapper is None:
        raise GpuUnavailable(_thread.unavailable)
    return _thread.mapper


def disable_thread_mapper(error):
    mapper = getattr(_thread, "mapper", None)
    if mapper is not None:
        mapper.close()
    _thread.mapper = None
    _thread.unavailable = str(error)
