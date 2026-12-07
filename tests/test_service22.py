"""Service/tray/IPC/ACL/TLS boundary tests on Linux and Windows."""
import asyncio
import hashlib
import http.server
import json
import os
from pathlib import Path
import ssl
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from cryptography import x509
from cryptography.hazmat.primitives import serialization
from agent.core import Agent
from agent.ipc import Bridge, IPCServer
from agent.local_store import agent_db_path, prepare_store, protect_path
from agent.tls import pinned_context, pinned_handler, pinned_websocket_connection, require_pin
from agent.tray_gate import TrayGate
from scripts.create_certificate import ensure_certificate


class TrayTests(unittest.TestCase):
    def test_missing_icon_timeout_and_rotation(self):
        gate = TrayGate(timeout=3)
        old = gate.bind(1)
        self.assertFalse(gate.ready())
        self.assertTrue(gate.heartbeat(old, 1, True, now=100))
        self.assertTrue(gate.ready(now=102))
        self.assertFalse(gate.ready(now=103.1))
        self.assertFalse(gate.heartbeat(old, 1, False, now=104))
        new = gate.bind(2)
        self.assertNotEqual(old, new)
        self.assertFalse(gate.authentic(old, 1))
        gate.stop()
        self.assertFalse(gate.ready())

    def test_agent_fail_stop_has_no_activity_event(self):
        with tempfile.TemporaryDirectory() as folder:
            agent = Agent(Path(folder) / 'agent.db', 'http://127.0.0.1:8000', mode='windows', activity=object())
            agent.gate = TrayGate()
            agent.gate.bind(1)
            agent.active = True
            agent.tick_windows()
            self.assertFalse(agent.active)
            self.assertEqual(agent.activity_state, 'disconnected')
            with agent.db.connect() as connection:
                self.assertEqual(connection.execute('SELECT count(*) FROM activity_events').fetchone()[0], 0)


class IPCTests(unittest.TestCase):
    def setUp(self):
        self.bridge = Bridge()
        self.token = self.bridge.reset(16)
        self.ipc = IPCServer(self.bridge)
        self.ipc.start()

    def tearDown(self):
        self.ipc.close()

    def post(self, token, data):
        request = Request(f'http://127.0.0.1:{self.ipc.port}/v1/tray',
            json.dumps(data).encode(), {'X-OGK-Local-Token': token}, method='POST')
        return build_opener(ProxyHandler({})).open(request, timeout=2)

    def test_reject_token_session_and_extra_path(self):
        good = {'session_id': 16, 'visible': True}
        for token, payload, status in (
            ('bad', good, 403),
            (self.token, {'session_id': 17, 'visible': True}, 403),
            (self.token, {**good, 'exe_path': r'C:\private'}, 400),
            (self.token, {**good, 'visible': 1}, 400),
        ):
            with self.subTest(payload=payload), self.assertRaises(HTTPError) as error:
                self.post(token, payload)
            self.assertEqual(error.exception.code, status)
        self.assertFalse(self.bridge.gate.ready())

    def test_pulse_and_loss(self):
        with self.post(self.token, {'session_id': 16, 'visible': True,
              'sample': {'state': 'active'}, 'foreground_pid': 3}) as response:
            self.assertTrue(json.load(response)['ready'])
        self.assertEqual(self.bridge.sample()[1], 3)
        with self.post(self.token, {'session_id': 16, 'visible': False}) as response:
            self.assertFalse(json.load(response)['ready'])
        self.assertEqual(self.bridge.sample(), (None, None))

    def test_old_token_rejected_after_rotation(self):
        self.bridge.reset(17)
        with self.assertRaises(HTTPError) as error:
            self.post(self.token, {'session_id': 16, 'visible': True})
        self.assertEqual(error.exception.code, 403)


