"""Fill the dev database with realistic demo data: users, pipelines, ~45 incidents with repeats.

Usage (cwd apps/api, API need not be running): PYTHONPATH=. uv run python scripts/seed_demo.py
Safe to rerun: users and pipelines are matched by email/name, incidents are only added once
(skipped when any incident already carries the tag "seed").
Demo logins: <name>@example.com / demo-password-1  (lena.monitor, omar.monitor, priya.lead, sam.engineer)
"""

import asyncio
import random
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import SessionLocal, engine
from app.core.security import hash_password
from app.modules.incidents import links, service
from app.modules.incidents.models import CauseCategory, Incident, IncidentComment
from app.modules.incidents.schemas import IncidentCreate, LinkIn, TransitionIn
from app.modules.pipelines.models import Pipeline
from app.modules.tasks import service as tasks_svc
from app.modules.tasks.models import BoardStatus, Task
from app.modules.tasks.schemas import LinkIn as TaskLinkIn
from app.modules.tasks.schemas import MoveIn, TaskCreate
from app.modules.users.models import Role, Team, TeamMember, User, UserRole

PASSWORD = "demo-password-1"
USERS = [
    ("lena.monitor@example.com", "Lena Fischer", "monitor"),
    ("omar.monitor@example.com", "Omar Haddad", "monitor"),
    ("priya.lead@example.com", "Priya Nair", "lead"),
    ("sam.engineer@example.com", "Sam Okafor", "engineer"),
]
PIPELINES = [
    ("orders_daily", "P1", "airflow", "0 3 * * *", "Daily orders load into the warehouse."),
    ("payments_ledger", "P1", "airflow", "*/30 * * * *", "Payment events into the finance ledger."),
    ("finance_month_end", "P1", "dbt", "0 5 1 * *", "Month-end close models for finance."),
    ("customers_sync", "P2", "airflow", "0 2 * * *", "CRM customers into the warehouse."),
    ("web_events_stream", "P2", "adf", "*/5 * * * *", "Clickstream micro-batches."),
    ("inventory_snapshot", "P3", "airflow", "0 */6 * * *", "Stock levels per warehouse."),
    ("marketing_attribution", "P3", "dbt", "0 6 * * *", "Channel attribution models."),
    ("hr_headcount", "P4", "adf", "0 7 * * 1", "Weekly headcount extract."),
]
# (error text, cause, root cause, resolution, fix type)
KINDS = [
    (
        'relation "stg.orders_{n}" does not exist (line {m})',
        "schema_change",
        "Upstream renamed the staging table after a schema migration, so the extract pointed at a table that no longer exists.",
        "1. Find the new table name in the source release notes.\n2. Update `source_table` in the DAG config.\n3. Rerun the **load** stage.",
        "config_change",
    ),  # fmt: skip
    (
        "Connection timed out after {n}s connecting to warehouse-prod:5439",
        "timeout",
        "The warehouse was running a vacuum and refused new connections for a few minutes.",
        "1. Wait for the vacuum to end (check the warehouse console).\n2. Clear the failed task and rerun.",
        "rerun",
    ),  # fmt: skip
    (
        "permission denied for table payments_raw (user svc_etl)",
        "credentials",
        "The service account lost its grant when the schema was recreated.",
        "1. Ask the platform team to re-grant `SELECT` on `payments_raw`.\n2. Rerun the extract.",
        "config_change",
    ),  # fmt: skip
    (
        'Column "discount_code" not found in source orders_v2',
        "schema_change",
        "The source team dropped the column without notice.",
        "1. Make the column optional in the mapping.\n2. Agree a deprecation notice with the source team.",
        "code_fix",
    ),  # fmt: skip
    (
        "java.lang.OutOfMemoryError: Java heap space in stage transform_events",
        "resource_limit",
        "A one-off backfill tripled the batch size.",
        "1. Raise executor memory to 8 GB for the run.\n2. Cap the batch size in config.",
        "config_change",
    ),  # fmt: skip
    (
        "Sensor timeout: upstream customers_sync did not complete before 04:00",
        "dependency_failure",
        "customers_sync ran late because the CRM export was slow.",
        "1. Confirm customers_sync finished.\n2. Clear the sensor and rerun this pipeline.",
        "rerun",
    ),  # fmt: skip
    (
        'duplicate key value violates unique constraint "orders_pkey" (key={n})',
        "bad_data",
        "The source replayed yesterday's batch, producing duplicate order ids.",
        "1. Delete the duplicate rows from staging.\n2. Add a dedupe step before load.",
        "data_patch",
    ),  # fmt: skip
    (
        "HTTP 429 Too Many Requests from crm.api (retry-after {n}s)",
        "resource_limit",
        "Another team's job used the shared API quota.",
        "1. Wait for the quota window to reset.\n2. Rerun with a lower page size.",
        "rerun",
    ),  # fmt: skip
    (
        "401 Unauthorized: token expired for bucket s3://datapulse-raw/{n}",
        "credentials",
        "The access key rotated and the connection still held the old one.",
        "1. Update the connection secret.\n2. Rerun the extract.",
        "config_change",
    ),  # fmt: skip
    (
        "NullPointerException at TransformJob.java:{n}",
        "code_bug",
        "A null customer segment reached the join added last release.",
        "1. Default null segments to `unknown`.\n2. Ship the fix and rerun.",
        "code_fix",
    ),  # fmt: skip
]


