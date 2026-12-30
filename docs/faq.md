# FAQ and glossary

## Questions

### Can I protect real data with OpenQHE?

No. Everything runs in one trusted Python process. A simulated ciphertext is a list
of amplitudes, and anyone who receives the list can read and copy it. The privacy
argument applies to physical qubits. See the [security model](security-model.md).

### Is this fully homomorphic encryption?

No. The library evaluates Clifford circuits, which are a limited class. Fully
homomorphic encryption would also need T gates or an equivalent, and decryption work
that doesn't grow with the circuit. See [How it works](how-it-works.md#4-where-it-gets-hard-the-t-gate).

### Does the evaluator learn my circuit?

Yes. The circuit and the number of qubits are public. Only the quantum data is hidden.

### Can the client detect a cheating evaluator?

No. Encryption hides the data but doesn't prove that the evaluator ran the right
circuit. A wrong key isn't detected either.

### Does it run on quantum hardware?

No. It uses Qiskit's local statevector simulator.

### Why is my `rx(pi/2)` rejected when it is a Clifford gate?

The library checks gate types, not matrices. Rewrite the circuit with the supported
gates first, as in [Getting started](getting-started.md#5-see-what-happens-with-an-unsupported-gate).

### How is this different from OpenFHE?

OpenFHE computes on encrypted classical data. OpenQHE is about encrypted quantum
states. OpenQHE borrows ideas about interface style, but it is independent and does
not use OpenFHE.

### Can I use the code in my project?

No license has been chosen yet, so there is no general permission to reuse or
redistribute it. Open an [issue](https://github.com/FerjaniMY/OpenQHE/issues) to ask.

## Glossary

| Term | Meaning |
| --- | --- |
| **Client** | The party that owns the data and the key. |
| **Evaluator** | The party that runs the circuit without the key. Also called the server. |
| **Quantum one-time pad (QOTP)** | Encryption that applies `X` and `Z` to each qubit according to two secret random bits. |
| **Mask** | The secret bits of a key. `key.x` holds the `X` bits and `key.z` the `Z` bits. |
| **Key update** | Working out, from the public circuit, which key opens the evaluated state. |
| **Pauli gates** | `I`, `X`, `Y`, and `Z`. |
| **Clifford gates** | Gates that turn Pauli gates into Pauli gates, such as `H`, `S`, and `CX`. |
| **T gate** | A common non-Clifford gate. With the Clifford gates, it can approximate any quantum computation. |
| **T count** | The number of T and T† gates in a circuit, often the main cost of a QHE scheme. |
| **Maximally mixed state** | A quantum state that carries no information about the input. |
| **Global phase** | An overall factor on a state that no measurement can detect. |
| **Compactness** | Decryption work that does not grow with the size of the evaluated circuit. |
| **Leveled scheme** | A scheme whose setup fixes a limit on circuit depth. |
