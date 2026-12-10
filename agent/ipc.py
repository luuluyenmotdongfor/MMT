"""Bounded loopback IPC with a per-session token, separate from the server API."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
from collections import deque
import time
from agent.tray_gate import TrayGate

MAX_BODY = 4096


class Bridge:
    def __init__(self, gate=None):
        self.gate = gate or TrayGate()
        self._lock = threading.RLock()
        self._notice = {}
        self._web_notice = {}
        self._web_queue = deque(maxlen=16)
        self._shown = ''
        self._events = []
        self._actions = {}
        self._sample = None
        self._feedback = []
        self._remaining = None
        self.username = None

    def reset(self, session_id, username=None):
        with self._lock:
            self._notice = {}
            self._web_notice = {}
            self._web_queue.clear()
            self._events.clear()
            self._actions.clear()
            self._sample = None
            self._feedback = []
            self._remaining = None
            self._shown = ''
            self.username = username
            return self.gate.bind(session_id)

    def stop(self):
        with self._lock:
            self.gate.stop()
            self._notice = {}
            self._web_notice = {}
            self._web_queue.clear()
            self._sample = None
            self._shown = ''
            self.username = None
            self._events.clear()
            for signal, _ in self._actions.values():
                signal.set()
            self._actions.clear()

    def exchange(self, token, data):
        if not isinstance(data, dict) or not self.gate.authentic(token, data.get('session_id')):
            raise PermissionError('Wrong local token or session')
        if set(data) - {'session_id', 'visible', 'shown', 'pause', 'sample', 'foreground_pid', 'result', 'web_report', 'web_dismiss'} or type(data.get('visible')) is not bool:
            raise ValueError('Invalid IPC payload')
        with self._lock:
            if not self.gate.heartbeat(token, data['session_id'], data['visible']):
                self._sample = None
                self._shown = ''
                return {'notice': {}, 'actions': [], 'ready': False}
            self._shown = data.get('shown') if isinstance(data.get('shown'), str) else ''
            sample = data.get('sample')
            if isinstance(sample, dict) and set(sample) <= {'state', 'idle_seconds', 'uptime_seconds', 'awake_seconds', 'error'}:
                self._sample = (sample, time.monotonic(), data.get('foreground_pid'))
            if data.get('pause') == self._notice.get('id') and self._notice.get('id'):
                self._events.append({'event': 'pause', 'id': data['pause']})
            if data.get('web_report') == self._web_notice.get('id') and self._web_notice.get('id'):
                self._events.append({'event': 'web_report', 'subject': self._web_notice['subject']})
            current = self._web_notice.get('id')
            if current and current in (data.get('web_report'), data.get('web_dismiss')):
                self._web_notice = self._web_queue.popleft() if self._web_queue else {}
            result = data.get('result')
            if isinstance(result, dict) and set(result) == {'id', 'ok'} and isinstance(result['id'], str) and type(result['ok']) is bool:
                item = self._actions.get(result['id'])
                if item:
                    item[1]['ok'] = result['ok']
                    item[0].set()
            actions = [{'id': key, 'kind': 'lock'} for key, (signal, _) in self._actions.items() if not signal.is_set()]
            return {'notice': dict(self._notice), 'web_notice': dict(self._web_notice),
                    'remaining_seconds': self._remaining, 'feedback': list(self._feedback), 'actions': actions, 'ready': True}

    def sample(self):
        with self._lock:
            if not self.gate.ready() or not self._sample or time.monotonic() - self._sample[1] > 2:
                return None, None
            return self._sample[0], self._sample[2]

    def notice(self, payload):
        with self._lock:
            self._notice = dict(payload)

    def set_remaining(self, seconds):
        with self._lock:
            self._remaining = seconds

    def set_feedback(self, requests):
        with self._lock:
            self._feedback = [{'id': row['id'], 'status': row['status'], 'message': row.get('feedback','')[:300]}
                              for row in requests if row.get('status') in ('approved', 'rejected')][:20]

    def web_blocked(self, subject, reason, actor):
        import secrets
        from shared.events import domain_subject
        if not self.gate.ready():
            return
        subject = domain_subject(subject) if subject else 'trang nội bộ'
        with self._lock:
            if self._web_notice.get('subject') == subject and time.monotonic() - self._web_notice.get('at', 0) < 5:
                return
            if any(item['subject'] == subject for item in self._web_queue):
                return
            item = {'id': secrets.token_urlsafe(12), 'subject': subject,
                'reason': str(reason)[:180], 'actor': str(actor)[:80], 'at': time.monotonic()}
            if self._web_notice:
                if len(self._web_queue) < self._web_queue.maxlen:
                    self._web_queue.append(item)
            else:
                self._web_notice = item

    def shown(self, notice_id):
        with self._lock:
            return self.gate.ready() and self._notice.get('id') == notice_id and self._shown == notice_id

    def events(self):
        with self._lock:
            events, self._events = self._events, []
            return events

    def request_lock(self):
        import secrets
        if not self.gate.ready():
            raise OSError('Tray icon is absent')
        key = secrets.token_urlsafe(16)
        signal = threading.Event()
        value = {'ok': False}
        with self._lock:
            self._actions[key] = (signal, value)
        try:
            if not signal.wait(3) or not value['ok'] or not self.gate.ready():
                raise OSError('Tray did not acknowledge the lock')
        finally:
            with self._lock:
                self._actions.pop(key, None)


class IPCServer:
    def __init__(self, bridge, port=0):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                if self.path != '/v1/tray' or self.client_address[0] != '127.0.0.1':
                    self.send_error(404)
                    return
                try:
                    length = int(self.headers.get('Content-Length', '0'))
                    if length < 2 or length > MAX_BODY:
                        raise ValueError('Payload size')
                    payload = json.loads(self.rfile.read(length))
                    result = bridge.exchange(self.headers.get('X-OGK-Local-Token', ''), payload)
                    body = json.dumps(result, ensure_ascii=False).encode()
                except PermissionError:
                    self.send_error(403)
                    return
                except (ValueError, TypeError, UnicodeError):
                    self.send_error(400)
                    return
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
        self.port = self.server.server_port
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def start(self):
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
