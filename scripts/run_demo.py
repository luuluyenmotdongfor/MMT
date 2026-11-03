"""Start server + child agent with one command; Ctrl+C stops both processes."""
from pathlib import Path
import os
import signal
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener
import webbrowser

ROOT = Path(__file__).resolve().parents[1]


def ready(url, process):
    for _ in range(100):
        if process.poll() is not None:
            raise RuntimeError("A demo process exited. Check the error above.")
        try:
            with build_opener(ProxyHandler({})).open(url, timeout=0.5) as response:
                if response.status == 200:
                    return
        except (URLError, OSError):
            time.sleep(0.1)
    raise RuntimeError(f"Startup timeout: {url}")


def main():
    processes = []
    try:
        for port in (8000, 8765):
            with socket.socket() as probe:
                try:
                    probe.bind(("127.0.0.1", port))
                except OSError:
                    print(f"Port {port} is already in use. Stop the old server/demo with Ctrl+C first.")
                    return 1
        # Same local URLs on every launch; DB files persist under data/.
        env = {**os.environ, "MMT_SERVER_URL": "http://127.0.0.1:8000", "PYTHONUNBUFFERED": "1"}
        for module, port, path in (("server.main:app", 8000, "/health"), ("agent.main:app", 8765, "/api/state")):
            options = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32" else {"start_new_session": True}
            process = subprocess.Popen([sys.executable, "-m", "uvicorn", module, "--host", "127.0.0.1",
                                        "--port", str(port), "--no-access-log"], cwd=ROOT, env=env, **options)
            processes.append(process)
            ready(f"http://127.0.0.1:{port}{path}", process)
        print("\nMMT M2 is ready.", flush=True)
        print("Parent: http://127.0.0.1:8000/dashboard\nChild:  http://127.0.0.1:8765", flush=True)
        print("Keep this window open. Press Ctrl+C to stop both processes.\n", flush=True)
        webbrowser.open("http://127.0.0.1:8000/dashboard")
        webbrowser.open("http://127.0.0.1:8765")
        while all(process.poll() is None for process in processes):
            time.sleep(0.5)
        raise RuntimeError("A demo process stopped unexpectedly. Check the output above.")
    except KeyboardInterrupt:
        print("\nStopping the demo...")
        return 0
    except (OSError, RuntimeError) as error:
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
