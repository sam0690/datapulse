"""task board: boards, statuses, tasks, links, comments, events, watchers; seeds the DM board

Revision ID: 0007
Revises: 0006
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# name, category (todo | in_progress | done: for metrics), position
DEFAULT_STATUSES = [
    ("To Do", "todo", 10),
    ("In Progress", "in_progress", 20),
    ("In Review", "in_progress", 30),
    ("Blocked", "in_progress", 40),
    ("Done", "done", 50),
    ("Won't Do", "done", 60),
]


def upgrade() -> None:
    op.execute(
        "CREATE TYPE task_type AS ENUM ('task','bug','investigation','follow_up','improvement')"
    )
    op.execute("CREATE TYPE task_priority AS ENUM ('highest','high','medium','low','lowest')")
    op.execute("CREATE TYPE task_link_type AS ENUM ('blocks','relates_to','duplicates')")

    op.execute("""
    CREATE TABLE boards (
      id uuid PRIMARY KEY,
      key_prefix text NOT NULL UNIQUE CHECK (key_prefix ~ '^[A-Z][A-Z0-9]{1,5}$'),
      name text NOT NULL,
      description text,
      owner_team_id uuid REFERENCES teams(id),
      archived_at timestamptz,
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute("""
    CREATE TABLE board_statuses (
      id uuid PRIMARY KEY,
      board_id uuid NOT NULL REFERENCES boards(id) ON DELETE CASCADE,
      name text NOT NULL,
      category text NOT NULL CHECK (category IN ('todo','in_progress','done')),
      position int NOT NULL,
      wip_limit int,
      UNIQUE (board_id, name)
    )""")
    op.execute("""
    CREATE TABLE board_members (
      board_id uuid REFERENCES boards(id) ON DELETE CASCADE,
      user_id uuid REFERENCES users(id) ON DELETE CASCADE,
      PRIMARY KEY (board_id, user_id)
    )""")
    op.execute("""
    CREATE TABLE tasks (
      id uuid PRIMARY KEY,
      board_id uuid NOT NULL REFERENCES boards(id),
      key text NOT NULL UNIQUE,
      title text NOT NULL,
      description text,
      type task_type NOT NULL DEFAULT 'task',
      priority task_priority NOT NULL DEFAULT 'medium',
      status_id uuid NOT NULL REFERENCES board_statuses(id),
      rank text NOT NULL,
      assignee_id uuid REFERENCES users(id),
      reporter_id uuid NOT NULL REFERENCES users(id),
      parent_id uuid REFERENCES tasks(id),
      pipeline_id uuid REFERENCES pipelines(id),
      due_date date,
      story_points numeric(4,1),
      started_at timestamptz,
      completed_at timestamptz,
      search_vector tsvector GENERATED ALWAYS AS (
        setweight(to_tsvector('english', coalesce(title,'')), 'A') ||
        setweight(to_tsvector('english', coalesce(description,'')), 'B')
      ) STORED,
      version int NOT NULL DEFAULT 1,
      deleted_at timestamptz,
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute(
        "CREATE INDEX ix_tasks_board_status_rank ON tasks (board_id, status_id, rank) WHERE deleted_at IS NULL"
    )
    op.execute(
        "CREATE INDEX ix_tasks_assignee ON tasks (assignee_id, status_id) WHERE deleted_at IS NULL"
    )
    op.execute(
        "CREATE INDEX ix_tasks_due ON tasks (due_date) WHERE completed_at IS NULL AND deleted_at IS NULL"
    )
    op.execute("CREATE INDEX ix_tasks_pipeline ON tasks (pipeline_id)")
    op.execute("CREATE INDEX ix_tasks_parent ON tasks (parent_id)")
    op.execute("CREATE INDEX ix_tasks_search ON tasks USING gin (search_vector)")
    op.execute("CREATE INDEX ix_tasks_title_trgm ON tasks USING gin (title gin_trgm_ops)")

    op.execute("""
    CREATE TABLE task_links (
      id uuid PRIMARY KEY,
      from_task_id uuid NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
      to_task_id uuid NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
      link_type task_link_type NOT NULL,
      created_by uuid REFERENCES users(id),
      created_at timestamptz NOT NULL DEFAULT now(),
      UNIQUE (from_task_id, to_task_id, link_type),
      CHECK (from_task_id <> to_task_id)
    )""")
    op.execute("CREATE INDEX ix_task_links_to ON task_links (to_task_id)")
    op.execute("""
    CREATE TABLE task_incident_links (
      task_id uuid REFERENCES tasks(id) ON DELETE CASCADE,
      incident_id uuid REFERENCES incidents(id) ON DELETE CASCADE,
      created_by uuid REFERENCES users(id),
      created_at timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (task_id, incident_id)
    )""")
    op.execute("CREATE INDEX ix_task_incident_incident ON task_incident_links (incident_id)")
    op.execute("""
    CREATE TABLE task_comments (
      id uuid PRIMARY KEY,
      task_id uuid NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
      author_id uuid NOT NULL REFERENCES users(id),
      body text NOT NULL,
      edited_at timestamptz,
      deleted_at timestamptz,
      created_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute("CREATE INDEX ix_task_comments ON task_comments (task_id, created_at)")
    op.execute("""
    CREATE TABLE task_events (
      id bigserial PRIMARY KEY,
      task_id uuid NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
      actor_id uuid REFERENCES users(id),
      event_type text NOT NULL,
      data jsonb NOT NULL DEFAULT '{}',
      created_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute("CREATE INDEX ix_task_events ON task_events (task_id, created_at)")
    op.execute("""
    CREATE TABLE task_watchers (
      task_id uuid REFERENCES tasks(id) ON DELETE CASCADE,
      user_id uuid REFERENCES users(id) ON DELETE CASCADE,
      PRIMARY KEY (task_id, user_id)
    )""")

    # Default board DM with the default workflow (TSK-2, TSK-3).
    op.execute("""
    INSERT INTO boards (id, key_prefix, name, description)
    VALUES ('00000000-0000-0000-0000-0000000000d0', 'DM', 'Data monitoring', 'Follow-ups, investigations and fixes for the monitoring team')""")
    for name, category, pos in DEFAULT_STATUSES:
        op.execute(f"""
        INSERT INTO board_statuses (id, board_id, name, category, position)
        VALUES (gen_random_uuid(), '00000000-0000-0000-0000-0000000000d0', $${name}$$, '{category}', {pos})""")


def downgrade() -> None:
    for t in (
        "task_watchers",
        "task_events",
        "task_comments",
        "task_incident_links",
        "task_links",
        "tasks",
        "board_members",
        "board_statuses",
        "boards",
    ):
        op.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
    op.execute("DELETE FROM key_sequences WHERE scope = 'DM'")
    for ty in ("task_link_type", "task_priority", "task_type"):
        op.execute(f"DROP TYPE IF EXISTS {ty}")
