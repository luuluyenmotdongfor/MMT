"""SCM LocalSystem host; never sample the inactive Session 0 desktop."""
import ctypes
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from shared.common import ROOT
from agent.ipc import Bridge, IPCServer
from agent.local_store import agent_db_path, prepare_store

SERVICE_NAME = 'OGKAgent'


def active_console_session():
    if sys.platform != 'win32':
        return None
    kernel = ctypes.WinDLL('kernel32')
    kernel.WTSGetActiveConsoleSessionId.restype = ctypes.c_uint32
    result = kernel.WTSGetActiveConsoleSessionId()
    return None if result == 0xFFFFFFFF else result


def spawn_tray(session_id, port, token):
    if sys.platform != 'win32':
        raise RuntimeError('Windows only')
    import win32ts, win32process, win32profile, win32con, psutil
    user_token = win32ts.WTSQueryUserToken(session_id)
    try:
        env = win32profile.CreateEnvironmentBlock(user_token, False)
        env.update(OGK_IPC_PORT=str(port), OGK_IPC_TOKEN=token,
                   OGK_IPC_SESSION=str(session_id), PYTHONUTF8='1')
        startup = win32process.STARTUPINFO()
        startup.lpDesktop = r'winsta0\default'
        python = str(ROOT / '.venv' / 'Scripts' / 'pythonw.exe')
        if not Path(python).is_file():
            raise FileNotFoundError(python)
        process, thread, pid, _ = win32process.CreateProcessAsUser(
            user_token, python, subprocess.list2cmdline([python, '-m', 'agent.tray']),
            None, None, False, win32con.CREATE_UNICODE_ENVIRONMENT | subprocess.CREATE_NO_WINDOW, env, str(ROOT), startup)
        thread.Close()
        return process, pid, psutil.Process(pid).username()
    finally:
        user_token.Close()


def run_service(stop_event):
    if sys.platform != 'win32':
        raise RuntimeError('Windows service required')
    import uvicorn, win32event
    os.environ['MMT_ACTIVITY_MODE'] = 'windows'
    from agent.service_config import load_config
    os.environ.update(load_config())
    prepare_store(agent_db_path('windows'))
    bridge = Bridge()
    ipc = IPCServer(bridge)
    ipc.start()
    from agent.main import app
    app.state.bridge = bridge
    server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=8765,
                                         access_log=False, ws_max_size=4096, log_config=None))
    backend = threading.Thread(target=server.run, name='OGK backend', daemon=True)
    backend.start()
    current = None
    last_try = 0
    try:
        while not stop_event.is_set():
            if not backend.is_alive():
                raise RuntimeError('Backend stopped')
            session = active_console_session()
            dead = current is not None and win32event.WaitForSingleObject(current[1], 0) == win32event.WAIT_OBJECT_0
            if session != (current[0] if current else None) or dead:
                bridge.stop()
                if current:
                    current[1].Close()
                    current = None
                if session is not None and time.monotonic() - last_try >= 3:
                    last_try = time.monotonic()
                    key = bridge.reset(session)
                    try:
                        process, pid, username = spawn_tray(session, ipc.port, key)
                        bridge.username = username
                        current = (session, process, pid)
                    except Exception:
                        bridge.stop()
            stop_event.wait(.5)
    finally:
        bridge.stop()
        if current:
            try:
                import win32process
                win32process.TerminateProcess(current[1], 0)
            except Exception:
                pass
            current[1].Close()
        server.should_exit = True
        backend.join(timeout=5)
        ipc.close()


if sys.platform == 'win32':
    import win32service, win32serviceutil, win32event, servicemanager

    class OGKAgentService(win32serviceutil.ServiceFramework):
        _exe_name_ = sys._base_executable
        _exe_args_ = subprocess.list2cmdline(["-I", str(ROOT / "agent/scm_host.py")])
        _svc_name_ = SERVICE_NAME
        _svc_display_name_ = 'OGK Agent - Ứng dụng đồng hành'
        _svc_description_ = 'Chỉ đo khi biểu tượng tray hiện trong phiên trẻ.'

        def __init__(self, args):
            super().__init__(args)
            self.stop_event = threading.Event()
            self.handle = win32event.CreateEvent(None, 0, 0, None)

        def SvcStop(self):
            self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
            self.stop_event.set()
            win32event.SetEvent(self.handle)

        def SvcDoRun(self):
            try:
                run_service(self.stop_event)
            except Exception as error:
                servicemanager.LogErrorMsg('OGKAgent stopped: ' + str(error))
                raise


if __name__ == '__main__':
    if sys.platform != 'win32':
        raise SystemExit('Windows service requires Windows 10/11')
    win32serviceutil.HandleCommandLine(OGKAgentService)
