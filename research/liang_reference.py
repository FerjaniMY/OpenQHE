"""Small, exhaustive reference for Liang's deferred T/T-dagger teleportation.

Source: arXiv:1812.07107, sections 3.2 and 4.3, Figure 6, Appendix C.
See docs/protocols/liang-t-gates.md for conventions and limitations.

The evaluator has no key argument. The trusted simulator nevertheless stores
the joint client/server state, including client Bell halves. This representation
MUST NOT be sent to a server. Client measurements and keys are private.

This implements the quantum procedure with classical replay of the public
circuit, not GT/VGT's compiled key functions or their compactness claims.
"""

from collections.abc import Iterator
from dataclasses import dataclass, field
from itertools import product

import numpy as np
from qiskit import QuantumCircuit
from qiskit.circuit.library import TdgGate, TGate
from qiskit.quantum_info import Statevector

from openqhe import Ciphertext, QOTPKey, decrypt, update_key
from openqhe.circuits import validated_circuit

MAX_SIMULATOR_QUBITS = 14
MAX_BRANCHES = 1024
_T_GATES = {TGate, TdgGate}


@dataclass(frozen=True)
class Gadget:
    """Public location and type of a teleportation step, in circuit order."""

    target: int
    dagger: bool
    server_half: int
    client_half: int


@dataclass(frozen=True, repr=False)
class DeferredEvaluation:
    """Trusted joint simulation after all server gates, before client measurements."""

    _state: Statevector = field(repr=False)
    _server_circuit: QuantumCircuit = field(repr=False)
    _clifford_chunks: tuple[QuantumCircuit, ...] = field(repr=False)
    gadgets: tuple[Gadget, ...]
    num_data_qubits: int

    @property
    def joint_state(self) -> Statevector:
        return self._state.copy()

    @property
    def server_circuit(self) -> QuantumCircuit:
        return self._server_circuit.copy()

    def __repr__(self) -> str:
        return (
            f"DeferredEvaluation(num_data_qubits={self.num_data_qubits}, "
            f"t_count={len(self.gadgets)}, trusted_joint_simulation=True)"
        )


@dataclass(frozen=True)
class DecodedBranch:
    """A conditional client result. Outcome tuples are (r_x, r_z), never bitstrings."""

    probability: float
    outcomes: tuple[tuple[int, int], ...] = field(repr=False)
    output_key: QOTPKey = field(repr=False)
    plaintext: Statevector = field(repr=False)


def _split_circuit(
    circuit: QuantumCircuit, num_qubits: int
) -> tuple[QuantumCircuit, tuple[QuantumCircuit, ...], tuple[tuple[int, bool], ...]]:
    if not isinstance(circuit, QuantumCircuit):
        raise TypeError("circuit must be a qiskit.QuantumCircuit")
    circuit = circuit.copy()
    # Validate the complete Clifford remainder using the production boundary.
    # Only the two concrete, unparameterized T classes extend that vocabulary.
    remainder = circuit.copy_empty_like()
    positions = []
    chunks = [QuantumCircuit(num_qubits)]
    for instruction in circuit.data:
        operation = instruction.operation
        gate = getattr(operation, "base_class", type(operation))
        qubits = [circuit.find_bit(bit).index for bit in instruction.qubits]
        if gate in _T_GATES and not operation.params:
            positions.append((qubits[0], gate is TdgGate))
            chunks.append(QuantumCircuit(num_qubits))
        else:
            remainder.append(instruction)
    validated_circuit(remainder, num_qubits)
    # Now all indices and operations are valid; form the classical replay chunks.
    chunk_index = 0
    for instruction in circuit.data:
        if instruction.operation.base_class in _T_GATES:
            chunk_index += 1
        else:
            qubits = [circuit.find_bit(bit).index for bit in instruction.qubits]
            chunks[chunk_index].append(instruction.operation, qubits)
    return circuit, tuple(chunks), tuple(positions)


