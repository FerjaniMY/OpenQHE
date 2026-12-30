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

## What is reproducible

`results.json` has two sections:

| Section | Content | Same on every machine? |
| --- | --- | --- |
| `exact` | Workloads, circuit counts, protocol costs, pass/fail status, outcomes checked | Yes, for the same seed and code |
| `measured` | Runtime, memory, floating-point error, environment, source hashes | No |

Verify a results file without overwriting it:

```sh
python -m benchmarks --check benchmarks/results/results.json
```

This reruns every case with the recorded settings and compares the `exact`
section. CI does the same with the committed file. Regenerate that file after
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
