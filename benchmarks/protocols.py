"""Adapters giving each implementation the same three timed phases.

This is the only module that imports the research reference, so moving that code
means changing one import.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from qiskit import QuantumCircuit
from qiskit.quantum_info import DensityMatrix, Statevector, partial_trace

import openqhe
from openqhe import Ciphertext, QOTPKey
from research import liang_reference


@dataclass(frozen=True)
class Protocol:
    name: str
    title: str
    client_phase: str
    evaluate: Callable[[Ciphertext, QuantumCircuit], Any]
    # Returns every (probability, plaintext) outcome the client could obtain.
    decrypt: Callable[[Any, QOTPKey, QuantumCircuit], list[tuple[float, Statevector]]]
    # (Bell pairs, server gates) really present in an evaluation, where observable.
    observed: Callable[[Any], tuple[int, int] | None]
    # State of the evaluator's data qubits before any client step.
    encrypted_output: Callable[[Any, int], DensityMatrix]
    simulated_qubits: Callable[[int, int], int]
    over_limit: Callable[[int, int], bool]


def _clifford_decrypt(evaluated, key, circuit):
    return [(1.0, openqhe.decrypt(evaluated, openqhe.update_key(key, circuit)))]


def _liang_decrypt(evaluated, key, circuit):
    branches = liang_reference.decrypt_branches(evaluated, key)
    return [(branch.probability, branch.plaintext) for branch in branches]


def _liang_observed(evaluated):
    operations = evaluated.server_circuit.count_ops()
    return len(evaluated.gadgets), sum(c for g, c in operations.items() if g != "barrier")


def _liang_encrypted_output(evaluated, n):
    joint = evaluated.joint_state
    helpers = list(range(n, joint.num_qubits))
    return partial_trace(joint, helpers) if helpers else DensityMatrix(joint)


PROTOCOLS = (
    Protocol(
        name="qotp/clifford",
        title="QOTP Clifford scheme (installed SDK)",
        client_phase="key update and decryption",
        evaluate=openqhe.evaluate,
        decrypt=_clifford_decrypt,
        observed=lambda evaluated: None,
        encrypted_output=lambda evaluated, n: DensityMatrix(evaluated.state),
        simulated_qubits=lambda n, t: n,
        over_limit=lambda n, t: False,
    ),
    Protocol(
        name="liang/deferred-reference",
        title="Liang deferred T/T-dagger (research reference)",
        client_phase="exhaustive decryption of all 4^T measurement branches",
        evaluate=liang_reference.evaluate_deferred,
        decrypt=_liang_decrypt,
        observed=_liang_observed,
        encrypted_output=_liang_encrypted_output,
        simulated_qubits=lambda n, t: n + 2 * t,
        over_limit=lambda n, t: (
            n + 2 * t > liang_reference.MAX_SIMULATOR_QUBITS or 4**t > liang_reference.MAX_BRANCHES
        ),
    ),
)
