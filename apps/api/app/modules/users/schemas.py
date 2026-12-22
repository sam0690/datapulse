import uuid
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

RoleName = Literal["viewer", "monitor", "engineer", "lead", "admin"]


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    timezone: str
    is_active: bool
    roles: list[str]


class InviteIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=200)
    roles: list[RoleName] = ["viewer"]


class InviteOut(UserOut):
    temporary_password: str  # shown once; email delivery arrives with notifications


class UserPatch(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    timezone: str | None = None
    is_active: bool | None = None


class RolesIn(BaseModel):
    roles: list[RoleName]
