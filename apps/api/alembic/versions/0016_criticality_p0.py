"""criticality P0: the data team ranks pipelines from P0 (urgent)

Revision ID: 0016
Revises: 0015
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TYPE criticality ADD VALUE IF NOT EXISTS 'P0' BEFORE 'P1'")


def downgrade() -> None:
    # Postgres cannot drop an enum value: rebuild the type, P0 falls back to P1
    op.execute("ALTER TYPE criticality RENAME TO criticality_old")
    op.execute("CREATE TYPE criticality AS ENUM ('P1','P2','P3','P4')")
    op.execute("ALTER TABLE pipelines ALTER COLUMN criticality DROP DEFAULT")
    op.execute(
        "ALTER TABLE pipelines ALTER COLUMN criticality TYPE criticality USING "
        "(CASE criticality::text WHEN 'P0' THEN 'P1' ELSE criticality::text END)::criticality"
    )
    op.execute("ALTER TABLE pipelines ALTER COLUMN criticality SET DEFAULT 'P3'")
    op.execute("DROP TYPE criticality_old")
