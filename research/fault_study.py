"""Which check notices which defect? Run ``python -m research.fault_study``.

Four checks, from the weakest to the strongest:

- ``histogram``: one key, input |0...0>, output probabilities match plain evolution.
- ``state``: every key, mask and outcome decrypts to the exact output state.
- ``ciphertext``: the encrypted output, averaged over keys, is maximally mixed.
- ``server_view``: everything an honest server holds and sees is input independent.

The last three use product inputs from {|0>, |1>, |+>, |+i>}. Those span all n-qubit
operators and the view is linear in the input. Zero differences there therefore
extend to every input, also one entangled with a system outside the protocol, for
the circuit tested, up to rounding.

``two_run_distance`` repeats the server check for two runs that share one key, which
no single-run check can notice. This is not a security proof: it covers small
fixed circuits, an ideal simulation, and a server that follows the protocol.
"""

import argparse
import json
import os
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path

import numpy as np

from research.protocol_runs import DESIGNS, FAULTS, enumerate_runs, ideal, sample_run

TOLERANCE = 1e-9
CHECKS = ("histogram", "state", "ciphertext", "server_view")
CIRCUITS = {
    "clifford_2q": (2, [("h", 0), ("cx", 0, 1), ("s", 1), ("h", 1), ("cx", 1, 0)]),
    "t": (1, [("t", 0)]),
    "t_h_t": (1, [("t", 0), ("h", 0), ("t", 0), ("h", 0)]),
    "two_qubit": (2, [("h", 0), ("cx", 0, 1), ("t", 1), ("h", 1), ("tdg", 0), ("cx", 1, 0)]),
}
_R = 2**-0.5
_LETTERS = {"0": [1, 0], "1": [0, 1], "+": [_R, _R], "r": [_R, 1j * _R]}


def product_state(label: str) -> np.ndarray:
    state = np.ones(1, complex)
    for letter in label:
        state = np.kron(state, _LETTERS[letter])
    return state


def trace_distance(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.abs(np.linalg.eigvalsh(a - b)).sum() / 2)


def view_distance(first: dict, second: dict) -> float:
    """Largest distance over steps. Message histories are distinguishable, so they add."""
    steps = defaultdict(float)
    for step, messages in first.keys() | second.keys():
        a, b = first.get((step, messages)), second.get((step, messages))
        a = np.zeros_like(b) if a is None else a
        b = np.zeros_like(a) if b is None else b
        steps[step] += trace_distance(a, b)
    return max(steps.values())


def run_checks(design: str, n: int, ops: list, fault: str | None = None) -> dict:
    """The size of the largest violation seen by each check; 0 means none."""
    errors = dict.fromkeys(CHECKS, 0.0)
    views, trajectories = [], 0
    for letters in product(_LETTERS, repeat=n):
        label = "".join(letters)
        state = product_state(label)
        target = ideal(ops, state, n)
        by_key: dict = defaultdict(lambda: np.zeros(2**n))
        total = 0.0
        ciphertext = np.zeros((2**n, 2**n), complex)
        view: dict = {}
        for run in enumerate_runs(design, ops, state, n, fault):
            trajectories += 1
            total += run.probability
            overlap = abs(np.vdot(target, run.decrypted)) ** 2
            errors["state"] = max(errors["state"], 1 - overlap)
            ciphertext += run.probability * run.encrypted
            for step, messages, rho in run.views:
                view[step, messages] = view.get((step, messages), 0) + run.probability * rho
            by_key[run.key] += run.probability * abs(run.decrypted) ** 2
        if abs(total - 1) > TOLERANCE:
            raise RuntimeError(f"trajectory probabilities add up to {total}")
        if label == "0" * n:
            counts = by_key[max(by_key)]  # one fixed key: every mask is 1 where possible
            gap = abs(counts / counts.sum() - abs(target) ** 2).sum() / 2
            errors["histogram"] = float(gap)
        mixed = np.eye(2**n) / 2**n
        errors["ciphertext"] = max(errors["ciphertext"], trace_distance(ciphertext, mixed))
        views.append(view)
    errors["server_view"] = max(view_distance(a, b) for i, a in enumerate(views) for b in views[:i])
    return {"errors": errors, "trajectories": trajectories}


