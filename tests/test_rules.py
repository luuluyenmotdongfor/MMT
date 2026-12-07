from datetime import datetime, timezone
import unittest

from pydantic import ValidationError
from shared.common import VIETNAM
from shared.rules import AppRule, Schedule, Window, allowed_now, app_restriction


class ScheduleTests(unittest.TestCase):
    def at(self, day, hour, minute=0):
        return datetime(2026, 11, day, hour, minute, tzinfo=VIETNAM)

    def test_weekday_start_included_end_excluded(self):
        schedule={"enabled":True,"windows":[{"days":[0,1,2,3,4],"start":360,"end":1260}]}
        self.assertFalse(allowed_now(schedule,self.at(2,5,59)))
        self.assertTrue(allowed_now(schedule,self.at(2,6)))
        self.assertTrue(allowed_now(schedule,self.at(2,20,59)))
        self.assertFalse(allowed_now(schedule,self.at(2,21)))
        self.assertFalse(allowed_now(schedule,self.at(7,12)))

    def test_overnight_belongs_to_start_day_including_sunday_wrap(self):
        schedule={"enabled":True,"windows":[{"days":[6],"start":1320,"end":120}]}
        self.assertTrue(allowed_now(schedule,self.at(1,23)))
        self.assertTrue(allowed_now(schedule,self.at(2,1,59)))
        self.assertFalse(allowed_now(schedule,self.at(2,2)))
        self.assertFalse(allowed_now(schedule,self.at(2,23)))

    def test_midnight_boundary_and_all_day(self):
        schedule={"enabled":True,"windows":[{"days":[0],"start":0,"end":1440}]}
        self.assertTrue(allowed_now(schedule,self.at(2,0)))
        self.assertTrue(allowed_now(schedule,self.at(2,23,59)))
        self.assertFalse(allowed_now(schedule,self.at(3,0)))

    def test_timezone_conversion_and_multiple_windows(self):
        schedule={"enabled":True,"windows":[{"days":[1],"start":480,"end":540},{"days":[1],"start":780,"end":840}]}
        self.assertTrue(allowed_now(schedule,datetime(2026,11,3,1,30,tzinfo=timezone.utc)))
        self.assertFalse(allowed_now(schedule,self.at(3,10)))
        self.assertTrue(allowed_now(schedule,self.at(3,13,30)))

    def test_invalid_and_ambiguous_windows_rejected(self):
        for fields in ({"days":[True],"start":0,"end":60},{"days":[7],"start":0,"end":60},
                       {"days":[0,0],"start":0,"end":60},{"days":[0],"start":60,"end":60},
                       {"days":[0],"start":"60","end":120}):
            with self.assertRaises(ValidationError):Window(**fields)
        with self.assertRaises(ValidationError):Schedule(enabled=True,windows=[])

    def test_disabled_schedule_and_rule_are_permissive(self):
        self.assertTrue(allowed_now({}))
        self.assertTrue(allowed_now({"enabled":False,"windows":[]}))
        self.assertIsNone(app_restriction({"enabled":False,"blocked":True},1000))

    def test_app_quota_boundary_and_combined_restrictions(self):
        rule=AppRule(label="Game",enabled=True,daily_minutes=1).model_dump()
        self.assertIsNone(app_restriction(rule,59))
        self.assertIn("hạn mức",app_restriction(rule,60))
        rule["blocked"]=True
        self.assertIn("chặn",app_restriction(rule,0))
        rule["blocked"]=False
        rule["schedule"]={"enabled":True,"windows":[{"days":[6],"start":0,"end":1440}]}
        self.assertIn("khung giờ",app_restriction(rule,0,self.at(2,12)))
