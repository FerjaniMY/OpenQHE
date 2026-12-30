"""The checks must accept every healthy design and notice every deliberate defect."""

import numpy as np
import pytest
from qiskit import QuantumCircuit
from qiskit.quantum_info import DensityMatrix, Statevector, partial_trace

from openqhe import QOTPKey, encrypt
from research.fault_study import (
    CHECKS,
    CIRCUITS,
    TOLERANCE,
    TWO_RUN_CIRCUITS,
    large_circuits,
    run_checks,
    two_run_distance,
)
from research.liang_reference import evaluate_deferred
from research.protocol_runs import DESIGNS, enumerate_runs, ideal, sample_run

CASES = [(d, c) for d in DESIGNS for c in CIRCUITS if d != "clifford" or c == "clifford_2q"]
# Which checks notice each defect, on a circuit that is able to show it.
EXPECTED = {
    ("clifford", "cx_forgets_z", "clifford_2q"): {"state"},
    ("clifford", "x_only_pad", "clifford_2q"): {"ciphertext", "server_view"},
    ("clifford", "shared_key", "clifford_2q"): {"ciphertext", "server_view"},
    ("liang", "no_phase_fix", "t_h_t"): {"histogram", "state"},
    ("liang", "drops_rz", "t_h_t"): {"histogram", "state"},
    ("liang", "no_pad", "clifford_2q"): {"ciphertext", "server_view"},
    # A teleported output is random even if the stored input never was encrypted.
    ("liang", "no_pad", "t"): {"server_view"},
    ("epr", "no_pad", "t"): {"server_view"},
    ("interactive", "no_pad", "t"): {"server_view"},
    ("liang", "x_only_pad", "t"): {"server_view"},
    ("liang", "visible_rotation", "t"): {"server_view"},
    ("epr", "visible_rotation", "t"): {"server_view"},
    ("clifford", "sends_key", "clifford_2q"): {"server_view"},
    ("liang", "sends_key", "t"): {"server_view"},
    ("epr", "sends_key", "t"): {"server_view"},
    ("interactive", "sends_key", "t"): {"server_view"},
    ("interactive", "visible_fix", "t"): {"server_view"},
    ("interactive", "no_message_mask", "t"): {"server_view"},
    ("interactive", "reused_masks", "two_qubit"): {"server_view"},
}


@pytest.mark.parametrize("design,circuit", CASES)
def test_healthy_designs_pass_every_check(design, circuit):
    errors = run_checks(design, *CIRCUITS[circuit])["errors"]
    assert max(errors.values()) < TOLERANCE


@pytest.mark.parametrize("case", EXPECTED, ids="-".join)
def test_defects_are_noticed_by_the_expected_checks(case):
    design, fault, circuit = case
    errors = run_checks(design, *CIRCUITS[circuit], fault)["errors"]
    assert {c for c in CHECKS if errors[c] > TOLERANCE} == EXPECTED[case]


@pytest.mark.parametrize("design", DESIGNS)
def test_reusing_a_key_for_two_runs_leaks_but_fresh_keys_do_not(design):
    n, ops = TWO_RUN_CIRCUITS[design]
    assert max(run_checks(design, n, ops)["errors"].values()) < TOLERANCE
    assert two_run_distance(design, n, ops, reuse=False) < TOLERANCE
    assert two_run_distance(design, n, ops, reuse=True) > 0.4


def test_plain_circuit_matches_qiskit():
    n, ops = CIRCUITS["two_qubit"]
    circuit = QuantumCircuit(n)
    for name, *qubits in ops:
        getattr(circuit, name)(*qubits)
    # Here qubit 0 is leftmost; in Qiskit it is rightmost.
    expected = Statevector.from_instruction(circuit.reverse_bits())
    np.testing.assert_allclose(ideal(ops, np.eye(4)[0], n), expected.data, atol=1e-12)


@pytest.mark.parametrize("gate", ["t", "tdg"])
def test_liang_server_state_matches_the_reference_implementation(gate):
    circuit = QuantumCircuit(1)
    circuit.h(0)
    getattr(circuit, gate)(0)
    circuit.h(0)
    state = Statevector([0.6, 0.8j])
    seen = {}
    for run in enumerate_runs("liang", [("h", 0), (gate, 0), ("h", 0)], state.data, 1):
        step, _, rho = run.views[-1]
        assert step == "end"
        seen[run.key] = rho
    assert len(seen) == 4
    for (x, z), rho in seen.items():
        result = evaluate_deferred(encrypt(state, QOTPKey((x,), (z,))), circuit)
        expected = partial_trace(result.joint_state, [g.client_half for g in result.gadgets])
        np.testing.assert_allclose(rho, expected.data, atol=1e-12)


def test_sampled_runs_stay_narrow_and_correct_with_many_t_gates():
    for row in large_circuits(t_count=30, shots=5):
        assert row["max_error"] < TOLERANCE
        assert row["simulated_qubits"] <= row["qubits"] + 2


@pytest.mark.parametrize("design", ["liang", "interactive", "epr"])
def test_sampled_outcomes_average_to_the_plain_state(design):
    rng = np.random.default_rng(5)
    n, ops = CIRCUITS["t_h_t"]
    state = np.array([0.6, 0.8j])
    runs = [sample_run(design, ops, state, n, rng) for _ in range(20)]
    average = sum(np.outer(r.decrypted, r.decrypted.conj()) for r in runs) / 20
    np.testing.assert_allclose(average, DensityMatrix(ideal(ops, state, n)).data, atol=1e-12)


@pytest.mark.parametrize(
    "design,ops,fault",
    [
        ("clifford", [("t", 0)], None),
        ("other", [], None),
        ("liang", [("rx", 0)], None),
        ("liang", [("h", 3)], None),
        ("liang", [("cx", 0, 0)], None),
        ("liang", [], "visible_fix"),
    ],
)
def test_invalid_requests_are_rejected(design, ops, fault):
    with pytest.raises(ValueError):
        next(enumerate_runs(design, ops, np.array([1, 0]), 1, fault))
