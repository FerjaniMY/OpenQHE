<p align="center">
  <img src="docs/assets/banner.svg" alt="OpenQHE: compute on quantum data without seeing it" width="100%">
</p>

<p align="center">
  <a href="https://github.com/FerjaniMY/OpenQHE/actions/workflows/ci.yml"><img src="https://github.com/FerjaniMY/OpenQHE/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-3776ab" alt="Python 3.10 or newer">
  <img src="https://img.shields.io/badge/Qiskit-2.x-6929c4" alt="Qiskit 2.x">
  <img src="https://img.shields.io/badge/status-pre--alpha-e67e22" alt="Status: pre-alpha">
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#encrypt-evaluate-decrypt">Quickstart</a> ·
  <a href="docs/how-it-works.md">How it works</a> ·
  <a href="docs/README.md">Documentation</a> ·
  <a href="CONTRIBUTING.md">Contribute</a>
</p>

OpenQHE is a Python library for **quantum homomorphic encryption**: one party
encrypts a quantum state, another runs a circuit on it without the key, and the
first decrypts the result. It is built on [Qiskit](https://github.com/Qiskit/qiskit)
and made for learning, checking, and comparing published protocols.

> [!IMPORTANT]
> OpenQHE is a local research simulator, and it runs **Clifford circuits only**.
> It is not fully homomorphic encryption, and it does not protect real data. A
> statevector sent to a server can simply be read. See the
> [security model](docs/security-model.md).

## Install

You need Python 3.10 or newer. There is no PyPI release yet, so install from a
checkout:

```sh
git clone https://github.com/FerjaniMY/OpenQHE.git
cd OpenQHE
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
python -m pip install -e .
python examples/bell_state.py
```

## Encrypt, evaluate, decrypt

Make a Bell state on qubits that the evaluator cannot read:

```python
from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector

from openqhe import decrypt, encrypt, evaluate, generate_key, update_key

circuit = QuantumCircuit(2)  # public: both sides know the circuit
circuit.h(0)
circuit.cx(0, 1)

# Client: encrypt with a fresh key.
plaintext = Statevector.from_label("00")
key = generate_key(2)
encrypted = encrypt(plaintext, key)

# Evaluator: run the circuit. There is no key argument.
evaluated = evaluate(encrypted, circuit)

# Client: update the key for the same circuit, then decrypt.
result = decrypt(evaluated, update_key(key, circuit))

assert result.equiv(plaintext.evolve(circuit))
```

The result is the full quantum state, with its phases and entanglement.

```mermaid
sequenceDiagram
    participant C as Client (holds the key)
    participant E as Evaluator (no key)
    C->>C: generate_key, encrypt
    C->>E: encrypted state + public circuit
    E->>E: evaluate
    E->>C: evaluated state
    C->>C: update_key, decrypt
```

## What the evaluator sees

Averaged over the secret keys, the evaluator's qubits are completely random,
whatever the input was. The client still recovers the exact answer.

<p align="center">
  <img src="docs/assets/evaluator-view.svg" alt="Outcome probabilities for the example above. Before encryption: 00 at 100%. Evaluator, averaged over all keys: 25% for each outcome. After decryption: 00 and 11 at 50% each." width="100%">
</p>

[How it works](docs/how-it-works.md) checks this for one qubit in a few lines of
Python and explains why it is true.

## Check the answer without QHE

How do you know the decrypted state is right? Run the same circuit on the plain
input, with no encryption, and compare the two quantum states.

<p align="center">
  <img src="docs/assets/output-check.svg" alt="Output amplitudes for one key. Encrypted: 01 and 10, with opposite signs. Decrypted: 00 and 11, equal. Without QHE: 00 and 11, equal." width="100%">
</p>

These are the Bell circuit's output amplitudes for one key:

| Output state | `00` | `01` | `10` | `11` | Fidelity with the check |
| --- | --- | --- | --- | --- | --- |
| Encrypted | 0 | 1/√2 | −1/√2 | 0 | 0.000 |
| Decrypted | 1/√2 | 0 | 0 | 1/√2 | 1.000 |
| Without QHE (the check) | 1/√2 | 0 | 0 | 1/√2 | – |

Fidelity is 1 when two states are physically the same. A different key can give a
different encrypted output, but the decrypted output matches the check for all 16
keys. Reproduce it with:

```sh
python examples/verify_output.py
```

## What works today

| | Status |
| --- | --- |
| Clifford circuits: `id` `x` `y` `z` `h` `s` `sdg` `cx` `cz` `swap` | Supported |
| Any normalized pure qubit state as input | Supported |
| T and T† gates | [Research experiment](docs/protocols/liang-t-gates.md) in the source checkout; the library rejects them |
| Broadbent–Jeffery, DSS, Mahadev, Brakerski, and other schemes | [Catalogued with references](docs/qhe-families.md), not implemented |
| Arbitrary rotations, mid-circuit measurement, noise, hardware | Not supported |

Unsupported gates raise an error before anything runs. List every catalogued
protocol and its status with:

```sh
python examples/select_protocol.py --list
```

The tests compare results with independent plaintext simulation, for every key
of each supported gate and for random multi-gate circuits.

## Documentation

| I want to… | Read |
| --- | --- |
| Run my own circuit | [Getting started](docs/getting-started.md) |
| Understand the idea, with runnable code | [How it works](docs/how-it-works.md) |
| Look up a function, rule, or error | [API and conventions](docs/architecture.md) |
| Know what is and isn't protected | [Security model](docs/security-model.md) |
| Compare protocols from the literature | [Protocol families](docs/qhe-families.md) |
| Get a quick answer or a definition | [FAQ and glossary](docs/faq.md) |
| See what comes next | [Roadmap](docs/roadmap.md) |

## Contributing

Bug reports, clearer explanations, tests, and implementations of published
protocols are all useful. [CONTRIBUTING.md](CONTRIBUTING.md) covers the setup and
the evidence a protocol needs. Questions and ideas can go in
[Issues](https://github.com/FerjaniMY/OpenQHE/issues).

## Citing

Use [CITATION.cff](CITATION.cff), or GitHub's "Cite this repository" button. Please
also cite the paper behind the protocol you used, and record the commit, because
there is no numbered release yet.

## Origins and licensing

OpenQHE is a new implementation that continues the research direction of the
[QuHE prototype](https://github.com/FerjaniMY/QuHE) by Mohamed Yassine Ferjani.
[OpenFHE](https://github.com/openfheorg/openfhe-development) inspired its interface
style; the two projects are independent.

**No license has been chosen yet.** The code is public to read, but that alone does
not grant permission to reuse or redistribute it.
