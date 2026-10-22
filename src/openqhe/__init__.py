"""Quantum one-time-pad encryption and Clifford evaluation for local research."""

from .context import QHEContext
from .core import Ciphertext, decrypt, encrypt, evaluate, update_key
from .errors import UnsupportedOperationError, UnsupportedProtocolError
from .keys import QOTPKey, generate_key
from .protocols import ProtocolFamily, ProtocolSpec, ProtocolStatus, get_protocol, list_protocols

__version__ = "0.1.0.dev0"
__all__ = [
    "Ciphertext",
    "ProtocolFamily",
    "ProtocolSpec",
    "ProtocolStatus",
    "QHEContext",
    "QOTPKey",
    "UnsupportedOperationError",
    "UnsupportedProtocolError",
    "decrypt",
    "encrypt",
    "evaluate",
    "generate_key",
    "get_protocol",
    "list_protocols",
    "update_key",
]
