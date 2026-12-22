"""baseline identity: extensions, users, roles, teams, refresh_tokens

Revision ID: 0001
Revises:
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLES = ["viewer", "monitor", "engineer", "lead", "admin"]


def upgrade() -> None:
    for ext in ("pg_trgm", "citext", "unaccent"):
        op.execute(f"CREATE EXTENSION IF NOT EXISTS {ext}")

    op.execute("""
    CREATE TABLE users (
      id uuid PRIMARY KEY,
      email citext UNIQUE NOT NULL,
      full_name text NOT NULL,
      password_hash text,
      auth_provider text NOT NULL DEFAULT 'local',
      external_id text,
      timezone text NOT NULL DEFAULT 'UTC',
      avatar_url text,
      is_active boolean NOT NULL DEFAULT true,
      last_login_at timestamptz,
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now(),
      UNIQUE (auth_provider, external_id)
    )""")
    op.execute("CREATE TABLE roles (id smallint PRIMARY KEY, name text UNIQUE NOT NULL)")
    op.execute("""
    CREATE TABLE user_roles (
      user_id uuid REFERENCES users(id) ON DELETE CASCADE,
      role_id smallint REFERENCES roles(id),
      PRIMARY KEY (user_id, role_id)
    )""")
    op.execute("""
    CREATE TABLE teams (
      id uuid PRIMARY KEY, name text UNIQUE NOT NULL, slack_channel text,
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute("""
    CREATE TABLE team_members (
      team_id uuid REFERENCES teams(id) ON DELETE CASCADE,
      user_id uuid REFERENCES users(id) ON DELETE CASCADE,
      PRIMARY KEY (team_id, user_id)
    )""")
    op.execute("""
    CREATE TABLE refresh_tokens (
      id uuid PRIMARY KEY,
      user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      token_hash text NOT NULL UNIQUE,
      expires_at timestamptz NOT NULL,
      revoked_at timestamptz,
      user_agent text,
      ip inet,
      created_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute("CREATE INDEX ix_refresh_user ON refresh_tokens (user_id)")
    values = ", ".join(f"({i}, '{n}')" for i, n in enumerate(ROLES, start=1))
    op.execute(f"INSERT INTO roles (id, name) VALUES {values}")


def downgrade() -> None:
    for t in ("refresh_tokens", "team_members", "teams", "user_roles", "roles", "users"):
        op.execute(f"DROP TABLE IF EXISTS {t}")
