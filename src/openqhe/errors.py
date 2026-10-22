"""Public SDK exceptions."""


class UnsupportedOperationError(ValueError):
    """An evaluation circuit contains an operation outside the supported scheme."""


class UnsupportedProtocolError(ValueError):
    """A known protocol has no executable implementation in the installed SDK."""
