"""Invocation-local prefix replay with bounded retention and ordered expiry."""

from bisect import bisect_left
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from heapq import heappop, heappush
from typing import Any

from .memory_evaluator import MemoryBudget, MemoryEvaluation, MemoryScope, _execute_block, _Replay

Domains = tuple[tuple[int, tuple[int, ...]], ...]


def _seed_kinds(packet: dict[str, Any]) -> dict[int, bool]:
    """True means every occurrence is a direct one-byte branch guard."""
    kinds: dict[int, bool] = {}
    for block in packet["blocks"]:
        for op in block["ops"]:
            for index, operand in enumerate(op["inputs"]):
                if "param" not in operand:
                    continue
                key = operand["param"]
                guard = (
                    op["code"] == "CBRANCH"
                    and index == 1
                    and operand["size"] == 1
                    and operand["space"] in ("register", "unique")
                    and "def" not in operand
                )
                kinds[key] = kinds.get(key, True) and guard
    return kinds


def _guard_class(value: int) -> int | None:
    return int(value != 0) if value < 256 else None


@dataclass(frozen=True)
class _Coordinate:
    index: int
    stride: int
    exact: Mapping[int, int]
    guard: Mapping[int | None, int]


def _coordinates(domains: Domains) -> dict[int, _Coordinate]:
    stride = 1
    result: dict[int, _Coordinate] = {}
    for i in reversed(range(len(domains))):
        k, values = domains[i]
        result[k] = _Coordinate(
            i,
            stride,
            {v: j for j, v in enumerate(values)},
            {_guard_class(v): j for j, v in enumerate(values)},
        )
        stride *= len(values)
    return result


def _last_rank_within(
    choices: tuple[Sequence[int], ...],
    strides: tuple[int, ...],
    case_cap: int,
) -> int:
    """Greatest compatible rank below case_cap (or -1 when none exists).

    Choices are ordered nonempty sets of valid mixed-radix digits. At each
    coordinate, a smaller digit allows the maximal suffix. A matching digit
    instead continues the search under the remaining upper bound.
    """
    suffix = sum(xs[-1] * stride for xs, stride in zip(choices, strides, strict=True))
    prefix = 0
    remainder = case_cap - 1
    best = -1
    for xs, stride in zip(choices, strides, strict=True):
        suffix -= xs[-1] * stride
        digit, remainder = divmod(remainder, stride)
        pos = bisect_left(xs, digit)
        if pos:
            best = prefix + xs[pos - 1] * stride + suffix
        if pos == len(xs) or xs[pos] != digit:
            return best
        prefix += digit * stride
    return prefix


@dataclass(frozen=True, eq=False)
class _Node:
    local: MemoryEvaluation
    bid: int
    slot: int | None
    maxima: tuple[int, ...]
    parent: "_Node | None"
    token: int | None


Key = tuple[int, MemoryBudget, tuple[int | None, ...]]


def _materialize(node: _Node, scope: MemoryScope) -> MemoryEvaluation:
    chain: list[MemoryEvaluation] = []
    cursor = node
    while cursor.parent is not None:
        chain.append(cursor.local)
        cursor = cursor.parent
    snap = node.local
    return replace(
        snap,
        scope=scope,
        status="BLOCK_LIMIT" if snap.status == "PREFIX" else snap.status,
        events=tuple(e for part in reversed(chain) for e in part.events),
        history=tuple(b for part in reversed(chain) for b in part.history),
        edges=tuple(e for part in reversed(chain) for e in part.edges),
    )


def _advance(
    node: _Node,
    block: dict[str, Any],
    scope: MemoryScope,
    seeds: Mapping[int, int],
    spaces: Mapping[int, str],
) -> tuple[MemoryEvaluation, int, int | None]:
    snap = node.local
    state = _Replay(snap.memory, dict(snap.values), [], scope, snap.dispatched, [node.bid])
    choice = _execute_block(block, node.slot, state, seeds, spaces)
    if isinstance(choice, MemoryEvaluation):
        return choice, node.bid, node.slot
    if not block["edges"]:
        return state.result("MISSING_RETURN"), node.bid, node.slot
    (edge,) = [e for e in block["edges"] if choice is None or e["dst"] == choice]
    state.edges.append((node.bid, edge["out"], edge["dst"], edge["in"]))
    return state.result("PREFIX"), int(edge["dst"]), int(edge["in"])


