import pytest

from app.modules.incidents import workflow as w

OK = [
    ("open", "investigating"), ("open", "resolved"), ("open", "closed"),
    ("investigating", "mitigated"), ("investigating", "resolved"), ("investigating", "open"),
    ("mitigated", "investigating"), ("mitigated", "resolved"),
    ("resolved", "closed"), ("resolved", "reopened"),
    ("closed", "reopened"),
    ("reopened", "investigating"), ("reopened", "resolved"),
]  # fmt: skip
ALL = list(w.TRANSITIONS)


@pytest.mark.parametrize("frm,to", OK)
def test_allowed(frm: str, to: str) -> None:
    assert w.can_transition(frm, to)


@pytest.mark.parametrize("frm", ALL)
@pytest.mark.parametrize("to", ALL)
def test_everything_else_is_refused(frm: str, to: str) -> None:
    assert w.can_transition(frm, to) == ((frm, to) in OK)


def test_resolve_needs_all_four_fields() -> None:
    assert w.missing_for_resolve({}) == list(w.RESOLVE_REQUIRED)
    full = {"cause_category_id": 1, "root_cause": "x", "resolution": "y", "resolved_by_id": "u"}
    assert w.missing_for_resolve(full) == []
    assert w.missing_for_resolve({**full, "root_cause": "   "}) == ["root_cause"]


def test_close_is_lead_only() -> None:
    assert w.min_role_for("closed") == "lead"
    assert w.min_role_for("investigating") == "monitor"
