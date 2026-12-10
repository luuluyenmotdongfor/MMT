"""Small, shared family rules. Presets are coursework examples, not age advice."""
from datetime import datetime, time as day_time, timedelta
from typing import Annotated, Literal

from pydantic import Field, model_validator
from shared.common import VIETNAM, today
from shared.rules import RuleModel

Category = Literal["study", "browser", "entertainment", "game", "other"]
PRESETS = {
    "6-8": {"daily_minutes": 75, "group_limits": {"game": 0, "entertainment": 15}},
    "9-11": {"daily_minutes": 120, "group_limits": {"game": 60, "entertainment": 60}},
    "12-14": {"daily_minutes": 180, "group_limits": {"game": 90, "entertainment": 90}},
}


class FamilyPolicy(RuleModel):
    child_name: str = Field(default="", max_length=60)
    age_band: Literal["custom", "6", "7-11", "12-17", "6-8", "9-11", "12-14"] = "custom"
    group_limits: dict[Category, Annotated[int, Field(ge=0, le=1440, strict=True)]] = Field(default_factory=dict)


class Preset(RuleModel):
    age_band: Literal["6-8", "9-11", "12-14"]


class RequestDetails(RuleModel):
    kind: Literal["time", "app", "web"] = "time"
    app_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    minutes: int = Field(ge=1, le=120, strict=True)
    reason: str = Field(min_length=3, max_length=300)

    @model_validator(mode="after")
    def app_required(self):
        if (self.kind == "app") != (self.app_id is not None):
            raise ValueError("Yêu cầu mở ứng dụng phải có mã ứng dụng; xin giờ chung không kèm mã.")
        return self


def day_end_timestamp():
    tomorrow = datetime.now(VIETNAM).date() + timedelta(days=1)
    return datetime.combine(tomorrow, day_time(), VIETNAM).timestamp()


def quota_suspended(policy, day=None):
    return policy.get("exceptions", {}).get("suspend_day") == (day or today())


def break_until(policy, now, day=None):
    value = policy.get("exceptions", {}).get("break_until", 0)
    return value if policy.get("day") == (day or today()) and value > now else 0


def app_granted(policy, app_id, now, day=None):
    return any(g["app_id"] == app_id and g["day"] == (day or today()) and g["until"] > now
               for g in policy.get("app_grants", []))
