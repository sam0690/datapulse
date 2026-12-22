"""Usage: uv run python -m app.cli create-admin EMAIL "Full Name" PASSWORD"""

import asyncio
import sys
import uuid

from sqlalchemy import select

from app.core.db import SessionLocal, engine
from app.core.security import hash_password
from app.modules.users.models import Role, User, UserRole


async def create_admin(email: str, name: str, password: str) -> None:
    async with SessionLocal() as s, s.begin():
        if await s.scalar(select(User).where(User.email == email)):
            print(f"exists: {email}")
            return
        user = User(
            id=uuid.uuid4(), email=email, full_name=name, password_hash=hash_password(password)
        )
        role_id = await s.scalar(select(Role.id).where(Role.name == "admin"))
        s.add(user)
        await s.flush()
        s.add(UserRole(user_id=user.id, role_id=role_id))
        print(f"created admin: {email}")
    await engine.dispose()


if __name__ == "__main__":
    if len(sys.argv) != 5 or sys.argv[1] != "create-admin":
        sys.exit(__doc__)
    asyncio.run(create_admin(*sys.argv[2:]))
