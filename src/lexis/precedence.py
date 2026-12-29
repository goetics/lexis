"""7-level canonical precedence ladder and deterministic rule conflict resolution."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import IntEnum
from typing import Any

from lexis.schemas import validate_document_or_raise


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


def _builtin_rule(
    rule_id: str,
    level: PrecedenceLevel,
    mode: str,
    action: str,
) -> ActiveRule:
    return ActiveRule(rule_id=rule_id, level=level, mode=mode, action=action, source="acb")


def _builtin_rules(acb: dict[str, Any]) -> list[ActiveRule]:
    """Build the Level 1..7 built-in rules that always participate in resolution."""
    rules: list[ActiveRule] = []
    register = acb.get("register")
    register = register if isinstance(register, dict) else {}
    tenor = register.get("tenor") or ""
    mode = register.get("mode") or ""
    field = register.get("field") or ""
    local_tone = acb.get("local_tone") or ""
    uncertainty = acb.get("uncertainty_stance")
    citation = acb.get("citation_mode")

    rules.append(
        _builtin_rule(
            "L1-factual-integrity",
            PrecedenceLevel.FACTUAL_EPISTEMIC_DISCLOSURE,
            "require",
            "Ground every factual, numeric, and quoted claim in the supplied source material; "
            "never invent, drop, or soften verified facts.",
        )
    )
    epistemic = "Disclose uncertainty honestly and mark every inference as inference"
    if uncertainty:
        epistemic = f"{epistemic} per the brief's uncertainty stance ({uncertainty})"
    rules.append(
        _builtin_rule(
            "L1-epistemic-disclosure",
            PrecedenceLevel.FACTUAL_EPISTEMIC_DISCLOSURE,
            "require",
            epistemic + ".",
        )
    )
    disclosure = "Cite or disclose every sourced claim so the reader can trace it"
    if citation:
        disclosure = f"{disclosure} using citation mode {citation}"
    rules.append(
        _builtin_rule(
            "L1-citation-disclosure",
            PrecedenceLevel.FACTUAL_EPISTEMIC_DISCLOSURE,
            "require",
            disclosure + ".",
        )
    )

    envelope = acb.get("word_envelope")
    if isinstance(envelope, dict):
        min_words = envelope.get("min_words")
        max_words = envelope.get("max_words")
        rules.append(
            _builtin_rule(
                "L2-word-envelope",
                PrecedenceLevel.HARD_TASK_SAFETY_ENVELOPE,
                "require",
                f"Hold the draft inside the hard word envelope: at least {min_words} words and "
                f"at most {max_words} words.",
            )
        )

    recipient_role = acb.get("recipient_role") or ""
    rules.append(
        _builtin_rule(
            "L3-recipient-role",
            PrecedenceLevel.RECIPIENT_COMPREHENSION_ACTIONABILITY,
            "prefer",
            f"Write for the briefed recipient role ({recipient_role}) with comprehension first: "
            "plain structure, no unexplained jargon.",
        )
    )
    prior_knowledge = acb.get("prior_knowledge") or ""
    rules.append(
        _builtin_rule(
            "L3-prior-knowledge",
            PrecedenceLevel.RECIPIENT_COMPREHENSION_ACTIONABILITY,
            "prefer",
            f"Calibrate background and pacing to the reader's prior knowledge ({prior_knowledge}).",
        )
    )
    objective = acb.get("communication_objective") or ""
    rules.append(
        _builtin_rule(
            "L3-objective",
            PrecedenceLevel.RECIPIENT_COMPREHENSION_ACTIONABILITY,
            "prefer",
            f"Shape the draft so the reader can act on the communication objective ({objective}).",
        )
    )

    genre = acb.get("genre") or "other"
    moves = GENRE_MOVES.get(genre) or GENRE_MOVES["other"]
    rules.append(
        _builtin_rule(
            "L4-genre-moves",
            PrecedenceLevel.MANDATORY_GENRE_MOVES,
            "require",
            f"Deliver the mandatory genre moves for {genre}: {moves}.",
        )
    )

    rules.append(
        _builtin_rule(
            "L6-register",
            PrecedenceLevel.SITUATIONAL_REGISTER_LOCAL_TONE,
            "prefer",
            f"Hold the situational register: tenor {tenor}, mode {mode}, field {field}.",
        )
    )
    rules.append(
        _builtin_rule(
            "L6-local-tone",
            PrecedenceLevel.SITUATIONAL_REGISTER_LOCAL_TONE,
            "prefer",
            f"Apply the briefed local tone ({local_tone}) without flattening register moves.",
        )
    )
    return rules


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
    validate_document_or_raise("acb", acb)
    if profile is not None:
        validate_document_or_raise("voice-profile", profile)

    active: list[ActiveRule] = _builtin_rules(acb)
    suppressed: list[SuppressedRule] = []

    if profile is not None:
        active, suppressed = _resolve_profile_rules(acb, profile, active, suppressed)

    active.sort(key=_order_key)
    return PrecedenceResolution(
        active_rules=tuple(active),
        suppressed_rules=tuple(suppressed),
        negative_constraints=tuple((profile or {}).get("negative_constraints") or []),
    )


def _resolve_profile_rules(
    acb: dict[str, Any],
    profile: dict[str, Any],
    active: list[ActiveRule],
    suppressed: list[SuppressedRule],
) -> tuple[list[ActiveRule], list[SuppressedRule]]:
    """Filter profile rules and append the survivors to ``active``."""
    source = profile.get("profile_id") or ""
    candidates: list[tuple[PrecedenceLevel, str, dict[str, Any]]] = []
    for rule in profile.get("rules") or []:
        layer = rule.get("layer")
        level = LAYER_LEVEL.get(layer)
        if level is None:
            continue
        rule_id = rule.get("id") or ""
        candidates.append((level, rule_id, rule))
    candidates.sort(key=lambda item: (int(item[0]), item[1]))

    for level, rule_id, rule in candidates:
        mode = rule.get("mode") or ""
        action = rule.get("action") or ""
        reason = _review_suppression(rule)
        if reason is not None:
            suppressed.append(SuppressedRule(rule_id=rule_id, level=level, reason=reason))
            continue
        if not _when_matches(acb, rule.get("when")):
            suppressed.append(SuppressedRule(rule_id=rule_id, level=level, reason="scope_mismatch"))
            continue
        if mode != "avoid" and _factual_override(action):
            winner = _level1_winner(active)
            suppressed.append(
                SuppressedRule(
                    rule_id=rule_id,
                    level=level,
                    reason="overridden_by_higher_precedence",
                    suppressed_by=winner,
                )
            )
            continue
        higher = [item for item in active if int(item.level) < int(level)]
        winner = _direct_conflict(action, mode, higher)
        if winner is not None:
            suppressed.append(
                SuppressedRule(
                    rule_id=rule_id,
                    level=level,
                    reason="overridden_by_higher_precedence",
                    suppressed_by=winner,
                )
            )
            continue
        active.append(ActiveRule(rule_id=rule_id, level=level, mode=mode, action=action, source=source))
    return active, suppressed


LAYER_LEVEL: dict[str, PrecedenceLevel] = {
    "explicit_preference": PrecedenceLevel.SCOPED_EXPLICIT_AUTHOR_PREFERENCES,
    "register_adaptation": PrecedenceLevel.SITUATIONAL_REGISTER_LOCAL_TONE,
    "durable_voice": PrecedenceLevel.DURABLE_INFERRED_VOICE_DEFAULTS,
}

_WHEN_ACB_FIELD: dict[str, str] = {
    "prior_knowledge": "prior_knowledge",
    "communication_objective": "communication_objective",
    "genre": "genre",
    "tenor": "register.tenor",
}

FACTUAL_OVERRIDE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\binvent(?:s|ed|ing)?\b"),
    re.compile(r"\bfabricat(?:e|es|ed|ing)\b"),
    re.compile(r"\bhallucinat(?:e|es|ed|ing)\b"),
    re.compile(r"\bmake\s+up\b"),
    re.compile(r"\bpresent\s+as\s+verified\b"),
    re.compile(r"\bassert\s+as\s+fact\b"),
    re.compile(r"\bas\s+established\s+fact\b"),
    re.compile(r"\bunsourced\b"),
    re.compile(
        r"\b(?:omit|drop|hide|conceal|suppress|remove|ignore)\b[^.;]{0,40}\b(?:caveats?|holds?|uncertainty|uncertainties|limits?|limitations?|facts?|accuracy)\b"
    ),
    re.compile(r"\boverride\b[^.;]{0,40}\b(?:facts?|factual|accuracy|epistemic|integrity)\b"),
)

_MODE_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "and",
        "or",
        "for",
        "with",
        "without",
        "from",
        "into",
        "that",
        "this",
        "these",
        "those",
        "every",
        "each",
        "all",
        "any",
        "must",
        "should",
        "will",
        "would",
        "can",
        "may",
        "not",
        "never",
        "always",
        "use",
        "using",
        "used",
        "keep",
        "hold",
        "make",
        "makes",
        "made",
        "avoid",
        "prefer",
        "require",
        "requires",
        "draft",
        "text",
        "write",
        "writing",
        "written",
    }
)

GENRE_MOVES: dict[str, str] = {
    "DEL-01-ACAD": "position, evidence, limits, citations",
    "DEL-02-CONSULT": "context, options, recommendation, next steps",
    "DEL-03-FIELD": "observation, method, finding, caveat",
    "DEL-04-EMAIL": "greeting, purpose, ask, close",
    "DEL-05-ACTION": "trigger, step, owner, deadline",
    "DEL-06-EXEC": "headline, decision, rationale, ask",
    "DEL-07-TECH": "overview, mechanism, interface, error",
    "other": "purpose, content, close",
}


def _order_key(rule: ActiveRule) -> tuple[int, str]:
    return (int(rule.level), rule.rule_id)


def _acb_when_value(acb: dict[str, Any], key: str) -> Any:
    if key == "register.tenor":
        register = acb.get("register")
        if isinstance(register, dict):
            return register.get("tenor")
        return None
    return acb.get(key)


def _when_matches(acb: dict[str, Any], when: dict[str, Any] | None) -> bool:
    if not when:
        return True
    for key, expected in when.items():
        field = _WHEN_ACB_FIELD.get(key)
        if field is None:
            return False
        actual = _acb_when_value(acb, field)
        if actual != expected:
            return False
    return True


def _review_suppression(rule: dict[str, Any]) -> str | None:
    review_state = rule.get("review_state")
    basis = rule.get("basis")
    if review_state == "retired":
        return "retired"
    provisional = review_state == "provisional" or basis == "provisional_corpus"
    approved = basis == "corroborated_corpus" or review_state in ("corroborated", "author_approved")
    if provisional and not approved:
        return "unapproved_provisional"
    return None


_OVERRIDE_NEGATIONS = frozenset({"no", "not", "never", "without", "nor", "avoid", "refrain", "don"})


def _factual_override(action: str) -> bool:
    lowered = action.lower()
    spans = [(match.start(), match.end(), match.group()) for match in re.finditer(r"[a-z']+", lowered)]
    for pattern in FACTUAL_OVERRIDE_PATTERNS:
        for match in pattern.finditer(lowered):
            index = match.start()
            owner_index = next((i for i, (s, e, _tok) in enumerate(spans) if s <= index < e), None)
            if owner_index is None:
                continue
            window = [spans[j][2] for j in range(max(0, owner_index - 3), owner_index)]
            if not any(item in _OVERRIDE_NEGATIONS or item.startswith("don") for item in window):
                return True
    return False


def _content_words(action: str) -> set[str]:
    return {word for word in re.findall(r"[a-z]{5,}", action.lower()) if word not in _MODE_STOPWORDS}


def _modes_conflict(mode_a: str, mode_b: str) -> bool:
    avoidance = {"avoid"}
    insistence = {"require", "prefer"}
    return (mode_a in avoidance and mode_b in insistence) or (mode_a in insistence and mode_b in avoidance)


_NEGATIONS = frozenset({"no", "not", "never", "without", "nor", "un"})


def _word_negated(action: str, word: str) -> bool:
    tokens = re.findall(r"[a-z']+", action.lower())
    for index, token in enumerate(tokens):
        if token != word:
            continue
        window = tokens[max(0, index - 3) : index]
        if any(item in _NEGATIONS for item in window):
            return True
    return False


def _direct_conflict(rule_action: str, rule_mode: str, higher: list[ActiveRule]) -> str | None:
    words = _content_words(rule_action)
    if not words:
        return None
    reinforces_level1 = rule_mode == "avoid" and _factual_override(rule_action)
    for active_rule in higher:
        if reinforces_level1 and active_rule.level == PrecedenceLevel.FACTUAL_EPISTEMIC_DISCLOSURE:
            continue
        if not _modes_conflict(rule_mode, active_rule.mode):
            continue
        shared = words & _content_words(active_rule.action)
        if not shared:
            continue
        if any(not _word_negated(active_rule.action, word) for word in shared):
            return active_rule.rule_id
    return None


def _level1_winner(active: list[ActiveRule]) -> str | None:
    factual = [rule for rule in active if rule.level == PrecedenceLevel.FACTUAL_EPISTEMIC_DISCLOSURE]
    if not factual:
        return None
    preferred = [rule for rule in factual if "factual" in rule.rule_id.lower()]
    pool = preferred or factual
    return min(pool, key=lambda rule: rule.rule_id).rule_id
