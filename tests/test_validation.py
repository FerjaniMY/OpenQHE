from dataclasses import FrozenInstanceError

import numpy as np
import pytest
from qiskit import QuantumCircuit
from qiskit.circuit import AnnotatedOperation, Gate, InverseModifier, Parameter
from qiskit.circuit.library import XGate
from qiskit.quantum_info import Statevector

from openqhe import (
    Ciphertext,
    QOTPKey,
    UnsupportedOperationError,
    decrypt,
    encrypt,
    evaluate,
    generate_key,
    update_key,
)


@pytest.mark.parametrize("n", [0, -1, 1.2, "2", None, True])
def test_reject_invalid_key_width(n):
    with pytest.raises(ValueError, match="positive integer"):
        generate_key(n)


@pytest.mark.parametrize(
    ("x", "z"),
    [([], []), ([1], []), ([1], [0, 1]), ([2], [0]), ([0], [-1]), ([0.5], [0]), ("1", [0])],
)
def test_reject_invalid_masks(x, z):
    with pytest.raises(ValueError):
        QOTPKey(x, z)


def test_key_generation_uses_secrets_and_does_not_print_masks(monkeypatch):
    bits = iter([1, 0, 0, 1, 1, 1])

    def randbits(width):
        assert width == 1
        return next(bits)

    monkeypatch.setattr("openqhe.keys.secrets.randbits", randbits)
    key = generate_key(3)
    assert key == QOTPKey((1, 0, 0), (1, 1, 1))
    assert repr(key) == "QOTPKey(num_qubits=3, masks=<redacted>)"
    with pytest.raises(FrozenInstanceError):
        key.x = (0, 0, 0)


@pytest.mark.parametrize("gate", ["t", "tdg", "rx", "reset", "measure", "custom"])
def test_reject_unsupported_operations_without_mutation(gate):
    circuit = QuantumCircuit(1)
    circuit.h(0)  # A supported prefix must not be applied before a later rejection.
    if gate == "rx":
        circuit.rx(np.pi / 2, 0)
    elif gate == "measure":
        circuit.measure_all()
    elif gate == "custom":
        circuit.append(Gate("h", 1, []), [0])
    else:
        getattr(circuit, gate)(0)
    key = QOTPKey((1,), (0,))
    encrypted = encrypt(Statevector.from_label("+"), key)
    before = encrypted.state
    for operation, value in [(evaluate, encrypted), (update_key, key)]:
        with pytest.raises(UnsupportedOperationError):
            operation(value, circuit)
    np.testing.assert_array_equal(encrypted.state.data, before.data)
    assert key == QOTPKey((1,), (0,))


def test_reject_unbound_parameters_and_unused_classical_registers():
    parameterized = QuantumCircuit(1)
    parameterized.global_phase = Parameter("theta")
    for circuit in [parameterized, QuantumCircuit(1, 1)]:
        with pytest.raises(UnsupportedOperationError):
            update_key(QOTPKey((0,), (1,)), circuit)


def test_reject_composite_gate_even_when_it_contains_only_cliffords():
    inner = QuantumCircuit(1)
    inner.h(0)
    outer = QuantumCircuit(1)
    outer.append(inner.to_gate(), [0])
    with pytest.raises(UnsupportedOperationError):
        update_key(QOTPKey((0,), (0,)), outer)
    assert update_key(QOTPKey((1,), (0,)), outer.decompose()) == QOTPKey((0,), (1,))


def test_reject_annotated_operation_with_public_exception():
    circuit = QuantumCircuit(1)
    circuit.append(AnnotatedOperation(XGate(), InverseModifier()), [0])
    with pytest.raises(UnsupportedOperationError):
        update_key(QOTPKey((1,), (0,)), circuit)


@pytest.mark.parametrize(
    "state",
    [
        Statevector([1, 1]),
        Statevector([np.nan, 0]),
        Statevector([np.inf, 0]),
        Statevector([1, 0, 0]),
        Statevector([1]),
        Statevector([1, 0, 0, 0], dims=(4,)),
    ],
)
def test_reject_invalid_or_nonqubit_states(state):
    with pytest.raises(ValueError):
        encrypt(state, QOTPKey((0,), (0,)))
    with pytest.raises(ValueError):
        Ciphertext(state)


def test_dimension_mismatches():
    state = Statevector.from_label("00")
    key = generate_key(2)
    encrypted = encrypt(state, key)
    with pytest.raises(ValueError, match="exactly 2"):
        encrypt(state, generate_key(1))
    with pytest.raises(ValueError, match="exactly 2"):
        decrypt(encrypted, generate_key(1))
    with pytest.raises(ValueError, match="exactly 2"):
        evaluate(encrypted, QuantumCircuit(1))
    with pytest.raises(ValueError, match="exactly 2"):
        update_key(key, QuantumCircuit(1))


def test_wrong_object_types():
    state = Statevector.from_label("0")
    key = generate_key(1)
    encrypted = encrypt(state, key)
    calls = [
        lambda: encrypt([1, 0], key),
        lambda: encrypt(state, None),
        lambda: evaluate(state, QuantumCircuit(1)),
        lambda: evaluate(encrypted, None),
        lambda: update_key(None, QuantumCircuit(1)),
        lambda: decrypt(state, key),
        lambda: decrypt(encrypted, None),
    ]
    for call in calls:
        with pytest.raises(TypeError):
            call()
