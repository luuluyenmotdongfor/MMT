"""Foreground executable identity and guarded closure of one observed process.

Does not read titles, command lines, keystrokes or browser URLs. Never elevates.
"""
import ctypes as C
import hashlib
import ntpath
import os
from pathlib import Path
import sys
from uuid import UUID

import psutil

PROTECTED_NAMES = {
    "python.exe", "pythonw.exe", "py.exe", "node.exe", "cmd.exe", "powershell.exe", "pwsh.exe",
    "windowsterminal.exe", "wt.exe", "conhost.exe", "openconsole.exe", "code.exe", "devenv.exe",
    "explorer.exe", "taskmgr.exe", "msedge.exe", "chrome.exe", "firefox.exe", "brave.exe", "opera.exe",
    "msedgewebview2.exe", "csrss.exe", "lsass.exe", "winlogon.exe", "wininit.exe", "services.exe",
    "svchost.exe", "smss.exe", "dwm.exe", "sihost.exe", "fontdrvhost.exe", "securityhealthservice.exe",
}


def verified_signature(path):
    """Verify the embedded Authenticode signature using the local Windows cache."""
    from ctypes import wintypes as W

    class FileInfo(C.Structure):
        _fields_ = [('size', W.DWORD), ('path', W.LPCWSTR),
                    ('file', W.HANDLE), ('subject', C.c_void_p)]

    class TrustData(C.Structure):
        _fields_ = [('size', W.DWORD), ('policy', C.c_void_p), ('sip', C.c_void_p),
                    ('ui', W.DWORD), ('revocation', W.DWORD), ('choice', W.DWORD),
                    ('file', C.POINTER(FileInfo)), ('action', W.DWORD),
                    ('state', W.HANDLE), ('url', W.LPCWSTR), ('flags', W.DWORD),
                    ('context', W.DWORD), ('settings', C.c_void_p)]

    info = FileInfo(size=C.sizeof(FileInfo), path=str(path))
    # WTD_UI_NONE, WTD_CHOICE_FILE, WTD_STATEACTION_VERIFY. Verification uses
    # WTD_CACHE_ONLY_URL_RETRIEVAL | WTD_REVOCATION_CHECK_NONE for offline use.
    data = TrustData(size=C.sizeof(TrustData), ui=2, choice=1,
                     file=C.pointer(info), action=1, flags=0x1000 | 0x10)
    action = C.create_string_buffer(UUID('00AAC56B-CD44-11D0-8CC2-00C04FC295EE').bytes_le)
    verify = C.WinDLL('wintrust').WinVerifyTrust
    verify.argtypes = [W.HWND, C.c_void_p, C.POINTER(TrustData)]
    verify.restype = W.LONG
    try:
        return verify(W.HWND(-1), action, C.byref(data)) == 0
    finally:
        data.action = 2  # Release verification state even after a failed check.
        verify(W.HWND(-1), action, C.byref(data))


class FileHashes:
    def __init__(self):
        self.cache = {}

    def digest(self, path, refresh=False):
        path = Path(path)
        before = path.stat()
        if before.st_size > 256*1024*1024:
            raise OSError("File chạy lớn hơn giới hạn đọc 256 MiB của bản lab.")
        stamp = (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns)
        key = os.path.normcase(str(path))
        if not refresh and key in self.cache and self.cache[key][0] == stamp:
            return self.cache[key][1]
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        after = path.stat()
        if stamp != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise OSError("File chạy đã thay đổi trong lúc đọc; sẽ thử lại sau.")
        if len(self.cache) >= 200:
            self.cache.clear()
        self.cache[key] = stamp, digest
        return digest


