"""Discover methods or run an explicitly selected protocol on a Bell circuit."""

import argparse

from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector

from openqhe import QHEContext, list_protocols


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", default="qotp")
    parser.add_argument("--method", default="clifford")
    parser.add_argument(
        "--list", action="store_true", help="List methods and implementation status"
    )
    args = parser.parse_args()
    if args.list:
        for protocol in list_protocols():
            print(f"{protocol.family.value}/{protocol.method}: {protocol.status.value}")
        return
    try:
        ctx = QHEContext(family=args.family, method=args.method)
    except ValueError as exc:
        parser.error(str(exc))
    state = Statevector.from_label("00")
    circuit = QuantumCircuit(2)
    circuit.h(0)
    circuit.cx(0, 1)
    key = ctx.keygen(2)
    evaluated = ctx.evaluate(ctx.encrypt(state, key), circuit)
    result = ctx.decrypt(evaluated, ctx.update_key(key, circuit))
    assert result.equiv(state.evolve(circuit))
    probabilities = {
        str(outcome): round(float(probability), 12)
        for outcome, probability in result.probabilities_dict().items()
    }
    print(f"{ctx.family.value}/{ctx.method}: {probabilities}")


if __name__ == "__main__":
    main()
