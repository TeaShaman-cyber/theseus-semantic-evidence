"""Evidence aggregation for a caller-established identical observable scope.

Bounds are conditional claims, not certified by this module. Candidate agreement
does not establish reachability or soundness. Source families are not votes.
"""

from collections.abc import Iterable, Mapping
from typing import TypedDict


class Evidence(TypedDict):
    id: str
    scope: str
    kind: str
    values: list[int]
    family: str
    reason: str | None


class Result(TypedDict):
    status: str
    witnesses: list[int]
    candidates: list[int]
    bound: list[int] | None
    unknowns: list[str]
    sources: list[str]
    evidence: list[Evidence]
    families: list[str]
    candidate_outside_bound: list[int]


def _normalize(scope: str, row: Mapping[str, object]) -> Evidence:
    if set(row) != {"id", "scope", "kind", "values", "family", "reason"} or row["scope"] != scope:
        raise ValueError("schema or scope mismatch")
    identity, family = row["id"], row["family"]
    if not isinstance(identity, str) or not identity or not isinstance(family, str) or not family:
        raise ValueError("identity")
    kind, values, reason = row["kind"], row["values"], row["reason"]
    if not isinstance(kind, str) or kind not in ("bound", "candidate", "witness", "unknown"):
        raise ValueError("kind")
    if not isinstance(values, list) or any(type(x) is not int or x < 0 for x in values):
        raise ValueError("values")
    if reason is not None and not isinstance(reason, str):
        raise ValueError("reason")
    if kind == "unknown" and (values or not reason):
        raise ValueError("unknown payload")
    if kind in ("candidate", "witness") and not values:
        raise ValueError("empty claim")
    return Evidence(
        id=identity,
        scope=scope,
        kind=kind,
        values=sorted(set(values)),
        family=family,
        reason=reason,
    )


def _status(witnesses: set[int], candidates: set[int], bound: set[int] | None) -> str:
    if bound is not None and not witnesses <= bound:
        return "CONFLICT"
    if bound is not None and not bound:
        return "BOUND_EMPTY"
    if witnesses:
        return "OBSERVED" if bound is None else "OBSERVED_BOUNDED"
    if bound is not None:
        return "BOUNDED"
    if candidates:
        return "CANDIDATE"
    return "UNKNOWN"


def combine(scope: str, rows: Iterable[Mapping[str, object]]) -> Result:
    """Keep distinct evidence kinds and aggregate without promoting candidates."""
    if not isinstance(scope, str) or not scope:
        raise ValueError("scope")
    by_id: dict[str, Evidence] = {}
    for row in rows:
        item = _normalize(scope, row)
        identity = item["id"]
        if identity in by_id and by_id[identity] != item:
            raise ValueError("identity collision")
        by_id[identity] = item
    witnesses: set[int] = set()
    candidates: set[int] = set()
    bound: set[int] | None = None
    unknowns: list[str] = []
    evidence = [by_id[key] for key in sorted(by_id)]
    for item in evidence:
        values = set(item["values"])
        kind = item["kind"]
        if kind == "witness":
            witnesses |= values
        elif kind == "candidate":
            candidates |= values
        elif kind == "bound":
            bound = values if bound is None else bound & values
        else:
            unknowns.append(item["id"])
    return Result(
        status=_status(witnesses, candidates, bound),
        witnesses=sorted(witnesses),
        candidates=sorted(candidates),
        bound=None if bound is None else sorted(bound),
        unknowns=unknowns,
        sources=sorted(by_id),
        evidence=evidence,
        families=sorted({item["family"] for item in evidence}),
        candidate_outside_bound=[] if bound is None else sorted(candidates - bound),
    )
