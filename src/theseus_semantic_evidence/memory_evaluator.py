"""Bounded exact-target logical memory candidates, not machine access witnesses."""

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from .cfg import verify_capture
from .evaluator import Access, Values, _operand
from .memory import ByteMemory

_SCALAR_SPACES = ("const", "register", "unique")


@dataclass(frozen=True)
class MemoryBudget:
    capture_bytes: int = 65536
    operations: int = 256
    cells: int = 4096
    assumptions: int = 4096
    blocks: int = 256

    def __post_init__(self) -> None:
        if any(
            type(n) is not int or n < 0
            for n in (
                self.capture_bytes,
                self.operations,
                self.cells,
                self.assumptions,
                self.blocks,
            )
        ):
            raise ValueError("budget")


@dataclass(frozen=True)
class MemoryScope:
    packet_sha256: str
    identity: tuple[tuple[str, str], ...]
    seeds: tuple[tuple[int, int], ...]
    spaces: tuple[tuple[int, str], ...]
    initial: ByteMemory
    budget: MemoryBudget
    follow_cfg: bool = False


@dataclass(frozen=True)
class MemoryEvaluation:
    status: str
    return_value: int | None
    events: tuple[Access, ...]
    memory: ByteMemory
    dispatched: int
    return_reached: bool
    scope: MemoryScope
    history: tuple[int, ...] = ()
    edges: tuple[tuple[int, int, int, int], ...] = ()
    values: tuple[tuple[str, int | None], ...] = ()


def _scalar_shape(op: dict[str, Any], values: Values) -> str | None:
    output = op.get("output")
    operands = op["inputs"]
    if any(v["space"] not in _SCALAR_SPACES for v in operands):
        return "UNSUPPORTED_VARNODE"
    if output is not None and output["space"] not in ("register", "unique"):
        return "UNSUPPORTED_VARNODE"
    for v in operands:
        if "def" in v and ("param" in v or v["def"] not in values):
            return "UNSUPPORTED_DEFINITION"
    return None


@dataclass
class _Replay:
    memory: ByteMemory
    values: Values
    events: list[Access]
    scope: MemoryScope
    dispatched: int = 0
    history: list[int] = field(default_factory=list)
    edges: list[tuple[int, int, int, int]] = field(default_factory=list)

    def result(
        self, status: str, value: int | None = None, reached: bool = False
    ) -> MemoryEvaluation:
        return MemoryEvaluation(
            status,
            value,
            tuple(self.events),
            self.memory,
            self.dispatched,
            reached,
            self.scope,
            tuple(self.history),
            tuple(self.edges),
            tuple(sorted(self.values.items())) if self.scope.follow_cfg else (),
        )

    def effect(
        self, op: dict[str, Any], args: list[int | None], spaces: Mapping[int, str]
    ) -> str | None:
        store = op["code"] == "STORE"
        out = op.get("output")
        if len(args) != (3 if store else 2) or (out is None) != store:
            return "UNSUPPORTED_SHAPE"
        inputs = op["inputs"]
        if inputs[0]["space"] != "const" or inputs[0]["size"] != 4:
            return "UNSUPPORTED_SHAPE"
        sid = args[0]
        if sid is None:
            return "UNKNOWN_SPACE"
        space = spaces.get(sid)
        if space is None or space not in self.memory.spaces:
            return "UNKNOWN_SPACE"
        if args[1] is None:
            return "UNKNOWN_ADDRESS"
        spec = self.memory.spaces[space]
        width = inputs[2]["size"] if store else op["output"]["size"]
        if inputs[1]["size"] != (spec.address_bits + 7) // 8:
            return "POINTER_WIDTH"
        try:
            address = spec.normalize(args[1], width, inputs[1]["size"])
        except ValueError:
            return "ADDRESS_RANGE"
        if store:
            value = args[2]
            # Preflight the exact live known-cell count, before making a snapshot.
            present = sum((space, address + i) in self.memory.known for i in range(width))
            if (
                len(self.memory.known) - present + (width if value is not None else 0)
                > self.scope.budget.cells
            ):
                return "CELL_LIMIT"
            self.memory = self.memory.write_int(space, address, width, value)
            self.events.append((space, "WRITE", address, width))
        else:
            self.values[op["id"]] = self.memory.read_int(space, address, width)
            self.events.append((space, "READ", address, width))
        return None


