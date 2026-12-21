"""Start server + child agent with one command; Ctrl+C stops both processes."""

from pathlib import Path
import argparse
import hashlib
import ipaddress
import signal
import socket
import ssl
import subprocess
import sys
import threading
import time
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from urllib.error import URLError
from urllib.request import HTTPSHandler, ProxyHandler, build_opener
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class WindowsServiceSession:
    """Stop the demo service on normal exit and Windows console-close events."""

    def __init__(self):
        import win32api
        import win32service
        import pywintypes

        self.api = win32api
        self.scm = win32service
        self.error = pywintypes.error
        self.lock = threading.RLock()
        self.active = False
        self.closing = False
        self.handle = None
        self.handler = self.console_event
        self.registered = False

    def start(self):
        manager = self.scm.OpenSCManager(None, None, self.scm.SC_MANAGER_CONNECT)
        try:
            self.handle = self.scm.OpenService(
                manager, 'OGKAgent', self.scm.SERVICE_START
                | self.scm.SERVICE_STOP | self.scm.SERVICE_QUERY_STATUS)
        finally:
            self.scm.CloseServiceHandle(manager)
        self.api.SetConsoleCtrlHandler(self.handler, True)
        self.registered = True
        with self.lock:
            if self.closing:
                raise RuntimeError('Demo console is closing.')
            self.active = True
            try:
                self.scm.StartService(self.handle, None)
            except self.error as error:
                if error.winerror != 1056:  # Already running.
                    self.active = False
                    raise

    def stop(self, timeout=10):
        with self.lock:
            self.closing = True
            if not self.active:
                return
            status = self.scm.QueryServiceStatus(self.handle)[1]
            if status not in (self.scm.SERVICE_STOPPED, self.scm.SERVICE_STOP_PENDING):
                try:
                    self.scm.ControlService(self.handle, self.scm.SERVICE_CONTROL_STOP)
                except self.error as error:
                    if error.winerror != 1062:  # Already stopped.
                        raise
            deadline = time.monotonic() + timeout
            while self.scm.QueryServiceStatus(self.handle)[1] != self.scm.SERVICE_STOPPED:
                if time.monotonic() >= deadline:
                    raise RuntimeError('Timed out waiting for OGKAgent to stop.')
                time.sleep(.1)
            self.active = False

    def console_event(self, event):
        if event not in (2, 5, 6):  # Close, logoff, shutdown. Python handles Ctrl+C.
            return False
        try:
            self.stop(timeout=4)
        except (self.error, RuntimeError):
            pass  # The stop request has been sent before Windows ends the process.
        return True

    def close(self):
        try:
            self.stop()
        finally:
            if self.registered:
                self.api.SetConsoleCtrlHandler(self.handler, False)
                self.registered = False
            with self.lock:
                if self.handle is not None:
                    self.scm.CloseServiceHandle(self.handle)
                    self.handle = None


