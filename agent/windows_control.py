"""One deliberately narrow native action; never run shell commands from a policy."""
import ctypes
import sys


def lock_workstation():
    if sys.platform != "win32":
        raise OSError("Khóa màn hình chỉ hỗ trợ Windows.")
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.LockWorkStation.argtypes = []
    user.LockWorkStation.restype = ctypes.c_int
    if not user.LockWorkStation():
        raise OSError(f"LockWorkStation lỗi Windows {ctypes.get_last_error()}.")
    # Nonzero only means requested. WTS observation must confirm the actual lock.
