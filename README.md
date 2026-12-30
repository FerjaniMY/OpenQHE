# OpenQHE

A Python research SDK for **quantum homomorphic encryption**, building on the
[QuHE prototype](https://github.com/FerjaniMY/QuHE).

The first milestone implements quantum one-time-pad (QOTP) encryption and
homomorphic evaluation of Clifford circuits in a local Qiskit statevector
simulator. It provides a tested **encrypt → evaluate → decrypt** workflow and
keeps client keys separate from the evaluator API.

**Status: research / pre-alpha.** This is not yet a fully homomorphic scheme.
T gates, arbitrary rotations, measurements during evaluation, and hardware
execution are not supported. Sending simulator amplitudes to a remote server
does not provide the privacy guarantee of transmitting an actual encrypted
quantum state. Read the [security model](docs/security-model.md) before use.

## Install

Requires Python 3.10 or newer. From a checkout of this repository:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
```

No PyPI release is assumed. The import name is `openqhe`.

## Encrypt, evaluate, decrypt

```python
from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector

from openqhe import decrypt, encrypt, evaluate, generate_key, update_key

# Client: prepare a state and encrypt it with a fresh secret key.
plaintext = Statevector.from_label("00")
key = generate_key(plaintext.num_qubits)
encrypted = encrypt(plaintext, key)

# Public computation: create an entangled Bell state.
computation = QuantumCircuit(2)
computation.h(0)
computation.cx(0, 1)

# Evaluator: receives no key.
evaluated = evaluate(encrypted, computation)

# Client: track the public computation and decrypt the returned state.
output_key = update_key(key, computation)
decrypted = decrypt(evaluated, output_key)

assert decrypted.equiv(plaintext.evolve(computation))
print(decrypted.probabilities_dict())  # approximately {'00': 0.5, '11': 0.5}
```

Run the complete example with `python examples/bell_state.py`.

### Choose a protocol family and method

```python
from openqhe import QHEContext, list_protocols

ctx = QHEContext(family="qotp", method="clifford")
key = ctx.keygen(plaintext.num_qubits)
encrypted = ctx.encrypt(plaintext, key)
evaluated = ctx.evaluate(encrypted, computation)
decrypted = ctx.decrypt(evaluated, ctx.update_key(key, computation))

for protocol in list_protocols():
    print(protocol.family.value, protocol.method, protocol.status.value)
```

The [literature review and family catalog](docs/qhe-families.md) distinguishes
QOTP, deferred teleportation, classical-FHE-assisted, quantum-code-based,
restricted-model, and continuous-variable constructions. These are SDK groupings
of overlapping techniques, not a universal taxonomy.

Only `qotp` / `clifford` is executable in the installed SDK. Other selections
raise explicit errors: the Liang deferred experiment is `research_only`, while
complete GT/VGT, EPR/AUX, DSS, and other catalog methods are `not_implemented`.
Existing functional calls remain QOTP/Clifford operations.

```sh
python examples/select_protocol.py --list
python examples/select_protocol.py --family qotp --method clifford
```

### Check support and cost

```python
from openqhe import analyze_circuit

report = analyze_circuit(computation, family="qotp", method="clifford")
print(report.support.value, report.resources.server_qubits, report.resources.bell_pairs)
# supported 2 0
```

Unsupported circuits return a report listing every problem. See
[circuit analysis](docs/circuit-analysis.md) for the fields and the schemes covered,
or run `python examples/analyze_circuit.py`.

### Supported evaluation gates

| Gates | Client key update |
| --- | --- |
| `id`, `x`, `y`, `z` | Masks unchanged, up to global phase |
| `h` | Exchange X and Z masks |
| `s`, `sdg` | XOR the X mask into the Z mask |
| `cx`, `cz` | Propagate masks between the specified qubits |
| `swap` | Exchange both masks between the specified qubits |
| `barrier` | No effect |

The API accepts these concrete Qiskit instructions. Composite or custom gates
must be decomposed into this vocabulary first; even a Clifford rotation such as
`rx(pi / 2)` is rejected in rotation form. The entire circuit is validated before
evaluation or key updates. Unsupported operations raise `UnsupportedOperationError`.
Arbitrary normalized pure qubit states are accepted as plaintexts.

Key masks use qubit-index order: `key.x[0]` belongs to qubit 0. Qiskit displays
bitstrings with qubit 0 on the **right**. Decryption returns a `Statevector`,
preserving the quantum state rather than selecting a measurement outcome.

## Development

```sh
python -m pytest
ruff check .
ruff format --check .
python -m build
```

Tests cover all keys for individual supported gates, random multi-gate circuits,
nonadjacent two-qubit gates, sequential evaluation, input validation, and the
QOTP maximally mixed ensemble identity. CI runs the suite on Python 3.10, 3.12,
and 3.13. Statevector memory grows exponentially with the number of qubits;
examples and tests intentionally use small systems.

- [API and scheme conventions](docs/architecture.md)
- [Circuit support and cost analysis](docs/circuit-analysis.md)
- [Security model and limitations](docs/security-model.md)
- [QuHE assessment and migration](docs/quhe-assessment.md)
- [Development roadmap](docs/roadmap.md)
- [SDK blueprint inspired by OpenFHE](docs/sdk-blueprint.md)
- [Contributing](CONTRIBUTING.md)

## SDK direction

OpenQHE takes inspiration from OpenFHE's consistent cryptographic interfaces,
scheme-specific configuration, runnable examples, and research-software practices.
The SDK now provides a public family/method context, literature catalog,
and structured circuit analysis. Distinct interfaces for non-Clifford protocols
are a next step.
The [blueprint](docs/sdk-blueprint.md) distinguishes proposed features from
current capabilities. OpenQHE remains dedicated to QHE; it is an independent
project.

Software citation metadata is provided in [CITATION.cff](CITATION.cff). Also cite
the particular protocol used and record the tested commit or release. The
project does not yet have a published release or software DOI.

## Non-Clifford research

The source checkout includes a separate reference experiment for **T and T†**
using Liang's deferred teleportation construction. It retains the full quantum
state and checks every measurement branch, including repeated gates and
entangled inputs. Read the [protocol selection and specification](docs/protocols/liang-t-gates.md)
for the exact circuit, key rules, comparisons, and resource costs.

```sh
python -m pytest tests/test_liang_reference.py
python -m research.validate_liang --output research/results/liang-validation.json
```

This research code is not included in the installed wheel. The supported
`openqhe.evaluate` API still rejects T/T†. The reference requires a quantum-capable
client and Bell pairs, and its client key processing replays the public circuit;
it is not a complete GT/VGT implementation or compact fully homomorphic scheme.

## Origins and licensing

OpenQHE builds on the research direction of QuHE by Mohamed Yassine Ferjani.
The implementation here is newly written; it does not copy the prototype's
experimental T-gate routines. Neither repository had a declared license at
the start of this milestone. Choosing and adding an open-source license is
required before an open-source release; public repository visibility alone
does not grant an open-source license.
