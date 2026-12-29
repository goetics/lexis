"""Quarantined correction-event feedback logging (never contaminates authentic baselines)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from lexis.errors import QuarantineViolationError
from lexis.paths import resolve_profile_dir
from lexis.schemas import validate_document_or_raise

CORRECTION_EVENTS_LOG = "correction-events.jsonl"
SYNTHETIC_CORPUS_CONTAMINATION = "SYNTHETIC_CORPUS_CONTAMINATION"
SYNTHETIC_QUARANTINE_REQUIRED = "SYNTHETIC_QUARANTINE_REQUIRED"
SYNTHETIC_ORIGINS: frozenset[str] = frozenset({"tracked_post_edit", "llm_generated", "post_edited"})


def reject_synthetic_corpus_ingestion(record: dict[str, Any]) -> None:
    """Raise ``QuarantineViolationError`` if ``record`` represents generated or post-edited text."""
    if record.get("synthetic_quarantine") is True:
        raise QuarantineViolationError(
            code=SYNTHETIC_CORPUS_CONTAMINATION,
            message="record is quarantined synthetic text and cannot enter the authentic corpus",
            details={"marker": "synthetic_quarantine", "record": record},
        )
    if record.get("ai_assisted") is True:
        raise QuarantineViolationError(
            code=SYNTHETIC_CORPUS_CONTAMINATION,
            message="record is AI-assisted text and cannot enter the authentic corpus",
            details={"marker": "ai_assisted", "record": record},
        )
    if record.get("origin") in SYNTHETIC_ORIGINS:
        raise QuarantineViolationError(
            code=SYNTHETIC_CORPUS_CONTAMINATION,
            message="record origin is generated or post-edited and cannot enter the authentic corpus",
            details={"marker": "origin", "origin": record.get("origin"), "record": record},
        )


def _atomic_append(log_path: Path, line: bytes) -> None:
    """Append ``line`` to ``log_path`` atomically via a same-directory temp file and ``os.replace``."""
    temporary = log_path.with_name(f".{log_path.name}.tmp-{os.getpid()}")
    existing = log_path.read_bytes() if log_path.exists() else b""
    temporary.write_bytes(existing + line)
    temporary.replace(log_path)


def record_feedback_event(
    profile_dir: Path | None,
    event: dict[str, Any],
    *,
    repo_root: Path | None = None,
) -> Path:
    """Validate and append a quarantined ``correction-event.v1.json`` record to the local store.

    - Enforces private store boundary via ``resolve_profile_dir``.
    - Raises ``QuarantineViolationError`` if ``event.get("synthetic_quarantine") is not True``.
    - Validates ``event`` against ``correction-event`` schema and promotion guards
      (rejecting ``factual_or_caveat_repair`` or ``this_draft_only`` with ``promoted_to_profile``).
    - Appends the JSON line atomically to ``<profile_dir>/correction-events.jsonl``.
    """
    resolved = resolve_profile_dir(profile_dir, repo_root=repo_root)
    if event.get("synthetic_quarantine") is not True:
        raise QuarantineViolationError(
            code=SYNTHETIC_QUARANTINE_REQUIRED,
            message="correction events must set synthetic_quarantine to true before logging",
            details={"synthetic_quarantine": event.get("synthetic_quarantine")},
        )
    validate_document_or_raise("correction-event", event)
    log_path = resolved / CORRECTION_EVENTS_LOG
    resolved.mkdir(parents=True, exist_ok=True)
    line = json.dumps(event) + "\n"
    _atomic_append(log_path, line.encode("utf-8"))
    return log_path