class _PrefixCache:
    """Only exact parent identity and sufficient block observations can match.

    Entries point to parents, never children. Heap keys do not hold snapshots.
    An uncached parent cannot be reached by another replay, so its descendants
    need not enter the cache. No reference cycles or persistent cache state.
    """

    def __init__(
        self,
        packet: dict[str, Any],
        scope: MemoryScope,
        domains: Domains,
        cap: int,
        case_cap: int,
    ) -> None:
        self.blocks = {b["id"]: b for b in packet["blocks"]}
        self.kinds = {
            b: tuple(sorted(_seed_kinds({"blocks": [v]}).items())) for b, v in self.blocks.items()
        }
        self.coordinates = _coordinates(domains)
        self.root = _Node(
            _Replay(scope.initial, {}, [], scope).result("PREFIX"),
            0,
            None,
            tuple(len(v) - 1 for _, v in domains),
            None,
            0,
        )
        self.spaces = dict(scope.spaces)
        self.cap = cap
        self.case_cap = case_cap
        self.entries: dict[Key, _Node] = {}
        self.expiry: list[tuple[int, int, Key]] = []
        self.serial = 0

    def _expire(self, rank: int) -> None:
        while self.expiry and self.expiry[0][0] < rank:
            _, _, key = heappop(self.expiry)
            del self.entries[key]

    def _refine(
        self,
        node: _Node,
        seeds: Mapping[int, int],
    ) -> tuple[tuple[int, ...], int]:
        maxima = list(node.maxima)
        for k, guard in self.kinds[node.bid]:
            if k not in self.coordinates:
                continue
            c = self.coordinates[k]
            value = seeds[k]
            bound = c.guard[_guard_class(value)] if guard else c.exact[value]
            maxima[c.index] = min(maxima[c.index], bound)
        latest = sum(maxima[c.index] * c.stride for c in self.coordinates.values())
        return tuple(maxima), latest

    def _bounded_latest(self, node: _Node, seeds: Mapping[int, int]) -> int:
        # Only needed when the full-domain bound crosses the case cap.
        # Recover constraints from the actual prefix, including this block.
        kinds: dict[int, bool] = {}
        cursor: _Node | None = node
        while cursor is not None:
            for k, guard in self.kinds[cursor.bid]:
                kinds[k] = kinds.get(k, True) and guard
            cursor = cursor.parent
        choices: list[Sequence[int]] = []
        strides: list[int] = []
        for k, c in reversed(self.coordinates.items()):
            strides.append(c.stride)
            if k not in kinds:
                choices.append(range(len(c.exact)))
            elif kinds[k]:
                cls = _guard_class(seeds[k])
                choices.append(tuple(i for v, i in c.exact.items() if _guard_class(v) == cls))
            else:
                choices.append((c.exact[seeds[k]],))
        return _last_rank_within(tuple(choices), tuple(strides), self.case_cap)

    def _key(self, node: _Node, scope: MemoryScope, seeds: Mapping[int, int]) -> Key:
        # Only called for retained parents, including the root.
        assert node.token is not None
        observations = tuple(
            _guard_class(seeds[k]) if guard and k in seeds else seeds.get(k)
            for k, guard in self.kinds[node.bid]
        )
        return node.token, scope.budget, observations

    def _child(
        self,
        node: _Node,
        scope: MemoryScope,
        seeds: Mapping[int, int],
        rank: int,
    ) -> _Node:
        key = self._key(node, scope, seeds) if node.token is not None else None
        if key is not None and key in self.entries:
            return self.entries[key]
        local, bid, slot = _advance(node, self.blocks[node.bid], scope, seeds, self.spaces)
        maxima, token = node.maxima, None
        if key is not None and len(self.entries) < self.cap and rank + 1 < self.case_cap:
            maxima, latest = self._refine(node, seeds)
            if latest >= self.case_cap:
                latest = self._bounded_latest(node, seeds)
            if latest > rank:
                self.serial += 1
                token = self.serial
                heappush(self.expiry, (latest, token, key))
        child = _Node(local, bid, slot, maxima, node, token)
        if token is not None:
            assert key is not None
            self.entries[key] = child
        return child

    def replay(self, scope: MemoryScope, rank: int) -> MemoryEvaluation:
        self._expire(rank)
        seeds = dict(scope.seeds)
        node = self.root
        for _ in range(scope.budget.blocks):
            if node.local.status != "PREFIX":
                break
            node = self._child(node, scope, seeds, rank)
        return _materialize(node, scope)
