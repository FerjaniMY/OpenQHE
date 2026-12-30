# T/T-dagger protocol selection and validation

Status: **experimental in the installed package; independent review pending**.
The research reference is validated on a finite ideal-simulation corpus, and
`openqhe.liang` is tested against every branch of it. The supported
`openqhe.evaluate` and `QHEContext` APIs remain Clifford-only.

## Decision and alternatives

Use the quantum procedure in **Liang's teleportation-based GT construction**
as the first reference [1]. It directly addresses the experimental direction in
QuHE, uses the existing QOTP convention, and permits an explicit check of every
measurement branch without implementing classical fully homomorphic encryption.

| Construction | Relevant capability and assumptions | Decision for this milestone |
| --- | --- | --- |
| Liang, GT/VGT [1] | T and T-dagger through Bell pairs and adaptive client measurements; ideal quantum-channel privacy, quantum-capable client; decryption depends on T count | Reproduce its quantum procedure and key rules; use ordinary circuit replay initially |
| Broadbent-Jeffery, EPR/AUX [2] | Clifford+T QHE using suitable quantum-secure classical homomorphic encryption; EPR decryption depends on T count, AUX resources depend strongly on T depth | Useful subsequent comparison, but requires additional cryptographic machinery |
| Dulek-Schaffner-Speelman [3] | Compact evaluation of polynomial-sized quantum circuits using quantum gadgets and suitable quantum-secure classical leveled FHE | Longer-term target when classical FHE and gadget generation can be implemented and assessed together |

The 2024 Ganjian-Paddock-Broadbent paper already demonstrates an open-source
Python simulation of the EPR scheme [4]. An implementation of QHE in Python
alone is therefore not a novelty claim for OpenQHE. Reproducible protocol
comparisons, explicit resource accounting, and a usable SDK are development
goals, not established research novelty.

## Source mapping and deliberate simplifications

The reference follows [1], section 3.2 (single T gate), section 4.3
(deferred measurements for a circuit), Figure 6 (rotated Bell measurement),
and Appendix C (key updates). The T-H-T-H example also appears in Appendix D.

The paper calls the phase gate **P**; Qiskit calls it **S**. The paper writes
the pad as `X^x Z^z`; OpenQHE uses `Z^z X^x`. These differ only by the global
phase `(-1)^(xz)`. The same mask update rules consequently apply.

This reference **does not implement the complete GT or VGT classical layer**:
the client replays the public circuit's Clifford chunks to recover the masks.
GT/VGT instead compile classical key-update functions on the evaluator side.
Our client work therefore still depends on the circuit's Clifford gate count;
we claim neither GT/VGT's decryption complexity nor compact QFHE. We also do
not rely on the paper's general optimality claim as a proved SDK property.

The server circuit and all measurement choices are simulated in one trusted
process. The joint state includes client-held qubits and is not a server
ciphertext serialization format.

## Exact single-gate convention

Let the current mask on the target qubit be `(x,z)`, with
`P(x,z) = Z^z X^x`. For either `G = T` or `G = T-dagger`:

1. Prepare a fresh Bell pair `(s,c)` in `(|00> + |11>)/sqrt(2)`;
   `s` belongs to the server and `c` to the client.
2. The evaluator applies `G` to the data wire `q`, then `SWAP(q,s)`.
   It continues computing on `q`. It keeps `s` for return to the client.
3. After evaluation, the client applies `S^x` to `s`, `CX(s,c)`, then `H(s)`.
4. Measure `s` in the computational basis to obtain **r_z**, and measure `c`
   to obtain **r_x**. The returned tuple is `(r_x,r_z)`.
5. Update the masks using the table below. All right-hand sides use the masks
   from immediately before the T/T-dagger operation.

| Evaluated gate | New X mask | New Z mask |
| --- | --- | --- |
| T | `x XOR r_x` | `z XOR x XOR r_z` |
| T-dagger | `x XOR r_x` | `z XOR r_z` |

Both cases use **S^x**, not S-dagger, in step 3. The differing Z update is
necessary. Do not infer the measurement roles from a displayed Qiskit bitstring.

The relevant identities, up to global phase, are

```text
S^x T       P(x,z) = P(x, z XOR x) T
S^x Tdagger P(x,z) = P(x, z)       Tdagger.
```

The rotated Bell instrument adds the Pauli correction
`X^r_x Z^r_z`. Each **unnormalized** branch has amplitude factor `1/2`,
so its conditional probability is `1/4`. After applying the inverse updated
pad, the branch operator is `exp(i theta) G / 2`. This identity also holds
when the input is entangled with an untouched reference, by tensoring with
the identity on that reference.

### Why all measurements can wait

