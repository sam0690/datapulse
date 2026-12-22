"""Bulk-seed incidents for load tests (PRD §15: search p95 < 300 ms on 1M incidents).

    E2E_DB=datapulse_load uv run python scripts/e2e_db.py            # fresh migrated database with one admin
    LOAD_DB=datapulse_load uv run python scripts/seed_load.py 1000000

Plain INSERT .. SELECT generate_series: about a minute per million rows before index builds. Synthetic only.
"""

import asyncio
import os
import sys

import asyncpg

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.modules.incidents.normalize import fingerprint, normalize  # noqa: E402

HOST, PORT = os.environ.get("PGHOST", "localhost"), os.environ.get("PGPORT", "5433")
USER, PASSWORD = os.environ.get("PGUSER", "datapulse"), os.environ.get("PGPASSWORD", "datapulse")
DB = os.environ.get("LOAD_DB", "datapulse_load")
PIPELINES = 300

TEMPLATES = [
    'relation "stg.orders_{n}" does not exist',
    "Task load_orders failed after {n} retries: connection timed out to warehouse-{n}.internal:5432",
    "SchemaMismatch: column customer_id expected bigint but got varchar in file s3://raw/crm/{n}/accounts.parquet",
    "Upstream customers_sync not finished by 06:00, sensor timed out after {n} seconds",
    "OutOfMemoryError: Java heap space in stage {n} of job dbt_run_marts",
    "Duplicate key value violates unique constraint orders_pkey, key (id)=({n}) already exists",
    "Airflow worker lost heartbeat (pod etl-worker-{n}), task marked as failed",
    "HTTP 429 Too Many Requests from api.vendor.com/v2/export, retry-after {n}",
    "Permission denied for table analytics.revenue_daily (role etl_writer), request {n}",
    "Deadlock detected while updating fact_sales partition p{n}",
    "Row count check failed: expected at least {n} rows in staging.events, found 0",
    "Snowflake warehouse ETL_WH is suspended and auto-resume failed (query {n})",
    "Kafka consumer lag above threshold on topic payments.v1 partition {n}",
    "Null values in non-nullable column order_total ({n} rows) after join with currency_rates",
    "dbt test not_null_dim_customer_id failed with {n} results",
]


async def main(n: int) -> None:
    c = await asyncpg.connect(f"postgresql://{USER}:{PASSWORD}@{HOST}:{PORT}/{DB}")
    admin = await c.fetchval("SELECT id FROM users ORDER BY created_at LIMIT 1")
    await c.execute(
        "INSERT INTO pipelines (id, name, slug, criticality) "
        "SELECT gen_random_uuid(), 'load-pipeline-' || g, 'load-pipeline-' || g, "
        "(ARRAY['P1','P2','P3','P3','P4'])[1 + g % 5]::criticality FROM generate_series(1, $1) g ON CONFLICT DO NOTHING",
        PIPELINES,
    )
    causes = [r[0] for r in await c.fetch("SELECT id FROM cause_categories ORDER BY id")]
    norm = [normalize(t.format(n=12345)) for t in TEMPLATES]
    fps = [fingerprint(t.format(n=12345)) for t in TEMPLATES]
    await c.execute("SET synchronous_commit = off")
    batch = 100_000
    for start in range(0, n, batch):
        await c.execute(
            """
            INSERT INTO incidents (id, key, pipeline_id, title, status, severity, failed_at, detected_at, resolved_at,
                                   closed_at, reporter_id, error_message, error_normalized, error_fingerprint,
                                   cause_category_id, root_cause, resolution, resolved_by_id, family_root_id)
            SELECT s.id, 'INC-L' || s.g, p.pid, 'Load failed: ' || (SELECT split_part(t, ' ', 1) FROM unnest($1::text[]) WITH ORDINALITY u(t, i) WHERE i = k),
                   'closed', (ARRAY['sev1','sev2','sev3','sev3','sev4'])[1 + g % 5]::incident_severity,
                   failed, failed + interval '5 minutes', failed + interval '95 minutes', failed + interval '2 hours',
                   $2, replace((SELECT t FROM unnest($1::text[]) WITH ORDINALITY u(t, i) WHERE i = k), '{n}', (g % 9973)::text),
                   (SELECT t FROM unnest($3::text[]) WITH ORDINALITY u(t, i) WHERE i = k),
                   (SELECT t FROM unnest($4::text[]) WITH ORDINALITY u(t, i) WHERE i = k),
                   ($5::int[])[1 + g % $6], 'Root cause ' || (g % 50), 'Applied fix ' || (g % 50), $2, s.id
            FROM (SELECT gen_random_uuid() AS id, g, 1 + (g % $7) AS k,
                         now() - (g % 730) * interval '1 day' - (g % 86400) * interval '1 second' AS failed
                  FROM generate_series($8::int, $9::int) g) s
            JOIN LATERAL (SELECT id AS pid FROM pipelines WHERE slug = 'load-pipeline-' || (1 + s.g % $10)) p ON true
            """,
            TEMPLATES, admin, norm, fps, causes, len(causes), len(TEMPLATES), start + 1, min(start + batch, n), PIPELINES,
        )  # fmt: skip
        print(f"seeded {min(start + batch, n):,}", flush=True)
    await c.execute("ANALYZE incidents")
    await c.execute("REFRESH MATERIALIZED VIEW mv_incident_daily_stats")
    await c.close()


asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 1_000_000))
