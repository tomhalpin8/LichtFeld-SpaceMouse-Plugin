"""Own the 3DxWare COM session on one message-pumping thread."""
import ctypes as C
from pathlib import Path


class Driver:
    def __init__(self):
        self.dll = C.CDLL(str(Path(__file__).with_name("spacemouse_bridge.dll")))
        self.handle = C.c_void_p()
        self.kind = C.c_long()
        self.axes = (C.c_double*6)()
        for name,args,ret in [
            ("sm_open",[C.POINTER(C.c_void_p),C.POINTER(C.c_long)],C.c_int32),
            ("sm_close",[C.c_void_p],None),("sm_foreground",[],C.c_int),
            ("sm_read",[C.c_void_p,C.POINTER(C.c_double)],C.c_int32)
        ]:
            fn = getattr(self.dll,name)
            fn.argtypes,fn.restype = args,ret

    @staticmethod
    def check(result):
        if result<0:
            raise OSError(f"3DxWare 0x{result & 0xffffffff:08X}")

    def open(self):
        self.check(self.dll.sm_open(C.byref(self.handle),C.byref(self.kind)))

    def read(self):
        self.check(self.dll.sm_read(self.handle,self.axes))
        return tuple(self.axes)

    def close(self):
        if self.handle:
            self.dll.sm_close(self.handle)
            self.handle = C.c_void_p()
