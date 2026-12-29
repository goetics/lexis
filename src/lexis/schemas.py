"""Draft 2020-12 JSON Schema loader and runtime invariant validator."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

SchemaKind = Literal["acb", "voice-profile", "correction-event"]

CANONICAL_PRIOR_KNOWLEDGE: tuple[str, ...] = ("none", "familiar", "expert")
CANONICAL_OBJECTIVES: tuple[str, ...] = ("understand", "decide", "feel", "do")
CANONICAL_GENRES: tuple[str, ...] = (
    "DEL-01-ACAD",
    "DEL-02-CONSULT",
    "DEL-03-FIELD",
    "DEL-04-EMAIL",
    "DEL-05-ACTION",
    "DEL-06-EXEC",
    "DEL-07-TECH",
    "other",
)
CANONICAL_TENORS: tuple[str, ...] = ("intimate", "peer", "professional", "formal", "public")


@dataclass(frozen=True)
class ValidationIssue:
    """Single deterministic schema or invariant validation failure."""

    path: str
    code: str
    message: str


@dataclass(frozen=True)
class ValidationResult:
    """Outcome of validating a document against a lexis schema and invariants."""

    valid: bool
    kind: SchemaKind
    issues: tuple[ValidationIssue, ...] = ()


def load_schema(kind: SchemaKind) -> dict[str, Any]:
    """Load the bundled Draft 2020-12 JSON schema for ``kind``."""
    raise NotImplementedError


def validate_document(kind: SchemaKind, data: dict[str, Any]) -> ValidationResult:
    """Validate ``data`` against both Draft 2020-12 schema and runtime invariants."""
    raise NotImplementedError


def validate_document_or_raise(kind: SchemaKind, data: dict[str, Any]) -> None:
    """Validate ``data`` and raise ``SchemaValidationError`` if invalid."""
    raise NotImplementedError


def validate_file(kind: SchemaKind, path: Path) -> ValidationResult:
    """Load JSON from ``path`` and validate it against ``kind``."""
    raise NotImplementedError
