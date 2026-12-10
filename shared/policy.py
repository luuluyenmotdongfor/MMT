"""LO1/LO4: canonical HMAC policy, identity binding and rollback rejection."""

import base64
import hashlib
import hmac
import json
import time

OFFLINE_SECONDS = 72 * 3600


def canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode()


def erasure_proof(key, device_id, generation):
    message = canonical(['ogk-erasure-v1', device_id, generation])
    return hmac.new(base64.urlsafe_b64decode(key), message, hashlib.sha256).hexdigest()


def sign_policy(policy, key):
    result = {k: v for k, v in policy.items() if k != "hmac"}
    result["hmac"] = hmac.new(
        base64.urlsafe_b64decode(key), canonical(result), hashlib.sha256
    ).hexdigest()
    return result


def verify_policy(
    policy, key, device_id, minimum_version=0, now=None, minimum_expiry=0
):
    if not isinstance(policy, dict) or not isinstance(policy.get("hmac"), str):
        raise ValueError("Policy signature missing")
    expected = sign_policy(policy, key)["hmac"]
    if not hmac.compare_digest(policy["hmac"], expected):
        raise ValueError("Policy signature invalid")
    version = policy.get("policy_version")
    if type(version) is not int or version < minimum_version or version < 1:
        raise ValueError("Policy version rollback")
    if (
        policy.get("id") != device_id
        or policy.get("policy_id") != f"{device_id}:{version}"
    ):
        raise ValueError("Policy belongs to another device")
    now = time.time() if now is None else now
    expires = policy.get("expires_at")
    if type(expires) not in (int, float) or expires <= now or expires < minimum_expiry:
        raise ValueError("Policy expired or expiry replayed")
    if expires > now + OFFLINE_SECONDS + 300:
        raise ValueError("Policy lifetime exceeds offline limit")
    return policy
