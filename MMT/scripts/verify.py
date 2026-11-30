"""Run automated checks in isolated temporary databases; never lock/close host apps."""

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import os
import base64

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fast", action="store_true", help="Unit and optional JS checks only"
    )
    args = parser.parse_args()
    # Ephemeral fixture keys; production server startup still requires a real key.
    os.environ.setdefault(
        "OGK_MASTER_KEY", base64.urlsafe_b64encode(os.urandom(32)).decode()
    )
    os.environ.setdefault(
        "OGK_AGENT_KEY", base64.urlsafe_b64encode(os.urandom(32)).decode()
    )
    commands = [[sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"]]
    node = shutil.which("node")
    if node:
        commands.append([node, "scripts/check_ui.cjs"])
    else:
        print(
            "NOTE: Node isn't installed; optional JS DOM-stub check is omitted.",
            flush=True,
        )
    if not args.fast:
        commands += [
            [sys.executable, "scripts/" + name + ".py"]
            for name in (
                "check_m2",
                "check_v03",
                "check_v04",
                "check_v05",
                "check_v06",
                "check_family",
            )
        ]
        commands.append([sys.executable, "tests/check_security21.py"])
    for command in commands:
        print("\nRunning:", " ".join(command[1:]), flush=True)
        try:
            subprocess.run(command, cwd=ROOT, check=True, timeout=180)
        except (
            OSError,
            subprocess.CalledProcessError,
            subprocess.TimeoutExpired,
        ) as error:
            print(f"Verification stopped: {error}", file=sys.stderr)
            return 1
    print(
        "\nAll selected checks passed. Native Windows actions, phone and browser layout need separate verification.",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
