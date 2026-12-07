"""Service cache under protected ProgramData; test overrides are explicit."""
import os
from pathlib import Path
import sys


def agent_db_path(mode='windows', environ=None):
    env = os.environ if environ is None else environ
    if env.get('MMT_AGENT_DB'):
        return Path(env['MMT_AGENT_DB'])
    filename = 'agent-windows.sqlite3' if mode == 'windows' else 'agent.sqlite3'
    if sys.platform == 'win32':
        return Path(env.get('ProgramData', r'C:\ProgramData')) / 'OGK-Agent' / filename
    from shared.common import ROOT
    return ROOT / 'data' / filename


def protect_path(path):
    if sys.platform != 'win32':
        return False
    import win32con
    import win32security
    acl = win32security.ACL()
    inherit = (win32con.OBJECT_INHERIT_ACE | win32con.CONTAINER_INHERIT_ACE) if Path(path).is_dir() else 0
    for sid_type in (win32security.WinLocalSystemSid, win32security.WinBuiltinAdministratorsSid):
        sid = win32security.CreateWellKnownSid(sid_type, None)
        acl.AddAccessAllowedAceEx(win32security.ACL_REVISION_DS, inherit, win32con.GENERIC_ALL, sid)
    win32security.SetNamedSecurityInfo(str(path), win32security.SE_FILE_OBJECT,
        win32security.DACL_SECURITY_INFORMATION | win32security.PROTECTED_DACL_SECURITY_INFORMATION,
        None, None, acl, None)
    return True


def prepare_store(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == 'win32':
        protect_path(path.parent)
        for suffix in ('', '-wal', '-shm'):
            candidate = Path(str(path) + suffix)
            if candidate.exists():
                protect_path(candidate)
    return path
