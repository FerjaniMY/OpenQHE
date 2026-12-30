# API and scheme conventions

## First milestone

OpenQHE uses Qiskit circuits for public computations and Qiskit `Statevector`
objects for a local reference simulator. There is no service, hardware transport,
or network protocol in this milestone.

| API | Role | Result |
| --- | --- | --- |
| `generate_key(n)` | Client | Fresh immutable `QOTPKey` with 2n random bits |
| `encrypt(state, key)` | Client | `Ciphertext` containing the encrypted state |
| `evaluate(ciphertext, circuit)` | Evaluator | New evaluated `Ciphertext` |
| `update_key(key, circuit)` | Client | New key for the evaluated state |
| `decrypt(ciphertext, key)` | Client | Decrypted `Statevector` |

`QOTPKey(x, z)` also accepts explicit bit sequences for reproducible tests.
Both sequences must have equal, nonzero length. Key representations omit the
mask values, but attributes remain accessible to the client process.

State and circuit inputs are copied, and operations return new objects. A
`Ciphertext` holds no key or state preparation circuit. Its `.state` property
returns a copy for local inspection. None of these Python objects provides
secure memory, enforced process isolation, or safe remote serialization.

## Family and method selection

`QHEContext(family="qotp", method="clifford")` binds immutable public selection
to `keygen`, `encrypt`, `evaluate`, `update_key`, and `decrypt`. It stores no
keys or ciphertexts and delegates to the same validated functional operations.
Client and evaluator can instantiate separate contexts with the same selection.

`list_protocols(family=None)` returns immutable `ProtocolSpec` records;
`get_protocol(family, method)` resolves one record. Each exposes `family`,
`method`, `status`, `description`, and `references`. `ProtocolFamily` and
`ProtocolStatus` provide string-valued enums. The
[family review](qhe-families.md) explains the grouping and exact limitations.

The family and method are required keyword arguments to the context. Unknown
identifiers and mismatched pairs raise `ValueError`; a non-string method raises
`TypeError`. Known experimental, research-only, or unimplemented methods raise
`UnsupportedProtocolError` at construction. There is no implicit backend or
protocol fallback. The existing functional API has no selection parameter and
continues to mean QOTP/Clifford. No protocol-specific cryptographic security or
resource parameters are accepted before their implementations exist.

## Encryption and key propagation

Let the two masks be a and b, indexed by qubit number. We apply X first and Z
second on each qubit:

```text
P(a,b) = tensor_product_i (Z_i ** b_i)(X_i ** a_i)
Encrypt(|psi>, a,b) = P(a,b)|psi>
```

For a supported Clifford circuit C, conjugation maps a Pauli product to another
Pauli product. The client computes a new key (a',b') such that

```text
C P(a,b) = exp(i theta) P(a',b') C
Decrypt(Evaluate(Encrypt(|psi>, k), C), update_key(k, C))
    = exp(i theta) C|psi>
```

The global phase is physically irrelevant. Tests compare states up to global
phase, including their relative phases and entanglement.

| Gate | Update, with all right-hand sides using the previous masks |
| --- | --- |
| H(q) | a'[q] = b[q]; b'[q] = a[q] |
| S(q), S†(q) | b'[q] = b[q] XOR a[q] |
| CX(c,t) | a'[t] = a[t] XOR a[c]; b'[c] = b[c] XOR b[t] |
| CZ(c,t) | b'[c] = b[c] XOR a[t]; b'[t] = b[t] XOR a[c] |
| SWAP(i,j) | Exchange a[i],a[j] and b[i],b[j] |
| I, X, Y, Z, barrier | Unchanged |

Entries not mentioned in a rule are unchanged. CX and CZ support arbitrary
distinct qubit indices, including nonadjacent qubits and multiple registers.
Decryption applies the inverse pad, using the evolved key after evaluation.

For sequential computations C1 and C2, the evaluator calls `evaluate` twice;
the client calls `update_key` on the corresponding evolving key in the same
order. The initial key remains unchanged. It should not be reused to encrypt
another independent state.

## Validation boundary

Only the explicitly listed Qiskit gate classes are accepted. Gate names alone
are insufficient because custom instructions can reuse standard names.
Classical registers, measurements, reset, control flow, parameterized operations,
unbound circuit parameters, and unsupported gate classes are rejected.
An empty computation circuit of the correct nonzero width is a valid identity.
Finite numeric global phase is supported.

Validation checks the complete circuit before it changes any state or key.
Dimension errors and invalid masks raise `ValueError`; wrong object types raise
`TypeError`; unsupported circuits raise `UnsupportedOperationError`, a
`ValueError` subclass. A wrong key with the correct width is not detectable.

This is an API correctness boundary, not a sandbox for hostile Python code.

## Experimental Liang interface

`openqhe.liang` keeps T/T† evaluation apart from the Clifford API. See the
[specification](protocols/liang-t-gates.md) for the protocol itself.

| API | Role | Result |
| --- | --- | --- |
| `compile_circuit(circuit)` | Public | `EvaluationPlan`: T count, `resources`, and compiled key maps |
| `setup(t_count)` | Trusted setup | `(ClientSetup, ServerSetup)`, one Bell pair per T/T† gate |
| `evaluate(ciphertext, plan, server)` | Server | `EvaluatedCiphertext`; takes no key |
| `decrypt(evaluated, client, key, seed=None)` | Client | `DecryptionResult` with `plaintext` and a private `transcript` |

`key` is the original encryption key. `decrypt` samples one outcome pair per
T/T† gate from the simulated state. Each setup object works once, and a client
setup only opens the evaluation made with its matching server setup; violations
raise `SetupError`, a `ValueError` subclass. Rejected calls do not spend a setup.
These guards catch mistakes. They are not protection against hostile Python code.

## Extension boundary

A future non-Clifford scheme will need its own protocol, resources, transcript,
and security assumptions. It must not be added as an unverified T-gate key
update. Backend abstraction should follow a second validated implementation;
the current API keeps the state representation explicit.

The source-only [Liang reference](protocols/liang-t-gates.md) now exercises
deferred T/T† teleportation. `evaluate_deferred(ciphertext, circuit)` simulates
Bell setup and key-free server operations; `decrypt_branches(evaluation, key)`
performs client measurements and yields every conditional result. These live
under `research`, outside the installed package. The evaluation object is a
trusted joint simulation containing client Bell halves, not a serializable
server ciphertext. Its classical key tracking replays the public circuit, which
makes it an independent oracle for the compiled maps in `openqhe.liang`.
