"""Deterministic metadata-filtered, topic-disjoint exemplar selector."""

from __future__ import annotations

from typing import Any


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
    raise NotImplementedError
