# Phase 0: Foundations
Exit: login works, pipelines CRUD, CI green.
- [x] T0.1 git init, monorepo skeleton, .gitignore, docs/plan
- [x] T0.2 compose (postgres, redis, minio, mailpit) + .env.example
- [ ] T0.3 API skeleton: config, async db, logging, problem+json, /healthz /readyz, ruff/mypy/pytest
- [ ] T0.4 Alembic baseline, extensions, users/roles/teams/refresh_tokens, seed roles + admin
- [ ] T0.5 Auth: login/refresh/logout/me, Argon2id, rotating refresh, cookies (tests first)
- [ ] T0.6 RBAC Policy dependency + role matrix test; users/roles admin endpoints
- [ ] T0.7 Plumbing: key_sequences, If-Match/409 helper, audit log, outbox + ARQ relay, StorageService (MinIO), Idempotency-Key
- [ ] T0.8 Pipelines registry CRUD/archive/search, teams, CSV import (PIP-1, PIP-3, PIP-4)
- [ ] T0.9 Web skeleton + design-taste-frontend tokens, app shell, login page, nav, command palette stub
- [ ] T0.10 Web: login, session middleware, pipelines UI, admin users page
- [ ] T0.11 CI + Playwright: login → create pipeline
