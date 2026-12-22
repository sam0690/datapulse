// k6 load test: 200 concurrent users on a database seeded with 1M incidents (apps/api/scripts/seed_load.py).
//   docker run --rm --network host -v $PWD/infra/load:/s -e BASE=http://localhost:8400 grafana/k6 run /s/search.js
// PRD §15: search p95 < 300 ms. Thresholds below fail the run if that is missed.
import http from "k6/http";
import { check, sleep } from "k6";

const BASE = __ENV.BASE || "http://localhost:8400";
const VUS = Number(__ENV.VUS || 200); // PRD target is 200; on a laptop start lower to see latency without queueing
const WORDS = ["timeout", "schema", "heap", "deadlock", "permission", "duplicate", "kafka", "snowflake", "dbt", "heartbeat", "relation", "sensor"];
const ERRORS = [
  'relation "stg.orders_20261220" does not exist',
  "connection timed out to warehouse-17.internal:5432 after 3 retries",
  "column customer_id expected bigint but got varchar",
  "OutOfMemoryError: Java heap space in stage 4",
  "Duplicate key value violates unique constraint orders_pkey",
];

export const options = {
  scenarios: {
    users: {
      executor: "ramping-vus",
      stages: [
        { duration: "30s", target: VUS },
        { duration: "2m", target: VUS },
        { duration: "10s", target: 0 },
      ],
    },
  },
  thresholds: {
    "http_req_duration{endpoint:search}": ["p(95)<300"],
    "http_req_duration{endpoint:list}": ["p(95)<300"],
    "http_req_duration{endpoint:similar}": ["p(95)<500"],
    "http_req_duration{endpoint:dashboard}": ["p(95)<500"],
    http_req_failed: ["rate<0.01"],
  },
};

export function setup() {
  const r = http.post(`${BASE}/api/v1/auth/login`, JSON.stringify({ email: "admin@example.com", password: "e2e-password-1" }), { headers: { "Content-Type": "application/json" } });
  check(r, { "logged in": (x) => x.status === 200 });
  const token = r.cookies["dp_access"][0].value;
  const pipelines = http.get(`${BASE}/api/v1/pipelines?limit=50`, { headers: { Cookie: `dp_access=${token}` } }).json("items");
  return { token, pipelines: pipelines.map((p) => p.id) };
}

const pick = (a) => a[Math.floor(Math.random() * a.length)];

export default function (d) {
  const h = { headers: { Cookie: `dp_access=${d.token}`, "Content-Type": "application/json" } };
  const roll = Math.random();
  let res;
  if (roll < 0.55) {
    res = http.get(`${BASE}/api/v1/incidents?q=${pick(WORDS)}&limit=25`, { ...h, tags: { endpoint: "search" } });
  } else if (roll < 0.75) {
    res = http.get(`${BASE}/api/v1/incidents?pipeline_id=${pick(d.pipelines)}&limit=25&sort=newest`, { ...h, tags: { endpoint: "list" } });
  } else if (roll < 0.9) {
    res = http.post(`${BASE}/api/v1/incidents/similar`, JSON.stringify({ pipeline_id: pick(d.pipelines), error_message: pick(ERRORS) }), { ...h, tags: { endpoint: "similar" } });
  } else {
    res = http.get(`${BASE}/api/v1/dashboard/summary`, { ...h, tags: { endpoint: "dashboard" } });
  }
  check(res, { ok: (r) => r.status === 200 });
  sleep(Math.random() * 1.5 + 0.5);
}
