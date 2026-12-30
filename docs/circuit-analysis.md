# Circuit support and cost analysis

`analyze_circuit` answers two questions about one circuit and one scheme: does
the scheme support it, and what does evaluating it cost? It executes nothing.

```python
from qiskit import QuantumCircuit
from openqhe import analyze_circuit

circuit = QuantumCircuit(2)
circuit.h(0)
circuit.t(0)
circuit.cx(0, 1)

report = analyze_circuit(
    circuit, family="deferred_teleportation", method="liang_deferred_reference"
)
print(report.support.value, report.resources.server_qubits, report.resources.bell_pairs)
# supported 3 1

report = analyze_circuit(circuit, family="qotp", method="clifford")
print(report.support.value, report.diagnostics[0].code.value)
# unsupported unsupported_operation
```

`QHEContext.analyze(circuit)` does the same for the selected context. Use the
function for schemes that cannot be a context yet, such as the Liang reference.
Run `python examples/analyze_circuit.py` for a complete example.

An unsupported circuit returns a report. Only an unknown selection
(`ValueError`) or a wrong argument type (`TypeError`) raises. A report describes
the circuit at that moment; `evaluate` and `update_key` always validate again.

## Which schemes have a cost model

| Scheme | Support rules | Costs |
| --- | --- | --- |
| `qotp` / `clifford` | Same gates as `evaluate` | No T gates or Bell pairs |
| `deferred_teleportation` / `liang_deferred_reference` | The same gates plus `t` and `tdg` | [Liang resource table](protocols/liang-t-gates.md#resources-and-limitations) |
| Every other catalog method | `unknown` | `None` |

Methods without an implementation are reported as unknown rather than estimated
from a paper's asymptotic claims. This includes the complete Liang GT and VGT.

## Report fields

`CircuitAnalysis` is immutable. `to_dict()` returns the same data for JSON, with
enums as strings and the count pairs as objects.

| Field | Meaning |
| --- | --- |
| `schema_version` | Integer, currently 1 (`ANALYSIS_SCHEMA_VERSION`) |
| `protocol` | Catalog record; the dictionary has `family`, `method`, `status` |
| `support` | `supported`, `unsupported`, or `unknown` |
| `runnable_in_sdk` | Supported, and the installed package can execute it |
| `circuit` | `CircuitCounts`, always present |
| `resources` | `ResourceCounts`, or `None` unless `support` is `supported` |
| `diagnostics` | Every problem or limit found |
| `assumptions` | Conditions under which `resources` holds; empty without resources |

### `circuit`: the circuit as written

These do not depend on the scheme. Barriers are not counted, but they order
operations when computing depth, as in Qiskit.

| Field | Meaning |
| --- | --- |
| `num_qubits`, `num_clbits` | Declared width |
| `num_operations`, `depth` | All operations except barriers |
| `t_count` | T plus T-dagger gates, or `None` if unknown |
| `t_depth` | Depth counting only T and T-dagger, or `None` if unknown |
| `gate_counts` | Recognized Clifford+T gates by name |
| `other_operations` | Everything else by name, including custom gates |

`t_count` and `t_depth` are unknown when the circuit has an operation that may
contain or need T gates, such as a rotation, composite gate, or control flow.
The T gates written explicitly are still listed in `gate_counts`. Decompose the
circuit into Clifford+T first to get a complete count.

### `resources`: the scheme's logical cost

`n` is the data width and `M` is `t_count`.

| Field | Meaning | QOTP | Liang reference |
| --- | --- | --- | --- |
| `data_qubits` | Encrypted data width | n | n |
| `server_qubits` | Server memory, including data | n | n + M |
| `client_qubits` | Client memory during evaluation | 0 | M |
| `total_qubits` | Server plus client | n | n + 2M |
| `t_gates` | T and T-dagger applied by the server | 0 | M |
| `bell_pairs` | Fresh Bell pairs consumed | 0 | M |
| `qubits_sent` | Encrypted input, excluding Bell-pair distribution | n | n |
| `qubits_returned` | Returned to the client after evaluation | n | n + M |
| `client_measurements` | Single-qubit measurements by the client | 0 | 2M |
| `evaluation_rounds` | Client-server exchanges during evaluation | 0 | 0 |

These are exact counts of the logical protocol, not simulator, hardware, or
error-correction costs. Classical client work is not counted.

### `diagnostics`

Each has `code`, `message`, `blocking`, `operation`, `count`, and `first_index`.
The last three are `None` unless the code is `unsupported_operation`.
`first_index` is a position in `circuit.data`.

| Code | Blocking | Meaning |
| --- | --- | --- |
| `no_qubits` | Yes | Zero-width circuit |
| `classical_bits` | Yes | The circuit declares classical bits |
| `unbound_parameters` | Yes | Parameters have no values |
| `non_finite_global_phase` | Yes | Global phase is NaN or infinite |
| `unsupported_operation` | Yes | One entry for each kind of rejected operation |
| `protocol_not_modeled` | Yes | No support rules or cost model; support is unknown |
| `reference_simulator_limit` | No | The scheme supports the circuit, but the research simulator is too small |

## Compatibility

Match on field names and codes, not on `message` or `assumptions` wording. Within
a schema version, existing keys keep their names, types, and meaning; new keys
and codes may be added, so ignore ones you do not know. Removing, renaming, or
redefining a key increases `schema_version`. The SDK is pre-alpha, so version
increases remain possible.
