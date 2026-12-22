"""Incident status rules (PRD Appendix A, INC-3, INC-6). Pure functions, no I/O."""

from typing import Any

TRANSITIONS: dict[str, set[str]] = {
    "open": {"investigating", "resolved", "closed"},  # closed only as a duplicate
    "investigating": {"mitigated", "resolved", "open"},
    "mitigated": {"investigating", "resolved"},
    "resolved": {"closed", "reopened"},
    "closed": {"reopened"},
    "reopened": {"investigating", "resolved"},
}

# INC-6: required to enter `resolved`. resolved_by defaults to the actor in the service.
RESOLVE_REQUIRED = ("cause_category_id", "root_cause", "resolution", "resolved_by_id")


def can_transition(frm: str, to: str) -> bool:
    return to in TRANSITIONS.get(frm, set())


def allowed_next(frm: str) -> list[str]:
    return sorted(TRANSITIONS.get(frm, set()))


def missing_for_resolve(fields: dict[str, Any]) -> list[str]:
    """Names of INC-6 fields that are absent or blank."""
    out = []
    for name in RESOLVE_REQUIRED:
        v = fields.get(name)
        if v is None or (isinstance(v, str) and not v.strip()):
            out.append(name)
    return out


def min_role_for(to: str) -> str:
    """Closing is a Lead action (role table, §3); everything else a Monitor can do."""
    return "lead" if to == "closed" else "monitor"
