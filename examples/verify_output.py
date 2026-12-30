"""Compare the encrypted output, the decrypted output, and the same circuit without QHE."""

from itertools import product

import numpy as np
from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector, state_fidelity

from openqhe import QOTPKey, decrypt, encrypt, evaluate, update_key


def show(state: Statevector) -> str:
    """Format amplitudes with the first nonzero one made positive (global phase)."""
    data = state.data
    first = data[np.flatnonzero(np.abs(data) > 1e-9)[0]]
    data = data * abs(first) / first
    n = state.num_qubits
    return "  ".join(f"{i:0{n}b}: {a.real:+.3f}{a.imag:+.3f}j" for i, a in enumerate(data + 0))


def main() -> None:
    plaintext = Statevector.from_label("00")
    circuit = QuantumCircuit(2)
    circuit.h(0)
    circuit.cx(0, 1)

    # A fixed key makes this output repeatable. Use generate_key for a real run.
    key = QOTPKey(x=(1, 1), z=(1, 0))
    encrypted_output = evaluate(encrypt(plaintext, key), circuit)
    decrypted_output = decrypt(encrypted_output, update_key(key, circuit))

    # The reference never touches OpenQHE: Qiskit runs the circuit on the plaintext.
    reference = plaintext.evolve(circuit)

    print("Encrypted output:", show(encrypted_output.state))
    print("Decrypted output:", show(decrypted_output))
    print("Without QHE:     ", show(reference))
    for name, state in (("encrypted", encrypted_output.state), ("decrypted", decrypted_output)):
        print(f"Fidelity, {name} vs without QHE: {state_fidelity(state, reference):.3f}")

    matches = 0
    for bits in product((0, 1), repeat=4):
        key = QOTPKey(bits[:2], bits[2:])
        output = decrypt(evaluate(encrypt(plaintext, key), circuit), update_key(key, circuit))
        matches += output.equiv(reference)
    print(f"Keys whose decrypted output matches: {matches} of 16")
    if matches != 16:
        raise RuntimeError("A decrypted output differs from the circuit run without QHE")


if __name__ == "__main__":
    main()
