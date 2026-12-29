"""Deterministic metadata-filtered, topic-disjoint exemplar selector."""

from __future__ import annotations

import re
from typing import Any

from lexis.errors import LexisError
from lexis.schemas import validate_document_or_raise

MATCH_FIELDS = ("genre", "tenor", "communication_objective")


def _topic_overlap(terms: set[str], haystacks: list[str]) -> bool:
    if not terms:
        return False
    lowered_haystacks = [item.strip().lower() for item in haystacks]
    for term in terms:
        normalized = str(term).strip()
        if not normalized:
            continue
        if normalized.lower() in lowered_haystacks:
            return True
        pattern = re.compile(rf"(?<!\w){re.escape(normalized)}(?!\w)", re.IGNORECASE)
        for haystack in haystacks:
            if pattern.search(haystack):
                return True
    return False


def select_exemplars(
    exemplars: list[dict[str, Any]],
    acb: dict[str, Any],
    *,
    target_topic_terms: set[str],
    max_count: int = 2,
) -> list[dict[str, Any]]:
    """Deterministically select 1-2 topic-disjoint exemplars matched on genre/tenor/objective.

    - Validates ``acb`` via ``validate_document_or_raise("acb", acb)``.
    - Enforces ``1 <= max_count <= 2`` (raises ``LexisError(code="INVALID_EXEMPLAR_LIMIT", ...)`` otherwise).
    - Excludes any exemplar whose ``topic_terms`` or text overlaps ``target_topic_terms``
      (case-insensitive word-boundary match) or whose ``synthetic_quarantine`` is True.
    - Scores remaining candidates deterministically by metadata match count across
      ``(genre, tenor, communication_objective)``, requiring at least one metadata match
      (preferring exact ``genre`` match first), with deterministic tie-breaking by ``id``.
    """
    validate_document_or_raise("acb", acb)
    if isinstance(max_count, bool) or not isinstance(max_count, int) or not 1 <= max_count <= 2:
        raise LexisError(
            code="INVALID_EXEMPLAR_LIMIT",
            message=f"exemplar limit must be between 1 and 2, got {max_count!r}",
            details={"max_count": max_count},
        )
    terms = {str(term) for term in target_topic_terms}
    genre = acb.get("genre")
    register = acb.get("register") or {}
    tenor = register.get("tenor") if isinstance(register, dict) else None
    objective = acb.get("communication_objective")
    brief = {"genre": genre, "tenor": tenor, "communication_objective": objective}

    qualified: list[tuple[dict[str, Any], int, int, str]] = []
    for exemplar in exemplars:
        if not isinstance(exemplar, dict):
            continue
        if exemplar.get("synthetic_quarantine") is True or exemplar.get("ai_assisted") is True:
            continue
        origin = exemplar.get("origin")
        if isinstance(origin, str) and origin.strip().lower() in {
            "tracked_post_edit",
            "llm_generated",
            "post_edited",
            "ai_assisted",
        }:
            continue
        topic_terms = exemplar.get("topic_terms") or []
        text = exemplar.get("text") or ""
        haystacks = [str(item) for item in topic_terms] + [str(text)]
        if _topic_overlap(terms, haystacks):
            continue
        matches = 0
        genre_match = False
        for field in MATCH_FIELDS:
            candidate_value = exemplar.get(field)
            brief_value = brief.get(field)
            if candidate_value is None or brief_value is None:
                continue
            if candidate_value != brief_value:
                continue
            matches += 1
            if field == "genre":
                genre_match = True
        if matches < 1:
            continue
        exemplar_id = str(exemplar.get("id") or "")
        qualified.append((exemplar, matches, 0 if genre_match else 1, exemplar_id))
    qualified.sort(key=lambda row: (-row[1], row[2], row[3]))
    return [row[0] for row in qualified[:max_count]]