async def main() -> None:
    rng = random.Random(42)
    async with SessionLocal() as s:
        seeded = await s.scalar(
            select(func.count()).select_from(Incident).where(Incident.tags.contains(["seed"]))
        )
        if seeded:
            print(f"already seeded ({seeded} incidents).")
            by_email = {u.email: u for u in await s.scalars(select(User))}
            await seed_tasks(
                s,
                {"monitor": by_email["lena.monitor@example.com"], "monitor2": by_email["omar.monitor@example.com"],
                 "lead": by_email["priya.lead@example.com"], "engineer": by_email["sam.engineer@example.com"]},
                rng,
            )  # fmt: skip
            await engine.dispose()
            return

        roles = {n: i for i, n in (await s.execute(select(Role.id, Role.name))).all()}
        users: dict[str, User] = {}
        for email, name, role in USERS:
            u = await s.scalar(select(User).where(User.email == email))
            if u is None:
                u = User(
                    id=uuid.uuid4(),
                    email=email,
                    full_name=name,
                    password_hash=hash_password(PASSWORD),
                )
                s.add(u)
                await s.flush()
                s.add(UserRole(user_id=u.id, role_id=roles[role]))
            users[role + ("2" if role == "monitor" and "omar" in email else "")] = u
        team = await s.scalar(select(Team).where(Team.name == "Data Monitoring"))
        if team is None:
            team = Team(id=uuid.uuid4(), name="Data Monitoring")
            s.add(team)
            await s.flush()
            s.add_all(TeamMember(team_id=team.id, user_id=u.id) for u in users.values())

        pls: list[Pipeline] = []
        for name, crit, orch, sched, desc in PIPELINES:
            p = await s.scalar(select(Pipeline).where(Pipeline.name == name))
            if p is None:
                p = Pipeline(id=uuid.uuid4(), name=name, slug=name.replace("_", "-"), criticality=crit,
                             orchestrator=orch, external_id=name, schedule=sched, description=desc,
                             owner_team_id=team.id, created_by=users["lead"].id)  # fmt: skip
                s.add(p)
            pls.append(p)
        await s.commit()
        causes = {
            n: i for i, n in (await s.execute(select(CauseCategory.id, CauseCategory.name))).all()
        }
        monitors = [users["monitor"], users["monitor2"], users["engineer"]]
        lead = users["lead"]

        now = datetime.now(UTC)
        # kind index, pipeline index per family: each family repeats 1-4 times over 60 days
        families = [
            (rng.randrange(len(KINDS)), rng.randrange(len(pls)), rng.choice([1, 2, 2, 3, 4]))
            for _ in range(16)
        ]
        plan: list[tuple[int, int, datetime]] = []
        for k, pi, reps in families:
            days = sorted(rng.sample(range(1, 60), reps), reverse=True)
            plan += [
                (
                    k,
                    pi,
                    now - timedelta(days=d, hours=rng.randrange(0, 20), minutes=rng.randrange(60)),
                )
                for d in days
            ]
        plan.sort(key=lambda x: x[2])
        # the five newest are still live: failed within the last day, so timers and filters have something to show
        for j in range(-5, 0):
            k, pi, _ = plan[j]
            plan[j] = (
                k,
                pi,
                now - timedelta(hours=rng.randrange(1, 20), minutes=rng.randrange(60)),
            )
        plan.sort(key=lambda x: x[2])

        first_of: dict[tuple[int, int], Incident] = {}
        count = 0
        for n, (k, pi, failed) in enumerate(plan):
            err, cause, root, fix, fix_type = KINDS[k]
            err = err.format(
                n=rng.randrange(20261201, 20261230) if "orders_" in err else rng.randrange(30, 900),
                m=rng.randrange(10, 99),
            )
            p, actor = pls[pi], rng.choice(monitors)
            sev = {"P1": "sev1", "P2": "sev2"}.get(
                p.criticality, rng.choice(["sev3", "sev3", "sev4"])
            )
            detected = failed + timedelta(minutes=rng.randrange(3, 40))
            inc = await service.create(
                s, IncidentCreate(pipeline_id=p.id, title=f"{p.name}: {err[:70]}", failed_at=failed,
                                  detected_at=detected, severity=sev, error_message=err,  # type: ignore[arg-type]
                                  tags=["seed"], assignee_id=actor.id), actor)  # fmt: skip
            prior = first_of.get((k, pi))
            if prior is not None:
                await links.add_link(s, inc, LinkIn(to_key=prior.key, link_type="recurrence_of",
                                                    similarity_score=round(rng.uniform(0.7, 0.98), 2)), actor)  # fmt: skip
            else:
                first_of[(k, pi)] = inc

            fate = "open" if n >= len(plan) - 5 else "resolved"
            ack = detected + timedelta(minutes=rng.randrange(2, 25))
            if fate == "open":
                if rng.random() < 0.6:
                    await service.transition(s, inc, TransitionIn(to_status="investigating"), actor)
                    await s.execute(
                        text("UPDATE incidents SET acknowledged_at=:a WHERE id=:i"),
                        {"a": ack, "i": inc.id},
                    )
            else:
                await service.transition(s, inc, TransitionIn(to_status="investigating"), actor)
                await service.transition(s, inc, TransitionIn(
                    to_status="resolved", cause_category_id=causes[cause], root_cause=root, resolution=fix,
                    fix_type=fix_type, resolved_by_id=actor.id,  # type: ignore[arg-type]
                    failure_reason=err.split(" (")[0][:120]), actor)  # fmt: skip
                resolved = detected + timedelta(minutes=rng.randrange(20, 600))
                closed = (
                    resolved + timedelta(hours=rng.randrange(1, 30)) if rng.random() < 0.7 else None
                )
                if closed:
                    await service.transition(s, inc, TransitionIn(to_status="closed"), lead)
                await s.execute(text("UPDATE incidents SET acknowledged_at=:a, resolved_at=:r, closed_at=:c WHERE id=:i"),
                                {"a": ack, "r": resolved, "c": closed, "i": inc.id})  # fmt: skip
                if rng.random() < 0.3:
                    c = IncidentComment(id=uuid.uuid4(), incident_id=inc.id, author_id=actor.id,
                                        body="Checked the upstream job first. " + rng.choice(["Looks the same as last time.", "Reran after the fix, all green.", "Told the source team."]))  # fmt: skip
                    s.add(c)
                    await s.flush()
                    await service.add_event(
                        s, inc.id, actor.id, "commented", {"comment_id": str(c.id)}
                    )
            await s.commit()
            count += 1
        print(
            f"seeded {count} incidents across {len(pls)} pipelines. Demo password for new users: {PASSWORD}"
        )
        await seed_tasks(s, users, rng)
    await engine.dispose()


