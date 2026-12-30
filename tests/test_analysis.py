import json
from dataclasses import FrozenInstanceError, asdict

import pytest
from qiskit import QuantumCircuit
from qiskit.circuit import AnnotatedOperation, Gate, InverseModifier, Parameter
from qiskit.circuit.library import XGate
from qiskit.quantum_info import Statevector

from openqhe import (
    DiagnosticCode,
    ProtocolStatus,
    QHEContext,
    QOTPKey,
    SupportStatus,
    analyze_circuit,
    encrypt,
    evaluate,
    list_protocols,
    update_key,
)
from openqhe import analysis as analysis_module
from research import liang_reference

QOTP = {"family": "qotp", "method": "clifford"}
LIANG = {"family": "deferred_teleportation", "method": "liang_deferred_reference"}


def codes(report):
    return [d.code for d in report.diagnostics]


def clifford_t_circuit():
    circuit = QuantumCircuit(3)
    circuit.h(0)
    circuit.t(0)
    circuit.t(1)
    circuit.barrier()
    circuit.cx(0, 2)
    circuit.tdg(2)
    circuit.t(2)
    return circuit


def variants():
    """Named circuits on both sides of every validation rule."""
    gates = QuantumCircuit(2)
    for name in ["id", "x", "y", "z", "h", "s", "sdg"]:
        getattr(gates, name)(0)
    for name in ["cx", "cz", "swap"]:
        getattr(gates, name)(0, 1)
    gates.barrier()
    yield "all_cliffords", gates
    yield "empty", QuantumCircuit(1)
    yield "no_qubits", QuantumCircuit()
    yield "clbits", QuantumCircuit(1, 1)
    yield "finite_phase", QuantumCircuit(1, global_phase=0.5)
    yield "bad_phase", QuantumCircuit(1, global_phase=float("nan"))
    yield "unbound_phase", QuantumCircuit(1, global_phase=Parameter("p"))
    for name in ["t", "tdg", "sx", "reset"]:
        circuit = QuantumCircuit(1)
        getattr(circuit, name)(0)
        yield name, circuit
    circuit = QuantumCircuit(1)
    circuit.rx(0.5, 0)
    yield "rx", circuit
    circuit = QuantumCircuit(1)
    circuit.rx(Parameter("a"), 0)
    yield "unbound_rx", circuit
    circuit = QuantumCircuit(1)
    circuit.measure_all()
    yield "measure", circuit
    circuit = QuantumCircuit(1)
    circuit.append(Gate("h", 1, []), [0])
    yield "custom_h", circuit
    circuit = QuantumCircuit(1)
    circuit.append(AnnotatedOperation(XGate(), InverseModifier()), [0])
    yield "annotated", circuit
    inner = QuantumCircuit(1)
    inner.t(0)
    circuit = QuantumCircuit(1)
    circuit.append(inner.to_gate(), [0])
    yield "composite_t", circuit
    circuit = QuantumCircuit(1, 1)
    with circuit.if_test((0, 1)):
        circuit.t(0)
    yield "control_flow", circuit


VARIANTS = [pytest.param(circuit, id=name) for name, circuit in variants()]


def accepts(call):
    try:
        call()
    except ValueError:
        return False
    return True


@pytest.mark.parametrize("circuit", VARIANTS)
def test_reports_agree_with_both_evaluators(circuit):
    width = max(circuit.num_qubits, 1)
    encrypted = encrypt(Statevector.from_label("0" * width), QOTPKey([0] * width, [0] * width))
    for selection, evaluator in [(QOTP, evaluate), (LIANG, liang_reference.evaluate_deferred)]:
        report = analyze_circuit(circuit, **selection)
        supported = report.support is SupportStatus.SUPPORTED
        assert supported == accepts(lambda run=evaluator: run(encrypted, circuit))
        assert supported == (report.resources is not None)
        assert supported != any(d.blocking for d in report.diagnostics)
        json.dumps(report.to_dict(), allow_nan=False)


def test_clifford_report():
    circuit = QuantumCircuit(3)
    circuit.h(0)
    circuit.cx(0, 2)
    circuit.barrier()
    report = QHEContext(**QOTP).analyze(circuit)
    assert report == analyze_circuit(circuit, **QOTP)
    assert report.support is SupportStatus.SUPPORTED
    assert report.runnable_in_sdk
    assert report.diagnostics == ()
    assert report.circuit.gate_counts == (("cx", 1), ("h", 1))
    assert (report.circuit.num_operations, report.circuit.depth) == (2, 2)
    assert (report.circuit.t_count, report.circuit.t_depth) == (0, 0)
    resources = report.resources
    assert (resources.server_qubits, resources.client_qubits, resources.total_qubits) == (3, 0, 3)
    assert (resources.t_gates, resources.bell_pairs) == (0, 0)


def test_unsupported_circuit_reports_every_problem_and_no_scheme_cost():
    circuit = clifford_t_circuit()
    circuit.rx(0.1, 0)
    circuit.measure_all()
    report = analyze_circuit(circuit, **QOTP)
    assert report.support is SupportStatus.UNSUPPORTED
    assert not report.runnable_in_sdk
    assert report.resources is None
    assert report.assumptions == ()
    assert codes(report)[0] is DiagnosticCode.CLASSICAL_BITS
    operations = [d for d in report.diagnostics if d.code is DiagnosticCode.UNSUPPORTED_OPERATION]
    assert [(d.operation, d.count, d.first_index) for d in operations] == [
        ("t", 3, 1),
        ("tdg", 1, 5),
        ("rx", 1, 7),
        ("measure", 3, 9),
    ]