def ready(url, process, context=None):
    for _ in range(100):
        if process.poll() is not None:
            raise RuntimeError("A demo process exited. Check the error above.")
        try:
            with build_opener(ProxyHandler({}), HTTPSHandler(context=context)).open(
                url, timeout=0.5
            ) as response:
                if response.status == 200:
                    return
        except (URLError, OSError):
            time.sleep(0.1)
    raise RuntimeError(f"Startup timeout: {url}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("demo", "windows", "server"), default="demo")
    parser.add_argument("--idle-seconds", type=int, default=300)
    parser.add_argument(
        "--lan",
        action="store_true",
        help="HTTPS on private LAN; child UI stays loopback",
    )
    parser.add_argument("--lan-ip", help="Override automatic private IPv4 detection")
    args = parser.parse_args()
    if not 5 <= args.idle_seconds <= 3600:
        parser.error("--idle-seconds must be between 5 and 3600")
    if args.mode == "windows" and sys.platform != "win32":
        print(
            "Windows activity mode requires Windows 10/11. Use run_demo.cmd for the manual demo."
        )
        return 1
    if args.mode == "windows":
        try:
            import psutil  # noqa: F401 - dependency availability check
        except ImportError:
            print(
                "Missing psutil. Run .\\setup.cmd to install the 0.6 dependencies, then retry."
            )
            return 1
        if subprocess.run(['sc.exe', 'query', 'OGKAgent'], capture_output=True).returncode:
            print('Install LocalSystem service first: .\\.venv\\Scripts\\python.exe scripts\\manage_service.py install')
            return 1
    processes = []
    service_session = None
    try:
        server_port = 8443 if args.lan else 8000
        server_url = f"{'https' if args.lan else 'http'}://127.0.0.1:{server_port}"
        parent_url = server_url + "/dashboard"
        tls_args, context, lan_ip = [], None, None
        if args.lan:
            if args.lan_ip:
                lan_ip = args.lan_ip
            else:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
                    probe.connect(
                        ("8.8.8.8", 80)
                    )  # Route selection only; sends no packet.
                    lan_ip = probe.getsockname()[0]
            address = ipaddress.ip_address(lan_ip)
            if (
                address.version != 4
                or not address.is_private
                or address.is_loopback
                or address.is_unspecified
            ):
                raise RuntimeError("Use --lan-ip with your PC's private IPv4 address.")
            sys.path.insert(0, str(ROOT))
            from scripts.create_certificate import ensure_certificate

            ca, cert, key = ensure_certificate(ROOT / "data" / "tls", lan_ip)
            context = ssl.create_default_context(cafile=str(ca))
            pin = hashlib.sha256(x509.load_pem_x509_certificate(cert.read_bytes()).public_bytes(serialization.Encoding.DER)).hexdigest()
            tls_args = ["--ssl-keyfile", str(key), "--ssl-certfile", str(cert)]
            parent_url = f"https://{lan_ip}:{server_port}/dashboard"
        for port in ((server_port, 8765) if args.mode == 'demo' else (server_port,)):
            with socket.socket() as probe:
                try:
                    probe.bind(("127.0.0.1", port))
                except OSError:
                    print(
                        f"Port {port} is already in use. Stop the old server/demo with Ctrl+C first."
                    )
                    return 1
        # Same local URLs on every launch; DB files persist under data/.
        from scripts.runtime_keys import environment

        env = {
            **environment(ROOT / "data/secrets"),
            "MMT_SERVER_URL": server_url,
            "PYTHONUNBUFFERED": "1",
            "MMT_ACTIVITY_MODE": args.mode,
            "MMT_IDLE_SECONDS": str(args.idle_seconds),
        }
        if not args.lan:
            env["OGK_DEV_INSECURE_COOKIE"] = "1"
        if args.lan:
            env.pop("OGK_DEV_INSECURE_COOKIE", None)
            env.update(MMT_SERVER_CA=str(ca), MMT_ALLOWED_HOSTS=lan_ip, MMT_SERVER_CERT_SHA256=pin)
            if args.mode == 'windows':
                print(f'Set service TLS config as Administrator: .\\.venv\\Scripts\\python.exe scripts\\manage_service.py configure --server-url https://127.0.0.1:8443 --ca "{ca}" --pin {pin}')
        # Two identities prevent old demo seconds being presented as measured Windows usage.
        filename = (
            "agent-windows.sqlite3" if args.mode == "windows" else "agent.sqlite3"
        )
        if args.mode == 'demo':
            env.setdefault("MMT_AGENT_DB", str(ROOT / "data" / filename))
        endpoints = [("server.main:app", server_port, "/health")]
        if args.mode == 'demo':
            endpoints.append(("agent.main:app", 8765, "/api/state"))
        for module, port, path in endpoints:
            options = (
                {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
                if sys.platform == "win32"
                else {"start_new_session": True}
            )
            host = "0.0.0.0" if args.lan and port == server_port else "127.0.0.1"
            command = [
                sys.executable,
                "-m",
                "uvicorn",
                module,
                "--host",
                host,
                "--port",
                str(port),
                "--no-access-log",
                "--ws-max-size",
                "4096",
            ]
            if port == server_port:
                command += tls_args
            process = subprocess.Popen(command, cwd=ROOT, env=env, **options)
            processes.append(process)
            ready(
                (server_url if port == server_port else "http://127.0.0.1:8765") + path,
                process,
                context,
            )
        if args.mode == 'windows':
            service_session = WindowsServiceSession()
            try:
                service_session.start()
            except service_session.error as error:
                raise RuntimeError(f'Cannot manage OGKAgent. Run the Windows launcher as Administrator. {error}') from error
            for _ in range(100):
                try:
                    with build_opener(ProxyHandler({})).open('http://127.0.0.1:8765/api/state', timeout=.5):
                        break
                except (URLError, OSError):
                    time.sleep(.1)
            else:
                raise RuntimeError('OGKAgent did not start; check Windows Event Viewer.')
        print(f"\nOGK phase 2.2 is ready. Mode: {args.mode}.", flush=True)
        if args.mode == "windows":
            print(
                f"Automatic activity counter; idle threshold {args.idle_seconds}s. Visible lock controls available; automatic quota locking is OFF until enabled.",
                flush=True,
            )
        print(f"Parent: {parent_url}", flush=True)
        if args.mode != "server":
            print("Child: http://127.0.0.1:8765", flush=True)
        if args.lan:
            print(
                "Phone: same Wi-Fi, trust data/tls/ca.crt; allow TCP 8443 on PRIVATE network only. See README.md.",
                flush=True,
            )
        print(
            "Keep this window open. Press Ctrl+C to stop the demo"
            + (" and OGKAgent service.\n" if service_session else ".\n"), flush=True
        )
        webbrowser.open(parent_url)
        if args.mode != "server":
            webbrowser.open("http://127.0.0.1:8765")
        while all(process.poll() is None for process in processes):
            time.sleep(0.5)
        raise RuntimeError(
            "A demo process stopped unexpectedly. Check the output above."
        )
    except KeyboardInterrupt:
        print("\nStopping the demo...")
        return 0
    except (OSError, RuntimeError, ValueError) as error:
        print(f"Demo failed: {error}", file=sys.stderr)
        return 1
    finally:
        if service_session:
            try:
                service_session.close()
            except (OSError, RuntimeError, service_session.error) as error:
                print(f'Cannot finish stopping OGKAgent: {error}', file=sys.stderr)
        for process in reversed(processes):
            if process.poll() is None:
                if sys.platform == "win32":
                    process.send_signal(signal.CTRL_BREAK_EVENT)
                else:
                    process.terminate()
        for process in reversed(processes):
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    raise SystemExit(main())
