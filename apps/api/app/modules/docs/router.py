import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import JSONResponse

from app.core.audit import audit
from app.core.concurrency import check_if_match, etag
from app.core.errors import ProblemError
from app.core.outbox import emit
from app.core.rbac import require_role
from app.core.storage import get_storage
from app.modules.auth.deps import CurrentUser, Session
from app.modules.docs import flow, render, service
from app.modules.docs.models import PipelineDoc
from app.modules.docs.schemas import (
    AssetIn,
    AssetOut,
    DepsIn,
    DiffOut,
    DocOut,
    DocPatch,
    FlowIn,
    LineageOut,
    PublishIn,
    VersionBrief,
    VersionOut,
)
from app.modules.pipelines import service as pipelines
from app.modules.pipelines.models import Pipeline
from app.modules.users.models import User

router = APIRouter(tags=["pipeline-docs"])
Writer = Annotated[User, Depends(require_role("monitor"))]
Publisher = Annotated[User, Depends(require_role("engineer"))]
IfMatch = Annotated[str | None, Header()]


async def _live(s: Session, ref: str) -> tuple[Pipeline, PipelineDoc]:
    p = await pipelines.get_by_ref(s, ref)
    return p, await service.get_or_create_doc(s, p)


async def _out(s: Session, p: Pipeline, doc: PipelineDoc, response: Response) -> DocOut:
    await s.refresh(doc)
    response.headers["ETag"] = etag(doc.version)
    return await service.doc_out(s, p, doc)


@router.get("/pipelines/{ref}/doc", response_model=DocOut)
async def get_doc(ref: str, s: Session, _: CurrentUser, response: Response) -> DocOut:
    p, doc = await _live(s, ref)
    await s.commit()  # first read creates the doc row
    return await _out(s, p, doc, response)


@router.put("/pipelines/{ref}/doc", response_model=DocOut)
async def put_doc(
    ref: str, body: DocPatch, s: Session, user: Writer, request: Request, response: Response,
    if_match: IfMatch = None,
) -> DocOut:  # fmt: skip
    p, doc = await _live(s, ref)
    check_if_match(doc.version, if_match)
    fields = body.model_dump(exclude_unset=True, mode="json")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(doc, k, v)
    service.touch(doc, user)
    await audit(s, request, actor_id=user.id, action="pipeline_doc.update",
                entity_type="pipeline_doc", entity_id=doc.id, after=list_keys(fields))  # fmt: skip
    await s.commit()
    return await _out(s, p, doc, response)


def list_keys(fields: dict[str, object]) -> dict[str, object]:
    return {"fields": sorted(fields)}


@router.put("/pipelines/{ref}/flow", response_model=DocOut)
async def put_flow(
    ref: str, body: FlowIn, s: Session, user: Writer, request: Request, response: Response
) -> DocOut:
    p, doc = await _live(s, ref)
    await flow.save_flow(s, p, body)
    service.touch(doc, user)
    await audit(s, request, actor_id=user.id, action="pipeline_doc.flow",
                entity_type="pipeline_doc", entity_id=doc.id,
                after={"stages": len(body.stages), "edges": len(body.edges)})  # fmt: skip
    await s.commit()
    return await _out(s, p, doc, response)


@router.put("/pipelines/{ref}/dependencies", response_model=DocOut)
async def put_dependencies(
    ref: str, body: DepsIn, s: Session, user: Writer, request: Request, response: Response
) -> DocOut:
    p, doc = await _live(s, ref)
    await flow.set_dependencies(s, p, body)
    service.touch(doc, user)
    await audit(s, request, actor_id=user.id, action="pipeline_doc.dependencies",
                entity_type="pipeline_doc", entity_id=doc.id,
                after={"upstream": len(body.upstream), "downstream": len(body.downstream)})  # fmt: skip
    await s.commit()
    return await _out(s, p, doc, response)


@router.post("/pipelines/{ref}/doc/submit-review", response_model=DocOut)
async def submit_review(
    ref: str, s: Session, user: Writer, request: Request, response: Response
) -> DocOut:
    p, doc = await _live(s, ref)
    service.submit_for_review(doc, user)
    await emit(s, "pipeline_doc", doc.id, "pipeline_doc.submitted_review",
               {"pipeline": p.slug, "actor_id": str(user.id)})  # fmt: skip
    await audit(s, request, actor_id=user.id, action="pipeline_doc.submit_review",
                entity_type="pipeline_doc", entity_id=doc.id)  # fmt: skip
    await s.commit()
    return await _out(s, p, doc, response)


