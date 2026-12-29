"""Typed exception hierarchy for lexis."""

from __future__ import annotations

from typing import Any


class LexisError(Exception):
    """Base error with machine-readable code and structured details."""

    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details: dict[str, Any] = details if details is not None else {}


class SchemaValidationError(LexisError):
    """Raised when a document fails JSON Schema or runtime invariant validation."""


class QuarantineViolationError(LexisError):
    """Raised when synthetic or post-edited text violates authentic-corpus quarantine."""


class BoundaryViolationError(LexisError):
    """Raised when private author state would be written inside the distributable repo."""


class RegressionFailureError(LexisError):
    """Raised when a sentinel regression suite fails and triggers rollback."""
