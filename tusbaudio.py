"""Minimal DFU access to an EVO 8 through the Audient Windows driver API (TUSBAUDIO 5.x).

Needs the Audient USB audio driver installed. Windows only.
"""
import ctypes as C
import os
import struct
import time

DLL_DIR = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Audient", "USBAudioDriver", "x64")
U = C.c_uint32


class Api:
    def __init__(self):
        path = os.path.join(DLL_DIR, "audientusbaudioapi_x64.dll")
        if not os.path.exists(path):
            raise SystemExit("Audient driver API not found. Install the Audient EVO driver first.")
        os.add_dll_directory(DLL_DIR)
        cwd = os.getcwd()
        os.chdir(DLL_DIR)  # the API reads custom.ini from its own folder
        try:
            self.dll = C.WinDLL(path)
        finally:
            os.chdir(cwd)
        f = self._fn
        self.EnumerateDevices = f("EnumerateDevices", U)
        self.GetDeviceCount = f("GetDeviceCount", U)
        self.OpenDeviceByIndex = f("OpenDeviceByIndex", U, U, C.POINTER(C.c_uint64))
        self.CloseDevice = f("CloseDevice", U, U)
        self.GetDeviceProperties = f("GetDeviceProperties", U, U, C.c_void_p)
        self.LoadFirmwareImageFromBuffer = f("LoadFirmwareImageFromBuffer", U, C.c_char_p, U, U)
        self.GetFirmwareImage = f("GetFirmwareImage", U, C.c_void_p, U, C.POINTER(U), U)
        # DFU calls take a device index; handles do not survive the DFU re-enumeration.
        self.StartDfuDownload = f("StartDfuDownload", U, U, U, U)
        self.StartDfuUpload = f("StartDfuUpload", U, U, U, U)
        self.GetDfuStatus = f("GetDfuStatus", U, C.POINTER(U), C.POINTER(U), C.POINTER(U), C.POINTER(U))
        self.EndDfuProc = f("EndDfuProc", U)

    def _fn(self, name, res, *args):
        fn = getattr(self.dll, "TUSBAUDIO_" + name)
        fn.restype, fn.argtypes = res, list(args)
        return fn


def _ok(status, what):
    if status != 0:
        raise SystemExit(f"{what} failed (driver status 0x{status:08x})")


def find_evo8(api):
    """Require exactly one connected Audient device and check that it is an EVO 8. Returns bcdDevice."""
    _ok(api.EnumerateDevices(), "EnumerateDevices")
    if api.GetDeviceCount() != 1:
        raise SystemExit("Connect exactly one Audient device (the EVO 8).")
    handle = C.c_uint64(0)
    _ok(api.OpenDeviceByIndex(0, C.byref(handle)), "OpenDeviceByIndex")
    h = handle.value & 0xFFFFFFFF
    props = C.create_string_buffer(8192)
    _ok(api.GetDeviceProperties(h, props), "GetDeviceProperties")
    api.CloseDevice(h)
    vid, pid, rev = struct.unpack_from("<III", props.raw, 0)
    if (vid, pid) != (0x2708, 0x0007):
        raise SystemExit(f"Connected device is {vid:04x}:{pid:04x}, not an EVO 8 (2708:0007).")
    return rev


def _wait(api, label):
    """Poll the driver's DFU process. State 5 is finished, 6 is failed."""
    last, t0 = None, time.time()
    while True:
        state, n, _, done = U(0), U(0), U(0), U(0)
        st = api.GetDfuStatus(C.byref(state), C.byref(n), C.byref(_), C.byref(done))
        now = (st, state.value, n.value)
        if now != last:
            print(f"  {label}: state {state.value}, {n.value} bytes", flush=True)
            last = now
        if st != 0:
            return st
        if state.value in (5, 6) and time.time() - t0 > 0.5:
            return 0 if (state.value == 5 and done.value == 0) else (done.value or 0xFFFFFFFF)
        if time.time() - t0 > 300:
            return 0xFFFFFFFE
        time.sleep(0.1)


def read_firmware(api):
    _ok(api.StartDfuUpload(0, 0, 0), "StartDfuUpload")
    st = _wait(api, "reading")
    if st != 0:
        api.EndDfuProc()
        _ok(st, "DFU read")
    buf, got = C.create_string_buffer(1 << 20), U(0)
    _ok(api.GetFirmwareImage(buf, 1 << 20, C.byref(got), 0), "GetFirmwareImage")
    api.EndDfuProc()
    return buf.raw[:got.value]


def write_firmware(api, image):
    _ok(api.LoadFirmwareImageFromBuffer(image, len(image), 0), "LoadFirmwareImageFromBuffer")
    _ok(api.StartDfuDownload(0, 0, 0), "StartDfuDownload")
    st = _wait(api, "writing")
    api.EndDfuProc()
    _ok(st, "DFU write")
