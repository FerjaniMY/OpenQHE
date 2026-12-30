"""Fixed input circuits. Every protocol is offered every workload."""

from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np
from qiskit import QuantumCircuit

_CLIFFORD = ("h", "s", "sdg", "x", "y", "z", "cx", "cz", "swap")
_TWO_QUBIT = {"cx", "cz", "swap"}


@dataclass(frozen=True)
class Workload:
    name: str
    description: str
    circuit: QuantumCircuit

    @property
    def instructions(self) -> list[list]:
        """The exact circuit as [gate, [qubits]] rows, so results are self-describing."""
        return [
            [i.operation.name, [self.circuit.find_bit(q).index for q in i.qubits]]
            for i in self.circuit.data
        ]


def _ghz(n: int) -> QuantumCircuit:
    circuit = QuantumCircuit(n)
    circuit.h(0)
    for qubit in range(n - 1):
        circuit.cx(qubit, qubit + 1)
    return circuit


def _seeded(n: int, t_gates: int, clifford_per_block: int, seed: int) -> QuantumCircuit:
    """Clifford blocks separated by one T or T-dagger each; a final block closes the circuit."""
    rng = np.random.default_rng(seed)
    names = _CLIFFORD if n > 1 else tuple(g for g in _CLIFFORD if g not in _TWO_QUBIT)
    circuit = QuantumCircuit(n)
    for block in range(t_gates + 1):
        for _ in range(clifford_per_block):
            name = names[int(rng.integers(len(names)))]
            width = 2 if name in _TWO_QUBIT else 1
            getattr(circuit, name)(*(int(q) for q in rng.permutation(n)[:width]))
        if block < t_gates:
            getattr(circuit, ("t", "tdg")[int(rng.integers(2))])(int(rng.integers(n)))
    return circuit


def _t_ladder(t_gates: int) -> QuantumCircuit:
    circuit = QuantumCircuit(1)
    for _ in range(t_gates):
        circuit.t(0)
        circuit.h(0)
    return circuit


def workloads() -> Iterator[Workload]:
    yield Workload("bell_2q", "Bell state preparation", _ghz(2))
    yield Workload("ghz_5q", "Five-qubit GHZ preparation", _ghz(5))
    yield Workload("clifford_3q", "Seeded random Clifford, 30 gates", _seeded(3, 0, 30, 101))
    yield Workload("clifford_8q", "Seeded random Clifford, 80 gates", _seeded(8, 0, 80, 102))
    for t_gates in range(1, 6):
        yield Workload(
            f"clifford_t_2q_{t_gates}t",
            f"Seeded Clifford blocks with {t_gates} T/T-dagger",
            _seeded(2, t_gates, 5, 200 + t_gates),
        )
    yield Workload("clifford_t_4q_3t", "Wider circuit with 3 T/T-dagger", _seeded(4, 3, 8, 301))
    yield Workload("t_ladder_1q_5t", "(T, H) repeated 5 times", _t_ladder(5))
    yield Workload(
        "t_ladder_1q_6t", "(T, H) repeated 6 times; one past the decryption cap", _t_ladder(6)
    )
