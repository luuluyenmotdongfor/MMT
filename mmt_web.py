"""Validated DNS rules; domain suffix matching never matches lookalike suffixes."""
import ipaddress
import re
from typing import Literal
from pydantic import Field, field_validator, model_validator
from mmt_rules import RuleModel, Schedule, allowed_now

CATEGORY_NAMES = {"adult": "Nội dung người lớn", "gambling": "Cờ bạc", "violence": "Bạo lực",
                  "social": "Mạng xã hội", "education": "Giáo dục"}


def domain_name(value):
    value = value.strip().lower().rstrip(".")
    if not value or any(x in value for x in ("/", ":", "*", "@", "\\")):
        raise ValueError("Nhập tên miền, không nhập URL, IP hoặc ký tự *.")
    try:
        ipaddress.ip_address(value)
    except ValueError:
        pass
    else:
        raise ValueError("Cần tên miền, không phải IP.")
    try:
        value = value.encode("idna").decode("ascii")
    except UnicodeError as error:
        raise ValueError("Tên miền không hợp lệ.") from error
    if len(value) > 253 or "." not in value or not all(
            re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in value.split(".")):
        raise ValueError("Tên miền không hợp lệ.")
    return value


class CategoryRule(RuleModel):
    category: Literal["adult", "gambling", "violence", "social", "education"]
    action: Literal["allow", "block", "schedule"] = "block"
    domains: list[str] = Field(default_factory=list, max_length=500)

    @field_validator("domains")
    @classmethod
    def domains_valid(cls, value):
        return sorted(set(domain_name(item) for item in value))


class WebPolicy(RuleModel):
    enabled: bool = Field(default=False, strict=True)
    default_action: Literal["allow", "block"] = "allow"
    allow_domains: list[str] = Field(default_factory=list, max_length=500)
    block_domains: list[str] = Field(default_factory=list, max_length=500)
    categories: list[CategoryRule] = Field(default_factory=list, max_length=5)
    limited_schedule: Schedule = Field(default_factory=Schedule)
    safe_search: bool = Field(default=False, strict=True)
    youtube_restricted: bool = Field(default=False, strict=True)

    @field_validator("allow_domains", "block_domains")
    @classmethod
    def domains_valid(cls, value):
        return sorted(set(domain_name(item) for item in value))

    @model_validator(mode="after")
    def unique_categories(self):
        if len({row.category for row in self.categories}) != len(self.categories):
            raise ValueError("Mỗi danh mục chỉ xuất hiện một lần.")
        if any(row.action == "schedule" for row in self.categories) and not self.limited_schedule.enabled:
            raise ValueError("Danh mục hạn chế cần một lịch được bật và có khung giờ.")
        return self


def matches(name, domains):
    return any(name == item or name.endswith("."+item) for item in domains)


def decision(name, policy, at=None):
    if not policy.get("enabled"):
        return "allow", "disabled"
    name = name.lower().rstrip(".")
    if matches(name, policy.get("allow_domains", [])):
        return "allow", "allowlist"
    if matches(name, policy.get("block_domains", [])):
        return "block", "blocklist"
    matched = [row for row in policy.get("categories", []) if matches(name, row["domains"])]
    if any(row["action"] == "block" for row in matched):
        return "block", "category"
    if any(row["action"] == "schedule" for row in matched):
        return ("allow" if allowed_now(policy.get("limited_schedule"), at) else "block"), "schedule"
    if matched:
        return "allow", "category"
    return policy.get("default_action", "allow"), "default"


def safe_target(name, policy):
    if not policy.get("enabled"):
        return None
    name = name.lower().rstrip(".")
    if policy.get("safe_search") and name in ("www.google.com", "www.google.com.vn"):
        return "forcesafesearch.google.com"
    if policy.get("youtube_restricted") and name in ("www.youtube.com", "m.youtube.com",
            "youtubei.googleapis.com", "youtube.googleapis.com", "www.youtube-nocookie.com"):
        return "restrict.youtube.com"
    return None
