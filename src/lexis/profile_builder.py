"""Candidate voice-profile.v1.json proposal generator (always provisional, human-reviewed)."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def propose_voice_profile(
    manifest_path: Path,
    profile_id: str,
    *,
    language: str = "en",
) -> dict[str, Any]:
    """Generate a schema-valid candidate ``voice-profile.v1.json`` from an ingest manifest.

    - Every proposed rule MUST have ``review_state == "provisional"`` (NEVER ``"author_approved"``).
    - Every proposed rule includes ``evidence_refs`` (supporting span refs) and ``counterexample_refs``.
    - Emits explicit ``coverage_gaps`` when fewer than 2 genres or fewer than 2 documents exist.
    - NEVER emits raw sentence-count quotas (e.g., ``"4-5 sentences"``) in rule actions.
    - Validates the resulting profile via ``validate_document_or_raise("voice-profile", ...)``.
    """
    raise NotImplementedError