def test_liang_costs_match_the_reference_circuit():
    circuit = clifford_t_circuit()
    report = analyze_circuit(circuit, **LIANG)
    assert report.support is SupportStatus.SUPPORTED
    assert not report.runnable_in_sdk  # research-only, not in the installed package
    assert (report.circuit.t_count, report.circuit.t_depth) == (4, 3)
    encrypted = encrypt(Statevector.from_label("000"), QOTPKey([0] * 3, [0] * 3))
    evaluation = liang_reference.evaluate_deferred(encrypted, circuit)
    resources = report.resources
    assert resources.bell_pairs == resources.t_gates == len(evaluation.gadgets) == 4
    assert resources.total_qubits == evaluation.server_circuit.num_qubits == 11
    server = evaluation.server_circuit
    used = {server.find_bit(q).index for item in server.data for q in item.qubits}
    clients = {g.client_half for g in evaluation.gadgets}
    assert resources.client_qubits == len(clients) and not used & clients
    assert resources.server_qubits == 11 - len(clients) == 7
    assert (resources.qubits_sent, resources.qubits_returned) == (3, 7)
    assert (resources.client_measurements, resources.evaluation_rounds) == (8, 0)


def test_reference_simulator_limits_do_not_change_scheme_support():
    limit = DiagnosticCode.REFERENCE_SIMULATOR_LIMIT
    assert analysis_module._LIANG_MAX_SIMULATOR_QUBITS == liang_reference.MAX_SIMULATOR_QUBITS
    assert analysis_module._LIANG_MAX_BRANCHES == liang_reference.MAX_BRANCHES
    for t_count, expected in [(5, []), (6, [limit]), (7, [limit, limit])]:
        circuit = QuantumCircuit(1)
        for _ in range(t_count):
            circuit.t(0)
        report = analyze_circuit(circuit, **LIANG)
        assert report.support is SupportStatus.SUPPORTED
        assert report.resources.bell_pairs == t_count
        assert codes(report) == expected


@pytest.mark.parametrize(
    "protocol",
    [p for p in list_protocols() if p.status is ProtocolStatus.NOT_IMPLEMENTED],
    ids=lambda p: p.method,
)
def test_unmodeled_protocols_are_unknown_not_estimated(protocol):
    report = analyze_circuit(clifford_t_circuit(), family=protocol.family, method=protocol.method)
    assert report.support is SupportStatus.UNKNOWN
    assert report.resources is None
    assert not report.runnable_in_sdk
    assert codes(report) == [DiagnosticCode.PROTOCOL_NOT_MODELED]
    assert report.circuit.t_count == 4


def test_t_count_is_unknown_when_an_operation_could_hide_t_gates():
    named = dict(variants())
    for name in ["composite_t", "custom_h", "rx", "control_flow"]:
        counts = analyze_circuit(named[name], **LIANG).circuit
        assert counts.t_count is None and counts.t_depth is None
        assert counts.gate_counts == ()
    for name in ["measure", "reset"]:
        assert analyze_circuit(named[name], **LIANG).circuit.t_count == 0


def test_dictionary_schema_is_stable():
    """Changing these keys needs a new ANALYSIS_SCHEMA_VERSION and a docs update."""
    result = analyze_circuit(clifford_t_circuit(), **LIANG).to_dict()
    assert result.pop("assumptions")
    assert result == {
        "schema_version": 1,
        "protocol": {**LIANG, "status": "research_only"},
        "support": "supported",
        "runnable_in_sdk": False,
        "circuit": {
            "num_qubits": 3,
            "num_clbits": 0,
            "num_operations": 6,
            "depth": 5,
            "t_count": 4,
            "t_depth": 3,
            "gate_counts": {"cx": 1, "h": 1, "t": 3, "tdg": 1},
            "other_operations": {},
        },
        "resources": {
            "data_qubits": 3,
            "server_qubits": 7,
            "client_qubits": 4,
            "total_qubits": 11,
            "t_gates": 4,
            "bell_pairs": 4,
            "qubits_sent": 3,
            "qubits_returned": 7,
            "client_measurements": 8,
            "evaluation_rounds": 0,
        },
        "diagnostics": [],
    }
    diagnostic = analyze_circuit(clifford_t_circuit(), **QOTP).to_dict()["diagnostics"][0]
    assert set(diagnostic) == {
        "code",
        "message",
        "blocking",
        "operation",
        "count",
        "first_index",
    }


def test_analysis_does_not_mutate_and_a_report_does_not_authorize_a_change():
    circuit = QuantumCircuit(1)
    circuit.h(0)
    before = circuit.copy()
    report = analyze_circuit(circuit, **QOTP)
    assert circuit == before
    with pytest.raises(FrozenInstanceError):
        report.support = SupportStatus.UNKNOWN
    circuit.t(0)
    assert asdict(report.circuit)["num_operations"] == 1
    with pytest.raises(ValueError):
        update_key(QOTPKey([0], [0]), circuit)


def test_invalid_arguments_raise():
    with pytest.raises(TypeError, match="QuantumCircuit"):
        analyze_circuit("h 0", **QOTP)
    with pytest.raises(ValueError, match="Unknown method"):
        analyze_circuit(QuantumCircuit(1), family="qotp", method="typo")
