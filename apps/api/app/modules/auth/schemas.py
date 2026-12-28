import uuid

from pydantic import BaseModel, Field


class LoginIn(BaseModel):
    # str, not EmailStr: login only looks the address up. Strict syntax checks would lock out
    # accounts created by the CLI (e.g. admin@datapulse.local) and add nothing to security.
    # Holds a roster username too; the name stays "email" so existing API callers keep working.
    email: str = Field(min_length=1, max_length=320)
    password: str = Field(min_length=1, max_length=1024)


class PasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=12, max_length=1024)


class MeOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    timezone: str
    roles: list[str]
    must_change_password: bool
