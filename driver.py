"""Own the 3DxWare COM session on one message-pumping thread."""
import ctypes as C
import platform
from pathlib import Path


class Driver:
    def __init__(self):
        if platform.system() != "Windows" or C.sizeof(C.c_void_p) != 8:
            raise RuntimeError("This plugin requires 64-bit Windows and the 3DxWare driver.")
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
            code = result & 0xffffffff
            hint = {
                0x80040154: "3DxWare interface not registered. Install or repair 64-bit 3DxWare.",
                0x800401F3: "3DxWare interface not found. Install or repair 64-bit 3DxWare.",
                0x8007048F: "Device disconnected. Check the device in 3Dconnexion Settings.",
            }.get(code, "Check the device in 3Dconnexion Settings, then retry.")
            raise OSError(f"{hint} (0x{code:08X})")

    def open(self):
        self.check(self.dll.sm_open(C.byref(self.handle),C.byref(self.kind)))

    def read(self):
        self.check(self.dll.sm_read(self.handle,self.axes))
        return tuple(self.axes)

    def close(self):
        if self.handle:
            self.dll.sm_close(self.handle)
            self.handle = C.c_void_p()
