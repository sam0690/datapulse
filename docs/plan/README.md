# DataPulse build plan

PRD: `../datapulse-platform-prd.md`. Tick boxes as tasks finish. Acceptance criteria = PRD IDs.

## Decisions
- Scope: PRD §17 phase order. Post-MVP bucket: email/Slack, SSO, React Flow editor, CSV export, saved filters, @mentions, labels, SLA breach alerts, semantic search.
- Tasks are thin vertical slices: test → migration + API → UI → lint/test → tick.
- Repo: monorepo (§16). pnpm (web), uv + Python 3.12 (api). Compose runs only postgres 16, redis 7, minio, mailpit; web/api run on host.
- Auth v1: FastAPI owns login, JWT in httpOnly cookies. No Auth.js until SSO.
- Jobs: ARQ.
- Frontend: `design-taste-frontend` skill sets design language; shadcn/ui + Tailwind + dnd-kit + Recharts as base. Dense, keyboard-first. No marketing sections.
- Tests: pytest first on rules; RBAC test for every endpoint; one Playwright flow per phase; load/fuzz/ZAP in Phase 6.
- Shifts: 4/day (Night 00-06, Morning 06-12, Afternoon 12-18, Evening 18-24, Asia/Kathmandu), one primary each; handover owned by outgoing primary.
- Boards: seed `DM`, multi-board schema, default workflow only.
- SLA: Appendix A targets as timers only.
- Doc template: DOC-4, fixed order. No incident import; seed synthetic data.
- Deferred: SSO provider, cloud target (Compose + Caddy), Slack vs Teams, orchestrators.

## Phases
- [Phase 0 Foundations](phase-0-foundations.md)
- [Phase 1 Incident Log](phase-1-incidents.md)
- [Phase 2 Recurrence](phase-2-recurrence.md)
- [Phase 3 Task Board](phase-3-tasks.md)
- [Phase 4 Shift Handover](phase-4-handover.md)
- [Phase 4b Pipeline Docs](phase-4b-pipeline-docs.md)
- [Phase 5 Notifications & dashboard](phase-5-notifications-dashboard.md)
- [Phase 6 Hardening](phase-6-hardening.md)
