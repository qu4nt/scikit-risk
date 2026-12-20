"""Exception hierarchy for scikit-risk."""

__all__ = [
    "CycleError",
    "InvalidParameterError",
    "ModelValidationError",
    "SerializationError",
    "SimulationCancelled",
    "SkriskError",
    "UnknownDistributionError",
]


class SkriskError(Exception):
    """Base class for all public scikit-risk exceptions."""


class ModelValidationError(SkriskError, ValueError):
    """Raised when a model definition is invalid.

    When raised from :meth:`skrisk.model.Model.run`, the exception may carry
    the collected :class:`skrisk.validation.ValidationReport` on its
    ``report`` attribute.
    """


class CycleError(ModelValidationError):
    """Raised when a model dependency graph contains a cycle."""


class UnknownDistributionError(ModelValidationError):
    """Raised when a model references an unsupported distribution."""


class InvalidParameterError(ModelValidationError):
    """Raised when distribution parameters or operation arguments are invalid."""


class SerializationError(SkriskError):
    """Raised when saving or loading a model fails."""


class SimulationCancelled(SkriskError):
    """Raised when a simulation is cancelled by a progress callback."""
