"""F1/F2/NT3/NT6 contract checks; only reserved neutral domains are fixtures."""
from datetime import datetime, timezone
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import dns.message
import dns.rcode
from pydantic import ValidationError

from agent.clock_guard import TrustedClock
from agent.core import Agent
from agent.dns_proxy import DNSProxy
from agent.ipc import Bridge
from agent.apps import AppTracker
from shared.common import VIETNAM
from shared.rules import Schedule, allowed_now
from shared.web import CATEGORY_NAMES, DOMAIN_DATASET, SAFETY_DOMAINS, WebPolicy, decision, default_web_policy, safe_target
from server.database import create_database


class Phase23Rules(unittest.TestCase):
    def test_schedule_7_by_48_boundary_and_legacy_windows(self):
        rows = ['0' * 48 for _ in range(7)]
        rows[0] = '0' * 18 + '1' * 2 + '0' * 28
        policy = Schedule(enabled=True, matrix=rows).model_dump()
        self.assertTrue(allowed_now(policy, datetime(2026, 11, 30, 2, 0, tzinfo=timezone.utc)))
        self.assertFalse(allowed_now(policy, datetime(2026, 11, 30, 3, 0, tzinfo=timezone.utc)))
        self.assertFalse(allowed_now(policy, datetime(2026, 12, 1, 2, 0, tzinfo=timezone.utc)))
        self.assertTrue(allowed_now(Schedule(enabled=True, windows=[{'days':[0], 'start':540, 'end':600}]).model_dump(),
                                    datetime(2026, 11, 30, 2, 0, tzinfo=timezone.utc)))
        with self.assertRaises(ValidationError): Schedule(enabled=True, matrix=['1' * 48] * 6)

    def test_weekday_weekend_quota_and_migration_columns(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.dict(os.environ, {'MMT_SERVER_DB': str(Path(folder) / 'server.db')}):
                db = create_database()
                with db.connect() as c:
                    cols = {row[1] for row in c.execute('PRAGMA table_info(devices)')}
                self.assertTrue({'weekday_seconds', 'weekend_seconds'} <= cols)
            agent = Agent(Path(folder) / 'agent.db', 'http://127.0.0.1:8000')
            with agent.db.connect(write=True) as c:
                agent.put(c, 'policy', {'weekday_seconds': 3600, 'weekend_seconds': 7200, 'daily_seconds': 3600})
            with patch('agent.core.today', return_value='2026-12-04'):
                self.assertEqual(agent.snapshot()['daily_seconds'], 3600)
            with patch('agent.core.today', return_value='2026-12-05'):
                self.assertEqual(agent.snapshot()['daily_seconds'], 7200)

    def test_monotonic_rejects_three_hour_rollback_and_new_day(self):
        clock = TrustedClock({'server': 1_800_000_000.0, 'mono': 100.0})
        self.assertEqual(clock.now(wall=1_800_000_100-10800, mono=200), 1_800_000_100)
        self.assertTrue(clock.suspect(wall=1_800_000_100-10800, mono=200))
        self.assertFalse(clock.suspect(wall=1_800_000_100, mono=200))
        expected_day = datetime.fromtimestamp(1_800_000_100, VIETNAM).date().isoformat()
        self.assertEqual(clock.day(wall=1, mono=200), expected_day)

    def test_offline_72h_opens_controls_even_with_clock_rollback(self):
        with tempfile.TemporaryDirectory() as folder:
            agent = Agent(Path(folder) / 'agent.db', 'http://127.0.0.1:8000')
            with agent.db.connect(write=True) as c:
                agent.put(c, 'policy', {'expires_at': 1_800_000_000+72*3600,
                    'daily_seconds': 60, 'lock_on_limit': True, 'web_policy': {'enabled': True},
                    'app_rules': [{'app_id': 'a' * 64}]})
            agent.trusted_clock = TrustedClock({'server':1_800_000_000,'mono':100})
            with patch('agent.clock_guard.time.monotonic',return_value=100+72*3600+1), patch('agent.clock_guard.time.time',return_value=1_800_000_000-10800):
                with agent.db.connect() as c:
                    policy=agent.effective_policy(c)
                self.assertTrue(policy['offline_expired'])
                self.assertFalse(policy['lock_on_limit'])
                self.assertEqual(policy['web_policy'], {})
                self.assertEqual(policy['weekday_seconds'], 86400)
                self.assertEqual(policy['weekend_seconds'], 86400)

    def test_reboot_reanchors_remaining_lease_using_offline_elapsed_time(self):
        server = 1_800_000_000
        saved = {'server':server, 'mono':500, 'wall':server, 'boot':'old'}
        for elapsed in (1800, 73*3600):
            with self.subTest(elapsed=elapsed), patch('agent.clock_guard.boot_id', return_value='new'), \
                 patch('agent.clock_guard.time.monotonic', return_value=600), \
                 patch('agent.clock_guard.time.time', return_value=server+elapsed):
                clock = TrustedClock(saved)
                self.assertTrue(clock.restore())
                self.assertEqual(clock.now(), server+elapsed)
                self.assertFalse(clock.restore())

    def test_legacy_clock_anchor_is_migrated_once_without_extending_expired_lease(self):
        server = 1_800_000_000
        for mono, elapsed in ((600,4*86400),(100,1800)):
            with self.subTest(mono=mono), patch('agent.clock_guard.boot_id', return_value='new'), \
                 patch('agent.clock_guard.time.monotonic', return_value=mono), \
                 patch('agent.clock_guard.time.time', return_value=server+elapsed):
                clock=TrustedClock({'server':server,'mono':500})
                self.assertTrue(clock.restore())
                self.assertEqual(clock.now(),server+elapsed)
                self.assertFalse(clock.restore())
                self.assertEqual(clock.anchor['boot'],'new')
                confirmed = datetime.fromtimestamp(server+60,timezone.utc).isoformat()
                clock.update(confirmed,wall=server+elapsed,mono=mono)
                self.assertEqual(clock.now(),server+60)

    def test_dns_worker_fails_open_immediately_without_visible_tray(self):
        with tempfile.TemporaryDirectory() as folder:
            agent = Agent(Path(folder) / 'agent.db', 'http://127.0.0.1:8000')
            with agent.db.connect(write=True) as c:
                agent.put(c, 'policy', {'web_policy': {'enabled': True,
                    'block_domains': ['blocked-test-01.example']}})
            self.assertTrue(agent.web_policy()['enabled'])
            agent.gate = type('MissingTray', (), {'ready': lambda self: False})()
            self.assertEqual(agent.web_policy(), {})

    def test_six_categories_and_240_neutral_domains(self):
        self.assertEqual(set(CATEGORY_NAMES), {'education','entertainment','social','games','age_inappropriate','uncategorized'})
        self.assertGreaterEqual(len(DOMAIN_DATASET), 200)
        self.assertEqual(len(set(domain for domain, _ in DOMAIN_DATASET)), len(DOMAIN_DATASET))
        self.assertEqual(sum(domain.endswith('.example') for domain, _ in DOMAIN_DATASET), 240)
        schools = [domain for domain, category in DOMAIN_DATASET if not domain.endswith('.example')]
        self.assertEqual(len(schools), 20)
        self.assertTrue(all(category == 'education' for domain, category in DOMAIN_DATASET if domain in schools))
        self.assertTrue(default_web_policy('6-8')['safe_search'])
        self.assertTrue(default_web_policy('7-11')['enabled'])
        self.assertEqual(decision('social-001.example', default_web_policy('7-11'))[0], 'block')

    def test_safety_allowlist_cannot_be_overridden(self):
        for domain in SAFETY_DOMAINS:
            with self.subTest(domain=domain):
                self.assertEqual(decision(domain, {'enabled':True,'block_domains':[domain], 'default_action':'block'})[0], 'allow')
        self.assertEqual(decision('school-test.example', {'enabled':True,'default_action':'block'})[0], 'block')
        with self.assertRaises(ValidationError):
            WebPolicy(enabled=True, block_domains=['thquoixuan.hcm.edu.vn'])

    def test_google_bing_duckduckgo_safesearch(self):
        policy = {'enabled':True,'safe_search':True}
        self.assertEqual(safe_target('www.google.com',policy),'forcesafesearch.google.com')
        self.assertEqual(safe_target('www.bing.com',policy),'strict.bing.com')
        self.assertEqual(safe_target('duckduckgo.com',policy),'safe.duckduckgo.com')
        self.assertIsNone(safe_target('www.bing.com.evil.example',policy))

    def test_dns_block_pushes_only_etld_one_through_ipc(self):
        bridge=Bridge()
        token=bridge.reset(17)
        bridge.exchange(token, {'session_id':17,'visible':True})
        proxy=DNSProxy(lambda: {'enabled':True,'block_domains':['blocked-test-01.example'],
                                'actor':'Phụ huynh'}, port=0, on_block=bridge.web_blocked)
        wire=dns.message.make_query('sub.blocked-test-01.example','A').to_wire()
        self.assertEqual(dns.message.from_wire(proxy.answer(wire)).rcode(),dns.rcode.NXDOMAIN)
        notice=bridge.exchange(token, {'session_id':17,'visible':True})['web_notice']
        self.assertEqual(notice['subject'],'blocked-test-01.example')
        self.assertNotIn('sub.',notice['subject'])
        bridge.exchange(token, {'session_id':17,'visible':True,'web_report':notice['id']})
        self.assertEqual(bridge.events()[0],{'event':'web_report','subject':'blocked-test-01.example'})

    def test_app_rule_hash_still_applies_after_rename(self):
        class Provider:
            def foreground(self):
                return {'app_id':'a'*64,'name':'game.exe','protected_reason':''}
            def targets(self, ids):
                return [{'app_id':'a'*64,'name':'game.exe'}] if 'a'*64 in ids else []
        with tempfile.TemporaryDirectory() as folder:
            agent=Agent(Path(folder)/'agent.db','http://127.0.0.1:8000',mode='windows',activity=object())
            tracker=AppTracker(agent,Provider())
            agent.apps=tracker
            tracker.observe(1,'active')
            with agent.db.connect(write=True) as c:
                agent.put(c,'policy',{'app_rules':[{'app_id':'a'*64,'process_name':'notepad.exe',
                    'label':'Game','enabled':True,'blocked':True,'actor':'Phụ huynh'}]})
            violation=tracker.next_violation()
            self.assertEqual(violation['kind'],'app')
            self.assertEqual(violation['actor'],'Phụ huynh')


if __name__ == '__main__': unittest.main()
