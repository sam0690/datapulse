import uuid
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ProblemError
from app.modules.docs.dag import find_cycle
from app.modules.docs.models import (
    DataAsset,
    PipelineDependency,
    Stage,
    StageAsset,
    StageEdge,
)
from app.modules.docs.schemas import (
    AssetBrief,
    AssetIn,
    AssetOut,
    DepOut,
    DepsIn,
    EdgeOut,
    FlowIn,
    LineageOut,
    PipelineStageRef,
    QualityCheck,
    StageOut,
)
from app.modules.pipelines.models import Pipeline
from app.modules.users.models import User

# ---- stages and edges ----------------------------------------------------------------------


async def save_flow(s: AsyncSession, p: Pipeline, body: FlowIn) -> None:
    """Replace the pipeline's whole flow (DOC-1, DOC-2). Validates before touching anything."""
    by_name = {st.name.lower(): st for st in body.stages}
    edges: list[tuple[str, str]] = []
    for e in body.edges:
        a, b = e.from_.strip().lower(), e.to.strip().lower()
        if a not in by_name or b not in by_name:
            raise ProblemError(
                422, "Edge names a stage that is not in this flow", edge=[e.from_, e.to]
            )
        edges.append((a, b))
    if cycle := find_cycle(edges):
        names = [by_name[c].name for c in cycle]
        raise ProblemError(422, "Stages must form a DAG: " + " → ".join(names), cycle=names)

    asset_ids = {a for st in body.stages for a in (*st.input_asset_ids, *st.output_asset_ids)}
    if asset_ids:
        found = set(
            (await s.scalars(select(DataAsset.id).where(DataAsset.id.in_(asset_ids)))).all()
        )
        if missing := asset_ids - found:
            raise ProblemError(422, "Unknown assets", asset_ids=[str(m) for m in missing])
    owners = {st.owner_user_id for st in body.stages if st.owner_user_id}
    if owners:
        found_u = set((await s.scalars(select(User.id).where(User.id.in_(owners)))).all())
        if owners - found_u:
            raise ProblemError(422, "Unknown stage owner")

    existing = (await s.scalars(select(Stage).where(Stage.pipeline_id == p.id))).all()
    by_id = {st.id: st for st in existing}
    by_old_name = {st.name.lower(): st for st in existing}
    for st in body.stages:
        if st.id and st.id not in by_id:
            raise ProblemError(422, "Stage does not belong to this pipeline", stage_id=str(st.id))

    # free every name first so renames and swaps cannot collide on (pipeline_id, name)
    for old in existing:
        old.name = str(old.id)
    await s.flush()
    keep: dict[str, Stage] = {}
    for pos, st in enumerate(body.stages):
        row = by_id.get(st.id) if st.id else by_old_name.get(st.name.lower())
        if row is None or row.id in {k.id for k in keep.values()}:
            row = Stage(id=uuid.uuid4(), pipeline_id=p.id)
            s.add(row)
        row.name = st.name
        row.position = pos
        for f in ("stage_type", "description", "technology", "orchestrator_task_id",
                  "owner_user_id", "expected_runtime_s", "retry_policy", "failure_handling",
                  "runbook", "canvas_x", "canvas_y"):  # fmt: skip
            setattr(row, f, getattr(st, f))
        row.quality_checks = [q.model_dump() for q in st.quality_checks]
        keep[st.name.lower()] = row
    kept_ids = {r.id for r in keep.values()}
    for old in existing:
        if old.id not in kept_ids:
            await s.delete(old)
    await s.flush()

    ids = list(kept_ids)
    await s.execute(delete(StageEdge).where(StageEdge.from_stage_id.in_(ids)))
    await s.execute(delete(StageAsset).where(StageAsset.stage_id.in_(ids)))
    for a, b in dict.fromkeys(edges):
        s.add(StageEdge(from_stage_id=keep[a].id, to_stage_id=keep[b].id))
    for st in body.stages:
        row = keep[st.name.lower()]
        for aid in dict.fromkeys(st.input_asset_ids):
            s.add(StageAsset(stage_id=row.id, asset_id=aid, role="input"))
        for aid in dict.fromkeys(st.output_asset_ids):
            s.add(StageAsset(stage_id=row.id, asset_id=aid, role="output"))
    await s.flush()


async def load_flow(
    s: AsyncSession, pipeline_id: uuid.UUID
) -> tuple[list[StageOut], list[EdgeOut]]:
    stages = (
        await s.scalars(
            select(Stage)
            .where(Stage.pipeline_id == pipeline_id)
            .order_by(Stage.position, Stage.name)
        )
    ).all()
    ids = [st.id for st in stages]
    links: dict[uuid.UUID, dict[str, list[AssetBrief]]] = {
        i: {"input": [], "output": []} for i in ids
    }
    if ids:
        rows = await s.execute(
            select(StageAsset.stage_id, StageAsset.role, DataAsset)
            .join(DataAsset, DataAsset.id == StageAsset.asset_id)
            .where(StageAsset.stage_id.in_(ids))
            .order_by(DataAsset.system, DataAsset.name)
        )
        for sid, role, a in rows.all():
            links[sid][role].append(_brief(a))
    edges = (
        (await s.scalars(select(StageEdge).where(StageEdge.from_stage_id.in_(ids)))).all()
        if ids
        else []
    )
    return (
        [
            StageOut(
                id=st.id,
                name=st.name,
                stage_type=st.stage_type,
                position=st.position,
                description=st.description,
                technology=st.technology,
                orchestrator_task_id=st.orchestrator_task_id,
                owner_user_id=st.owner_user_id,
                expected_runtime_s=st.expected_runtime_s,
                retry_policy=st.retry_policy,
                failure_handling=st.failure_handling,
                quality_checks=[QualityCheck(**q) for q in st.quality_checks],
                runbook=st.runbook,
                inputs=links[st.id]["input"],
                outputs=links[st.id]["output"],
                canvas_x=st.canvas_x,
                canvas_y=st.canvas_y,
            )  # fmt: skip
            for st in stages
        ],
        [EdgeOut(from_stage_id=e.from_stage_id, to_stage_id=e.to_stage_id) for e in edges],
    )


