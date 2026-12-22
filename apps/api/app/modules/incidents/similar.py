"""'Seen before' suggestions (SRCH-4, SRCH-5, PRD §9.2).

score = w_exact * (same fingerprint) + w_trgm * trigram similarity of the normalised errors
      + w_fts * full-text rank + w_pipeline * (same pipeline).
Weights live in Settings so they can be tuned from what users actually link.
"""

import re

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.incidents.normalize import fingerprint, normalize
from app.modules.incidents.schemas import SimilarIn, SimilarOut

LIMIT = 5
_WORD = re.compile(r"[a-z][a-z0-9_]{2,}")
NO_MATCH = "zzzznomatchzzzz"

_SQL = text("""
SELECT i.key, i.title, i.status, i.severity, i.failed_at, i.root_cause, i.resolution, i.fix_type,
       p.name AS pipeline_name, cc.name AS cause,
       (i.error_fingerprint = :fp) AS exact,
       (i.pipeline_id = :pid) AS same_pipeline,
       similarity(i.error_normalized, :norm) AS trgm,
       (:w_exact * (CASE WHEN i.error_fingerprint = :fp THEN 1.0 ELSE 0.0 END)
        + :w_trgm * similarity(i.error_normalized, :norm)
        + :w_fts * LEAST(ts_rank_cd(i.search_vector, q.tsq), 1.0)
        + :w_pipeline * (CASE WHEN i.pipeline_id = :pid THEN 1.0 ELSE 0.0 END)) AS score
FROM incidents i
JOIN pipelines p ON p.id = i.pipeline_id
LEFT JOIN cause_categories cc ON cc.id = i.cause_category_id
CROSS JOIN (SELECT to_tsquery('english', :tsq) AS tsq) q
WHERE i.deleted_at IS NULL
  AND (i.error_fingerprint = :fp OR i.error_normalized % :norm OR i.search_vector @@ q.tsq)
  AND (CAST(:exclude AS text) IS NULL OR i.key <> :exclude)
ORDER BY score DESC, i.failed_at DESC
LIMIT :lim
""")


def _tsquery(norm: str, title: str | None) -> str:
    """OR of the distinctive words: a repeat only needs to share some of them."""
    words = list(dict.fromkeys(_WORD.findall(norm + " " + (title or "").lower())))[:25]
    return " | ".join(words) or NO_MATCH


def _reason(exact: bool, same: bool, pct: int, has_fix: bool) -> str:
    parts = ["exact repeat"] if exact else [f"{pct}% error match"]
    if same:
        parts.insert(0, "same pipeline")
    if has_fix:
        parts.append("has a fix")
    return ", ".join(parts)


async def find_similar(s: AsyncSession, body: SimilarIn) -> list[SimilarOut]:
    cfg = get_settings()
    norm = normalize(body.error_message)
    await s.execute(text("SET LOCAL pg_trgm.similarity_threshold = 0.3"))
    rows = (
        await s.execute(
            _SQL,
            {
                "fp": fingerprint(body.error_message), "norm": norm, "pid": body.pipeline_id,
                "tsq": _tsquery(norm, body.title), "exclude": body.exclude_key.upper() if body.exclude_key else None,
                "w_exact": cfg.similar_w_exact, "w_trgm": cfg.similar_w_trgm,
                "w_fts": cfg.similar_w_fts, "w_pipeline": cfg.similar_w_pipeline, "lim": LIMIT,
            },
        )
    ).mappings().all()  # fmt: skip
    out = []
    for r in rows:
        pct = round(float(r["trgm"] or 0) * 100)  # NULL when the row has no normalised error
        out.append(
            SimilarOut(
                key=r["key"], title=r["title"], status=r["status"], severity=r["severity"],
                pipeline_name=r["pipeline_name"], failed_at=r["failed_at"], score=round(float(r["score"] or 0), 3),
                exact_match=bool(r["exact"]), same_pipeline=bool(r["same_pipeline"]), error_match_pct=pct,
                reason=_reason(bool(r["exact"]), bool(r["same_pipeline"]), pct, bool(r["resolution"])),
                root_cause=r["root_cause"], resolution=r["resolution"], fix_type=r["fix_type"], cause_category=r["cause"],
            )
        )  # fmt: skip
    return out
