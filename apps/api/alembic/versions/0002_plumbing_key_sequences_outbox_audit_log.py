"""plumbing: key sequences, outbox, audit log

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE key_sequences (
      scope text PRIMARY KEY,
      next_val bigint NOT NULL DEFAULT 1
    )""")
    op.execute("""
    CREATE TABLE outbox_events (
      id bigserial PRIMARY KEY,
      aggregate text NOT NULL,
      aggregate_id uuid NOT NULL,
      event_type text NOT NULL,
      payload jsonb NOT NULL,
      created_at timestamptz NOT NULL DEFAULT now(),
      processed_at timestamptz,
      attempts int NOT NULL DEFAULT 0,
      last_error text
    )""")
    op.execute("CREATE INDEX ix_outbox_pending ON outbox_events (id) WHERE processed_at IS NULL")
    op.execute("""
    CREATE TABLE audit_log (
      id bigserial,
      occurred_at timestamptz NOT NULL DEFAULT now(),
      actor_id uuid,
      actor_ip inet,
      action text NOT NULL,
      entity_type text NOT NULL,
      entity_id uuid,
      before jsonb,
      after jsonb,
      request_id text,
      PRIMARY KEY (id, occurred_at)
    ) PARTITION BY RANGE (occurred_at)""")
    # Catch-all so inserts never fail; worker cron creates monthly partitions ahead of time.
    op.execute("CREATE TABLE audit_log_default PARTITION OF audit_log DEFAULT")
    op.execute(
        "CREATE INDEX ix_audit_entity ON audit_log (entity_type, entity_id, occurred_at DESC)"
    )
    op.execute("CREATE INDEX ix_audit_actor ON audit_log (actor_id, occurred_at DESC)")


def downgrade() -> None:
    for t in ("audit_log", "outbox_events", "key_sequences"):
        op.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
