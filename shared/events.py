"""NT2/F3: seven event fields; delivery metadata stays outside Event.

The bundled Public Suffix List is used offline (no third-party query/leak).
"""

from datetime import datetime, timezone
import ipaddress
import re
from typing import Literal
from uuid import UUID
import tldextract
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

KINDS = (
    "app_start",
    "app_stop",
    "domain_query",
    "blocked_app",
    "blocked_domain",
    "quota_warning",
    "locked",
    "unlock_request",
    "override_granted",
)
extract = tldextract.TLDExtract(
    suffix_list_urls=(), cache_dir=None, include_psl_private_domains=True
)


def app_name(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"[^\\/\x00-\x1f\x7f:<>  ]{1,124}\.(?:exe|com)", value, re.I
    ):
        raise ValueError("Subject must be an executable basename, never a path/title")
    return value.casefold()


def domain_subject(value):
    if any(x in value for x in ("/", "\\", ":", "@", "?", "#", " ")):
        raise ValueError("Subject must be a domain, never a URL")
    value = value.rstrip(".").lower().encode("idna").decode("ascii")
    if len(value) > 253 or not all(
        re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", x)
        for x in value.split(".")
    ):
        raise ValueError("Invalid domain")
    try:
        ipaddress.ip_address(value)
    except ValueError:
        pass
    else:
        raise ValueError("IP addresses are not domain subjects")
    if value.endswith((".example", ".test")):
        return ".".join(value.split(".")[-2:])
    parsed = extract(value)
    if not parsed.suffix or not parsed.domain:
        raise ValueError("Unknown public suffix or bare suffix")
    return parsed.top_domain_under_public_suffix


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    ts: datetime
    device_id: str = Field(min_length=1, max_length=64)
    child_id: str = Field(min_length=1, max_length=64)
    type: Literal[
        "app_start",
        "app_stop",
        "domain_query",
        "blocked_app",
        "blocked_domain",
        "quota_warning",
        "locked",
        "unlock_request",
        "override_granted",
    ]
    subject: str | None = Field(default=None, max_length=253)
    duration_sec: int = Field(ge=0, le=86400, strict=True)
    policy_id: str = Field(min_length=1, max_length=90)

    @field_validator("ts")
    @classmethod
    def aware(cls, value):
        if value.tzinfo is None:
            raise ValueError("Timestamp must have a timezone")
        return value.astimezone(timezone.utc)

    @model_validator(mode="after")
    def minimal_subject(self):
        if self.type in ("domain_query", "blocked_domain"):
            if not self.subject or self.duration_sec != 0:
                raise ValueError("Domain events need a domain and duration 0")
            self.subject = domain_subject(self.subject)
        elif self.type in ("app_start", "app_stop", "blocked_app"):
            self.subject = app_name(self.subject)
        elif self.subject is not None:
            # Control events carry no arbitrary descriptions in subject.
            raise ValueError("Control event subject must be null")
        return self


class Delivery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    idempotency_key: UUID
    event: Event


class EventBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[Delivery] = Field(min_length=1, max_length=200)
