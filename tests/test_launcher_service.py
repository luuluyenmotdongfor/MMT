"""Service lifecycle regression checks with a fake SCM and console handler."""

from contextlib import ExitStack
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

from scripts import run_demo


@unittest.skipUnless(sys.platform == 'win32', 'Windows SCM and console API')
class LauncherServiceTests(unittest.TestCase):
    def setUp(self):
        import win32service
        import pywintypes

        self.constants = win32service
        self.error = pywintypes.error
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        # Patch the actual calls, retaining constants used by the session.
        for name in ('OpenSCManager', 'OpenService', 'CloseServiceHandle',
                     'StartService', 'ControlService', 'QueryServiceStatus'):
            self.stack.enter_context(patch('win32service.' + name))
        self.handler = self.stack.enter_context(patch('win32api.SetConsoleCtrlHandler'))
        self.sleep = self.stack.enter_context(patch('scripts.run_demo.time.sleep'))
        self.scm = win32service
        self.scm.OpenService.return_value = 'service-handle'
        self.scm.QueryServiceStatus.return_value = (0, win32service.SERVICE_STOPPED)
        self.session = run_demo.WindowsServiceSession()

    def test_started_service_stops_and_releases_handles(self):
        self.session.start()
        self.scm.QueryServiceStatus.side_effect = [
            (0, self.constants.SERVICE_RUNNING),
            (0, self.constants.SERVICE_STOP_PENDING),
            (0, self.constants.SERVICE_STOPPED)]
        self.session.close()
        self.scm.ControlService.assert_called_once_with('service-handle', self.constants.SERVICE_CONTROL_STOP)
        self.handler.assert_called_with(self.session.handler, False)
        self.scm.CloseServiceHandle.assert_called_with('service-handle')

    def test_already_running_service_belongs_to_windows_demo_session(self):
        self.scm.StartService.side_effect = self.error(1056, 'StartService', 'Already running')
        self.session.start()
        self.scm.QueryServiceStatus.side_effect = [
            (0, self.constants.SERVICE_RUNNING), (0, self.constants.SERVICE_STOPPED)]
        self.assertTrue(self.session.console_event(2))
        self.assertFalse(self.session.active)

    def test_tray_starts_with_windowless_python_without_console_window(self):
        from agent import service
        with patch('win32ts.WTSQueryUserToken') as token, \
             patch('win32profile.CreateEnvironmentBlock', return_value={}), \
             patch('win32process.STARTUPINFO'), \
             patch('win32process.CreateProcessAsUser', return_value=('process', Mock(), 42, 0)) as spawn, \
             patch('psutil.Process') as proc, \
             patch.object(Path, 'is_file', return_value=True):
            proc.return_value.username.return_value = 'child'
            service.spawn_tray(1, 9000, 'secret')
        args = spawn.call_args.args
        self.assertEqual(Path(args[1]).name, 'pythonw.exe')
        self.assertTrue(args[6] & subprocess.CREATE_NO_WINDOW)
        token.return_value.Close.assert_called_once()

    def test_stop_pending_is_waited_for_without_second_stop_request(self):
        self.session.start()
        self.scm.QueryServiceStatus.side_effect = [
            (0, self.constants.SERVICE_STOP_PENDING), (0, self.constants.SERVICE_STOPPED)]
        self.session.close()
        self.scm.ControlService.assert_not_called()

    def test_start_denied_releases_handle_without_stopping_existing_service(self):
        self.scm.StartService.side_effect = self.error(5, 'StartService', 'Access denied')
        with self.assertRaises(self.error):
            self.session.start()
        self.session.close()
        self.scm.ControlService.assert_not_called()
        self.scm.CloseServiceHandle.assert_called_with('service-handle')

    def test_demo_keyboard_interrupt_stops_service_before_server(self):
        session = Mock()
        server = Mock()
        server.poll.return_value = None
        order = Mock()
        order.attach_mock(session.close, 'service_stop')
        order.attach_mock(server.send_signal, 'server_stop')
        with patch.object(sys, 'argv', ['run_demo.py', '--mode', 'windows']), \
             patch('scripts.run_demo.WindowsServiceSession', return_value=session), \
             patch('scripts.run_demo.subprocess.run', return_value=Mock(returncode=0)), \
             patch('scripts.run_demo.subprocess.Popen', return_value=server), \
             patch('scripts.run_demo.socket.socket'), \
             patch('scripts.run_demo.ready'), \
             patch('scripts.runtime_keys.environment', return_value={}), \
             patch('scripts.run_demo.build_opener'), \
             patch('scripts.run_demo.webbrowser.open', side_effect=KeyboardInterrupt):
            self.assertEqual(run_demo.main(), 0)
        session.start.assert_called_once()
        self.assertEqual([call[0] for call in order.mock_calls], ['service_stop', 'server_stop'])

    def test_update_stops_before_copy_and_retains_service_configuration(self):
        from scripts import manage_service
        order = Mock()
        with patch.object(sys, 'argv', ['manage_service.py', 'update']), \
             patch('ctypes.windll.shell32.IsUserAnAdmin', return_value=True), \
             patch('agent.local_store.prepare_store'), \
             patch('agent.local_store.agent_db_path', return_value=Path('unused')), \
             patch('win32serviceutil.QueryServiceStatus', return_value=(0, self.constants.SERVICE_RUNNING)), \
             patch('win32serviceutil.StopService') as stop, \
             patch('win32serviceutil.WaitForServiceStatus') as wait, \
             patch.object(manage_service, 'stage_install', return_value=Path('installed')) as copy, \
             patch.object(manage_service, 'command') as command, \
             patch('agent.service_config.save_config') as config:
            for name, method in [('stop', stop), ('wait', wait), ('copy', copy), ('command', command)]:
                order.attach_mock(method, name)
            manage_service.main()
        self.assertEqual([call[0] for call in order.mock_calls], ['stop', 'wait', 'copy', 'command', 'command'])
        config.assert_not_called()


if __name__ == '__main__':
    unittest.main()
