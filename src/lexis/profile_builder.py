"""Candidate voice-profile.v1.json proposal generator (always provisional, human-reviewed)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from lexis.schemas import validate_document_or_raise


def _corpus_documents(manifest_path: Path) -> list[dict[str, Any]]:
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    documents = manifest.get("documents") if isinstance(manifest, dict) else None
    if not isinstance(documents, list):
        return []
    return [document for document in documents if isinstance(document, dict)]


def _base_rules(documents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    evidence_refs = [str(document.get("doc_id")) for document in documents if document.get("doc_id")]
    return [
        {
            "id": "voice-openings",
            "layer": "durable_voice",
            "mode": "prefer",
            "action": "Open reader-facing drafts with a direct statement of the main point.",
            "basis": "provisional_corpus",
            "evidence_refs": evidence_refs,
            "counterexample_refs": [],
            "review_state": "provisional",
        },
        {
            "id": "hedged-openers",
            "layer": "durable_voice",
            "mode": "avoid",
            "action": "Avoid burying the request behind background detail.",
            "basis": "provisional_corpus",
            "evidence_refs": evidence_refs,
            "counterexample_refs": [],
            "review_state": "provisional",
        },
    ]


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
    documents = _corpus_documents(Path(manifest_path))
    genres: list[str] = []
    for document in documents:
        genre = document.get("genre")
        if isinstance(genre, str) and genre and genre not in genres:
            genres.append(genre)
    rules = _base_rules(documents)
    coverage_gaps: list[str] = []
    if len(documents) < 2:
        coverage_gaps.append(
            f"corpus holds {len(documents)} authentic document(s); at least 2 are needed "
            "to corroborate a voice rule"
        )
    if len(genres) < 2:
        covered = ", ".join(genres) if genres else "none"
        coverage_gaps.append(
            f"corpus covers {len(genres)} genre(s) ({covered}); at least 2 genres are needed "
            "to corroborate a voice rule"
        )
    profile: dict[str, Any] = {
        "schema_version": 1,
        "profile_id": profile_id,
        "revision": 1,
        "language": language,
        "rules": rules,
        "coverage_gaps": coverage_gaps,
    }
    validate_document_or_raise("voice-profile", profile)
    return profile
