"""Exact small-scale runs of encrypted-computation designs, including the server's view.

Four designs run the same Clifford+T circuits:

- ``clifford``: quantum one-time pad with key tracking; no T gates.
- ``liang``: deferred teleportation (arXiv:1812.07107), as in ``liang_reference``.
- ``interactive``: encrypted T gate with one message each way (arXiv:1309.2586).
  This is delegated computation on encrypted data, not non-interactive QHE.
- ``epr``: the QUANTUM part of Broadbent-Jeffery EPR (arXiv:1412.8766) only. The
  client replays key updates in the clear instead of using classical homomorphic
  encryption, so neither its classical cost nor its classical security is modeled.

T-dagger runs as T followed by S-dagger in ``interactive`` and ``epr``.

``enumerate_runs`` visits every key, random mask and measurement outcome.
``sample_run`` draws one trajectory, measuring early so that width stays small.
Everything is simulated in one trusted process. Faults are deliberate defects for
testing the checks; never use them for anything else.
"""

from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field

import numpy as np

_R = 2**-0.5
_GATES = {
    "x": np.array([[0, 1], [1, 0]], complex),
    "y": np.array([[0, -1j], [1j, 0]]),
    "z": np.diag([1, -1]).astype(complex),
    "h": np.array([[_R, _R], [_R, -_R]], complex),
    "s": np.diag([1, 1j]),
    "sdg": np.diag([1, -1j]),
    "t": np.diag([1, np.exp(1j * np.pi / 4)]),
    "tdg": np.diag([1, np.exp(-1j * np.pi / 4)]),
}
_CLIFFORD = {"x", "y", "z", "h", "s", "sdg", "cx"}

Op = tuple  # ("h", 0), ("cx", control, target), ("t", 1), ...

DESIGNS = ("clifford", "liang", "interactive", "epr")
FAULTS = {
    # Correctness defects
    "cx_forgets_z": (("clifford",), "CX key rule does not pass the Z mask back to the control"),
    "no_phase_fix": (("liang",), "client skips the S rotation before its Bell measurement"),
    "drops_rz": (("liang",), "client ignores the r_z measurement result"),
    # Privacy defects
    "no_pad": (DESIGNS, "the input is not encrypted at all"),
    "x_only_pad": (DESIGNS, "Z masks are always 0"),
    "shared_key": (("clifford",), "every qubit is encrypted with the same key"),
    "sends_key": (DESIGNS, "the server is given the final key and decrypts the output"),
    "visible_rotation": (
        ("liang", "epr"),
        "server applies the client's S rotation, so it is told the X mask",
    ),
    "visible_fix": (
        ("interactive",),
        "server is asked for an S gate exactly when the X mask is 1",
    ),
    "no_message_mask": (
        ("interactive",),
        "the mask y that hides the client's message is always 0",
    ),
    "reused_masks": (
        ("interactive",),
        "the masks y and d of the first T gate are used for every one",
    ),
}


class _Choices:
    """Follow a prefix of choices, then take the first possible one, recording weights."""

    def __init__(self, prefix: Sequence[int] = (), rng: np.random.Generator | None = None):
        self.prefix, self.rng = prefix, rng
        self.taken: list[int] = []
        self.open: list[bool] = []
        self.probability = 1.0

    def pick(self, p1: float) -> int:
        i = len(self.taken)
        if self.rng is not None:
            bit = int(self.rng.random() < p1)
        elif i < len(self.prefix):
            bit = self.prefix[i]
        else:
            bit = int(p1 > 1 - 1e-12)
        self.taken.append(bit)
        self.open.append(bit == 0 and p1 > 1e-12)
        self.probability *= p1 if bit else 1 - p1
        return bit

    def coin(self) -> int:
        return self.pick(0.5)


class _Wires:
    """A pure state on labeled qubits."""

    def __init__(self, vector: np.ndarray, labels: Sequence):
        self.labels = list(labels)
        self.t = np.asarray(vector, complex).reshape((2,) * len(self.labels))

    def add(self, vector, labels) -> None:
        new = np.asarray(vector, complex).reshape((2,) * len(labels))
        self.t = np.multiply.outer(self.t, new)
        self.labels += labels

    def gate(self, name: str, label) -> None:
        axis = self.labels.index(label)
        self.t = np.moveaxis(np.tensordot(_GATES[name], self.t, (1, axis)), 0, axis)

    def cx(self, control, target) -> None:
        c, t = self.labels.index(control), self.labels.index(target)
        on = [slice(None)] * self.t.ndim
        on[c] = 1
        self.t = self.t.copy()
        self.t[tuple(on)] = np.flip(self.t[tuple(on)], axis=t - (t > c))

    def rename(self, old, new) -> None:
        self.labels[self.labels.index(old)] = new

    def measure(self, label, choices: _Choices) -> int:
        axis = self.labels.index(label)
        one = np.take(self.t, 1, axis)
        p1 = float(np.clip(np.vdot(one, one).real, 0, 1))
        bit = choices.pick(p1)
        self.t = np.take(self.t, bit, axis) / np.sqrt(p1 if bit else 1 - p1)
        self.labels.pop(axis)
        return bit

    def vector(self, labels) -> np.ndarray:
        return self.t.transpose([self.labels.index(q) for q in labels]).ravel()

    def reduced(self, keep) -> np.ndarray:
        rest = [q for q in self.labels if q not in keep]
        m = self.t.transpose([self.labels.index(q) for q in [*keep, *rest]])
        m = m.reshape(2 ** len(keep), -1)
        return m @ m.conj().T


