"""Reproduce the finite validation corpus: python -m research.validate_liang."""

import argparse
import hashlib
import json
import platform
from itertools import product
from pathlib import Path

import numpy as np
import qiskit
from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector, random_statevector

from openqhe import QOTPKey, encrypt

from .liang_reference import decrypt_branches, evaluate_deferred


def all_keys(n):
    for bits in product((0, 1), repeat=2 * n):
        yield QOTPKey(bits[:n], bits[n:])


def validation_cases():
    """Yield (family, plaintext, key, public circuit) with deterministic seeds."""
    states = [Statevector.from_label(label) for label in ("0", "1", "+", "-", "r", "l")]
    states.append(random_statevector(2, seed=107))
    for gate, state, key in product(("t", "tdg"), states, all_keys(1)):
        circuit = QuantumCircuit(1)
        getattr(circuit, gate)(0)
        yield "single_gate_all_keys", state, key, circuit

    preparation = QuantumCircuit(2)
    preparation.h(0)
    preparation.cx(0, 1)
    choi = Statevector.from_instruction(preparation)
    # Only one half is encrypted and acted on. The untouched reference tests
    # the full one-qubit channel, including relative phase and entanglement.
    for gate, target, bits in product(("t", "tdg"), (0, 1), product((0, 1), repeat=2)):
        circuit = QuantumCircuit(2)
        getattr(circuit, gate)(target)
        x, z = [0, 0], [0, 0]
        x[target], z[target] = bits
        yield "choi_with_unencrypted_reference", choi, QOTPKey(x, z), circuit

    sequences = [
        ("t", "h", "t", "h"),  # Liang Appendix D.
        ("t", "tdg"),
        ("tdg", "h", "tdg", "t"),
        ("t", "t", "h", "tdg", "h", "t"),
    ]
    for gates, key in product(sequences, all_keys(1)):
        circuit = QuantumCircuit(1, global_phase=0.37)
        for gate in gates:
            getattr(circuit, gate)(0)
        yield "repeated_t_and_tdg", random_statevector(2, seed=211), key, circuit

    circuit = QuantumCircuit(3)
    circuit.h(2)
    circuit.cx(2, 0)
    circuit.t(0)
    circuit.h(0)
    circuit.cz(0, 2)
    circuit.tdg(2)
    circuit.swap(1, 2)
    circuit.sdg(1)
    circuit.t(1)
    circuit.cx(1, 0)
    for key in all_keys(3):
        yield "nonadjacent_entangled_all_keys", random_statevector(8, seed=313), key, circuit

    for seed in range(12):
        rng = np.random.default_rng(500 + seed)
        circuit = QuantumCircuit(2, global_phase=0.19)
        for _ in range(3):
            for _ in range(5):
                gate = str(rng.choice(["h", "s", "sdg", "x", "y", "z", "cx", "cz", "swap"]))
                if gate in ("cx", "cz", "swap"):
                    qubits = list(map(int, rng.permutation(2)))
                    getattr(circuit, gate)(*qubits)
                else:
                    getattr(circuit, gate)(int(rng.integers(2)))
            getattr(circuit, str(rng.choice(["t", "tdg"])))(int(rng.integers(2)))
        key = QOTPKey(rng.integers(2, size=2), rng.integers(2, size=2))
        yield "seeded_mixed_circuits", random_statevector(4, seed=rng), key, circuit


def check_case(state, key, circuit):
    evaluation = evaluate_deferred(encrypt(state, key), circuit)
    expected = state.evolve(circuit)
    expected_density = np.outer(expected.data, expected.data.conj())
    expected_count = 4 ** len(evaluation.gadgets)
    count = 0
    probability_sum = 0.0
    worst_density_error = 0.0
    worst_probability_error = 0.0
    min_fidelity = 1.0
    for branch in decrypt_branches(evaluation, key):
        actual_density = np.outer(branch.plaintext.data, branch.plaintext.data.conj())
        error = float(np.max(np.abs(actual_density - expected_density)))
        probability_error = abs(branch.probability - 1 / expected_count)
        fidelity = float(abs(np.vdot(expected.data, branch.plaintext.data)) ** 2)
        if (
            not np.isfinite([error, probability_error, fidelity]).all()
            or error > 1e-10
            or probability_error > 1e-10
        ):
            raise AssertionError(
                f"Branch failed: density error={error}, probability={probability_error}"
            )
        count += 1
        probability_sum += branch.probability
        worst_density_error = max(worst_density_error, error)
        worst_probability_error = max(worst_probability_error, probability_error)
        min_fidelity = min(min_fidelity, fidelity)
    if count != expected_count or abs(probability_sum - 1) > 1e-10:
        raise AssertionError(
            f"Incomplete branch ensemble: {count}/{expected_count}, p={probability_sum}"
        )
    return {
        "branches": count,
        "min_fidelity": min_fidelity,
        "max_density_entry_error": worst_density_error,
        "max_branch_probability_error": worst_probability_error,
        "probability_sum_error": abs(probability_sum - 1),
    }


def build_report():
    families = {}
    for family, state, key, circuit in validation_cases():
        result = check_case(state, key, circuit)
        summary = families.setdefault(
            family,
            {
                "cases": 0,
                "branches": 0,
                "min_fidelity": 1.0,
                "max_density_entry_error": 0.0,
                "max_branch_probability_error": 0.0,
                "max_probability_sum_error": 0.0,
            },
        )
        summary["cases"] += 1
        summary["branches"] += result["branches"]
        summary["min_fidelity"] = min(summary["min_fidelity"], result["min_fidelity"])
        for metric in ("max_density_entry_error", "max_branch_probability_error"):
            summary[metric] = max(summary[metric], result[metric])
        summary["max_probability_sum_error"] = max(
            summary["max_probability_sum_error"], result["probability_sum_error"]
        )
    root = Path(__file__).resolve().parents[1]
    sources = ["research/liang_reference.py", "research/validate_liang.py"]
    sources.extend(str(p.relative_to(root)) for p in sorted((root / "src/openqhe").glob("*.py")))
    return {
        "scope": (
            "Ideal, finite, exhaustive branch validation; not a security audit or hardware test"
        ),
        "protocol_source": "https://arxiv.org/abs/1812.07107",
        "reproduce": (
            "python -m research.validate_liang --output research/results/liang-validation.json"
        ),
        "environment": {
            "python": platform.python_version(),
            "qiskit": qiskit.__version__,
            "numpy": np.__version__,
        },
        "source_sha256": {
            name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in sources
        },
        "cases": sum(f["cases"] for f in families.values()),
        "branches": sum(f["branches"] for f in families.values()),
        "families": families,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = build_report()
    text = json.dumps(report, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text)
    print(text, end="")


if __name__ == "__main__":
    main()
