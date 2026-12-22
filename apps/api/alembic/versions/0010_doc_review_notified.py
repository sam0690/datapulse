"""pipeline_docs.review_notified_at: one overdue-review notice per review cycle

Revision ID: 0010
Revises: 0009
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE pipeline_docs ADD COLUMN review_notified_at timestamptz")


def downgrade() -> None:
    op.execute("ALTER TABLE pipeline_docs DROP COLUMN review_notified_at")
