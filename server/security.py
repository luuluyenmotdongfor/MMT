"""Password hashing, opaque sessions and in-process login rate limiting."""
from collections import defaultdict, deque
import hashlib
import hmac
import secrets
import threading
import time
from fastapi import HTTPException, Request


def hash_password(password):
    salt = secrets.token_hex(16)
    result = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000)
    return f"{salt}:{result.hex()}"


def verify_password(password, stored):
    salt, expected = stored.split(":")
    actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000)
    return hmac.compare_digest(actual.hex(), expected)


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
            queue = self.attempts[key]
            while queue and queue[0] < now - 60:
                queue.popleft()
            if len(queue) >= maximum:
                raise HTTPException(429, "Thử quá nhiều lần. Hãy chờ một phút.")
            queue.append(now)
