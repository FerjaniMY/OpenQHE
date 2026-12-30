"""Run every workload through every protocol and separate exact from measured results."""

import gc
import hashlib
import os
import platform
import statistics
import sys
import tracemalloc
from pathlib import Path
from time import perf_counter_ns

import numpy as np
import qiskit
from qiskit.quantum_info import random_statevector

from openqhe import QOTPKey, UnsupportedOperationError, encrypt

from .protocols import PROTOCOLS, Protocol
from .resources import PROVENANCE, circuit_counts, protocol_costs
from .workloads import Workload, workloads

SCHEMA_VERSION = 1
TOLERANCE = 1e-10
PHASES = ("encrypt", "evaluate", "client")


class ResourceMismatchError(AssertionError):
    """A formula disagrees with the circuit the implementation really built."""


def _inputs(workload: Workload, samples: int, seed: int) -> list:
    """Seeded (state, key) pairs, identical for every protocol. Test keys, not secrets."""
    n = workload.circuit.num_qubits
    name_seed = int.from_bytes(hashlib.sha256(workload.name.encode()).digest()[:4], "big")
    rng = np.random.default_rng([seed, name_seed])
    return [
        (
            random_statevector(2**n, seed=rng),
            QOTPKey(rng.integers(2, size=n), rng.integers(2, size=n)),
        )
        for _ in range(samples)
    ]


def _run_once(protocol: Protocol, circuit, state, key):
    start = perf_counter_ns()
    ciphertext = encrypt(state, key)
    encrypted = perf_counter_ns()
    evaluated = protocol.evaluate(ciphertext, circuit)
    finished = perf_counter_ns()
    outcomes = protocol.decrypt(evaluated, key, circuit)
    end = perf_counter_ns()
    return evaluated, outcomes, (encrypted - start, finished - encrypted, end - finished)


def _errors(outcomes, expected) -> dict:
    """Compare every outcome with independent plaintext evolution, up to global phase."""
    target = np.outer(expected.data, expected.data.conj())
    worst, fidelity = 0.0, 1.0
    for _, plaintext in outcomes:
        actual = np.outer(plaintext.data, plaintext.data.conj())
        worst = max(worst, float(np.max(np.abs(actual - target))))
        fidelity = min(fidelity, float(abs(np.vdot(expected.data, plaintext.data)) ** 2))
    return {
        "min_fidelity": fidelity,
        "max_density_entry_error": worst,
        "probability_sum_error": abs(sum(p for p, _ in outcomes) - 1),
    }


def _summary_ms(nanoseconds: list[int]) -> dict:
    values = [ns / 1e6 for ns in nanoseconds]
    return {
        "median": statistics.median(values),
        "min": min(values),
        "max": max(values),
    }


