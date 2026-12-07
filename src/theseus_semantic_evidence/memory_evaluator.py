"""One-block, exact-target logical memory candidates, not machine access witnesses."""

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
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

    def __post_init__(self) -> None:
        if any(
            type(n) is not int or n < 0
            for n in (self.capture_bytes, self.operations, self.cells, self.assumptions)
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


@dataclass(frozen=True)
class MemoryEvaluation:
    status: str
    return_value: int | None
    events: tuple[Access, ...]
    memory: ByteMemory
    dispatched: int
    return_reached: bool
    scope: MemoryScope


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


def evaluate_memory(
    raw: bytes,
    record: dict[str, Any],
    seeds: Mapping[int, int],
    memory: ByteMemory,
    *,
    spaces: Mapping[int, str],
    budget: MemoryBudget,
) -> MemoryEvaluation:
    """Evaluate the narrow, explicitly qualified straight-line subset.

    Input snapshots must be ordinary RAM and the capture trusted independently.
    Address validity and work limits are separate. All events are logical
    candidates; an incomplete result retains the evaluated prefix.
    """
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
    )
    state = _Replay(memory, {}, [], scope)

    def result(
        status: str, count: int, value: int | None = None, reached: bool = False
    ) -> MemoryEvaluation:
        return MemoryEvaluation(
            status, value, tuple(state.events), state.memory, count, reached, scope
        )

    blocks = packet["blocks"]
    if len(blocks) != 1 or blocks[0]["edges"]:
        return result("UNSUPPORTED_CFG", 0)
    count = 0
    for op in blocks[0]["ops"]:
        if count == budget.operations:
            return result("OP_LIMIT", count)
        count += 1
        code = op["code"]
        reached = code == "RETURN"
        if op["dead"]:
            return result("UNSUPPORTED_DEAD", count, reached=reached)
        error = _scalar_shape(op, state.values)
        if error is not None:
            return result(error, count, reached=reached)
        args = [_operand(v, state.values, seeds) for v in op["inputs"]]
        output = op.get("output")
        if code in ("LOAD", "STORE"):
            error = state.effect(op, args, spaces)
            if error is not None:
                return result(error, count)
        elif code == "COPY":
            if len(args) != 1 or output is None or output["size"] != op["inputs"][0]["size"]:
                return result("UNSUPPORTED_SHAPE", count)
            state.values[op["id"]] = args[0]
        elif code == "RETURN":
            if len(args) != 2 or output is not None:
                return result("UNSUPPORTED_SHAPE", count, reached=True)
            return result(
                "RETURN" if args[1] is not None else "UNKNOWN_RETURN", count, args[1], True
            )
        else:
            return result("UNSUPPORTED_OP", count)
    return result("MISSING_RETURN", count)
