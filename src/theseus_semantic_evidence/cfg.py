"""Structural verification of a single HighFunction capture, not its semantics.

The manifest must be trusted independently. A matching digest is integrity,
not authentication or a proof that the decompiler preserved machine semantics.
"""

import hashlib
import json
import re
from collections import defaultdict
from typing import Any


def _require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def _natural(value: object) -> bool:
    return type(value) is int and value >= 0


def _sequence(value: object) -> list[Any]:
    if not isinstance(value, list):
        raise TypeError
    return value


def _identity(packet: dict[str, Any], expected: dict[str, Any]) -> None:
    _require(packet.get("schema") == "theseus.high-cfg-ssa.v0", "capture schema")
    keys = ("target_sha256", "language", "compiler", "procedure", "capture")
    _require(
        all(
            isinstance(packet.get(k), str) and packet[k] and packet[k] == expected.get(k)
            for k in keys
        ),
        "capture identity",
    )
    _require(re.fullmatch(r"[0-9a-f]{64}", packet["target_sha256"]) is not None, "target digest")
    _require(packet.get("coverage") == "block-members", "capture coverage")


def _index(
    blocks: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[int, list[tuple[int, int, int]]]]:
    ids = [block["id"] for block in blocks]
    _require(
        all(_natural(i) for i in ids) and len(ids) == len(set(ids)) and 0 in ids, "block identity"
    )
    nodes: dict[str, Any] = {}
    incoming: dict[int, list[tuple[int, int, int]]] = defaultdict(list)
    for block in blocks:
        edges = _sequence(block["edges"])
        _require(
            all(_natural(edge["out"]) for edge in edges)
            and [edge["out"] for edge in edges] == list(range(len(edges))),
            "out slots",
        )
        for edge in edges:
            _require(
                _natural(edge["dst"]) and edge["dst"] in ids and _natural(edge["in"]),
                "edge destination",
            )
            incoming[edge["dst"]].append((edge["in"], block["id"], edge["out"]))
        for op in _sequence(block["ops"]):
            oid = op["id"]
            _require(isinstance(oid, str) and bool(oid) and oid not in nodes, "operation identity")
            nodes[oid] = op
    return nodes, incoming


def _operand(value: dict[str, Any], nodes: dict[str, Any]) -> None:
    _require(
        isinstance(value["space"], str)
        and bool(value["space"])
        and _natural(value["size"])
        and 1 <= value["size"] <= 8,
        "operand type",
    )
    _require(re.fullmatch(r"[0-9a-f]+", value["offset"]) is not None, "operand offset")
    if "param" in value:
        _require(_natural(value["param"]), "parameter ordinal")
    if "def" in value:
        definition = nodes.get(value["def"], {}).get("output")
        _require(
            definition is not None
            and all(definition[k] == value[k] for k in ("space", "size"))
            and int(definition["offset"], 16) == int(value["offset"], 16),
            "definition mismatch",
        )


def _operation(op: dict[str, Any], nodes: dict[str, Any]) -> None:
    _require(
        isinstance(op["code"], str) and bool(op["code"]) and type(op["dead"]) is bool,
        "operation type",
    )
    output = op.get("output")
    if output is not None:
        _require(output.get("def") == op["id"], "output definition")
        _operand(output, nodes)
    for value in _sequence(op["inputs"]):
        _operand(value, nodes)


def _control(block: dict[str, Any], incoming: list[tuple[int, int, int]]) -> None:
    incoming = sorted(incoming)
    _require([i for i, _, _ in incoming] == list(range(len(incoming))), "in slots")
    ops = _sequence(block["ops"])
    edges = _sequence(block["edges"])
    if len(edges) > 1:
        _require(bool(ops) and ops[-1]["code"] == "CBRANCH", "unsupported multiway")
    previous_code = "MULTIEQUAL"
    for op in ops:
        code = op["code"]
        if code == "MULTIEQUAL":
            _require(previous_code == "MULTIEQUAL", "phi order")
            predecessors = [(v["in"], v["pred"], v["out"]) for v in _sequence(op["preds"])]
            _require(
                all(_natural(v) for pred in predecessors for v in pred)
                and predecessors == incoming
                and len(predecessors) == len(op["inputs"]),
                "phi edges",
            )
        previous_code = code
        if code == "CBRANCH":
            destinations = [e["dst"] for e in edges]
            _require(
                len(destinations) == 2
                and len(set(destinations)) == 2
                and _natural(op["true"])
                and _natural(op["false"])
                and set(destinations) == {op["true"], op["false"]},
                "guard edges",
            )
            _require(op is ops[-1] and len(op["inputs"]) == 2, "guard position")
        if code == "BRANCH":
            _require(op is ops[-1], "branch position")
        if code == "RETURN":
            _require(op is ops[-1] and not edges, "return edges")


def verify_capture(raw: bytes, record: dict[str, Any]) -> dict[str, Any]:
    """Return original validated JSON, preserving unknowns and operation order.

    This narrow v0 importer supports block-member captures with direct two-way
    guards. It is not a dominance, execution, or complete schema verifier.
    """
    _require(hashlib.sha256(raw).hexdigest() == record.get("sha256"), "capture digest")
    try:
        packet = json.loads(raw)
        _identity(packet, record["identity"])
        blocks = _sequence(packet["blocks"])
        nodes, incoming = _index(blocks)
        for block in blocks:
            _control(block, incoming[block["id"]])
            for op in _sequence(block["ops"]):
                _operation(op, nodes)
    except (AttributeError, KeyError, TypeError, IndexError) as error:
        raise ValueError("malformed capture") from error
    return dict(packet)
