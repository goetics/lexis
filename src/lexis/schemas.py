"""Draft 2020-12 JSON Schema loader and runtime invariant validator."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, cast

from jsonschema import Draft202012Validator, FormatChecker

from lexis.errors import SchemaValidationError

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

KINDS: tuple[SchemaKind, ...] = ("acb", "voice-profile", "correction-event")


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


def _schema_file(kind: SchemaKind) -> Path:
    """Return the bundled schema path for ``kind``, searching package and repo roots only."""
    name = f"{kind}.v1.json"
    here = Path(__file__).resolve()
    candidates: list[Path] = [here.parent / "schemas" / name]
    candidates.extend(base / "schemas" / name for base in here.parents[:3])
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise SchemaValidationError(
        code="SCHEMA_FILE_NOT_FOUND",
        message=f"schema file {name!r} not found relative to the package or repo root",
        details={"kind": kind, "expected": name},
    )


def load_schema(kind: SchemaKind) -> dict[str, Any]:
    """Load the bundled Draft 2020-12 JSON schema for ``kind``."""
    if kind not in KINDS:
        raise SchemaValidationError(
            code="UNKNOWN_SCHEMA_KIND",
            message=f"unknown schema kind {kind!r}",
            details={"kind": kind, "known": list(KINDS)},
        )
    path = _schema_file(kind)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SchemaValidationError(
            code="SCHEMA_READ_FAILED",
            message=f"could not read schema file {path}",
            details={"kind": kind, "path": str(path)},
        ) from exc
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        raise SchemaValidationError(
            code="SCHEMA_PARSE_FAILED",
            message=f"schema file {path} is not valid JSON",
            details={"kind": kind, "path": str(path)},
        ) from exc
    if not isinstance(parsed, dict):
        raise SchemaValidationError(
            code="SCHEMA_NOT_AN_OBJECT",
            message=f"schema file {path} must contain a JSON object",
            details={"kind": kind, "path": str(path)},
        )
    return cast(dict[str, Any], parsed)


def _schema_issues(kind: SchemaKind, data: Any) -> list[ValidationIssue]:
    """Collect Draft 2020-12 validation failures as deterministic issues."""
    schema = load_schema(kind)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    issues: list[ValidationIssue] = []
    for error in validator.iter_errors(data):
        path = ".".join(str(part) for part in error.absolute_path)
        code = str(error.validator).upper() if error.validator else "SCHEMA"
        issues.append(ValidationIssue(path=path, code=code, message=error.message))
    return issues


def _as_json_integer(value: object) -> int | None:
    """Return ``int(value)`` iff ``value`` satisfies JSON Schema Draft 2020-12 ``integer``."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def _check_acb_invariants(data: dict[str, Any], issues: list[ValidationIssue]) -> None:
    """Enforce the audience brief word envelope invariant ``min_words <= max_words``."""
    envelope = data.get("word_envelope")
    if not isinstance(envelope, dict):
        return
    min_words = _as_json_integer(envelope.get("min_words"))
    max_words = _as_json_integer(envelope.get("max_words"))
    if min_words is not None and max_words is not None and min_words > max_words:
        issues.append(
            ValidationIssue(
                path="word_envelope",
                code="INVALID_WORD_ENVELOPE",
                message=(
                    f"word envelope min_words ({min_words}) must be less than or equal "
                    f"to max_words ({max_words})"
                ),
            )
        )


def _check_correction_event_invariants(data: dict[str, Any], issues: list[ValidationIssue]) -> None:
    """Enforce quarantine and promotion guards for correction events."""
    if data.get("synthetic_quarantine") is not True:
        issues.append(
            ValidationIssue(
                path="synthetic_quarantine",
                code="SYNTHETIC_QUARANTINE_REQUIRED",
                message="synthetic_quarantine must be true for every correction event",
            )
        )
    change_class = data.get("change_class")
    scope = data.get("scope")
    disposition = data.get("disposition")
    blocked = change_class == "factual_or_caveat_repair" or scope == "this_draft_only"
    if blocked and disposition == "promoted_to_profile":
        issues.append(
            ValidationIssue(
                path="disposition",
                code="PROMOTED_TO_PROFILE_BLOCKED",
                message=(
                    "disposition promoted_to_profile is forbidden when change_class is "
                    "factual_or_caveat_repair or scope is this_draft_only"
                ),
            )
        )
    timestamp = data.get("timestamp_utc")
    if isinstance(timestamp, str):
        try:
            parsed = datetime.fromisoformat(timestamp)
        except ValueError:
            parsed = None
        if parsed is None or parsed.tzinfo is None:
            issues.append(
                ValidationIssue(
                    path="timestamp_utc",
                    code="INVALID_TIMESTAMP_UTC",
                    message="timestamp_utc must be a valid timezone-aware RFC3339/ISO-8601 date-time",
                )
            )


def _invariant_issues(kind: SchemaKind, data: dict[str, Any]) -> list[ValidationIssue]:
    """Apply runtime invariants that the JSON Schema alone cannot express."""
    issues: list[ValidationIssue] = []
    if kind == "acb":
        _check_acb_invariants(data, issues)
    elif kind == "correction-event":
        _check_correction_event_invariants(data, issues)
    return issues


def validate_document(kind: SchemaKind, data: dict[str, Any]) -> ValidationResult:
    """Validate ``data`` against both Draft 2020-12 schema and runtime invariants."""
    issues = _schema_issues(kind, data)
    if isinstance(data, dict):
        issues.extend(_invariant_issues(kind, data))
    return ValidationResult(valid=not issues, kind=kind, issues=tuple(issues))


def validate_document_or_raise(kind: SchemaKind, data: dict[str, Any]) -> None:
    """Validate ``data`` and raise ``SchemaValidationError`` if invalid."""
    result = validate_document(kind, data)
    if not result.valid:
        raise SchemaValidationError(
            code="SCHEMA_VALIDATION_FAILED",
            message=f"{kind} document failed JSON Schema or runtime invariant validation",
            details={"kind": kind, "issues": list(result.issues)},
        )


def validate_file(kind: SchemaKind, path: Path) -> ValidationResult:
    """Load JSON from ``path`` and validate it against ``kind``."""
    file_path = Path(path)
    try:
        text = file_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return ValidationResult(
            valid=False,
            kind=kind,
            issues=(ValidationIssue(path="", code="FILE_READ_FAILED", message=str(exc)),),
        )
    try:
        parsed = json.loads(text)
    except ValueError as exc:
        return ValidationResult(
            valid=False,
            kind=kind,
            issues=(ValidationIssue(path="", code="MALFORMED_JSON", message=str(exc)),),
        )
    if not isinstance(parsed, dict):
        return ValidationResult(
            valid=False,
            kind=kind,
            issues=(
                ValidationIssue(
                    path="",
                    code="NOT_A_JSON_OBJECT",
                    message="document root must be a JSON object",
                ),
            ),
        )
    return validate_document(kind, cast(dict[str, Any], parsed))