# ---- assets --------------------------------------------------------------------------------


def _brief(a: DataAsset) -> AssetBrief:
    return AssetBrief(id=a.id, system=a.system, name=a.name, asset_type=a.asset_type,
                      contains_pii=a.contains_pii)  # fmt: skip


def asset_out(a: DataAsset) -> AssetOut:
    return AssetOut(**_brief(a).model_dump(), description=a.description,
                    owner_team_id=a.owner_team_id, schema_url=a.schema_url)  # fmt: skip


async def create_asset(s: AsyncSession, body: AssetIn) -> DataAsset:
    dup = await s.scalar(
        select(DataAsset.id).where(DataAsset.system == body.system, DataAsset.name == body.name)
    )
    if dup:
        raise ProblemError(409, "That asset is already registered", asset_id=str(dup))
    a = DataAsset(**body.model_dump())
    s.add(a)
    await s.flush()
    await s.refresh(a)
    return a


async def search_assets(s: AsyncSession, q: str | None, limit: int) -> list[DataAsset]:
    stmt = select(DataAsset).order_by(DataAsset.system, DataAsset.name).limit(limit)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(DataAsset.name.ilike(like) | DataAsset.system.ilike(like))
    return list((await s.scalars(stmt)).all())


async def lineage(s: AsyncSession, asset_id: uuid.UUID) -> LineageOut:
    a = await s.get(DataAsset, asset_id)
    if a is None:
        raise ProblemError(404, "Asset not found")
    rows = await s.execute(
        select(StageAsset.role, Pipeline.id, Pipeline.slug, Pipeline.name, Stage.id, Stage.name)
        .join(Stage, Stage.id == StageAsset.stage_id)
        .join(Pipeline, Pipeline.id == Stage.pipeline_id)
        .where(StageAsset.asset_id == asset_id, Pipeline.archived_at.is_(None))
        .order_by(Pipeline.name, Stage.position)
    )
    out = LineageOut(asset=asset_out(a), produced_by=[], consumed_by=[])
    for role, pid, slug, pname, sid, sname in rows.all():
        ref = PipelineStageRef(pipeline_id=pid, pipeline_slug=slug, pipeline_name=pname,
                               stage_id=sid, stage_name=sname)  # fmt: skip
        (out.produced_by if role == "output" else out.consumed_by).append(ref)
    return out


# ---- cross-pipeline dependencies (DOC-2) ---------------------------------------------------


async def set_dependencies(s: AsyncSession, p: Pipeline, body: DepsIn) -> None:
    ups = {d.pipeline_id: d.dependency_type for d in body.upstream}
    downs = {d.pipeline_id: d.dependency_type for d in body.downstream}
    if p.id in ups or p.id in downs:
        raise ProblemError(422, "A pipeline cannot depend on itself")
    other = set(ups) | set(downs)
    if other:
        found = set((await s.scalars(select(Pipeline.id).where(Pipeline.id.in_(other)))).all())
        if other - found:
            raise ProblemError(422, "Unknown pipelines in dependencies")
    await s.execute(
        delete(PipelineDependency).where(
            (PipelineDependency.upstream_pipeline_id == p.id)
            | (PipelineDependency.downstream_pipeline_id == p.id)
        )
    )
    rows = (await s.execute(select(PipelineDependency.upstream_pipeline_id,
                                   PipelineDependency.downstream_pipeline_id))).all()  # fmt: skip
    edges = [(a, b) for a, b in rows] + [(u, p.id) for u in ups] + [(p.id, d) for d in downs]
    if cycle := find_cycle(edges):
        names = dict(
            (
                await s.execute(select(Pipeline.id, Pipeline.name).where(Pipeline.id.in_(cycle)))
            ).all()
        )
        raise ProblemError(422, "Pipeline dependencies must form a DAG: "
                           + " → ".join(names.get(c, "?") for c in cycle))  # fmt: skip
    for u, t in ups.items():
        s.add(
            PipelineDependency(
                upstream_pipeline_id=u, downstream_pipeline_id=p.id, dependency_type=t
            )
        )
    for d, t in downs.items():
        s.add(
            PipelineDependency(
                upstream_pipeline_id=p.id, downstream_pipeline_id=d, dependency_type=t
            )
        )
    await s.flush()


async def load_deps(s: AsyncSession, pipeline_id: uuid.UUID) -> tuple[list[DepOut], list[DepOut]]:
    up = await s.execute(
        select(Pipeline.id, Pipeline.slug, Pipeline.name, PipelineDependency.dependency_type)
        .join(PipelineDependency, PipelineDependency.upstream_pipeline_id == Pipeline.id)
        .where(PipelineDependency.downstream_pipeline_id == pipeline_id)
        .order_by(Pipeline.name)
    )
    down = await s.execute(
        select(Pipeline.id, Pipeline.slug, Pipeline.name, PipelineDependency.dependency_type)
        .join(PipelineDependency, PipelineDependency.downstream_pipeline_id == Pipeline.id)
        .where(PipelineDependency.upstream_pipeline_id == pipeline_id)
        .order_by(Pipeline.name)
    )

    def mk(r: Any) -> DepOut:
        return DepOut(pipeline_id=r[0], slug=r[1], name=r[2], dependency_type=r[3])

    return [mk(r) for r in up.all()], [mk(r) for r in down.all()]
