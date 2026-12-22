from fastapi import HTTPException


def etag(version: int) -> str:
    return f'"{version}"'


def check_if_match(current_version: int, if_match: str | None) -> None:
    """Optimistic lock (§7.3.7): 428 if header missing, 409 if stale."""
    if if_match is None:
        raise HTTPException(428, "If-Match header required")
    if if_match.strip().removeprefix("W/").strip('"') != str(current_version):
        raise HTTPException(409, "Resource was modified; reload and retry")
