"""Fractional ranks for ordering cards inside a column (TSK-4). Pure functions.

A rank is a string over 0-9A-Za-z (ASCII order = digit order) that never ends in "0".
`between(a, b)` returns a rank strictly between a and b, so a drag only rewrites ONE row
instead of renumbering the column. None means "no neighbour on that side".
"""

DIGITS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
BASE = len(DIGITS)


def _mid(a: str, b: str | None) -> str:
    if b is not None and a >= b:
        raise ValueError(f"{a!r} must sort before {b!r}")
    if a.endswith("0") or (b is not None and b.endswith("0")):
        raise ValueError("ranks never end in 0")
    if b:
        n = 0  # shared prefix, treating a as padded with zeros
        while (a[n] if n < len(a) else "0") == b[n]:
            n += 1
        if n:
            return b[:n] + _mid(a[n:], b[n:])
    da = DIGITS.index(a[0]) if a else 0
    db = DIGITS.index(b[0]) if b else BASE
    if db - da > 1:
        return DIGITS[round(0.5 * (da + db))]
    if b and len(b) > 1:  # consecutive digits, b has more: its first digit is already between
        return b[:1]
    return DIGITS[da] + _mid(a[1:], None)


def between(before: str | None, after: str | None) -> str:
    """Rank that sorts after `before` and before `after` (either may be None)."""
    return _mid(before or "", after or None)
