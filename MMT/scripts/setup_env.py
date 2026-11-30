"""Create the project's virtual environment without activating a shell script."""

from pathlib import Path
import subprocess
import sys
import venv
import sqlite3


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.backup_data import backup
ENV = ROOT / ".venv"
PYTHON = ENV / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def main() -> int:
    if sys.version_info < (3, 11):
        print("Python 3.11 or newer is required. Python 3.12 is recommended.")
        print(f"Current Python: {sys.version.split()[0]}")
        return 1

    try:
        saved = backup(ROOT / "data")
        if saved:
            print(f"Existing local databases backed up to: {saved}", flush=True)
        if not PYTHON.exists():
            print(f"Creating virtual environment: {ENV}", flush=True)
            venv.EnvBuilder(with_pip=True).create(ENV)
        subprocess.run(
            [str(PYTHON), "-c", "import sys; sys.exit(sys.version_info < (3, 11))"],
            check=True,
        )
        subprocess.run(
            [str(PYTHON), "-m", "pip", "install", "-r", str(ROOT / "requirements-lock.txt")],
            check=True,
            cwd=ROOT,
        )
    except (OSError, sqlite3.Error, subprocess.CalledProcessError) as error:
        print(f"Setup failed: {error}", file=sys.stderr)
        print("Keep the error output and report it before continuing.", file=sys.stderr)
        return 1

    print("Setup completed. Run .\\run_windows.cmd for Windows activity, or .\\run_demo.cmd for the manual demo.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
