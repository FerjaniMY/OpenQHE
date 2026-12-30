"""Validation for the explicitly supported Clifford gate vocabulary."""

import math

from qiskit import QuantumCircuit
from qiskit.circuit import Barrier
from qiskit.circuit.library import (
    CXGate,
    CZGate,
    HGate,
    IGate,
    SdgGate,
    SGate,
    SwapGate,
    TdgGate,
    TGate,
    XGate,
    YGate,
    ZGate,
)

from .errors import UnsupportedOperationError

_SUPPORTED = {IGate, XGate, YGate, ZGate, HGate, SGate, SdgGate, CXGate, CZGate, SwapGate}
_T_GATES = {TGate, TdgGate}


def validated_circuit(
    circuit: QuantumCircuit, num_qubits: int, *, allow_t: bool = False
) -> QuantumCircuit:
    """Copy and check the whole circuit before any state or key is transformed.

    Only protocols that correct T gates may set allow_t.
    """
    if not isinstance(circuit, QuantumCircuit):
        raise TypeError("circuit must be a qiskit.QuantumCircuit")
    circuit = circuit.copy()
    if circuit.num_qubits != num_qubits:
        raise ValueError(f"circuit must have exactly {num_qubits} qubits")
    if circuit.num_clbits:
        raise UnsupportedOperationError("evaluation circuits cannot contain classical bits")
    if circuit.parameters:
        raise UnsupportedOperationError("evaluation circuits cannot contain unbound parameters")
    if not math.isfinite(float(circuit.global_phase)):
        raise ValueError("circuit global phase must be finite")
    allowed = _SUPPORTED | {Barrier} | (_T_GATES if allow_t else set())
    for instruction in circuit.data:
        operation = instruction.operation
        # Match Qiskit gate classes, not names: a custom gate can be named 'h'.
        operation_type = getattr(operation, "base_class", type(operation))
        if operation_type not in allowed or operation.params:
            raise UnsupportedOperationError(
                f"Unsupported operation {operation.name!r}. Supported gates: "
                f"id, x, y, z, h, s, sdg, {'t, tdg, ' if allow_t else ''}cx, cz, swap, barrier. "
                + (
                    "Other non-Clifford gates must be decomposed first."
                    if allow_t
                    else "Non-Clifford gates require a separate QHE protocol; "
                    "see openqhe.liang for t and tdg."
                )
            )
    return circuit
