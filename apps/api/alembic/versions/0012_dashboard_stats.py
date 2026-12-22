"""mv_incident_daily_stats: dashboard aggregates, refreshed every 5 minutes by the worker

Revision ID: 0012
Revises: 0011
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Days are UTC. cause 0 = not classified yet (a unique index cannot hold NULLs the way we need).
    op.execute("""
    CREATE MATERIALIZED VIEW mv_incident_daily_stats AS
    SELECT (i.failed_at AT TIME ZONE 'UTC')::date AS day,
           i.pipeline_id,
           COALESCE(i.cause_category_id, 0)::int AS cause_category_id,
           count(*)::int AS incidents,
           count(i.resolved_at)::int AS resolved,
           COALESCE(sum(extract(epoch FROM i.resolved_at - i.detected_at)) FILTER (WHERE i.resolved_at IS NOT NULL), 0)::float8 AS sum_ttr_s,
           COALESCE(sum(extract(epoch FROM i.detected_at - i.failed_at)), 0)::float8 AS sum_ttd_s,
           (count(*) FILTER (WHERE i.family_root_id <> i.id))::int AS recurring
    FROM incidents i
    WHERE i.deleted_at IS NULL
    GROUP BY 1, 2, 3
    WITH DATA""")
    op.execute(
        "CREATE UNIQUE INDEX ux_mv_incident_daily ON mv_incident_daily_stats (day, pipeline_id, cause_category_id)"
    )
    op.execute(
        "CREATE INDEX ix_mv_incident_daily_pipeline ON mv_incident_daily_stats (pipeline_id, day)"
    )


def downgrade() -> None:
    op.execute("DROP MATERIALIZED VIEW mv_incident_daily_stats")
