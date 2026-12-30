"""Experimental T and T-dagger evaluation by Liang's deferred teleportation.

Source: arXiv:1812.07107v1, sections 3.2 and 4, Figure 6, and Appendix C.
See docs/protocols/liang-t-gates.md for conventions, evidence, and limits.
The protocol mapping has not been independently reviewed.

The final key depends on private client measurements, so this protocol does not
fit ``update_key(key, circuit)``. Its steps are ``compile_circuit``, ``setup``,
``evaluate`` (server, no key), and ``decrypt`` (client).

This is a trusted local simulation. An evaluated ciphertext internally holds the
joint client/server state and MUST NOT be sent to a server. Input privacy, even
for ideal quantum hardware, requires that the client's measurement outcomes
never reach the server.
"""

import secrets
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
from qiskit import QuantumCircuit
from qiskit.circuit.library import TdgGate, TGate
from qiskit.quantum_info import Statevector

from .circuits import validated_circuit
from .core import Ciphertext, _check_ciphertext, _check_key, update_key
from .core import decrypt as _qotp_decrypt
from .errors import SetupError
from .keys import QOTPKey

__all__ = [
    "MAX_SIMULATOR_QUBITS",
    "ClientSetup",
    "DecryptionResult",
    "EvaluatedCiphertext",
    "EvaluationPlan",
    "ResourceCounts",
    "ServerSetup",
    "Transcript",
    "compile_circuit",
    "decrypt",
    "evaluate",
    "setup",
]

MAX_SIMULATOR_QUBITS = 14
_T_GATES = (TGate, TdgGate)


# A key (x, z) on n qubits is packed into 2n bits: x[q] is bit q, z[q] is bit n+q.
# Every key update is linear over GF(2), so row i is the mask of input bits whose
# XOR gives output bit i.
_Rows = tuple[int, ...]


def _pack(key: QOTPKey) -> int:
    return sum(bit << i for i, bit in enumerate((*key.x, *key.z)))


def _unpack(bits: int, n: int) -> QOTPKey:
    values = [(bits >> i) & 1 for i in range(2 * n)]
    return QOTPKey(values[:n], values[n:])


def _apply(rows: _Rows, bits: int) -> int:
    return sum(((row & bits).bit_count() & 1) << i for i, row in enumerate(rows))


def _clifford_rows(circuit: QuantumCircuit) -> _Rows:
    """Read a Clifford circuit's key map off its action on each single key bit."""
    n = circuit.num_qubits
    columns = [_pack(update_key(_unpack(1 << i, n), circuit)) for i in range(2 * n)]
    return tuple(
        sum(((column >> i) & 1) << j for j, column in enumerate(columns)) for i in range(2 * n)
    )


@dataclass(frozen=True, slots=True)
class _KeyMap:
    """Public client instructions for one T/T-dagger gate (g_i and f_i in VGT).

    ``basis`` selects the key bits whose XOR chooses the measurement basis.
    ``rows`` gives the next key, before adding this gate's (r_x, r_z) to the
    masks of ``target``.
    """

    target: int
    basis: int
    rows: _Rows


@dataclass(frozen=True, slots=True)
class ResourceCounts:
    """Logical protocol counts, before hardware decomposition or error correction.

    ``simulator_qubits`` is a cost of this local simulation, not of the protocol.
    ``key_map_bits`` is the size of the public classical maps the client applies.
    """

    bell_pairs: int
    server_qubits: int
    client_qubits: int
    returned_qubits: int
    key_map_bits: int
    simulator_qubits: int


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class EvaluationPlan:
    """Immutable public plan for one circuit. Contains no secrets."""

    num_qubits: int
    t_count: int
    _circuit: QuantumCircuit = field(repr=False)
    _key_maps: tuple[_KeyMap, ...] = field(repr=False)
    _final_rows: _Rows = field(repr=False)

    @property
    def circuit(self) -> QuantumCircuit:
        """Return a copy of the public computation."""
        return self._circuit.copy()

    @property
    def resources(self) -> ResourceCounts:
        n, m = self.num_qubits, self.t_count
        return ResourceCounts(
            bell_pairs=m,
            server_qubits=n + m,
            client_qubits=m,
            returned_qubits=n + m,
            key_map_bits=m * (2 * n) * (2 * n + 1) + (2 * n) ** 2,
            simulator_qubits=n + 2 * m,
        )

    def __repr__(self) -> str:
        return f"EvaluationPlan(num_qubits={self.num_qubits}, t_count={self.t_count})"


