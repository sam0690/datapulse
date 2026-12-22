"""btree indexes for the global incident list: newest / oldest / by severity

Found by the 1M-incident load test: with only a BRIN index on failed_at, 'newest first' without a pipeline filter
scanned the whole table (1.2 s). A btree on (failed_at, id) also serves 'oldest' (scanned backwards) and the
keyset cursor; the severity sort gets its own.

Revision ID: 0014
Revises: 0013
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX ix_inc_failed_id ON incidents (failed_at DESC, id DESC) WHERE deleted_at IS NULL"
    )
    op.execute(
        "CREATE INDEX ix_inc_sev_failed ON incidents (severity, failed_at DESC, id DESC) WHERE deleted_at IS NULL"
    )


def downgrade() -> None:
    op.execute("DROP INDEX ix_inc_sev_failed")
    op.execute("DROP INDEX ix_inc_failed_id")
