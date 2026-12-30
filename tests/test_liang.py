"""Check openqhe.liang against the research reference and plaintext evolution."""

import inspect
from collections import Counter
from itertools import product

import numpy as np
import pytest
from qiskit import QuantumCircuit
from qiskit.circuit import Gate, Parameter
from qiskit.quantum_info import Statevector, partial_trace, random_statevector

from openqhe import (
    QOTPKey,
    SetupError,
    UnsupportedOperationError,
    encrypt,
    generate_key,
    liang,
    update_key,
)
from research.liang_reference import decrypt_branches, evaluate_deferred
from research.validate_liang import all_keys, validation_cases

CASES = list(validation_cases())


def t_h_tdg():
    circuit = QuantumCircuit(1)
    circuit.t(0)
    circuit.h(0)
    circuit.tdg(0)
    return circuit


def run_server(state, key, circuit):
    plan = liang.compile_circuit(circuit)
    client, server = liang.setup(plan.t_count)
    return liang.evaluate(encrypt(state, key), plan, server), client


def forced(evaluated, key, outcomes):
    remaining = iter(outcomes)
    return liang._decrypt(evaluated, key, lambda _: next(remaining))


@pytest.mark.parametrize("case", CASES, ids=[case[0] for case in CASES])
def test_every_branch_matches_reference_and_plaintext(case):
    _, state, key, circuit = case
    evaluated, _ = run_server(state, key, circuit)
    expected = state.evolve(circuit).data
    branches = list(decrypt_branches(evaluate_deferred(encrypt(state, key), circuit), key))
    assert len(branches) == 4**evaluated.t_count
    for branch in branches:
        result, probability = forced(evaluated, key, branch.outcomes)
        # The reference replays the circuit; this module applies compiled maps.
        assert result.transcript.output_key == branch.output_key
        assert result.transcript.outcomes == branch.outcomes
        assert probability == pytest.approx(branch.probability, abs=1e-12)
        # Overlap ignores only global phase, so relative phase errors are caught.
        assert abs(np.vdot(expected, result.plaintext.data)) == pytest.approx(1, abs=1e-10)


@pytest.mark.parametrize("seed", range(20))
def test_sampled_run_on_seeded_circuits(seed):
    rng = np.random.default_rng(900 + seed)
    n, m = 1 + seed % 3, seed % 5
    circuit = QuantumCircuit(n, global_phase=0.23)
    for step in range(m + 1):
        for _ in range(6):
            gate = str(rng.choice(["h", "s", "sdg", "x", "y", "z", "cx", "cz", "swap"]))
            if gate in ("cx", "cz", "swap"):
                if n > 1:
                    getattr(circuit, gate)(*map(int, rng.choice(n, 2, replace=False)))
            else:
                getattr(circuit, gate)(int(rng.integers(n)))
        circuit.barrier()
        if step < m:
            getattr(circuit, str(rng.choice(["t", "tdg"])))(int(rng.integers(n)))
    state, key = random_statevector(2**n, seed=rng), generate_key(n)
    evaluated, client = run_server(state, key, circuit)
    result = liang.decrypt(evaluated, client, key)
    assert result.plaintext.equiv(state.evolve(circuit))
    assert len(result.transcript.outcomes) == m


def test_sampling_is_repeatable_and_reaches_every_outcome():
    state, key = Statevector.from_label("r"), QOTPKey((1,), (0,))
    circuit = QuantumCircuit(1)
    circuit.t(0)

    def outcome(seed):
        evaluated, client = run_server(state, key, circuit)
        return liang.decrypt(evaluated, client, key, seed=seed).transcript.outcomes

    assert outcome(5) == outcome(5)
    rng = np.random.default_rng(17)
    counts = Counter(outcome(rng) for _ in range(400))
    assert set(counts) == {(pair,) for pair in product((0, 1), repeat=2)}
    # Each outcome has probability 1/4; the bound is over five standard deviations.
    assert all(abs(count - 100) < 45 for count in counts.values())


