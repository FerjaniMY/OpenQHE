# Security model

## What is implemented

This milestone is a correctness simulator for QOTP encryption and Clifford
evaluation. For an actual n-qubit quantum register, averaging over a uniformly
random, secret 2n-bit QOTP key gives the maximally mixed state:

```text
(1 / 4**n) sum_k P_k rho P_k† = I / 2**n
```

This identity holds for any input density operator on the encrypted register.
For a register entangled with a reference, encrypting the entire register
decouples it from the reference in the key-averaged state. The SDK currently
accepts pure-state inputs; mixed-state and partial-register APIs are future work.

Clifford evaluation preserves a Pauli encryption frame. A client who knows
the public computation can update that frame locally without giving the
evaluator the secret key. This supports the listed Clifford operations; it
does not establish arbitrary or fully homomorphic quantum computation.

## Assumptions and exclusions

- Each independent encryption uses a fresh, uniformly random key. The default
  generator uses Python's OS-backed `secrets` module. The API cannot enforce
  that a caller does not reuse a key.
- The client keeps plaintext preparation, initial keys, evolved keys, and
  decryption private. Circuit descriptions and qubit counts are public.
- The correctness tests assume the evaluator executes the supplied circuit.
  Encryption does not authenticate the state or prove correct execution. An
  adversarial evaluator can alter the result, and a wrong key is not detected.
- Computation privacy, side-channel resistance, noise tolerance, key erasure,
  physical quantum transport, and malicious-server verification are outside
  this implementation.

## Simulator boundary

**A classical statevector is not a secure ciphertext transport format.** An
actual encrypted quantum register and a readable array of its amplitudes give
the recipient different information and capabilities. In particular, a
classical recipient can copy and inspect the full amplitude array; the
quantum-channel privacy argument must not be transferred to that setting.

All SDK objects live in a trusted local Python process. Hiding masks from
`repr` and copying arrays reduce accidental exposure or mutation; they do not
protect against memory access, Python introspection, malicious object methods,
or unsafe serialization. Do not submit plaintext preparation circuits or
key-dependent encryption/decryption circuits to an untrusted classical service.

Statevector simulation also requires exponential memory. This milestone is
intended for small correctness experiments rather than scalable execution.

## Non-Clifford work

Conjugating a Pauli mask by T introduces a correction outside the Pauli frame.
Supporting T therefore requires an additional protocol, potentially involving
interaction, auxiliary states, measurements, or classical cryptographic
assumptions. Those choices need a cited construction and a separate security
assessment. The experimental routines in QuHE are not a validated foundation
for such a claim and are not ported here.

The separate [Liang research reference](protocols/liang-t-gates.md) now checks
the teleportation procedure with actual deferred-measurement branches. Its
quantum-capable client holds Bell halves and chooses private measurement bases
from evolving keys. Tests check input independence of the entire reduced server
register, including stored auxiliary halves, and decoupling from an untouched
external reference after averaging over keys. They do not establish security of
a distributed implementation. Its joint statevector also includes client-held
registers and must not be treated as a server message.

The installed `openqhe.liang` module implements the same procedure behind an
experimental interface. Its protocol mapping has not been independently reviewed.
Three limits apply even with ideal quantum hardware:

- **Measurement outcomes are secret.** Input privacy rests on the client sending
  nothing after the upload. A dishonest server can return its Bell half untouched;
  the outcome distribution then depends on a key bit. A test demonstrates this.
- **Reactions are messages.** Reporting success or failure to the server, or
  publishing the decrypted output, is outside the privacy argument.
- **Results are not verified.** A dishonest server can cause a wrong output
  without detection.

## Background

- Ambainis, Mosca, Tapp, and de Wolf, *Private Quantum Channels*:
  https://arxiv.org/abs/quant-ph/0003101
- Boykin and Roychowdhury, *Optimal Encryption of Quantum Bits*:
  https://doi.org/10.1103/PhysRevA.67.042317

The ensemble tests check the algebra on small systems. They do not constitute
a security audit or a proof of a future distributed implementation.
