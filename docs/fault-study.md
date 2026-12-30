# Fault study: correct output is not proof of privacy

Research code in a source checkout; not part of the installed package.

```sh
python -m research.fault_study --output research/results
```

The study runs four designs on the same small circuits, then repeats the runs with
one deliberate defect at a time. It records which of four checks notices the defect.
See the [generated results](../research/results/fault-study.md).

| Check | Question it answers |
| --- | --- |
| Histogram | With one key and one input, do output probabilities look right? |
| State | Does every key, mask and outcome decrypt to the exact output state? |
| Ciphertext | Averaged over keys, is the encrypted output maximally mixed? |
| Server view | Is everything the server holds and sees independent of the input? |

## What the study shows

Every design has defects that pass the first three checks and fail only the last:

- **No encryption, or a weak key, in the designs with T gates.** Teleportation or the
  auxiliary qubit makes the output random even when the input was never encrypted. The
  readable input stays in another qubit that the server holds. A Clifford-only circuit
  in the test set exposes this; a set made only of T-gate circuits may not.
- **A helpful message.** The server is told a key bit so that it can apply a correction,
  or is given the final key so that it can decrypt. This can happen when client and
  server steps are run as one circuit on one provider.
- **One key for two runs.** Every check on a single run passes, including the server
  view. Only a joint view of both runs shows the leak.

For the Clifford design the server holds only the data qubits. With one run and no
messages from the client, the ciphertext check already covers its whole view, because
the server's steps are reversible. There, only an extra message or a second run can
hide a defect from it.

## What the server view covers

At each step the view joins all qubits the server holds with every classical message it
has sent, received or measured, averaged over secret keys, masks and client outcomes.
Views for different inputs are compared by trace distance. Inputs are products of
`|0>`, `|1>`, `|+>` and `|+i>`. These span all operators and the view is linear, so zero
distance covers every input to that circuit, up to rounding.

## Limits

- Small fixed circuits in ideal simulation. This is evidence, not a security proof.
- The server follows the protocol. A malicious server is outside this test.
- The circuit itself is public; hiding it is a separate property.
- `epr` runs only the quantum part of Broadbent-Jeffery EPR. Its classical
  homomorphic encryption is neither run nor costed.
- `interactive` is delegated computation on encrypted data, not non-interactive QHE.
- The designs here are separate small simulations. The Liang one is compared with
  `research/liang_reference.py`, but passing says nothing about other software.
- Defects were chosen by hand. The table does not estimate how common they are.
