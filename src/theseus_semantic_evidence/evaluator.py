"""Bounded evaluation of the supported synthetic HighFunction subset.

Results are candidates conditional on the capture, supplied seeds, memory and
space mapping. No external memory, provider or native code is executed.
"""

import hashlib
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

from .cfg import verify_capture

Access = tuple[str, str, int, int]
Memory = Mapping[tuple[str, int, int], int]
Values = dict[str, int | None]
_ARITY = {
    "COPY": 1,
    "CAST": 1,
    "INT_ADD": 2,
    "INT_MULT": 2,
    "INT_NOTEQUAL": 2,
    "PTRADD": 3,
    "LOAD": 2,
}


@dataclass(frozen=True)
class EvaluationScope:
    """Immutable snapshot of the verified capture and caller assumptions."""

    packet_sha256: str
    identity: tuple[tuple[str, str], ...]
    seeds: tuple[str, ...]
    memory: tuple[str, ...]
    spaces: tuple[str, ...]
    limit: int


def _scalar(value: object) -> None:
    if type(value) not in (str, int, bool, float, type(None)):
        raise ValueError("scope requires scalar values")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("scope requires finite values")


def _snapshot_rows(mapping: Mapping[Any, Any]) -> tuple[str, ...]:
    for key, value in mapping.items():
        for part in key if type(key) is tuple else (key,):
            _scalar(part)
        _scalar(value)
    return tuple(sorted(json.dumps(item) for item in mapping.items()))


@dataclass
class Evaluation:
    status: str
    return_value: int | None
    reads: list[Access]
    history: list[int]
    scope: EvaluationScope
    return_reached: bool

    @property
    def path_outcome(self) -> Literal["RETURN_REACHED", "INCOMPLETE"]:
        """Report RETURN instruction reachability separately from evaluation status.

        RETURN_REACHED means the evaluator dispatched a RETURN operation, even
        if its shape is unsupported or its return value is unknown. INCOMPLETE
        means evaluation stopped before dispatching RETURN. Neither outcome is
        a target exception, an atomic rollback, or a hardware result.
        """
        return "RETURN_REACHED" if self.return_reached else "INCOMPLETE"


def _bounded(value: object, size: int) -> int | None:
    if type(value) is int and 0 <= value < 1 << (size * 8):
        return value
    return None


def _operand(value: dict[str, Any], env: Values, seeds: Mapping[int, int]) -> int | None:
    if value["space"] == "const":
        return _bounded(int(value["offset"], 16), value["size"])
    if "def" in value:
        return env.get(value["def"])
    return _bounded(seeds.get(value["param"]) if "param" in value else None, value["size"])


def _calculate(code: str, args: list[int]) -> int:
    if code in ("COPY", "CAST"):
        return args[0]
    if code == "INT_ADD":
        return args[0] + args[1]
    if code == "INT_MULT":
        return args[0] * args[1]
    if code == "INT_NOTEQUAL":
        return int(args[0] != args[1])
    # The caller admits only the arithmetic subset in _ARITY.
    return args[0] + args[1] * args[2]


def _phi_updates(
    block: dict[str, Any], slot: int | None, env: Values, seeds: Mapping[int, int]
) -> Values | None:
    updates: Values = {}
    for op in block["ops"]:
        if op["code"] != "MULTIEQUAL":
            break
        if slot is None:
            return None
        updates[op["id"]] = _operand(op["inputs"][slot], env, seeds)
    return updates


@dataclass
class _State:
    values: Values
    reads: list[Access]
    history: list[int]
    scope: EvaluationScope
    return_reached: bool = False

    def result(self, status: str, value: int | None = None) -> Evaluation:
        return Evaluation(
            status, value, self.reads, self.history, self.scope, self.return_reached
        )


