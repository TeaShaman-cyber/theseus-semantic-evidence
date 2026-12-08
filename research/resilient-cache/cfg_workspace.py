"""Research-only sequential replay workspace; immutable evidence at every boundary."""
from collections.abc import Mapping
from dataclasses import replace
from heapq import heappush
from itertools import product
from types import MappingProxyType
from typing import Any,Literal
from theseus_semantic_evidence.memory import ByteMemory
from theseus_semantic_evidence.memory_evaluator import (
    MemoryBudget,MemoryScope,MemoryEvaluation,_Replay,_prepare_memory,_execute_block)
from theseus_semantic_evidence.memory_prefix import _PrefixCache,_Node,_seed_kinds
from theseus_semantic_evidence.memory_partition import (
    PartitionBudget,PartitionEvaluation,Domains,DEFAULT_PREFIX_NODES,ReplayKey,
    _domain_size,_possible_reuse,_replay_key)
from working_memory import WorkingMemory

class LocalMemory:
    """Lazy copy-on-first-write, never expose mutable cell map."""
    __slots__=('_initial','_work','_view')
    def __init__(self,initial):
        self._initial=initial;self._work=None;self._view=initial.known
    @property
    def spaces(self):return self._initial.spaces
    @property
    def known(self):return self._view
    def read_int(self,*args):
        return (self._initial if self._work is None else self._work).read_int(*args)
    def write_int(self,space,address,width,value):
        if self._work is None:
            w=WorkingMemory(self._initial)
            w.write_int(space,address,width,value)
            self._work=w;self._view=MappingProxyType(w._known)
        else:self._work.write_int(space,address,width,value)
        return self
    def snapshot(self):
        return self._initial if self._work is None else self._work.snapshot()

class WorkspaceReplay(_Replay):
    def __init__(self,memory,*args,**kwargs):
        super().__init__(LocalMemory(memory),*args,**kwargs)
    def result(self,status,value=None,reached=False):
        return MemoryEvaluation(status,value,tuple(self.events),self.memory.snapshot(),
            self.dispatched,reached,self.scope,tuple(self.history),tuple(self.edges),
            tuple(sorted(self.values.items())) if self.scope.follow_cfg else ())

def evaluate(raw,record,seeds,memory,*,spaces,budget,follow_cfg=False):
    packet,scope=_prepare_memory(raw,record,seeds,memory,spaces,budget,follow_cfg)
    return replay_prepared(packet,scope)

def replay_prepared(packet: dict[str, Any], scope: MemoryScope) -> MemoryEvaluation:
    memory, budget, follow_cfg = scope.initial, scope.budget, scope.follow_cfg
    seeds, spaces = dict(scope.seeds), dict(scope.spaces)
    state = WorkspaceReplay(memory, {}, [], scope)
    blocks = {b["id"]: b for b in packet["blocks"]}
    if not follow_cfg and (len(blocks) != 1 or blocks[0]["edges"]):
        return state.result("UNSUPPORTED_CFG")
    bid, slot = 0, None
    for _ in range(budget.blocks):
        block = blocks[bid]
        state.history.append(bid)
        choice = _execute_block(block, slot, state, seeds, spaces)
        if isinstance(choice, MemoryEvaluation):
            return choice
        edges = block["edges"]
        if not edges:
            return state.result("MISSING_RETURN")
        # verify_capture and _branch establish a unique successor.
        # Fail closed if that invariant is ever violated; never choose the first
        # of an ambiguous set or fabricate an edge.
        (edge,) = [e for e in edges if choice is None or e["dst"] == choice]
        state.edges.append((bid, edge["out"], edge["dst"], edge["in"]))
        bid, slot = edge["dst"], edge["in"]
    return state.result("BLOCK_LIMIT")

def _advance(
    node: _Node,
    block: dict[str, Any],
    scope: MemoryScope,
    seeds: Mapping[int, int],
    spaces: Mapping[int, str],
) -> tuple[MemoryEvaluation, int, int | None]:
    snap = node.local
    state = WorkspaceReplay(snap.memory, dict(snap.values), [], scope, snap.dispatched, [node.bid])
    choice = _execute_block(block, node.slot, state, seeds, spaces)
    if isinstance(choice, MemoryEvaluation):
        return choice, node.bid, node.slot
    if not block["edges"]:
        return state.result("MISSING_RETURN"), node.bid, node.slot
    (edge,) = [e for e in block["edges"] if choice is None or e["dst"] == choice]
    state.edges.append((node.bid, edge["out"], edge["dst"], edge["in"]))
    return state.result("PREFIX"), int(edge["dst"]), int(edge["in"])

class WorkspacePrefix(_PrefixCache):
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

def _reuse_replay(
    packet: dict[str, Any],
    scope: MemoryScope,
    key: ReplayKey,
    cache: dict[ReplayKey, MemoryEvaluation],
) -> MemoryEvaluation:
    if key not in cache:
        cache[key] = replay_prepared(packet, scope)
        return cache[key]
    return replace(cache[key], scope=scope)

def evaluate_workspace_partition(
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
    keys = tuple(key for key, _ in domains)
    cases: list[MemoryEvaluation] = []
    # No inter-case reuse is possible with zero retention or at most one case.
    prefix = (
        WorkspacePrefix(packet, scope, domains, prefix_nodes, min(total, budget.cases))
        if cache_replays == "prefix" and prefix_nodes > 0 and min(total, budget.cases) > 1
        else None
    )
    kinds = _seed_kinds(packet) if cache_replays in (True, "auto") else {}
    use_cache = (
        _possible_reuse(kinds, domains, budget.cases)
        if cache_replays == "auto"
        else cache_replays is True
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
            result = replay_prepared(packet, actual_scope)
        cases.append(result)
        operations += result.dispatched
        blocks += len(result.history)
    return PartitionEvaluation(
        scope, domains, budget, tuple(cases), total - len(cases), operations, blocks
    )
