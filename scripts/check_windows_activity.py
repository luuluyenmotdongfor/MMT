"""Read-only live Windows sampler diagnostic; no server or pairing required.

Example: python scripts/check_windows_activity.py --seconds 90 --idle-seconds 10
Leave the mouse/keyboard untouched, then press Win+L and unlock. This prints
observed states; it does not automatically certify lock/sleep behavior.
"""
import argparse
from datetime import datetime
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent.windows_activity import WindowsActivity
from agent.activity import ActivityClock
from shared.common import today


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=90)
    parser.add_argument("--idle-seconds", type=int, default=10)
    args = parser.parse_args()
    if not 1 <= args.seconds <= 3600 or not 5 <= args.idle_seconds <= 3600:
        parser.error("seconds: 1..3600; idle-seconds: 5..3600")
    if sys.platform != "win32":
        print("UNSUPPORTED: run this diagnostic on Windows 10/11.")
        return 1
    sampler, clock = WindowsActivity(args.idle_seconds), ActivityClock()
    observed, errors, total = set(), [], 0.0
    print("READ-ONLY check: no input recording or device control.", flush=True)
    print(f"Idle threshold: {args.idle_seconds}s. Try idle, Win+L/unlock and sleep/wake.", flush=True)
    try:
        for _ in range(args.seconds):
            sample = sampler.sample()
            delta, state = clock.advance(sample, today())
            total += delta
            observed.add(state)
            idle = "-" if sample.idle_seconds is None else str(int(sample.idle_seconds))
            print(f"{datetime.now():%H:%M:%S} state={state:14} idle={idle:>5}s counted={total:6.1f}s", flush=True)
            if sample.error:
                print(f"ERROR: {sample.error}", flush=True)
                errors.append(sample.error)
                break
            time.sleep(1)
    except KeyboardInterrupt:
        print("Stopped by user.")
    print("Observed states: " + ", ".join(sorted(observed)))
    print("Only the states observed above were exercised; this is not an automatic all-cases PASS.")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
