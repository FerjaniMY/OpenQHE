# Contributing to OpenQHE

OpenQHE is a pre-alpha Python research SDK for quantum homomorphic encryption.
Useful contributions include reproducible bug reports, clearer explanations,
protocol analysis, correctness tests, and implementations of published schemes.
The [SDK blueprint](docs/sdk-blueprint.md) and [roadmap](docs/roadmap.md) describe
the current direction.

## Getting started

Follow the [installation instructions](README.md#install), then add the development
tools and run the checks:

```sh
python -m pip install -e '.[dev]'
python examples/bell_state.py
python -m pytest
ruff check .
ruff format --check .
```

Start with a narrow, reproducible improvement. Include the problem, its impact,
the change, and relevant verification in a pull request. Report issues through
the repository's Issues page with a minimal example and environment versions.
Use synthetic states and disposable test keys in public reports.

## Protocol contributions

For a new scheme or a change to its cryptographic behavior, provide:

1. The paper, construction, and exact equations or circuit figures used.
2. Gate, bit-order, phase, measurement, and key-update conventions.
3. Client/server ownership, setup assumptions, and private versus public data.
4. Correctness evidence on phases, entanglement, and all relevant branches.
5. Resource costs and any deliberate deviation from the published scheme.

Small research references belong in `research/` until their supported API and
claimed behavior have been established. They are excluded from the installed
wheel. Keep published examples aligned with that distinction.

For changes to the Liang reference, regenerate its evidence:

```sh
python -m research.validate_liang --output research/results/liang-validation.json
```

Compare against independent plaintext evolution or an appropriate channel
identity. Measurement probabilities alone are insufficient when a change can
affect relative phase or entanglement. Deterministic randomness is appropriate
for reproducible experiments, not for the SDK's default key generation.

## Documentation and compatibility

Document observable behavior and unsupported cases. Mark proposed APIs as
proposals and research implementations as research. Preserve working public
interfaces when possible; record intentional incompatibilities and migration
steps. Do not silently substitute one scheme or security assumption for another.

Benchmarks should separate quantum protocol resources from simulator costs and
include enough information for another person to reproduce the result.

## Attribution and licensing

Cite the constructions and prior software that inform a contribution. Keep
third-party license obligations explicit. The project has not selected its
open-source license yet; license selection is a release prerequisite. This
guide does not create a contributor agreement or grant rights to third-party
code. Do not describe the current repository as a licensed open-source release.