def _inputs(
    seeds: Mapping[int, int], spaces: Mapping[int, str], memory: ByteMemory, budget: MemoryBudget
) -> None:
    if len(memory.known) > budget.cells:
        raise ValueError("initial cell limit")
    if len(seeds) + len(spaces) + len(memory.spaces) > budget.assumptions:
        raise ValueError("assumption limit")
    if any(
        type(k) is not int or type(v) is not int or not 0 <= k < 2**64 or not 0 <= v < 2**64
        for k, v in seeds.items()
    ):
        raise ValueError("seed")
    if any(
        type(k) is not int or not 0 <= k < 2**64 or not isinstance(v, str)
        for k, v in spaces.items()
    ):
        raise ValueError("space mapping")
    if any(name in _SCALAR_SPACES for name in memory.spaces):
        raise ValueError("memory space")


def _phi_group(
    block: dict[str, Any],
    slot: int | None,
    state: _Replay,
    seeds: Mapping[int, int],
) -> str | None:
    group = []
    for op in block["ops"]:
        if op["code"] != "MULTIEQUAL":
            break
        group.append(op)
    if state.dispatched + len(group) > state.scope.budget.operations:
        return "OP_LIMIT"
    updates: Values = {}
    for op in group:
        if slot is None:
            return "UNKNOWN_PHI_EDGE"
        if op["dead"]:
            return "UNSUPPORTED_DEAD"
        output = op.get("output")
        inputs = op["inputs"]
        if output is None or any(v["size"] != output["size"] for v in inputs):
            return "UNSUPPORTED_SHAPE"
        if any(v["space"] not in _SCALAR_SPACES for v in inputs):
            return "UNSUPPORTED_VARNODE"
        selected = inputs[slot]
        error = _scalar_shape({**op, "inputs": [selected]}, state.values)
        if error is not None:
            return error
        updates[op["id"]] = _operand(selected, state.values, seeds)
    # On a loop revisit, do not allow ordinary operations to observe stale
    # definitions from the same block before they have been dispatched again.
    # This happens only after the entire phi group has been admitted.
    for op in block["ops"]:
        state.values.pop(op["id"], None)
    state.values.update(updates)
    state.dispatched += len(group)
    return None


def _branch(
    op: dict[str, Any],
    block: dict[str, Any],
    state: _Replay,
    seeds: Mapping[int, int],
) -> MemoryEvaluation | int | None:
    conditional = op["code"] == "CBRANCH"
    inputs = op["inputs"]
    if op.get("output") is not None or len(inputs) != (2 if conditional else 1):
        return state.result("UNSUPPORTED_SHAPE")
    target = inputs[0]
    # The direct code destination is control metadata, not a memory operand.
    # Capture validation checks CFG edge identities, not instruction-address mapping.
    if target["space"] not in ("ram", "const") or "def" in target or "param" in target:
        return state.result("UNSUPPORTED_VARNODE")
    if not conditional:
        if len(block["edges"]) != 1:
            return state.result("UNSUPPORTED_SHAPE")
        return None
    if inputs[1]["size"] != 1:
        return state.result("UNSUPPORTED_SHAPE")
    error = _scalar_shape({**op, "inputs": inputs[1:]}, state.values)
    if error is not None:
        return state.result(error)
    guard = _operand(inputs[1], state.values, seeds)
    if guard is None:
        return state.result("UNKNOWN_GUARD")
    return int(op["true"] if guard != 0 else op["false"])


def _scalar_value(
    code: str, inputs: list[dict[str, Any]], width: int, args: list[int | None]
) -> tuple[str | None, int | None]:
    """Evaluate the width-qualified subset, retaining unknown inputs."""
    sizes = [v["size"] for v in inputs]
    if code == "INT_ZEXT":
        if len(args) != 1 or sizes[0] >= width:
            return "UNSUPPORTED_SHAPE", None
        return None, args[0]
    if code == "PTRADD":
        # Capture validation and _scalar_shape already exclude reached constant
        # definitions: admitted outputs are register or unique storage only.
        if (
            len(args) != 3
            or any(size != width for size in sizes)
            or inputs[2]["space"] != "const"
            or "param" in inputs[2]
        ):
            return "UNSUPPORTED_SHAPE", None
        base, index, scale = args
        if scale is None or scale == 0:
            return "UNSUPPORTED_SHAPE", None
        if base is None or index is None:
            return None, None
        address = base + index * scale
        if address >= 1 << (8 * width):
            return "POINTER_OVERFLOW", None
        return None, address
    if len(args) != 2:
        return "UNSUPPORTED_SHAPE", None
    if code in ("INT_EQUAL", "INT_NOTEQUAL", "INT_LESS"):
        if width != 1 or sizes[0] != sizes[1]:
            return "UNSUPPORTED_SHAPE", None
    elif any(size != width for size in sizes):
        return "UNSUPPORTED_SHAPE", None
    a, b = args
    if a is None or b is None:
        return None, None
    if code == "INT_EQUAL":
        return None, int(a == b)
    if code == "INT_NOTEQUAL":
        return None, int(a != b)
    if code == "INT_LESS":
        return None, int(a < b)
    value = a + b if code == "INT_ADD" else a * b
    return None, value % (1 << (8 * width))


