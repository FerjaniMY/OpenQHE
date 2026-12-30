# QHE families and method selection

Reviewed October 22, 2026. This is a targeted design review of foundational
constructions, not an exhaustive survey or an independent verification of their
security proofs. Primary abstracts and publication records were checked, along
with the continuous-variable paper's protocol discussion and the existing
[Liang source-to-circuit mapping](protocols/liang-t-gates.md).

## Classification

There is no single mutually exclusive taxonomy of QHE families. QOTP is an
encryption primitive shared by several constructions; teleportation is also
used inside FHE-assisted schemes. The families below are **OpenQHE engineering
categories**, grouped by the machinery and interfaces an implementation needs.
A method identifies a particular construction or explicitly scoped reference.

| Family identifier | Methods | Security and functionality in the literature | Interface consequences |
| --- | --- | --- | --- |
| `qotp` | `clifford` | Pauli encryption and Clifford conjugation give ideal information-theoretic input privacy with fresh pads. Clifford evaluation alone is not universal QFHE [1]. | Qubit ciphertext, secret Pauli masks, public circuit, client key propagation. |
| `deferred_teleportation` | `liang_deferred`, `liang_gt`, `liang_vgt`, `liang_deferred_reference` | Liang's GT/VGT use Bell resources and deferred client measurements for Clifford+T evaluation, claiming perfect security and quasi-compactness [3]. | Private client quantum memory, returned auxiliary registers, measurement outcomes, and construction-specific classical key processing. |
| `classical_fhe` | `bj_epr`, `bj_aux`, `dss`, `mahadev`, `brakerski` | Computational-security constructions combine quantum encryption with suitable quantum-secure classical HE/FHE. EPR and AUX have different T-complexity costs [1]; DSS supports compact polynomial-sized circuit evaluation [2]; Mahadev and Brakerski develop classical-key/client capabilities under their assumptions [4,5]. | Classical ciphertexts and evaluation keys, protocol-specific quantum gadgets or encrypted controls, security and circuit-size parameters. |
| `quantum_codes` | `ouyang_tan_fitzsimons` | Code-based information-theoretic construction supporting circuits with a bounded, constant number of non-Clifford gates [6]. | Encoding expansion, code parameters, and a non-Clifford budget; not unrestricted universal compact QFHE. |
| `restricted_model` | `lai_chung_iqp`, `tan_bosonic` | Lai–Chung address IQP circuits [7]. Tan et al. use commuting algebraic actions on bosonic encodings and quantify how much information is hidden [8]. Their functionality and privacy definitions differ. | Circuit/model-specific inputs and encodings; a generic qubit gate whitelist is insufficient. |
| `continuous_variable` | `marshall_displacement` | Random phase-space displacements support encrypted CV computation. Gaussian operations were demonstrated; the cubic-gate construction requires interaction and its ideal security argument does not establish finite-resource universal security [9]. | Modes, displacement distributions, energy/squeezing limits, and explicit interaction. Requires a different backend and state representation. |

These families do not imply a security ranking. In particular, hiding a fraction
of accessible information is not interchangeable with indistinguishability of
arbitrary encrypted quantum states. Finite-energy approximate secrecy is not
perfect secrecy. Classical post-quantum FHE alone is not QHE: the quantum data
and its non-Clifford corrections also need a protocol.

## Distinctions that affect parameters

- **Functionality:** Clifford, IQP, bounded non-Clifford count, bounded T depth,
  leveled universal circuits, and CV operations are different promises.
- **Compactness:** evaluate support does not imply decryption cost independent
  of the evaluated circuit. Broadbent–Jeffery EPR decryption scales quadratically
  in T count; AUX trades this for an evaluation key whose polynomial degree
  grows exponentially with T depth [1]. Liang's quasi-compactness retains T-count
  dependence [3]. DSS targets compact evaluation of polynomial-sized circuits [2].
- **Security:** distinguish perfect/statistical privacy from computational
  assumptions. Yu–Pérez-Delgado–Fitzsimons show an exponential-overhead limitation
  for deterministic perfectly secure fully homomorphic encryption in their
  setting [10]; Lai–Chung also study statistical-security limitations [7]. These
  are not blanket impossibility statements about interactive, restricted,
  computationally secure, or noncompact protocols.
- **Client and interaction:** classical keys do not let a classical device
  prepare an arbitrary unknown quantum input. Record classical versus quantum
  input/output and client operations separately. Noninteractive evaluation may
  still require prior quantum setup and a return transmission [2–4].
- **Leveled versus unbounded:** Brakerski's LWE-based construction supports
  classical key generation and classical encryption/decryption of classical
  messages; LWE alone gives leveled QFHE. Removing the depth bound requires the
  paper's additional circular-security assumption [5]. A `classical_fhe` family
  label alone does not select these assumptions or the maximum evaluation depth.
- **Additional properties:** data privacy, circuit privacy, authentication, and
  verification are separate. Verification has dedicated constructions [11]; it
  is not a flag that can be turned on for an unauthenticated QOTP implementation.

Backend, noise model, security parameter, T budget, and energy cutoff are also
separate from family/method. No generic `security_bits`, `depth`, or CV cutoff
is accepted yet: meaningful validation requires an implemented construction.
In particular, two QOTP bits per qubit are not a tunable classical security level.

