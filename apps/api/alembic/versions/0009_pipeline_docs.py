"""pipeline docs: assets, stages, edges, stage_assets, dependencies, docs, versions, incidents.stage_id

Revision ID: 0009
Revises: 0008
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "CREATE TYPE stage_type AS ENUM "
        "('extract','validate','transform','load','publish','quality_check','notify','custom')"
    )
    op.execute(
        "CREATE TYPE asset_type AS ENUM "
        "('table','view','file','topic','api','dashboard','model','other')"
    )
    op.execute("CREATE TYPE doc_status AS ENUM ('draft','in_review','published')")
    op.execute("CREATE TYPE asset_role AS ENUM ('input','output')")

    op.execute("""
    CREATE TABLE data_assets (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      system text NOT NULL,
      name text NOT NULL,
      asset_type asset_type NOT NULL,
      description text,
      owner_team_id uuid REFERENCES teams(id),
      contains_pii boolean NOT NULL DEFAULT false,
      schema_url text,
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now(),
      UNIQUE (system, name)
    )""")
    op.execute("CREATE INDEX ix_assets_name_trgm ON data_assets USING gin (name gin_trgm_ops)")

    op.execute("""
    CREATE TABLE pipeline_stages (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      pipeline_id uuid NOT NULL REFERENCES pipelines(id) ON DELETE CASCADE,
      name text NOT NULL,
      stage_type stage_type NOT NULL DEFAULT 'custom',
      position int NOT NULL DEFAULT 0,
      description text,
      technology text,
      orchestrator_task_id text,
      owner_user_id uuid REFERENCES users(id),
      expected_runtime_s int,
      retry_policy text,
      failure_handling text,
      quality_checks jsonb NOT NULL DEFAULT '[]',
      runbook text,
      canvas_x real,
      canvas_y real,
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now(),
      UNIQUE (pipeline_id, name)
    )""")
    op.execute("""
    CREATE TABLE stage_edges (
      from_stage_id uuid REFERENCES pipeline_stages(id) ON DELETE CASCADE,
      to_stage_id uuid REFERENCES pipeline_stages(id) ON DELETE CASCADE,
      PRIMARY KEY (from_stage_id, to_stage_id),
      CHECK (from_stage_id <> to_stage_id)
    )""")
    op.execute("""
    CREATE TABLE stage_assets (
      stage_id uuid REFERENCES pipeline_stages(id) ON DELETE CASCADE,
      asset_id uuid REFERENCES data_assets(id),
      role asset_role NOT NULL,
      PRIMARY KEY (stage_id, asset_id, role)
    )""")
    op.execute("""
    CREATE TABLE pipeline_dependencies (
      upstream_pipeline_id uuid REFERENCES pipelines(id) ON DELETE CASCADE,
      downstream_pipeline_id uuid REFERENCES pipelines(id) ON DELETE CASCADE,
      dependency_type text NOT NULL DEFAULT 'data' CHECK (dependency_type IN ('data','schedule','sensor')),
      PRIMARY KEY (upstream_pipeline_id, downstream_pipeline_id),
      CHECK (upstream_pipeline_id <> downstream_pipeline_id)
    )""")
    op.execute("""
    CREATE TABLE pipeline_docs (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      pipeline_id uuid NOT NULL UNIQUE REFERENCES pipelines(id) ON DELETE CASCADE,
      status doc_status NOT NULL DEFAULT 'draft',
      purpose text,
      business_owner text,
      sla_ready_by time,
      sla_timezone text,
      consumers text,
      monitoring_notes text,
      escalation text,
      secrets_used text,
      extra_sections jsonb NOT NULL DEFAULT '[]',
      review_interval_days int NOT NULL DEFAULT 90 CHECK (review_interval_days BETWEEN 7 AND 730),
      last_reviewed_at timestamptz,
      current_version int NOT NULL DEFAULT 0,
      version int NOT NULL DEFAULT 1,
      updated_by uuid REFERENCES users(id),
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now(),
      search_vector tsvector GENERATED ALWAYS AS (
        to_tsvector('english', coalesce(purpose,'') || ' ' || coalesce(monitoring_notes,'')
                    || ' ' || coalesce(consumers,'') || ' ' || coalesce(escalation,''))
      ) STORED
    )""")
    op.execute("CREATE INDEX ix_pdocs_search ON pipeline_docs USING gin (search_vector)")
    op.execute("""
    CREATE TABLE pipeline_doc_versions (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      doc_id uuid NOT NULL REFERENCES pipeline_docs(id) ON DELETE CASCADE,
      version_no int NOT NULL,
      snapshot jsonb NOT NULL,
      rendered_md text NOT NULL,
      change_summary text,
      published_by uuid NOT NULL REFERENCES users(id),
      published_at timestamptz NOT NULL DEFAULT now(),
      pdf_key text,
      UNIQUE (doc_id, version_no)
    )""")
    # deviation from the PRD: deleting a stage in the flow editor must not be blocked by old incidents
    op.execute(
        "ALTER TABLE incidents ADD COLUMN stage_id uuid REFERENCES pipeline_stages(id) ON DELETE SET NULL"
    )
    op.execute(
        "CREATE INDEX ix_inc_stage ON incidents (stage_id, failed_at DESC) WHERE stage_id IS NOT NULL"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE incidents DROP COLUMN stage_id")
    for t in (
        "pipeline_doc_versions",
        "pipeline_docs",
        "pipeline_dependencies",
        "stage_assets",
        "stage_edges",
        "pipeline_stages",
        "data_assets",
    ):
        op.execute(f"DROP TABLE {t}")
    for ty in ("asset_role", "doc_status", "asset_type", "stage_type"):
        op.execute(f"DROP TYPE {ty}")
