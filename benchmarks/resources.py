"""Logical resource counts, kept apart from anything measured on the simulator.

``circuit_counts`` is deliberately the only place that inspects an input circuit.
It is a stand-in for the SDK's planned circuit analysis: replace its body when
that lands and nothing else here has to change.
"""

from qiskit import QuantumCircuit

_T_NAMES = {"t", "tdg"}

# How each protocol number is obtained. Published in every results file.
PROVENANCE = {
    "circuit": "Counted from the input circuit as written; depth is not optimised.",
    "bell_pairs": "One per T/T-dagger; checked against the gadgets created in the run.",
    "server_gates": (
        "Counted from the input circuit plus one SWAP per gadget; "
        "checked against the server circuit in the run."
    ),
    "client_qubits_held_during_evaluation": "Protocol formula: one Bell half per T/T-dagger.",
    "server_qubits": "Protocol formula: data qubits plus one Bell half per T/T-dagger.",
    "qubits_sent_to_server": "Protocol formula: encrypted data only; Bell setup is separate.",
    "qubits_returned_to_client": "Protocol formula: data plus stored server halves.",
    "bell_setup_qubits_sent": (
        "ASSUMPTION: one party prepares each pair and sends one half. "
        "A third-party source would send two."
    ),
    "bell_setup_gates": "Protocol formula: one H and one CX per pair.",
    "client_measurement_gates_max": "Upper bound: CX, H and at most one S per T/T-dagger.",
    "client_measured_qubits": "Protocol formula: two single-qubit measurements per T/T-dagger.",
    "client_ordered_measurement_steps": (
        "Protocol formula: later bases can depend on earlier outcomes. Local to the client."
    ),
    "client_pauli_gates_max": "Upper bound: 2n to encrypt plus 2n to decrypt.",
    "client_key_update_gates_replayed": "Counted: public Clifford gates the client walks through.",
    "client_server_rounds_during_evaluation": "Protocol property, given Bell pairs in advance.",
    "classical_fhe": "Neither implementation uses classical homomorphic encryption.",
    "classical_message_bits": "UNKNOWN: no wire format exists for the public circuit.",
    "hardware_mapped_cost": "UNKNOWN: nothing was compiled for or run on hardware.",
}


def circuit_counts(circuit: QuantumCircuit) -> dict:
    counts = {
        str(name): int(count)
        for name, count in sorted(circuit.count_ops().items())
        if name != "barrier"
    }
    return {
        "qubits": circuit.num_qubits,
        "gates": sum(counts.values()),
        "gate_counts": counts,
        "two_qubit_gates": sum(counts.get(name, 0) for name in ("cx", "cz", "swap")),
        "t_count": sum(counts.get(name, 0) for name in _T_NAMES),
        "depth": circuit.depth(),
        "t_depth": circuit.depth(lambda item: item.operation.name in _T_NAMES),
    }


def protocol_costs(counts: dict) -> dict:
    """Costs of the QOTP procedure with one deferred teleportation gadget per T.

    With no T gates this is exactly the Clifford scheme, so both share it.
    """
    n, t = counts["qubits"], counts["t_count"]
    return {
        "bell_pairs": t,
        "server_qubits": n + t,
        "server_gates": counts["gates"] + t,
        "client_qubits_held_during_evaluation": t,
        "qubits_sent_to_server": n,
        "qubits_returned_to_client": n + t,
        "bell_setup_qubits_sent": t,
        "bell_setup_gates": 2 * t,
        "client_measurement_gates_max": 3 * t,
        "client_measured_qubits": 2 * t,
        "client_ordered_measurement_steps": t,
        "client_pauli_gates_max": 4 * n,
        "client_key_update_gates_replayed": counts["gates"] - t,
        "client_server_rounds_during_evaluation": 0,
        "classical_fhe": "none",
        "classical_message_bits": None,
        "hardware_mapped_cost": None,
    }