Once the server swaps the processed data into `s`, it never uses that `s`
again. Client operations on `(s,c)` commute with subsequent server operations
on other wires. Measurements can therefore be deferred until evaluation
finishes. Their **bases must still be chosen in T-gate order**: the X mask
for a later gadget can depend on earlier outcomes and intervening Clifford gates.

The simulator retains all correlations with later Bell pairs. It projects the
actual joint state onto each outcome, normalizes that conditional state, and
removes only the measured wires. It never selects a count string from a separate
execution and uses it to update an unrelated state.

## Installed interface

`openqhe.liang` runs the procedure above with these differences from the reference:

- **Compiled key maps.** `compile_circuit` turns each T/T-dagger gate and the
  Clifford gates before it into a linear map over GF(2). It selects the next
  measurement basis and gives the next key. One more map covers the final Clifford
  gates. This is the form of VGT's functions `g_i` and `f_i` (section 4.4).
  Decryption needs the maps and the original key, not the circuit.
- **One trajectory.** `decrypt` samples each outcome from the conditional state,
  then collapses that same state before choosing the next basis.
- **Ownership.** `ClientSetup` and `ServerSetup` stand for the two sides' Bell
  halves. Each works once, and mismatched sides are rejected.

The maps take `M * 2n * (2n + 1) + (2n)^2` bits, so client key processing does not
grow with the number of Clifford gates. Compiling them does. This is a
statement about this implementation; no GT/VGT compactness bound is claimed.
See [architecture.md](../architecture.md) for the calls and errors.

## Reproduce the reference

From the repository root, after installing `.[dev]`:

```sh
python -m pytest tests/test_liang_reference.py
python -m research.validate_liang --output research/results/liang-validation.json
```

A small experiment, run from the repository root:

```python
from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector
from openqhe import encrypt, generate_key
from research.liang_reference import evaluate_deferred, decrypt_branches

state = Statevector.from_label("+")
key = generate_key(1)
circuit = QuantumCircuit(1)
circuit.t(0)
circuit.h(0)
circuit.tdg(0)

evaluated = evaluate_deferred(encrypt(state, key), circuit)  # no key argument
for branch in decrypt_branches(evaluated, key):
    assert branch.plaintext.equiv(state.evolve(circuit))
```

`research` is available in a source checkout and is deliberately excluded from
the installed wheel. It is not a stable package API. The iterator explores all
outcomes for validation; a physical client would receive only one outcome per
measurement and follow that trajectory.

## Validation evidence

The machine-readable [JSON report](../../research/results/liang-validation.json)
records environment versions, source-file SHA-256 hashes, corpus size, branch
counts, density-operator error, fidelity, and probability errors. Regenerate it
after modifying the reference. It contains no private key or outcome records.

The recorded run contains **164 cases and 6,560 measurement branches**. The
largest absolute density-matrix entry error is below `1e-15`, and the minimum
fidelity is above `0.99999999999999`. These are floating-point agreement results
for the listed corpus, not an exact-arithmetic proof. `tests/test_liang.py`
replays every one of these branches through `openqhe.liang` and compares the
outcome probability, final key, and plaintext.

The corpus covers:

- T and T-dagger for all four one-qubit pads on the six Pauli eigenstates and
  one seeded complex state.
- A maximally entangled input, with only one half encrypted, for every
  one-qubit pad and both target positions. This checks the single-gate channel
  on an untouched external reference, not just output probabilities.
- Repeated T/T-dagger, T followed by T-dagger, and Clifford interleaving,
  including a four-gadget circuit with all 256 outcome sequences for each key.
- A three-qubit circuit with nonadjacent gates, entanglement, and all 64 keys.
- Twelve seeded mixed Clifford+T circuits.

Every case checks each branch against independent plaintext Qiskit evolution,
requires all `4^M` branches, checks each probability against `4^-M`, and checks
that total probability is one. Density operators are compared to preserve
relative phase while ignoring physically irrelevant global phase.

Additional tests check the explicit three-qubit instrument, client/evaluator
wire separation, input validation and nonmutation, simulator resource caps,
and two negative controls: applying T with an unchanged Pauli key, and pairing
one branch's state with another branch's key.

## Privacy boundary

For actual quantum registers, the initial QOTP-averaged data is maximally mixed.
The server halves of trusted Bell pairs are also maximally mixed. A fixed,
key-independent server circuit preserves input independence of this joint
server view. With an external reference, the key-averaged server state is
decoupled from that reference. Measurements and intermediate keys stay private
to the client.

The outcomes must stay private because a dishonest server can make them depend on
the key. If it returns its Bell half without swapping in the data, the client
always obtains `(r_x,r_z) = (0,0)` when the basis bit is 0, and obtains `(0,1)`
half the time when it is 1. Telling the server whether decryption looked right is
also a message that this argument does not cover.