def test_clifford_circuit_needs_no_bell_pairs_and_matches_update_key():
    circuit = QuantumCircuit(2)
    circuit.h(1)
    circuit.cx(1, 0)
    circuit.s(0)
    state = random_statevector(4, seed=3)
    for key in all_keys(2):
        evaluated, client = run_server(state, key, circuit)
        result = liang.decrypt(evaluated, client, key)
        assert result.transcript == liang.Transcript((), update_key(key, circuit))
        assert result.plaintext.equiv(state.evolve(circuit))


def test_setups_are_single_use():
    state, key = Statevector.from_label("+"), QOTPKey((1,), (1,))
    plan = liang.compile_circuit(t_h_tdg())
    client, server = liang.setup(plan.t_count)
    evaluated = liang.evaluate(encrypt(state, key), plan, server)
    with pytest.raises(SetupError, match="already been used"):
        liang.evaluate(encrypt(state, key), plan, server)
    liang.decrypt(evaluated, client, key)
    with pytest.raises(SetupError, match="already been measured"):
        liang.decrypt(evaluated, client, key)


def test_rejected_calls_do_not_spend_the_setup():
    state, key = Statevector.from_label("+"), QOTPKey((1,), (1,))
    plan = liang.compile_circuit(t_h_tdg())
    client, server = liang.setup(plan.t_count)
    with pytest.raises(ValueError, match="exactly 1"):
        liang.evaluate(encrypt(Statevector.from_label("00"), generate_key(2)), plan, server)
    evaluated = liang.evaluate(encrypt(state, key), plan, server)
    other_client, _ = liang.setup(plan.t_count)
    with pytest.raises(SetupError, match="different setups"):
        liang.decrypt(evaluated, other_client, key)
    with pytest.raises(ValueError, match="exactly 1"):
        liang.decrypt(evaluated, client, generate_key(2))
    with pytest.raises(ValueError):
        liang.decrypt(evaluated, client, key, seed=-1)
    assert not client.used and not other_client.used
    assert liang.decrypt(evaluated, client, key).plaintext.equiv(state.evolve(t_h_tdg()))
    assert client.used


def test_setup_size_and_simulator_limit():
    state, key = Statevector.from_label("0"), QOTPKey((0,), (0,))
    plan = liang.compile_circuit(t_h_tdg())
    _, server = liang.setup(1)
    with pytest.raises(SetupError, match="plan needs 2"):
        liang.evaluate(encrypt(state, key), plan, server)
    wide = QuantumCircuit(1)
    for _ in range(7):
        wide.t(0)
    plan = liang.compile_circuit(wide)
    _, server = liang.setup(7)
    with pytest.raises(ValueError, match="needs 15 qubits"):
        liang.evaluate(encrypt(state, key), plan, server)
    assert not server.used
    for bad in (-1, 1.5, True, None):
        with pytest.raises(ValueError, match="nonnegative"):
            liang.setup(bad)


def test_resource_counts():
    circuit = QuantumCircuit(2)
    circuit.t(0)
    circuit.cx(0, 1)
    circuit.tdg(1)
    circuit.t(0)
    assert liang.compile_circuit(circuit).resources == liang.ResourceCounts(
        bell_pairs=3,
        server_qubits=5,
        client_qubits=3,
        returned_qubits=5,
        key_map_bits=3 * 4 * 5 + 16,
        simulator_qubits=8,
    )


@pytest.mark.parametrize("operation", ["rx", "custom", "measure", "parameter", "classical"])
def test_unsupported_circuits_are_rejected_at_compilation(operation):
    circuit = QuantumCircuit(1, 1 if operation == "classical" else 0)
    circuit.t(0)
    if operation == "rx":
        circuit.rx(0.1, 0)
    elif operation == "custom":
        circuit.append(Gate("t", 1, []), [0])
    elif operation == "measure":
        circuit.measure_all()
    elif operation == "parameter":
        circuit.global_phase = Parameter("phase")
    with pytest.raises(UnsupportedOperationError):
        liang.compile_circuit(circuit)


