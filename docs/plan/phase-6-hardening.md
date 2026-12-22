# Phase 6: Hardening & go-live
- [ ] Audit log viewer, cause-category admin (ADM-2, 4)
- [ ] k6 load (1M incidents, search p95 < 300 ms), Schemathesis
- [ ] Semgrep, Bandit, Trivy, ZAP
- [ ] Prod Dockerfiles, compose.prod, Caddyfile
- [ ] Runbooks, backup drill
- [ ] Post-MVP bucket: pick items
- [ ] Attachments: ClamAV scan in the worker (`infected` status is reserved) and nightly job that deletes uploads never completed (older than 24 h)
