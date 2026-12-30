# Getting started

This guide takes you from a fresh checkout to running your own encrypted circuit.
[Install OpenQHE](../README.md#install) first. The Python blocks build on each
other, so run them in order in one session or notebook.

## 1. Encrypt a state

The client starts with a quantum state and a fresh random key.

```python
from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector

from openqhe import decrypt, encrypt, evaluate, generate_key, update_key

plaintext = Statevector.from_label("+0")
key = generate_key(plaintext.num_qubits)
encrypted = encrypt(plaintext, key)

print(key)
print(encrypted)
```

```text
QOTPKey(num_qubits=2, masks=<redacted>)
Ciphertext(num_qubits=2)
```

Printing a key hides its bits, so it won't leak into a log by accident. Generate
a new key for every state you encrypt.

To start from a circuit, use `Statevector(preparation_circuit)`. Keep that
circuit on the client, because it describes the secret input.

## 2. Evaluate a circuit

The evaluator needs only the encrypted state and the public circuit.

```python
circuit = QuantumCircuit(2)
circuit.h(1)
circuit.s(0)
circuit.cx(1, 0)

evaluated = evaluate(encrypted, circuit)
```

The circuit must have the same number of qubits as the state, and no classical
bits or measurements.

## 3. Update the key and decrypt

Running the circuit changes which key opens the result. The client works out the
new key from the same public circuit.

```python
output_key = update_key(key, circuit)
result = decrypt(evaluated, output_key)

print(result.equiv(plaintext.evolve(circuit)))
```

```text
True
```

The comparison is the check that QHE worked: `plaintext.evolve(circuit)` runs the
same circuit without any encryption. The encrypted output is a different state in
general, and it changes with the key. To see all three states side by side, run
`python examples/verify_output.py`:

```text
Encrypted output: 00: +0.000+0.000j  01: +0.707+0.000j  10: -0.707+0.000j  11: +0.000+0.000j
Decrypted output: 00: +0.707+0.000j  01: +0.000+0.000j  10: +0.000+0.000j  11: +0.707+0.000j
Without QHE:      00: +0.707+0.000j  01: +0.000+0.000j  10: +0.000+0.000j  11: +0.707+0.000j
Fidelity, encrypted vs without QHE: 0.000
Fidelity, decrypted vs without QHE: 1.000
Keys whose decrypted output matches: 16 of 16
```

For some keys the encrypted output can happen to equal the right answer. The
evaluator can't tell when, because it doesn't have the key.

`equiv` compares two states up to a global phase, which has no physical effect.
Use it instead of comparing amplitudes.

> [!WARNING]
> A wrong key does not raise an error. If you forget `update_key`, `decrypt`
> usually returns a wrong state without complaint.

## 4. Run several circuits in a row

Evaluate and update the key once per circuit, in the same order.

```python
second = QuantumCircuit(2)
second.cz(0, 1)
second.swap(0, 1)

evaluated = evaluate(evaluated, second)
output_key = update_key(output_key, second)

result = decrypt(evaluated, output_key)
print(result.equiv(plaintext.evolve(circuit).evolve(second)))
```

```text
True
```

## 5. See what happens with an unsupported gate

```python
from openqhe import UnsupportedOperationError

unsupported = QuantumCircuit(2)
unsupported.h(0)
unsupported.t(0)

try:
    evaluate(encrypted, unsupported)
except UnsupportedOperationError as error:
    print(error)
```

```text
Unsupported operation 't'. Supported gates: id, x, y, z, h, s, sdg, cx, cz, swap, barrier. Non-Clifford gates require a separate QHE protocol.
```

The whole circuit is checked before any gate runs. If your circuit is Clifford
but uses other gates, Qiskit can often rewrite it:

```python
from qiskit import transpile

other = QuantumCircuit(2)
other.sx(0)
other.cy(0, 1)

rewritten = transpile(other, basis_gates=["h", "s", "sdg", "x", "z", "cx"])
evaluate(encrypted, rewritten)
```

## 6. Choose a protocol by name

`QHEContext` offers the same steps with an explicit protocol choice. It never
stores a key.

```python
from openqhe import QHEContext, UnsupportedProtocolError

ctx = QHEContext(family="qotp", method="clifford")
key = ctx.keygen(2)
evaluated = ctx.evaluate(ctx.encrypt(plaintext, key), circuit)
result = ctx.decrypt(evaluated, ctx.update_key(key, circuit))

try:
    QHEContext(family="classical_fhe", method="dss")
except UnsupportedProtocolError as error:
    print(error)
```

```text
classical_fhe/dss is not implemented in the installed SDK. The executable selection is family='qotp', method='clifford'.
```

Only `qotp` / `clifford` runs today. `list_protocols()` returns the whole catalog.

## Good to know

- **Bit order.** `key.x[0]` belongs to qubit 0, but Qiskit prints qubit 0 on the
  **right**: in `"01"`, qubit 0 is 1.
- **Size.** Memory doubles with every qubit. A 20-qubit state takes 16 MiB and a
  30-qubit state takes 16 GiB, before any working copies.

## Next

[How it works](how-it-works.md) explains why this is possible. The
[API reference](architecture.md) has the exact rules.