@dataclass
class Run:
    """One trajectory. ``views`` holds (step, messages, server's density matrix)."""

    probability: float
    key: tuple[int, ...]  # initial X masks, then initial Z masks
    decrypted: np.ndarray
    encrypted: np.ndarray
    views: list[tuple[str, tuple, np.ndarray]]
    costs: Counter = field(default_factory=Counter)
    max_width: int = 0


def ideal(ops: Sequence[Op], state: np.ndarray, n: int) -> np.ndarray:
    """The circuit without encryption. Qubit 0 is the leftmost tensor factor."""
    wires = _Wires(state, range(n))
    for name, *q in ops:
        wires.cx(*q) if name == "cx" else wires.gate(name, q[0])
    return wires.vector(range(n))


def _check(design: str, ops: Sequence[Op], n: int, fault: str | None) -> None:
    if design not in DESIGNS:
        raise ValueError(f"unknown design {design!r}")
    if fault is not None and (fault not in FAULTS or design not in FAULTS[fault][0]):
        raise ValueError(f"fault {fault!r} does not apply to design {design!r}")
    for name, *q in ops:
        if name not in _CLIFFORD | {"t", "tdg"}:
            raise ValueError(f"unsupported gate {name!r}")
        if len(q) != 1 + (name == "cx") or len(set(q)) != len(q) or not set(q) <= set(range(n)):
            raise ValueError(f"invalid qubits for {name!r}: {q}")
        if design == "clifford" and name in ("t", "tdg"):
            raise ValueError("the clifford design has no T gate")


