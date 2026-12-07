"""Local administrator bootstrap; password is prompted, never placed in argv/logs."""

import argparse
import getpass
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.runtime_keys import environment
from server.database import create_database
from server.security_routes import UserCreate, create_user
from server.audit import audit


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--username", required=True)
    p.add_argument("--role", choices=["parent", "admin"], required=True)
    args = p.parse_args()
    password = getpass.getpass("Password (at least 10 characters): ")
    if password != getpass.getpass("Repeat password: "):
        raise SystemExit("Passwords differ")
    os.environ.update(environment(Path(__file__).resolve().parents[1] / "data/secrets"))
    db = create_database()
    with db.connect(write=True) as c:
        uid = create_user(
            c, UserCreate(username=args.username, password=password, role=args.role)
        )
        audit(c, None, "local_user_bootstrap", new_value={"id": uid, "role": args.role})
    print("User created:", args.username, args.role)


if __name__ == "__main__":
    main()
