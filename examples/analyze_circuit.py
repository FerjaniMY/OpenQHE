"""Report which schemes support a Clifford+T circuit and what each one costs."""

from qiskit import QuantumCircuit

from openqhe import analyze_circuit


def main() -> None:
    circuit = QuantumCircuit(2)
    circuit.h(0)
    circuit.t(0)
    circuit.cx(0, 1)
    circuit.tdg(1)

    for family, method in [
        ("qotp", "clifford"),
        ("deferred_teleportation", "liang_deferred_reference"),
        ("classical_fhe", "dss"),
    ]:
        report = analyze_circuit(circuit, family=family, method=method)
        print(f"{family}/{method}: {report.support.value}")
        if report.resources is not None:
            costs = report.resources
            print(
                f"  server qubits={costs.server_qubits}, client qubits={costs.client_qubits}, "
                f"T gates={costs.t_gates}, Bell pairs={costs.bell_pairs}"
            )
        for diagnostic in report.diagnostics:
            print(f"  {diagnostic.code.value}: {diagnostic.message}")


if __name__ == "__main__":
    main()