def _run(design, ops, state, n, fault, choices: _Choices, watch: bool) -> Run:
    wires = _Wires(state, range(n))
    x = [0 if fault == "no_pad" else choices.coin() for _ in range(n)]
    z = [0 if fault in ("no_pad", "x_only_pad") else choices.coin() for _ in range(n)]
    if fault == "shared_key":
        x, z = [x[0]] * n, [z[0]] * n
    key = (*x, *z)
    for q in range(n):
        if x[q]:
            wires.gate("x", q)
        if z[q]:
            wires.gate("z", q)

    views: list = []
    messages: list = []  # everything classical that the server sends, receives or measures
    costs: Counter = Counter({"qubits_sent": n, "qubits_returned": n})
    waiting: list[Callable[[], None]] = []
    masks = None
    width = n

    def look(step: str) -> None:
        nonlocal width
        width = max(width, len(wires.labels))
        if watch:
            held = [q for q in wires.labels if not (isinstance(q, tuple) and q[0] == "client")]
            held.sort(key=str)
            views.append((step, tuple(messages), wires.reduced(held)))

    def client(action: Callable[[], None]) -> None:
        # The deferred order exposes the server's complete stored state. Measuring
        # early gives identical statistics and keeps the sampled simulation narrow.
        waiting.append(action) if watch else action()

    def clifford_key(name, q) -> None:
        if name == "h":
            x[q[0]], z[q[0]] = z[q[0]], x[q[0]]
        elif name in ("s", "sdg"):
            z[q[0]] ^= x[q[0]]
        elif name == "cx":
            x[q[1]] ^= x[q[0]]
            if fault != "cx_forgets_z":
                z[q[0]] ^= z[q[1]]

    def liang_measure(q, i, dagger) -> None:
        a, s, c = x[q], ("server", i), ("client", i)
        if fault == "visible_rotation":
            messages.append(("rotate", a))
            look(f"{i}: rotation request")
        if a and fault != "no_phase_fix":
            wires.gate("s", s)
        wires.cx(s, c)
        wires.gate("h", s)
        rz, rx = wires.measure(s, choices), wires.measure(c, choices)
        z[q] ^= (0 if dagger else a) ^ (0 if fault == "drops_rz" else rz)
        x[q] ^= rx
        costs["client_measurements"] += 2

    def epr_measure(q, i, c) -> None:
        a, half = x[q], ("server", i)
        if fault == "visible_rotation":
            messages.append(("rotate", a))
            look(f"{i}: rotation request")
        if a:
            wires.gate("s", half)
        wires.gate("h", half)
        k = wires.measure(half, choices)
        x[q], z[q] = a ^ c, z[q] ^ a ^ k ^ (a & c)
        costs["client_measurements"] += 1

    def interactive_t(q, i) -> None:
        nonlocal masks
        a = x[q]
        if fault == "visible_fix":
            wires.gate("t", q)
            messages.append(("fix", a))
            if a:
                wires.gate("s", q)
            z[q] ^= a
            costs["bits_to_server"] += 1
            return
        if masks is None or fault != "reused_masks":
            masks = (0 if fault == "no_message_mask" else choices.coin(), choices.coin())
        y, d = masks
        aux = ("aux", i)
        wires.add([_R, _R * (1j if y else 1) * (-1 if d else 1)], [aux])
        wires.gate("t", q)
        wires.cx(aux, q)
        look(f"{i}: before measuring")
        c = wires.measure(q, choices)
        messages.append(("outcome", c))
        messages.append(("reply", a ^ y))
        wires.rename(aux, q)
        look(f"{i}: after reply")
        if a ^ y:
            wires.gate("s", q)
        x[q], z[q] = a ^ c, z[q] ^ d ^ y ^ (a & (c ^ y ^ 1))
        costs.update(
            qubits_sent=1, server_measurements=1, bits_to_server=1, bits_to_client=1, rounds=1
        )

    look("start")
    t_count = 0
    for name, *q in ops:
        if name not in ("t", "tdg"):
            wires.cx(*q) if name == "cx" else wires.gate(name, q[0])
            client(lambda name=name, q=q: clifford_key(name, q))
            continue
        i, target, dagger = t_count, q[0], name == "tdg"
        t_count += 1
        if design == "interactive":
            for action in waiting:
                action()
            waiting.clear()
            interactive_t(target, i)
        else:
            costs["bell_pairs"] += 1
            costs["qubits_returned"] += 1
            if design == "liang":
                wires.add([_R, 0, 0, _R], [("server", i), ("client", i)])
                wires.gate(name, target)
                # SWAP(data, server half): exchange the two labels.
                wires.rename(target, "swap")
                wires.rename(("server", i), target)
                wires.rename("swap", ("server", i))
                look(f"{i}: after swap")
                client(lambda q=target, i=i, g=dagger: liang_measure(q, i, g))
                continue
            wires.add([_R, 0, 0, _R], [("aux", i), ("server", i)])
            wires.gate("t", target)
            wires.cx(("aux", i), target)
            look(f"{i}: before measuring")
            c = wires.measure(target, choices)
            messages.append(("outcome", c))
            wires.rename(("aux", i), target)
            costs.update(server_measurements=1, bits_to_client=1)
            client(lambda q=target, i=i, c=c: epr_measure(q, i, c))
        if dagger:
            wires.gate("sdg", target)
            client(lambda q=target: clifford_key("sdg", [q]))
    look("end")
    encrypted = wires.reduced(list(range(n))) if watch else np.empty(0)
    for action in waiting:
        action()
    if fault == "sends_key":
        messages.append(("key", *x, *z))
        look("key sent")
    for q in range(n):
        if z[q]:
            wires.gate("z", q)
        if x[q]:
            wires.gate("x", q)
    return Run(choices.probability, key, wires.vector(range(n)), encrypted, views, costs, width)


def enumerate_runs(
    design: str, ops: Sequence[Op], state: np.ndarray, n: int, fault: str | None = None
) -> Iterator[Run]:
    """Every trajectory with nonzero probability, with the server's view at each step."""
    _check(design, ops, n, fault)
    prefix: list[int] | None = []
    while prefix is not None:
        choices = _Choices(prefix)
        yield _run(design, ops, state, n, fault, choices, watch=True)
        last = max((i for i, more in enumerate(choices.open) if more), default=None)
        prefix = None if last is None else [*choices.taken[:last], 1]


def sample_run(
    design: str,
    ops: Sequence[Op],
    state: np.ndarray,
    n: int,
    rng: np.random.Generator,
    fault: str | None = None,
) -> Run:
    """One random trajectory, for circuits with many T gates. Records no server view.

    ``rng`` is a reproducible simulator source, not a source of cryptographic keys.
    """
    _check(design, ops, n, fault)
    return _run(design, ops, state, n, fault, _Choices(rng=rng), watch=False)
