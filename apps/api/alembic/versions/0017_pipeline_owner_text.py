"""pipelines: owner as free text (owners often have no account here), expected duration, SLA

Revision ID: 0017
Revises: 0016
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE pipelines ADD COLUMN owner text, ADD COLUMN expected_duration text, "
        "ADD COLUMN sla text"
    )
    op.execute(
        "UPDATE pipelines p SET owner = u.full_name FROM users u WHERE u.id = p.owner_user_id"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE pipelines DROP COLUMN owner, DROP COLUMN expected_duration, DROP COLUMN sla"
    )
