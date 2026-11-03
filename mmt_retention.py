"""Logical 30-calendar-day retention (today plus 29 days) while the app runs."""
import asyncio
import json
from datetime import datetime, time as day_time, timedelta
from mmt_common import VIETNAM


def cleanup(database, role, now=None):
    now = datetime.now(VIETNAM) if now is None else now.astimezone(VIETNAM)
    cutoff = now.date()-timedelta(days=29)
    timestamp = datetime.combine(cutoff, day_time(), VIETNAM).timestamp()
    day_tables = (["usage", "application_usage", "allowances", "requests", "app_grants"] if role == "server"
                  else ["usage", "application_usage", "outbox"])
    timestamp_tables = ({"commands": "created", "control_audit": "at", "audit_events": "at",
                         "exception_actions": "created", "pair_codes": "expires"} if role == "server"
                        else {"activity_events": "at", "local_commands": "updated"})
    with database.connect(write=True) as connection:
        tables = {r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table in day_tables:
            if table in tables:
                connection.execute(f"DELETE FROM {table} WHERE day<?", (cutoff.isoformat(),))
        for table, column in timestamp_tables.items():
            if table in tables:
                connection.execute(f"DELETE FROM {table} WHERE {column}<?", (timestamp,))
        if role == "server":
            connection.execute("DELETE FROM sessions WHERE expires<?", (now.timestamp(),))
            connection.execute("DELETE FROM app_grants WHERE until<=?", (now.timestamp(),))
        elif "settings" in tables:
            row = connection.execute("SELECT value FROM settings WHERE key='policy'").fetchone()
            policy = json.loads(row[0]) if row else {}
            if policy.get("day", cutoff.isoformat()) < cutoff.isoformat():
                for key in ("used_seconds", "bonus_seconds", "app_today", "app_grants"):
                    policy.pop(key, None)
                connection.execute("UPDATE settings SET value=? WHERE key='policy'", (json.dumps(policy),))


async def loop(database, role):
    while True:
        await asyncio.sleep(3600)
        await asyncio.to_thread(cleanup, database, role)
