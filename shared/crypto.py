"""LO4: authenticated encryption; keys never come from source code."""

import base64
import ctypes
import json
import os
import sys
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def b64(raw):
    return base64.urlsafe_b64encode(raw).decode()


def key_from_env(name="OGK_MASTER_KEY"):
    try:
        key = base64.b64decode(os.environ[name], altchars=b"-_", validate=True)
        if len(key) != 32:
            raise ValueError()
        return key
    except (KeyError, ValueError) as exc:
        raise RuntimeError(
            f"{name} must contain a base64-encoded random 32-byte key"
        ) from exc


def encrypt(value, aad, key=None):
    nonce = os.urandom(12)
    blob = AESGCM(key if key is not None else key_from_env()).encrypt(
        nonce, value.encode(), aad.encode()
    )
    return "aes1:" + b64(nonce + blob)


def decrypt(value, aad, key=None):
    if not value.startswith("aes1:"):
        raise ValueError("Expected encrypted value")
    try:
        raw = base64.urlsafe_b64decode(value[5:])
        return (
            AESGCM(key if key is not None else key_from_env())
            .decrypt(raw[:12], raw[12:], aad.encode())
            .decode()
        )
    except Exception as exc:
        raise ValueError("Encrypted value failed authentication") from exc


def seal_json(value, aad):
    return encrypt(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
        aad,
    )


def open_json(value, aad):
    return json.loads(decrypt(value, aad))


def dpapi(raw, protect=True):
    """User-bound DPAPI. Service-owned secrets will use the service's identity."""
    if sys.platform != "win32":
        raise RuntimeError("DPAPI requires Windows")
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]

    source = ctypes.create_string_buffer(raw)
    inp = Blob(len(raw), ctypes.cast(source, ctypes.POINTER(ctypes.c_ubyte)))
    out = Blob()
    crypt, kernel = (
        ctypes.WinDLL("crypt32", use_last_error=True),
        ctypes.WinDLL("kernel32", use_last_error=True),
    )
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    if protect:
        fn = crypt.CryptProtectData
        fn.argtypes = [
            ctypes.POINTER(Blob),
            wintypes.LPCWSTR,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(Blob),
        ]
        args = [ctypes.byref(inp), "OGK secret", None, None, None, 1, ctypes.byref(out)]
    else:
        fn = crypt.CryptUnprotectData
        fn.argtypes = [
            ctypes.POINTER(Blob),
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(Blob),
        ]
        args = [ctypes.byref(inp), None, None, None, None, 1, ctypes.byref(out)]
    fn.restype = wintypes.BOOL
    if not fn(*args):
        raise OSError("DPAPI failed")
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        kernel.LocalFree(out.data)


def local_seal(value, aad):
    if sys.platform == "win32":
        # AES-GCM protects the record; DPAPI wraps its random data key for the
        # current Windows identity. No plaintext key file or embedded secret.
        key = os.urandom(32)
        envelope = {"key": b64(dpapi(key)), "value": encrypt(value, aad, key)}
        return "dpapi2:" + b64(json.dumps(envelope, separators=(",", ":")).encode())
    return encrypt(value, aad, key_from_env("OGK_AGENT_KEY"))


def local_open(value, aad):
    if value.startswith("dpapi2:"):
        envelope = json.loads(base64.urlsafe_b64decode(value[7:]))
        key = dpapi(base64.urlsafe_b64decode(envelope["key"]), protect=False)
        return decrypt(envelope["value"], aad, key)
    if value.startswith("dpapi1:"):
        raw = dpapi(base64.urlsafe_b64decode(value[7:]), protect=False).decode()
        prefix = aad + "\0"
        if not raw.startswith(prefix):
            raise ValueError("Wrong local secret context")
        return raw[len(prefix) :]
    return decrypt(value, aad, key_from_env("OGK_AGENT_KEY"))