async def seed_tasks(s: AsyncSession, users: dict[str, User], rng: random.Random) -> None:
    if await s.scalar(select(func.count()).select_from(Task)):
        print("tasks already present, skipping task seed")
        return
    sts = {x.name: x.id for x in await s.scalars(select(BoardStatus))}
    actors = [users["monitor"], users["monitor2"], users["engineer"], users["lead"]]
    today = datetime.now(UTC).date()
    incs = (
        await s.scalars(
            select(Incident)
            .where(Incident.tags.contains(["seed"]))
            .order_by(Incident.failed_at.desc())
        )
    ).all()
    plan = [
        # title, type, priority, status, due offset (days), incident index or None
        ("Add a schema check before the orders load", "follow_up", "high", "In Progress", 2, 0),
        (
            "Rotate the S3 access key and update the connection",
            "task",
            "highest",
            "In Review",
            -1,
            1,
        ),
        (
            "Investigate repeated warehouse connection timeouts",
            "investigation",
            "high",
            "In Progress",
            5,
            2,
        ),
        ("Write the runbook for CRM rate limits", "task", "medium", "To Do", 7, 3),
        ("Dedupe step for the orders staging table", "improvement", "medium", "To Do", None, 4),
        ("Fix null customer segment join", "bug", "high", "Blocked", -3, 5),
        ("Raise executor memory for month-end", "task", "low", "Done", None, 6),
        ("Agree deprecation notice with the CRM team", "follow_up", "medium", "To Do", 10, 7),
        ("Alert when consumer lag passes 900k", "improvement", "medium", "To Do", 14, None),
        ("Document the stage structure of payments_ledger", "task", "low", "To Do", None, None),
        ("Review the handover template", "task", "lowest", "Won't Do", None, None),
        ("Backfill October partitions", "task", "medium", "Done", None, None),
    ]
    made = []
    for i, (title, typ, prio, status, due, inc_i) in enumerate(plan):
        a = actors[i % len(actors)]
        linked = incs[inc_i] if inc_i is not None and inc_i < len(incs) else None
        t = await tasks_svc.create_task(
            s,
            TaskCreate(
                title=title, type=typ, priority=prio, assignee_id=actors[(i + 1) % len(actors)].id,  # type: ignore[arg-type]
                due_date=today + timedelta(days=due) if due is not None else None,
                incident_keys=[linked.key] if linked else [], pipeline_id=linked.pipeline_id if linked else None,
            ),
            a,
        )  # fmt: skip
        if status != "To Do":
            await tasks_svc.move_task(s, t, MoveIn(status_id=sts[status]), a)
        made.append(t)
    await tasks_svc.create_task(
        s,
        TaskCreate(title="Write the test for the schema check", parent_key=made[0].key),
        users["monitor"],
    )
    await tasks_svc.create_task(
        s,
        TaskCreate(title="Announce the check in #data-eng", parent_key=made[0].key),
        users["monitor"],
    )
    await tasks_svc.add_task_link(
        s, made[5], TaskLinkIn(to_key=made[2].key, link_type="is_blocked_by"), users["lead"]
    )
    await tasks_svc.add_task_link(
        s, made[0], TaskLinkIn(to_key=made[4].key, link_type="relates_to"), users["lead"]
    )
    await s.commit()
    print(f"seeded {len(made) + 2} tasks on the DM board")


if __name__ == "__main__":
    asyncio.run(main())
