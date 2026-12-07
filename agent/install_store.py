"""Protect LocalSystem source code: child accounts receive read/execute only."""
from pathlib import Path
import sys


def installed_root(environ=None):
    import os
    env = environ if environ is not None else os.environ
    return Path(env.get('ProgramFiles', r'C:\Program Files')) / 'OGK-Agent'


def protect_install(path):
    if sys.platform != 'win32':
        return False
    import win32con
    import win32security
    acl = win32security.ACL()
    inherit = (win32con.OBJECT_INHERIT_ACE | win32con.CONTAINER_INHERIT_ACE) if Path(path).is_dir() else 0
    for sid_type, rights in (
        (win32security.WinLocalSystemSid, win32con.GENERIC_ALL),
        (win32security.WinBuiltinAdministratorsSid, win32con.GENERIC_ALL),
        (win32security.WinAuthenticatedUserSid, win32con.GENERIC_READ | win32con.GENERIC_EXECUTE),
    ):
        sid = win32security.CreateWellKnownSid(sid_type, None)
        acl.AddAccessAllowedAceEx(win32security.ACL_REVISION_DS, inherit, rights, sid)
    win32security.SetNamedSecurityInfo(str(path), win32security.SE_FILE_OBJECT,
        win32security.DACL_SECURITY_INFORMATION | win32security.PROTECTED_DACL_SECURITY_INFORMATION,
        None, None, acl, None)
    return True
