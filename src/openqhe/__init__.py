"""Quantum one-time-pad encryption and Clifford evaluation for local research."""

from .analysis import (
    ANALYSIS_SCHEMA_VERSION,
    CircuitAnalysis,
    CircuitCounts,
    Diagnostic,
    DiagnosticCode,
    ResourceCounts,
    SupportStatus,
    analyze_circuit,
)
from .context import QHEContext
from .core import Ciphertext, decrypt, encrypt, evaluate, update_key
from .errors import UnsupportedOperationError, UnsupportedProtocolError
from .keys import QOTPKey, generate_key
from .protocols import ProtocolFamily, ProtocolSpec, ProtocolStatus, get_protocol, list_protocols

__version__ = "0.1.0.dev0"
__all__ = [
    "ANALYSIS_SCHEMA_VERSION",
    "Ciphertext",
    "CircuitAnalysis",
    "CircuitCounts",
    "Diagnostic",
    "DiagnosticCode",
    "ProtocolFamily",
    "ProtocolSpec",
    "ProtocolStatus",
    "QHEContext",
    "QOTPKey",
    "ResourceCounts",
    "SupportStatus",
    "UnsupportedOperationError",
    "UnsupportedProtocolError",
    "analyze_circuit",
    "decrypt",
    "encrypt",
    "evaluate",
    "generate_key",
    "get_protocol",
    "list_protocols",
    "update_key",
]
