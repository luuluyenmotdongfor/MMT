"""Service-owned policy/cache; interactive tray supplies only session observations."""
import psutil
from agent.activity import ActivitySample
from agent.windows_apps import WindowsApplications


class RemoteActivity:
    def __init__(self, bridge):
        self.bridge = bridge

    def sample(self):
        data, _ = self.bridge.sample()
        if not data:
            return ActivitySample('disconnected', error='Tray không hiện; tạm dừng đo và áp luật.')
        try:
            state = data['state']
            if state not in ('active', 'idle', 'locked', 'disconnected', 'sensor_error', 'resuming'):
                raise ValueError('state')
            numeric = {k: float(data[k]) if data.get(k) is not None else None
                       for k in ('idle_seconds', 'uptime_seconds', 'awake_seconds')}
            return ActivitySample(state, **numeric, error=str(data.get('error', ''))[:180])
        except (KeyError, TypeError, ValueError):
            return ActivitySample('sensor_error', error='Mẫu đo từ tray không hợp lệ.')


class RemoteNotice:
    def __init__(self, bridge):
        self.bridge = bridge

    @property
    def ready(self):
        return self.bridge.gate.ready()

    @property
    def error(self):
        return '' if self.ready else 'Tray không hiện; mọi tác vụ đã dừng.'

    def acknowledged(self, notice_id):
        return self.bridge.shown(notice_id)

    def send(self, payload):
        self.bridge.notice(payload if self.ready else {})

    def poll_events(self):
        return self.bridge.events()

    def close(self):
        self.bridge.notice({})


class RemoteApplications(WindowsApplications):
    def __init__(self, bridge):
        super().__init__()
        self.bridge = bridge

    def foreground(self):
        if not self.bridge.gate.ready():
            return None
        _, pid = self.bridge.sample()
        if type(pid) is not int or pid < 1:
            return None
        try:
            self.session = self.bridge.gate.session_id
            self.username = self.bridge.username
            if not self.username:
                return None
            record = self.record(psutil.Process(pid))  # Recheck owner, session, exe hash in service.
            if record:
                self.observed[pid, record['born']] = record
            return record
        except (psutil.Error, OSError):
            return None