def _case(case: tuple) -> dict:
    design, fault, name = case
    return run_checks(design, *CIRCUITS[name], fault)


def study() -> dict:
    """Run the healthy designs and every defect on every circuit the design supports."""
    pairs = [(design, None) for design in DESIGNS]
    pairs += [(design, fault) for fault, (designs, _) in FAULTS.items() for design in designs]
    cases = [
        (design, fault, name)
        for design, fault in pairs
        for name, (_, ops) in CIRCUITS.items()
        if design != "clifford" or not any(op[0] in ("t", "tdg") for op in ops)
    ]
    with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        results = dict(zip(cases, pool.map(_case, cases), strict=True))
    rows = []
    for design, fault in pairs:
        circuits = {c[2]: r for c, r in results.items() if c[:2] == (design, fault)}
        noticed = {c: [n for n in circuits if circuits[n]["errors"][c] > TOLERANCE] for c in CHECKS}
        found = {n for c in CHECKS[:3] for n in noticed[c]}
        hidden = [n for n in noticed["server_view"] if n not in found]
        rows.append(
            {
                "design": design,
                "fault": fault,
                "noticed_on": noticed,
                "only_server_view_on": hidden,
                "circuits": circuits,
            }
        )
    reuse = [
        {
            "design": design,
            "fresh_keys": two_run_distance(design, *TWO_RUN_CIRCUITS[design], reuse=False),
            "reused_key": two_run_distance(design, *TWO_RUN_CIRCUITS[design], reuse=True),
        }
        for design in DESIGNS
    ]
    return {"rows": rows, "key_reuse": reuse, "costs": costs(), "large": large_circuits()}


TWO_RUN_CIRCUITS = {
    d: (1, [("h", 0), ("s", 0)] if d == "clifford" else [("t", 0)]) for d in DESIGNS
}


def two_run_distance(design: str, n: int, ops: list, reuse: bool) -> float:
    """Server-view distance over two runs, for any pair of inputs, at equal steps."""
    by_input = []
    for letters in product(_LETTERS, repeat=n):
        view: dict = defaultdict(dict)  # (step, messages) -> key -> weighted matrix
        for run in enumerate_runs(design, ops, product_state("".join(letters)), n):
            for step, messages, rho in run.views:
                cell = view[step, messages]
                cell[run.key] = cell.get(run.key, 0) + run.probability * rho
        by_input.append(view)
    keys = 4**n  # healthy designs draw keys uniformly
    joint = []
    for first, second in product(by_input, repeat=2):
        both: dict = {}
        for (step, m1), cells1 in first.items():
            for (step2, m2), cells2 in second.items():
                if step != step2:
                    continue
                if reuse:
                    rho = keys * sum(np.kron(cells1[k], cells2[k]) for k in cells1 if k in cells2)
                else:
                    rho = np.kron(sum(cells1.values()), sum(cells2.values()))
                both[step, (m1, m2)] = rho
        joint.append(both)
    return max(view_distance(a, b) for i, a in enumerate(joint) for b in joint[:i])


def costs() -> list[dict]:
    """Quantum costs counted while running, not taken from formulas."""
    rng, rows = np.random.default_rng(0), []
    for name, (n, ops) in CIRCUITS.items():
        for design in DESIGNS:
            if design == "clifford" and any(op[0] in ("t", "tdg") for op in ops):
                continue
            run = sample_run(design, ops, product_state("0" * n), n, rng)
            rows.append({"circuit": name, "design": design, **run.costs})
    return rows