@router.post("/pipelines/{ref}/doc/publish", response_model=DocOut)
async def publish(
    ref: str, body: PublishIn, s: Session, user: Publisher, request: Request, response: Response
) -> DocOut:
    p, doc = await _live(s, ref)
    v = await service.publish(s, p, doc, body.change_summary, user)
    await audit(s, request, actor_id=user.id, action="pipeline_doc.publish",
                entity_type="pipeline_doc", entity_id=doc.id, after={"version": v.version_no})  # fmt: skip
    await s.commit()
    return await _out(s, p, doc, response)


@router.get("/pipelines/{ref}/doc/versions", response_model=list[VersionBrief])
async def versions(ref: str, s: Session, _: CurrentUser) -> list[VersionBrief]:
    _p, doc = await _live(s, ref)
    await s.commit()
    return await service.list_versions(s, doc)


@router.get("/pipelines/{ref}/doc/versions/{n}", response_model=VersionOut)
async def version(ref: str, n: int, s: Session, _: CurrentUser) -> VersionOut:
    _p, doc = await _live(s, ref)
    await s.commit()
    return await service.version_out(s, doc, n)


@router.get("/pipelines/{ref}/doc/versions/{a}/diff/{b}", response_model=DiffOut)
async def diff(ref: str, a: int, b: int, s: Session, _: CurrentUser) -> DiffOut:
    _p, doc = await _live(s, ref)
    await s.commit()
    return await service.diff(s, doc, a, b)


@router.get(
    "/pipelines/{ref}/doc/export",
    responses={202: {"description": "PDF is being rendered; ask again in a few seconds"}},
)
async def export(
    ref: str, s: Session, _: CurrentUser,
    format: Literal["md", "html", "pdf"] = "md",
    version: Annotated[int | None, Query(ge=1)] = None,
) -> Response:  # fmt: skip
    """Markdown, HTML or PDF of a published version; md and html also export the live draft.
    PDF is rendered by the worker and cached per version (DOC-8): 202 until ready, then a signed URL."""
    p, doc = await _live(s, ref)
    if format == "pdf":
        if version is None:
            raise ProblemError(422, "PDF export needs a published version")
        v = await service.get_version(s, doc, version)
        storage = get_storage()
        if v.pdf_key and await storage.head(storage.exports_bucket, v.pdf_key):
            url = storage.presign_get(storage.exports_bucket, v.pdf_key, f"{p.slug}-v{version}.pdf")
            return JSONResponse({"status": "ready", "url": url})
        v.pdf_key = None
        await emit(
            s, "pipeline_doc", doc.id, "pipeline_doc.pdf_requested", {"version_id": str(v.id)}
        )
        await s.commit()
        return JSONResponse({"status": "pending"}, status_code=202)
    snapshot = None
    if version is not None:
        v = await service.get_version(s, doc, version)
        md, snapshot, stem = v.rendered_md, v.snapshot, f"{p.slug}-v{version}"
    else:
        md, stem = (await service.doc_out(s, p, doc)).rendered_md, f"{p.slug}-draft"
    await s.commit()
    if format == "md":
        body, mime = md, "text/markdown"
    else:
        body, mime = (
            service.to_html(md, p.name, snapshot or await _draft_snapshot(s, p, doc)),
            "text/html",
        )
    return Response(
        body, media_type=f"{mime}; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{stem}.{format}"'},
    )  # fmt: skip


async def _draft_snapshot(s: Session, p: Pipeline, doc: PipelineDoc) -> dict[str, Any]:
    return await render.build_model(s, p, doc)


# ---- assets (DOC-3) ----------------------------------------------------------------------------


@router.get("/assets", response_model=list[AssetOut])
async def list_assets(
    s: Session,
    _: CurrentUser,
    q: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[AssetOut]:
    return [flow.asset_out(a) for a in await flow.search_assets(s, q, limit)]


@router.post("/assets", response_model=AssetOut, status_code=201)
async def create_asset(body: AssetIn, s: Session, user: Writer, request: Request) -> AssetOut:
    a = await flow.create_asset(s, body)
    await audit(s, request, actor_id=user.id, action="asset.create", entity_type="data_asset",
                entity_id=a.id, after={"system": a.system, "name": a.name})  # fmt: skip
    await s.commit()
    return flow.asset_out(a)


@router.get("/assets/{asset_id}/lineage", response_model=LineageOut)
async def asset_lineage(asset_id: uuid.UUID, s: Session, _: CurrentUser) -> LineageOut:
    return await flow.lineage(s, asset_id)