def run_case(
    workload: Workload, protocol: Protocol, samples: int, repeats: int, seed: int
) -> tuple[dict, dict | None]:
    """Return (exact, measured). ``measured`` is None when the protocol did not run."""
    circuit = workload.circuit
    counts = circuit_counts(circuit)
    n, t = counts["qubits"], counts["t_count"]
    exact = {"workload": workload.name, "protocol": protocol.name}
    inputs = _inputs(workload, samples, seed)

    try:
        # Warm-up run, also the one that establishes support. Not timed.
        evaluated, outcomes, _ = _run_once(protocol, circuit, *inputs[0])
    except UnsupportedOperationError as error:
        return {**exact, "status": "unsupported", "reason": str(error), "costs": None}, None
    except ValueError as error:
        if not protocol.over_limit(n, t):
            raise
        costs = protocol_costs(counts)
        return {**exact, "status": "simulator_limit", "reason": str(error), "costs": costs}, None

    costs = protocol_costs(counts)
    observed = protocol.observed(evaluated)
    if observed not in (None, (costs["bell_pairs"], costs["server_gates"])):
        raise ResourceMismatchError(f"{workload.name}/{protocol.name}: observed {observed}")
    expected_outcomes = len(outcomes)
    del evaluated, outcomes

    errors, times = [], {phase: [] for phase in PHASES}
    complete = expected_outcomes == 4**t
    for state, key in inputs:
        expected = state.evolve(circuit)
        for _ in range(repeats):
            gc.collect()
            _, outcomes, elapsed = _run_once(protocol, circuit, state, key)
            for phase, value in zip(PHASES, elapsed, strict=True):
                times[phase].append(value)
        complete &= len(outcomes) == expected_outcomes
        errors.append(_errors(outcomes, expected))
        del outcomes

    # Tracing slows execution, so memory comes from a separate untimed run.
    gc.collect()
    tracemalloc.start()
    try:
        _run_once(protocol, circuit, *inputs[0])
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()

    correctness = {
        "min_fidelity": min(e["min_fidelity"] for e in errors),
        "max_density_entry_error": max(e["max_density_entry_error"] for e in errors),
        "max_probability_sum_error": max(e["probability_sum_error"] for e in errors),
    }
    correct = (
        complete
        and correctness["max_density_entry_error"] <= TOLERANCE
        and correctness["max_probability_sum_error"] <= TOLERANCE
    )
    exact.update(
        status="passed" if correct else "failed",
        reason=None,
        costs=costs,
        samples=samples,
        outcomes_checked=samples * expected_outcomes,
        simulated_qubits=protocol.simulated_qubits(n, t),
    )
    measured = {
        "workload": workload.name,
        "protocol": protocol.name,
        "correctness": correctness,
        "runtime_ms": {phase: _summary_ms(times[phase]) for phase in PHASES},
        "timed_runs": samples * repeats,
        "python_peak_memory_bytes": peak,
    }
    return exact, measured


def _source_hashes() -> dict:
    root = Path(__file__).resolve().parents[1]
    paths = [*(root / "benchmarks").glob("*.py"), *(root / "src/openqhe").glob("*.py")]
    paths.append(root / "research/liang_reference.py")
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(paths)
    }


def run(samples: int = 5, repeats: int = 5, seed: int = 2026, only: set[str] | None = None) -> dict:
    """Run the corpus. ``exact`` is the same on every machine; ``measured`` is not."""
    selected = [w for w in workloads() if only is None or w.name in only]
    exact_cases, measured_cases = [], []
    for workload in selected:
        for protocol in PROTOCOLS:
            exact, measured = run_case(workload, protocol, samples, repeats, seed)
            exact_cases.append(exact)
            if measured is not None:
                measured_cases.append(measured)
    return {
        "schema_version": SCHEMA_VERSION,
        "execution": "Local, ideal, noise-free statevector simulation. No quantum hardware.",
        "exact": {
            "settings": {"samples": samples, "seed": seed, "tolerance": TOLERANCE},
            "protocols": {
                p.name: {"title": p.title, "client_phase": p.client_phase} for p in PROTOCOLS
            },
            "workloads": [
                {
                    "name": w.name,
                    "description": w.description,
                    "counts": circuit_counts(w.circuit),
                    "instructions": w.instructions,
                }
                for w in selected
            ],
            "cases": exact_cases,
            "provenance": PROVENANCE,
        },
        "measured": {
            "repeats": repeats,
            "environment": {
                "python": platform.python_version(),
                "qiskit": qiskit.__version__,
                "numpy": np.__version__,
                "system": platform.system(),
                "machine": platform.machine(),
                "cpu_count": os.cpu_count(),
                "byteorder": sys.byteorder,
            },
            "source_sha256": _source_hashes(),
            "notes": {
                "runtime_ms": "Wall time of the simulator, not of a quantum protocol.",
                "python_peak_memory_bytes": (
                    "Peak seen by tracemalloc (Python and NumPy) in one separate run. "
                    "Memory Qiskit allocates in native code is not included."
                ),
                "correctness": (
                    "Worst value over all samples and measurement outcomes. Outcomes are "
                    "enumerated, not sampled, so there is no shot noise; the inputs are a "
                    "finite seeded sample and not a proof."
                ),
            },
            "cases": measured_cases,
        },
    }
