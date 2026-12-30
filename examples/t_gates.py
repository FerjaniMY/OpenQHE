"""Evaluate T gates on an encrypted state with the experimental Liang protocol."""

from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector, state_fidelity

from openqhe import encrypt, generate_key, liang


def main() -> None:
    plaintext = Statevector.from_label("+0")
    circuit = QuantumCircuit(2)
    circuit.t(1)
    circuit.cx(1, 0)
    circuit.h(1)
    circuit.tdg(0)

    # Public plan, then trusted setup of one Bell pair per T/T-dagger gate.
    plan = liang.compile_circuit(circuit)
    client, server = liang.setup(plan.t_count)

    # Client: encrypt with a fresh key.
    key = generate_key(plan.num_qubits)
    ciphertext = encrypt(plaintext, key)

    # Server: receives no key.
    evaluated = liang.evaluate(ciphertext, plan, server)

    # Client: measure, update the key, and decrypt. Keep the transcript private.
    result = liang.decrypt(evaluated, client, key)
    expected = plaintext.evolve(circuit)
    if not result.plaintext.equiv(expected):
        raise RuntimeError("Decrypted state differs from the plaintext computation")
    print(f"Decrypted fidelity: {state_fidelity(result.plaintext, expected):.12f}")
    print(plan.resources)


if __name__ == "__main__":
    main()