class _Setup:
    """One party's Bell halves. Single use: measured or swapped halves are spent."""

    __slots__ = ("_session", "_t_count", "_used")

    def __init__(self, session: str, t_count: int) -> None:
        self._session = session
        self._t_count = t_count
        self._used = False

    @property
    def t_count(self) -> int:
        return self._t_count

    @property
    def used(self) -> bool:
        return self._used

    def __repr__(self) -> str:
        return f"{type(self).__name__}(t_count={self._t_count}, used={self._used})"


class ClientSetup(_Setup):
    """The client's Bell halves, kept until decryption. Create with ``setup``."""

    __slots__ = ()


class ServerSetup(_Setup):
    """The server's Bell halves, consumed by evaluation. Create with ``setup``."""

    __slots__ = ()


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class EvaluatedCiphertext:
    """Output of ``evaluate``: encrypted data, returned Bell halves, and key maps.

    In this simulator it also holds the client's halves, because the joint state
    is entangled. It is a trusted local object, not a server message.
    """

    num_qubits: int
    t_count: int
    _session: str = field(repr=False)
    _state: Statevector = field(repr=False)
    _key_maps: tuple[_KeyMap, ...] = field(repr=False)
    _final_rows: _Rows = field(repr=False)

    def __repr__(self) -> str:
        return (
            f"EvaluatedCiphertext(num_qubits={self.num_qubits}, t_count={self.t_count}, "
            "trusted_joint_simulation=True)"
        )


@dataclass(frozen=True, slots=True, repr=False)
class Transcript:
    """Private client record. Revealing it to the server can expose key bits.

    ``outcomes`` holds one ``(r_x, r_z)`` pair per T/T-dagger gate, in circuit order.
    """

    outcomes: tuple[tuple[int, int], ...]
    output_key: QOTPKey

    def __repr__(self) -> str:
        return f"Transcript(t_count={len(self.outcomes)}, outcomes=<redacted>)"


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class DecryptionResult:
    """The decrypted state and the client's private transcript."""

    plaintext: Statevector
    transcript: Transcript

    def __repr__(self) -> str:
        return f"DecryptionResult(plaintext=<redacted>, transcript={self.transcript!r})"


def _is_t(instruction) -> bool:
    return getattr(instruction.operation, "base_class", None) in _T_GATES


def compile_circuit(circuit: QuantumCircuit) -> EvaluationPlan:
    """Public: validate a Clifford+T circuit and compile its client key maps."""
    if not isinstance(circuit, QuantumCircuit):
        raise TypeError("circuit must be a qiskit.QuantumCircuit")
    n = circuit.num_qubits
    if not n:
        raise ValueError("circuit must contain at least one qubit")
    circuit = validated_circuit(circuit, n, allow_t=True)
    key_maps = []
    chunk = QuantumCircuit(n)
    for instruction in circuit.data:
        qubits = [circuit.find_bit(bit).index for bit in instruction.qubits]
        if not _is_t(instruction):
            chunk.append(instruction.operation, qubits)
            continue
        target = qubits[0]
        rows = list(_clifford_rows(chunk))
        basis = rows[target]
        # Appendix C: T also adds the previous X mask to Z; T-dagger does not.
        if instruction.operation.base_class is TGate:
            rows[n + target] ^= basis
        key_maps.append(_KeyMap(target, basis, tuple(rows)))
        chunk = QuantumCircuit(n)
    return EvaluationPlan(n, len(key_maps), circuit, tuple(key_maps), _clifford_rows(chunk))


def setup(t_count: int) -> tuple[ClientSetup, ServerSetup]:
    """Trusted setup: share one fresh Bell pair per T/T-dagger gate."""
    if isinstance(t_count, bool) or not isinstance(t_count, int) or t_count < 0:
        raise ValueError("t_count must be a nonnegative integer")
    session = secrets.token_hex(16)
    return ClientSetup(session, t_count), ServerSetup(session, t_count)