class WindowsApplications:
    def __init__(self):
        self.hashes, self.observed = FileHashes(), {}
        self.original_names = {}
        self.signed_images = {}
        self.known_name = None
        self.supported = sys.platform == "win32"
        self.initialization_error = ""
        if not self.supported:
            return
        try:
            self._initialize()
        except (OSError, psutil.Error, AttributeError) as error:
            self.initialization_error = "Không khởi tạo được bộ đọc ứng dụng: "+str(error)

    def _initialize(self):
        self.user = C.WinDLL("user32", use_last_error=True)
        self.kernel = C.WinDLL("kernel32", use_last_error=True)
        self.user.GetForegroundWindow.argtypes = []
        self.user.GetForegroundWindow.restype = C.c_void_p
        self.user.GetWindowThreadProcessId.argtypes = [C.c_void_p, C.POINTER(C.c_uint32)]
        self.user.GetWindowThreadProcessId.restype = C.c_uint32
        self.kernel.ProcessIdToSessionId.argtypes = [C.c_uint32, C.POINTER(C.c_uint32)]
        self.kernel.ProcessIdToSessionId.restype = C.c_int
        self.kernel.OpenProcess.argtypes = [C.c_uint32, C.c_int, C.c_uint32]
        self.kernel.OpenProcess.restype = C.c_void_p
        self.kernel.IsProcessCritical.argtypes = [C.c_void_p, C.POINTER(C.c_int)]
        self.kernel.IsProcessCritical.restype = C.c_int
        self.kernel.CloseHandle.argtypes = [C.c_void_p]
        self.kernel.CloseHandle.restype = C.c_int
        own = psutil.Process()
        self.username, self.session = own.username(), self.session_id(own.pid)
        self.protected_pids = {own.pid}
        try:
            self.protected_pids.update(parent.pid for parent in own.parents())
        except psutil.Error:
            pass  # Names, executable identity and Windows critical-process checks remain.
        self.self_hash = self.hashes.digest(sys.executable)
        self.windows_dir = ntpath.normcase(os.environ.get("WINDIR", r"C:\Windows")).rstrip("\\")+"\\"

    def session_id(self, pid):
        result = C.c_uint32()
        if not self.kernel.ProcessIdToSessionId(pid, C.byref(result)):
            raise OSError("Không xác định được phiên của tiến trình.")
        return result.value

    def original_name(self, path, digest):
        # Version resources are part of the hashed image. Keep the cache keyed
        # by content so that a rename cannot change the reported original name.
        if digest not in self.original_names:
            import win32api
            import pywintypes
            original = None
            try:
                translations = win32api.GetFileVersionInfo(path, r'\VarFileInfo\Translation') or ()
                for lang, codepage in translations:
                    field = rf'\StringFileInfo\{lang:04x}{codepage:04x}\OriginalFilename'
                    value = win32api.GetFileVersionInfo(path, field)
                    if value:
                        original = ntpath.basename(value).casefold()
                        break
            except (OSError, pywintypes.error, TypeError, ValueError):
                pass
            if len(self.original_names) >= 200:
                self.original_names.clear()
            self.original_names[digest] = original
        return self.original_names[digest]

    def protection(self, pid, path, digest):
        name = ntpath.basename(path).lower()
        if pid in self.protected_pids or digest == self.self_hash:
            return "Giữ Windows, agent, công cụ làm bài và trình duyệt dashboard hoạt động."
        system_roots = tuple(self.windows_dir + folder + '\\' for folder in
                             ('system32', 'syswow64', 'winsxs', 'servicing', 'systemapps'))
        system_path = ntpath.normcase(path)
        if (system_path.startswith(system_roots) or ntpath.dirname(system_path)+'\\' == self.windows_dir) and name not in ("notepad.exe", "mspaint.exe"):
            return "Thành phần trong thư mục Windows được bảo vệ."
        if name in PROTECTED_NAMES:
            original = self.original_name(path, digest)
            if original in PROTECTED_NAMES:
                if digest not in self.signed_images:
                    if len(self.signed_images) >= 200:
                        self.signed_images.clear()
                    self.signed_images[digest] = verified_signature(path)
                if self.signed_images[digest]:
                    if self.hashes.digest(path, refresh=True) != digest:
                        raise OSError('File chạy thay đổi trong lúc xác minh danh tính.')
                    return "Giữ công cụ hệ thống, học tập và trình duyệt đã xác minh hoạt động."
        return ""

    def record(self, proc):
        if proc.pid == os.getpid() or proc.ppid() == os.getpid():
            return None  # Do not count our own countdown UI as the child's application.
        if proc.username() != self.username or self.session_id(proc.pid) != self.session:
            return None
        path, born = proc.exe(), proc.create_time()
        if not path or not path.lower().endswith(".exe"):
            return None
        digest = self.hashes.digest(path)
        return {"pid": proc.pid, "born": born, "app_id": digest, "name": ntpath.basename(path),
                "exe_path": path, "protected_reason": self.protection(proc.pid, path, digest)}

    def foreground(self):
        if not self.supported:
            raise OSError("Đọc ứng dụng chỉ hỗ trợ Windows.")
        if self.initialization_error:
            raise OSError(self.initialization_error)
        window, pid = self.user.GetForegroundWindow(), C.c_uint32()
        if not window:
            return None
        if not self.user.GetWindowThreadProcessId(window, C.byref(pid)) or not pid.value:
            return None
        try:
            proc = psutil.Process(pid.value)
            record = self.record(proc)
            if record:
                if len(self.observed) >= 100:
                    self.observed = {key: value for key, value in self.observed.items() if self.alive(value)}
                if len(self.observed) < 100 or (proc.pid, record["born"]) in self.observed:
                    self.observed[proc.pid, record["born"]] = record
            return record
        except psutil.NoSuchProcess:
            return None
        except psutil.Error as error:
            raise OSError("Không có quyền đọc ứng dụng đang hoạt động.") from error

    def alive(self, target):
        try:
            proc = psutil.Process(target["pid"])
            return proc.create_time() == target["born"] and proc.is_running()
        except psutil.NoSuchProcess:
            return False
        except psutil.Error as error:
            raise OSError("Không xác định được trạng thái tiến trình.") from error

    def targets(self, app_ids):
        result = []
        for key, row in list(self.observed.items()):
            if not self.alive(row):
                self.observed.pop(key, None)
            elif row["app_id"] in app_ids and not row["protected_reason"]:
                result.append(dict(row))
        return result

    def close(self, target):
        if not self.supported or sys.platform != "win32":
            raise OSError("Đóng ứng dụng chỉ được phép trên Windows.")
        if self.initialization_error:
            raise OSError(self.initialization_error)
        try:
            proc = psutil.Process(target["pid"])
            if proc.create_time() != target["born"] or not proc.is_running():
                raise OSError("Tiến trình cũ đã kết thúc hoặc PID đã đổi chủ.")
            current = self.record(proc)
            if not current or current["protected_reason"]:
                raise OSError("Tiến trình không thuộc phiên này hoặc được bảo vệ.")
            if current["app_id"] != target["app_id"] or ntpath.normcase(current["exe_path"]) != ntpath.normcase(target["exe_path"]):
                raise OSError("Danh tính ứng dụng đã thay đổi; không đóng tiến trình.")
            if self.hashes.digest(current["exe_path"], refresh=True) != target["app_id"]:
                raise OSError("File chạy đã thay đổi; không đóng tiến trình.")
            handle = self.kernel.OpenProcess(0x1000, False, proc.pid)  # QUERY_LIMITED_INFORMATION
            if not handle:
                raise OSError("Không có quyền kiểm tra tiến trình trước khi đóng.")
            try:
                critical = C.c_int()
                if not self.kernel.IsProcessCritical(handle, C.byref(critical)) or critical.value:
                    raise OSError("Không đóng tiến trình hệ thống quan trọng hoặc chưa xác định.")
            finally:
                self.kernel.CloseHandle(handle)
            proc.terminate()  # psutil rechecks PID + creation time; Windows uses TerminateProcess.
        except psutil.Error as error:
            raise OSError("Windows từ chối đóng ứng dụng hoặc ứng dụng đã kết thúc.") from error
