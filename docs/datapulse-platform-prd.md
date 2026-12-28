# PRD: DataPulse

_The data monitoring team's ops platform for pipeline incidents, tasks, shift handover and pipeline docs._

**Version:** 1.1 (draft, adds Pipeline Docs) · **Date:** 2026-12-21 · **Owner:** sammm
**Stack:** Next.js (App Router, TypeScript) · FastAPI (Python 3.12) · PostgreSQL 16 · Redis

---

## Table of contents

1. [Summary](#1-summary)
2. [Problem and goals](#2-problem-and-goals)
3. [Users and roles](#3-users-and-roles)
4. [Scope](#4-scope)
5. [Functional requirements](#5-functional-requirements)
6. [Non-functional requirements](#6-non-functional-requirements)
7. [System architecture](#7-system-architecture)
8. [Database design](#8-database-design)
9. [Search and recurrence detection](#9-search-and-recurrence-detection)
10. [API design](#10-api-design)
11. [Frontend design](#11-frontend-design)
12. [Security](#12-security)
13. [Production architecture](#13-production-architecture)
14. [Observability and operations](#14-observability-and-operations)
15. [Testing and quality](#15-testing-and-quality)
16. [Repository layout](#16-repository-layout)
17. [Delivery plan](#17-delivery-plan)
18. [Success metrics](#18-success-metrics)
19. [Risks and open questions](#19-risks-and-open-questions)
20. [Appendix A: Status and enum reference](#appendix-a-status-and-enum-reference)

---

## 1. Summary

The data monitoring team watches the company's data pipelines. Today, failures, causes and fixes live in chat threads, spreadsheets and people's heads. When a pipeline fails again, nobody can quickly find how it was fixed last time, and shift changes lose context.

**DataPulse** is one internal web app with four modules that share users, pipelines and data:

| Module | What it does |
|---|---|
| **Incident Log** | Record every pipeline failure: when, why, status, who fixed it and how. Search history, detect "seen before" incidents and link them. |
| **Task Board** (Jira-like) | Create, assign and track work (follow-ups, investigations, fixes) on a Kanban board and list. |
| **Shift Handover** | Roster of shifts, an auto-generated handover note at shift end, and acknowledgement by the incoming person with one-click reassignment. |
| **Pipeline Docs** | A generated, versioned document for each pipeline describing its whole flow: sources, stages, transformations, targets, schedule, dependencies, owners, SLAs, known failures and runbook, with a flow diagram. Exportable to Markdown and PDF. |

---

## 2. Problem and goals

### Problems
- Repeated failures are solved from scratch because past fixes can't be found.
- No single record of what failed, when, why and who fixed it.
- Follow-up work after an incident is forgotten.
- Shift changes lose context about what is broken and who owns it.
- No single up-to-date document explains how a pipeline works end to end, so new team members and on-call people can't tell where a failure sits in the flow.
- No metrics on MTTR, failure frequency or top root causes.

### Goals
| # | Goal | Measured by |
|---|---|---|
| G1 | Every pipeline failure is logged with cause and fix | ≥ 95% of resolved incidents have root cause and resolution filled |
| G2 | Recurring failures are recognised and linked | ≥ 70% of repeat failures linked to a prior incident |
| G3 | Faster resolution of known issues | MTTR for recurring incidents down 40% in 3 months |
| G4 | No lost context at shift change | 100% of shifts have an acknowledged handover |
| G5 | Follow-up work is tracked | Every incident with a follow-up has a linked task |
| G6 | Every critical pipeline is documented end to end | 100% of P1/P2 pipelines have a published flow doc reviewed in the last 90 days |

### Non-goals (v1)
- Replacing the pipeline scheduler or monitoring tools (Airflow, dbt, Datadog, etc.).
- **Automatic ingestion from Airflow, dbt or any other tool** (webhooks, API sync, metadata import). In v1 the monitoring team enters pipelines, their descriptions, stages, incidents and docs **manually** in the app. Integrations are listed under "Future" and the design leaves room for them.
- Running or retrying pipelines from the app.
- General-purpose project management for other teams.
- Public or customer-facing status pages.

---

## 3. Users and roles

| Role | Who | Can |
|---|---|---|
| **Viewer** | Stakeholders, other teams | Read incidents, tasks, dashboards |
| **Monitor** | Data monitoring analysts on shift | Create/update incidents, investigate, record root cause and resolution, resolve incidents, create tasks, write and accept handovers, comment |
| **Engineer** | Data engineers who help with complex fixes (optional role) | Everything Monitor can, plus manage pipelines they own |
| **Lead** | Team lead / shift manager | Manage roster and shifts, reassign anything, close/merge incidents, view all reports |
| **Admin** | Platform owner | Manage users, roles, pipelines registry, integrations, settings, audit log |

Permissions are enforced in the API (RBAC), never only in the UI.

### Key user stories
- As a **Monitor**, when a pipeline fails I search by pipeline and error text, see that it happened 3 times before, link the new incident and apply the documented fix.
- As a **Monitor**, I log a new failure in under 60 seconds with pipeline, time and error message.
- As a **Monitor**, I record the root cause and step-by-step resolution so the next person can reuse it.
- As a **Monitor or Engineer**, I create a follow-up task from an incident ("add schema check") and it stays linked.
- As a **Lead**, I assign tasks, see the board, and see who is on shift now.
- As an **outgoing Monitor**, I get a handover pre-filled with open incidents, my tasks and pipeline health, add notes and submit.
- As an **incoming Monitor**, I review the handover, accept it, and open items move to me in one click.
- As a **Lead**, I see MTTR, failing pipelines and top root causes on a dashboard.
- As an **Engineer**, I describe a pipeline's stages once and the app generates a full flow document with a diagram, which I can edit and publish.
- As a **Monitor**, when a pipeline fails I open its doc, see which stage failed, its upstream and downstream dependencies, and the runbook for that stage.
- As a **Lead**, I export a pipeline's doc as PDF or Markdown for audits and onboarding.

---

## 4. Scope

| Area | MVP (v1) | v1.1 | Later |
|---|---|---|---|
| Auth | Email/password + JWT, RBAC | SSO (OIDC: Azure AD / Google / Okta) | SCIM provisioning |
| Pipelines registry | Manual entry: name, description, owner, criticality, schedule | Manual health status, lineage / dependencies view | Health status and pipeline sync from orchestrators |
| Incidents | CRUD, statuses, root cause, resolution, attachments, comments, timeline | Merge duplicates, templates | Postmortem docs |
| Search | Full-text + filters | Fuzzy + fingerprint "similar incidents" panel | Semantic search (pgvector) |
| Recurrence | Manual link to parent incident | Auto-suggest on create, recurrence counts | Auto-link exact fingerprint matches |
| Tasks | CRUD, assign, Kanban, list, comments, link to incident | @mentions, labels, saved filters | Sprints, epics, custom workflows |
| Handover | Shifts, roster, handover form, acknowledge | Auto pre-fill, one-click reassign | Handover quality score |
| Notifications | In-app | Email + Slack | MS Teams, digest emails |
| Integrations | None (all data entered manually) | None | Webhooks from Airflow/dbt to open incidents, two-way Jira sync |
| Dashboard | Open incidents, MTTR, top failing pipelines | Root cause trends, SLA breaches | Custom reports, CSV export |
| Pipeline Docs | Manual stages/steps editor, generated doc + flow diagram, versions, Markdown/PDF export | Visual flow editor, incident overlay per stage, review reminders | Auto-import structure from Airflow/dbt | AI-written summaries, column-level lineage, OpenLineage ingest |

---

## 5. Functional requirements

IDs are referenced in tickets and tests.

### 5.1 Pipelines registry
- **PIP-1** Monitors, Leads and Admins **manually** create, edit and archive pipelines in the app: name (unique), description, owner team, owner (free text; a user's email also links that user), expected duration, SLA, source system, target system, orchestrator (free text, e.g. Airflow, dbt, ADF), external ID (optional, e.g. Airflow DAG id, kept for future integrations), schedule (cron or free text), criticality (P0–P4, P0 is the most urgent), tags. There is no automatic sync from any tool in v1.
- **PIP-4** Optional one-off CSV upload of an existing pipeline list (same fields; the data team's headers `workflow_name`, `priority`, `owner_name`, `scheduler`, `duration_time` also work) to save typing on day one.
- **PIP-2** Pipeline page shows incident history, recurrence counts by cause, open tasks, last known health.
- **PIP-3** Archived pipelines are hidden from pickers but keep their history. Admins can permanently delete a pipeline that has no incidents (test or mistaken entries).

### 5.2 Incident Log
- **INC-1** Create incident with fields:
  - Required: pipeline, title, failed_at, severity, error message.
  - Optional: detected_at (defaults to now), run ID / job URL, environment (prod/staging), affected tables/datasets, impact description, logs (text), attachments.
- **INC-2** Human-readable key per incident, e.g. `INC-1042`.
- **INC-3** Status workflow: `Open → Investigating → Mitigated → Resolved → Closed`, plus `Reopened`. Transitions are validated (see Appendix A). Each change is recorded on the timeline.
- **INC-4** Root cause fields: cause category (enum, admin-extendable), root cause description (rich text/markdown), "why it failed" summary.
- **INC-5** Resolution fields: resolution steps (markdown), resolved_by (user), resolved_at, workaround flag, fix type (rerun, code fix, config change, upstream fix, data patch, other).
- **INC-6** Required on `Resolved`: root cause category, root cause description, resolution steps, resolved_by. API rejects the transition otherwise.
- **INC-7** Assignee (one) and watchers (many).
- **INC-8** Comments (markdown, @mentions), attachments (photos/screenshots and PDFs only: PNG, JPEG, WebP, HEIC, PDF; max 25 MB each; long log text goes in the incident's log field), stored in Backblaze B2, full activity timeline.
- **INC-9** Link incidents: `duplicate_of`, `recurrence_of`, `related_to`, `caused_by`. A recurrence link shows the parent's root cause and resolution inline on the child ("Reuse fix" copies resolution steps as a starting draft).
- **INC-10** Recurrence count per incident family (root + all recurrences) and per pipeline + cause category.
- **INC-11** "Create follow-up task" from an incident creates a linked task.
- **INC-12** Computed durations: time to detect (detected_at − failed_at), time to resolve (resolved_at − detected_at).
- **INC-13** *(Future, not in v1)* Incidents opened automatically from orchestrator webhooks with `source = webhook`, with duplicates in a time window folded into one incident as occurrences. In v1 every incident is logged manually by the monitoring team.

### 5.3 Search and "seen before"
- **SRCH-1** Global search across incidents, tasks and handovers (title, error message, root cause, resolution, comments).
- **SRCH-2** Filters: pipeline, status, severity, cause category, assignee, resolved_by, reporter, date range (failed_at), environment, tags.
- **SRCH-3** Sort by relevance, newest, oldest, severity.
- **SRCH-4** On the create-incident form, as the user picks a pipeline and pastes the error, a **Similar incidents** panel shows the top 5 past matches with score, status, root cause and fix. Actions: "Link as recurrence", "Open".
- **SRCH-5** Exact repeats are detected through an error fingerprint (see §9) and highlighted as "Exact match".
- **SRCH-6** Search response p95 < 300 ms for 1M incidents.

### 5.4 Task Board
- **TSK-1** Tasks have: key (e.g. `DM-142`), title, description (markdown), type (Task, Bug, Investigation, Follow-up, Improvement), priority (Highest…Lowest), status, assignee, reporter, due date, labels, story points (optional), linked pipeline, linked incidents, parent task (subtasks).
- **TSK-2** Default workflow: `To Do → In Progress → In Review → Done`, plus `Blocked` and `Won't Do`. Boards may define custom statuses later (v2).
- **TSK-3** Boards (projects) with their own key prefix, e.g. `DM`, `OPS`. Members per board.
- **TSK-4** Kanban view with drag-and-drop between columns and within column ordering; list view with filters and bulk edit; "My tasks"; saved filters (v1.1).
- **TSK-5** Comments, @mentions, attachments, activity history, watchers.
- **TSK-6** Task links: `blocks`, `is_blocked_by`, `relates_to`, `duplicates`.
- **TSK-7** Live updates: board changes appear to other viewers within 2 s (WebSocket).
- **TSK-8** Overdue tasks are highlighted and included in handovers and notifications.

### 5.5 Shift Handover
- **SHF-1** Lead defines shift templates: name (Morning, Evening, Night), start time, end time, timezone, days of week.
- **SHF-2** Roster: assign users to shift instances (date + template). Mark one person as primary on-call per shift. Calendar view of the roster.
- **SHF-3** "Who is on shift now" shown in the header and via API (for Slack bots).
- **SHF-4** 30 min before shift end, the outgoing person gets a prompt to write the handover.
- **SHF-5** Handover is pre-filled with:
  - Open/investigating incidents (assigned to the outgoing person or unassigned in their scope).
  - In-progress and blocked tasks assigned to them.
  - Pipeline health summary (pipelines with incidents in the last 24 h).
  - Incidents resolved during the shift.
- **SHF-6** Outgoing person adds per-item notes, risks/things to watch, general notes, then submits.
- **SHF-7** Incoming person reviews and either **Accepts** (selected items are reassigned to them in one transaction) or **Requests clarification** (comment thread with the outgoing person; status `Clarification requested`).
- **SHF-8** Handover statuses: `Draft → Submitted → Acknowledged` or `→ Clarification requested → Submitted`. Unacknowledged handovers 30 min after shift start alert the Lead.
- **SHF-9** Searchable handover history by date, shift, person, pipeline.
- **SHF-10** Handover snapshot is immutable after acknowledgement (items store a snapshot of incident/task state at the time).

### 5.6 Pipeline Docs (flow documentation)

Each pipeline gets one living document of its whole flow. The document is **generated** from structured data the team maintains (pipeline, stages, edges, assets) plus live data from the platform (incidents, tasks, owners), and editable free-text sections. Publishing creates an immutable version.

- **DOC-1** **Flow model:** per pipeline, define ordered/graph **stages** (extract, validate, transform, load, publish, quality check, custom). Each stage has: name, type, description, technology (e.g. Spark job, dbt model, SQL, Python task), orchestrator task id, input assets, output assets, owner, expected runtime, retry policy, failure handling, data quality checks, and a stage-level runbook.
- **DOC-2** **Edges:** stages connect with directed edges (DAG). Pipelines can depend on other pipelines (cross-pipeline dependency, e.g. `orders_daily` waits for `customers_sync`).
- **DOC-3** **Data assets:** source and target tables/files/APIs registered as assets (system, name, type, schema link, owner, PII flag). Assets are reused across pipelines so lineage can be shown.
- **DOC-4** **Generated document** has these sections, in order:
  1. Overview: purpose, business owner, technical owner, criticality, SLA (data-ready-by time), schedule, orchestrator, environment(s).
  2. Flow diagram: auto-rendered DAG of stages and upstream/downstream pipelines.
  3. Sources: each input asset with system, format, frequency, contact.
  4. Stage-by-stage walkthrough: for every stage, what it does, inputs → outputs, logic/transformations, tech, expected runtime, retries, quality checks.
  5. Targets and consumers: output assets and the dashboards/teams that use them.
  6. Dependencies: upstream pipelines, downstream pipelines, external systems, credentials/secrets used (names only, never values).
  7. Data quality and monitoring: checks, alerts, where to look (log/dashboard links).
  8. Failure history: auto-generated from incidents (counts per stage and cause, last 5 incidents with root cause and fix, recurrence families).
  9. Runbook: known failure modes and fixes (pulled from recurring incidents' resolutions plus manual entries), escalation contacts.
  10. Open work: linked open tasks.
  11. Change log: version history with author and summary.
- **DOC-5** **Editor:** a form for structured fields plus a markdown editor for narrative sections; live preview of the generated doc side by side.
- **DOC-6** **Visual flow editor** (v1.1): drag stages and draw edges on a canvas (React Flow); the diagram in the doc is rendered from the same data, so the doc and diagram never drift.
- **DOC-7** **Versioning:** states `Draft → In review → Published`. Publishing snapshots the full rendered doc (JSON + rendered markdown) as version N. Diff between versions. Engineers/Leads publish; Monitors can suggest edits (draft).
- **DOC-8** **Export:** Markdown, PDF and HTML download of any version; Mermaid source of the diagram included in the Markdown export.
- **DOC-9** *(Future, not in v1)* Auto-import of stage structure from Airflow or dbt. In v1 the monitoring team enters stages, edges and assets manually.
- **DOC-10** **Incident overlay:** incidents can optionally record the failed stage (`stage_id`). The doc diagram colors stages by failure count over the last 90 days, and the incident page links to "this stage in the pipeline doc".
- **DOC-11** **Freshness:** each doc has a review interval (default 90 days). Overdue reviews notify the technical owner and show a "Needs review" badge.
- **DOC-12** **Search:** pipeline docs are included in global search (stage names, descriptions, runbook text, asset names).
- **DOC-13** **AI summary** (v2, optional): generate a plain-language overview and runbook suggestions from the structured data and incident history, always saved as a draft for human review.

### 5.7 Notifications
- **NTF-1** In-app notification center (unread count, mark read).
- **NTF-2** Triggers: assigned to you, mentioned, status change on watched item, handover submitted to you, handover not acknowledged, P1 incident created, task overdue, pipeline doc review due, doc submitted for review.
- **NTF-3** Channels: in-app (v1), email and Slack (v1.1). Per-user preferences per trigger and channel.
- **NTF-4** Delivered asynchronously via a worker queue with retries.

### 5.8 Dashboard and reports
- **DSH-1** Cards: open incidents by severity, incidents today/7d/30d, MTTR (overall and per pipeline), MTTD, recurring incident rate.
- **DSH-2** Charts: top 10 failing pipelines, top root cause categories, incidents over time, tasks by status, overdue tasks.
- **DSH-3** Filters: date range, pipeline, team.
- **DSH-4** CSV export of incident and task lists (v1.1).

### 5.9 Admin
- **ADM-1** User management: invite, deactivate, assign roles.
- **ADM-2** Manage enums: cause categories, labels, severities' SLA targets.
- **ADM-3** Integrations: Slack workspace/channel and email settings. (Webhook tokens come later with orchestrator integrations.)
- **ADM-4** Audit log viewer (who did what, when, before/after values).

---

## 6. Non-functional requirements

| Category | Requirement |
|---|---|
| Performance | API p95 < 200 ms for reads, < 400 ms for writes; search p95 < 300 ms; page LCP < 2.5 s |
| Scale (design target) | 200 concurrent users, 1M incidents, 5M comments |
| Availability | 99.9% monthly for production; planned maintenance outside shift peaks |
| Durability | RPO ≤ 5 min (WAL archiving / PITR), RTO ≤ 1 h |
| Security | OWASP ASVS L2, TLS everywhere, encryption at rest, RBAC, audit log, SSO |
| Data retention | Incidents/tasks kept indefinitely; audit log 2 years; attachments 2 years (configurable) |
| Accessibility | WCAG 2.1 AA |
| Browser support | Latest 2 versions of Chrome, Edge, Firefox, Safari |
| Time | All timestamps stored in UTC (`timestamptz`); UI shows user's timezone |
| Observability | Structured logs, metrics, traces, error tracking, alerting (see §14) |

---

## 7. System architecture

### 7.1 Logical architecture

```
                 ┌──────────────────────────────────────────────────┐
  Users ───────► │  Next.js (App Router, SSR + client components)   │
 (browser)       │  - Incident pages, Search, Kanban, Handover, Dash │
                 │  - Auth.js session (OIDC / credentials)           │
                 └───────────────┬──────────────────────────────────┘
                                 │ HTTPS (REST JSON) + WebSocket
                 ┌───────────────▼──────────────────────────────────┐
                 │  FastAPI (ASGI, Uvicorn/Gunicorn)                 │
                 │  Routers: auth, users, pipelines, incidents,      │
                 │  search, tasks, boards, shifts, handovers,        │
                 │  notifications, dashboard, pipeline_docs, admin   │
                 │  Services → Repositories (SQLAlchemy 2 async)     │
                 └──────┬─────────────┬───────────────┬─────────────┘
                        │             │               │
              ┌─────────▼───┐  ┌──────▼──────┐  ┌─────▼──────────────┐
              │ PostgreSQL  │  │   Redis     │  │ Backblaze B2       │
              │ + pg_trgm   │  │ queue,cache │  │ attachments        │
              │ + tsvector  │  │ pub/sub, RL │  └────────────────────┘
              │ (+pgvector) │  └──────┬──────┘
              └─────────────┘         │
                              ┌───────▼────────────┐
                              │ Worker (ARQ/Celery)│──► Slack / Email (SMTP/SES)
                              │ notifications,     │
                              │ scheduled jobs,    │
                              │ embeddings (later) │
                              └────────────────────┘
```

### 7.2 Component responsibilities

| Component | Tech | Responsibility |
|---|---|---|
| Web | Next.js 15+, TypeScript, Tailwind, shadcn/ui, TanStack Query, React Hook Form + Zod, dnd-kit (Kanban), Recharts | UI, SSR for first paint, session cookie handling, calling API |
| API | FastAPI, Pydantic v2, SQLAlchemy 2 (async, asyncpg), Alembic | Business logic, validation, RBAC, search, WebSockets |
| Worker | ARQ (Redis-based, async) or Celery | Notifications, handover reminders, SLA checks, PDF export, embeddings (later) |
| Scheduler | ARQ cron / Celery beat | Shift-end reminders, unacknowledged handover alerts, overdue task checks |
| DB | PostgreSQL 16 | System of record, FTS, trigram, (pgvector later) |
| Cache/queue | Redis 7 | Job queue, WebSocket fan-out pub/sub, rate limiting, short-lived caches |
| Files | Backblaze B2 (private bucket, S3-compatible API; MinIO in local dev) | Photo and PDF attachments, PDF doc exports, via pre-signed URLs |

### 7.3 Key design decisions

1. **Modular monolith, not microservices.** One FastAPI service with clear module boundaries (`incidents`, `tasks`, `shifts`, …). One team, one DB, shared entities (users, pipelines). Can split later if a module needs independent scaling.
2. **Postgres for search** (tsvector + pg_trgm) instead of Elasticsearch. Fewer moving parts; adequate for millions of rows. Add OpenSearch only if relevance/scale demands it.
3. **Backend is the source of truth for auth.** Next.js uses Auth.js for login UX; the API validates JWTs (or OIDC tokens) and enforces RBAC on every request.
4. **Async everywhere in the API** (asyncpg) for WebSocket and I/O-heavy endpoints.
5. **Outbox pattern** for side effects: writes insert into `outbox_events` in the same transaction; the worker publishes notifications. Guarantees no lost notifications.
6. **Soft delete** for business entities (`deleted_at`), hard delete only via admin data retention jobs, or by an Admin for incidents and pipelines created by mistake (audited).
7. **Optimistic concurrency** using a `version` column on incidents, tasks and handovers to prevent lost updates (HTTP `If-Match` / 409 on conflict).

### 7.4 Request flow: create incident with recurrence check

```
User types error in form
   └─► (debounced 400ms) POST /api/v1/incidents/similar {pipeline_id, error_message}
         └─► API: normalize text → fingerprint → SQL: exact fingerprint match
                 UNION trigram/FTS ranked matches (same pipeline boosted)
         ◄── top 5 matches with score, root cause, resolution
User clicks "Link as recurrence of INC-1001" and Save
   └─► POST /api/v1/incidents {…, recurrence_of: "INC-1001"}
         └─► Transaction: insert incident, insert incident_link, insert
             timeline event, update family recurrence_count, insert outbox event
         ◄── 201 Created
Worker picks outbox event → notifies watchers of INC-1001 + Slack (if P1)
```

### 7.5 Request flow: shift handover

```
Scheduler (shift_end - 30min) → enqueue "handover_prompt" for outgoing user
Outgoing user opens /handovers/new → GET /api/v1/handovers/draft?shift_instance_id=…
   └─► API builds draft from open incidents, tasks, pipeline health (snapshot)
User edits notes → PUT /handovers/{id} → POST /handovers/{id}/submit
Incoming user → POST /handovers/{id}/acknowledge {reassign_item_ids: [...]}
   └─► Transaction: reassign incidents/tasks, mark items accepted,
       status=Acknowledged, timeline + audit, outbox events
If not acknowledged by shift_start + 30min → alert Lead
```

---

## 8. Database design

PostgreSQL 16. Conventions:
- Primary keys: `uuid` (UUIDv7 generated in app for index locality). Human keys (`INC-1042`, `DM-142`) stored separately.
- All tables have `created_at`, `updated_at timestamptz NOT NULL DEFAULT now()`. Business tables add `created_by`, `deleted_at`, `version int`.
- Enums implemented as Postgres `ENUM` types for fixed sets, lookup tables for admin-extendable sets (e.g. cause categories).
- Extensions: `pg_trgm`, `citext`, `unaccent`, later `vector`.

### 8.1 Entity relationship overview

```
users ─┬─< user_roles >── roles
       ├─< team_members >── teams ──< pipelines
       │
pipelines ──< incidents ──< incident_comments
                 │    ├──< incident_events (timeline)
                 │    ├──< incident_occurrences
                 │    ├──< attachments (polymorphic)
                 │    ├──< incident_watchers >── users
                 │    └──< incident_links (from/to incidents)
                 │
                 └──< task_incident_links >── tasks
boards ──< tasks ──< task_comments, task_events, task_links, task_watchers, task_labels
shift_templates ──< shift_instances ──< shift_assignments >── users
shift_instances ──< handovers ──< handover_items (→ incident | task | pipeline)
pipelines ──< pipeline_stages ──< stage_edges ; stage_assets >── data_assets
pipelines ──< pipeline_dependencies ; pipeline_docs ──< pipeline_doc_versions
incidents.stage_id ──> pipeline_stages
users ──< notifications ; notification_preferences
outbox_events ; audit_log ; key_sequences   (webhook_tokens, webhook_events: future)
```

### 8.2 Identity and access

```sql
CREATE TABLE users (
  id              uuid PRIMARY KEY,
  email           citext UNIQUE NOT NULL,
  full_name       text NOT NULL,
  password_hash   text,                 -- null when SSO-only
  auth_provider   text NOT NULL DEFAULT 'local',  -- local | oidc
  external_id     text,                 -- OIDC subject
  timezone        text NOT NULL DEFAULT 'UTC',
  avatar_url      text,
  is_active       boolean NOT NULL DEFAULT true,
  last_login_at   timestamptz,
  created_at      timestamptz NOT NULL DEFAULT now(),
  updated_at      timestamptz NOT NULL DEFAULT now(),
  UNIQUE (auth_provider, external_id)
);

CREATE TABLE roles (
  id    smallint PRIMARY KEY,
  name  text UNIQUE NOT NULL           -- viewer, monitor, engineer, lead, admin
);

CREATE TABLE user_roles (
  user_id uuid REFERENCES users(id) ON DELETE CASCADE,
  role_id smallint REFERENCES roles(id),
  PRIMARY KEY (user_id, role_id)
);

CREATE TABLE teams (
  id uuid PRIMARY KEY, name text UNIQUE NOT NULL, slack_channel text,
  created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE team_members (
  team_id uuid REFERENCES teams(id) ON DELETE CASCADE,
  user_id uuid REFERENCES users(id) ON DELETE CASCADE,
  PRIMARY KEY (team_id, user_id)
);

CREATE TABLE refresh_tokens (
  id uuid PRIMARY KEY, user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  token_hash text NOT NULL UNIQUE, expires_at timestamptz NOT NULL,
  revoked_at timestamptz, user_agent text, ip inet,
  created_at timestamptz NOT NULL DEFAULT now()
);
```

### 8.3 Pipelines

```sql
CREATE TYPE criticality AS ENUM ('P0','P1','P2','P3','P4');
CREATE TYPE pipeline_health AS ENUM ('healthy','degraded','failing','unknown');

CREATE TABLE pipelines (
  id              uuid PRIMARY KEY,
  name            text NOT NULL,
  slug            text NOT NULL UNIQUE,
  description     text,
  owner_team_id   uuid REFERENCES teams(id),
  owner           text,                -- free text; owners often have no account
  owner_user_id   uuid REFERENCES users(id),
  orchestrator    text,                -- airflow | dbt | adf | glue | custom
  external_id     text,                -- e.g. Airflow dag_id
  source_system   text,
  target_system   text,
  schedule        text,                -- cron expression / free text
  expected_duration text,
  sla             text,
  criticality     criticality NOT NULL DEFAULT 'P3',
  health          pipeline_health NOT NULL DEFAULT 'unknown',
  health_updated_at timestamptz,
  tags            text[] NOT NULL DEFAULT '{}',
  archived_at     timestamptz,
  created_by      uuid REFERENCES users(id),
  created_at      timestamptz NOT NULL DEFAULT now(),
  updated_at      timestamptz NOT NULL DEFAULT now(),
  UNIQUE (orchestrator, external_id)
);
CREATE INDEX ix_pipelines_name_trgm ON pipelines USING gin (name gin_trgm_ops);
CREATE INDEX ix_pipelines_tags ON pipelines USING gin (tags);
```

### 8.4 Incidents

```sql
CREATE TYPE incident_status   AS ENUM ('open','investigating','mitigated','resolved','closed','reopened');
CREATE TYPE incident_severity AS ENUM ('sev1','sev2','sev3','sev4');
CREATE TYPE incident_source   AS ENUM ('manual','csv_import','webhook');  -- v1 uses manual / csv_import only
CREATE TYPE fix_type          AS ENUM ('rerun','code_fix','config_change','upstream_fix','data_patch','infra','other');
CREATE TYPE environment       AS ENUM ('prod','staging','dev');

CREATE TABLE cause_categories (         -- admin-extendable
  id          smallserial PRIMARY KEY,
  name        text UNIQUE NOT NULL,      -- schema_change, source_unavailable, timeout,
                                         -- bad_data, infra, credentials, code_bug,
                                         -- dependency_failure, resource_limit, unknown
  description text,
  is_active   boolean NOT NULL DEFAULT true
);

CREATE TABLE key_sequences (            -- human-readable key counters
  scope     text PRIMARY KEY,            -- 'INC', 'DM', 'OPS', 'HO'
  next_val  bigint NOT NULL DEFAULT 1
);

CREATE TABLE incidents (
  id                  uuid PRIMARY KEY,
  key                 text NOT NULL UNIQUE,          -- INC-1042
  pipeline_id         uuid NOT NULL REFERENCES pipelines(id),
  title               text NOT NULL,
  status              incident_status NOT NULL DEFAULT 'open',
  severity            incident_severity NOT NULL,
  environment         environment NOT NULL DEFAULT 'prod',
  source              incident_source NOT NULL DEFAULT 'manual',

  failed_at           timestamptz NOT NULL,           -- when the pipeline failed
  detected_at         timestamptz NOT NULL DEFAULT now(),
  acknowledged_at     timestamptz,
  mitigated_at        timestamptz,
  resolved_at         timestamptz,
  closed_at           timestamptz,

  run_id              text,                           -- orchestrator run id
  run_url             text,
  error_message       text NOT NULL,
  error_log           text,                           -- longer log excerpt (cap 1 MB)
  error_fingerprint   char(64),                       -- sha256 of normalized error
  affected_assets     text[] NOT NULL DEFAULT '{}',   -- tables / datasets
  impact              text,

  cause_category_id   smallint REFERENCES cause_categories(id),
  root_cause          text,                           -- markdown
  failure_reason      text,                           -- short "why it failed"
  resolution          text,                           -- markdown steps
  fix_type            fix_type,
  is_workaround       boolean NOT NULL DEFAULT false,

  reporter_id         uuid NOT NULL REFERENCES users(id),
  assignee_id         uuid REFERENCES users(id),
  resolved_by_id      uuid REFERENCES users(id),

  family_root_id      uuid REFERENCES incidents(id),  -- root of recurrence chain (self if root)
  occurrence_count    int NOT NULL DEFAULT 1,         -- manual "happened again" count
  tags                text[] NOT NULL DEFAULT '{}',

  search_vector       tsvector GENERATED ALWAYS AS (
                        setweight(to_tsvector('english', coalesce(title,'')), 'A') ||
                        setweight(to_tsvector('english', coalesce(error_message,'')), 'A') ||
                        setweight(to_tsvector('english', coalesce(root_cause,'')), 'B') ||
                        setweight(to_tsvector('english', coalesce(failure_reason,'')), 'B') ||
                        setweight(to_tsvector('english', coalesce(resolution,'')), 'C')
                      ) STORED,
  -- embedding        vector(1024),                   -- v2 semantic search

  version             int NOT NULL DEFAULT 1,
  deleted_at          timestamptz,
  created_at          timestamptz NOT NULL DEFAULT now(),
  updated_at          timestamptz NOT NULL DEFAULT now(),

  CONSTRAINT ck_resolved_fields CHECK (
    status NOT IN ('resolved','closed') OR
    (cause_category_id IS NOT NULL AND root_cause IS NOT NULL
     AND resolution IS NOT NULL AND resolved_by_id IS NOT NULL AND resolved_at IS NOT NULL)
  ),
  CONSTRAINT ck_times CHECK (detected_at >= failed_at - interval '1 day')
);

CREATE INDEX ix_inc_pipeline_failed   ON incidents (pipeline_id, failed_at DESC) WHERE deleted_at IS NULL;
CREATE INDEX ix_inc_status            ON incidents (status) WHERE deleted_at IS NULL AND status NOT IN ('closed');
CREATE INDEX ix_inc_assignee_open     ON incidents (assignee_id) WHERE status IN ('open','investigating','reopened');
CREATE INDEX ix_inc_fingerprint       ON incidents (error_fingerprint, pipeline_id);
CREATE INDEX ix_inc_family            ON incidents (family_root_id);
CREATE INDEX ix_inc_cause             ON incidents (cause_category_id, failed_at DESC);
CREATE INDEX ix_inc_search            ON incidents USING gin (search_vector);
CREATE INDEX ix_inc_error_trgm        ON incidents USING gin (error_message gin_trgm_ops);
CREATE INDEX ix_inc_title_trgm        ON incidents USING gin (title gin_trgm_ops);
CREATE INDEX ix_inc_failed_brin       ON incidents USING brin (failed_at);

CREATE TYPE incident_link_type AS ENUM ('recurrence_of','duplicate_of','related_to','caused_by');

CREATE TABLE incident_links (
  id              uuid PRIMARY KEY,
  from_incident_id uuid NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,  -- the new one
  to_incident_id   uuid NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,  -- the earlier one
  link_type       incident_link_type NOT NULL,
  similarity_score real,              -- score shown when linked (for tuning)
  created_by      uuid REFERENCES users(id),
  created_at      timestamptz NOT NULL DEFAULT now(),
  UNIQUE (from_incident_id, to_incident_id, link_type),
  CHECK (from_incident_id <> to_incident_id)
);
CREATE INDEX ix_inc_links_to ON incident_links (to_incident_id);

CREATE TABLE incident_occurrences (   -- extra failure times logged on the same open incident (manual "+1 occurrence")
  id           uuid PRIMARY KEY,
  incident_id  uuid NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
  occurred_at  timestamptz NOT NULL,
  run_id       text,
  payload      jsonb,
  created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_inc_occ ON incident_occurrences (incident_id, occurred_at DESC);

CREATE TABLE incident_comments (
  id          uuid PRIMARY KEY,
  incident_id uuid NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
  author_id   uuid NOT NULL REFERENCES users(id),
  body        text NOT NULL,          -- markdown
  edited_at   timestamptz,
  deleted_at  timestamptz,
  created_at  timestamptz NOT NULL DEFAULT now(),
  search_vector tsvector GENERATED ALWAYS AS (to_tsvector('english', body)) STORED
);
CREATE INDEX ix_inc_comments ON incident_comments (incident_id, created_at);
CREATE INDEX ix_inc_comments_search ON incident_comments USING gin (search_vector);

CREATE TABLE incident_events (         -- timeline: status changes, field edits, links, comments
  id          bigserial PRIMARY KEY,
  incident_id uuid NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
  actor_id    uuid REFERENCES users(id),   -- null = system
  event_type  text NOT NULL,               -- status_changed, assigned, field_updated, linked, ...
  data        jsonb NOT NULL DEFAULT '{}', -- {"from":"open","to":"investigating"}
  created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_inc_events ON incident_events (incident_id, created_at);

CREATE TABLE incident_watchers (
  incident_id uuid REFERENCES incidents(id) ON DELETE CASCADE,
  user_id     uuid REFERENCES users(id) ON DELETE CASCADE,
  PRIMARY KEY (incident_id, user_id)
);
```

### 8.5 Tasks (Jira-like)

```sql
CREATE TYPE task_type     AS ENUM ('task','bug','investigation','follow_up','improvement');
CREATE TYPE task_priority AS ENUM ('highest','high','medium','low','lowest');
CREATE TYPE task_link_type AS ENUM ('blocks','relates_to','duplicates');

CREATE TABLE boards (
  id          uuid PRIMARY KEY,
  key_prefix  text NOT NULL UNIQUE,      -- DM, OPS
  name        text NOT NULL,
  description text,
  owner_team_id uuid REFERENCES teams(id),
  archived_at timestamptz,
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE board_statuses (           -- columns; seeded with default workflow
  id          uuid PRIMARY KEY,
  board_id    uuid NOT NULL REFERENCES boards(id) ON DELETE CASCADE,
  name        text NOT NULL,             -- To Do, In Progress, In Review, Blocked, Done, Won't Do
  category    text NOT NULL,             -- todo | in_progress | done  (for metrics)
  position    int NOT NULL,
  wip_limit   int,
  UNIQUE (board_id, name)
);

CREATE TABLE board_transitions (        -- allowed moves (empty = any)
  board_id       uuid REFERENCES boards(id) ON DELETE CASCADE,
  from_status_id uuid REFERENCES board_statuses(id) ON DELETE CASCADE,
  to_status_id   uuid REFERENCES board_statuses(id) ON DELETE CASCADE,
  PRIMARY KEY (from_status_id, to_status_id)
);

CREATE TABLE board_members (
  board_id uuid REFERENCES boards(id) ON DELETE CASCADE,
  user_id  uuid REFERENCES users(id) ON DELETE CASCADE,
  PRIMARY KEY (board_id, user_id)
);

CREATE TABLE tasks (
  id            uuid PRIMARY KEY,
  board_id      uuid NOT NULL REFERENCES boards(id),
  key           text NOT NULL UNIQUE,        -- DM-142
  title         text NOT NULL,
  description   text,
  type          task_type NOT NULL DEFAULT 'task',
  priority      task_priority NOT NULL DEFAULT 'medium',
  status_id     uuid NOT NULL REFERENCES board_statuses(id),
  rank          text NOT NULL,               -- LexoRank-style string for ordering within column
  assignee_id   uuid REFERENCES users(id),
  reporter_id   uuid NOT NULL REFERENCES users(id),
  parent_id     uuid REFERENCES tasks(id),   -- subtasks
  pipeline_id   uuid REFERENCES pipelines(id),
  due_date      date,
  story_points  numeric(4,1),
  started_at    timestamptz,
  completed_at  timestamptz,
  search_vector tsvector GENERATED ALWAYS AS (
                  setweight(to_tsvector('english', coalesce(title,'')), 'A') ||
                  setweight(to_tsvector('english', coalesce(description,'')), 'B')
                ) STORED,
  version       int NOT NULL DEFAULT 1,
  deleted_at    timestamptz,
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_tasks_board_status_rank ON tasks (board_id, status_id, rank) WHERE deleted_at IS NULL;
CREATE INDEX ix_tasks_assignee   ON tasks (assignee_id, status_id) WHERE deleted_at IS NULL;
CREATE INDEX ix_tasks_due        ON tasks (due_date) WHERE completed_at IS NULL AND deleted_at IS NULL;
CREATE INDEX ix_tasks_pipeline   ON tasks (pipeline_id);
CREATE INDEX ix_tasks_search     ON tasks USING gin (search_vector);
CREATE INDEX ix_tasks_title_trgm ON tasks USING gin (title gin_trgm_ops);

CREATE TABLE labels (
  id uuid PRIMARY KEY, board_id uuid REFERENCES boards(id) ON DELETE CASCADE,
  name text NOT NULL, color text NOT NULL DEFAULT '#888888', UNIQUE (board_id, name)
);
CREATE TABLE task_labels (
  task_id uuid REFERENCES tasks(id) ON DELETE CASCADE,
  label_id uuid REFERENCES labels(id) ON DELETE CASCADE,
  PRIMARY KEY (task_id, label_id)
);

CREATE TABLE task_links (
  id uuid PRIMARY KEY,
  from_task_id uuid NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
  to_task_id   uuid NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
  link_type    task_link_type NOT NULL,
  created_by   uuid REFERENCES users(id),
  created_at   timestamptz NOT NULL DEFAULT now(),
  UNIQUE (from_task_id, to_task_id, link_type),
  CHECK (from_task_id <> to_task_id)
);

CREATE TABLE task_incident_links (
  task_id     uuid REFERENCES tasks(id) ON DELETE CASCADE,
  incident_id uuid REFERENCES incidents(id) ON DELETE CASCADE,
  created_by  uuid REFERENCES users(id),
  created_at  timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (task_id, incident_id)
);

CREATE TABLE task_comments (
  id uuid PRIMARY KEY,
  task_id uuid NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
  author_id uuid NOT NULL REFERENCES users(id),
  body text NOT NULL, edited_at timestamptz, deleted_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_task_comments ON task_comments (task_id, created_at);

CREATE TABLE task_events (
  id bigserial PRIMARY KEY,
  task_id uuid NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
  actor_id uuid REFERENCES users(id),
  event_type text NOT NULL, data jsonb NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_task_events ON task_events (task_id, created_at);

CREATE TABLE task_watchers (
  task_id uuid REFERENCES tasks(id) ON DELETE CASCADE,
  user_id uuid REFERENCES users(id) ON DELETE CASCADE,
  PRIMARY KEY (task_id, user_id)
);
```

### 8.6 Shifts and handover

```sql
CREATE TYPE handover_status AS ENUM ('draft','submitted','clarification_requested','acknowledged');
CREATE TYPE handover_item_type AS ENUM ('incident','task','pipeline','note');
CREATE TYPE handover_item_state AS ENUM ('pending','accepted','declined');

CREATE TABLE shift_templates (
  id          uuid PRIMARY KEY,
  team_id     uuid REFERENCES teams(id),
  name        text NOT NULL,            -- Morning, Evening, Night
  start_time  time NOT NULL,
  end_time    time NOT NULL,            -- may be < start_time (overnight)
  timezone    text NOT NULL,            -- IANA, e.g. Asia/Kathmandu
  days_of_week smallint[] NOT NULL DEFAULT '{1,2,3,4,5,6,7}',
  is_active   boolean NOT NULL DEFAULT true,
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE shift_instances (          -- a concrete shift on a date (materialized ahead by a job)
  id          uuid PRIMARY KEY,
  template_id uuid NOT NULL REFERENCES shift_templates(id),
  starts_at   timestamptz NOT NULL,
  ends_at     timestamptz NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now(),
  UNIQUE (template_id, starts_at),
  CHECK (ends_at > starts_at)
);
CREATE INDEX ix_shift_inst_time ON shift_instances USING gist (tstzrange(starts_at, ends_at));

CREATE TABLE shift_assignments (
  shift_instance_id uuid REFERENCES shift_instances(id) ON DELETE CASCADE,
  user_id           uuid REFERENCES users(id),
  is_primary        boolean NOT NULL DEFAULT false,   -- primary on-call
  created_at        timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (shift_instance_id, user_id)
);
CREATE UNIQUE INDEX ux_one_primary ON shift_assignments (shift_instance_id) WHERE is_primary;

CREATE TABLE handovers (
  id                    uuid PRIMARY KEY,
  key                   text NOT NULL UNIQUE,     -- HO-2026-12-21-NIGHT
  from_shift_id         uuid NOT NULL REFERENCES shift_instances(id),
  to_shift_id           uuid REFERENCES shift_instances(id),
  from_user_id          uuid NOT NULL REFERENCES users(id),
  to_user_id            uuid REFERENCES users(id),
  status                handover_status NOT NULL DEFAULT 'draft',
  summary               text,                     -- general notes
  risks                 text,                     -- things to watch
  pipeline_health_snapshot jsonb NOT NULL DEFAULT '[]',
  submitted_at          timestamptz,
  acknowledged_at       timestamptz,
  acknowledged_by_id    uuid REFERENCES users(id),
  version               int NOT NULL DEFAULT 1,
  created_at            timestamptz NOT NULL DEFAULT now(),
  updated_at            timestamptz NOT NULL DEFAULT now(),
  search_vector tsvector GENERATED ALWAYS AS (
    to_tsvector('english', coalesce(summary,'') || ' ' || coalesce(risks,''))
  ) STORED,
  UNIQUE (from_shift_id, from_user_id)
);
CREATE INDEX ix_handovers_to_user ON handovers (to_user_id, status);
CREATE INDEX ix_handovers_search  ON handovers USING gin (search_vector);

CREATE TABLE handover_items (
  id           uuid PRIMARY KEY,
  handover_id  uuid NOT NULL REFERENCES handovers(id) ON DELETE CASCADE,
  item_type    handover_item_type NOT NULL,
  incident_id  uuid REFERENCES incidents(id),
  task_id      uuid REFERENCES tasks(id),
  pipeline_id  uuid REFERENCES pipelines(id),
  snapshot     jsonb NOT NULL DEFAULT '{}',   -- status/title/assignee at handover time
  note         text,
  reassign     boolean NOT NULL DEFAULT true, -- reassign on accept
  state        handover_item_state NOT NULL DEFAULT 'pending',
  position     int NOT NULL DEFAULT 0,
  CHECK (
    (item_type = 'incident' AND incident_id IS NOT NULL) OR
    (item_type = 'task'     AND task_id     IS NOT NULL) OR
    (item_type = 'pipeline' AND pipeline_id IS NOT NULL) OR
    (item_type = 'note')
  )
);
CREATE INDEX ix_handover_items ON handover_items (handover_id, position);

CREATE TABLE handover_comments (
  id uuid PRIMARY KEY,
  handover_id uuid NOT NULL REFERENCES handovers(id) ON DELETE CASCADE,
  author_id uuid NOT NULL REFERENCES users(id),
  body text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
```

### 8.7 Pipeline documentation

```sql
CREATE TYPE stage_type   AS ENUM ('extract','validate','transform','load','publish','quality_check','notify','custom');
CREATE TYPE asset_type   AS ENUM ('table','view','file','topic','api','dashboard','model','other');
CREATE TYPE doc_status   AS ENUM ('draft','in_review','published');
CREATE TYPE asset_role   AS ENUM ('input','output');

CREATE TABLE data_assets (               -- reusable sources/targets for lineage
  id            uuid PRIMARY KEY,
  system        text NOT NULL,           -- snowflake, postgres-prod, s3, salesforce
  name          text NOT NULL,           -- analytics.orders, s3://bucket/path/
  asset_type    asset_type NOT NULL,
  description   text,
  owner_team_id uuid REFERENCES teams(id),
  contains_pii  boolean NOT NULL DEFAULT false,
  schema_url    text,
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now(),
  UNIQUE (system, name)
);
CREATE INDEX ix_assets_name_trgm ON data_assets USING gin (name gin_trgm_ops);

CREATE TABLE pipeline_stages (
  id                 uuid PRIMARY KEY,
  pipeline_id        uuid NOT NULL REFERENCES pipelines(id) ON DELETE CASCADE,
  name               text NOT NULL,
  stage_type         stage_type NOT NULL DEFAULT 'custom',
  position           int NOT NULL DEFAULT 0,      -- display order
  description        text,                         -- markdown: logic / transformations
  technology         text,                         -- dbt model, Spark, SQL, Python
  orchestrator_task_id text,                       -- Airflow task_id / dbt unique_id
  owner_user_id      uuid REFERENCES users(id),
  expected_runtime_s int,
  retry_policy       text,
  failure_handling   text,
  quality_checks     jsonb NOT NULL DEFAULT '[]',  -- [{name, rule, severity}]
  runbook            text,                         -- markdown
  canvas_x           real, canvas_y real,          -- flow editor layout
  created_at         timestamptz NOT NULL DEFAULT now(),
  updated_at         timestamptz NOT NULL DEFAULT now(),
  UNIQUE (pipeline_id, name)
);

CREATE TABLE stage_edges (               -- DAG inside a pipeline
  from_stage_id uuid REFERENCES pipeline_stages(id) ON DELETE CASCADE,
  to_stage_id   uuid REFERENCES pipeline_stages(id) ON DELETE CASCADE,
  PRIMARY KEY (from_stage_id, to_stage_id),
  CHECK (from_stage_id <> to_stage_id)   -- cycle check done in service layer
);

CREATE TABLE stage_assets (
  stage_id uuid REFERENCES pipeline_stages(id) ON DELETE CASCADE,
  asset_id uuid REFERENCES data_assets(id),
  role     asset_role NOT NULL,
  PRIMARY KEY (stage_id, asset_id, role)
);

CREATE TABLE pipeline_dependencies (     -- cross-pipeline DAG
  upstream_pipeline_id   uuid REFERENCES pipelines(id) ON DELETE CASCADE,
  downstream_pipeline_id uuid REFERENCES pipelines(id) ON DELETE CASCADE,
  dependency_type        text NOT NULL DEFAULT 'data',  -- data | schedule | sensor
  PRIMARY KEY (upstream_pipeline_id, downstream_pipeline_id),
  CHECK (upstream_pipeline_id <> downstream_pipeline_id)
);

CREATE TABLE pipeline_docs (             -- one living doc per pipeline
  id                 uuid PRIMARY KEY,
  pipeline_id        uuid NOT NULL UNIQUE REFERENCES pipelines(id) ON DELETE CASCADE,
  status             doc_status NOT NULL DEFAULT 'draft',
  purpose            text,                -- markdown narrative sections
  business_owner     text,
  sla_ready_by       time,                -- data ready by (pipeline timezone)
  sla_timezone       text,
  consumers          text,                -- dashboards / teams using outputs
  monitoring_notes   text,
  escalation         text,
  extra_sections     jsonb NOT NULL DEFAULT '[]',   -- [{title, body}]
  review_interval_days int NOT NULL DEFAULT 90,
  last_reviewed_at   timestamptz,
  stale_reason       text,                -- set when review is overdue
  current_version    int NOT NULL DEFAULT 0,
  version            int NOT NULL DEFAULT 1,       -- optimistic lock
  updated_by         uuid REFERENCES users(id),
  created_at         timestamptz NOT NULL DEFAULT now(),
  updated_at         timestamptz NOT NULL DEFAULT now(),
  search_vector tsvector GENERATED ALWAYS AS (
    to_tsvector('english', coalesce(purpose,'') || ' ' || coalesce(monitoring_notes,'') || ' ' || coalesce(consumers,''))
  ) STORED
);
CREATE INDEX ix_pdocs_search ON pipeline_docs USING gin (search_vector);
CREATE INDEX ix_pdocs_review ON pipeline_docs (last_reviewed_at);

CREATE TABLE pipeline_doc_versions (     -- immutable published snapshots
  id              uuid PRIMARY KEY,
  doc_id          uuid NOT NULL REFERENCES pipeline_docs(id) ON DELETE CASCADE,
  version_no      int NOT NULL,
  snapshot        jsonb NOT NULL,         -- full structured model (doc + stages + edges + assets)
  rendered_md     text NOT NULL,          -- generated markdown incl. Mermaid diagram
  change_summary  text,
  published_by    uuid NOT NULL REFERENCES users(id),
  published_at    timestamptz NOT NULL DEFAULT now(),
  UNIQUE (doc_id, version_no)
);

ALTER TABLE incidents ADD COLUMN stage_id uuid REFERENCES pipeline_stages(id);  -- failed stage (optional)
CREATE INDEX ix_inc_stage ON incidents (stage_id, failed_at DESC);
```

**Generation:** a `DocRenderer` service builds the document from the live model at request time for drafts (Jinja2 markdown template + Mermaid `flowchart LR` from stages/edges + incident stats query), and from `snapshot` for published versions. PDF export is rendered by the worker (WeasyPrint or headless Chromium from the HTML view) and cached in Backblaze B2 per version.

### 8.8 Shared: attachments, notifications, audit, integrations

```sql
CREATE TABLE attachments (
  id            uuid PRIMARY KEY,
  entity_type   text NOT NULL,          -- incident | task | handover | comment
  entity_id     uuid NOT NULL,
  storage_key   text NOT NULL UNIQUE,   -- B2 object key, e.g. incidents/{incident_id}/{uuid}.pdf
  filename      text NOT NULL,
  content_type  text NOT NULL,
  size_bytes    bigint NOT NULL CHECK (size_bytes <= 26214400),
  checksum_sha256 char(64),
  scan_status   text NOT NULL DEFAULT 'pending',  -- pending | clean | infected
  uploaded_by   uuid NOT NULL REFERENCES users(id),
  created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_attachments_entity ON attachments (entity_type, entity_id);

CREATE TABLE notifications (
  id          uuid PRIMARY KEY,
  user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  type        text NOT NULL,            -- assigned, mentioned, handover_submitted, ...
  title       text NOT NULL,
  body        text,
  entity_type text, entity_id uuid,
  link        text,
  read_at     timestamptz,
  created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_notif_user_unread ON notifications (user_id, created_at DESC) WHERE read_at IS NULL;

CREATE TABLE notification_preferences (
  user_id  uuid REFERENCES users(id) ON DELETE CASCADE,
  type     text NOT NULL,
  channel  text NOT NULL,               -- in_app | email | slack
  enabled  boolean NOT NULL DEFAULT true,
  PRIMARY KEY (user_id, type, channel)
);

CREATE TABLE outbox_events (            -- transactional outbox
  id           bigserial PRIMARY KEY,
  aggregate    text NOT NULL,           -- incident | task | handover
  aggregate_id uuid NOT NULL,
  event_type   text NOT NULL,
  payload      jsonb NOT NULL,
  created_at   timestamptz NOT NULL DEFAULT now(),
  processed_at timestamptz,
  attempts     int NOT NULL DEFAULT 0,
  last_error   text
);
CREATE INDEX ix_outbox_pending ON outbox_events (id) WHERE processed_at IS NULL;

CREATE TABLE audit_log (                -- partition by month
  id          bigserial,
  occurred_at timestamptz NOT NULL DEFAULT now(),
  actor_id    uuid,
  actor_ip    inet,
  action      text NOT NULL,            -- create | update | delete | login | role_change ...
  entity_type text NOT NULL,
  entity_id   uuid,
  before      jsonb,
  after       jsonb,
  request_id  text,
  PRIMARY KEY (id, occurred_at)
) PARTITION BY RANGE (occurred_at);
-- monthly partitions created by pg_partman or a scheduled job

-- FUTURE (not created in v1): tables for orchestrator webhooks
CREATE TABLE webhook_tokens (
  id          uuid PRIMARY KEY,
  name        text NOT NULL,
  token_hash  text NOT NULL UNIQUE,     -- store hash only; show token once
  source      text NOT NULL,            -- airflow | dbt | generic
  default_severity incident_severity NOT NULL DEFAULT 'sev3',
  is_active   boolean NOT NULL DEFAULT true,
  last_used_at timestamptz,
  created_by  uuid REFERENCES users(id),
  created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE webhook_events (           -- raw inbound payloads, idempotency
  id              uuid PRIMARY KEY,
  token_id        uuid REFERENCES webhook_tokens(id),
  idempotency_key text NOT NULL UNIQUE,
  payload         jsonb NOT NULL,
  status          text NOT NULL DEFAULT 'received',  -- received | processed | failed | ignored
  incident_id     uuid REFERENCES incidents(id),
  error           text,
  received_at     timestamptz NOT NULL DEFAULT now(),
  processed_at    timestamptz
);
```

### 8.9 Data rules

- **Key generation:** `UPDATE key_sequences SET next_val = next_val + 1 WHERE scope = $1 RETURNING next_val - 1` inside the insert transaction (row lock guarantees no gaps from races).
- **family_root_id:** on create without link → set to own id. On `recurrence_of` link → set to target's `family_root_id`. Recurrence count = `count(*) WHERE family_root_id = X`.
- **Timestamps:** `resolved_at` set by API on transition; `updated_at` maintained by a trigger or SQLAlchemy `onupdate`.
- **Soft delete:** default queries filter `deleted_at IS NULL` (SQLAlchemy `with_loader_criteria`).
- **Materialized views for dashboard** (refreshed every 5 min by worker): `mv_incident_daily_stats (day, pipeline_id, cause_category_id, count, avg_ttr_seconds)`.
- **Migrations:** Alembic, forward-only in production, every migration reviewed for lock safety (`CREATE INDEX CONCURRENTLY`, add nullable columns, backfill in batches).

---

## 9. Search and recurrence detection

### 9.1 Error normalization
Before fingerprinting or similarity matching, the API normalizes the error message:

| Pattern | Replaced with |
|---|---|
| ISO/epoch timestamps, dates | `<TS>` |
| UUIDs, hex ids ≥ 8 chars | `<ID>` |
| Numbers (row counts, ports, line numbers) | `<N>` |
| File paths, S3/GCS URIs | `<PATH>` |
| IPs, hostnames | `<HOST>` |
| Quoted literal values | `<VAL>` |
| Whitespace runs | single space; lowercase |

Example:
`Task failed at 2026-12-20T03:14:07Z: relation "stg.orders_20261220" does not exist (line 42)`
→ `task failed at <TS>: relation <VAL> does not exist (line <N>)`

`error_fingerprint = sha256(pipeline_agnostic_normalized_text)`. Exact match = same fingerprint.

### 9.2 Similarity query (v1.1)

```sql
WITH q AS (
  SELECT websearch_to_tsquery('english', :query_text) AS tsq, :normalized AS norm
)
SELECT i.id, i.key, i.title, i.status, i.root_cause, i.resolution, i.failed_at,
       (CASE WHEN i.error_fingerprint = :fp THEN 1.0 ELSE 0 END) * 0.5
     + similarity(i.error_message, q.norm)                        * 0.3
     + ts_rank_cd(i.search_vector, q.tsq)                          * 0.1
     + (CASE WHEN i.pipeline_id = :pipeline_id THEN 1 ELSE 0 END)  * 0.1
       AS score
FROM incidents i, q
WHERE i.deleted_at IS NULL
  AND (i.error_fingerprint = :fp
       OR i.error_message % q.norm          -- trigram threshold (pg_trgm.similarity_threshold = 0.3)
       OR i.search_vector @@ q.tsq)
ORDER BY score DESC
LIMIT 5;
```

- Weights are config values, tuned using `incident_links.similarity_score` (what users actually linked).
- Store normalized error in a column (`error_normalized`) if trigram on raw text proves noisy.

### 9.3 Semantic search (v2)
- Worker computes an embedding of `title + error_normalized + root_cause` on create/update; stored in `incidents.embedding vector(1024)` with an HNSW index.
- Hybrid ranking: final score = 0.6 × lexical score + 0.4 × cosine similarity.
- Embedding provider configurable (self-hosted model or a hosted API). Only send data allowed by company policy.

### 9.4 Global search
`GET /api/v1/search?q=…&types=incident,task,handover` runs one query per type (FTS + trigram on title), merges by rank, returns grouped results. Comments are searched and surface their parent entity.

---

## 10. API design

- REST, JSON, base path `/api/v1`. OpenAPI generated by FastAPI; TypeScript client generated from it (`openapi-typescript` / `orval`) so the frontend is type-safe.
- Pagination: cursor-based (`?cursor=…&limit=50`) for lists; response `{ items, next_cursor }`.
- Filtering: query params (`status=open&status=investigating&pipeline_id=…&from=…&to=…`).
- Errors: RFC 9457 problem+json `{ type, title, status, detail, errors[] }`.
- Concurrency: `ETag`/`If-Match` with `version`; 409 on conflict.
- Idempotency: `Idempotency-Key` header supported on POST creates (prevents double-submits).
- Rate limiting: per user and per token (Redis), e.g. 600 req/min user.

### 10.1 Endpoints

| Area | Method & path | Notes |
|---|---|---|
| Auth | `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me` | Local auth; OIDC handled via Auth.js then `POST /auth/oidc/exchange` |
| Users | `GET /users`, `GET/PATCH /users/{id}`, `POST /users/invite`, `PUT /users/{id}/roles` | Admin |
| Pipelines | `GET/POST /pipelines`, `GET/PATCH/DELETE /pipelines/{id}`, `GET /pipelines/{id}/stats` | |
| Incidents | `GET/POST /incidents`, `GET/PATCH /incidents/{key}` | |
| | `POST /incidents/{key}/transition` `{to_status, fields…}` | Validates workflow + required fields |
| | `POST /incidents/similar` `{pipeline_id, error_message, title}` | Recurrence suggestions |
| | `GET/POST /incidents/{key}/links`, `DELETE /incidents/{key}/links/{id}` | |
| | `GET/POST /incidents/{key}/comments`, `PATCH/DELETE /comments/{id}` | |
| | `GET /incidents/{key}/timeline`, `GET /incidents/{key}/family` | |
| | `POST /incidents/{key}/follow-up-task` | Creates linked task |
| | `PUT/DELETE /incidents/{key}/watchers/me` | |
| Attachments | `POST /attachments/presign` → browser uploads directly to Backblaze B2 → `POST /attachments/complete` | `GET /attachments/{id}/download` returns a short-lived B2 URL. See §13.9 |
| Boards | `GET/POST /boards`, `GET/PATCH /boards/{id}`, `GET /boards/{id}/statuses` | |
| Tasks | `GET/POST /tasks`, `GET/PATCH/DELETE /tasks/{key}` | |
| | `POST /tasks/{key}/move` `{status_id, before_key?, after_key?}` | Kanban drag/drop, recomputes rank |
| | `POST /tasks/bulk` | Bulk assign/status/labels |
| | comments, links, watchers, incident links | Same pattern as incidents |
| Shifts | `GET/POST /shift-templates`, `GET /shifts?from&to`, `PUT /shifts/{id}/assignments`, `GET /shifts/current` | |
| Handovers | `GET /handovers`, `POST /handovers/draft` `{shift_instance_id}`, `GET/PUT /handovers/{id}` | |
| | `POST /handovers/{id}/submit`, `POST /handovers/{id}/acknowledge` `{accepted_item_ids}`, `POST /handovers/{id}/request-clarification` | |
| Pipeline Docs | `GET /pipelines/{id}/doc` (draft model + rendered preview), `PUT /pipelines/{id}/doc` | |
| | `GET/POST /pipelines/{id}/stages`, `PATCH/DELETE /stages/{id}`, `PUT /pipelines/{id}/flow` `{stages, edges}` | Bulk save from flow editor, validates DAG (no cycles) |
| | `GET/POST /assets`, `GET /assets/{id}/lineage` | Upstream/downstream pipelines for an asset |
| | `PUT /pipelines/{id}/dependencies` | Cross-pipeline edges |
| | `POST /pipelines/{id}/doc/submit-review`, `POST /pipelines/{id}/doc/publish` `{change_summary}` | Creates version N |
| | `GET /pipelines/{id}/doc/versions`, `GET /pipelines/{id}/doc/versions/{n}`, `GET …/versions/{a}/diff/{b}` | |
| | `GET /pipelines/{id}/doc/export?format=md\|pdf\|html&version=n` | PDF generated async, returns signed URL |
| | `POST /pipelines/import-csv` | Optional one-off pipeline list upload |
| Search | `GET /search?q&types` | Types include `pipeline_doc` |
| Dashboard | `GET /dashboard/summary`, `GET /dashboard/trends`, `GET /dashboard/top-pipelines`, `GET /dashboard/root-causes` | |
| Notifications | `GET /notifications`, `POST /notifications/read`, `GET/PUT /notifications/preferences` | |
| Admin | `GET /admin/audit-log`, `GET/POST /admin/cause-categories` | |
| Realtime | `WS /ws?token=…` | Channels: `board:{id}`, `incident:{key}`, `user:{id}` |
| Ops | `GET /healthz` (liveness), `GET /readyz` (DB+Redis), `GET /metrics` (Prometheus, internal only) | |

### 10.2 Webhook payload (future, not in v1)

Kept for reference so the data model stays ready for integrations later.

```json
{
  "idempotency_key": "airflow:orders_daily:scheduled__2026-12-20T03:00:00+00:00:load_orders:1",
  "pipeline_external_id": "orders_daily",
  "orchestrator": "airflow",
  "run_id": "scheduled__2026-12-20T03:00:00+00:00",
  "task_id": "load_orders",
  "failed_at": "2026-12-20T03:14:07Z",
  "error_message": "relation \"stg.orders_20261220\" does not exist",
  "log_url": "https://airflow.internal/log?...",
  "severity": "sev2",
  "environment": "prod"
}
```

Processing: store raw event → resolve pipeline (auto-create as `unknown` owner if missing, flagged for admin) → fingerprint → if an open incident with same pipeline + fingerprint exists within the dedup window, add `incident_occurrence`; otherwise create incident, run similarity, auto-attach suggestions as a comment → notify on-call.

### 10.3 Backend module structure (per module)

```
app/modules/incidents/
  router.py       # FastAPI routes, dependencies (auth, RBAC)
  schemas.py      # Pydantic request/response models
  models.py       # SQLAlchemy ORM models
  service.py      # business logic, transactions, workflow rules
  repository.py   # queries (incl. search SQL)
  events.py       # outbox event definitions
  permissions.py  # policy checks
```

---

## 11. Frontend design

### 11.1 Routes (App Router)

```
/login
/(app)/dashboard
/(app)/incidents                 list + filters + search
/(app)/incidents/new             form with Similar incidents panel
/(app)/incidents/[key]           detail: summary, root cause, resolution, timeline, links, comments
/(app)/pipelines, /pipelines/[slug]
/(app)/pipelines/[slug]/doc          generated doc (read view, stage anchors, export)
/(app)/pipelines/[slug]/doc/edit     structured editor + flow canvas + live preview
/(app)/pipelines/[slug]/doc/versions version history and diff
/(app)/boards/[id]               Kanban
/(app)/boards/[id]/list          list view
/(app)/tasks/[key]               task detail (also opens as modal over board via intercepting route)
/(app)/my-work                   my incidents + my tasks
/(app)/shifts                    roster calendar
/(app)/handovers, /handovers/new, /handovers/[id]
/(app)/search?q=
/(app)/admin/{users,pipelines,categories,integrations,audit}
/(app)/settings/notifications
```

### 11.2 Frontend architecture
- **Server Components** for initial data on list/detail pages (fetch from API with the user's token server-side); **Client Components** for forms, Kanban, live updates.
- **TanStack Query** for client data fetching, caching, optimistic updates (Kanban moves, status changes).
- **Generated API client** from OpenAPI; Zod schemas for forms aligned with Pydantic models.
- **Auth.js (NextAuth v5)**: OIDC provider in production, credentials provider for local. Session stored in an httpOnly, Secure, SameSite=Lax cookie; access token forwarded to API. `middleware.ts` protects `(app)` routes.
- **Realtime**: one WebSocket per tab; messages invalidate TanStack Query keys.
- **UI kit**: shadcn/ui + Tailwind, markdown editor (e.g. TipTap or `@uiw/react-md-editor`), `dnd-kit` for drag-and-drop, Recharts for dashboard, `cmdk` command palette (Ctrl+K global search).
- **Keyboard-first** for monitors on shift: `c` create incident, `/` search, `g i` go to incidents.

### 11.3 Key screens
1. **Create incident:** left = form; right = live "Similar incidents" panel with "Exact match" badge, root cause and fix preview, "Link as recurrence" button.
2. **Incident detail:** header (key, status pill, severity, pipeline, assignee, timers), tabs: Overview · Root cause & fix · Timeline · Linked (family, tasks) · Attachments.
3. **Kanban:** columns by status, cards show key, title, priority, assignee avatar, due date, linked incident badge. Filters bar (assignee, label, pipeline, type).
4. **Handover:** sections for Incidents, Tasks, Pipeline health, Risks, Notes; each item has a note field and a "reassign" checkbox. Incoming view has Accept / Request clarification.
5. **Dashboard:** KPI row + charts + "On shift now" card.
6. **Pipeline doc:** sticky table of contents, flow diagram at the top (stages colored by 90-day failure count, click a stage to jump to its section), stage walkthrough, failure history, runbook; "Edit", "Export" and version selector in the header. Flow canvas uses React Flow; static diagram uses Mermaid.

---

## 12. Security

| Area | Control |
|---|---|
| Authentication | OIDC SSO (Azure AD/Okta/Google) in production; local accounts only for break-glass admin. Passwords hashed with Argon2id. MFA delegated to IdP. |
| Tokens | Access JWT 15 min (RS256/EdDSA, `kid` rotation), refresh token 7 days, rotated on use, stored hashed, revocable. |
| Authorization | RBAC per role + resource rules (e.g. only assignee/engineer/lead can resolve). Checked in service layer via a `Policy` dependency. |
| Transport | TLS 1.2+ everywhere, HSTS, internal service traffic over private network. |
| Web security | CSP, `X-Frame-Options: DENY`, CSRF protection for cookie-based Next.js actions, CORS restricted to the web origin. |
| Input | Pydantic validation, size limits (request body 2 MB except uploads), markdown rendered with sanitization (`rehype-sanitize`). Parameterized SQL only. |
| Files | Pre-signed uploads with content-type and size limits, ClamAV scan in worker, served via short-lived signed URLs, never from app domain. |
| Webhooks (future) | When added: per-source token (hashed), HMAC signature verification, IP allowlist, idempotency keys, rate limits. |
| Secrets | Cloud secret manager (AWS Secrets Manager / Vault); nothing in images or repo. |
| Data | Encryption at rest (RDS/KMS, Backblaze B2 server-side encryption SSE-B2), PII minimal (names, emails). Logs scrubbed of tokens and secrets; error logs from pipelines may contain data samples, so incident text is access-controlled. |
| Audit | Every write and auth event to `audit_log` with actor, IP, request ID, before/after. |
| Supply chain | Dependabot/Renovate, `pip-audit`, `npm audit`, container scanning (Trivy), SBOM generation, pinned base images. |

---

## 13. Production architecture

### 13.1 Reference deployment (AWS example; maps 1:1 to Azure/GCP)

> For a small internal team, the recommended starting point is **Option A in §13.10** (VMs + Docker Compose + Caddy). The AWS layout below is the high-availability path to grow into.

```
                    Route 53 (dns)
                         │
                 CloudFront / WAF  (optional for internal app; WAF rules, rate limits)
                         │
              Application Load Balancer (HTTPS, ACM cert)
               │                         │
     /*  ──────┘                         └────── /api/*, /ws
┌───────────────────────┐          ┌─────────────────────────┐
│ ECS Fargate / K8s     │          │ ECS Fargate / K8s       │
│ web (Next.js)  x2-4   │ ───────► │ api (FastAPI)  x2-6     │
│ node 22, standalone   │ internal │ gunicorn+uvicorn workers│
└───────────────────────┘          └───────┬─────────┬───────┘
                                           │         │
                          ┌────────────────┘         └───────────┐
                          ▼                                      ▼
            ┌──────────────────────────┐          ┌─────────────────────────┐
            │ RDS PostgreSQL 16        │          │ ElastiCache Redis 7     │
            │ Multi-AZ, PITR, 1 read   │          │ (queue, pubsub, cache)  │
            │ replica (reports/search) │          └────────────┬────────────┘
            │ PgBouncer (transaction)  │                       │
            └──────────────────────────┘          ┌────────────▼────────────┐
                                                  │ worker x2 + scheduler x1│
            ┌──────────────────────────┐          │ (ARQ/Celery)            │
            │ Backblaze B2 (attachments│◄─────────┤ notifications, reminders│
            │ + PDF exports, SSE-B2)   │          │ outbox relay, AV scan   │
            └──────────────────────────┘          │                         │
                                                  └────────────┬────────────┘
                                                               ▼
                                                     Slack API / SES (email)
Observability: OpenTelemetry → Grafana (Tempo/Loki/Prometheus) or Datadog; Sentry for errors
Secrets: AWS Secrets Manager · IaC: Terraform · Images: ECR · CI/CD: GitHub Actions
```

Since this is an internal tool, the ALB can be **internal** (reachable via VPN / corporate network / Zero Trust proxy) rather than internet-facing.

### 13.2 Environments

| Env | Purpose | Data |
|---|---|---|
| local | Docker Compose: web, api, worker, postgres, redis, minio, mailpit | Seed data |
| dev | Auto-deployed from `main` | Synthetic |
| staging | Release candidates, prod-like infra, smaller | Anonymized copy |
| prod | Live | Real |

### 13.3 Containers
- **web:** multi-stage build, `next build` with `output: 'standalone'`, runs as non-root on `node:22-alpine` / distroless.
- **api / worker:** one image, different command. `python:3.12-slim`, `uv` for dependency install, non-root, `gunicorn -k uvicorn.workers.UvicornWorker -w $((2*CPU+1))`.
- Health checks: `/healthz` liveness, `/readyz` readiness (DB + Redis reachable).
- Graceful shutdown: SIGTERM handling, 30 s drain; WebSocket clients reconnect with backoff.

### 13.4 Scaling
- api and web scale horizontally on CPU (target 60%) and request count; min 2 for HA.
- WebSocket fan-out across API replicas through Redis pub/sub; ALB sticky sessions not required.
- PgBouncer in transaction mode in front of Postgres; SQLAlchemy pool sized per replica.
- Read replica for dashboard and heavy search queries (routing by repository method).
- Worker scales on queue depth.

### 13.5 Database operations
- Multi-AZ with automatic failover; PITR 14 days; daily snapshots retained 30 days; cross-region snapshot copy weekly.
- Quarterly restore drill to staging (verifies RTO/RPO).
- `pg_stat_statements` enabled; slow query log > 500 ms.
- Autovacuum tuned for `incident_events`, `task_events`, `outbox_events` (high churn). Outbox rows purged after 7 days.
- Audit log partitioned monthly; partitions older than 24 months detached/archived to a separate Backblaze B2 bucket.

### 13.6 CI/CD (GitHub Actions)

```
PR:    lint (ruff, mypy, eslint, tsc) → unit tests → integration tests (Postgres service)
       → build images → Trivy scan → preview env (optional)
main:  build + push images (tag = git sha) → alembic migrate dev → deploy dev → e2e (Playwright)
tag:   promote same image to staging → smoke tests → manual approval → migrate prod → deploy prod
       (rolling / blue-green) → post-deploy smoke + error-rate check → auto rollback on failure
```

- Migrations run as a one-off task before the new version receives traffic; must be backward compatible with the previous app version (expand → migrate → contract).
- Feature flags (simple DB-backed or Unleash) for gradual rollout (e.g. similarity panel, pipeline docs).

### 13.7 Infrastructure as Code
Terraform modules: `network` (VPC, subnets, SGs), `database` (RDS, parameter group), `cache`, `storage`, `ecs-service` (web, api, worker), `alb`, `secrets`, `monitoring`. Remote state in S3 + DynamoDB lock. Separate workspaces per environment.

### 13.8 Cheaper alternative for a small team
If the team is small and infra budget is tight: a single VM or small K8s cluster running Docker Compose / Helm with managed Postgres (or Postgres with WAL-G backups to Backblaze B2) and Caddy for TLS and routing. This is Option A in §13.10, with full configs. The same images work; migrate to the AWS reference deployment as usage grows.

---

### 13.9 Attachment storage: Backblaze B2

Attachments (photos and PDFs) and generated PDF exports are stored in **Backblaze B2**, using its S3-compatible API so the backend uses standard `boto3` (or `aioboto3`) with a custom endpoint.

| Item | Decision |
|---|---|
| Buckets | `datapulse-attachments-{env}` (private), `datapulse-exports-{env}` (private). Never public buckets. |
| Endpoint | `https://s3.<region>.backblazeb2.com` (region taken from the bucket, e.g. `us-west-004`), set via `STORAGE_ENDPOINT_URL` |
| Credentials | A B2 **application key** restricted to the app's buckets (not the master key), stored in the secret manager as `STORAGE_ACCESS_KEY_ID` / `STORAGE_SECRET_ACCESS_KEY` |
| Allowed types | `image/png`, `image/jpeg`, `image/webp`, `image/heic`, `application/pdf`. Checked on presign (declared type), and again in the worker by reading the file's magic bytes. |
| Size limit | 25 MB per file, enforced in the presigned request and checked on `complete` |
| Object keys | `{entity_type}/{entity_id}/{attachment_uuid}.{ext}`. Original filename is kept only in the DB. |
| Upload flow | 1) `POST /attachments/presign` validates role, type and size, then returns a presigned PUT URL (expires in 5 min). 2) Browser uploads directly to B2. 3) `POST /attachments/complete` does a HEAD check (size, type), saves the row with `scan_status = pending`. 4) Worker scans the file (ClamAV) and makes an image thumbnail, then marks it `clean` or deletes it. |
| Download flow | `GET /attachments/{id}/download` checks permission, then returns a presigned GET URL (expires in 5 min) with `Content-Disposition` set. Images show inline from their thumbnails; PDFs open in a new tab. |
| CORS | Bucket CORS rules allow `PUT`/`GET` only from the web app's origin(s), set with the B2 CLI or API |
| Encryption | Server-side encryption (SSE-B2) on by default for both buckets; TLS for all transfers |
| Lifecycle | B2 lifecycle rule hides/deletes files older than the retention period (default 2 years); a nightly job removes orphaned uploads that never got `complete` (older than 24 h) |
| Backup | Optional B2 Cloud Replication to a second region bucket for disaster recovery |
| Cost / egress | B2 egress is cheap and is free through Cloudflare if a CDN is added later; no CDN needed for an internal tool |
| Local dev | MinIO in Docker Compose with the same S3 API, so only the endpoint and keys change between environments |

The storage client sits behind a small `StorageService` interface (`presign_put`, `presign_get`, `head`, `delete`), so switching provider later only means changing config.

### 13.10 Production build: reverse proxy, containers and deployment options

This section explains how DataPulse is built and served in production, and what sits in front of the apps (Caddy, Nginx or Traefik).

#### 13.10.1 Deployment options

| Option | Topology | When to choose |
|---|---|---|
| **A. VM + Docker Compose + Caddy** (recommended start) | 1–2 Linux VMs, Docker Compose, Caddy as reverse proxy and TLS, managed Postgres (or self-hosted with WAL-G backups to B2), Redis in Compose | Internal tool, one team, up to a few hundred users. Cheapest and simplest to run. |
| **B. Kubernetes + ingress** | K8s cluster, ingress-nginx or Traefik ingress, cert-manager, Helm chart | The company already runs Kubernetes and has a platform team. |
| **C. Managed cloud (AWS reference, §13.1)** | ALB + ECS Fargate + RDS + ElastiCache | High availability is required, or the company standard is AWS managed services. No separate reverse proxy needed; the ALB does TLS and routing. |

The same Docker images run in all three. Start with **A** and move to B or C only if needed.

#### 13.10.2 Reverse proxy choice: Caddy vs Nginx vs Traefik

| | **Caddy** | **Nginx** | **Traefik** |
|---|---|---|---|
| HTTPS certificates | Automatic (Let's Encrypt / ZeroSSL), renews itself; internal CA or DNS challenge for private domains | Manual setup with Certbot and a renewal cron | Automatic (ACME) |
| Config | Short `Caddyfile`, readable | Longer `nginx.conf`, very flexible | Docker labels or YAML, dynamic |
| WebSockets | Works out of the box | Needs `Upgrade`/`Connection` headers | Works out of the box |
| HTTP/2 and HTTP/3 | Both on by default | HTTP/2 yes, HTTP/3 needs newer builds and extra config | Both |
| Rate limiting | Plugin (`caddy-ratelimit`); we also rate limit in FastAPI with Redis | Built in (`limit_req`) | Built-in middleware |
| Caching / advanced tuning | Basic | Best in class | Basic |
| Performance | More than enough for this app | Highest raw throughput | Good |
| Best fit | Small team, VM + Compose (Option A) | Team already knows Nginx, or needs fine-grained caching and limits | Dynamic container routing (Swarm/K8s, Option B) |

**Decision: Caddy** for Option A, because HTTPS and renewals are automatic, WebSockets need no extra config, and the whole config is about 40 lines. Rate limiting is already done in FastAPI with Redis (§10), so Caddy's lack of a built-in limiter doesn't matter. Use **Nginx** instead if your ops team already standardises on it; an equivalent config is in §13.10.5. On Kubernetes, use **ingress-nginx or Traefik** with cert-manager.

#### 13.10.3 Production topology (Option A)

```
                 Users (office network / VPN)
                              │ HTTPS 443 (HTTP 80 → redirect)
                              ▼
┌───────────────────────── App VM (Ubuntu 24.04 LTS, Docker) ─────────────────────────┐
│                                                                                      │
│   ┌──────────────────────────────┐                                                   │
│   │ Caddy 2  (only public ports) │  TLS, HTTP/2+3, gzip/zstd, security headers,      │
│   │ :80 :443                     │  access logs (JSON), IP allowlist                  │
│   └──────┬───────────────┬───────┘                                                   │
│          │ /             │ /api/*  /ws                                               │
│          ▼               ▼                                                           │
│   ┌────────────┐   ┌──────────────┐ ┌──────────────┐     network: "edge"             │
│   │ web x2     │   │ api x2       │ │ (lb across   │                                 │
│   │ Next.js    │   │ FastAPI      │ │  replicas)   │                                 │
│   │ node :3000 │   │ gunicorn+    │ └──────────────┘                                 │
│   └────────────┘   │ uvicorn :8000│                                                  │
│                    └──────┬───────┘                                                  │
│          ┌────────────────┼──────────────────┐            network: "internal"        │
│          ▼                ▼                  ▼            (no published ports)        │
│   ┌────────────┐   ┌────────────┐   ┌─────────────────┐                              │
│   │ Redis 7    │   │ worker x1-2│   │ scheduler x1    │                              │
│   │ (AOF on)   │   │ ARQ        │   │ ARQ cron        │                              │
│   └────────────┘   └────────────┘   └─────────────────┘                              │
└────────────────────────────┬────────────────────────────────────┬────────────────────┘
                             │ TLS 5432 (private network)          │ HTTPS
                             ▼                                     ▼
              ┌───────────────────────────────┐      ┌──────────────────────────────┐
              │ Managed PostgreSQL 16         │      │ Backblaze B2                 │
              │ (or DB VM + PgBouncer +       │      │ attachments, PDF exports,    │
              │  WAL-G backups → B2)          │      │ DB backups (separate bucket) │
              └───────────────────────────────┘      └──────────────────────────────┘
          Outbound: Slack API, SMTP · Monitoring: Sentry, Grafana Cloud / Uptime Kuma
```

- Only Caddy publishes ports. web, api, worker and Redis are reachable only on Docker networks.
- `web` server-side rendering calls the API over the internal network (`http://api:8000`); the browser calls `https://datapulse.<company>/api/...` through Caddy.
- Same origin for web and API (path-based routing), so no CORS config is needed for the app itself and cookies stay first-party.
- Sizing to start: App VM 4 vCPU / 8 GB RAM / 80 GB SSD; managed Postgres 2 vCPU / 4 GB with 50 GB storage and PITR.

#### 13.10.4 Caddyfile

```caddyfile
{
	email ops-admin@example.com          # ACME account; use `tls internal` or DNS challenge for intranet-only domains
	servers {
		trusted_proxies static private_ranges
	}
}

datapulse.example.com {
	encode zstd gzip

	# Internal tool: only office/VPN ranges
	@outside not remote_ip 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16
	respond @outside "Forbidden" 403

	header {
		Strict-Transport-Security "max-age=31536000; includeSubDomains"
		X-Content-Type-Options "nosniff"
		X-Frame-Options "DENY"
		Referrer-Policy "strict-origin-when-cross-origin"
		Permissions-Policy "camera=(), microphone=(), geolocation=()"
		Content-Security-Policy "default-src 'self'; img-src 'self' data: blob: https://*.backblazeb2.com; connect-src 'self' wss://datapulse.example.com https://*.backblazeb2.com; frame-ancestors 'none'"
		-Server
	}

	# API + WebSocket → FastAPI (load balanced across replicas)
	handle /api/* /ws* {
		request_body {
			max_size 2MB                 # files go straight to B2, not through the API
		}
		reverse_proxy api-1:8000 api-2:8000 {
			lb_policy least_conn
			health_uri /readyz
			health_interval 10s
			fail_duration 30s
		}
	}

	# Long-cache Next.js build assets
	@static path /_next/static/*
	header @static Cache-Control "public, max-age=31536000, immutable"

	# Everything else → Next.js
	handle {
		reverse_proxy web-1:3000 web-2:3000 {
			lb_policy round_robin
			health_uri /api/health
		}
	}

	log {
		output file /var/log/caddy/access.log {
			roll_size 50MiB
			roll_keep 10
		}
		format json
	}
}
```

Notes: Caddy forwards `X-Forwarded-For/Proto` automatically, and WebSocket upgrades on `/ws` need no extra lines. For an intranet hostname that Let's Encrypt can't reach, use the DNS challenge (Caddy DNS plugin for your DNS provider) or `tls internal` with the company CA.

#### 13.10.5 Equivalent Nginx config (if Nginx is preferred)

```nginx
upstream dp_api { least_conn; server api-1:8000; server api-2:8000; keepalive 32; }
upstream dp_web { server web-1:3000; server web-2:3000; keepalive 32; }

limit_req_zone $binary_remote_addr zone=api:10m rate=10r/s;

server {
    listen 80;
    server_name datapulse.example.com;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl;
    http2 on;
    server_name datapulse.example.com;

    ssl_certificate     /etc/letsencrypt/live/datapulse.example.com/fullchain.pem;  # certbot
    ssl_certificate_key /etc/letsencrypt/live/datapulse.example.com/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;

    allow 10.0.0.0/8; allow 172.16.0.0/12; allow 192.168.0.0/16; deny all;

    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    add_header X-Content-Type-Options nosniff always;
    add_header X-Frame-Options DENY always;
    add_header Referrer-Policy strict-origin-when-cross-origin always;
    server_tokens off;
    gzip on; gzip_types text/css application/javascript application/json image/svg+xml;

    client_max_body_size 2m;

    location /api/ {
        limit_req zone=api burst=40 nodelay;
        proxy_pass http://dp_api;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 60s;
    }

    location /ws {
        proxy_pass http://dp_api;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_read_timeout 1h;
    }

    location /_next/static/ {
        proxy_pass http://dp_web;
        add_header Cache-Control "public, max-age=31536000, immutable";
    }

    location / {
        proxy_pass http://dp_web;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

#### 13.10.6 Building the apps for production

**Next.js (web)**
- `next.config.ts`: `output: 'standalone'`, `poweredByHeader: false`, `reactStrictMode: true`.
- Multi-stage Dockerfile: `deps` (`npm ci`) → `build` (`next build`) → `runtime` (`node:22-alpine`, copy `.next/standalone`, `.next/static`, `public`), run `node server.js` as a non-root user. Image ≈ 150–200 MB.
- `NEXT_PUBLIC_*` variables are baked in at build time, so keep them environment-neutral (use relative `/api` paths). Server-only settings (`API_INTERNAL_URL`, `AUTH_SECRET`, OIDC client secret) are read at runtime from env.
- `sharp` installed for `next/image` optimisation.

```dockerfile
FROM node:22-alpine AS deps
WORKDIR /app
COPY apps/web/package*.json ./
RUN npm ci

FROM node:22-alpine AS build
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY apps/web ./
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM node:22-alpine AS runtime
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
RUN addgroup -S app && adduser -S app -G app
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static ./.next/static
COPY --from=build /app/public ./public
USER app
EXPOSE 3000
HEALTHCHECK CMD wget -qO- http://127.0.0.1:3000/api/health || exit 1
CMD ["node", "server.js"]
```

**FastAPI (api, worker, scheduler — one image, different commands)**
- `python:3.12-slim`, dependencies installed with `uv` from a lock file, non-root user, no build tools in the final stage.
- Run with Gunicorn managing Uvicorn workers: `gunicorn app.main:app -k uvicorn.workers.UvicornWorker -w 4 -b 0.0.0.0:8000 --timeout 60 --graceful-timeout 30 --forwarded-allow-ips="*"` (trust forwarded headers only because the API is reachable from Caddy alone), so client IPs and `https` scheme are correct in logs and audit records.
- Worker: `arq app.workers.settings.WorkerSettings`; scheduler: same image with the cron settings.
- `/healthz` (process up) and `/readyz` (DB + Redis reachable) used by Docker healthchecks and Caddy.

```dockerfile
FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
COPY apps/api/pyproject.toml apps/api/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY apps/api ./
RUN uv sync --frozen --no-dev

FROM python:3.12-slim AS runtime
RUN useradd -r -u 10001 app
WORKDIR /app
COPY --from=build /app /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER app
EXPOSE 8000
CMD ["gunicorn", "app.main:app", "-k", "uvicorn.workers.UvicornWorker", "-w", "4", "-b", "0.0.0.0:8000", "--timeout", "60", "--graceful-timeout", "30", "--forwarded-allow-ips", "*"]
```

#### 13.10.7 docker-compose.prod.yml (outline)

```yaml
name: datapulse
x-app: &app
  restart: unless-stopped
  env_file: /etc/datapulse/datapulse.env      # chmod 600, owned by root; or Docker secrets
  logging: { driver: json-file, options: { max-size: "20m", max-file: "5" } }
  read_only: true
  tmpfs: [/tmp]
  security_opt: ["no-new-privileges:true"]

services:
  caddy:
    image: caddy:2
    restart: unless-stopped
    ports: ["80:80", "443:443", "443:443/udp"]
    volumes:
      - ./Caddyfile:/etc/caddy/Caddyfile:ro
      - caddy_data:/data
      - caddy_config:/config
      - caddy_logs:/var/log/caddy
    networks: [edge]
    depends_on: [web-1, web-2, api-1, api-2]

  web-1: &web
    <<: *app
    image: ghcr.io/<org>/datapulse-web:${TAG}
    networks: [edge]
    deploy: { resources: { limits: { cpus: "1", memory: 768M } } }
  web-2: *web

  api-1: &api
    <<: *app
    image: ghcr.io/<org>/datapulse-api:${TAG}
    networks: [edge, internal]
    healthcheck: { test: ["CMD", "python", "-c", "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/readyz')"], interval: 15s }
    deploy: { resources: { limits: { cpus: "1.5", memory: 1G } } }
  api-2: *api

  worker:
    <<: *app
    image: ghcr.io/<org>/datapulse-api:${TAG}
    command: ["arq", "app.workers.settings.WorkerSettings"]
    networks: [internal]

  scheduler:
    <<: *app
    image: ghcr.io/<org>/datapulse-api:${TAG}
    command: ["arq", "app.workers.settings.CronSettings"]
    networks: [internal]

  redis:
    image: redis:7-alpine
    restart: unless-stopped
    command: ["redis-server", "--appendonly", "yes", "--requirepass", "${REDIS_PASSWORD}"]
    volumes: [redis_data:/data]
    networks: [internal]

networks:
  edge: {}
  internal: { internal: true }

volumes: { caddy_data: {}, caddy_config: {}, caddy_logs: {}, redis_data: {} }
```

(`internal: true` blocks outbound internet from that network; the API and worker reach Postgres, B2, Slack and SMTP through the `edge` network or a dedicated egress network.)

#### 13.10.8 Release and deploy flow (Option A)

1. CI builds `datapulse-web` and `datapulse-api` images, tags them with the git SHA, scans them (Trivy) and pushes to GitHub Container Registry.
2. Deploy job (GitHub Actions over SSH, or a pull-based agent) on the VM:
   - `docker compose pull`
   - `docker compose run --rm api-1 alembic upgrade head` (backward-compatible migrations only, §13.6)
   - Rolling restart: `docker compose up -d --no-deps api-1`, wait for healthy, then `api-2`; same for `web-1`/`web-2`. Caddy's health checks route around the replica that is restarting, so users see no downtime.
   - `docker compose up -d worker scheduler`
3. Smoke test `/readyz` and the login page; roll back by redeploying the previous `TAG`.

#### 13.10.9 Server hardening checklist

- Ubuntu LTS with unattended security upgrades; Docker from the official repo.
- Firewall (ufw / cloud security group): 80 and 443 from the office/VPN ranges only, SSH (22) only from VPN or a bastion, everything else denied.
- SSH keys only, root login disabled, fail2ban.
- Containers run as non-root, read-only filesystems, `no-new-privileges`, resource limits.
- Secrets in `/etc/datapulse/datapulse.env` (600, root) or a secret manager (Doppler, Infisical, Vault); never in images or the repo.
- Postgres: TLS required, app user with least privilege (no superuser), separate migration user.
- Backups: managed Postgres PITR, or WAL-G continuous archiving to a dedicated B2 bucket with Object Lock; monthly restore test.
- Monitoring: Sentry, Uptime Kuma or Grafana Cloud for uptime/metrics, Caddy and app logs shipped to Loki or similar, disk and certificate expiry alerts.

---

## 14. Observability and operations

| Signal | Tooling | What |
|---|---|---|
| Logs | structlog (API, JSON), pino (Next.js) → Loki/CloudWatch/Datadog | request_id, user_id, route, latency, status; no secrets |
| Metrics | Prometheus (`prometheus-fastapi-instrumentator`), Grafana | RED metrics per route, DB pool usage, queue depth, outbox lag, WebSocket connections, business metrics (incidents created/hour, unacknowledged handovers) |
| Traces | OpenTelemetry SDK (FastAPI, SQLAlchemy, httpx, Next.js) | End-to-end request traces |
| Errors | Sentry (web + api + worker) | Release-tagged, source maps |
| Uptime | Synthetic check on `/readyz` and login page every minute | |

**Alerts** (to the platform owner, not the data monitoring team's incident channel):
- API 5xx rate > 2% for 5 min; p95 latency > 1 s for 10 min.
- Outbox lag > 2 min; queue depth > 1,000; worker down.
- DB CPU > 80% 15 min, storage < 15%, replica lag > 60 s.
- Certificate expiry < 14 days.

**Runbooks** kept in the repo (`docs/runbooks/`): deploy/rollback, DB restore, rotate secrets, rotate JWT keys, Redis outage (degraded mode: no realtime, notifications delayed).

---

## 15. Testing and quality

| Layer | Tooling | Target |
|---|---|---|
| Backend unit | pytest, pytest-asyncio, factory-boy | Services, workflow rules, normalization/fingerprint — 85% coverage on `service.py` |
| Backend integration | pytest + Testcontainers Postgres/Redis, httpx AsyncClient | Every endpoint incl. RBAC matrix, search SQL, migrations up/down |
| Contract | Schemathesis against OpenAPI | Fuzz API for 5xx |
| Frontend unit | Vitest + React Testing Library | Forms, components |
| E2E | Playwright | Critical flows: log incident → link recurrence → resolve; create/move task; write/accept handover; edit stages → publish doc → export PDF |
| Load | k6 / Locust | 200 concurrent users, search p95 < 300 ms on 1M seeded incidents |
| Security | Bandit, Semgrep, Trivy, OWASP ZAP baseline on staging | No high findings before release |
| Static | ruff, mypy (strict), eslint, tsc --noEmit, prettier | CI gate |

Definition of done: code reviewed, tests added, OpenAPI updated, migration reviewed, feature flag if risky, docs/runbook updated.

---

## 16. Repository layout

Monorepo:

```
datapulse/
├── apps/
│   ├── web/                     # Next.js
│   │   ├── app/(auth)/login
│   │   ├── app/(app)/...        # routes from §11.1
│   │   ├── components/ui        # shadcn
│   │   ├── features/            # incidents/, tasks/, handovers/, dashboard/
│   │   ├── lib/api/             # generated OpenAPI client + query hooks
│   │   ├── lib/auth.ts          # Auth.js config
│   │   └── middleware.ts
│   └── api/                     # FastAPI
│       ├── app/main.py
│       ├── app/core/            # config, security, db, logging, deps, errors
│       ├── app/modules/         # auth, users, pipelines, pipeline_docs, incidents, search,
│       │                        # tasks, boards, shifts, handovers,
│       │                        # notifications, dashboard, pipeline_docs, admin
│       ├── app/workers/         # ARQ/Celery tasks + cron
│       ├── alembic/
│       └── tests/
├── packages/
│   └── api-types/               # generated TS types (shared)
├── infra/
│   ├── docker/                  # Dockerfiles
│   ├── compose/docker-compose.yml
│   └── terraform/
├── docs/
│   ├── prd.md                   # this document
│   ├── adr/                     # architecture decision records
│   └── runbooks/
└── .github/workflows/
```

---

## 17. Delivery plan

Assumes 2–3 developers, 2-week sprints.

| Phase | Weeks | Scope | Exit criteria |
|---|---|---|---|
| **0. Foundations** | 1–2 | Monorepo, Docker Compose, CI, FastAPI skeleton, DB + Alembic, Next.js shell, auth (local + JWT), RBAC, users, pipelines registry, audit log | Login works, pipelines CRUD, CI green |
| **1. Incident Log MVP** | 3–5 | Incident CRUD, workflow + required fields, comments, timeline, attachments, links (manual), list with filters, FTS search | Team can log and resolve incidents end-to-end |
| **2. Recurrence detection** | 6–7 | Normalization, fingerprint, similarity endpoint, Similar incidents panel, "reuse fix", recurrence counts, pipeline page stats | Repeat failure suggested in top 5 in ≥ 80% of test cases |
| **3. Task Board** | 8–10 | Boards, statuses, tasks CRUD, Kanban drag/drop, list view, comments, links, follow-up from incident, WebSocket updates | Team runs its work on the board |
| **4. Shift Handover** | 11–12 | Shift templates, roster, current shift, handover draft auto-fill, submit, acknowledge + reassign, clarification, reminders | Every shift produces an acknowledged handover |
| **4b. Pipeline Docs** | 13–14 | Stages, edges, assets, dependencies, doc editor + live preview, generated markdown with Mermaid diagram, publish/versions, Markdown/PDF export, failed-stage on incidents | All P1 pipelines have a published doc |
| **5. Notifications & dashboard** | 15–16 | In-app notifications, email + Slack, preferences, dashboard KPIs and charts, materialized views | Leads use dashboard in weekly review |
| **6. Hardening & go-live** | 17–18 | React Flow visual editor, SSO (OIDC), load + security testing, prod infra (Terraform), runbooks, backups drill | Production go-live |
| **v2** | later | Semantic search (pgvector), sprints/epics, custom workflows, Jira sync, postmortems, CSV/report builder | |

**Migration of existing data:** if past incidents exist in spreadsheets, a one-off import script (CSV → incidents with `source = 'csv_import'`) in Phase 1 so search has history from day one.

---

## 18. Success metrics

| Metric | Baseline | Target (3 months after launch) |
|---|---|---|
| % failures logged in the platform | n/a | ≥ 95% |
| % resolved incidents with root cause + fix | n/a | ≥ 95% |
| Recurring incidents linked to a prior one | n/a | ≥ 70% |
| MTTR for recurring incidents | measure in month 1 | −40% |
| Handovers acknowledged within 30 min | n/a | ≥ 95% |
| P1/P2 pipelines with a published, reviewed doc | n/a | 100% |
| Weekly active users / team size | n/a | ≥ 90% |
| Median time to log a new incident | n/a | < 60 s |

---

## 19. Risks and open questions

### Risks
| Risk | Mitigation |
|---|---|
| Monitors skip logging when busy | Fast form, keyboard shortcuts, pipeline picker with recent pipelines, "log again" button on past incidents, handover asks for unlogged failures |
| Poor similarity matches erode trust | Show score and reason ("same pipeline, 82% error match"), tune weights from link data, add semantic search in v2 |
| Scope creep into a full Jira clone | Keep tasks module opinionated; sprints/custom workflows deferred to v2 |
| Sensitive data in error logs | Access control on incidents, optional redaction rules on ingest, retention policy |
| Pipeline docs go stale | Generate as much as possible from data and orchestrator imports, review reminders, stale badge on drift |
| Timezones and overnight shifts | Store UTC, shift templates carry IANA timezone, test DST transitions |

### Open questions (to confirm with the team)
1. Which SSO provider does the company use (Azure AD, Okta, Google)?
2. Which orchestrators might we integrate later (Airflow, dbt Cloud, ADF, others)? Not needed for v1.
3. Cloud provider and hosting constraints (AWS/Azure/GCP/on-prem, internal-only network)?
4. Slack or Microsoft Teams for notifications?
5. Shift pattern: how many shifts per day, and is there one or several people per shift?
6. Should other teams (data engineering) get their own boards in v1?
7. Existing incident history to import? Format?
8. Are there SLA targets per pipeline criticality that the app should track?
9. For pipeline docs: is there an existing template or standard the team already uses?

---

## Appendix A: Status and enum reference

### Incident status transitions
| From | Allowed to |
|---|---|
| open | investigating, resolved, closed (duplicate only) |
| investigating | mitigated, resolved, open |
| mitigated | investigating, resolved |
| resolved | closed, reopened |
| closed | reopened (Monitor, Engineer or Lead) |
| reopened | investigating, resolved |

### Severity guide
| Severity | Meaning | Response target |
|---|---|---|
| sev1 | Critical pipeline down, business-facing data missing/wrong | Ack 15 min, resolve 4 h |
| sev2 | Important pipeline failed, delayed data | Ack 30 min, resolve 8 h |
| sev3 | Non-critical failure or partial data | Ack 2 h, resolve 2 days |
| sev4 | Cosmetic / warning | Best effort |

### Default cause categories
`schema_change`, `source_unavailable`, `timeout`, `bad_data`, `infra`, `credentials`, `code_bug`, `dependency_failure`, `resource_limit`, `config_error`, `unknown`

### Default task workflow
`To Do → In Progress → In Review → Done`, with `Blocked` (from any active status, back to previous) and `Won't Do` (terminal).
