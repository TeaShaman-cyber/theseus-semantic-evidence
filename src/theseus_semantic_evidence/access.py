"""Lossless source sequences and a separate byte-access set projection.

Scope is a caller-established opaque identity, as in fusion.combine. A matching
projection does not certify analyzer semantics or physical transaction order.
"""

from collections.abc import Iterable, Mapping
from typing import TypedDict

from .fusion import combine

Access = tuple[str, str, int, int]
ADDRESS_LIMIT = 2**64


class AccessEvidence(TypedDict):
    id: str
    scope: str
    kind: str
    values: list[Access]
    family: str
    reason: str | None


class AccessResult(TypedDict):
    status: str
    witnesses: list[Access]
    candidates: list[Access]
    bound: list[Access] | None
    unknowns: list[str]
    sources: list[str]
    evidence: list[AccessEvidence]
    families: list[str]
    candidate_outside_bound: list[Access]
    input_occurrences: dict[str, int]
    source_values: dict[str, list[Access]]


def _access(value: object) -> Access:
    if not isinstance(value, list) or len(value) != 4:
        raise ValueError("access shape")
    space, direction, address, width = value
    if not isinstance(space, str) or not space or direction not in ("READ", "WRITE"):
        raise ValueError("access fields")
    if type(address) is not int or type(width) is not int:
        raise ValueError("access fields")
    if address < 0 or not 0 < width <= ADDRESS_LIMIT - address:
        raise ValueError("access fields")
    return space, direction, address, width


def merge(scope: str, rows: Iterable[Mapping[str, object]]) -> AccessResult:
    """Compare only identical scopes; retain original order per evidence ID."""
    sequences: dict[str, list[Access]] = {}
    original: list[tuple[Mapping[str, object], list[Access]]] = []
    for row in rows:
        identity, values = row.get("id"), row.get("values")
        if not isinstance(identity, str):
            raise ValueError("identity")  # noqa: TRY004 - match fusion schema errors
        if not isinstance(values, list):
            raise ValueError("values")  # noqa: TRY004 - match fusion schema errors
        events = [_access(value) for value in values]
        if identity in sequences and sequences[identity] != events:
            raise ValueError("source sequence collision")
        sequences[identity] = events
        original.append((dict(row), events))

    table = sorted({event for events in sequences.values() for event in events})
    lookup = {event: index for index, event in enumerate(table)}
    result = combine(
        scope, ({**row, "values": [lookup[event] for event in events]} for row, events in original)
    )

    def decode(values: list[int]) -> list[Access]:
        return [table[index] for index in values]

    return AccessResult(
        status=result["status"],
        witnesses=decode(result["witnesses"]),
        candidates=decode(result["candidates"]),
        bound=None if result["bound"] is None else decode(result["bound"]),
        unknowns=result["unknowns"],
        sources=result["sources"],
        evidence=[
            AccessEvidence(**{**row, "values": decode(row["values"])}) for row in result["evidence"]
        ],
        families=result["families"],
        candidate_outside_bound=decode(result["candidate_outside_bound"]),
        input_occurrences={identity: len(sequences[identity]) for identity in result["sources"]},
        source_values={identity: sequences[identity] for identity in result["sources"]},
    )
