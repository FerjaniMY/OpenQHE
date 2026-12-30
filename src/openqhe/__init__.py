"""Quantum one-time-pad encryption and homomorphic evaluation for local research."""

from . import liang
from .context import QHEContext
from .core import Ciphertext, decrypt, encrypt, evaluate, update_key
from .errors import SetupError, UnsupportedOperationError, UnsupportedProtocolError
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
    "SetupError",
    "UnsupportedOperationError",
    "UnsupportedProtocolError",
    "decrypt",
    "encrypt",
    "evaluate",
    "generate_key",
    "get_protocol",
    "liang",
    "list_protocols",
    "update_key",
]
