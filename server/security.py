"""LO4: scrypt passwords, bounded IP attempts and origin validation."""

from collections import defaultdict, deque
import hashlib
import hmac
import secrets
import threading
import time
from fastapi import HTTPException, Request

SCRYPT_N, SCRYPT_R, SCRYPT_P = 131072, 8, 1


def hash_password(password):
    if len(password) < 10:
        raise ValueError("Password must contain at least 10 characters")
    salt = secrets.token_hex(16)
    result = hashlib.scrypt(
        password.encode(),
        salt=bytes.fromhex(salt),
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        maxmem=256 * 1024 * 1024,
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt}${result.hex()}"


def verify_password(password, stored):
    try:
        if stored.startswith("scrypt$"):
            _, n, r, p, salt, expected = stored.split("$")
            if (int(n), int(r), int(p)) != (SCRYPT_N, SCRYPT_R, SCRYPT_P):
                return False
            actual = hashlib.scrypt(
                password.encode(),
                salt=bytes.fromhex(salt),
                n=int(n),
                r=int(r),
                p=int(p),
                maxmem=256 * 1024 * 1024,
            )
        else:
            salt, expected = stored.split(":")
            actual = hashlib.pbkdf2_hmac(
                "sha256", password.encode(), bytes.fromhex(salt), 600_000
            )
        return hmac.compare_digest(actual.hex(), expected)
    except (ValueError, TypeError):
        return False


def same_origin(request: Request):
    origin = request.headers.get("origin")
    if origin and origin != str(request.base_url).rstrip("/"):
        raise HTTPException(403, "Yêu cầu phải đến từ chính trang này.")


class RateLimit:
    def __init__(self):
        self.attempts = defaultdict(deque)
        self.lock = threading.Lock()

    def check(self, key, maximum=10):
        now = time.monotonic()
        with self.lock:
            if len(self.attempts) > 10000:
                self.attempts = {
                    k: v for k, v in self.attempts.items() if v and v[-1] > now - 60
                }
                self.attempts = defaultdict(deque, self.attempts)
            q = self.attempts[key]
            while q and q[0] < now - 60:
                q.popleft()
            if len(q) >= maximum:
                raise HTTPException(429, "Thử quá nhiều lần. Hãy chờ một phút.")
            q.append(now)
