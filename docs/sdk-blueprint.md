# OpenQHE SDK blueprint

Direction recorded October 15, 2026, informed by OpenFHE's official API,
examples, documentation, benchmarks, and contribution model.

OpenQHE is a Python SDK dedicated to quantum homomorphic encryption. Its goal
is to make published QHE constructions understandable, reproducible, and usable
through documented software interfaces. OpenFHE provides a model for the
developer experience and research-software practices. OpenQHE is an independent
project with its own implementation and security claims.

This document describes the target design. Updated October 22, 2026: the public
family/method context and literature catalog are implemented; structured circuit
analysis and non-Clifford protocol integration remain proposed. The working
interface is documented in [architecture.md](architecture.md).

## What we learn from OpenFHE

| Observed OpenFHE practice | OpenQHE adaptation |
| --- | --- |
| Scheme-specific parameters used to construct a cryptographic context | Explicit QHE scheme configuration and a context holding public configuration |
| Familiar key generation, encryption, evaluation, and decryption operations | Consistent operation names, with client key tracking and protocol-specific setup where needed |
| Multiple schemes with documented functionality | A QHE scheme catalog showing capabilities, client requirements, assumptions, and implementation status |
| Separate PKE and BinFHE context families | Shared interfaces where semantics agree; distinct interfaces for protocols with different resource or interaction requirements |
| Simple, advanced, and feature-specific examples | A five-minute example, protocol tutorials, and reproducible research experiments |
| Dedicated benchmark programs | Protocol resource counts and separately measured simulator costs |
| API documentation, release notes, a design paper, and citation guidance | Versioned documentation, evidence-linked releases, and accurate software citation metadata |
| Contribution guidance and independent pre-release testing | Small contribution paths and recorded external reproduction or review as the project grows |

OpenFHE's BFV/BGV/CKKS parameters do not map directly onto QHE. Multiplicative
depth, classical ciphertext serialization, and classical evaluation-key setup
must not be copied into the quantum API without protocol-specific meaning.

## Scope

The SDK supports selecting, configuring, compiling for, simulating, and
evaluating QHE schemes. Circuit analysis answers questions about the selected
QHE scheme: gate compatibility, required resources, and implementation limits.

A system that chooses among QHE, BQC, MPC, and other privacy techniques can
consume OpenQHE as one component. That cross-technique recommendation system
is a separate project. OpenQHE also does not imply OpenFHE integration: a
classical FHE dependency would be introduced only for a QHE construction whose
assumptions and required classical operations have been assessed.

## Target SDK structure

```text
Application / notebook / research experiment
                    |
             Public QHE context
                    |
       Scheme configuration and capabilities
                    |
    Protocol implementation and resource accounting
                    |
         Explicit simulation/backend interface
```

These are responsibilities, not instructions to create empty module trees.
Introduce shared abstractions as working implementations establish their needs.
Keep Python and Qiskit as the first implementation environment. Native code,
additional simulators, or hardware adapters should follow demonstrated needs.

### Context and configuration

`QHEContext` now binds explicit `family` and `method` identifiers. It holds public
configuration, not private keys, client Bell halves, or secret measurement
outcomes. It delegates to the existing QOTP implementation and preserves the
functional API. Backend and construction-specific parameters will follow actual
implementations. This selection and workflow are executable:

```python
ctx = QHEContext(family="qotp", method="clifford")

key = ctx.keygen(plaintext.num_qubits)
encrypted = ctx.encrypt(plaintext, key)
evaluated = ctx.evaluate(encrypted, circuit)
output_key = ctx.update_key(key, circuit)  # client-side operation
output = ctx.decrypt(evaluated, output_key)
```

The proposed `analyze` method should return structured diagnostics, supported/unsupported status,
and resource estimates with their assumptions. Unknown operations or parameters
must produce explicit diagnostics rather than optimistic estimates. Evaluation
must validate again; a report for one circuit cannot authorize a changed circuit.
The context should reject unsupported configurations at construction time.

The names above illustrate QOTP behavior. A non-Clifford protocol may need
private client state, auxiliary resources, and a transcript. A circuit alone
does not determine every protocol's final decryption key. Do not force all
schemes to fit QOTP's `update_key(key, circuit)` signature.

### Scheme and protocol records

Every scheme needs a readable capability record backed by its implementation:

- Identifier, protocol version, exact construction, and paper references.
- Supported gates, input/output types, measurements, and classical control.
- Client quantum operations and quantum memory requirements.
- Setup assumptions, auxiliary states, communication, and interaction.
- Security assumptions and claimed properties; correctness and confidentiality
  must be distinguished from authentication and verifiability.
- Simulation backend, resource limits, and explicit implementation omissions.
- Validation evidence and software maturity, recorded separately.

The runtime catalog is available through `list_protocols()` and documented in
the [literature review](qhe-families.md). The implementation priorities are:

