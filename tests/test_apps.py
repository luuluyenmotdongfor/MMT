import ctypes as C
from datetime import date, timedelta
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from agent.apps import AppTracker
from agent.core import Agent
from agent.enforcement import Enforcer
from agent.windows_apps import FileHashes, WindowsApplications
from shared.common import today
from test_enforcement import Notice

APP_ID="a"*64


class FakeApps:
    def __init__(self):
        self.value={"app_id":APP_ID,"name":"game.exe","exe_path":r"C:\Games\game.exe",
                    "protected_reason":"","pid":101,"born":1.0}
        self.running=True
        self.closed=[]
    def foreground(self):return dict(self.value) if self.running else None
    def targets(self,ids):return [dict(self.value)] if self.running and self.value["app_id"] in ids else []
    def alive(self,target):return self.running and (target["pid"],target["born"])==(self.value["pid"],self.value["born"])
    def close(self,target):self.closed.append(target);self.running=False


class AppTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.wall,self.mono=1_800_000_000.0,100.0
        for name,fn in (("time",lambda:self.wall),("monotonic",lambda:self.mono)):
            p=patch("agent.enforcement.time."+name,side_effect=fn);p.start();self.addCleanup(p.stop)
        self.agent=Agent(Path(self.temp.name)/"a.db","http://127.0.0.1:1",mode="windows",activity=object())
        self.provider=FakeApps();self.agent.apps=self.apps=AppTracker(self.agent,self.provider)
        self.notice=Notice();self.locks=[]
        self.agent.enforcer=self.control=Enforcer(self.agent,self.notice,lambda:self.locks.append(True))
        self.agent.activity_state="active"
        self.agent.last_sync=self.wall
        with self.agent.db.connect(write=True) as c:
            self.agent.put(c,"identity",{"device_id":"fixture","name":"fixture"})
        self.rule(enabled=False)
        self.apps.observe(0,"active")

    def rule(self,**kwargs):
        rule={"app_id":APP_ID,"label":"Game","enabled":True,"blocked":True,**kwargs}
        with self.agent.db.connect(write=True) as c:
            self.agent.put(c,"policy",{"day":today(),"daily_seconds":7200,"app_rules":[rule]})

    def advance(self,n=1):
        for _ in range(n):
            self.wall+=1;self.mono+=1;self.control.step()

    def test_time_only_counts_same_foreground_in_active_intervals(self):
        self.apps.observe(1,"active")
        self.apps.observe(1,"idle")
        self.apps.observe(1,"active")
        self.apps.observe(1,"active")
        self.provider.value={**self.provider.value,"app_id":"b"*64,"name":"other.exe"}
        self.apps.observe(1,"active");self.apps.observe(1,"active")
        counts={r["app_id"]:r["used_seconds"] for r in self.apps.snapshot()["items"]}
        self.assertEqual(counts,{APP_ID:2,"b"*64:1})

    def test_stop_event_uses_measured_foreground_duration(self):
        with patch.object(self.agent, 'add_event') as add:
            self.apps.observe(2, 'active')
            self.apps.observe(1, 'active')
            self.apps.observe(0, 'idle')
            self.apps.observe(0, 'idle')
        add.assert_called_once_with('app_stop', self.provider.value['name'], 3)

    def test_original_observation_survives_restart_without_exposing_it_in_report(self):
        fresh = AppTracker(self.agent, self.provider)
        self.assertEqual(fresh.known_name(APP_ID), 'game.exe')
        self.assertNotIn('source_name', fresh.snapshot()['items'][0])

    def test_restart_does_not_count_closed_interval(self):
        self.apps.observe(2,"active")
        fresh=AppTracker(self.agent,self.provider)
        fresh.observe(2,"active")
        self.assertEqual(fresh.snapshot()["items"][0]["used_seconds"],2)

    def test_day_change_discards_fraction_and_previous_app(self):
        self.apps.observe(0.9,"active")
        tomorrow=(date.fromisoformat(today())+timedelta(days=1)).isoformat()
        with patch("agent.apps.today",return_value=tomorrow):
            self.apps.observe(0.9,"active")
            self.assertEqual(self.apps.snapshot()["items"][0]["used_seconds"],0)

    def test_read_error_never_attributes_old_app(self):
        with patch.object(self.provider,"foreground",side_effect=OSError("fixture read error")):
            self.apps.observe(1,"active")
        self.assertIn("fixture",self.apps.error)
        self.apps.observe(1,"active")
        self.assertEqual(self.apps.snapshot()["items"][0]["used_seconds"],0)

    def test_new_app_rules_default_disabled(self):
        self.advance(45)
        self.assertEqual(self.provider.closed,[])

    def test_app_warning_then_closes_one_target_with_confirmation_offline(self):
        self.rule()
        self.advance(31)
        self.assertEqual(self.provider.closed,[])
        self.advance()
        self.assertEqual(len(self.provider.closed),1)
        self.advance()
        self.assertEqual(self.control.history()[0]["status"],"closed")
        self.assertEqual(self.locks,[])

    def test_policy_change_cancels_pending_close(self):
        self.rule();self.advance(5);self.rule(enabled=False);self.advance(40)
        self.assertEqual(self.provider.closed,[])
        self.assertEqual(self.control.history()[0]["status"],"cancelled")

    def test_app_disappears_or_pid_changes_before_deadline(self):
        self.rule();self.advance(5)
        self.provider.value["born"]=2.0
        self.advance()
        self.assertEqual(self.control.history()[0]["status"],"cancelled")
        self.assertEqual(self.provider.closed,[])

    def test_protected_app_cannot_trigger_controller(self):
        self.rule();self.provider.value["protected_reason"]="system"
        self.apps.observe(1,"active");self.advance(35)
        self.assertEqual(self.provider.closed,[])

    def test_relief_prevents_app_closure(self):
        self.rule();self.advance(5);self.control.defer();self.advance(45)
        self.assertEqual(self.provider.closed,[])

    def test_device_schedule_warning_cancels_when_allowed(self):
        with self.agent.db.connect(write=True) as c:
            self.agent.put(c,"policy",{"day":today(),"daily_seconds":7200,"schedule_policy":{"enabled":True,"windows":[]}})
        self.advance(1)
        self.assertEqual(self.control.pending["kind"],"schedule")
        with self.agent.db.connect(write=True) as c:
            self.agent.put(c,'policy',{'day':today(),'daily_seconds':7200,'schedule_policy':{}})
        self.advance(4)
        self.assertEqual(self.locks,[])
        self.assertEqual(self.control.history()[0]["status"],"cancelled")

    def test_usage_reconcile_is_monotonic(self):
        self.apps.observe(2,"active")
        for seconds in (20,10,20):
            with self.agent.db.connect(write=True) as c:
                self.apps.reconcile(c,{"day":today(),"app_today":[{"app_id":APP_ID,"seconds":seconds}]})
        self.assertEqual(self.apps.snapshot()["items"][0]["used_seconds"],20)


