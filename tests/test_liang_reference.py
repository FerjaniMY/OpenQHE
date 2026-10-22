"""Check the published instrument, deferred branches, privacy model, and failure cases."""

import inspect
from itertools import product

import numpy as np
import pytest
from qiskit import QuantumCircuit, QuantumRegister
from qiskit.circuit import Gate, Parameter
from qiskit.quantum_info import DensityMatrix, Statevector, partial_trace

from openqhe import QOTPKey, UnsupportedOperationError, encrypt
from research.liang_reference import decrypt_branches, evaluate_deferred
from research.validate_liang import all_keys, check_case, validation_cases

CASES = list(validation_cases())


@pytest.mark.parametrize("case", CASES, ids=[case[0] for case in CASES])
def test_every_branch_matches_plaintext_computation(case):
    _, state, key, circuit = case
    check_case(state, key, circuit)


@pytest.mark.parametrize("gate", ["t", "tdg"])
def test_bell_outcome_labels_against_explicit_gadget_matrix(gate):
    # Independently construct the three-qubit instrument and project with
    # explicit computational-basis bras. Input/data is q0, server q1, client q2.
    unitary = QuantumCircuit(3)
    unitary.h(1)
    unitary.cx(1, 2)
    getattr(unitary, gate)(0)
    unitary.swap(0, 1)
    unitary.s(1)  # x=1
    unitary.cx(1, 2)
    unitary.h(1)
    key = QOTPKey((1,), (0,))
    # |+i> catches X/Z outcome swaps that computational-basis counts miss.
    state = Statevector.from_label("r")
    encrypted = encrypt(state, key)
    full = Statevector.from_label("00").tensor(encrypted.state).evolve(unitary)
    circuit = QuantumCircuit(1)
    getattr(circuit, gate)(0)
    branches = {
        b.outcomes[0]: b for b in decrypt_branches(evaluate_deferred(encrypted, circuit), key)
    }
    for rx, rz in product((0, 1), repeat=2):
        offset = 4 * rx + 2 * rz
        conditional = Statevector(full.data[offset : offset + 2] * 2)
        branch = branches[rx, rz]
        reencrypted = encrypt(branch.plaintext, branch.output_key).state
        assert conditional.equiv(reencrypted)
        assert branch.output_key.x == (1 ^ rx,)
        assert branch.output_key.z == ((1 if gate == "t" else 0) ^ rz,)


def test_plain_t_with_unchanged_pauli_key_is_not_a_valid_protocol():
    circuit = QuantumCircuit(1)
    circuit.t(0)
    state = Statevector.from_label("+")
    key = QOTPKey((1,), (0,))
    inverse_pad = QuantumCircuit(1)
    inverse_pad.x(0)
    naive = encrypt(state, key).state.evolve(circuit).evolve(inverse_pad)
    assert not naive.equiv(state.evolve(circuit))


def test_server_view_is_input_independent_after_averaging_keys():
    # Include all server-held data AND stored Bell halves, not just the output.
    circuit = QuantumCircuit(1)
    circuit.t(0)
    circuit.h(0)
    circuit.tdg(0)
    for label in ("0", "+", "r"):
        ensemble = np.zeros((8, 8), dtype=complex)
        for key in all_keys(1):
            result = evaluate_deferred(encrypt(Statevector.from_label(label), key), circuit)
            client_halves = [g.client_half for g in result.gadgets]
            server_view = partial_trace(result.joint_state, client_halves)
            ensemble += server_view.data / 4
        np.testing.assert_allclose(ensemble, np.eye(8) / 8, atol=1e-12)


def test_qotp_decouples_server_from_unencrypted_reference():
    # Encrypt q0 only. q1 is an untouched external reference, outside the server.
    preparation = QuantumCircuit(2)
    preparation.ry(0.63, 0)
    preparation.cx(0, 1)
    state = Statevector.from_instruction(preparation)
    circuit = QuantumCircuit(2)
    circuit.t(0)
    circuit.h(0)
    circuit.tdg(0)
    ensemble = np.zeros((16, 16), dtype=complex)
    for x, z in product((0, 1), repeat=2):
        result = evaluate_deferred(encrypt(state, QOTPKey((x, 0), (z, 0))), circuit)
        ensemble += partial_trace(result.joint_state, [3, 5]).data / 4
    # Remaining order: data q0, reference q1, server halves q2,q3.
    reference = partial_trace(state, [0]).data
    expected = np.kron(np.eye(4) / 4, np.kron(reference, np.eye(2) / 2))
    np.testing.assert_allclose(ensemble, expected, atol=1e-12)