def evaluate_deferred(ciphertext: Ciphertext, circuit: QuantumCircuit) -> DeferredEvaluation:
    """Simulate trusted Bell setup and key-free server evaluation, with no sampling.

    Each T/T-dagger is followed by SWAP(data, server Bell half). The client
    halves are never operands of the server circuit. All measurements are
    deferred. The width cap prevents accidental exponential allocations.
    """
    if not isinstance(ciphertext, Ciphertext):
        raise TypeError("ciphertext must be an openqhe.Ciphertext")
    n = ciphertext.num_qubits
    circuit, chunks, positions = _split_circuit(circuit, n)
    width = n + 2 * len(positions)
    if width > MAX_SIMULATOR_QUBITS:
        raise ValueError(f"reference simulation is limited to {MAX_SIMULATOR_QUBITS} total qubits")
    setup = QuantumCircuit(width)
    gadgets = []
    for i, (target, dagger) in enumerate(positions):
        server_half, client_half = n + 2 * i, n + 2 * i + 1
        setup.h(server_half)
        setup.cx(server_half, client_half)
        gadgets.append(Gadget(target, dagger, server_half, client_half))
    server = QuantumCircuit(width, global_phase=circuit.global_phase)
    gadget_index = 0
    for instruction in circuit.data:
        qubits = [circuit.find_bit(bit).index for bit in instruction.qubits]
        server.append(instruction.operation, qubits)
        if instruction.operation.base_class in _T_GATES:
            server.swap(qubits[0], gadgets[gadget_index].server_half)
            gadget_index += 1
    # Qiskit tensor order: original data occupy the low-order qubits.
    state = ciphertext.state
    if positions:
        state = Statevector.from_label("0" * (2 * len(positions))).tensor(state)
    state = state.evolve(setup).evolve(server)
    return DeferredEvaluation(state, server, chunks, tuple(gadgets), n)


def _measure_pair(
    state: Statevector, n: int, x_mask: int
) -> Iterator[tuple[int, int, float, Statevector]]:
    # Earlier measured pairs have been removed. The next (s,c) is always (n,n+1).
    rotation = QuantumCircuit(state.num_qubits)
    if x_mask:
        rotation.s(n)
    rotation.cx(n, n + 1)
    rotation.h(n)
    rotated = state.evolve(rotation)
    indices = np.arange(len(rotated.data))
    for rx, rz in product((0, 1), repeat=2):
        # Figure 6: the H/control wire gives r_z; the target wire gives r_x.
        keep = (((indices >> n) & 1) == rz) & (((indices >> (n + 1)) & 1) == rx)
        amplitudes = rotated.data[keep]
        probability = float(np.vdot(amplitudes, amplitudes).real)
        if probability > 0:
            # Projection removes the measured wires while retaining the actual
            # conditional state, including entanglement with all later pairs.
            yield rx, rz, probability, Statevector(amplitudes / np.sqrt(probability))


def decrypt_branches(evaluation: DeferredEvaluation, key: QOTPKey) -> Iterator[DecodedBranch]:
    """Client: enumerate and decrypt every nonzero deferred-measurement branch.

    This is exhaustive validation, not a physical postselection procedure. The
    4**M branch count is a cost of this validator, not the quantum protocol.
    """
    if not isinstance(evaluation, DeferredEvaluation):
        raise TypeError("evaluation must be a DeferredEvaluation")
    if not isinstance(key, QOTPKey):
        raise TypeError("key must be an openqhe.QOTPKey")
    if key.num_qubits != evaluation.num_data_qubits:
        raise ValueError(f"key must have exactly {evaluation.num_data_qubits} qubits")
    if 4 ** len(evaluation.gadgets) > MAX_BRANCHES:
        raise ValueError(f"exhaustive decryption is limited to {MAX_BRANCHES} branches")

    def visit(state, current_key, index, probability, outcomes):
        current_key = update_key(current_key, evaluation._clifford_chunks[index])
        if index == len(evaluation.gadgets):
            yield DecodedBranch(
                probability, outcomes, current_key, decrypt(Ciphertext(state), current_key)
            )
            return
        gadget = evaluation.gadgets[index]
        x_before = current_key.x[gadget.target]
        for rx, rz, conditional_probability, collapsed in _measure_pair(
            state, evaluation.num_data_qubits, x_before
        ):
            x, z = list(current_key.x), list(current_key.z)
            x[gadget.target] ^= rx
            z[gadget.target] ^= rz ^ (0 if gadget.dagger else x_before)
            yield from visit(
                collapsed,
                QOTPKey(x, z),
                index + 1,
                probability * conditional_probability,
                (*outcomes, (rx, rz)),
            )

    return visit(evaluation.joint_state, key, 0, 1.0, ())
