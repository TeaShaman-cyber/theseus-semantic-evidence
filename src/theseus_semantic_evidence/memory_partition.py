"""Finite conditional replay, not an unrestricted symbolic path solver."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from itertools import product
from math import prod
from typing import Any, Literal

from .memory import ByteMemory
from .memory_evaluator import (
    MemoryBudget,
    MemoryEvaluation,
    MemoryScope,
    _prepare_memory,
    _replay_prepared,
)
from .memory_prefix import _guard_class, _PrefixCache, _seed_kinds

Domains = tuple[tuple[int, tuple[int, ...]], ...]
DEFAULT_PREFIX_NODES = 4096


@dataclass(frozen=True)
class PartitionBudget:
    cases: int = 16
    operations: int = 4096
    blocks: int = 4096

    def __post_init__(self) -> None:
        if any(type(n) is not int or n < 0 for n in (self.cases, self.operations, self.blocks)):
            raise ValueError("partition budget")


@dataclass(frozen=True)
class PartitionEvaluation:
    scope: MemoryScope
    domains: Domains
    budget: PartitionBudget
    cases: tuple[MemoryEvaluation, ...]
    unvisited: int
    operations: int
    blocks: int

    @property
    def common_return(self) -> int | None:
        """A common concrete result conditional on the supplied finite domains."""
        if self.unvisited or not self.cases:
            return None
        first = self.cases[0].return_value
        if any(c.status != "RETURN" or c.return_value != first for c in self.cases):
            return None
        return first


def _domain_size(domains: Domains, scope: MemoryScope) -> int:
    if type(domains) is not tuple:
        raise ValueError("domain tuple")
    fixed = dict(scope.seeds)
    seen = set(fixed)
    rows = len(fixed) + len(scope.spaces) + len(scope.initial.spaces)
    for row in domains:
        if type(row) is not tuple or len(row) != 2:
            raise ValueError("domain row")
        key, values = row
        if type(key) is not int or not 0 <= key < 2**64 or key in seen:
            raise ValueError("domain parameter")
        if type(values) is not tuple or not values:
            raise ValueError("domain values")
        rows += 1 + len(values)
        if rows > scope.budget.assumptions:
            raise ValueError("assumption limit")
        if any(type(v) is not int or not 0 <= v < 2**64 for v in values):
            raise ValueError("domain value")
        if len(set(values)) != len(values):
            raise ValueError("domain duplicate")
        seen.add(key)
    return prod(len(values) for _, values in domains)


def _possible_reuse(kinds: Mapping[int, bool], domains: Domains, cap: int) -> bool:
    """Could the first cap assignments repeat an observation key?

    Domains have already been validated distinct and nonempty. Exact
    coordinates cannot collide, and effective budgets only refine keys.
    """
    stride = 1
    for key, values in reversed(domains):
        if stride >= cap:
            return False
        if key not in kinds:
            if len(values) > 1:
                return True
        elif kinds[key]:
            seen: set[int | None] = set()
            for j, value in enumerate(values):
                if j * stride >= cap:
                    break
                cls = _guard_class(value)
                if cls in seen:
                    return True
                seen.add(cls)
        stride *= len(values)
    return False


ReplayKey = tuple[tuple[int | None, ...], MemoryBudget]


def _replay_key(
    kinds: Mapping[int, bool],
    keys: tuple[int, ...],
    assignment: tuple[int, ...],
    limits: MemoryBudget,
) -> ReplayKey:
    return (
        tuple(
            _guard_class(v) if kinds[k] else v
            for k, v in zip(keys, assignment, strict=True)
            if k in kinds
        ),
        limits,
    )


def _reuse_replay(
    packet: dict[str, Any],
    scope: MemoryScope,
    key: ReplayKey,
    cache: dict[ReplayKey, MemoryEvaluation],
) -> MemoryEvaluation:
    if key not in cache:
        cache[key] = _replay_prepared(packet, scope)
        return cache[key]
    return replace(cache[key], scope=scope)


def evaluate_partition(
    raw: bytes,
    record: dict[str, Any],
    seeds: Mapping[int, int],
    memory: ByteMemory,
    *,
    spaces: Mapping[int, str],
    domains: Domains,
    budget: PartitionBudget,
    replay_budget: MemoryBudget,
    cache_replays: bool | Literal["auto", "prefix"] = False,
    prefix_nodes: int = DEFAULT_PREFIX_NODES,
) -> PartitionEvaluation:
    """Replay the declared Cartesian seed domain, preserving per-case provenance.

    No assumption that the declared domain exhausts a real target's inputs.
    Unvisited assignments and incomplete attempted cases are never discarded.
    Aggregate budgets count logical dispatches and entered blocks, not runtime.
    Opt-in replay reuse is local to this invocation and preserves case scopes.
    Auto mode skips reuse when the case-budget prefix cannot repeat a key.
    Prefix mode shares block-local observations and expires dead cache entries.
    prefix_nodes bounds retained entries, not total memory or logical work.
    """
    if type(cache_replays) not in (bool, str) or cache_replays not in (
        False,
        True,
        "auto",
        "prefix",
    ):
        raise ValueError("cache mode")
    if type(prefix_nodes) is not int or prefix_nodes < 0:
        raise ValueError("prefix nodes")
    packet, scope = _prepare_memory(raw, record, seeds, memory, spaces, replay_budget, True)
    total = _domain_size(domains, scope)
    # No inter-case reuse is possible with zero retention or at most one case.
    if cache_replays == "prefix" and (prefix_nodes == 0 or min(total, budget.cases) <= 1):
        cache_replays = False
    keys = tuple(key for key, _ in domains)
    cases: list[MemoryEvaluation] = []
    prefix = (
        _PrefixCache(packet, scope, domains, prefix_nodes, min(total, budget.cases))
        if cache_replays == "prefix"
        else None
    )
    kinds = _seed_kinds(packet) if cache_replays and prefix is None else {}
    use_cache = (
        _possible_reuse(kinds, domains, budget.cases) if cache_replays == "auto" else cache_replays
    )
    cache: dict[ReplayKey, MemoryEvaluation] = {}
    operations = blocks = 0
    for rank, assignment in enumerate(product(*(values for _, values in domains))):
        if len(cases) == budget.cases or operations == budget.operations or blocks == budget.blocks:
            break
        concrete = dict(scope.seeds)
        concrete.update(zip(keys, assignment))
        limits = replace(
            replay_budget,
            operations=min(replay_budget.operations, budget.operations - operations),
            blocks=min(replay_budget.blocks, budget.blocks - blocks),
        )
        actual_scope = replace(scope, seeds=tuple(sorted(concrete.items())), budget=limits)
        if prefix is not None:
            result = prefix.replay(actual_scope, rank)
        elif use_cache:
            result = _reuse_replay(
                packet, actual_scope, _replay_key(kinds, keys, assignment, limits), cache
            )
        else:
            result = _replay_prepared(packet, actual_scope)
        cases.append(result)
        operations += result.dispatched
        blocks += len(result.history)
    return PartitionEvaluation(
        scope, domains, budget, tuple(cases), total - len(cases), operations, blocks
    )
