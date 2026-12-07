"""HTTP profile/report checks using simulated input, not native Windows measurement."""

from pathlib import Path
import secrets
import sys
import tempfile
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tests.integration.pairing import Lab
from shared.common import today


def run(lab):
    lab.start("server")
    parent = lab.parent
    parent.csrf = parent.call(
        "/api/setup", "POST", {"password": "profile-check-password"}
    )["csrf"]
    profiles = {}
    for mode, seconds in (("demo", 17), ("windows", 43)):
        code = parent.pair_code(mode + " fixture")["code"]
        payload = {
            "code": code,
            "enrollment_id": str(uuid4()),
            "fingerprint": secrets.token_hex(32),
            "child_acknowledged": True,
            "notice_version": "ogk-2.1",
            "measurement_mode": mode,
        }
        result = parent.call("/api/agent/enroll", "POST", payload)
        assert result["measurement_mode"] == mode
        parent.call(
            "/api/agent/enroll",
            "POST",
            {**payload, "measurement_mode": "windows" if mode == "demo" else "demo"},
            status=409,
        )
        parent.call(
            "/api/agent/heartbeat",
            "POST",
            {
                "usage": [{"day": today(), "seconds": seconds}],
                "activity_state": "active" if mode == "windows" else "demo_running",
                "idle_seconds": 2,
            },
            token=result["access_token"],
        )
        profiles[mode] = (result, payload)
    overview = parent.call("/api/parent/overview")
    totals = overview["week"][-1]
    assert (totals["windows_seconds"], totals["demo_seconds"], totals["seconds"]) == (
        43,
        17,
        60,
    )
    print(
        "PASS separate Windows/demo usage and enrollment-mode replay checks", flush=True
    )
    device, payload = profiles["windows"]
    parent.call(
        "/api/agent/heartbeat",
        "POST",
        {"usage": [], "activity_state": "locked"},
        token=device["access_token"],
    )
    updated = next(
        row
        for row in parent.call("/api/parent/overview")["devices"]
        if row["id"] == device["id"]
    )
    assert updated["activity_state"] == "locked" and updated["idle_seconds"] is None
    assert updated["used_seconds"] == 43
    parent.call(
        "/api/agent/heartbeat",
        "POST",
        {"usage": [], "activity_state": "not-a-state"},
        token=device["access_token"],
        status=422,
    )
    print(
        "PASS activity state reaches dashboard without changing usage; invalid state rejected",
        flush=True,
    )
    lab.stop("server")
    lab.start("server")
    assert parent.call("/api/parent/overview")["week"][-1]["windows_seconds"] == 43
    print(
        "PASS upgraded database retains both measurement profiles after restart",
        flush=True,
    )
    print("0.3 HTTP checks passed (3 groups; Windows input was simulated).", flush=True)


def main():
    with tempfile.TemporaryDirectory(prefix="mmt-v03-") as directory:
        lab = Lab(directory)
        try:
            run(lab)
            return 0
        except Exception as error:
            print(f"FAIL: {error}", file=sys.stderr)
            return 1
        finally:
            lab.close()


if __name__ == "__main__":
    raise SystemExit(main())