def _execute_block(
    block: dict[str, Any],
    slot: int | None,
    state: _Replay,
    seeds: Mapping[int, int],
    spaces: Mapping[int, str],
) -> MemoryEvaluation | int | None:
    follow_cfg = state.scope.follow_cfg
    if follow_cfg:
        error = _phi_group(block, slot, state, seeds)
        if error is not None:
            return state.result(error)
    for op in block["ops"]:
        code = op["code"]
        if follow_cfg and code == "MULTIEQUAL":
            continue
        if state.dispatched == state.scope.budget.operations:
            return state.result("OP_LIMIT")
        state.dispatched += 1
        reached = code == "RETURN"
        if op["dead"]:
            return state.result("UNSUPPORTED_DEAD", reached=reached)
        if follow_cfg and code in ("CBRANCH", "BRANCH"):
            return _branch(op, block, state, seeds)
        error = _scalar_shape(op, state.values)
        if error is not None:
            return state.result(error, reached=reached)
        args = [_operand(v, state.values, seeds) for v in op["inputs"]]
        output = op.get("output")
        if code in ("LOAD", "STORE"):
            error = state.effect(op, args, spaces)
            if error is not None:
                return state.result(error)
        elif code in ("COPY", "CAST"):
            if len(args) != 1 or output is None or output["size"] != op["inputs"][0]["size"]:
                return state.result("UNSUPPORTED_SHAPE")
            state.values[op["id"]] = args[0]
        elif code in (
            "INT_EQUAL",
            "INT_NOTEQUAL",
            "INT_LESS",
            "INT_ADD",
            "INT_MULT",
            "INT_ZEXT",
            "PTRADD",
        ):
            if output is None:
                return state.result("UNSUPPORTED_SHAPE")
            error, value = _scalar_value(code, op["inputs"], output["size"], args)
            if error is not None:
                return state.result(error)
            state.values[op["id"]] = value
        elif code == "RETURN":
            if len(args) != 2 or output is not None:
                return state.result("UNSUPPORTED_SHAPE", reached=True)
            return state.result(
                "RETURN" if args[1] is not None else "UNKNOWN_RETURN", args[1], True
            )
        else:
            return state.result("UNSUPPORTED_OP")
    return None


def evaluate_memory(
    raw: bytes,
    record: dict[str, Any],
    seeds: Mapping[int, int],
    memory: ByteMemory,
    *,
    spaces: Mapping[int, str],
    budget: MemoryBudget,
    follow_cfg: bool = False,
) -> MemoryEvaluation:
    """Evaluate the narrow, explicitly qualified subset.

    Default admits one straight-line block. Opt-in CFG replay requires
    caller-qualified SSA validity and correct control edge/address provenance.
    Input snapshots must be ordinary RAM and the capture trusted independently.
    Address validity and work limits are separate. All events are logical
    candidates; an incomplete result retains the evaluated prefix.
    """
    packet, scope = _prepare_memory(raw, record, seeds, memory, spaces, budget, follow_cfg)
    return _replay_prepared(packet, scope)


def _prepare_memory(
    raw: bytes,
    record: dict[str, Any],
    seeds: Mapping[int, int],
    memory: ByteMemory,
    spaces: Mapping[int, str],
    budget: MemoryBudget,
    follow_cfg: bool,
) -> tuple[dict[str, Any], MemoryScope]:
    if type(follow_cfg) is not bool:
        raise ValueError("CFG mode")
    if len(raw) > budget.capture_bytes:
        raise ValueError("capture limit")
    if len(seeds) + len(spaces) + len(memory.spaces) > budget.assumptions:
        raise ValueError("assumption limit")
    seeds, spaces = dict(seeds), dict(spaces)
    _inputs(seeds, spaces, memory, budget)
    packet = verify_capture(raw, record)
    scope = MemoryScope(
        hashlib.sha256(raw).hexdigest(),
        tuple(
            sorted(
                (k, packet[k])
                for k in ("capture", "target_sha256", "language", "compiler", "procedure")
            )
        ),
        tuple(sorted(seeds.items())),
        tuple(sorted(spaces.items())),
        memory,
        budget,
        follow_cfg,
    )
    return packet, scope


def _replay_prepared(packet: dict[str, Any], scope: MemoryScope) -> MemoryEvaluation:
    memory, budget, follow_cfg = scope.initial, scope.budget, scope.follow_cfg
    seeds, spaces = dict(scope.seeds), dict(scope.spaces)
    state = _Replay(memory, {}, [], scope)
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
