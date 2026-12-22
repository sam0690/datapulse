"""notifications and per-user preferences (NTF-1..3)

Revision ID: 0011
Revises: 0010
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE notifications (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      type text NOT NULL,
      title text NOT NULL,
      body text,
      entity_type text,
      entity_id uuid,
      link text,
      read_at timestamptz,
      created_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute("CREATE INDEX ix_notif_user ON notifications (user_id, created_at DESC)")
    op.execute(
        "CREATE INDEX ix_notif_user_unread ON notifications (user_id, created_at DESC) WHERE read_at IS NULL"
    )
    op.execute("CREATE INDEX ix_notif_entity ON notifications (type, entity_id)")
    op.execute("""
    CREATE TABLE notification_preferences (
      user_id uuid REFERENCES users(id) ON DELETE CASCADE,
      type text NOT NULL,
      channel text NOT NULL CHECK (channel IN ('in_app','email','slack')),
      enabled boolean NOT NULL DEFAULT true,
      PRIMARY KEY (user_id, type, channel)
    )""")


def downgrade() -> None:
    op.execute("DROP TABLE notification_preferences")
    op.execute("DROP TABLE notifications")
