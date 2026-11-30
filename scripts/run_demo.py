"""Start server + child agent with one command; Ctrl+C stops both processes."""

from pathlib import Path
import argparse
import ipaddress
import signal
import socket
import ssl
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import HTTPSHandler, ProxyHandler, build_opener
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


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
    parser.add_argument("--mode", choices=("demo", "windows"), default="demo")
    parser.add_argument("--idle-seconds", type=int, default=60)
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
        sys.path.insert(0, str(ROOT))
        from agent.windows_activity import WindowsActivity

        sample = WindowsActivity(args.idle_seconds).sample()
        if sample.error:
            print(f"Windows activity check failed: {sample.error}")
            print(
                "Run: .\\.venv\\Scripts\\python.exe scripts\\check_windows_activity.py"
            )
            return 1
    processes = []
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
            tls_args = ["--ssl-keyfile", str(key), "--ssl-certfile", str(cert)]
            parent_url = f"https://{lan_ip}:{server_port}/dashboard"
        for port in (server_port, 8765):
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
            env.update(MMT_SERVER_CA=str(ca), MMT_ALLOWED_HOSTS=lan_ip)
        # Two identities prevent old demo seconds being presented as measured Windows usage.
        filename = (
            "agent-windows.sqlite3" if args.mode == "windows" else "agent.sqlite3"
        )
        env.setdefault("MMT_AGENT_DB", str(ROOT / "data" / filename))
        for module, port, path in (
            ("server.main:app", server_port, "/health"),
            ("agent.main:app", 8765, "/api/state"),
        ):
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
        print(f"\nMMT 0.7.0 / OGK phase 2.1 is ready. Mode: {args.mode}.", flush=True)
        if args.mode == "windows":
            print(
                f"Automatic activity counter; idle threshold {args.idle_seconds}s. Visible lock controls available; automatic quota locking is OFF until enabled.",
                flush=True,
            )
        print(f"Parent: {parent_url}\nChild:  http://127.0.0.1:8765", flush=True)
        if args.lan:
            print(
                "Phone: same Wi-Fi, trust data/tls/ca.crt; allow TCP 8443 on PRIVATE network only. See docs/NETWORK_DNS.md.",
                flush=True,
            )
        print(
            "Keep this window open. Press Ctrl+C to stop both processes.\n", flush=True
        )
        webbrowser.open(parent_url)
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
