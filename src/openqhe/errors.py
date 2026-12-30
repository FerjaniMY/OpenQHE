"""Public SDK exceptions."""


class UnsupportedOperationError(ValueError):
    """An evaluation circuit contains an operation outside the supported scheme."""


class UnsupportedProtocolError(ValueError):
    """A known protocol has no executable implementation in the installed SDK."""


class SetupError(ValueError):
    """Protocol setup is spent, or does not belong to this evaluation."""
