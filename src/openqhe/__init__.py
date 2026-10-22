"""Quantum one-time-pad encryption and Clifford evaluation for local research."""

from .core import Ciphertext, decrypt, encrypt, evaluate, update_key
from .errors import UnsupportedOperationError
from .keys import QOTPKey, generate_key

__version__ = "0.1.0.dev0"
__all__ = [
    "Ciphertext",
    "QOTPKey",
    "UnsupportedOperationError",
    "decrypt",
    "encrypt",
    "evaluate",
    "generate_key",
    "update_key",
]
