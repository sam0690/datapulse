"""pipelines registry

Revision ID: 0003
Revises: 0002
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE TYPE criticality AS ENUM ('P1','P2','P3','P4')")
    op.execute("CREATE TYPE pipeline_health AS ENUM ('healthy','degraded','failing','unknown')")
    op.execute("""
    CREATE TABLE pipelines (
      id uuid PRIMARY KEY,
      name text NOT NULL,
      slug text NOT NULL UNIQUE,
      description text,
      owner_team_id uuid REFERENCES teams(id),
      owner_user_id uuid REFERENCES users(id),
      orchestrator text,
      external_id text,
      source_system text,
      target_system text,
      schedule text,
      criticality criticality NOT NULL DEFAULT 'P3',
      health pipeline_health NOT NULL DEFAULT 'unknown',
      health_updated_at timestamptz,
      tags text[] NOT NULL DEFAULT '{}',
      archived_at timestamptz,
      created_by uuid REFERENCES users(id),
      version int NOT NULL DEFAULT 1,
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now(),
      UNIQUE (orchestrator, external_id)
    )""")
    op.execute("CREATE UNIQUE INDEX ux_pipelines_name_lower ON pipelines (lower(name))")
    op.execute("CREATE INDEX ix_pipelines_name_trgm ON pipelines USING gin (name gin_trgm_ops)")
    op.execute("CREATE INDEX ix_pipelines_tags ON pipelines USING gin (tags)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS pipelines")
    op.execute("DROP TYPE IF EXISTS pipeline_health")
    op.execute("DROP TYPE IF EXISTS criticality")
