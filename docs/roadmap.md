# OpenQHE roadmap

The [SDK blueprint](sdk-blueprint.md) adapts OpenFHE's context-based developer
experience, scheme documentation, examples, and reproducibility practices to
QHE. It keeps protocol assumptions and quantum ownership explicit.

## 1. Correctness foundation — completed

- Installable Python package using Qiskit 2.
- Immutable QOTP keys and fresh random key generation.
- Separate encrypt, evaluate, client key update, and decrypt operations.
- Clifford gate vocabulary with explicit rejection of unsupported operations.
- Bell-state example; exhaustive gate checks and seeded circuit tests.
- Continuous integration, scheme conventions, and a stated simulator boundary.

Acceptance criterion: supported computations decrypt to the same quantum state
as plaintext evaluation, up to global phase, for arbitrary tested input states
and keys. The evaluator API has no secret-key argument.

## 2. Research protocol selection — reference milestone completed

Selected Liang's deferred teleportation procedure for T/T†. The
[protocol specification](protocols/liang-t-gates.md) compares alternatives,
defines measurement and mask conventions, and states the client and simulator
boundaries. The separate `research/liang_reference.py` experiment checks every
measurement branch, repeated T/T†, entangled inputs, and evaluator-view
input independence on small systems. Reproduce the evidence with
`python -m research.validate_liang`.

The quantum procedure is reproduced, but GT/VGT's compiled classical key-update
functions are not implemented. The reference uses public-circuit replay and
makes no compactness or full-scheme security claim.

The selection records:

- Target functionality: permitted circuits, T-count/depth, and output type.
- Client capabilities and whether the protocol is interactive.
- Security definition and computational or information-theoretic assumptions.
- Auxiliary states, measurement feed-forward, key updates, and resource growth.
- Evidence needed to claim correctness for every measurement branch.

Acceptance criterion: a written protocol specification and small reference
experiments that reproduce its gate identities, before integrating it into
the SDK. The new reference meets this criterion; the legacy QuHE routines are
not treated as a validated implementation.

## 3. Consistent SDK interface — in progress

The public `QHEContext(family="qotp", method="clifford")`, literature-backed
method catalog, and runnable selection example are implemented. The functional
API remains compatible and secret keys stay outside the immutable context.
Known unavailable methods are rejected at construction. See the
[family review](qhe-families.md) for the classification and implementation status.
Structured circuit capability and resource analysis remains to be implemented.

Acceptance criterion: an example runs from an installed wheel through the
context interface, the existing API remains compatible, capability reports
agree with evaluator validation, and the context contains only public settings.
Scheme-dependent setup and transcripts remain explicit rather than forcing all
protocols into a Clifford key-update signature.

## 4. Validated non-Clifford SDK integration

Introduce a distinct scheme API and protocol transcript where needed. Test
every branch and repeated T/T† gates on superposed and entangled inputs;
compare resulting density operators or correctly conditioned trajectories.
Account for interaction and auxiliary-qubit costs explicitly.
Use the reference as a correctness oracle for compiled key-update maps and
single-trajectory simulation. Keep Bell-half ownership and private client
measurements explicit in the API.

Acceptance criterion: independent review of the protocol mapping and tests,
with no selection of an arbitrary sampled branch to update an unrelated state.

## 5. Developer workflows and backends

Add mixed-state/noisy simulation, tutorials, stable interfaces, and adapters
as the selected protocol requires. Revisit QuHE's Grover and image-processing
experiments against the supported gate set. Define hardware and quantum
transport boundaries before proposing cloud execution.

Acceptance criterion: documented examples reproduce published expectations,
and resource/performance reports state simulator and protocol costs separately.

The benchmark tool (`python -m benchmarks`, [guide](benchmarks.md)) compares the
implemented protocols. Every run must show three outputs for each circuit: the
encrypted quantum state, the decrypted quantum state, and the state from the same
circuit without QHE. The decrypted state is verified against the last one. New
protocols added to the tool must supply all three.

Follow with a second published QHE construction for comparative experiments,
a structured tutorial path, and versioned documentation. Resource reports should
state workloads, assumptions, environments, and reproducibility instructions.
Record external reviews and reproductions when they occur.

## Release prerequisites

Choose an open-source license, confirm package-name availability, establish
versioning and release policy, and review the public security claims. PyPI
publishing and production-readiness claims are outside this initial milestone.
