# Phase 1: Incident Log MVP
Exit: team can log and resolve incidents end to end.
- [ ] T1.1 Migration: incidents, cause_categories, events, comments, watchers, links; seed categories
- [ ] T1.2 Incident create/read/update, INC-n keys, optimistic lock (INC-1, 2, 7, 12)
- [ ] T1.3 Status workflow + INC-6 resolve rules + timeline (INC-3..6), tests first
- [ ] T1.4 Comments, timeline, watchers (INC-8)
- [ ] T1.5 Attachments presign/complete/download, worker checks (INC-8, §13.9)
- [ ] T1.6 Manual links, family_root_id, recurrence count, Reuse fix (INC-9, 10)
- [ ] T1.7 FTS search, filters, sort, cursor pagination (SRCH-1..3)
- [ ] T1.8 UI: list, create form, detail tabs, transitions, SLA timers, attachments
- [ ] T1.9 Seed script: synthetic incidents
- [ ] T1.10 e2e: log → investigate → resolve