| Construction | Location/status | Capability and boundary |
| --- | --- | --- |
| QOTP with Clifford key propagation | Installed SDK; pre-alpha | Supported Clifford vocabulary and pure-state simulation; no authentication, circuit privacy, or physical quantum transport |
| Liang deferred T/T-dagger, `openqhe.liang` | Installed; experimental, independent review pending | Compiled client key maps and sampled measurements; same quantum procedure and limits as the reference; no compactness claim |
| Liang deferred T/T-dagger reference | Source-only research reference | Finite-corpus branch validation; client quantum memory and measurements; public-circuit replay; not a complete GT/VGT implementation |
| Broadbent-Jeffery EPR/AUX | Future comparison candidate | Requires suitable classical homomorphic encryption and construction-specific resource accounting; not implemented |
| Dulek-Schaffner-Speelman | Longer-term research candidate | Requires its classical FHE assumptions and quantum gadgets; not implemented |

The [Liang specification](protocols/liang-t-gates.md) records the protocol
references and current evidence. Promotion into the installed SDK requires
an explicit integration milestone; a successful research experiment alone
does not change supported package capabilities.

### Quantum ownership and simulation

Preserve the distinction between client data and evaluator inputs. Public
configuration may be replicated. A simulator can copy an amplitude array for
testing, but this does not imply a physical ciphertext can be cloned. Serialized
amplitudes are not a secure network representation of encrypted quantum data.

Future protocol objects should identify who owns each quantum register, which
data can be sent to an evaluator, and which measurement outcomes remain
private. A local joint-state simulator must never be presented as an isolated
server execution service. Classical metadata formats can be designed separately
from physical quantum transport.

## Documentation and audience

Build a learning path with a runnable artifact at each step:

1. **Start:** install, run the Bell-state example, and verify the result.
2. **Understand:** QOTP masks, Clifford propagation, and why T gates need
   additional machinery.
3. **Reproduce:** follow a paper-to-code protocol mapping and regenerate its
   validation report.
4. **Compare:** inspect supported capabilities and resource costs under stated
   assumptions, including differences in client capability and privacy goals.
5. **Contribute:** reproduce an issue, improve a tutorial, add a test, or map
   a published protocol into a research implementation.

Use the existing repository and documentation first. Add a documentation site,
discussion forum, or workshop when there is useful content and participation
to support it. Publish factual progress tied to reproducible artifacts. Track
independent reproductions, useful feedback, contributions, and citations as
evidence of adoption; do not promise audience growth.

## Benchmarks and research claims

Each comparison should report:

- Input circuit, width, gate counts, T/T-dagger count, and relevant depth.
- Client and server qubits, auxiliary states, logical operations, quantum
  transmissions, classical messages, and adaptive rounds.
- Client key-update/decryption work and any classical FHE parameters or costs.
- Simulator runtime and peak memory with environment and software versions.
- Correctness metric, sampling uncertainty where applicable, and corpus size.

Separate logical protocol counts, hardware-mapped costs, and classical
simulation costs. In particular, the Liang validator's exhaustive `4^M`
branch enumeration is a validation cost, not a physical execution requirement.
Parameter-dependent bounds must state their conditions. Missing data should be
reported as unknown. Resource differences alone do not establish a superior
security guarantee or a practical quantum advantage.

## Delivery order

1. The public family/method context, catalog, and installed-package example are
   implemented with functional-API compatibility. Add structured circuit
   capability analysis next.
2. Implemented as experimental, independent review pending: integrate the Liang
   reference behind a distinct protocol interface with
   explicit client state and outcomes. Complete and validate whichever
   classical key-processing layer is claimed by that implementation.
3. Establish repeatable resource reports, then compare a second published
   construction under matched workloads and clearly stated assumptions.
4. Prepare a public research release with an open-source license, versioned
   documentation, citation metadata, and release notes. Record independent
   review accurately; do not describe unreviewed software as audited.

The project remains pre-alpha until its release criteria are met. Do not copy
OpenFHE's organizational scale, claim affiliation, or imply comparable maturity.

## Primary sources inspected

- [OpenFHE repository and project overview](https://github.com/openfheorg/openfhe-development)
- [OpenFHE Python integer example: parameters, context, keys, encryption, evaluation, decryption](https://github.com/openfheorg/openfhe-python/blob/main/examples/pke/simple-integers.py)
- [OpenFHE scheme parameters and restrictions](https://github.com/openfheorg/openfhe-development/tree/main/src/pke/examples#description-of-the-cryptocontext-parameters-and-their-restrictions)
- [OpenFHE benchmark programs](https://github.com/openfheorg/openfhe-development/tree/main/benchmark/src)
- [OpenFHE documentation](https://openfhe-development.readthedocs.io/en/latest/)
- [OpenFHE governance and release practices](https://github.com/openfheorg/openfhe-development/blob/main/docs/sphinx_rsts/misc/governance.rst)
- [OpenFHE design paper](https://eprint.iacr.org/2022/915), linked by the official repository
