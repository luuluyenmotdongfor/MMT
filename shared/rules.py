"""Shared weekly rules. Monday=0; ranges include start, exclude end; Vietnam time."""
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from shared.common import VIETNAM


class RuleModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Window(RuleModel):
    days: list[Annotated[int, Field(ge=0, le=6, strict=True)]] = Field(min_length=1, max_length=7)
    start: int = Field(ge=0, le=1439, strict=True)
    end: int = Field(ge=0, le=1440, strict=True)

    @model_validator(mode="after")
    def valid_window(self):
        if any(type(day) is not int or not 0 <= day <= 6 for day in self.days) or len(set(self.days)) != len(self.days):
            raise ValueError("Ngày phải là các số khác nhau từ 0 (thứ Hai) đến 6 (Chủ nhật).")
        if self.start == self.end:
            raise ValueError("Giờ bắt đầu phải khác giờ kết thúc; dùng 0–1440 cho cả ngày.")
        return self


class Schedule(RuleModel):
    enabled: bool = Field(default=False, strict=True)
    windows: list[Window] = Field(default_factory=list, max_length=14)
    matrix: list[str] | None = None  # Monday..Sunday; each string has 48 half-hour cells.

    @model_validator(mode="after")
    def nonempty_enabled(self):
        if self.matrix is not None and (len(self.matrix) != 7 or any(len(row) != 48 or set(row) - {'0', '1'} for row in self.matrix)):
            raise ValueError('Lịch phải có 7 hàng × 48 ô, chỉ dùng 0/1.')
        if self.enabled and not self.windows and not (self.matrix and any('1' in row for row in self.matrix)):
            raise ValueError("Cần ít nhất một khung giờ được phép khi bật lịch.")
        return self


class AppRule(RuleModel):
    label: str = Field(min_length=1, max_length=80)
    process_name: str | None = Field(default=None, pattern=r'^[A-Za-z0-9_.-]{1,80}\.exe$')
    category: Literal["study", "browser", "entertainment", "game", "other"] = "other"
    enabled: bool = Field(default=False, strict=True)
    blocked: bool = Field(default=False, strict=True)
    daily_minutes: int | None = Field(default=None, ge=1, le=1440, strict=True)
    schedule: Schedule = Field(default_factory=Schedule)


def allowed_now(schedule, at=None):
    if not schedule or not schedule.get("enabled", False):
        return True
    at = datetime.now(VIETNAM) if at is None else at.astimezone(VIETNAM)
    day, minute = at.weekday(), at.hour*60+at.minute
    if schedule.get('matrix') is not None:
        return schedule['matrix'][day][minute // 30] == '1'
    for window in schedule.get("windows", []):
        start, end, days = window["start"], window["end"], window["days"]
        if start < end and day in days and start <= minute < end:
            return True
        if start > end and ((day in days and minute >= start) or ((day-1) % 7 in days and minute < end)):
            return True
    return False


def app_restriction(rule, used_seconds, at=None):
    if not rule or not rule.get("enabled", False):
        return None
    if rule.get("blocked", False):
        return "Ứng dụng đang bị phụ huynh chặn."
    if not allowed_now(rule.get("schedule"), at):
        return "Ngoài khung giờ được phép của ứng dụng."
    minutes = rule.get("daily_minutes")
    if minutes is not None and used_seconds >= minutes*60:
        return "Đã hết hạn mức hôm nay của ứng dụng."
    return None
