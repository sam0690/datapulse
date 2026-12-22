import uuid
from datetime import datetime, time
from typing import Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, field_validator, model_validator


def _tz(v: str) -> str:
    try:
        ZoneInfo(v)
    except (ZoneInfoNotFoundError, ValueError, OSError) as e:
        raise ValueError("unknown IANA timezone") from e
    return v


class TemplateIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    start_time: time
    end_time: time  # earlier than start_time (or equal) means the shift ends the next day
    timezone: str = "Asia/Kathmandu"
    days_of_week: list[int] = Field(default=[1, 2, 3, 4, 5, 6, 7], min_length=1)
    team_id: uuid.UUID | None = None

    _check_tz = field_validator("timezone")(_tz)

    @field_validator("days_of_week")
    @classmethod
    def _days(cls, v: list[int]) -> list[int]:
        if any(d < 1 or d > 7 for d in v):
            raise ValueError("days_of_week are ISO weekdays 1 (Mon) to 7 (Sun)")
        return sorted(set(v))


class TemplatePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    start_time: time | None = None
    end_time: time | None = None
    timezone: str | None = None
    days_of_week: list[int] | None = Field(default=None, min_length=1)
    is_active: bool | None = None

    @field_validator("timezone")
    @classmethod
    def _tz2(cls, v: str | None) -> str | None:
        return None if v is None else _tz(v)


class TemplateOut(BaseModel):
    id: uuid.UUID
    team_id: uuid.UUID | None
    name: str
    start_time: time
    end_time: time
    timezone: str
    days_of_week: list[int]
    is_active: bool


class UserBrief(BaseModel):
    id: uuid.UUID
    full_name: str


class AssigneeOut(BaseModel):
    user: UserBrief
    is_primary: bool


class ShiftOut(BaseModel):
    id: uuid.UUID
    template_id: uuid.UUID
    name: str
    starts_at: datetime
    ends_at: datetime
    timezone: str
    assignees: list[AssigneeOut]
    primary: UserBrief | None


class AssignmentsIn(BaseModel):
    user_ids: list[uuid.UUID] = Field(default=[], max_length=30)
    primary_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _primary_is_member(self) -> Self:
        if self.primary_id and self.primary_id not in self.user_ids:
            raise ValueError("primary_id must be one of user_ids")
        return self