def evaluate(
    ciphertext: Ciphertext, plan: EvaluationPlan, server: ServerSetup
) -> EvaluatedCiphertext:
    """Server: run the planned circuit without a key, consuming its Bell halves.

    Each T/T-dagger is followed by a swap of the data qubit with a fresh server
    Bell half. The swapped-out qubit is returned to the client untouched.
    """
    _check_ciphertext(ciphertext)
    if not isinstance(plan, EvaluationPlan):
        raise TypeError("plan must be an openqhe.liang.EvaluationPlan")
    if not isinstance(server, ServerSetup):
        raise TypeError("server must be an openqhe.liang.ServerSetup")
    n, m = plan.num_qubits, plan.t_count
    if ciphertext.num_qubits != n:
        raise ValueError(f"ciphertext must have exactly {n} qubits")
    if server.t_count != m:
        raise SetupError(f"setup has {server.t_count} Bell pairs, but the plan needs {m}")
    width = plan.resources.simulator_qubits
    if width > MAX_SIMULATOR_QUBITS:
        raise ValueError(
            f"simulation needs {width} qubits; the limit is {MAX_SIMULATOR_QUBITS} "
            "(data qubits plus two per T gate)"
        )
    if server.used:
        raise SetupError("this ServerSetup has already been used; run setup again")
    server._used = True

    # Wires: data 0..n-1, then (server half, client half) for each gate in order.
    joint = QuantumCircuit(width)
    for i in range(m):
        joint.h(n + 2 * i)
        joint.cx(n + 2 * i, n + 2 * i + 1)
    gadget = 0
    for instruction in plan._circuit.data:
        qubits = [plan._circuit.find_bit(bit).index for bit in instruction.qubits]
        joint.append(instruction.operation, qubits)
        if _is_t(instruction):
            joint.swap(qubits[0], n + 2 * gadget)
            gadget += 1
    state = ciphertext.state
    if m:
        state = Statevector.from_label("0" * (2 * m)).tensor(state)
    return EvaluatedCiphertext(
        n, m, server._session, state.evolve(joint), plan._key_maps, plan._final_rows
    )


def _bell_branches(amplitudes: np.ndarray, n: int, basis: int) -> np.ndarray:
    """Apply S^basis, CX, H to the next pair; index the result [later, r_x, r_z, data]."""
    # Little-endian order puts the client half above the server half above the data.
    pair = amplitudes.reshape(-1, 2, 2, 2**n)
    zero, one = pair[:, :, 0], pair[:, ::-1, 1]  # CX flips the client half when s=1.
    if basis:
        one = 1j * one
    return np.stack([zero + one, zero - one], axis=2) / np.sqrt(2)


def _decrypt(
    evaluated: EvaluatedCiphertext,
    key: QOTPKey,
    choose: Callable[[np.ndarray], tuple[int, int]],
) -> tuple[DecryptionResult, float]:
    """Follow one trajectory. ``choose`` maps the 2x2 probabilities to (r_x, r_z).

    Every outcome collapses the actual joint state before the next basis is
    computed. Tests inject outcomes here; the public API always samples.
    """
    n = evaluated.num_qubits
    bits = _pack(key)
    amplitudes = evaluated._state.data
    outcomes = []
    probability = 1.0
    for key_map in evaluated._key_maps:
        basis = (key_map.basis & bits).bit_count() & 1
        branches = _bell_branches(amplitudes, n, basis)
        probabilities = np.sum(np.abs(branches) ** 2, axis=(0, 3))
        rx, rz = choose(probabilities)
        chance = float(probabilities[rx, rz])
        amplitudes = branches[:, rx, rz].reshape(-1) / np.sqrt(chance)
        probability *= chance
        bits = _apply(key_map.rows, bits)
        bits ^= (rx << key_map.target) | (rz << (n + key_map.target))
        outcomes.append((rx, rz))
    output_key = _unpack(_apply(evaluated._final_rows, bits), n)
    plaintext = _qotp_decrypt(Ciphertext(Statevector(amplitudes)), output_key)
    return DecryptionResult(plaintext, Transcript(tuple(outcomes), output_key)), probability


def decrypt(
    evaluated: EvaluatedCiphertext,
    client: ClientSetup,
    key: QOTPKey,
    *,
    seed: int | np.random.Generator | None = None,
) -> DecryptionResult:
    """Client: measure the returned pairs in order, update the key, and decrypt.

    ``key`` is the original encryption key. Outcomes are sampled from the
    simulated state; ``seed`` only makes examples repeatable. A wrong key or a
    dishonest server is not detected. Keep the returned transcript private.
    """
    if not isinstance(evaluated, EvaluatedCiphertext):
        raise TypeError("evaluated must be an openqhe.liang.EvaluatedCiphertext")
    if not isinstance(client, ClientSetup):
        raise TypeError("client must be an openqhe.liang.ClientSetup")
    _check_key(key, evaluated.num_qubits)
    if client._session != evaluated._session:
        raise SetupError("client setup and evaluated ciphertext come from different setups")
    if client.used:
        raise SetupError("this ClientSetup has already been measured; run the protocol again")
    rng = np.random.default_rng(seed)
    client._used = True

    def sample(probabilities: np.ndarray) -> tuple[int, int]:
        weights = probabilities.reshape(-1)
        return divmod(int(rng.choice(4, p=weights / weights.sum())), 2)

    return _decrypt(evaluated, key, sample)[0]
