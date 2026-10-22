"""Compare QHE output to independent plaintext evolution, not just bit counts."""

from itertools import product

import numpy as np
import pytest
from qiskit import QuantumCircuit, QuantumRegister
from qiskit.quantum_info import DensityMatrix, Statevector, random_statevector

from openqhe import QOTPKey, decrypt, encrypt, evaluate, update_key


def all_keys(n):
    for bits in product((0, 1), repeat=2 * n):
        yield QOTPKey(bits[:n], bits[n:])


def assert_correct(state, key, circuit):
    ciphertext = encrypt(state, key)
    evaluated = evaluate(ciphertext, circuit)
    output = decrypt(evaluated, update_key(key, circuit))
    expected = state.evolve(circuit)
    assert output.equiv(expected, atol=1e-10, rtol=1e-10)


@pytest.mark.parametrize("gate", ["id", "x", "y", "z", "h", "s", "sdg"])
@pytest.mark.parametrize("key", list(all_keys(1)))
def test_single_qubit_gate_for_every_key(gate, key):
    circuit = QuantumCircuit(1)
    getattr(circuit, gate)(0)
    assert_correct(random_statevector(2, seed=171), key, circuit)


@pytest.mark.parametrize("gate", ["cx", "cz", "swap"])
@pytest.mark.parametrize("key", list(all_keys(2)))
def test_two_qubit_gate_for_every_key(gate, key):
    circuit = QuantumCircuit(2)
    getattr(circuit, gate)(1, 0)
    assert_correct(random_statevector(4, seed=33), key, circuit)


@pytest.mark.parametrize("gate", ["cx", "cz", "swap"])
def test_nonadjacent_qubits_across_registers(gate):
    circuit = QuantumCircuit(QuantumRegister(2, "a"), QuantumRegister(1, "b"))
    getattr(circuit, gate)(2, 0)
    state = random_statevector(8, seed=123)
    for key in all_keys(3):
        assert_correct(state, key, circuit)


@pytest.mark.parametrize("num_qubits", [1, 2, 3, 4])
@pytest.mark.parametrize("seed", range(20))
def test_seeded_random_circuits(num_qubits, seed):
    rng = np.random.default_rng(seed)
    state = random_statevector(2**num_qubits, seed=rng)
    key = QOTPKey(
        tuple(rng.integers(2, size=num_qubits)),
        tuple(rng.integers(2, size=num_qubits)),
    )
    circuit = QuantumCircuit(num_qubits, global_phase=0.37)
    gates = ["id", "x", "y", "z", "h", "s", "sdg"]
    if num_qubits > 1:
        gates += ["cx", "cz", "swap"]
    for _ in range(40):
        gate = str(rng.choice(gates))
        if gate in ("cx", "cz", "swap"):
            first, second = map(int, rng.choice(num_qubits, size=2, replace=False))
            getattr(circuit, gate)(first, second)
        else:
            getattr(circuit, gate)(int(rng.integers(num_qubits)))
    circuit.barrier()
    assert_correct(state, key, circuit)


@pytest.mark.parametrize("num_qubits", [1, 2, 3])
def test_qotp_ensemble_is_maximally_mixed(num_qubits):
    state = random_statevector(2**num_qubits, seed=51)
    ensemble = np.zeros((2**num_qubits, 2**num_qubits), dtype=complex)
    for key in all_keys(num_qubits):
        ensemble += DensityMatrix(encrypt(state, key).state).data / 4**num_qubits
    np.testing.assert_allclose(ensemble, np.eye(2**num_qubits) / 2**num_qubits, atol=1e-12)


def test_empty_computation_and_encrypt_decrypt_round_trip():
    state = random_statevector(8, seed=112)
    for key in all_keys(3):
        assert decrypt(encrypt(state, key), key).equiv(state)
        assert_correct(state, key, QuantumCircuit(3))


def test_sequential_evaluation_matches_composition():
    state = random_statevector(8, seed=113)
    first = QuantumCircuit(3)
    first.h(2)
    first.cx(2, 0)
    second = QuantumCircuit(3)
    second.s(0)
    second.cz(0, 1)
    second.swap(1, 2)
    key = QOTPKey((1, 0, 1), (0, 1, 1))
    encrypted = encrypt(state, key)
    intermediate = evaluate(encrypted, first)
    evaluated = evaluate(intermediate, second)
    updated = update_key(update_key(key, first), second)
    actual = decrypt(evaluated, updated)
    assert actual.equiv(state.evolve(first).evolve(second))


def test_decryption_preserves_relative_phase_and_entanglement():
    preparation = QuantumCircuit(2)
    preparation.h(0)
    preparation.s(0)
    preparation.cx(0, 1)
    state = Statevector.from_instruction(preparation)
    for key in all_keys(2):
        recovered = decrypt(encrypt(state, key), key)
        assert recovered.equiv(state)
        # The same probabilities with the phase removed represent a different state.
        assert not recovered.equiv(Statevector(np.sqrt(recovered.probabilities())))


def test_inputs_and_public_state_accessor_are_independent_copies():
    state = random_statevector(4, seed=77)
    state_before = state.copy()
    x, z = [1, 0], [0, 1]
    key = QOTPKey(x, z)
    x[0] = 0
    z[0] = 1
    assert key == QOTPKey((1, 0), (0, 1))
    circuit = QuantumCircuit(2)
    circuit.h(0)
    circuit.cx(0, 1)
    circuit_before = circuit.copy()
    encrypted = encrypt(state, key)
    encrypted_before = encrypted.state
    exposed = encrypted.state
    exposed.data[:] = 0
    evaluated = evaluate(encrypted, circuit)
    decrypt(evaluated, update_key(key, circuit))
    np.testing.assert_array_equal(state.data, state_before.data)
    np.testing.assert_array_equal(encrypted.state.data, encrypted_before.data)
    assert key == QOTPKey((1, 0), (0, 1))
    assert circuit == circuit_before


def test_key_mask_order_matches_qiskit_qubit_indices():
    state = Statevector.from_label("000")
    key = QOTPKey((1, 0, 0), (0, 0, 0))
    assert encrypt(state, key).state.equiv(Statevector.from_label("001"))
