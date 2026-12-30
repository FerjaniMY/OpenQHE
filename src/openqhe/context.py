"""Explicit protocol selection for the installed reference SDK."""

from dataclasses import dataclass

from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector

from .analysis import CircuitAnalysis, analyze_circuit
from .core import Ciphertext, decrypt, encrypt, evaluate, update_key
from .errors import UnsupportedProtocolError
from .keys import QOTPKey, generate_key
from .protocols import ProtocolFamily, ProtocolSpec, ProtocolStatus, get_protocol


@dataclass(frozen=True, slots=True, kw_only=True)
class QHEContext:
    """Immutable public family/method selection; never holds client secrets.

    Only qotp/clifford is executable. Other catalog entries fail at construction
    rather than silently using the Clifford implementation. Future protocols
    with different ownership/transcript requirements need distinct interfaces.
    The existing functional API remains available for explicit QOTP operations.
    """

    family: ProtocolFamily | str
    method: str

    def __post_init__(self) -> None:
        protocol = get_protocol(self.family, self.method)
        if (protocol.family, protocol.method) != (ProtocolFamily.QOTP, "clifford"):
            if protocol.status == ProtocolStatus.RESEARCH_ONLY:
                reason = (
                    "is research-only; use research.liang_reference from a source checkout. "
                    "See docs/protocols/liang-t-gates.md"
                )
            else:
                reason = "is not implemented in the installed SDK"
            raise UnsupportedProtocolError(
                f"{protocol.family.value}/{protocol.method} {reason}. "
                "The executable selection is family='qotp', method='clifford'."
            )
        object.__setattr__(self, "family", protocol.family)

    @property
    def protocol(self) -> ProtocolSpec:
        """Return the selected method's public catalog record."""
        return get_protocol(self.family, self.method)

    def analyze(self, circuit: QuantumCircuit) -> CircuitAnalysis:
        """Report support and logical costs; evaluation still validates again."""
        return analyze_circuit(circuit, family=self.family, method=self.method)

    def keygen(self, num_qubits: int) -> QOTPKey:
        """Client: generate a fresh QOTP key; the context does not retain it."""
        return generate_key(num_qubits)

    def encrypt(self, plaintext: Statevector, key: QOTPKey) -> Ciphertext:
        """Client: encrypt a normalized qubit state with a fresh key."""
        return encrypt(plaintext, key)

    def evaluate(self, ciphertext: Ciphertext, circuit: QuantumCircuit) -> Ciphertext:
        """Evaluator: validate and apply a Clifford circuit without a key."""
        return evaluate(ciphertext, circuit)

    def update_key(self, key: QOTPKey, circuit: QuantumCircuit) -> QOTPKey:
        """Client: track the same public Clifford circuit on the Pauli masks."""
        return update_key(key, circuit)

    def decrypt(self, ciphertext: Ciphertext, key: QOTPKey) -> Statevector:
        """Client: decrypt with the evolved key; wrong keys are not detected."""
        return decrypt(ciphertext, key)