class HashAndNativeGuardTests(unittest.TestCase):
    def test_tool_exemption_requires_signed_executable_identity(self):
        provider=WindowsApplications.__new__(WindowsApplications)
        provider.protected_pids={1}
        provider.self_hash='agent-hash'
        provider.windows_dir='c:\\windows\\'
        provider.signed_images={}
        provider.hashes=type('Hashes',(),{'digest':lambda self,*args,**kwargs:APP_ID})()
        for original, signed, expected in ((None,False,False),('game.exe',True,False),
                                            ('chrome.exe',False,False),('chrome.exe',True,True)):
            provider.signed_images.clear()
            with self.subTest(original=original,signed=signed), \
                 patch.object(provider,'original_name',return_value=original), \
                 patch('agent.windows_apps.verified_signature',return_value=signed):
                self.assertEqual(bool(provider.protection(99,r'C:\Apps\\chrome.exe',APP_ID)),expected)
        self.assertTrue(provider.protection(1,r'C:\Apps\\custom.exe',APP_ID))
        self.assertTrue(provider.protection(99,r'C:\Windows\System32\svchost.exe',APP_ID))
        self.assertFalse(provider.protection(99,r'C:\Windows\Temp\fixture.exe',APP_ID))

    def test_rename_retains_hash_and_file_change_invalidates_cache(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"original.exe";path.write_bytes(b"version one")
            hashes=FileHashes();first=hashes.digest(path)
            renamed=path.with_name("renamed.exe");path.rename(renamed)
            self.assertEqual(first,hashes.digest(renamed))
            renamed.write_bytes(b"version two")
            self.assertNotEqual(first,hashes.digest(renamed))

    def provider(self):
        provider=WindowsApplications.__new__(WindowsApplications)
        provider.supported=True;provider.initialization_error=""
        record={"app_id":APP_ID,"protected_reason":"","exe_path":r"C:\Games\g.exe","pid":100,"born":1.0}
        provider.record=lambda proc:dict(record)
        class Hashes:
            value=APP_ID
            def digest(self,path,refresh=False):return self.value
        class Kernel:
            critical=0;freed=0
            def OpenProcess(self,*args):return 123
            def IsProcessCritical(self,handle,pointer):C.cast(pointer,C.POINTER(C.c_int))[0]=self.critical;return 1
            def CloseHandle(self,handle):self.freed+=1
        class Process:
            pid=100;born=1.0;terminated=0
            def create_time(self):return self.born
            def is_running(self):return True
            def terminate(self):self.terminated+=1
        provider.hashes,provider.kernel=Hashes(),Kernel()
        return provider,Process(),record

    def test_native_close_rechecks_identity_then_requests_one_process(self):
        provider,proc,target=self.provider()
        with patch("agent.windows_apps.sys.platform","win32"),patch("agent.windows_apps.psutil.Process",return_value=proc):
            provider.close(target)
        self.assertEqual(proc.terminated,1);self.assertEqual(provider.kernel.freed,1)

    def test_pid_reuse_hash_change_and_critical_target_refused(self):
        for change in ("pid","hash","critical"):
            provider,proc,target=self.provider()
            if change=="pid":proc.born=2.0
            if change=="hash":provider.hashes.value="b"*64
            if change=="critical":provider.kernel.critical=1
            with patch("agent.windows_apps.sys.platform","win32"),patch("agent.windows_apps.psutil.Process",return_value=proc):
                with self.assertRaises(OSError):provider.close(target)
            self.assertEqual(proc.terminated,0)

    def test_original_name_handles_missing_translation_table(self):
        provider=WindowsApplications.__new__(WindowsApplications)
        provider.original_names={}
        fake_win32=type("FakeWin32",(),{"GetFileVersionInfo":staticmethod(lambda *args: None)})
        fake_pywin=type("FakePyWin",(),{"error":OSError})
        with patch.dict(sys.modules,{"win32api":fake_win32,"pywintypes":fake_pywin}):
            self.assertIsNone(provider.original_name(r"C:\Tools\notranslation.exe","c"*64))

    @unittest.skipIf(sys.platform=="win32","Unsupported-platform check")
    def test_linux_cannot_execute_windows_process_close(self):
        provider=WindowsApplications()
        with self.assertRaises(OSError):provider.close({})
