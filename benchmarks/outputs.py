"""The output comparison: encrypted output, decrypted output, and the circuit without QHE.

The reference is Qiskit running the same circuit on the plaintext, so it does not
use OpenQHE at all. The input is |0...0>, which makes the outputs easy to read;
the runner separately checks random inputs.
"""

import numpy as np
from qiskit.quantum_info import DensityMatrix, Statevector

from openqhe import QOTPKey, encrypt

from .protocols import Protocol
from .workloads import Workload

KEYS_AVERAGED = 32
# States are listed up to this width. Fidelities are recorded for every width.
MAX_LISTED_QUBITS = 5


def fidelity(state: Statevector | DensityMatrix, reference: Statevector) -> float:
    """Overlap with a pure reference: 1 means the same quantum state."""
    if isinstance(state, Statevector):
        return float(abs(np.vdot(reference.data, state.data)) ** 2)
    return float(np.vdot(reference.data, state.data @ reference.data).real)


def _amplitudes(data: np.ndarray, phase_of: complex) -> list[list[float]]:
    """[real, imaginary] rows in basis order, after removing a global phase."""
    data = data * np.conj(phase_of) / abs(phase_of)
    return [[float(a.real), float(a.imag)] for a in data]


def _encrypted_view(density: DensityMatrix) -> dict:
    """What the evaluator's data qubits hold. Amplitudes exist only for a pure state."""
    purity = float(density.purity().real)
    amplitudes = None
    if abs(purity - 1) < 1e-9:
        vector = np.linalg.eigh(density.data)[1][:, -1]
        amplitudes = _amplitudes(vector, vector[np.flatnonzero(np.abs(vector) > 1e-6)[0]])
    return {
        "probabilities": [float(p) for p in np.diag(density.data).real],
        "amplitudes": amplitudes,
    }


def compare_outputs(workload: Workload, protocol: Protocol, rng: np.random.Generator):
    """Return (record, outcomes, reference). The caller judges whether the outcomes match."""
    circuit = workload.circuit
    n = circuit.num_qubits
    plaintext = Statevector.from_label("0" * n)
    reference = plaintext.evolve(circuit)

    first = None
    encrypted_fidelities = []
    for _ in range(KEYS_AVERAGED):
        key = QOTPKey(rng.integers(2, size=n), rng.integers(2, size=n))
        evaluated = protocol.evaluate(encrypt(plaintext, key), circuit)
        density = protocol.encrypted_output(evaluated, n)
        encrypted_fidelities.append(fidelity(density, reference))
        if first is None:
            first = evaluated, key, density
    evaluated, key, density = first

    outcomes = protocol.decrypt(evaluated, key, circuit)
    # With several measurement outcomes, show the one furthest from the reference.
    decrypted = min((state for _, state in outcomes), key=lambda s: fidelity(s, reference))
    states = None
    if n <= MAX_LISTED_QUBITS:
        overlap = np.vdot(reference.data, decrypted.data)
        states = {
            "encrypted": _encrypted_view(density),
            "decrypted": _amplitudes(decrypted.data, overlap if abs(overlap) > 1e-9 else 1),
            "without_qhe": _amplitudes(reference.data, 1),
        }
    record = {
        "workload": workload.name,
        "protocol": protocol.name,
        "input": "0" * n,
        "encrypted_fidelity": encrypted_fidelities[0],
        "encrypted_fidelity_key_average": float(np.mean(encrypted_fidelities)),
        "encrypted_fidelity_ideal_average": 2.0**-n,
        "keys_averaged": KEYS_AVERAGED,
        "decrypted_fidelity": fidelity(decrypted, reference),
        "decrypted_outcomes": len(outcomes),
        "states": states,
    }
    return record, outcomes, reference