def _data(
    op: dict[str, Any],
    args: list[int | None],
    state: _State,
    memory: Memory,
    spaces: Mapping[int, str],
) -> str | None:
    code = op["code"]
    if code not in _ARITY:
        return "UNSUPPORTED_OP"
    output = op.get("output")
    if len(args) != _ARITY[code] or output is None:
        return "UNSUPPORTED_SHAPE"
    width = output["size"]
    sizes = [v["size"] for v in op["inputs"]]
    if code == "INT_NOTEQUAL":
        if width != 1 or sizes[0] != sizes[1]:
            return "UNSUPPORTED_SHAPE"
    elif code != "LOAD" and any(size != width for size in sizes):
        return "UNSUPPORTED_SHAPE"
    value: int | None = None
    if code == "LOAD":
        space = spaces.get(args[0]) if args[0] is not None else None
        if not space:
            return "UNKNOWN_SPACE"
        address = args[1]
        if address is None or address + width > 1 << 64:
            return "UNKNOWN_ADDRESS"
        state.reads.append((space, "READ", address, width))
        value = _bounded(memory.get((space, address, width)), width)
    elif all(a is not None for a in args):
        value = _calculate(code, [a for a in args if a is not None])
    state.values[op["id"]] = None if value is None else value % (1 << (8 * width))
    return None


def _step(
    block: dict[str, Any],
    state: _State,
    seeds: Mapping[int, int],
    memory: Memory,
    spaces: Mapping[int, str],
) -> Evaluation | int | None:
    choice: int | None = None
    for op in block["ops"]:
        code = op["code"]
        if code == "MULTIEQUAL":
            continue
        if code == "RETURN":
            state.return_reached = True
        args = [_operand(v, state.values, seeds) for v in op["inputs"]]
        if code in ("CBRANCH", "BRANCH", "RETURN") and op.get("output") is not None:
            return state.result("UNSUPPORTED_SHAPE")
        if code == "CBRANCH":
            if args[1] is None:
                return state.result("UNKNOWN_GUARD")
            choice = op["true"] if args[1] != 0 else op["false"]
        elif code == "BRANCH":
            if len(args) != 1 or len(block["edges"]) != 1:
                return state.result("UNSUPPORTED_SHAPE")
        elif code == "RETURN":
            if len(args) != 2:
                return state.result("UNSUPPORTED_SHAPE")
            return state.result("RETURN" if args[1] is not None else "UNKNOWN_RETURN", args[1])
        else:
            status = _data(op, args, state, memory, spaces)
            if status is not None:
                return state.result(status)
    return choice


def evaluate(
    raw: bytes,
    record: dict[str, Any],
    seeds: Mapping[int, int],
    memory: Memory,
    *,
    spaces: Mapping[int, str],
    limit: int = 32,
) -> Evaluation:
    """Evaluate exact capture bytes under caller-established byte-space assumptions."""
    packet = verify_capture(raw, record)
    if type(limit) is not int or limit < 0:
        raise ValueError("block limit")
    blocks = {b["id"]: b for b in packet["blocks"]}
    seeds, memory, spaces = dict(seeds), dict(memory), dict(spaces)
    scope = EvaluationScope(
        packet_sha256=hashlib.sha256(raw).hexdigest(),
        identity=tuple(
            sorted(
                (key, packet[key])
                for key in ("capture", "target_sha256", "language", "compiler", "procedure")
            )
        ),
        seeds=_snapshot_rows(seeds),
        memory=_snapshot_rows(memory),
        spaces=_snapshot_rows(spaces),
        limit=limit,
    )
    state = _State({}, [], [], scope)
    bid, slot = 0, None
    for _ in range(limit):
        block = blocks[bid]
        state.history.append(bid)
        for op in block["ops"]:
            if op["code"] != "MULTIEQUAL":
                break
            output = op.get("output")
            if output is None or any(v["size"] != output["size"] for v in op["inputs"]):
                return state.result("UNSUPPORTED_SHAPE")
        updates = _phi_updates(block, slot, state.values, seeds)
        if updates is None:
            return state.result("UNKNOWN_PHI_EDGE")
        state.values.update(updates)
        choice = _step(block, state, seeds, memory, spaces)
        if isinstance(choice, Evaluation):
            return choice
        edges = [e for e in block["edges"] if choice is None or e["dst"] == choice]
        if len(edges) != 1:
            return state.result("UNKNOWN_SUCCESSOR")
        bid, slot = edges[0]["dst"], edges[0]["in"]
    return state.result("BLOCK_LIMIT")
