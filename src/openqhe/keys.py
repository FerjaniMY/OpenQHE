"""Client-held quantum one-time-pad keys."""

import operator
import secrets
from collections.abc import Iterable
from dataclasses import dataclass


def _bits(values: Iterable[int], name: str) -> tuple[int, ...]:
    try:
        bits = tuple(operator.index(bit) for bit in values)
    except TypeError as exc:
        raise ValueError(f"{name} must be an iterable of integer bits (0 or 1)") from exc
    if any(bit not in (0, 1) for bit in bits):
        raise ValueError(f"{name} must contain only bits (0 or 1)")
    return bits


@dataclass(frozen=True, slots=True, repr=False, init=False)
class QOTPKey:
    """Two immutable bit masks, indexed by Qiskit qubit number.

    Use :func:`generate_key` for fresh keys. Explicit masks are useful for tests.
    The representation omits the masks, but this is not a protected key store.
    """

    x: tuple[int, ...]
    z: tuple[int, ...]

    def __init__(self, x: Iterable[int], z: Iterable[int]) -> None:
        object.__setattr__(self, "x", _bits(x, "x"))
        object.__setattr__(self, "z", _bits(z, "z"))
        if not self.x or len(self.x) != len(self.z):
            raise ValueError("x and z must have the same, nonzero length")

    @property
    def num_qubits(self) -> int:
        return len(self.x)

    def __repr__(self) -> str:
        return f"QOTPKey(num_qubits={self.num_qubits}, masks=<redacted>)"


def generate_key(num_qubits: int) -> QOTPKey:
    """Generate 2n independent random bits using the OS-backed secrets module.

    Generate a fresh key for each independently encrypted input state.
    """
    if isinstance(num_qubits, bool):
        raise ValueError("num_qubits must be a positive integer")
    try:
        n = operator.index(num_qubits)
    except TypeError as exc:
        raise ValueError("num_qubits must be a positive integer") from exc
    if n < 1:
        raise ValueError("num_qubits must be a positive integer")
    return QOTPKey(
        tuple(secrets.randbits(1) for _ in range(n)),
        tuple(secrets.randbits(1) for _ in range(n)),
    )
