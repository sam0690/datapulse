"""incidents.error_normalized, trigram index on it, fingerprint backfill

Revision ID: 0006
Revises: 0005
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    from app.modules.incidents.normalize import fingerprint, normalize

    op.execute("ALTER TABLE incidents ADD COLUMN error_normalized text")
    conn = op.get_bind()
    # Backfill in batches so a large table never holds one long lock.
    while True:
        rows = conn.execute(
            sa.text(
                "SELECT id, error_message FROM incidents WHERE error_normalized IS NULL LIMIT 500"
            )
        ).all()
        if not rows:
            break
        conn.execute(
            sa.text(
                "UPDATE incidents SET error_normalized = :n, error_fingerprint = :f WHERE id = :i"
            ),
            [
                {"i": r.id, "n": normalize(r.error_message), "f": fingerprint(r.error_message)}
                for r in rows
            ],
        )
    op.execute(
        "CREATE INDEX ix_inc_error_norm_trgm ON incidents USING gin (error_normalized gin_trgm_ops)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_inc_error_norm_trgm")
    op.execute("ALTER TABLE incidents DROP COLUMN IF EXISTS error_normalized")
