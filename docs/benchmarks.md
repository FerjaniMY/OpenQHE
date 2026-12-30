# Benchmark tool

Status: first version, source checkout only. It compares the installed QOTP
Clifford scheme with the [Liang T/T-dagger reference](protocols/liang-t-gates.md)
in a **local, ideal statevector simulation**. Nothing runs on quantum hardware.

From the repository root, after installing `.[dev]`:

```sh
python -m benchmarks
```

This writes two files to `benchmarks/results/` (change it with `--output-dir`):

- `results.json`: everything recorded, including each input circuit gate by gate.
- [`summary.md`](../benchmarks/results/summary.md): the same numbers as tables.

The command exits with an error if any case decrypts incorrectly.

## The output check

For every circuit that a protocol can run, the tool records three outputs:

1. **Encrypted output**: the state of the evaluator's data qubits, before the client
   does anything.
2. **Decrypted output**: the state after the client decrypts.
3. **Without QHE**: Qiskit runs the same circuit on the unencrypted input. OpenQHE is
   not involved, so this verifies the decrypted output independently.

The decrypted state must match the third within the tolerance, or the case fails.
The summary shows fidelities for every case and amplitudes for the smallest circuits.
`results.json` lists the states for circuits up to five qubits.

The encrypted state depends on the key. One key can leave it equal to the correct
output by chance, so the tool also averages fidelity over 32 random keys. The ideal
average over all keys is `1/2^n`. With T gates, the encrypted data qubits are entangled
with the Bell pairs. They then have probabilities but no amplitudes of their own.

These runs start from `|0...0>`. The random inputs are checked against the circuit
without QHE in the same way. The keys are seeded test keys: publishing both an
encrypted and a decrypted state can reveal the key, so never do it with a real one.

## What is reproducible

`results.json` has three sections:

| Section | Content | Same on every machine? |
| --- | --- | --- |
| `exact` | Workloads, circuit counts, protocol costs, pass/fail status, outcomes checked | Yes, for the same seed and code |
| `outputs` | Encrypted, decrypted and without-QHE states and fidelities | Yes, up to floating-point rounding |
| `measured` | Runtime, memory, floating-point error, environment, source hashes | No |

Verify a results file without overwriting it:

```sh
python -m benchmarks --check benchmarks/results/results.json
```

This reruns every case with the recorded settings and compares the `exact`
and `outputs` sections, allowing `1e-9` for rounding. CI does the same with the committed file. Regenerate that file after
changing a workload, a count, or a protocol's status.

## How to read the numbers

- **Protocol costs are not simulator costs.** Bell pairs, qubits and gates are
  logical counts. Milliseconds and bytes describe the Python simulator only.
- **The Liang client time is a validation cost.** It decrypts all `4^T`
  measurement outcomes. A physical client would follow one.
- **"Not supported" and "over simulator limit" are results.** The Clifford scheme
  rejects T gates. The Liang reference stops at 14 simulated qubits and five
  T gates for full decryption. Both statuses come from attempting the run.
- **Correctness is checked per outcome** against plaintext evolution of the same
  input. All outcomes are enumerated, so there is no shot noise, but the inputs
  are a small seeded sample: agreement is evidence, not a proof.
- **Memory covers Python and NumPy only.** Qiskit's native allocations are not seen.

The `provenance` map in `results.json` says how each cost was obtained and marks
upper bounds, assumptions and unknowns. The number of qubits moved to set up Bell
pairs is an assumption: it takes one party to prepare each pair. Classical message
size and hardware-mapped cost are unknown and recorded as `null`.

## Extending it

- Add a circuit in `benchmarks/workloads.py`. Every protocol is offered it.
- Add a protocol in `benchmarks/protocols.py`, the only module that imports an
  implementation outside the installed SDK. The cost formulas in
  `benchmarks/resources.py` describe the two current protocols; a construction
  with other resources needs its own.
- `circuit_counts` in `benchmarks/resources.py` is a stand-in for the SDK's
  planned circuit analysis and can be replaced on its own.
