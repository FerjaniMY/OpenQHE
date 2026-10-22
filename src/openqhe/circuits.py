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
    XGate,
    YGate,
    ZGate,
)

from .errors import UnsupportedOperationError

_SUPPORTED = {IGate, XGate, YGate, ZGate, HGate, SGate, SdgGate, CXGate, CZGate, SwapGate}


def validated_circuit(circuit: QuantumCircuit, num_qubits: int) -> QuantumCircuit:
    """Copy and check the whole circuit before any state or key is transformed."""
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
    for instruction in circuit.data:
        operation = instruction.operation
        # Match Qiskit gate classes, not names: a custom gate can be named 'h'.
        operation_type = getattr(operation, "base_class", type(operation))
        if operation_type not in _SUPPORTED | {Barrier} or operation.params:
            raise UnsupportedOperationError(
                f"Unsupported operation {operation.name!r}. Supported gates: "
                "id, x, y, z, h, s, sdg, cx, cz, swap, barrier. "
                "Non-Clifford gates require a separate QHE protocol."
            )
    return circuit
