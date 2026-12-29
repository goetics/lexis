"""Quarantined correction-event feedback logging (never contaminates authentic baselines)."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def reject_synthetic_corpus_ingestion(record: dict[str, Any]) -> None:
    """Raise ``QuarantineViolationError`` if ``record`` represents generated or post-edited text."""
    raise NotImplementedError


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
    raise NotImplementedError
