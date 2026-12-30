"""Structured circuit support and resource reports; nothing is executed here.

See docs/circuit-analysis.md for field definitions, sources, and compatibility rules.
"""

import math
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any

from qiskit import QuantumCircuit
from qiskit.circuit import Barrier, Measure, Reset
from qiskit.circuit.library import TdgGate, TGate

from .circuits import _SUPPORTED
from .protocols import ProtocolFamily, ProtocolSpec, ProtocolStatus, get_protocol

ANALYSIS_SCHEMA_VERSION = 1

_CLIFFORD = {gate: gate().name for gate in _SUPPORTED}
_T_GATES = {TGate: "t", TdgGate: "tdg"}
# Rejected by every modeled scheme, but known to contain no T gates.
_T_FREE = {Measure, Reset}

# Limits of research.liang_reference, which is not in the installed wheel.
# tests/test_analysis.py checks that these match the research module.
_LIANG_MAX_SIMULATOR_QUBITS = 14
_LIANG_MAX_BRANCHES = 1024


class SupportStatus(str, Enum):
    """Whether a scheme's rules admit a circuit; UNKNOWN is never a guess of yes."""

    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    UNKNOWN = "unknown"


class DiagnosticCode(str, Enum):
    NO_QUBITS = "no_qubits"
    CLASSICAL_BITS = "classical_bits"
    UNBOUND_PARAMETERS = "unbound_parameters"
    NON_FINITE_GLOBAL_PHASE = "non_finite_global_phase"
    UNSUPPORTED_OPERATION = "unsupported_operation"
    PROTOCOL_NOT_MODELED = "protocol_not_modeled"
    REFERENCE_SIMULATOR_LIMIT = "reference_simulator_limit"


@dataclass(frozen=True, slots=True)
class Diagnostic:
    """One finding. Match on code; message wording may change.

    A blocking diagnostic prevents support=SUPPORTED. For unsupported operations,
    count and first_index locate the instructions in QuantumCircuit.data.
    """

    code: DiagnosticCode
    message: str
    blocking: bool
    operation: str | None = None
    count: int | None = None
    first_index: int | None = None


@dataclass(frozen=True, slots=True)
class CircuitCounts:
    """Scheme-independent counts of the circuit as written, excluding barriers.

    Counts are sorted (name, count) pairs. gate_counts holds recognized Clifford+T
    gates; other_operations holds everything else, so a custom gate named 'h' is
    never counted as a Hadamard. t_count (T plus T-dagger) and t_depth are None
    if another operation might contain or need T gates.
    """

    num_qubits: int
    num_clbits: int
    num_operations: int
    depth: int
    t_count: int | None
    t_depth: int | None
    gate_counts: tuple[tuple[str, int], ...]
    other_operations: tuple[tuple[str, int], ...]


@dataclass(frozen=True, slots=True)
class ResourceCounts:
    """Logical scheme costs, before hardware mapping and error correction.

    These are not simulator costs. Qubit fields count peak logical memory, with
    client_qubits covering only what the client holds during evaluation.
    """

    data_qubits: int
    server_qubits: int
    client_qubits: int
    total_qubits: int
    t_gates: int
    bell_pairs: int
    qubits_sent: int
    qubits_returned: int
    client_measurements: int
    evaluation_rounds: int


