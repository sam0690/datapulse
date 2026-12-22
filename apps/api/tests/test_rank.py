import random

import pytest

from app.modules.tasks.rank import DIGITS, between


def test_first_and_append_and_prepend() -> None:
    first = between(None, None)
    assert first
    assert between(first, None) > first
    assert between(None, first) < first
    assert between(None, first) != ""


def test_between_is_strictly_between() -> None:
    a = between(None, None)
    b = between(a, None)
    m = between(a, b)
    assert a < m < b


def test_ranks_never_end_in_zero() -> None:
    rng = random.Random(1)
    ranks = [between(None, None)]
    for _ in range(500):
        i = rng.randrange(len(ranks) + 1)
        lo = ranks[i - 1] if i > 0 else None
        hi = ranks[i] if i < len(ranks) else None
        new = between(lo, hi)
        ranks.insert(i, new)
    assert all(not r.endswith("0") and r for r in ranks)
    assert ranks == sorted(ranks) and len(set(ranks)) == len(ranks)  # order kept, all distinct


def test_hammering_one_gap_stays_short() -> None:
    lo, hi = between(None, None), None
    hi = between(lo, None)
    for _ in range(200):  # always insert right after lo: worst case for string growth
        hi = between(lo, hi)
    assert lo < hi and len(hi) < 220


def test_appending_many_grows_slowly() -> None:
    r = between(None, None)
    for _ in range(300):
        nxt = between(r, None)
        assert nxt > r
        r = nxt
    # ponytail: appends grow ~1 char per 6 cards (300 cards -> ~50 chars). Fine for a Kanban column;
    # renumber the column evenly if a rank ever passes ~100 chars.
    assert len(r) <= 60


def test_bad_input() -> None:
    with pytest.raises(ValueError):
        between("b", "a")
    with pytest.raises(ValueError):
        between("a", "a")
    with pytest.raises(ValueError):
        between("a0", None)
    assert set(between(None, None)) <= set(DIGITS)
