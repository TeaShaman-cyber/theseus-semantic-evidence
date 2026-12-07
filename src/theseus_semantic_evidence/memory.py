"""Scoped abstract ordinary RAM; absent bytes are unknown, never implicit zero."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal

from .access import AddressSpaceSpec

Byte = int | None
Key = tuple[str, int]


def _known_byte(value: object) -> bool:
    return type(value) is int and 0 <= value <= 255


@dataclass(frozen=True)
class ByteMemory:
    """Immutable snapshot; addresses are already normalized byte offsets.

    Scope is caller-established and includes capture and memory assumptions.
    Geometry and endian must also match before joining alternative states.
    """

    scope: str
    endian: Literal["little", "big"]
    spaces: Mapping[str, AddressSpaceSpec]
    known: Mapping[Key, int]

    def __post_init__(self) -> None:
        if not isinstance(self.scope, str) or not self.scope:
            raise ValueError("scope")
        if self.endian not in ("little", "big"):
            raise ValueError("endian")
        spaces = dict(self.spaces)
        for name, spec in spaces.items():
            if not isinstance(name, str) or not name or not isinstance(spec, AddressSpaceSpec):
                raise ValueError("geometry")
        object.__setattr__(self, "spaces", MappingProxyType(spaces))
        known = dict(self.known)
        for (space, address), value in known.items():
            self._range(space, address, 1)
            if not _known_byte(value):
                raise ValueError("byte")
        object.__setattr__(self, "known", MappingProxyType(known))

    def _range(self, space: str, address: int, width: int) -> None:
        spec = self.spaces.get(space)
        if spec is None or not spec.contains_byte_range(address, width):
            raise ValueError("address range")

    def read(self, space: str, address: int, width: int) -> tuple[Byte, ...]:
        self._range(space, address, width)
        return tuple(self.known.get((space, address + i)) for i in range(width))

    def write(self, space: str, address: int, payload: tuple[Byte, ...]) -> "ByteMemory":
        self._range(space, address, len(payload))
        known = dict(self.known)
        for i, value in enumerate(payload):
            key = (space, address + i)
            if value is None:
                known.pop(key, None)
            else:
                known[key] = value
        return ByteMemory(self.scope, self.endian, self.spaces, known)

    def join(self, other: "ByteMemory") -> "ByteMemory":
        if (self.scope, self.endian, self.spaces) != (other.scope, other.endian, other.spaces):
            raise ValueError("scope mismatch")
        known = {key: value for key, value in self.known.items() if other.known.get(key) == value}
        return ByteMemory(self.scope, self.endian, self.spaces, known)

    def may_write(self, targets: tuple[Key, ...], payload: tuple[Byte, ...]) -> "ByteMemory":
        """One write at one of the finite nonempty candidate locations."""
        if not targets:
            raise ValueError("empty targets")
        result = self.write(*targets[0], payload)
        for target in targets[1:]:
            result = result.join(self.write(*target, payload))
        return result

    def read_int(self, space: str, address: int, width: int) -> int | None:
        data = bytearray()
        for value in self.read(space, address, width):
            if value is None:
                return None
            data.append(value)
        return int.from_bytes(data, self.endian)

    def write_int(self, space: str, address: int, width: int, value: Byte) -> "ByteMemory":
        self._range(space, address, width)
        if value is None:
            return self.write(space, address, (None,) * width)
        if type(value) is not int or value < 0 or value.bit_length() > 8 * width:
            raise ValueError("integer value")
        return self.write(space, address, tuple(value.to_bytes(width, self.endian)))