class ACLTests(unittest.TestCase):
    def test_programdata_path_and_test_override(self):
        with patch('agent.local_store.sys.platform', 'win32'):
            self.assertEqual(agent_db_path('windows', {'ProgramData': r'D:\ProgramData'}),
                             Path(r'D:\ProgramData') / 'OGK-Agent' / 'agent-windows.sqlite3')
            self.assertEqual(agent_db_path('windows', {'MMT_AGENT_DB': 'test.db'}), Path('test.db'))

    def test_linux_acl_noop(self):
        with tempfile.TemporaryDirectory() as folder, patch('agent.local_store.sys.platform', 'linux'):
            path = Path(folder) / 'OGK-Agent' / 'agent.db'
            self.assertEqual(prepare_store(path), path)
            self.assertTrue(path.parent.is_dir())
            self.assertFalse(protect_path(path.parent))

    def test_windows_acl_is_protected(self):
        from types import SimpleNamespace
        calls = []
        acl = type('ACL', (), {'AddAccessAllowedAceEx': lambda self, *args: None})
        con = SimpleNamespace(OBJECT_INHERIT_ACE=1, CONTAINER_INHERIT_ACE=2, GENERIC_ALL=4)
        sec = SimpleNamespace(WinLocalSystemSid=1, WinBuiltinAdministratorsSid=2, ACL=acl,
            ACL_REVISION_DS=3, SE_FILE_OBJECT=4, DACL_SECURITY_INFORMATION=8,
            PROTECTED_DACL_SECURITY_INFORMATION=16, CreateWellKnownSid=lambda sid, _: sid,
            SetNamedSecurityInfo=lambda *args: calls.append(args))
        with tempfile.TemporaryDirectory() as folder, patch.dict(sys.modules, {'win32security': sec, 'win32con': con}), patch('agent.local_store.sys.platform', 'win32'):
            self.assertTrue(protect_path(Path(folder)))
        self.assertEqual(calls[0][2], 24)


class TLSTests(unittest.TestCase):
    def test_requires_pin_and_tls12(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(require_pin('http://127.0.0.1:8000'))
            with self.assertRaises(ValueError):
                require_pin('https://127.0.0.1:8443')
        with self.assertRaises(ValueError):
            require_pin('https://127.0.0.1:8443', 'wrong')
        self.assertEqual(pinned_context().minimum_version, ssl.TLSVersion.TLSv1_2)

    def test_live_https_pin_good_and_bad(self):
        with tempfile.TemporaryDirectory() as folder:
            ca, cert, key = ensure_certificate(Path(folder) / 'tls', '192.168.1.20')
            pin = hashlib.sha256(x509.load_pem_x509_certificate(cert.read_bytes()).public_bytes(serialization.Encoding.DER)).hexdigest()

            class Handler(http.server.BaseHTTPRequestHandler):
                def do_GET(self):
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b'ok')
                def log_message(self, *args):
                    pass

            server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
            server.handle_error = lambda *args: None
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(str(cert), str(key))
            server.socket = context.wrap_socket(server.socket, server_side=True)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f'https://127.0.0.1:{server.server_port}/'
                with build_opener(ProxyHandler({}), pinned_handler(pinned_context(str(ca)), pin)).open(url, timeout=3) as response:
                    self.assertEqual(response.read(), b'ok')
                wrong = build_opener(ProxyHandler({}), pinned_handler(pinned_context(str(ca)), '0' * 64))
                with self.assertRaises(URLError) as error:
                    wrong.open(url, timeout=3)
                self.assertIsInstance(error.exception.reason, ssl.SSLCertVerificationError)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=3)

    def test_wss_pin_before_auth_header(self):
        from websockets.asyncio.client import connect
        from websockets.asyncio.server import serve
        with tempfile.TemporaryDirectory() as folder:
            ca, cert, key = ensure_certificate(Path(folder) / 'tls', '192.168.1.20')
            pin = hashlib.sha256(x509.load_pem_x509_certificate(cert.read_bytes()).public_bytes(serialization.Encoding.DER)).hexdigest()
            server_tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            server_tls.load_cert_chain(str(cert), str(key))
            seen = []

            def incoming(connection, request):
                seen.append(request.headers.get('Authorization'))

            async def handler(connection):
                await connection.send('ok')

            async def check():
                async with serve(handler, '127.0.0.1', 0, ssl=server_tls, process_request=incoming) as server:
                    uri = f'wss://127.0.0.1:{server.sockets[0].getsockname()[1]}/'
                    common = {'additional_headers': {'Authorization': 'Bearer test'},
                              'proxy': None, 'ssl': pinned_context(str(ca)), 'open_timeout': 2}
                    async with connect(uri, create_connection=pinned_websocket_connection(pin), **common) as ws:
                        self.assertEqual(await ws.recv(), 'ok')
                    with self.assertRaises(ssl.SSLCertVerificationError):
                        async with connect(uri, create_connection=pinned_websocket_connection('0' * 64), **common):
                            pass

            asyncio.run(check())
            self.assertEqual(seen, ['Bearer test'])


if __name__ == '__main__':
    unittest.main()
