import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, Field, StringConstraints

RoleName = Literal["viewer", "monitor", "engineer", "lead", "admin"]
# No @: that is how login tells a username from an email. Empty means no username.
Username = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=150, pattern=r"^[^@]*$")
]


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    username: str | None
    full_name: str
    timezone: str
    is_active: bool
    roles: list[str]


class InviteIn(BaseModel):
    email: EmailStr
    username: Username | None = None
    full_name: str = Field(min_length=1, max_length=200)
    roles: list[RoleName] = ["viewer"]


class InviteOut(UserOut):
    temporary_password: str  # shown once; email delivery arrives with notifications


class UserPatch(BaseModel):
    username: Username | None = None  # "" removes it
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    timezone: str | None = None
    is_active: bool | None = None


class RolesIn(BaseModel):
    roles: list[RoleName]
