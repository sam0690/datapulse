# Phase 6: Hardening & go-live
- [x] Audit log viewer, cause-category admin (ADM-2, 4)
- [x] k6 load (1M incidents), Schemathesis. Search p95 < 300 ms per request met; 200 concurrent users NOT met on the dev machine, see docs/perf/load-test-2026-12.md
- [x] Semgrep, Bandit, Trivy (ZAP still to run against staging), see docs/security/review-2026-12.md
- [x] Prod Dockerfiles (both images build), compose.prod, Caddyfile (compose.prod itself not started end to end)
- [x] Runbooks, backup drill (run against dev data)
- [ ] Post-MVP bucket: pick items (waiting on the team)
- [x] Attachments: ClamAV scan in the worker (`infected` status is reserved) and nightly job that deletes uploads never completed (older than 24 h)
