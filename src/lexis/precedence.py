"""7-level canonical precedence ladder and deterministic rule conflict resolution."""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from typing import Any


class PrecedenceLevel(IntEnum):
    """Canonical 7-level precedence ladder (lower integer = higher priority)."""

    FACTUAL_EPISTEMIC_DISCLOSURE = 1
    HARD_TASK_SAFETY_ENVELOPE = 2
    RECIPIENT_COMPREHENSION_ACTIONABILITY = 3
    MANDATORY_GENRE_MOVES = 4
    SCOPED_EXPLICIT_AUTHOR_PREFERENCES = 5
    SITUATIONAL_REGISTER_LOCAL_TONE = 6
    DURABLE_INFERRED_VOICE_DEFAULTS = 7


@dataclass(frozen=True)
class ActiveRule:
    """A rule resolved as active for the current compilation."""

    rule_id: str
    level: PrecedenceLevel
    mode: str
    action: str
    source: str


@dataclass(frozen=True)
class SuppressedRule:
    """A rule excluded or overridden during precedence resolution."""

    rule_id: str
    level: PrecedenceLevel
    reason: str
    suppressed_by: str | None = None


@dataclass(frozen=True)
class PrecedenceResolution:
    """Full deterministic output of resolving ACB + optional Voice Profile rules."""

    active_rules: tuple[ActiveRule, ...]
    suppressed_rules: tuple[SuppressedRule, ...]
    negative_constraints: tuple[dict[str, Any], ...]


def resolve_precedence(
    acb: dict[str, Any],
    profile: dict[str, Any] | None = None,
) -> PrecedenceResolution:
    """Validate inputs and resolve all active and suppressed rules along the 7-level ladder.

    - Validates ``acb`` (and ``profile`` if provided) via ``validate_document_or_raise``.
    - Always includes non-overridable Level 1 factual/epistemic/disclosure integrity rules,
      Level 2 hard task/envelope rules (if ``word_envelope`` present), Level 3 ACB comprehension
      rules, Level 4 mandatory genre move rules, and Level 6 register & local tone rules (kept distinct).
    - Filters profile rules by:
      - ``review_state``: retired rules are suppressed (reason ``"retired"``); provisional rules
        are suppressed by default (reason ``"unapproved_provisional"``) unless ``corroborated`` or
        ``author_approved``.
      - ``when`` predicate: every key present in ``when`` must exactly match the corresponding
        ACB field (``prior_knowledge``, ``communication_objective``, ``genre``, or ``register.tenor``);
        non-matching rules are suppressed (reason ``"scope_mismatch"``).
    - Maps profile rule ``layer`` to precedence level:
      - ``explicit_preference`` -> Level 5 (``SCOPED_EXPLICIT_AUTHOR_PREFERENCES``)
      - ``register_adaptation`` -> Level 6 (``SITUATIONAL_REGISTER_LOCAL_TONE``)
      - ``durable_voice`` -> Level 7 (``DURABLE_INFERRED_VOICE_DEFAULTS``)
    - Suppresses any lower-priority profile rule that attempts to override factual/epistemic
      integrity (Level 1) or conflicts directly with a higher-priority active rule (recording
      ``suppressed_by`` with the winning rule ID).
    - Orders ``active_rules`` deterministically by ``(level, rule_id)``.
    """
    raise NotImplementedError
