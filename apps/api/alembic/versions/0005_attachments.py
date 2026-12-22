"""attachments

Revision ID: 0005
Revises: 0004
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE attachments (
      id uuid PRIMARY KEY,
      entity_type text NOT NULL,
      entity_id uuid NOT NULL,
      storage_key text NOT NULL UNIQUE,
      thumb_key text,
      filename text NOT NULL,
      content_type text NOT NULL,
      size_bytes bigint NOT NULL CHECK (size_bytes > 0 AND size_bytes <= 26214400),
      checksum_sha256 char(64),
      scan_status text NOT NULL DEFAULT 'pending'
        CHECK (scan_status IN ('pending','clean','infected','rejected')),
      uploaded_by uuid NOT NULL REFERENCES users(id),
      created_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute("CREATE INDEX ix_attachments_entity ON attachments (entity_type, entity_id)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS attachments")
