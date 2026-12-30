import json
from pathlib import Path

import pytest
from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector

from benchmarks import runner
from benchmarks.__main__ import main
from benchmarks.protocols import PROTOCOLS
from benchmarks.report import render
from benchmarks.resources import PROVENANCE, circuit_counts, protocol_costs
from benchmarks.workloads import Workload, workloads

CLIFFORD, LIANG = PROTOCOLS
SMALL = {"bell_2q", "clifford_t_2q_1t", "t_ladder_1q_6t"}
RECORDED = Path(__file__).resolve().parents[1] / "benchmarks/results/results.json"


@pytest.fixture(scope="module")
def results():
    return runner.run(samples=2, repeats=1, seed=7, only=SMALL)


def _statuses(results):
    return {(c["workload"], c["protocol"]): c["status"] for c in results["exact"]["cases"]}


def test_circuit_counts_on_a_hand_counted_circuit():
    circuit = QuantumCircuit(3)
    circuit.h(0)
    circuit.t(0)
    circuit.barrier()
    circuit.tdg(1)
    circuit.cx(0, 1)
    circuit.t(1)
    counts = circuit_counts(circuit)
    assert counts["gate_counts"] == {"cx": 1, "h": 1, "t": 2, "tdg": 1}
    assert (counts["qubits"], counts["gates"], counts["two_qubit_gates"]) == (3, 5, 1)
    assert counts["t_count"] == 3
    # The barrier orders t(0) before tdg(1), so all five gates are sequential.
    assert (counts["depth"], counts["t_depth"]) == (5, 3)


def test_parallel_t_gates_share_one_layer():
    circuit = QuantumCircuit(2)
    circuit.t([0, 1])
    assert circuit_counts(circuit)["t_depth"] == 1


def test_protocol_costs_match_the_documented_formulas():
    costs = protocol_costs({"qubits": 4, "gates": 35, "t_count": 3})
    assert costs["bell_pairs"] == 3
    assert costs["server_qubits"] == 7
    assert costs["server_gates"] == 38
    assert costs["qubits_returned_to_client"] == 7
    assert costs["client_measured_qubits"] == 6
    assert costs["client_key_update_gates_replayed"] == 32
    assert costs["classical_message_bits"] is None
    assert set(costs) <= set(PROVENANCE)


def test_statuses_come_from_what_each_protocol_did(results):
    assert _statuses(results) == {
        ("bell_2q", CLIFFORD.name): "passed",
        ("bell_2q", LIANG.name): "passed",
        ("clifford_t_2q_1t", CLIFFORD.name): "unsupported",
        ("clifford_t_2q_1t", LIANG.name): "passed",
        ("t_ladder_1q_6t", CLIFFORD.name): "unsupported",
        ("t_ladder_1q_6t", LIANG.name): "simulator_limit",
    }


def test_only_cases_that_ran_have_measurements(results):
    ran = {key for key, status in _statuses(results).items() if status == "passed"}
    assert {(c["workload"], c["protocol"]) for c in results["measured"]["cases"]} == ran


def test_exact_section_is_reproducible(results):
    again = runner.run(samples=2, repeats=2, seed=7, only=SMALL)
    assert again["exact"] == results["exact"]


def test_wrong_output_is_reported_as_failed():
    def wrong(evaluated, key, circuit):
        return [(1.0, Statevector.from_label("00"))]

    broken = runner.Protocol(**{**vars(CLIFFORD), "decrypt": wrong})
    exact, _ = runner.run_case(next(workloads()), broken, samples=1, repeats=1, seed=0)
    assert exact["status"] == "failed"


def test_missing_branch_is_reported_as_failed():
    def incomplete(evaluated, key, circuit):
        return LIANG.decrypt(evaluated, key, circuit)[:-1]

    workload = next(w for w in workloads() if w.name == "clifford_t_2q_1t")
    broken = runner.Protocol(**{**vars(LIANG), "decrypt": incomplete})
    exact, _ = runner.run_case(workload, broken, samples=1, repeats=1, seed=0)
    assert exact["status"] == "failed"


def test_formula_disagreeing_with_the_run_is_an_error():
    broken = runner.Protocol(**{**vars(LIANG), "observed": lambda evaluated: (99, 99)})
    with pytest.raises(runner.ResourceMismatchError):
        runner.run_case(next(workloads()), broken, samples=1, repeats=1, seed=0)


def test_unexpected_value_errors_are_not_hidden_as_limits():
    def fail(ciphertext, circuit):
        raise ValueError("a bug, not a cap")

    broken = runner.Protocol(**{**vars(LIANG), "evaluate": fail})
    with pytest.raises(ValueError, match="a bug"):
        runner.run_case(next(workloads()), broken, samples=1, repeats=1, seed=0)


def test_summary_labels_simulation_and_unknowns(results):
    summary = render(results)
    assert "No quantum hardware" in summary
    assert "UNKNOWN" in summary and "ASSUMPTION" in summary
    assert "over simulator limit" in summary


def test_command_writes_then_checks_results(tmp_path, monkeypatch, capsys):
    circuit = QuantumCircuit(1)
    circuit.t(0)
    monkeypatch.setattr(runner, "workloads", lambda: iter([Workload("one_t", "", circuit)]))
    assert main(["--output-dir", str(tmp_path), "--samples", "1", "--repeats", "1"]) == 0
    path = tmp_path / "results.json"
    assert (tmp_path / "summary.md").read_text(encoding="utf-8").startswith("# OpenQHE")
    assert main(["--check", str(path)]) == 0

    results = json.loads(path.read_text(encoding="utf-8"))
    results["exact"]["cases"][-1]["costs"]["bell_pairs"] = 0
    path.write_text(json.dumps(results), encoding="utf-8")
    assert main(["--check", str(path)]) == 1
    assert "cases" in capsys.readouterr().out


def test_committed_workloads_and_counts_are_current():
    """Cheap staleness guard; CI also reruns the whole recorded corpus with --check."""
    recorded = json.loads(RECORDED.read_text(encoding="utf-8"))["exact"]
    assert [(w["name"], w["counts"], w["instructions"]) for w in recorded["workloads"]] == [
        (w.name, circuit_counts(w.circuit), w.instructions) for w in workloads()
    ]