## SDK decision and executable selection

`QHEContext(family=..., method=...)` requires an explicit pair. Identifiers are
case-sensitive. `ProtocolFamily` supplies enum alternatives to family strings.
`list_protocols()` and `get_protocol(family, method)` inspect immutable catalog
records with status, descriptions, and paper URLs. Catalog visibility is not
permission to execute an unavailable implementation.

```python
from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector
from openqhe import QHEContext, list_protocols

for protocol in list_protocols():
    print(protocol.family.value, protocol.method, protocol.status.value)

ctx = QHEContext(family="qotp", method="clifford")
state = Statevector.from_label("00")
circuit = QuantumCircuit(2)
circuit.h(0)
circuit.cx(0, 1)
key = ctx.keygen(2)
encrypted = ctx.encrypt(state, key)
evaluated = ctx.evaluate(encrypted, circuit)
output = ctx.decrypt(evaluated, ctx.update_key(key, circuit))
assert output.equiv(state.evolve(circuit))
```

The context holds only immutable public configuration. Its evaluator accepts no
key. Its methods preserve the existing functional API's copying and validation
semantics. Existing `encrypt`, `evaluate`, `update_key`, `decrypt`, and
`generate_key` remain explicitly QOTP/Clifford operations.

| Status | Meaning |
| --- | --- |
| `supported` | Executable through `QHEContext`: only `qotp` / `clifford`. |
| `experimental` | Installed behind its own interface and awaiting independent review: `deferred_teleportation` / `liang_deferred`, in `openqhe.liang`. |
| `research_only` | Source-checkout experiment: `deferred_teleportation` / `liang_deferred_reference`; use the separate research API. |
| `not_implemented` | Literature/catalog entry only, including the complete Liang GT and VGT methods. |

Unknown identifiers and a known method paired with the wrong family raise
`ValueError`. Known unavailable selections raise `UnsupportedProtocolError`, a
`ValueError` subclass, during context construction. There is no fallback to
Clifford and no automatic promotion of source-only experiments.

For example, `QHEContext(family="classical_fhe", method="dss")` reports that DSS
is not implemented. `QHEContext(family="qotp", method="dss")` reports a family
mismatch. `QHEContext(family="deferred_teleportation",
method="liang_deferred_reference")` points to the research interface.

The Liang reference is deliberately named separately: it replays the public
circuit on the client and does not implement the full GT/VGT classical layer.
The experimental `liang_deferred` method has its own setup, evaluation, and
decryption types, because `update_key(key, circuit)` is not sufficient for
measurement-dependent protocols. It compiles key maps in the form VGT uses, but
`liang_vgt` stays `not_implemented` until a reviewer confirms that mapping. All available execution remains a local trusted simulation, whose
readable amplitude arrays do not inherit physical quantum-channel privacy.

## References

1. Anne Broadbent and Stacey Jeffery, *Quantum homomorphic encryption for
   circuits of low T-gate complexity*, CRYPTO 2015 (preprint 2014).
   [Primary paper](https://arxiv.org/abs/1412.8766).
2. Yfke Dulek, Christian Schaffner, and Florian Speelman, *Quantum homomorphic
   encryption for polynomial-sized circuits*, CRYPTO 2016 / Theory of Computing
   2018. [Primary paper](https://arxiv.org/abs/1603.09717).
3. Min Liang, *Teleportation-based quantum homomorphic encryption scheme with
   quasi-compactness and perfect security*, QIP 2020 (preprint 2018).
   [Primary paper](https://arxiv.org/abs/1812.07107).
4. Urmila Mahadev, *Classical homomorphic encryption for quantum circuits*,
   FOCS 2018 (preprint 2017). [Primary paper](https://arxiv.org/abs/1708.02130).
5. Zvika Brakerski, *Quantum FHE (Almost) As Secure As Classical*, CRYPTO 2018.
   [Publication](https://doi.org/10.1007/978-3-319-96878-0_3).
6. Yingkai Ouyang, Si-Hui Tan, and Joseph F. Fitzsimons, *Quantum homomorphic
   encryption from quantum codes*, Physical Review A 2018 (preprint 2015).
   [Primary paper](https://arxiv.org/abs/1508.00938).
7. Ching-Yi Lai and Kai-Min Chung, *On statistically-secure quantum homomorphic
   encryption*, Quantum Information & Computation 2018 (preprint 2017).
   [Publication](https://doi.org/10.26421/QIC18.9-10-4).
8. Si-Hui Tan et al., *A quantum approach to homomorphic encryption*, Scientific
   Reports 2016 (preprint 2014).
   [Publication](https://doi.org/10.1038/srep33467).
9. Kevin Marshall et al., *Continuous-variable quantum computing on encrypted
   data*, Nature Communications 2016.
   [Full text](https://www.nature.com/articles/ncomms13795).
10. Li Yu, Carlos A. Pérez-Delgado, and Joseph F. Fitzsimons, *Limitations on
    information-theoretically-secure quantum homomorphic encryption*, Physical
    Review A 2014. [Primary paper](https://arxiv.org/abs/1406.2456).
11. Gorjan Alagic et al., *Quantum Fully Homomorphic Encryption with Verification*,
    ASIACRYPT 2017. [Publication](https://doi.org/10.1007/978-3-319-70694-8_16).
