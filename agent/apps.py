"""Foreground usage and cached app rules. Provider is injected for automated tests."""

from datetime import date, timedelta
import time

from shared.common import today
from shared.rules import app_restriction
from shared.family import app_granted, break_until, quota_suspended

SCHEMA = """
CREATE TABLE IF NOT EXISTS applications (
    app_id TEXT PRIMARY KEY, name TEXT NOT NULL, exe_path TEXT NOT NULL,
    protected_reason TEXT NOT NULL, last_seen REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS application_usage (
    app_id TEXT NOT NULL REFERENCES applications(app_id), day TEXT NOT NULL,
    seconds INTEGER NOT NULL, PRIMARY KEY(app_id,day)
);
"""


class AppTracker:
    def __init__(self, agent, provider):
        self.agent, self.provider, self.db = agent, provider, agent.db
        self.db.initialize(SCHEMA)
        with self.db.connect(write=True) as c:
            c.execute("UPDATE applications SET exe_path=''")
        self.previous = None
        self.fractions = {}
        self.day = today()
        self.error = ""
        self.foreground_name = ""

    def observe(self, elapsed, state):
        if self.day != today():
            self.day, self.previous, self.fractions = today(), None, {}
        if state != "active":
            if self.previous and self.foreground_name:
                self.agent.add_event('app_stop',self.foreground_name)
            self.previous = None
            self.foreground_name = ""
            return
        try:
            app = self.provider.foreground()
            self.error = ""
        except OSError as error:
            self.error, self.previous = str(error), None
            self.foreground_name = ""
            return
        if not app:
            if self.previous and self.foreground_name:
                self.agent.add_event('app_stop',self.foreground_name)
            self.previous = None
            self.foreground_name = ""
            return
        app_id = app["app_id"]
        if self.previous != app_id:
            if self.previous and self.foreground_name:
                self.agent.add_event('app_stop',self.foreground_name)
            self.agent.add_event('app_start',app['name'])
        self.foreground_name = app["name"]
        with self.db.connect(write=True) as connection:
            known = connection.execute(
                "SELECT 1 FROM applications WHERE app_id=?", (app_id,)
            ).fetchone()
            if (
                not known
                and connection.execute("SELECT COUNT(*) FROM applications").fetchone()[
                    0
                ]
                >= 100
            ):
                self.error, self.previous = "Đã đạt 100 mã ứng dụng của bản lab.", None
                return
            connection.execute(
                """INSERT INTO applications VALUES(?,?,?,?,?) ON CONFLICT(app_id)
                DO UPDATE SET name=excluded.name,exe_path=excluded.exe_path,
                protected_reason=excluded.protected_reason,last_seen=excluded.last_seen""",
                (
                    app_id,
                    app["name"][:260],
                    "",
                    app["protected_reason"][:200],
                    time.time(),
                ),
            )
            seconds = 0
            if self.previous == app_id and 0 < elapsed <= 3:
                fraction = self.fractions.get(app_id, 0) + elapsed
                seconds, self.fractions[app_id] = (
                    int(fraction),
                    fraction - int(fraction),
                )
            if seconds:
                connection.execute(
                    """INSERT INTO application_usage VALUES(?,?,?)
                    ON CONFLICT(app_id,day) DO UPDATE SET seconds=MIN(86400,application_usage.seconds+excluded.seconds)""",
                    (app_id, self.day, seconds),
                )
        self.previous = app_id

    def payload(self):
        start = (date.fromisoformat(today()) - timedelta(days=89)).isoformat()
        with self.db.connect() as connection:
            apps = [
                dict(row)
                for row in connection.execute(
                    "SELECT app_id,name,protected_reason FROM applications"
                )
            ]
            usage = [
                dict(row)
                for row in connection.execute(
                    "SELECT app_id,day,seconds FROM application_usage WHERE day>=?",
                    (start,),
                )
            ]
        return {"applications": apps, "app_usage": usage}

    def reconcile(self, connection, policy):
        if policy.get("day") != today():
            return
        for row in policy.get("app_today", []):
            if connection.execute(
                "SELECT 1 FROM applications WHERE app_id=?", (row["app_id"],)
            ).fetchone():
                connection.execute(
                    """INSERT INTO application_usage VALUES(?,?,?) ON CONFLICT(app_id,day)
                    DO UPDATE SET seconds=MAX(application_usage.seconds,excluded.seconds)""",
                    (row["app_id"], today(), row["seconds"]),
                )

    def snapshot(self):
        start = (date.fromisoformat(today()) - timedelta(days=6)).isoformat()
        with self.db.connect() as connection:
            policy = self.agent.effective_policy(connection)
            rules = {r["app_id"]: r for r in policy.get("app_rules", [])}
            names = {r.get('process_name','').lower(): r for r in policy.get('app_rules', []) if r.get('process_name')}
            apps = [
                dict(row)
                for row in connection.execute(
                    """SELECT a.*,COALESCE(u.seconds,0) AS used_seconds,
                COALESCE((SELECT SUM(w.seconds) FROM application_usage w WHERE w.app_id=a.app_id AND w.day>=?),0) AS week_seconds
                FROM applications a LEFT JOIN application_usage u ON u.app_id=a.app_id AND u.day=?
                ORDER BY a.last_seen DESC""",
                    (start, today()),
                )
            ]
        totals = {}
        for app in apps:
            category = (rules.get(app['app_id']) or names.get(app['name'].lower()) or {}).get('category', 'other')
            totals[category] = totals.get(category, 0) + app["used_seconds"]
        suspended, pause = quota_suspended(policy), break_until(policy, time.time())
        limits = policy.get("family_policy", {}).get("group_limits", {})
        for app in apps:
            app.pop("exe_path", None)
            app["rule"] = rules.get(app['app_id']) or names.get(app['name'].lower())
            app["granted"] = app_granted(policy, app["app_id"], time.time())
            rule = app["rule"] or {}
            app["restriction"] = None
            if not app["protected_reason"] and not app["granted"] and not pause:
                app["restriction"] = app_restriction(
                    {**rule, "daily_minutes": None} if suspended else rule,
                    app["used_seconds"],
                )
                category = rule.get("category", "other")
                if (
                    not app["restriction"]
                    and not suspended
                    and category in limits
                    and totals.get(category, 0) >= limits[category] * 60
                ):
                    app["restriction"] = (
                        "Đã hết hạn mức chung của nhóm ứng dụng hôm nay."
                    )
        return {
            "items": apps,
            "error": self.error,
            "foreground": self.foreground_name,
            "groups": totals,
        }

    def next_violation(self):
        rows = {
            row["app_id"]: row for row in self.snapshot()["items"] if row["restriction"]
        }
        if not rows:
            return None
        try:
            targets = self.provider.targets(set(rows))
            if targets:
                target = targets[0]
                return {
                    "kind": "app",
                    "target": target,
                    "reason": rows[target["app_id"]]["restriction"],
                    'actor': rows[target['app_id']].get('rule',{}).get('actor','Phụ huynh') if rows[target['app_id']].get('rule') else 'Phụ huynh',
                }
        except OSError as error:
            self.error = str(error)
        return None

    def still_restricted(self, target):
        row = next(
            (
                row
                for row in self.snapshot()["items"]
                if row["app_id"] == target["app_id"]
            ),
            None,
        )
        return bool(row and row["restriction"] and self.provider.alive(target))
