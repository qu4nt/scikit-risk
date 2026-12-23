"""Structured model validation reports."""

from __future__ import annotations

from dataclasses import dataclass

from .exceptions import (
    CycleError,
    ExpressionError,
    ExpressionSyntaxError,
    InvalidParameterError,
    ModelSchemaError,
    ModelValidationError,
    UnknownDistributionError,
    UnknownOperationError,
    UnknownVariableError,
    UnsafeExpressionError,
)

__all__ = ["ValidationIssue", "ValidationReport"]

_CODE_EXCEPTIONS: dict[str, type[Exception]] = {
    "cycle": CycleError,
    "invalid_parameter": InvalidParameterError,
    "unknown_distribution": UnknownDistributionError,
    "invalid_correlation": InvalidParameterError,
    "unknown_operation": UnknownOperationError,
    "invalid_expression": ExpressionError,
    "expression_syntax_error": ExpressionSyntaxError,
    "unsafe_expression": UnsafeExpressionError,
    "unknown_variable": UnknownVariableError,
    "schema_validation": ModelSchemaError,
    "yaml_safety": ModelSchemaError,
    "yaml_syntax": ModelSchemaError,
    "unsupported_format_version": ModelSchemaError,
    "migration_error": ModelSchemaError,
}


@dataclass(frozen=True)
class ValidationIssue:
    """A single validation error or warning.

    Attributes
    ----------
    code : str
        Machine-readable issue category (for example ``"cycle"`` or
        ``"invalid_parameter"``).
    message : str
        Actionable human-readable description including node context.
    node : str or None
        Name of the node related to the issue, when applicable.
    severity : {"error", "warning"}
        Severity of the issue.
    path : str or None
        Document path for model-file/schema issues (for example
        ``distributions.project_cost.parameters.left``).
    """

    code: str
    message: str
    node: str | None = None
    severity: str = "error"
    path: str | None = None

    def __str__(self) -> str:
        return self.message


class ValidationReport:
    """Collected errors and warnings from :meth:`skrisk.model.Model.validate`.

    Attributes
    ----------
    errors : list of ValidationIssue
        Validation errors that prevent simulation.
    warnings : list of ValidationIssue
        Non-blocking validation warnings.
    """

    def __init__(self) -> None:
        self.errors: list[ValidationIssue] = []
        self.warnings: list[ValidationIssue] = []

    @property
    def is_valid(self) -> bool:
        """Whether the report contains no errors."""
        return not self.errors

    @property
    def has_errors(self) -> bool:
        """Whether any errors were collected."""
        return bool(self.errors)

    def __bool__(self) -> bool:
        return self.is_valid

    def add_error(
        self,
        code: str,
        message: str,
        *,
        node: str | None = None,
        path: str | None = None,
    ) -> ValidationIssue:
        """Add an error issue and return it."""
        issue = ValidationIssue(
            code=code,
            message=message,
            node=node,
            severity="error",
            path=path,
        )
        self.errors.append(issue)
        return issue

    def add_warning(
        self,
        code: str,
        message: str,
        *,
        node: str | None = None,
        path: str | None = None,
    ) -> ValidationIssue:
        """Add a warning issue and return it."""
        issue = ValidationIssue(
            code=code,
            message=message,
            node=node,
            severity="warning",
            path=path,
        )
        self.warnings.append(issue)
        return issue

    def to_exception(self) -> ModelValidationError | None:
        """Build the most specific exception for the collected errors.

        Returns ``None`` when there are no errors. A single error category maps
        to a specific exception class (for example ``CycleError``,
        ``UnknownDistributionError``, ``UnknownOperationError``,
        ``ExpressionSyntaxError`` or ``InvalidParameterError``); mixed errors
        produce a ``ModelValidationError`` containing all messages.
        """
        if not self.errors:
            return None
        exception_classes = {
            _CODE_EXCEPTIONS.get(issue.code, ModelValidationError)
            for issue in self.errors
        }
        exception_class = (
            next(iter(exception_classes))
            if len(exception_classes) == 1
            else ModelValidationError
        )
        message = "\n".join(str(issue) for issue in self.errors)
        if issubclass(exception_class, ModelSchemaError):
            exception = exception_class(
                message,
                issues=tuple(self.errors),
                report=self,
            )
        else:
            exception = exception_class(message)
            exception.report = self
        return exception

    def raise_for_errors(self) -> None:
        """Raise the collected validation exception, if any."""
        exception = self.to_exception()
        if exception is not None:
            raise exception

    def __repr__(self) -> str:
        return (
            f"ValidationReport(errors={len(self.errors)}, "
            f"warnings={len(self.warnings)})"
        )
