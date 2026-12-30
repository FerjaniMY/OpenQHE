# How it works

How can someone run a circuit on qubits they cannot read? This page builds the
answer in four steps. The Python blocks build on each other.

## 1. Hide a qubit with two random bits

A classical one-time pad hides a bit by flipping it, or not, with a secret coin
toss. A qubit needs two coin tosses, because it can be disturbed in two ways: `X`
flips its value and `Z` flips its phase.

The **quantum one-time pad** draws two secret bits per qubit, `x` and `z`. It applies
`X` if `x` is 1, then `Z` if `z` is 1. Someone without those bits sees an average over
all four possibilities, and that average is the same for every input:

```python
from itertools import product

import numpy as np
from qiskit import QuantumCircuit
from qiskit.quantum_info import DensityMatrix, Statevector

from openqhe import QOTPKey, decrypt, encrypt, evaluate, update_key


def evaluator_view(state):
    """Average the encrypted state over every possible key."""
    n = state.num_qubits
    keys = [QOTPKey(bits[:n], bits[n:]) for bits in product((0, 1), repeat=2 * n)]
    return sum(DensityMatrix(encrypt(state, k).state).data for k in keys) / len(keys)


for label in ("0", "1", "+"):
    print(label, np.allclose(evaluator_view(Statevector.from_label(label)), np.eye(2) / 2))
```

```text
0 True
1 True
+ True
```

`I/2` is the *maximally mixed state*: a qubit about which nothing is known. The
evaluator learns nothing about the input, however much computing power it has. This
holds for real qubits and a fresh random key, not for an array of amplitudes that
someone can read. The [security model](security-model.md) covers that difference.

## 2. Compute through the pad

Suppose the evaluator applies `H` to a padded qubit. `H` turns an `X` into a `Z` and a
`Z` into an `X`:

```text
H · X = Z · H        H · Z = X · H
```

So the pad is still there after the gate, with its two bits exchanged. The
evaluator applied `H` to the hidden data without learning anything, and the client
knows how the pad moved.

Every **Clifford** gate behaves this way: it turns one pattern of `X` and `Z` into
another.

| Gate | What happens to the key bits |
| --- | --- |
| `id`, `x`, `y`, `z` | Nothing |
| `h` | `x` and `z` swap |
| `s`, `sdg` | `z` becomes `z XOR x` |
| `cx` (control c, target t) | `x[t]` becomes `x[t] XOR x[c]`; `z[c]` becomes `z[c] XOR z[t]` |
| `cz` (qubits a, b) | `z[a]` becomes `z[a] XOR x[b]`; `z[b]` becomes `z[b] XOR x[a]` |
| `swap` | The two qubits exchange their bits |

## 3. Follow the key

`update_key` applies that table, gate by gate. Here is a Bell circuit with the key
`x = (1, 0)`, `z = (0, 0)`:

```python
key = QOTPKey(x=(1, 0), z=(0, 0))

step1 = QuantumCircuit(2)
step1.h(0)
after_h = update_key(key, step1)
print("after h: ", after_h.x, after_h.z)

step2 = QuantumCircuit(2)
step2.cx(0, 1)
after_cx = update_key(after_h, step2)
print("after cx:", after_cx.x, after_cx.z)
```

```text
after h:  (0, 0) (1, 0)
after cx: (0, 0) (1, 0)
```

`H` turned the `X` on qubit 0 into a `Z`. `CX` then left it alone, because a `Z` on the
control passes straight through. The new key opens the result:

```python
plaintext = Statevector.from_label("00")
bell = step1.compose(step2)

evaluated = evaluate(encrypt(plaintext, key), bell)
result = decrypt(evaluated, after_cx)
print(result.equiv(plaintext.evolve(bell)))
```

```text
True
```

The client does only bit arithmetic here, one small step per gate. The gates on
the quantum state are the evaluator's work.

## 4. Where it gets hard: the T gate

Clifford circuits are not enough for every quantum computation. In fact, an ordinary
computer can simulate them efficiently when they start from simple states. Adding the
**T gate** makes the gate set universal, and T breaks the trick:

```text
T · X = (phase) · X · S† · T
```

An extra `S†` appears, and it is not an `X` or a `Z`, so no new pair of key bits can
describe it. Let's try every possible key:

```python
from qiskit.quantum_info import state_fidelity

prepare = QuantumCircuit(1)
prepare.ry(0.8, 0)
secret = Statevector(prepare)

t_gate = QuantumCircuit(1)
t_gate.t(0)

padded = encrypt(secret, QOTPKey(x=(1,), z=(0,))).state  # the secret x bit is 1
padded = padded.evolve(t_gate)  # step outside the library, which rejects T

for x, z in product((0, 1), repeat=2):
    undo = QuantumCircuit(1)
    if z:
        undo.z(0)
    if x:
        undo.x(0)
    fidelity = state_fidelity(padded.evolve(undo), secret.evolve(t_gate))
    print(f"x={x} z={z} fidelity={fidelity:.3f}")
```

```text
x=0 z=0 fidelity=0.515
x=0 z=1 fidelity=0.000
x=1 z=0 fidelity=0.743
x=1 z=1 fidelity=0.743
```

A correct decryption has fidelity 1, and none of them reaches it. The missing piece
is an `S` gate:

```python
fix = QuantumCircuit(1)
fix.x(0)
fix.s(0)
print(padded.evolve(fix).equiv(secret.evolve(t_gate)))
```

```text
True
```

That `S` is needed only when the secret bit `x` is 1. The evaluator cannot be told,
because that would reveal part of the key. Getting this correction done without
leaking `x` is the central problem of quantum homomorphic encryption, and published
schemes solve it differently:

- **Teleportation.** The client and evaluator share entangled pairs, and the client
  makes the correction later through its own measurements (Liang).
- **Classical homomorphic encryption.** The evaluator receives the key bits in
  encrypted form and uses special quantum states to correct itself (Broadbent–Jeffery,
  Dulek–Schaffner–Speelman, Mahadev, Brakerski).

OpenQHE's library rejects T rather than return a wrong answer. The source checkout
has a [research experiment for T and T†](protocols/liang-t-gates.md) based on
Liang's construction, and [Protocol families](qhe-families.md) compares the schemes.

## Next

- [API and conventions](architecture.md) has the precise equations.
- [Private Quantum Channels](https://arxiv.org/abs/quant-ph/0003101) is a founding
  paper on the quantum one-time pad.
- [Broadbent and Jeffery](https://arxiv.org/abs/1412.8766) introduce homomorphic
  schemes for circuits with few T gates.
