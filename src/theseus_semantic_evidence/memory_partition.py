"""Finite conditional replay, not an unrestricted symbolic path solver."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from itertools import product
from math import prod
from typing import Any

from .memory import ByteMemory
from .memory_evaluator import (
    MemoryBudget,
    MemoryEvaluation,
    MemoryScope,
    _prepare_memory,
    _replay_prepared,
)

Domains = tuple[tuple[int, tuple[int, ...]], ...]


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
) -> PartitionEvaluation:
    """Replay the declared Cartesian seed domain, preserving per-case provenance.

    No assumption that the declared domain exhausts a real target's inputs.
    Unvisited assignments and incomplete attempted cases are never discarded.
    Aggregate budgets count logical dispatches and entered blocks, not runtime.
    """
    packet, scope = _prepare_memory(raw, record, seeds, memory, spaces, replay_budget, True)
    total = _domain_size(domains, scope)
    keys = tuple(key for key, _ in domains)
    cases: list[MemoryEvaluation] = []
    operations = blocks = 0
    for assignment in product(*(values for _, values in domains)):
        if len(cases) == budget.cases or operations == budget.operations or blocks == budget.blocks:
            break
        concrete = dict(scope.seeds)
        concrete.update(zip(keys, assignment))
        limits = replace(
            replay_budget,
            operations=min(replay_budget.operations, budget.operations - operations),
            blocks=min(replay_budget.blocks, budget.blocks - blocks),
        )
        result = _replay_prepared(
            packet, replace(scope, seeds=tuple(sorted(concrete.items())), budget=limits)
        )
        cases.append(result)
        operations += result.dispatched
        blocks += len(result.history)
    return PartitionEvaluation(
        scope, domains, budget, tuple(cases), total - len(cases), operations, blocks
    )