def test_wrong_object_types():
    key = QOTPKey((0,), (0,))
    ciphertext = encrypt(Statevector.from_label("0"), key)
    plan = liang.compile_circuit(t_h_tdg())
    client, server = liang.setup(2)
    evaluated = liang.evaluate(ciphertext, plan, server)
    for call in (
        lambda: liang.compile_circuit(None),
        lambda: liang.evaluate(None, plan, server),
        lambda: liang.evaluate(ciphertext, t_h_tdg(), server),
        lambda: liang.evaluate(ciphertext, plan, client),
        lambda: liang.decrypt(ciphertext, client, key),
        lambda: liang.decrypt(evaluated, server, key),
        lambda: liang.decrypt(evaluated, client, None),
    ):
        with pytest.raises(TypeError):
            call()
    with pytest.raises(ValueError, match="at least one qubit"):
        liang.compile_circuit(QuantumCircuit())


def test_inputs_are_not_mutated():
    state, key = random_statevector(2, seed=8), QOTPKey((1,), (0,))
    circuit = t_h_tdg()
    plan = liang.compile_circuit(circuit)
    circuit.x(0)
    plan.circuit.x(0)
    assert plan.circuit == t_h_tdg()
    ciphertext = encrypt(state, key)
    before = ciphertext.state.data
    client, server = liang.setup(2)
    evaluated = liang.evaluate(ciphertext, plan, server)
    joint = evaluated._state.data.copy()
    liang.decrypt(evaluated, client, key)
    np.testing.assert_array_equal(ciphertext.state.data, before)
    np.testing.assert_array_equal(evaluated._state.data, joint)


def test_secrets_stay_out_of_the_server_interface_and_representations():
    assert list(inspect.signature(liang.evaluate).parameters) == ["ciphertext", "plan", "server"]
    evaluated, client = run_server(Statevector.from_label("+"), QOTPKey((1,), (1,)), t_h_tdg())
    result = liang.decrypt(evaluated, client, QOTPKey((1,), (1,)))
    assert repr(result.transcript) == "Transcript(t_count=2, outcomes=<redacted>)"
    assert repr(result.transcript) in repr(result)
    assert "Statevector" not in repr(result) + repr(evaluated)
    public = {name for name in dir(evaluated) if not name.startswith("_")}
    assert public == {"num_qubits", "t_count"}


def test_server_register_is_independent_of_the_input():
    # Average over keys; include returned Bell halves, not just the output qubit.
    for label in ("0", "+", "r"):
        ensemble = np.zeros((8, 8), dtype=complex)
        for key in all_keys(1):
            evaluated, _ = run_server(Statevector.from_label(label), key, t_h_tdg())
            ensemble += partial_trace(evaluated._state, [2, 4]).data / 4
        np.testing.assert_allclose(ensemble, np.eye(8) / 8, atol=1e-12)


def test_leaked_outcomes_would_expose_a_key_bit():
    """Documented limit: outcomes are secret, not harmless randomness."""
    circuit = QuantumCircuit(1)
    circuit.t(0)
    plan = liang.compile_circuit(circuit)
    # A dishonest server returns its Bell half without swapping in the data.
    untouched = QuantumCircuit(3)
    untouched.h(1)
    untouched.cx(1, 2)
    state = Statevector.from_label("000").evolve(untouched)
    dishonest = liang.EvaluatedCiphertext(1, 1, "", state, plan._key_maps, plan._final_rows)
    seen = {}

    def record(probabilities):
        seen["p"] = probabilities
        return 0, 0

    liang._decrypt(dishonest, QOTPKey((0,), (0,)), record)
    np.testing.assert_allclose(seen["p"], [[1, 0], [0, 0]], atol=1e-12)
    liang._decrypt(dishonest, QOTPKey((1,), (0,)), record)
    np.testing.assert_allclose(seen["p"], [[0.5, 0.5], [0, 0]], atol=1e-12)
