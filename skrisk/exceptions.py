"""Base exception types for scikit-risk."""


class SkriskError(Exception):
    """Base class for all scikit-risk errors."""


class ModelValidationError(SkriskError, ValueError):
    """Raised when a model definition is invalid."""


class CycleError(ModelValidationError):
    """Raised when a model dependency graph contains a cycle."""
