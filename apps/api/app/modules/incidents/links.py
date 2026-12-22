"""Incident links and recurrence families (INC-9, INC-10).

family_root_id groups an incident with everything that is a (transitive) recurrence_of it.
The root is the member with no recurrence_of link of its own. After any recurrence link is
added or removed, `rebuild_families` recomputes the roots, so the column never drifts.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ProblemError
from app.core.outbox import emit
from app.modules.incidents.models import CauseCategory, Incident, IncidentLink
from app.modules.incidents.schemas import FamilyOut, IncidentBrief, LinkIn, LinkOut, ReuseFixIn
from app.modules.incidents.service import add_event, get_by_key
from app.modules.pipelines.models import Pipeline
from app.modules.users.models import User


async def _brief(s: AsyncSession, inc: Incident) -> IncidentBrief:
    pl = await s.get(Pipeline, inc.pipeline_id)
    cause = await s.get(CauseCategory, inc.cause_category_id) if inc.cause_category_id else None
    return IncidentBrief(
        key=inc.key, title=inc.title, status=inc.status, severity=inc.severity,
        pipeline_name=pl.name if pl else "", failed_at=inc.failed_at, root_cause=inc.root_cause,
        resolution=inc.resolution, fix_type=inc.fix_type, cause_category=cause.name if cause else None,
    )  # fmt: skip


async def rebuild_families(s: AsyncSession, root_ids: set[uuid.UUID]) -> None:
    """Recompute family_root_id for every incident currently in the given families."""
    members = {
        i
        for (i,) in (
            await s.execute(select(Incident.id).where(Incident.family_root_id.in_(root_ids)))
        ).all()
    }
    members |= root_ids
    rows = await s.execute(
        select(IncidentLink.from_incident_id, IncidentLink.to_incident_id).where(
            IncidentLink.link_type == "recurrence_of", IncidentLink.from_incident_id.in_(members)
        )
    )
    parent_of = {child: parent for child, parent in rows.all()}
    for i in members:
        top, seen = i, {i}
        while top in parent_of and parent_of[top] not in seen:
            top = parent_of[top]
            seen.add(top)
        await s.execute(update(Incident).where(Incident.id == i).values(family_root_id=top))


async def list_links(s: AsyncSession, inc: Incident) -> list[LinkOut]:
    rows = (await s.scalars(
        select(IncidentLink).where(or_(IncidentLink.from_incident_id == inc.id, IncidentLink.to_incident_id == inc.id))
        .order_by(IncidentLink.created_at)
    )).all()  # fmt: skip
    out: list[LinkOut] = []
    for ln in rows:
        outgoing = ln.from_incident_id == inc.id
        other = await s.get(Incident, ln.to_incident_id if outgoing else ln.from_incident_id)
        if other is None or other.deleted_at is not None:
            continue
        out.append(LinkOut(id=ln.id, link_type=ln.link_type, direction="outgoing" if outgoing else "incoming",
                           other=await _brief(s, other), similarity_score=ln.similarity_score, created_at=ln.created_at))  # fmt: skip
    return out


async def add_link(s: AsyncSession, inc: Incident, body: LinkIn, actor: User) -> IncidentLink:
    target = await get_by_key(s, body.to_key.strip().upper())
    if target.id == inc.id:
        raise ProblemError(422, "An incident cannot be linked to itself")
    dup = await s.scalar(select(IncidentLink.id).where(
        IncidentLink.from_incident_id == inc.id, IncidentLink.to_incident_id == target.id,
        IncidentLink.link_type == body.link_type))  # fmt: skip
    if dup:
        raise ProblemError(409, "These incidents are already linked this way")

    if body.link_type == "recurrence_of":
        has_parent = await s.scalar(select(IncidentLink.id).where(
            IncidentLink.from_incident_id == inc.id, IncidentLink.link_type == "recurrence_of"))  # fmt: skip
        if has_parent:
            raise ProblemError(
                409, "This incident is already a recurrence of another. Remove that link first."
            )
        if inc.family_root_id == target.family_root_id:
            raise ProblemError(409, "Both incidents are already in the same recurrence family")

    link = IncidentLink(id=uuid.uuid4(), from_incident_id=inc.id, to_incident_id=target.id,
                        link_type=body.link_type, similarity_score=body.similarity_score, created_by=actor.id)  # fmt: skip
    s.add(link)
    await s.flush()
    if body.link_type == "recurrence_of":
        roots = {r for r in (inc.family_root_id, target.family_root_id) if r}
        await rebuild_families(s, roots)
        await s.refresh(inc)
    inc.version += 1
    await add_event(s, inc.id, actor.id, "linked", {"link_type": body.link_type, "to": target.key,
                                                   "similarity": body.similarity_score})  # fmt: skip
    await add_event(
        s, target.id, actor.id, "linked_from", {"link_type": body.link_type, "from": inc.key}
    )
    if body.link_type == "recurrence_of":
        await emit(s, "incident", target.id, "incident.recurrence_linked",
                   {"key": target.key, "recurrence_key": inc.key, "actor_id": str(actor.id)})  # fmt: skip
    await s.flush()
    return link


async def remove_link(
    s: AsyncSession, inc: Incident, link_id: uuid.UUID, actor: User
) -> IncidentLink:
    link = await s.get(IncidentLink, link_id)
    if link is None or inc.id not in (link.from_incident_id, link.to_incident_id):
        raise ProblemError(404, "Link not found")
    other_id = link.to_incident_id if link.from_incident_id == inc.id else link.from_incident_id
    other = await s.get(Incident, other_id)
    roots = {r for r in (inc.family_root_id, other.family_root_id if other else None) if r}
    await s.delete(link)
    await s.flush()
    if link.link_type == "recurrence_of":
        await rebuild_families(s, roots)
        await s.refresh(inc)
    inc.version += 1
    await add_event(
        s,
        inc.id,
        actor.id,
        "unlinked",
        {"link_type": link.link_type, "other": other.key if other else None},
    )
    await s.flush()
    return link


async def family(s: AsyncSession, inc: Incident) -> FamilyOut:
    rows = (
        await s.scalars(
            select(Incident)
            .where(Incident.family_root_id == inc.family_root_id, Incident.deleted_at.is_(None))
            .order_by(Incident.failed_at)  # fmt: skip
        )
    ).all()
    root = next((r for r in rows if r.id == inc.family_root_id), rows[0])
    return FamilyOut(
        root=await _brief(s, root), members=[await _brief(s, r) for r in rows], count=len(rows)
    )


async def reuse_fix(
    s: AsyncSession, inc: Incident, body: ReuseFixIn, actor: User
) -> dict[str, Any]:
    """'Reuse fix' (INC-9): copy the parent's resolution as a starting draft."""
    parent_id = await s.scalar(select(IncidentLink.to_incident_id).where(
        IncidentLink.from_incident_id == inc.id, IncidentLink.link_type == "recurrence_of"))  # fmt: skip
    parent = await s.get(Incident, parent_id) if parent_id else None
    if parent is None:
        raise ProblemError(409, "Link this incident as a recurrence of an earlier one first")
    if not parent.resolution:
        raise ProblemError(409, f"{parent.key} has no resolution to reuse yet")
    if inc.resolution and not body.overwrite:
        raise ProblemError(
            409, "This incident already has resolution steps. Send overwrite to replace them."
        )
    copied: dict[str, Any] = {"resolution": parent.resolution}
    if parent.fix_type and not inc.fix_type:
        copied["fix_type"] = parent.fix_type
    if parent.cause_category_id and not inc.cause_category_id:
        copied["cause_category_id"] = parent.cause_category_id
    if parent.root_cause and not inc.root_cause:
        copied["root_cause"] = parent.root_cause
    for k, v in copied.items():
        setattr(inc, k, v)
    inc.version += 1
    await add_event(
        s, inc.id, actor.id, "fix_reused", {"from": parent.key, "fields": sorted(copied)}
    )
    await s.flush()
    return {"from": parent.key, "at": datetime.now(UTC).isoformat()}
