"""Run from the repository after installing OpenQHE."""

from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector, state_fidelity

from openqhe import decrypt, encrypt, evaluate, generate_key, update_key


def main() -> None:
    plaintext = Statevector.from_label("00")
    key = generate_key(2)
    ciphertext = encrypt(plaintext, key)

    circuit = QuantumCircuit(2)
    circuit.h(0)
    circuit.cx(0, 1)

    evaluated = evaluate(ciphertext, circuit)
    output_key = update_key(key, circuit)
    output = decrypt(evaluated, output_key)
    expected = plaintext.evolve(circuit)

    if not output.equiv(expected):
        raise RuntimeError("Decrypted state differs from the plaintext computation")
    print(f"Decrypted Bell-state fidelity: {state_fidelity(output, expected):.12f}")
    print(
        "Output probabilities:",
        {str(bits): round(float(p), 6) for bits, p in output.probabilities_dict().items()},
    )


if __name__ == "__main__":
    main()
