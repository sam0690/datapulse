"""incidents: incidents, cause categories, events, comments, watchers, links, occurrences

Revision ID: 0004
Revises: 0003
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CAUSES = [
    ("schema_change", "Upstream or target schema changed"),
    ("source_unavailable", "Source system down or unreachable"),
    ("timeout", "Job or query timed out"),
    ("bad_data", "Unexpected or invalid data"),
    ("infra", "Compute, network or storage problem"),
    ("credentials", "Expired or wrong credentials"),
    ("code_bug", "Defect in pipeline code"),
    ("dependency_failure", "An upstream pipeline or task failed"),
    ("resource_limit", "Memory, disk, quota or rate limit hit"),
    ("config_error", "Wrong or missing configuration"),
    ("unknown", "Cause not found"),
]


def upgrade() -> None:
    op.execute(
        "CREATE TYPE incident_status AS ENUM ('open','investigating','mitigated','resolved','closed','reopened')"
    )
    op.execute("CREATE TYPE incident_severity AS ENUM ('sev1','sev2','sev3','sev4')")
    op.execute("CREATE TYPE incident_source AS ENUM ('manual','csv_import','webhook')")
    op.execute(
        "CREATE TYPE fix_type AS ENUM ('rerun','code_fix','config_change','upstream_fix','data_patch','infra','other')"
    )
    op.execute("CREATE TYPE environment AS ENUM ('prod','staging','dev')")
    op.execute(
        "CREATE TYPE incident_link_type AS ENUM ('recurrence_of','duplicate_of','related_to','caused_by')"
    )

    op.execute("""
    CREATE TABLE cause_categories (
      id smallserial PRIMARY KEY,
      name text UNIQUE NOT NULL,
      description text,
      is_active boolean NOT NULL DEFAULT true
    )""")
    for name, desc in CAUSES:
        op.execute(f"INSERT INTO cause_categories (name, description) VALUES ('{name}', '{desc}')")
    # First incident key is INC-1001.
    op.execute(
        "INSERT INTO key_sequences (scope, next_val) VALUES ('INC', 1001) ON CONFLICT DO NOTHING"
    )

    op.execute("""
    CREATE TABLE incidents (
      id uuid PRIMARY KEY,
      key text NOT NULL UNIQUE,
      pipeline_id uuid NOT NULL REFERENCES pipelines(id),
      title text NOT NULL,
      status incident_status NOT NULL DEFAULT 'open',
      severity incident_severity NOT NULL,
      environment environment NOT NULL DEFAULT 'prod',
      source incident_source NOT NULL DEFAULT 'manual',

      failed_at timestamptz NOT NULL,
      detected_at timestamptz NOT NULL DEFAULT now(),
      acknowledged_at timestamptz,
      mitigated_at timestamptz,
      resolved_at timestamptz,
      closed_at timestamptz,

      run_id text,
      run_url text,
      error_message text NOT NULL,
      error_log text CHECK (error_log IS NULL OR length(error_log) <= 1048576),
      error_fingerprint char(64),
      affected_assets text[] NOT NULL DEFAULT '{}',
      impact text,

      cause_category_id smallint REFERENCES cause_categories(id),
      root_cause text,
      failure_reason text,
      resolution text,
      fix_type fix_type,
      is_workaround boolean NOT NULL DEFAULT false,

      reporter_id uuid NOT NULL REFERENCES users(id),
      assignee_id uuid REFERENCES users(id),
      resolved_by_id uuid REFERENCES users(id),

      family_root_id uuid REFERENCES incidents(id),
      occurrence_count int NOT NULL DEFAULT 1,
      tags text[] NOT NULL DEFAULT '{}',

      search_vector tsvector GENERATED ALWAYS AS (
        setweight(to_tsvector('english', coalesce(title,'')), 'A') ||
        setweight(to_tsvector('english', coalesce(error_message,'')), 'A') ||
        setweight(to_tsvector('english', coalesce(root_cause,'')), 'B') ||
        setweight(to_tsvector('english', coalesce(failure_reason,'')), 'B') ||
        setweight(to_tsvector('english', coalesce(resolution,'')), 'C')
      ) STORED,

      version int NOT NULL DEFAULT 1,
      deleted_at timestamptz,
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now(),

      -- PRD §8.4 also lists 'closed' here, but Appendix A lets a duplicate close straight from
      -- open. The service enforces the fields for every close that follows a resolve.
      CONSTRAINT ck_resolved_fields CHECK (
        status <> 'resolved' OR
        (cause_category_id IS NOT NULL AND root_cause IS NOT NULL
         AND resolution IS NOT NULL AND resolved_by_id IS NOT NULL AND resolved_at IS NOT NULL)
      ),
      CONSTRAINT ck_times CHECK (detected_at >= failed_at - interval '1 day')
    )""")
    op.execute(
        "CREATE INDEX ix_inc_pipeline_failed ON incidents (pipeline_id, failed_at DESC) WHERE deleted_at IS NULL"
    )
    op.execute(
        "CREATE INDEX ix_inc_status ON incidents (status) WHERE deleted_at IS NULL AND status <> 'closed'"
    )
    op.execute(
        "CREATE INDEX ix_inc_assignee_open ON incidents (assignee_id) WHERE status IN ('open','investigating','reopened')"
    )
    op.execute("CREATE INDEX ix_inc_fingerprint ON incidents (error_fingerprint, pipeline_id)")
    op.execute("CREATE INDEX ix_inc_family ON incidents (family_root_id)")
    op.execute("CREATE INDEX ix_inc_cause ON incidents (cause_category_id, failed_at DESC)")
    op.execute("CREATE INDEX ix_inc_search ON incidents USING gin (search_vector)")
    op.execute("CREATE INDEX ix_inc_error_trgm ON incidents USING gin (error_message gin_trgm_ops)")
    op.execute("CREATE INDEX ix_inc_title_trgm ON incidents USING gin (title gin_trgm_ops)")
    op.execute("CREATE INDEX ix_inc_failed_brin ON incidents USING brin (failed_at)")

    op.execute("""
    CREATE TABLE incident_links (
      id uuid PRIMARY KEY,
      from_incident_id uuid NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
      to_incident_id uuid NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
      link_type incident_link_type NOT NULL,
      similarity_score real,
      created_by uuid REFERENCES users(id),
      created_at timestamptz NOT NULL DEFAULT now(),
      UNIQUE (from_incident_id, to_incident_id, link_type),
      CHECK (from_incident_id <> to_incident_id)
    )""")
    op.execute("CREATE INDEX ix_inc_links_to ON incident_links (to_incident_id)")

    op.execute("""
    CREATE TABLE incident_occurrences (
      id uuid PRIMARY KEY,
      incident_id uuid NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
      occurred_at timestamptz NOT NULL,
      run_id text,
      payload jsonb,
      created_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute("CREATE INDEX ix_inc_occ ON incident_occurrences (incident_id, occurred_at DESC)")

    op.execute("""
    CREATE TABLE incident_comments (
      id uuid PRIMARY KEY,
      incident_id uuid NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
      author_id uuid NOT NULL REFERENCES users(id),
      body text NOT NULL,
      edited_at timestamptz,
      deleted_at timestamptz,
      created_at timestamptz NOT NULL DEFAULT now(),
      search_vector tsvector GENERATED ALWAYS AS (to_tsvector('english', body)) STORED
    )""")
    op.execute("CREATE INDEX ix_inc_comments ON incident_comments (incident_id, created_at)")
    op.execute("CREATE INDEX ix_inc_comments_search ON incident_comments USING gin (search_vector)")

    op.execute("""
    CREATE TABLE incident_events (
      id bigserial PRIMARY KEY,
      incident_id uuid NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
      actor_id uuid REFERENCES users(id),
      event_type text NOT NULL,
      data jsonb NOT NULL DEFAULT '{}',
      created_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute("CREATE INDEX ix_inc_events ON incident_events (incident_id, created_at)")

    op.execute("""
    CREATE TABLE incident_watchers (
      incident_id uuid REFERENCES incidents(id) ON DELETE CASCADE,
      user_id uuid REFERENCES users(id) ON DELETE CASCADE,
      PRIMARY KEY (incident_id, user_id)
    )""")


def downgrade() -> None:
    for t in (
        "incident_watchers",
        "incident_events",
        "incident_comments",
        "incident_occurrences",
        "incident_links",
        "incidents",
        "cause_categories",
    ):
        op.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
    op.execute("DELETE FROM key_sequences WHERE scope = 'INC'")
    for ty in (
        "incident_link_type",
        "environment",
        "fix_type",
        "incident_source",
        "incident_severity",
        "incident_status",
    ):
        op.execute(f"DROP TYPE IF EXISTS {ty}")