def random_circuit(n: int, t_count: int, rng: np.random.Generator) -> list:
    ops: list = []
    for i in range(t_count):
        for _ in range(3):
            ops.append((str(rng.choice(["h", "s", "x"])), int(rng.integers(n))))
        ops.append(("cx", *(int(q) for q in rng.permutation(n)[:2])))
        ops.append(("tdg" if i % 2 else "t", int(rng.integers(n))))
    return ops


def large_circuits(t_count: int = 30, n: int = 4, shots: int = 50) -> list[dict]:
    """Sampled correctness beyond the exhaustive range. Says nothing about privacy."""
    rng = np.random.default_rng(2026)
    ops = random_circuit(n, t_count, rng)
    state = product_state("0+r1"[:n])
    target = ideal(ops, state, n)
    rows = []
    for design in ("liang", "interactive", "epr"):
        runs = [sample_run(design, ops, state, n, rng) for _ in range(shots)]
        worst = max(abs(1 - abs(np.vdot(target, r.decrypted)) ** 2) for r in runs)
        rows.append(
            {
                "design": design,
                "qubits": n,
                "t_count": t_count,
                "shots": shots,
                "max_error": float(worst),
                "simulated_qubits": max(r.max_width for r in runs),
            }
        )
    return rows


def markdown(result: dict) -> str:
    lines = [
        "# Fault study",
        "",
        "Generated by `python -m research.fault_study`; do not edit by hand.",
        "Ideal local simulation of small circuits. Not a security proof.",
        "",
        "Each cell counts the circuits on which that check notices the defect.",
        "",
        "| Design | Defect | Histogram | State | Ciphertext | Server view "
        "| Circuits where only the server view notices |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in result["rows"]:
        defect = FAULTS[row["fault"]][1] if row["fault"] else "none"
        total = len(row["circuits"])
        marks = [f"{len(row['noticed_on'][c])}/{total}" for c in CHECKS]
        hidden = ", ".join(row["only_server_view_on"]) or "none"
        lines.append(f"| {row['design']} | {defect} | {' | '.join(marks)} | {hidden} |")
    lines += [
        "",
        "## One key used for two runs",
        "",
        "Largest distance between the server's joint views of two runs. 0 means private.",
        "Every single-run check passes in these cases.",
        "",
        "| Design | Fresh keys | Same key twice |",
        "| --- | --- | --- |",
    ]
    for r in result["key_reuse"]:
        lines.append(f"| {r['design']} | {r['fresh_keys']:.3f} | {r['reused_key']:.3f} |")
    keys = [
        "bell_pairs",
        "qubits_sent",
        "qubits_returned",
        "client_measurements",
        "server_measurements",
        "bits_to_server",
        "bits_to_client",
        "rounds",
    ]
    lines += [
        "",
        "## Quantum and message costs",
        "",
        "`epr` leaves out its classical homomorphic encryption. `qubits_sent` leaves out",
        "Bell-pair distribution. Public circuit descriptions are not counted.",
        "",
        "| Circuit | Design | " + " | ".join(k.replace("_", " ") for k in keys) + " |",
        "| --- | --- |" + " --- |" * len(keys),
    ]
    for row in result["costs"]:
        values = " | ".join(str(row.get(k, 0)) for k in keys)
        lines.append(f"| {row['circuit']} | {row['design']} | {values} |")
    lines += [
        "",
        "## Sampled correctness at higher T count",
        "",
        "| Design | Qubits | T gates | Shots | Largest error | Simulated qubits |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in result["large"]:
        lines.append(
            f"| {r['design']} | {r['qubits']} | {r['t_count']} | {r['shots']} "
            f"| {r['max_error']:.1e} | {r['simulated_qubits']} |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, help="write fault-study.json and .md here")
    args = parser.parse_args()
    result = study()
    text = markdown(result)
    print(text)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "fault-study.json").write_text(json.dumps(result, indent=2) + "\n")
        (args.output / "fault-study.md").write_text(text)


if __name__ == "__main__":
    main()
