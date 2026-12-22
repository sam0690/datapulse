# Load test, December 2026

Goal (PRD §15): 200 concurrent users, search p95 under 300 ms, on 1M seeded incidents.

## How to run it

```bash
cd apps/api
E2E_DB=datapulse_load uv run python scripts/e2e_db.py                 # fresh migrated database, one admin
LOAD_DB=datapulse_load uv run python scripts/seed_load.py 1000000     # about 20 minutes, 1.5 GB
DATABASE_URL=postgresql+asyncpg://datapulse:datapulse@localhost:5433/datapulse_load \
  uv run uvicorn app.main:app --port 8400 --workers 2
docker run --rm -i --network host -e BASE=http://localhost:8400 -e VUS=200 grafana/k6 run - < ../../infra/load/search.js
```

The mix: 55% text search, 20% filtered list, 15% "seen before" lookup, 10% dashboard. The seed is deliberately harsh:
15 error templates repeated about 67,000 times each, so a single word matches 6% of the table.

## What it found (all fixed, each with a migration or a test)

| Finding | Before | After |
|---|---|---|
| "Seen before" scored every repeat of a failure that happens thousands of times | minutes, never finished | 375 ms p50 (candidates capped at 50 per source; GiST nearest-neighbour index, migration 0013) |
| Global "newest first" list had only a BRIN index on `failed_at` | 1.2 s (full scan) | 31 ms (btree, migration 0014) |
| Text search used one OR over four conditions | 3 to 12 s | 160 to 240 ms (one indexed query per way to match, cut to the page size, then UNION; a probe stops the planner walking the whole index for rare words) |
| Database connection pool: default timeout 30 s | every request hung 30 s under overload | pool of 10+10, fails after 10 s |
| Postgres defaults (128 MB shared buffers, 4 MB work_mem) | lossy bitmaps | 512 MB and 32 MB in compose (prod file sized for 4 GB) |

## Where it stands

One user at a time, 1M incidents, this machine (4 cores, shared with the load generator and the browser):

| Request | p50 | p95 |
|---|---|---|
| Search, newest first | 157 ms | 182 ms |
| Search, by relevance | 195 ms | 239 ms |
| List by pipeline | 28 ms | 39 ms |
| List newest | 31 ms | 36 ms |
| Dashboard summary | 60 ms | 88 ms |
| Seen-before lookup | 375 ms | 425 ms |

**Search meets p95 under 300 ms per request. The 200-user target is not met on this machine.** At 30 users the
machine sustained about 10 requests per second (p95 3.6 s) and at 200 users it queued (p95 above 10 s). Each broad
search costs around 150 ms of database CPU, so 200 users at one request every 1 to 2 seconds (about 100 requests per
second) needs roughly 16 cores of database, or a cheaper query. Do not read the failed 200-user run as a regression:
this host also runs the browser, the load generator and two API workers.

## To close the gap on real hardware

1. Run the same test on the production-size VM with Postgres on its own CPU. Record the result here.
2. If search is still the heaviest request, the cheapest wins are in this order: a result cache of 10 to 30 seconds for
   identical `q` and filters (Redis), `max_parallel_workers_per_gather = 0` for a busy OLTP box, and a read replica.
3. The "seen before" lookup is the most expensive per call; the create form already debounces it.
4. Relevance sort ranks the 1000 most recent matches per source, not every match. Say so if users ask why an old, better
   match is missing from the first page: they can sort by newest or narrow the filters.
