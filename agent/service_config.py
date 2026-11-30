"""Nonsecret service endpoint; config inherits protected ProgramData DACL."""
import json
from pathlib import Path
from agent.local_store import agent_db_path, prepare_store, protect_path
from agent.tls import require_pin


def config_path():
    return agent_db_path('windows').parent / 'service.json'


def save_config(url, ca=None, pin=None):
    if not (url.startswith('http://127.0.0.1:') or url.startswith('https://')):
        raise ValueError('Only loopback HTTP or HTTPS is permitted')
    if url.startswith('https://'):
        if not ca or not Path(ca).is_file():
            raise ValueError('HTTPS requires a CA file')
        require_pin(url, pin)
    path = config_path()
    prepare_store(agent_db_path('windows'))
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps({'server_url': url, 'ca': str(ca or ''), 'pin': str(pin or '')}))
    protect_path(temp)
    temp.replace(path)
    protect_path(path)
    return path


def load_config():
    path = config_path()
    if not path.exists():
        return {'MMT_SERVER_URL': 'http://127.0.0.1:8000'}
    data = json.loads(path.read_text())
    url = data['server_url']
    require_pin(url, data.get('pin'))
    if url.startswith('https://') and not Path(data['ca']).is_file():
        raise ValueError('Configured CA missing')
    return {'MMT_SERVER_URL': url, 'MMT_SERVER_CA': data.get('ca', ''),
            'MMT_SERVER_CERT_SHA256': data.get('pin', '')}
