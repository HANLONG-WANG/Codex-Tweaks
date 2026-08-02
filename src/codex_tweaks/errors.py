"""Internal exception types."""


class CodexTweaksError(Exception):
    """Base class for expected plugin errors."""


class InvalidHookInput(CodexTweaksError):
    """Raised when stdin is not one JSON object."""


class LockUnavailable(CodexTweaksError):
    """Raised when a bounded cross-process lock cannot be acquired."""