Tests inspect the server's **whole** reduced state, including stored `s`
registers, after tracing out client halves. They also check decoupling from a
nonmaximally entangled external reference. These small numerical checks support
the implementation mapping; they are not an independent security proof.

Assumptions: fresh secret QOTP keys, trusted input preparation and Bell setup,
ideal gates and quantum memory, and correct evaluator behavior for correctness.
Data confidentiality does not provide output authentication, circuit privacy,
malicious-server verification, noise tolerance, or a classical-client protocol.
Readable statevectors, simulator memory, and Python objects do not inherit the
physical quantum-channel privacy guarantee.

## Resources and limitations

Let `n` be the data width, `M` the total number of T and T-dagger gates, and
`N` the number of logical gates. Counts below concern the deferred quantum
procedure, before hardware decomposition and error correction.

| Resource | Count |
| --- | --- |
| Fresh Bell pairs | M |
| Server quantum memory, including data | n + M qubits |
| Client Bell-half memory during evaluation | M qubits |
| Joint statevector width in this reference | n + 2M qubits |
| Extra server SWAP operations | M, or 3M CX under standard decomposition |
| Bell setup | M H and M CX |
| Client rotated Bell measurements | M CX, M H, at most M S, and 2M single-qubit measurements |
| Final client Pauli decryption | At most 2n single-qubit Pauli gates |
| Initial encrypted-data transmission | n qubits; Bell distribution is additional setup |
| Return transmission after evaluation | n + M qubits, plus a public circuit description in this reference |
| Client/server exchanges during evaluation | None when Bell pairs are available and measurements are deferred |
| Outcomes enumerated by this validator | 4^M; this is not the physical protocol's execution cost |

The reference has a 14-qubit joint-state cap and a 1,024-branch decryption cap
(at most five T/T-dagger gadgets for exhaustive decryption). Its statevector
memory scales as `2^(n+2M)`. Client classical processing traverses the public
Clifford gates, with additional copying and validation overhead; it is not
independent of N. `openqhe.liang` moves that traversal into `compile_circuit` and
has the same 14-qubit cap, but no branch cap because it follows one trajectory. No runtime or hardware-advantage claim follows from these tests.

Only the existing Clifford vocabulary plus concrete T/T-dagger gates is
accepted. Arbitrary rotations, mid-circuit measurement/reset, classical control,
noise, partial-register SDK interfaces, and physical quantum transport remain
outside this reference. Universality of Clifford+T means approximation of
arbitrary unitary computations; it does not make every rotation exactly
representable or establish quantum advantage.

## Integration milestone

Items 2 to 4 are implemented in `openqhe.liang`. Item 1 is open, so item 5 is only
met as an experimental interface and must not be described as reviewed.

1. Review this source-to-circuit mapping and measurement conventions independently.
2. Design separate setup, evaluation, and client decryption objects that explicitly
   represent ownership of Bell halves, returned auxiliary registers, and private
   measurement records.
3. Compile circuit-derived binary key-update maps, compare them to this replay
   oracle, and state the measured work and storage costs without borrowing a
   paper's asymptotic claim for a different implementation.
4. Add a single-trajectory simulator with deterministic outcome injection for
   tests and genuine conditional sampling for demonstrations.
5. Promote a distinct experimental protocol API into the package only after its
   mapping, branch handling, and resource accounting have been reviewed.

The current Clifford `evaluate` and `update_key` functions must continue to
reject T gates; a T gate cannot be supported by a key-update formula alone.

## References

1. Min Liang, *Teleportation-based quantum homomorphic encryption scheme with
   quasi-compactness and perfect security*, Quantum Information Processing
   (2020; preprint 2018). [arXiv:1812.07107](https://arxiv.org/abs/1812.07107),
   [DOI](https://doi.org/10.1007/s11128-019-2529-6).
2. Anne Broadbent and Stacey Jeffery, *Quantum homomorphic encryption for
   circuits of low T-gate complexity*, CRYPTO 2015.
   [arXiv:1412.8766](https://arxiv.org/abs/1412.8766).
3. Yfke Dulek, Christian Schaffner, and Florian Speelman, *Quantum homomorphic
   encryption for polynomial-sized circuits*, Theory of Computing 14(7), 2018
   (preprint 2016). [arXiv:1603.09717](https://arxiv.org/abs/1603.09717).
4. Sohrab Ganjian, Connor Paddock, and Anne Broadbent, *Demonstrating Quantum
   Homomorphic Encryption Through Simulation*, IEEE TPS-ISA 2024.
   [arXiv:2406.16247](https://arxiv.org/abs/2406.16247).
