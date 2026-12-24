"""Exception hierarchy for scikit-risk."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

__all__ = [
    "CycleError",
    "ExpressionError",
    "ExpressionSyntaxError",
    "InvalidParameterError",
    "ModelSchemaError",
    "ModelValidationError",
    "ReplayMismatchError",
    "SerializationError",
    "SimulationCancelled",
    "SkriskError",
    "UnknownDistributionError",
    "UnknownOperationError",
    "UnknownVariableError",
    "UnsafeExpressionError",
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


class UnknownOperationError(ModelValidationError, AttributeError):
    """Raised when a model or expression references an unknown operation."""


class InvalidParameterError(ModelValidationError):
    """Raised when distribution parameters or operation arguments are invalid."""


class ExpressionError(ModelValidationError):
    """Base class for safe expression DSL errors.

    Attributes
    ----------
    expression : str or None
        Source expression text that caused the error.
    position : int or None
        1-based character position of the error in ``expression`` when known.
    """

    def __init__(
        self,
        message: str,
        *,
        expression: str | None = None,
        position: int | None = None,
    ) -> None:
        super().__init__(message)
        self.expression = expression
        self.position = position


class ExpressionSyntaxError(ExpressionError):
    """Raised when an expression cannot be parsed."""


class UnsafeExpressionError(ExpressionError):
    """Raised when an expression uses disallowed syntax or functions."""


class UnknownVariableError(ExpressionError):
    """Raised when an expression references a variable not supplied to it."""

    def __init__(
        self,
        message: str,
        *,
        expression: str | None = None,
        position: int | None = None,
        variable: str | None = None,
    ) -> None:
        super().__init__(message, expression=expression, position=position)
        self.variable = variable


class SerializationError(SkriskError):
    """Raised when saving or loading a model fails."""


class ModelSchemaError(SerializationError):
    """Raised when model file parsing, schema validation or migration fails.

    Attributes
    ----------
    issues : tuple of skrisk.validation.ValidationIssue
        Collected node- and path-level issues, when available.
    report : skrisk.validation.ValidationReport or None
        Full validation report attached by loaders, when available.
    """

    def __init__(
        self,
        message: str,
        *,
        issues: Sequence[Any] = (),
        report: Any = None,
    ) -> None:
        super().__init__(message)
        self.issues = tuple(issues)
        self.report = report


class ReplayMismatchError(SerializationError):
    """Raised when a manifest replay does not reproduce recorded results.

    Attributes
    ----------
    verification : skrisk.reproducibility.ReplayVerification or None
        Structured verification report with checksum and environment details.
    diagnostics : dict or None
        JSON-friendly diagnostics for the failed verification.
    """

    def __init__(self, message: str, *, verification: Any = None) -> None:
        super().__init__(message)
        self.verification = verification
        self.diagnostics = (
            verification.to_dict()
            if verification is not None and hasattr(verification, "to_dict")
            else None
        )


class SimulationCancelled(SkriskError):
    """Raised when a simulation is cancelled by a progress callback."""
