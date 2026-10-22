"""Reference statevector implementation with separate client and evaluator APIs."""

from dataclasses import dataclass, field

from qiskit import QuantumCircuit
from qiskit.circuit.library import CXGate, CZGate, HGate, SdgGate, SGate, SwapGate
from qiskit.quantum_info import Statevector

from .circuits import validated_circuit
from .keys import QOTPKey


def _checked_state(state: Statevector) -> Statevector:
    if not isinstance(state, Statevector):
        raise TypeError("state must be a qiskit.quantum_info.Statevector")
    if not state.num_qubits or any(dim != 2 for dim in state.dims()):
        raise ValueError("state must contain at least one qubit, with only qubit subsystems")
    if not state.is_valid():
        raise ValueError("state must be finite and normalized")
    return state.copy()


@dataclass(frozen=True, slots=True, repr=False)
class Ciphertext:
    """A simulated encrypted quantum state; contains no key or preparation circuit.

    This in-memory statevector is a research representation, not a format for
    securely transmitting quantum data to a classical server. The public state
    accessor returns a copy so callers cannot accidentally mutate the input.
    """

    _state: Statevector = field(repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "_state", _checked_state(self._state))

    @property
    def num_qubits(self) -> int:
        return self._state.num_qubits

    @property
    def state(self) -> Statevector:
        """Return a copy of the encrypted statevector for local inspection."""
        return self._state.copy()

    def __repr__(self) -> str:
        return f"Ciphertext(num_qubits={self.num_qubits})"


def _check_key(key: QOTPKey, num_qubits: int) -> None:
    if not isinstance(key, QOTPKey):
        raise TypeError("key must be an openqhe.QOTPKey")
    if key.num_qubits != num_qubits:
        raise ValueError(f"key must have exactly {num_qubits} qubits")


def _check_ciphertext(ciphertext: Ciphertext) -> None:
    if not isinstance(ciphertext, Ciphertext):
        raise TypeError("ciphertext must be an openqhe.Ciphertext")


def _pad(key: QOTPKey) -> QuantumCircuit:
    circuit = QuantumCircuit(key.num_qubits)
    for qubit, (x, z) in enumerate(zip(key.x, key.z, strict=True)):
        if x:
            circuit.x(qubit)
        if z:
            circuit.z(qubit)
    return circuit


def encrypt(plaintext: Statevector, key: QOTPKey) -> Ciphertext:
    """Client: apply a QOTP, with X followed by Z on each qubit.

    The input is copied. Keep the key and plaintext on the client side.
    """
    plaintext = _checked_state(plaintext)
    _check_key(key, plaintext.num_qubits)
    return Ciphertext(plaintext.evolve(_pad(key)))


def evaluate(ciphertext: Ciphertext, circuit: QuantumCircuit) -> Ciphertext:
    """Evaluator: apply a supported Clifford circuit without access to the key.

    No key is accepted or returned. The client separately calls update_key with
    the same public circuit. The computation itself is not hidden.
    """
    _check_ciphertext(ciphertext)
    circuit = validated_circuit(circuit, ciphertext.num_qubits)
    return Ciphertext(ciphertext.state.evolve(circuit))


def update_key(key: QOTPKey, circuit: QuantumCircuit) -> QOTPKey:
    """Client: propagate Pauli masks through a supported Clifford circuit.

    Return a new key; leave the original key and circuit unchanged. Global
    phases are irrelevant to the represented quantum state.
    """
    if not isinstance(key, QOTPKey):
        raise TypeError("key must be an openqhe.QOTPKey")
    circuit = validated_circuit(circuit, key.num_qubits)
    x, z = list(key.x), list(key.z)
    for instruction in circuit.data:
        gate = instruction.operation.base_class
        qubits = [circuit.find_bit(bit).index for bit in instruction.qubits]
        if gate is HGate:
            q = qubits[0]
            x[q], z[q] = z[q], x[q]
        elif gate in (SGate, SdgGate):
            q = qubits[0]
            z[q] ^= x[q]
        elif gate is CXGate:
            control, target = qubits
            x[target] ^= x[control]
            z[control] ^= z[target]
        elif gate is CZGate:
            first, second = qubits
            z[first] ^= x[second]
            z[second] ^= x[first]
        elif gate is SwapGate:
            first, second = qubits
            x[first], x[second] = x[second], x[first]
            z[first], z[second] = z[second], z[first]
        # Pauli gates, identity and barriers leave the masks unchanged.
    return QOTPKey(tuple(x), tuple(z))


def decrypt(ciphertext: Ciphertext, key: QOTPKey) -> Statevector:
    """Client: undo the QOTP using the key for the evaluated circuit.

    Returns the quantum state, preserving phases and superpositions. A wrong
    key is not detected: this scheme does not authenticate ciphertexts.
    """
    _check_ciphertext(ciphertext)
    _check_key(key, ciphertext.num_qubits)
    return ciphertext.state.evolve(_pad(key).inverse())
