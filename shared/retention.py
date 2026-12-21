"""Logical 90-calendar-day retention (today plus 89 days) while the app runs."""

import asyncio
from datetime import datetime, time as day_time, timedelta
from shared.common import VIETNAM


def cleanup(database, role, now=None):
    now = datetime.now(VIETNAM) if now is None else now.astimezone(VIETNAM)
    cutoff = now.date() - timedelta(days=89)
    timestamp = datetime.combine(cutoff, day_time(), VIETNAM).timestamp()
    day_tables = (
        ["usage", "application_usage", "allowances", "requests", "app_grants"]
        if role == "server"
        else ["usage", "application_usage", "outbox"]
    )
    timestamp_tables = (
        {
            "commands": "created",
            "control_audit": "at",
            "audit_events": "at",
            "audit_logs": "timestamp",
            "exception_actions": "created",
            "pair_codes": "expires",
            "clock_alert_receipts": "received",
        }
        if role == "server"
        else {"activity_events": "at", "local_commands": "updated", "clock_alert_outbox": "ts"}
    )
    with database.connect(write=True) as connection:
        tables = {
            r[0]
            for r in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        for table in day_tables:
            if table in tables:
                connection.execute(
                    f"DELETE FROM {table} WHERE day<?", (cutoff.isoformat(),)
                )
        for table, column in timestamp_tables.items():
            if table in tables:
                connection.execute(
                    f"DELETE FROM {table} WHERE {column}<?", (timestamp,)
                )
        if role == "server" and "events" in tables:
            connection.execute("DELETE FROM events WHERE CAST(strftime('%s',ts) AS INTEGER)<?", (int(timestamp),))
        if "applications" in tables:
            if role == 'server':
                stale = [(r['device_id'],r['app_id']) for r in connection.execute(
                    'SELECT device_id,app_id FROM applications WHERE last_seen<?',(timestamp,))]
                for did,aid in stale:
                    for table in ('application_usage','app_grants','application_rules'):
                        connection.execute(f'DELETE FROM {table} WHERE device_id=? AND app_id=?',(did,aid))
                    connection.execute('DELETE FROM applications WHERE device_id=? AND app_id=?',(did,aid))
            else:
                connection.execute('DELETE FROM application_usage WHERE app_id IN (SELECT app_id FROM applications WHERE last_seen<?)',(timestamp,))
                connection.execute('DELETE FROM applications WHERE last_seen<?',(timestamp,))
        if role == "agent" and "event_outbox" in tables:
            connection.execute("DELETE FROM event_outbox WHERE created<?", (timestamp,))
        if role == "server":
            connection.execute(
                "DELETE FROM pair_codes WHERE expires<=?", (now.timestamp(),)
            )
            connection.execute(
                "DELETE FROM sessions WHERE expires<?", (now.timestamp(),)
            )
            connection.execute(
                "DELETE FROM app_grants WHERE until<=?", (now.timestamp(),)
            )
        elif "settings" in tables:
            from agent.core import Agent

            policy = Agent.get(connection, "policy", {})
            if policy.get("day", cutoff.isoformat()) < cutoff.isoformat():
                if policy.get("hmac"):
                    Agent.put(connection, "policy", {})
                    return
                for key in ("used_seconds", "bonus_seconds", "app_today", "app_grants"):
                    policy.pop(key, None)
                Agent.put(connection, "policy", policy)


async def loop(database, role):
    while True:
        await asyncio.sleep(3600)
        await asyncio.to_thread(cleanup, database, role)
