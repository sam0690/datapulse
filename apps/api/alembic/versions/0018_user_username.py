"""users.username: the person's roster app username, for signing in with roster credentials

Revision ID: 0018
Revises: 0017
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE users ADD COLUMN username citext UNIQUE")


def downgrade() -> None:
    op.execute("ALTER TABLE users DROP COLUMN username")
