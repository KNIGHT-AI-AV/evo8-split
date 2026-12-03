"""DFU access to an EVO 8 through the Audient Windows driver API (TUSBAUDIO 5.x).

Needs the Audient USB audio driver installed. Windows only.
Every failure raises EvoError with a plain-language message that says what to do.
"""
import ctypes as C
import os
import struct
import subprocess
import time

DLL_DIR = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Audient", "USBAudioDriver", "x64")
U = C.c_uint32

NO_DRIVER = ("The Audient driver is not installed on this PC. Install the EVO driver from Audient's website "
             "(EVO 8 downloads), restart if it asks, then run EVO 8 Split again.")
NO_DEVICE = ("No EVO 8 found. Plug the EVO 8 into this PC with its USB cable, wait until its lights come on, "
             "then run EVO 8 Split again.")
MANY_DEVICES = "More than one Audient interface is plugged in. Unplug the others, keep only the EVO 8, and try again."
NOT_EVO8 = "The Audient interface plugged in is not an EVO 8. This tool only works with the EVO 8."
BUSY = ("The EVO 8 did not answer the firmware request. Close the EVO app and any music app using the EVO, "
        "unplug the EVO for 5 seconds, plug it back in, and try again. Nothing was changed on your EVO.")
WRITE_FAILED = ("Writing the firmware did not finish. Keep the EVO plugged in and run EVO 8 Split again. "
                "If it keeps failing, restore your saved backup with the same tool. The EVO keeps working on "
                "its previous firmware when a write is incomplete.")


class EvoError(Exception):
    """A failure with a plain-language message. `code` is the driver status, for --debug only."""

    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


def evo_app_running():
    """True if Audient's EVO app is open (it holds the device and can block firmware access)."""
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq EVO.exe", "/NH"],
                             capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return "EVO.exe" in out


def close_evo_app():
    subprocess.run(["taskkill", "/IM", "EVO.exe"], capture_output=True, timeout=10)
    for _ in range(20):
        if not evo_app_running():
            return True
        time.sleep(0.25)
    subprocess.run(["taskkill", "/IM", "EVO.exe", "/F"], capture_output=True, timeout=10)
    time.sleep(1)
    return not evo_app_running()


class Api:
    def __init__(self):
        path = os.path.join(DLL_DIR, "audientusbaudioapi_x64.dll")
        if not os.path.exists(path):
            raise EvoError(NO_DRIVER)
        os.add_dll_directory(DLL_DIR)
        cwd = os.getcwd()
        os.chdir(DLL_DIR)  # the API reads custom.ini from its own folder
        try:
            self.dll = C.WinDLL(path)
        except OSError as e:
            raise EvoError(NO_DRIVER, str(e))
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


def find_evo8(api):
    """Require exactly one connected Audient device and check that it is an EVO 8. Returns bcdDevice."""
    if api.EnumerateDevices() != 0:
        raise EvoError(NO_DEVICE)
    count = api.GetDeviceCount()
    if count == 0:
        raise EvoError(NO_DEVICE)
    if count > 1:
        raise EvoError(MANY_DEVICES)
    handle = C.c_uint64(0)
    st = api.OpenDeviceByIndex(0, C.byref(handle))
    if st != 0:
        raise EvoError(BUSY, st)
    h = handle.value & 0xFFFFFFFF
    props = C.create_string_buffer(8192)
    st = api.GetDeviceProperties(h, props)
    api.CloseDevice(h)
    if st != 0:
        raise EvoError(BUSY, st)
    vid, pid, rev = struct.unpack_from("<III", props.raw, 0)
    if (vid, pid) != (0x2708, 0x0007):
        raise EvoError(NOT_EVO8)
    return rev


def _wait(api, label, report):
    """Poll the driver's DFU process (state 5 finished, 6 failed). Reports progress in quarters."""
    t0, shown = time.time(), 0
    while True:
        state, n, total, done = U(0), U(0), U(0), U(0)
        st = api.GetDfuStatus(C.byref(state), C.byref(n), C.byref(total), C.byref(done))
        if st != 0:
            return st
        size = total.value or 73472
        quarter = min(4, (n.value * 4) // size)
        while shown < quarter:
            shown += 1
            report(f"{label}: {shown * 25} percent")
        if state.value in (5, 6) and time.time() - t0 > 0.5:
            return 0 if (state.value == 5 and done.value == 0) else (done.value or 0xFFFFFFFF)
        if time.time() - t0 > 300:
            return 0xFFFFFFFE
        time.sleep(0.1)


def read_firmware(api, report=print):
    st = api.StartDfuUpload(0, 0, 0)
    if st != 0:
        raise EvoError(BUSY, st)
    st = _wait(api, "Reading", report)
    if st != 0:
        api.EndDfuProc()
        raise EvoError(BUSY, st)
    buf, got = C.create_string_buffer(1 << 20), U(0)
    st = api.GetFirmwareImage(buf, 1 << 20, C.byref(got), 0)
    api.EndDfuProc()
    if st != 0:
        raise EvoError(BUSY, st)
    return buf.raw[:got.value]


def write_firmware(api, image, report=print):
    st = api.LoadFirmwareImageFromBuffer(image, len(image), 0)
    if st != 0:
        raise EvoError(WRITE_FAILED, st)
    st = api.StartDfuDownload(0, 0, 0)
    if st != 0:
        raise EvoError(BUSY, st)
    st = _wait(api, "Writing", report)
    api.EndDfuProc()
    if st != 0:
        raise EvoError(WRITE_FAILED, st)
