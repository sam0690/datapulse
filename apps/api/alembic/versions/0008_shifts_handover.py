"""shifts and handover: templates, instances, assignments, handovers, items, comments; seeds 4 templates

Revision ID: 0008
Revises: 0007
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TZ = "Asia/Kathmandu"
# name, start, end. End 00:00 means midnight of the next day.
SEED = [
    ("Night", "00:00", "06:00"),
    ("Morning", "06:00", "12:00"),
    ("Afternoon", "12:00", "18:00"),
    ("Evening", "18:00", "00:00"),
]


def upgrade() -> None:
    op.execute(
        "CREATE TYPE handover_status AS ENUM "
        "('draft','submitted','clarification_requested','acknowledged')"
    )
    op.execute("CREATE TYPE handover_item_type AS ENUM ('incident','task','pipeline','note')")
    op.execute("CREATE TYPE handover_item_state AS ENUM ('pending','accepted','declined')")

    op.execute("""
    CREATE TABLE shift_templates (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      team_id uuid REFERENCES teams(id),
      name text NOT NULL,
      start_time time NOT NULL,
      end_time time NOT NULL,
      timezone text NOT NULL,
      days_of_week smallint[] NOT NULL DEFAULT '{1,2,3,4,5,6,7}',
      is_active boolean NOT NULL DEFAULT true,
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute("""
    CREATE TABLE shift_instances (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      template_id uuid NOT NULL REFERENCES shift_templates(id),
      starts_at timestamptz NOT NULL,
      ends_at timestamptz NOT NULL,
      prompted_at timestamptz,
      alerted_at timestamptz,
      created_at timestamptz NOT NULL DEFAULT now(),
      UNIQUE (template_id, starts_at),
      CHECK (ends_at > starts_at)
    )""")
    op.execute("CREATE INDEX ix_shift_inst_start ON shift_instances (starts_at)")
    op.execute("""
    CREATE TABLE shift_assignments (
      shift_instance_id uuid REFERENCES shift_instances(id) ON DELETE CASCADE,
      user_id uuid REFERENCES users(id),
      is_primary boolean NOT NULL DEFAULT false,
      created_at timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (shift_instance_id, user_id)
    )""")
    op.execute(
        "CREATE UNIQUE INDEX ux_one_primary ON shift_assignments (shift_instance_id) WHERE is_primary"
    )
    op.execute("""
    CREATE TABLE handovers (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      key text NOT NULL UNIQUE,
      from_shift_id uuid NOT NULL REFERENCES shift_instances(id),
      to_shift_id uuid REFERENCES shift_instances(id),
      from_user_id uuid NOT NULL REFERENCES users(id),
      to_user_id uuid REFERENCES users(id),
      status handover_status NOT NULL DEFAULT 'draft',
      summary text,
      risks text,
      pipeline_health_snapshot jsonb NOT NULL DEFAULT '[]',
      submitted_at timestamptz,
      acknowledged_at timestamptz,
      acknowledged_by_id uuid REFERENCES users(id),
      version int NOT NULL DEFAULT 1,
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now(),
      search_vector tsvector GENERATED ALWAYS AS (
        to_tsvector('english', coalesce(summary,'') || ' ' || coalesce(risks,''))
      ) STORED,
      UNIQUE (from_shift_id, from_user_id)
    )""")
    op.execute("CREATE INDEX ix_handovers_to_user ON handovers (to_user_id, status)")
    op.execute("CREATE INDEX ix_handovers_search ON handovers USING gin (search_vector)")
    op.execute("""
    CREATE TABLE handover_items (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      handover_id uuid NOT NULL REFERENCES handovers(id) ON DELETE CASCADE,
      item_type handover_item_type NOT NULL,
      incident_id uuid REFERENCES incidents(id),
      task_id uuid REFERENCES tasks(id),
      pipeline_id uuid REFERENCES pipelines(id),
      snapshot jsonb NOT NULL DEFAULT '{}',
      note text,
      reassign boolean NOT NULL DEFAULT true,
      state handover_item_state NOT NULL DEFAULT 'pending',
      position int NOT NULL DEFAULT 0,
      CHECK (
        (item_type = 'incident' AND incident_id IS NOT NULL) OR
        (item_type = 'task' AND task_id IS NOT NULL) OR
        (item_type = 'pipeline' AND pipeline_id IS NOT NULL) OR
        (item_type = 'note')
      )
    )""")
    op.execute("CREATE INDEX ix_handover_items ON handover_items (handover_id, position)")
    op.execute("""
    CREATE TABLE handover_comments (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      handover_id uuid NOT NULL REFERENCES handovers(id) ON DELETE CASCADE,
      author_id uuid NOT NULL REFERENCES users(id),
      body text NOT NULL,
      created_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute("CREATE INDEX ix_handover_comments ON handover_comments (handover_id, created_at)")

    for name, start, end in SEED:
        op.execute(
            "INSERT INTO shift_templates (name, start_time, end_time, timezone) "
            f"VALUES ('{name}', '{start}', '{end}', '{TZ}')"
        )


def downgrade() -> None:
    for t in (
        "handover_comments",
        "handover_items",
        "handovers",
        "shift_assignments",
        "shift_instances",
        "shift_templates",
    ):
        op.execute(f"DROP TABLE {t}")
    for ty in ("handover_item_state", "handover_item_type", "handover_status"):
        op.execute(f"DROP TYPE {ty}")
