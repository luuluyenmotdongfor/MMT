"""Read-only Windows 10/11 session/input sampler using Python's ctypes.

No keyboard hooks, screenshots, app/window titles, or desktop changes.
Run in the child's interactive user session, NOT LocalSystem/session 0.
Official API references are in docs/WINDOWS_COUNTER.md.
"""
import ctypes as C
import sys

from agent.activity import ActivitySample

DWORD, LONG, WORD, QWORD = C.c_uint32, C.c_int32, C.c_uint16, C.c_uint64


class LASTINPUTINFO(C.Structure):
    _fields_ = [("cbSize", DWORD), ("dwTime", DWORD)]


class WTSINFOEX_LEVEL1_W(C.Structure):
    # Fixed-width types also let Linux tests verify Windows SDK buffer layout.
    _fields_ = [
        ("SessionId", DWORD), ("SessionState", LONG), ("SessionFlags", LONG),
        ("WinStationName", WORD * 33), ("UserName", WORD * 21), ("DomainName", WORD * 18),
        ("LogonTime", C.c_int64), ("ConnectTime", C.c_int64),
        ("DisconnectTime", C.c_int64), ("LastInputTime", C.c_int64), ("CurrentTime", C.c_int64),
        ("IncomingBytes", DWORD), ("OutgoingBytes", DWORD), ("IncomingFrames", DWORD),
        ("OutgoingFrames", DWORD), ("IncomingCompressedBytes", DWORD), ("OutgoingCompressedBytes", DWORD),
    ]


class WTSINFOEX_LEVEL_W(C.Union):
    _fields_ = [("WTSInfoExLevel1", WTSINFOEX_LEVEL1_W)]


class WTSINFOEXW(C.Structure):
    _fields_ = [("Level", DWORD), ("Data", WTSINFOEX_LEVEL_W)]


def idle_duration(uptime_ms, last_input_ms):
    # dwTime is a 32-bit tick value and wraps about every 49.7 days.
    return ((uptime_ms - last_input_ms) & 0xFFFFFFFF) / 1000.0


def session_state(connection_state, flags):
    # These flag values apply to Windows 10/11, not the inverted Windows 7 bug.
    if flags == 0:
        return "locked"
    if connection_state != 0:  # WTSActive == 0; switched-away/disconnected sessions don't count.
        return "disconnected"
    if flags == 1:
        return "active"
    return "sensor_error"


class WindowsActivity:
    def __init__(self, idle_seconds=300):
        if not 5 <= idle_seconds <= 3600:
            raise ValueError("idle_seconds must be between 5 and 3600")
        self.idle_threshold = idle_seconds
        self.supported = sys.platform == "win32"
        self.initialization_error = ""
        if not self.supported:
            return
        if sys.getwindowsversion().major < 10:
            self.initialization_error = "Chế độ này yêu cầu Windows 10 hoặc 11."
            return
        try:
            self.kernel = C.WinDLL("kernel32", use_last_error=True)
            self.user = C.WinDLL("user32", use_last_error=True)
            self.wts = C.WinDLL("wtsapi32", use_last_error=True)
            self.kernel.GetTickCount64.argtypes = []
            self.kernel.GetTickCount64.restype = QWORD
            self.kernel.QueryUnbiasedInterruptTime.argtypes = [C.POINTER(QWORD)]
            self.kernel.QueryUnbiasedInterruptTime.restype = LONG
            self.kernel.GetCurrentProcessId.argtypes = []
            self.kernel.GetCurrentProcessId.restype = DWORD
            self.kernel.ProcessIdToSessionId.argtypes = [DWORD, C.POINTER(DWORD)]
            self.kernel.ProcessIdToSessionId.restype = LONG
            self.user.GetLastInputInfo.argtypes = [C.POINTER(LASTINPUTINFO)]
            self.user.GetLastInputInfo.restype = LONG
            self.wts.WTSQuerySessionInformationW.argtypes = [C.c_void_p, DWORD, LONG,
                                                            C.POINTER(C.c_void_p), C.POINTER(DWORD)]
            self.wts.WTSQuerySessionInformationW.restype = LONG
            self.wts.WTSFreeMemory.argtypes = [C.c_void_p]
            self.wts.WTSFreeMemory.restype = None
            session = DWORD()
            self._check(self.kernel.ProcessIdToSessionId(self.kernel.GetCurrentProcessId(), C.byref(session)),
                        "ProcessIdToSessionId")
            self.session_id = session.value
            if self.session_id == 0:
                raise OSError("Agent phải chạy trong phiên người dùng, không phải session 0.")
            if C.sizeof(WTSINFOEXW) != 232 or WTSINFOEXW.Data.offset != 8:
                raise OSError("Cấu trúc Windows API không đúng kích thước trên bản Python này.")
        except (OSError, AttributeError) as error:
            self.initialization_error = str(error)

    @staticmethod
    def _check(result, function):
        if not result:
            raise OSError(f"{function} thất bại (Windows error {C.get_last_error()}).")

    def _session(self):
        buffer, length = C.c_void_p(), DWORD()
        try:
            self._check(self.wts.WTSQuerySessionInformationW(
                None, self.session_id, 25, C.byref(buffer), C.byref(length)), "WTSQuerySessionInformationW")
            if not buffer.value or length.value < C.sizeof(WTSINFOEXW):
                raise OSError("Windows trả cấu trúc trạng thái phiên không đầy đủ.")
            info = C.cast(buffer, C.POINTER(WTSINFOEXW)).contents
            if info.Level != 1 or info.Data.WTSInfoExLevel1.SessionId != self.session_id:
                raise OSError("Windows trả dữ liệu khác phiên đang chạy agent.")
            # Only these status fields are read; account-name fields are never used or sent.
            return session_state(info.Data.WTSInfoExLevel1.SessionState, info.Data.WTSInfoExLevel1.SessionFlags)
        finally:
            if buffer.value:
                self.wts.WTSFreeMemory(buffer)

    def sample(self):
        if not self.supported:
            return ActivitySample("unsupported", error="Đo hoạt động thật cần chạy trên Windows 10/11.")
        if self.initialization_error:
            return ActivitySample("sensor_error", error=self.initialization_error)
        try:
            state = self._session()
            awake = QWORD()
            self._check(self.kernel.QueryUnbiasedInterruptTime(C.byref(awake)), "QueryUnbiasedInterruptTime")
            uptime = self.kernel.GetTickCount64()
            if state != "active":
                return ActivitySample(state, uptime_seconds=uptime / 1000, awake_seconds=awake.value / 10_000_000,
                                      error="Chưa xác định được trạng thái khóa phiên." if state == "sensor_error" else "")
            last = LASTINPUTINFO(C.sizeof(LASTINPUTINFO), 0)
            self._check(self.user.GetLastInputInfo(C.byref(last)), "GetLastInputInfo")
            # Read the tick after GetLastInputInfo so a new input cannot be ahead of our sample.
            uptime = self.kernel.GetTickCount64()
            idle = idle_duration(uptime, last.dwTime)
            return ActivitySample("idle" if idle >= self.idle_threshold else "active", idle,
                                  uptime / 1000, awake.value / 10_000_000)
        except OSError as error:
            return ActivitySample("sensor_error", error=str(error))
