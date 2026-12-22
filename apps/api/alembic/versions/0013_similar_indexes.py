"""indexes for bounded 'seen before' lookups at scale

Found by the 1M-incident load test: a failure that repeats thousands of times made the similar-incident query
score every repeat. It now takes the 50 nearest by trigram distance (GiST supports ordered nearest-neighbour,
GIN does not) and the 50 newest with the same fingerprint, then scores only those.

Revision ID: 0013
Revises: 0012
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_inc_error_norm_trgm")
    op.execute(
        "CREATE INDEX ix_inc_error_norm_gist ON incidents USING gist (error_normalized gist_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX ix_inc_fp_failed ON incidents (error_fingerprint, failed_at DESC) WHERE deleted_at IS NULL"
    )


def downgrade() -> None:
    op.execute("DROP INDEX ix_inc_fp_failed")
    op.execute("DROP INDEX ix_inc_error_norm_gist")
    op.execute(
        "CREATE INDEX ix_inc_error_norm_trgm ON incidents USING gin (error_normalized gin_trgm_ops)"
    )