def test_evaluator_needs_no_key_and_never_operates_on_client_halves():
    assert list(inspect.signature(evaluate_deferred).parameters) == ["ciphertext", "circuit"]
    circuit = QuantumCircuit(1)
    circuit.t(0)
    circuit.h(0)
    circuit.tdg(0)
    result = evaluate_deferred(encrypt(Statevector.from_label("+"), QOTPKey((1,), (1,))), circuit)
    server = result.server_circuit
    forbidden = {g.client_half for g in result.gadgets}
    for instruction in server.data:
        assert forbidden.isdisjoint(server.find_bit(q).index for q in instruction.qubits)
        assert instruction.operation.name != "measure"


def test_clifford_only_empty_and_multiple_register_circuits():
    state = Statevector.from_label("r+")
    for circuit in (QuantumCircuit(2), QuantumCircuit(QuantumRegister(1), QuantumRegister(1))):
        circuit.h(1)
        circuit.cx(1, 0)
        for key in all_keys(2):
            check_case(state, key, circuit)
    check_case(state, QOTPKey((1, 0), (0, 1)), QuantumCircuit(2))


@pytest.mark.parametrize(
    "operation", ["rx", "custom", "measure", "reset", "parameter", "classical"]
)
def test_invalid_circuit_rejected_before_evaluation(operation):
    circuit = QuantumCircuit(1)
    circuit.t(0)
    if operation == "rx":
        circuit.rx(0.123, 0)
    elif operation == "custom":
        circuit.append(Gate("t", 1, []), [0])
    elif operation == "measure":
        circuit.measure_all()
    elif operation == "reset":
        circuit.reset(0)
    elif operation == "parameter":
        circuit.global_phase = Parameter("phase")
    else:
        circuit = QuantumCircuit(1, 1)
        circuit.t(0)
    encrypted = encrypt(Statevector.from_label("+"), QOTPKey((1,), (0,)))
    before = encrypted.state
    with pytest.raises(UnsupportedOperationError):
        evaluate_deferred(encrypted, circuit)
    np.testing.assert_array_equal(before.data, encrypted.state.data)


def test_validation_caps_dimensions_and_input_copies():
    key = QOTPKey((1,), (1,))
    ciphertext = encrypt(Statevector.from_label("+"), key)
    circuit = QuantumCircuit(1)
    circuit.t(0)
    result = evaluate_deferred(ciphertext, circuit)
    saved = result.joint_state
    exposed = result.joint_state
    exposed.data[:] = 0
    circuit.h(0)
    result.server_circuit.x(0)
    np.testing.assert_array_equal(saved.data, result.joint_state.data)
    assert len(list(decrypt_branches(result, key))) == 4
    with pytest.raises(ValueError, match="exactly"):
        evaluate_deferred(ciphertext, QuantumCircuit(2))
    with pytest.raises(ValueError, match="exactly"):
        decrypt_branches(result, QOTPKey((1, 0), (0, 1)))
    with pytest.raises(TypeError):
        decrypt_branches(result, None)
    with pytest.raises(TypeError):
        evaluate_deferred(Statevector.from_label("+"), circuit)
    wide = QuantumCircuit(1)
    for _ in range(7):
        wide.t(0)
    with pytest.raises(ValueError, match="total qubits"):
        evaluate_deferred(ciphertext, wide)
    six = QuantumCircuit(1)
    for _ in range(6):
        six.t(0)
    with pytest.raises(ValueError, match="branches"):
        decrypt_branches(evaluate_deferred(ciphertext, six), key)


def test_wrong_measurement_record_cannot_stand_in_for_a_collapsed_state():
    circuit = QuantumCircuit(1)
    circuit.t(0)
    key = QOTPKey((1,), (0,))
    state = Statevector([np.sqrt(0.3), np.sqrt(0.7) * np.exp(0.41j)])
    branches = list(decrypt_branches(evaluate_deferred(encrypt(state, key), circuit), key))
    # Deliberately pair branch A's ciphertext with branch B's key: this is the
    # legacy failure mode of updating keys from a detached measurement result.
    from openqhe import decrypt

    ciphertext_a = encrypt(branches[0].plaintext, branches[0].output_key)
    wrong = decrypt(ciphertext_a, branches[1].output_key)
    assert not wrong.equiv(state.evolve(circuit))
    np.testing.assert_allclose(
        sum(b.probability * DensityMatrix(b.plaintext).data for b in branches),
        DensityMatrix(state.evolve(circuit)).data,
        atol=1e-12,
    )
