from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

_SQL = text("""
SELECT p.slug, p.name, d.status, d.current_version
FROM pipeline_docs d JOIN pipelines p ON p.id = d.pipeline_id
WHERE p.archived_at IS NULL AND (
  d.search_vector @@ websearch_to_tsquery('english', :q)
  OR EXISTS (SELECT 1 FROM pipeline_stages st WHERE st.pipeline_id = p.id
             AND (st.name ILIKE :like OR st.description ILIKE :like OR st.runbook ILIKE :like))
  OR EXISTS (SELECT 1 FROM stage_assets sa JOIN pipeline_stages st ON st.id = sa.stage_id
             JOIN data_assets a ON a.id = sa.asset_id WHERE st.pipeline_id = p.id AND a.name ILIKE :like)
)
ORDER BY ts_rank(d.search_vector, websearch_to_tsquery('english', :q)) DESC, p.name
LIMIT :n
""")


async def search(s: AsyncSession, q: str, limit: int) -> list[tuple[str, str, str]]:
    """(pipeline slug, title, one line of context) per matching doc."""
    """DOC-12: narrative text, stage names/descriptions/runbooks and asset names."""
    like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    rows = await s.execute(_SQL, {"q": q, "like": like, "n": limit})
    return [
        (
            slug,
            f"{name}: flow doc",
            f"v{ver} published" if status == "published" else f"{status.replace('_', ' ')}, v{ver}",
        )
        for slug, name, status, ver in rows.all()
    ]
