"""Install/uninstall OGK LocalSystem Service from an elevated PowerShell."""
import argparse
import ctypes
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
NAME = 'OGKAgent'


def stage_install():
    from agent.install_store import installed_root, protect_install
    target = installed_root()
    if ROOT.resolve() == target.resolve():
        return target
    if not (ROOT / '.venv/Scripts/python.exe').is_file():
        raise RuntimeError('Run setup.cmd first to create .venv')
    base = Path(sys.base_prefix).resolve()
    users = Path(os.environ.get('USERPROFILE', '')).resolve()
    if users and base.is_relative_to(users):
        raise RuntimeError('Install Python for all users under Program Files before installing LocalSystem service')
    target.mkdir(parents=True, exist_ok=True)
    protect_install(target)
    for name in ('agent', 'server', 'dashboard', 'scripts', 'shared'):
        shutil.copytree(ROOT / name, target / name, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc', '*.db', '.git'))
    for name in ('requirements.txt', 'requirements-lock.txt'):
        shutil.copy2(ROOT / name, target / name)
    shutil.copytree(ROOT / '.venv', target / '.venv', dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    for path in target.rglob('*'):
        protect_install(path)
    return target


def command(*args, installed_cwd=None):
    subprocess.run(args, check=True, cwd=installed_cwd or ROOT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('install', 'uninstall', 'start', 'stop', 'configure'))
    parser.add_argument('--server-url', default='http://127.0.0.1:8000')
    parser.add_argument('--ca')
    parser.add_argument('--pin')
    args = parser.parse_args()
    if sys.platform != 'win32':
        raise SystemExit('Windows 10/11 required')
    if not ctypes.windll.shell32.IsUserAnAdmin():
        raise SystemExit('Run PowerShell as Administrator')
    from agent.local_store import agent_db_path, prepare_store
    prepare_store(agent_db_path('windows'))
    if args.action in ('install', 'configure'):
        from agent.service_config import save_config
        save_config(args.server_url, args.ca, args.pin)
    if args.action == 'configure':
        import win32service
        import win32serviceutil
        status = win32serviceutil.QueryServiceStatus(NAME)[1]
        if status != win32service.SERVICE_STOPPED:
            if status != win32service.SERVICE_STOP_PENDING:
                win32serviceutil.StopService(NAME)
            win32serviceutil.WaitForServiceStatus(NAME, win32service.SERVICE_STOPPED, 30)
        command('sc.exe', 'start', NAME)
    elif args.action == 'install':
        target = stage_install()
        command(str(target / '.venv/Scripts/python.exe'), '-m', 'agent.service', '--startup', 'auto', 'install', installed_cwd=target)
        command('sc.exe', 'config', NAME, 'obj=', 'LocalSystem')
        command('sc.exe', 'failure', NAME, 'reset=', '86400', 'actions=', 'restart/5000/restart/15000/restart/30000')
        command('sc.exe', 'failureflag', NAME, '1')
        command('sc.exe', 'start', NAME)
    elif args.action == 'uninstall':
        from scripts.uninstall_authorized import main as lawful_uninstall
        lawful_uninstall()
    else:
        command('sc.exe', args.action, NAME)


if __name__ == '__main__':
    main()
