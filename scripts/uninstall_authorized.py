"""Visible, elevated Windows uninstall with parent password and server revocation."""
import ctypes
import getpass
import json
import shutil
import subprocess
import sys
import time
from urllib.request import Request, urlopen


def call(path, payload=None, csrf=None):
    body=json.dumps(payload).encode() if payload is not None else None
    request=Request('http://127.0.0.1:8765'+path,body,
                    {'Content-Type':'application/json','X-CSRF-Token':csrf or ''},
                    method='POST' if body is not None else 'GET')
    with urlopen(request,timeout=5) as response:
        return json.load(response)


def main():
    if sys.platform != 'win32' or not ctypes.windll.shell32.IsUserAnAdmin():
        raise SystemExit('Mở PowerShell bằng quyền Administrator trên máy của trẻ.')
    if not call('/api/uninstall/status')['authorized']:
        csrf=call('/api/state')['csrf']
        password=getpass.getpass('Mật khẩu phụ huynh (không hiển thị): ')
        try:
            call('/api/uninstall/authorize',{'password':password},csrf)
        finally:
            password=''
    if not call('/api/uninstall/status')['authorized']:
        raise SystemExit('Chưa được phụ huynh xác thực.')
    from agent.install_store import installed_root
    from agent.local_store import agent_db_path
    service_python=installed_root()/'.venv/Scripts/python.exe'
    subprocess.run(['sc.exe','stop','OGKAgent'],check=False)
    for _ in range(30):
        state=subprocess.run(['sc.exe','query','OGKAgent'],capture_output=True,text=True)
        if 'STOPPED' in state.stdout:
            break
        time.sleep(1)
    else:
        raise SystemExit('Dịch vụ chưa dừng; chưa xóa dữ liệu cục bộ.')
    subprocess.run([str(service_python),'-m','agent.service','remove'],check=True)
    shutil.rmtree(agent_db_path('windows').parent)
    print('Đã gỡ dịch vụ, thu hồi token và xóa cache local.')


if __name__ == '__main__':
    main()