@dataclass(frozen=True, slots=True)
class CircuitAnalysis:
    """Report for one circuit and one protocol; it does not authorize evaluation.

    resources is None unless support is SUPPORTED. runnable_in_sdk is also False
    when a scheme supports the circuit but the installed package cannot run it.
    """

    protocol: ProtocolSpec
    support: SupportStatus
    runnable_in_sdk: bool
    circuit: CircuitCounts
    resources: ResourceCounts | None
    diagnostics: tuple[Diagnostic, ...]
    assumptions: tuple[str, ...]
    schema_version: int = ANALYSIS_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable dictionary with the documented keys."""
        circuit = asdict(self.circuit)
        circuit["gate_counts"] = dict(self.circuit.gate_counts)
        circuit["other_operations"] = dict(self.circuit.other_operations)
        return {
            "schema_version": self.schema_version,
            "protocol": {
                "family": self.protocol.family.value,
                "method": self.protocol.method,
                "status": self.protocol.status.value,
            },
            "support": self.support.value,
            "runnable_in_sdk": self.runnable_in_sdk,
            "circuit": circuit,
            "resources": None if self.resources is None else asdict(self.resources),
            "diagnostics": [{**asdict(d), "code": d.code.value} for d in self.diagnostics],
            "assumptions": list(self.assumptions),
        }


@dataclass(frozen=True, slots=True)
class _CostModel:
    supports_t: bool
    resources: Callable[[int, int], ResourceCounts]
    limits: Callable[[int, int], tuple[Diagnostic, ...]]
    assumptions: tuple[str, ...]


def _clifford_resources(n: int, t: int) -> ResourceCounts:
    return ResourceCounts(
        data_qubits=n,
        server_qubits=n,
        client_qubits=0,
        total_qubits=n,
        t_gates=t,
        bell_pairs=0,
        qubits_sent=n,
        qubits_returned=n,
        client_measurements=0,
        evaluation_rounds=0,
    )


def _liang_resources(n: int, t: int) -> ResourceCounts:
    # Resource table in docs/protocols/liang-t-gates.md, with M = t.
    return ResourceCounts(
        data_qubits=n,
        server_qubits=n + t,
        client_qubits=t,
        total_qubits=n + 2 * t,
        t_gates=t,
        bell_pairs=t,
        qubits_sent=n,
        qubits_returned=n + t,
        client_measurements=2 * t,
        evaluation_rounds=0,
    )


def _liang_limits(n: int, t: int) -> tuple[Diagnostic, ...]:
    messages = []
    if n + 2 * t > _LIANG_MAX_SIMULATOR_QUBITS:
        messages.append(
            f"The research reference simulates at most {_LIANG_MAX_SIMULATOR_QUBITS} "
            f"total qubits; this circuit needs {n + 2 * t}."
        )
    if 4**t > _LIANG_MAX_BRANCHES:
        messages.append(
            f"The research reference decrypts at most {_LIANG_MAX_BRANCHES} branches; "
            f"this circuit has 4**{t}."
        )
    return tuple(
        Diagnostic(DiagnosticCode.REFERENCE_SIMULATOR_LIMIT, message, blocking=False)
        for message in messages
    )


_COMMON_ASSUMPTIONS = (
    "Logical counts for the circuit as written: no transpilation, hardware mapping, "
    "noise, or error correction.",
    "The whole input register is encrypted and sent once, and the client keeps no copy.",
)
_MODELS = {
    (ProtocolFamily.QOTP, "clifford"): _CostModel(
        False, _clifford_resources, lambda n, t: (), _COMMON_ASSUMPTIONS
    ),
    (ProtocolFamily.DEFERRED_TELEPORTATION, "liang_deferred_reference"): _CostModel(
        True,
        _liang_resources,
        _liang_limits,
        (
            *_COMMON_ASSUMPTIONS,
            "One fresh, trusted Bell pair per T or T-dagger gate, all prepared before "
            "evaluation; qubits_sent excludes Bell-pair distribution.",
            "Client measurements are deferred until evaluation ends, so evaluation needs "
            "no interaction.",
            "The client replays the public circuit classically; that work is not counted.",
        ),
    ),
}


def _operation_type(operation: Any) -> type:
    # Match gate classes, not names, exactly as validated_circuit does.
    return getattr(operation, "base_class", type(operation))


def _gate_name(operation: Any) -> str | None:
    if operation.params:
        return None
    kind = _operation_type(operation)
    return _CLIFFORD.get(kind) or _T_GATES.get(kind)


def _is_barrier(instruction: Any) -> bool:
    return _operation_type(instruction.operation) is Barrier


def _count(circuit: QuantumCircuit) -> CircuitCounts:
    gates: Counter[str] = Counter()
    others: Counter[str] = Counter()
    t_known = True
    for instruction in circuit.data:
        if _is_barrier(instruction):
            continue
        operation = instruction.operation
        name = _gate_name(operation)
        if name is not None:
            gates[name] += 1
        else:
            others[operation.name] += 1
            t_known &= _operation_type(operation) in _T_FREE
    return CircuitCounts(
        num_qubits=circuit.num_qubits,
        num_clbits=circuit.num_clbits,
        num_operations=gates.total() + others.total(),
        depth=circuit.depth(lambda item: not _is_barrier(item)),
        t_count=gates["t"] + gates["tdg"] if t_known else None,
        t_depth=(
            circuit.depth(lambda item: _gate_name(item.operation) in ("t", "tdg"))
            if t_known
            else None
        ),
        gate_counts=tuple(sorted((+gates).items())),
        other_operations=tuple(sorted(others.items())),
    )


def _find_problems(circuit: QuantumCircuit, supports_t: bool) -> tuple[Diagnostic, ...]:
    """Collect every reason for rejection; validated_circuit stops at the first."""
    found = []

    def block(code: DiagnosticCode, message: str, **location: Any) -> None:
        found.append(Diagnostic(code, message, blocking=True, **location))

    if not circuit.num_qubits:
        block(DiagnosticCode.NO_QUBITS, "The circuit has no qubits.")
    if circuit.num_clbits:
        block(DiagnosticCode.CLASSICAL_BITS, "Evaluation circuits cannot contain classical bits.")
    if circuit.parameters:
        block(
            DiagnosticCode.UNBOUND_PARAMETERS,
            "Evaluation circuits cannot contain unbound parameters.",
        )
    elif not math.isfinite(float(circuit.global_phase)):
        block(DiagnosticCode.NON_FINITE_GLOBAL_PHASE, "The circuit global phase must be finite.")

    # Key on the type too: a custom gate can share a name with a rejected gate.
    rejected: dict[tuple[str, type], list[int]] = {}
    for index, instruction in enumerate(circuit.data):
        operation = instruction.operation
        name = _gate_name(operation)
        if name in _T_GATES.values():
            accepted = supports_t
        else:
            # A barrier's params are empty; anything else here must be a known gate.
            accepted = name is not None or (_is_barrier(instruction) and not operation.params)
        if not accepted:
            key = (operation.name, _operation_type(operation))
            rejected.setdefault(key, []).append(index)
    vocabulary = sorted(_CLIFFORD.values()) + (["t", "tdg"] if supports_t else []) + ["barrier"]
    for (name, _), indices in rejected.items():
        block(
            DiagnosticCode.UNSUPPORTED_OPERATION,
            f"Operation {name!r} is not supported by this scheme. "
            f"Supported: {', '.join(vocabulary)}.",
            operation=name,
            count=len(indices),
            first_index=indices[0],
        )
    return tuple(found)


def analyze_circuit(
    circuit: QuantumCircuit, *, family: ProtocolFamily | str, method: str
) -> CircuitAnalysis:
    """Report whether a scheme supports a circuit and what evaluating it costs.

    Any catalog protocol can be named. Those without a cost model here return
    support=UNKNOWN and resources=None rather than an estimate. Unsupported
    circuits return a report; only an invalid selection or argument type raises.
    """
    protocol = get_protocol(family, method)
    if not isinstance(circuit, QuantumCircuit):
        raise TypeError("circuit must be a qiskit.QuantumCircuit")
    counts = _count(circuit)
    model = _MODELS.get((protocol.family, protocol.method))
    resources = None
    assumptions: tuple[str, ...] = ()
    if model is None:
        support = SupportStatus.UNKNOWN
        diagnostics: tuple[Diagnostic, ...] = (
            Diagnostic(
                DiagnosticCode.PROTOCOL_NOT_MODELED,
                f"OpenQHE has no validated support rules or cost model for "
                f"{protocol.family.value}/{protocol.method}.",
                blocking=True,
            ),
        )
    else:
        diagnostics = _find_problems(circuit, model.supports_t)
        support = SupportStatus.UNSUPPORTED if diagnostics else SupportStatus.SUPPORTED
        if support is SupportStatus.SUPPORTED:
            # Every accepted operation is Clifford+T, so t_count is known here.
            assert counts.t_count is not None
            resources = model.resources(counts.num_qubits, counts.t_count)
            diagnostics = model.limits(counts.num_qubits, counts.t_count)
            assumptions = model.assumptions
    return CircuitAnalysis(
        protocol=protocol,
        support=support,
        runnable_in_sdk=(
            support is SupportStatus.SUPPORTED and protocol.status is ProtocolStatus.SUPPORTED
        ),
        circuit=counts,
        resources=resources,
        diagnostics=diagnostics,
        assumptions=assumptions,
    )
