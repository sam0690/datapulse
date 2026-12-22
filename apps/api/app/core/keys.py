from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

_SQL = text("""
INSERT INTO key_sequences (scope, next_val) VALUES (:scope, 2)
ON CONFLICT (scope) DO UPDATE SET next_val = key_sequences.next_val + 1
RETURNING next_val - 1
""")


async def next_key(s: AsyncSession, scope: str) -> str:
    """'INC' -> 'INC-1', 'INC-2', ... Row lock serialises concurrent callers (§8.9).

    Call inside the same transaction as the insert so a rollback also rolls the counter back.
    """
    n = (await s.execute(_SQL, {"scope": scope})).scalar_one()
    return f"{scope}-{n}"
