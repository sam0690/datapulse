import uuid
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError

from app.core.audit import audit
from app.core.concurrency import check_if_match, etag
from app.core.rbac import AdminUser, require_role
from app.core.storage import get_storage
from app.modules.auth.deps import CurrentUser, Session
from app.modules.docs.models import DocVersion, PipelineDoc
from app.modules.handovers.models import HandoverItem
from app.modules.incidents.models import Incident
from app.modules.pipelines import service
from app.modules.pipelines.models import Pipeline
from app.modules.pipelines.schemas import (
    ImportResult,
    PipelineCreate,
    PipelineOut,
    PipelinePage,
    PipelinePatch,
)
from app.modules.pipelines.stats import PipelineStats, pipeline_stats
from app.modules.tasks.models import Task
from app.modules.users.models import User

router = APIRouter(prefix="/pipelines", tags=["pipelines"])
Writer = Annotated[User, Depends(require_role("monitor"))]
IfMatch = Annotated[str | None, Header()]
MAX_CSV_BYTES = 2 * 1024 * 1024


def _snapshot(p: Pipeline) -> dict[str, object]:
    return PipelineOut.model_validate(p).model_dump(mode="json")


@router.get("", response_model=PipelinePage)
async def list_pipelines(
    s: Session,
    _: CurrentUser,
    q: str | None = None,
    criticality: str | None = Query(None, pattern="^P[1-4]$"),
    team_id: uuid.UUID | None = None,
    include_archived: bool = False,
    limit: int = Query(50, ge=1, le=200),
    cursor: str | None = None,
) -> PipelinePage:
    rows, nxt = await service.list_page(
        s, q=q, criticality=criticality, team_id=team_id,
        include_archived=include_archived, limit=limit, cursor=cursor,
    )  # fmt: skip
    return PipelinePage(items=[PipelineOut.model_validate(p) for p in rows], next_cursor=nxt)


@router.post("", response_model=PipelineOut, status_code=201)
async def create_pipeline(
    body: PipelineCreate, s: Session, request: Request, response: Response, me: Writer
) -> PipelineOut:
    p = await service.create(s, body, me.id)
    await audit(s, request, actor_id=me.id, action="create", entity_type="pipeline",
                entity_id=p.id, after=_snapshot(p))  # fmt: skip
    await s.commit()
    await s.refresh(p)
    response.headers["ETag"] = etag(p.version)
    return PipelineOut.model_validate(p)


@router.post("/import-csv", response_model=ImportResult)
async def import_csv(
    request: Request, s: Session, me: Writer, file: Annotated[UploadFile, File()]
) -> ImportResult:
    raw = await file.read(MAX_CSV_BYTES + 1)
    if len(raw) > MAX_CSV_BYTES:
        raise HTTPException(413, "CSV larger than 2 MB")
    result = await service.import_csv(s, raw, me.id)
    await audit(s, request, actor_id=me.id, action="import", entity_type="pipeline",
                entity_id=None, after=result.model_dump())  # fmt: skip
    await s.commit()
    return result


@router.get("/{ref}", response_model=PipelineOut)
async def get_pipeline(ref: str, s: Session, _: CurrentUser, response: Response) -> PipelineOut:
    p = await service.get_by_ref(s, ref)
    response.headers["ETag"] = etag(p.version)
    return PipelineOut.model_validate(p)


@router.get("/{ref}/stats", response_model=PipelineStats)
async def get_stats(ref: str, s: Session, _: CurrentUser) -> PipelineStats:
    p = await service.get_by_ref(s, ref)
    return await pipeline_stats(s, p.id, p.health)


@router.patch("/{ref}", response_model=PipelineOut)
async def patch_pipeline(
    ref: str, body: PipelinePatch, s: Session, request: Request, response: Response,
    me: Writer, if_match: IfMatch = None,
) -> PipelineOut:  # fmt: skip
    p = await service.get_by_ref(s, ref)
    check_if_match(p.version, if_match)
    diff = await service.patch(s, p, body)
    if diff:
        await audit(s, request, actor_id=me.id, action="update", entity_type="pipeline",
                    entity_id=p.id, before={k: v["before"] for k, v in diff.items()},
                    after={k: v["after"] for k, v in diff.items()})  # fmt: skip
    await s.commit()
    await s.refresh(p)
    response.headers["ETag"] = etag(p.version)
    return PipelineOut.model_validate(p)


@router.delete("/{ref}", response_model=PipelineOut)
async def archive_pipeline(
    ref: str, s: Session, request: Request, me: Writer, response: Response
) -> PipelineOut:
    """PIP-3: archive. History stays; pickers hide it. Admins can delete, see below."""
    p = await service.get_by_ref(s, ref)
    service.archive(p, True)
    await audit(
        s, request, actor_id=me.id, action="archive", entity_type="pipeline", entity_id=p.id
    )
    await s.commit()
    await s.refresh(p)
    response.headers["ETag"] = etag(p.version)
    return PipelineOut.model_validate(p)


@router.delete("/{ref}/permanent", status_code=204)
async def delete_pipeline(ref: str, s: Session, request: Request, me: AdminUser) -> None:
    """Permanent, for pipelines that should never have existed. Incident history blocks it; tasks
    stay without a pipeline; the flow doc, stages and dependencies cascade."""
    p = await service.get_by_ref(s, ref)
    pid, before = p.id, _snapshot(p)
    n = await s.scalar(
        select(func.count()).select_from(Incident).where(Incident.pipeline_id == pid)
    )
    if n:
        raise HTTPException(
            409, f"This pipeline has {n} incident{'s' if n > 1 else ''}. Delete incidents first."
        )
    pdfs = (
        await s.scalars(
            select(DocVersion.pdf_key)
            .join(PipelineDoc, PipelineDoc.id == DocVersion.doc_id)
            .where(PipelineDoc.pipeline_id == pid, DocVersion.pdf_key.is_not(None))
        )
    ).all()
    await s.execute(update(Task).where(Task.pipeline_id == pid).values(pipeline_id=None))
    await s.execute(delete(HandoverItem).where(HandoverItem.pipeline_id == pid))
    try:
        await s.execute(delete(Pipeline).where(Pipeline.id == pid))
    except IntegrityError:
        raise HTTPException(409, "An incident was just logged for this pipeline.") from None
    await audit(s, request, actor_id=me.id, action="delete", entity_type="pipeline", entity_id=pid,
                before=before)  # fmt: skip
    await s.commit()
    st = get_storage()
    for key in pdfs:
        if key:
            await st.delete(st.exports_bucket, key)


@router.post("/{ref}/restore", response_model=PipelineOut)
async def restore_pipeline(
    ref: str, s: Session, request: Request, response: Response,
    me: Annotated[User, Depends(require_role("lead"))],
) -> PipelineOut:  # fmt: skip
    p = await service.get_by_ref(s, ref)
    service.archive(p, False)
    await audit(
        s, request, actor_id=me.id, action="restore", entity_type="pipeline", entity_id=p.id
    )
    await s.commit()
    await s.refresh(p)
    response.headers["ETag"] = etag(p.version)
    return PipelineOut.model_validate(p)
