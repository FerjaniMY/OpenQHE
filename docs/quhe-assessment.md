# QuHE assessment and migration

Baseline reviewed:
[QuHE commit ce0f85e](https://github.com/FerjaniMY/QuHE/tree/ce0f85e6892792b2074c4f7c64c1e412848e1aca),
committed February 16, 2023. This assessment is based on source inspection;
the legacy notebook environments were not executed.

QuHE establishes the research direction: a Qiskit-based context for QOTP,
classical key tracking, exploratory non-Clifford routines, and notebooks for
Grover search and image processing. OpenQHE retains that direction with a new
package and API.

| Observation in the prototype | First-milestone response |
| --- | --- |
| `setup.py` has a malformed import/setup invocation; dependencies are undeclared | Standard `pyproject.toml`, declared dependencies, install/build checks |
| Uses old Qiskit entry points such as `BasicAer`, `execute`, `u3`, and circuit addition | Use Qiskit 2 statevector and circuit APIs |
| `Context` mixes keys, circuit building, execution, measurement, and printing | Separate client encryption/key updates/decryption from evaluator operations |
| H and CX require callers to invoke manual gate-specific key updates | Propagate masks by traversing a validated public circuit |
| CX key update assumes adjacent indices | Support explicit control/target indices |
| CZ uses multiplication instead of the required XOR propagation | Implement and exhaustively test the Pauli conjugation rule |
| SWAP update contains `self.keys[O]` and does not exchange both masks correctly | Exchange both X/Z masks and test arbitrary qubit pairs |
| T/T† routines select one entry from sampled counts and do not carry the constructed gadget state into `self.qc` | Reject T/T† pending a validated protocol with coherent branch handling |
| QOTP decryption processes measured bitstrings, losing quantum phase information | Return the full decrypted quantum state |
| The existing test prints outputs without correctness assertions | Compare against independent plaintext evolution, including superpositions |
| No declared license | Record license selection as a release prerequisite |

The next research milestone has reproduced the Liang-labelled direction in a
[separate reference](protocols/liang-t-gates.md), rather than porting the legacy
routine. Source Figure 6 assigns `r_z` to the H/control wire and `r_x` to the
target wire of the Bell measurement. The legacy code labels those two wires in
the opposite way. The new reference follows the source convention and retains
the corresponding conditional state for every result, including later-gadget
entanglement. It uses the distinct T and T† Z-mask updates from Appendix C.

The most relevant source is
[`QHE/Context.py`](https://github.com/FerjaniMY/QuHE/blob/ce0f85e6892792b2074c4f7c64c1e412848e1aca/QHE/Context.py).
`tests/QuHE.py` duplicates much of that implementation; the small test imports
the duplicate. OpenQHE tests import the installed package instead.

## Moving an experiment

1. Prepare a Qiskit `Statevector` locally from the experiment's input circuit.
2. Put the public computation in a separate `QuantumCircuit` using supported
   gates, with no classical registers or measurements.
3. Call `generate_key`, `encrypt`, and `evaluate`.
4. On the client, call `update_key` for the same computation, then `decrypt`.
5. Compare the decrypted state against plaintext execution before examining
   measurement probabilities or samples.

The old `Context` API is not preserved. Grover and image-processing notebooks
must be assessed operation by operation: their use of non-Clifford gates means
they are not automatically supported by this first milestone.
