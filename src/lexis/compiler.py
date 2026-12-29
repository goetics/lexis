"""Lowest-complexity-first prompt compiler (Tier-1 M2/M4 default, opt-in Tier-2 M5/M8)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Literal, cast

from lexis.errors import LexisError
from lexis.precedence import PrecedenceResolution, resolve_precedence

PromptTier = Literal[1, 2]
PromptMode = Literal["M2", "M4", "M5", "M8"]

KNOWN_MODES: frozenset[str] = frozenset({"M2", "M4", "M5", "M8"})
TIER_MODES: dict[int, frozenset[str]] = {1: frozenset({"M2", "M4"}), 2: frozenset({"M5", "M8"})}

FACTUAL_VERIFICATION_TEMPLATE: str = (
    "Factual verification gate: adjudicate the candidate draft against BOTH the raw source_text "
    "and the structured claims inventory. Required inputs: source_text (verbatim source "
    "material), claims (serialized claims inventory), draft_text (candidate draft). Verify every "
    "claim in claims against source_text, then report material_factual_errors, "
    "invented_commitments, dropped_critical_holds, and factual_gate."
)


@dataclass(frozen=True)
class PromptStage:
    """Single stage in a compiled prompt bundle."""

    stage_name: str
    system_prompt: str
    user_template: str


@dataclass(frozen=True)
class CompiledPromptBundle:
    """Model-portable prompt bundle with precedence audit trail."""

    tier: PromptTier
    mode: PromptMode
    stages: tuple[PromptStage, ...]
    resolution: PrecedenceResolution
    exemplar_count: int
    factual_verification_template: str


def _resolve_compile_mode(
    tier: int,
    profile: dict[str, Any] | None,
    mode: str | None,
    exemplars: list[str] | None,
) -> PromptMode:
    """Validate tier/mode/exemplar pairings and return the resolved mode name."""
    exemplar_list = list(exemplars) if exemplars is not None else []
    if tier not in TIER_MODES:
        raise LexisError(
            "INVALID_COMPILER_MODE",
            f"unsupported compiler tier {tier!r}",
            {"tier": tier, "supported": sorted(TIER_MODES)},
        )
    if tier == 1:
        derived = "M4" if profile is not None else "M2"
    else:
        derived = "M8" if len(exemplar_list) == 1 else "M5"
    resolved = mode if mode is not None else derived
    if resolved not in KNOWN_MODES:
        raise LexisError(
            "INVALID_COMPILER_MODE",
            f"unsupported compiler mode {resolved!r}",
            {"mode": resolved, "tier": tier, "known": sorted(KNOWN_MODES)},
        )
    if resolved not in TIER_MODES[tier]:
        raise LexisError(
            "INVALID_COMPILER_MODE",
            f"compiler mode {resolved!r} is not supported for tier {tier}",
            {"mode": resolved, "tier": tier, "supported": sorted(TIER_MODES[tier])},
        )
    if mode is not None and mode != derived:
        raise LexisError(
            "INVALID_COMPILER_MODE",
            f"compiler mode {mode!r} contradicts the derived mode {derived!r}",
            {"mode": mode, "derived": derived, "tier": tier},
        )
    if resolved == "M8" and (len(exemplar_list) != 1 or not exemplar_list[0].strip()):
        raise LexisError(
            "INVALID_COMPILER_MODE",
            f"compiler mode {resolved!r} requires exactly 1 non-empty exemplar",
            {"mode": resolved, "exemplars": len(exemplar_list)},
        )
    if resolved == "M5" and exemplar_list:
        raise LexisError(
            "INVALID_COMPILER_MODE",
            f"compiler mode {resolved!r} requires no exemplar",
            {"mode": resolved, "exemplars": len(exemplar_list)},
        )
    return cast(PromptMode, resolved)


def compile_prompt_bundle(
    acb: dict[str, Any],
    profile: dict[str, Any] | None = None,
    *,
    tier: PromptTier = 1,
    mode: PromptMode | None = None,
    exemplars: list[str] | None = None,
) -> CompiledPromptBundle:
    """Compile an ACB + optional local Voice Profile into a portable Tier-1 or Tier-2 prompt bundle.

    - Tier 1 (default): single-pass lean control (`M2` when no profile, `M4` when profile supplied).
    - Tier 2 (opt-in): two-stage neutral atomic factual brief extraction -> fresh-context composition
      (`M5` without exemplar, `M8` with `1` topic-disjoint exemplar).
    - Rejects incompatible tier/mode pairings (e.g., tier=1 with M5/M8, tier=2 with M2/M4) or
      unsupported modes (e.g., M6) with ``LexisError(code="INVALID_COMPILER_MODE", ...)``.
    - Never emits raw sentence-count quotas or inline clause-map instructions.
    - Always attaches ``factual_verification_template`` requiring BOTH raw ``source_text`` AND
      structured ``claims`` inventory.
    """
    resolved_mode = _resolve_compile_mode(tier, profile, mode, exemplars)
    exemplar_list = list(exemplars) if exemplars is not None else []
    resolution = resolve_precedence(acb, profile)
    rules_text = "\n".join(
        f"level {int(rule.level)} {rule.rule_id} [{rule.mode}] {rule.action}"
        for rule in resolution.active_rules
    )
    brief_text = json.dumps(acb, sort_keys=True)
    stages: tuple[PromptStage, ...]
    if tier == 1:
        stages = (
            PromptStage(
                stage_name="single-pass-lean-control",
                system_prompt=(
                    "You are a lean single-pass writing assistant. Compose the deliverable directly "
                    "from the audience brief below. Follow the active rules in precedence order; "
                    "when rules conflict, the higher-priority rule wins."
                ),
                user_template=(
                    f"Audience brief:\n{brief_text}\n\nActive rules in precedence order:\n"
                    f"{rules_text}\n\nCompose the briefed deliverable now."
                ),
            ),
        )
    else:
        exemplar_block = ""
        if exemplar_list:
            exemplar_block = (
                f"\n\nTopic-disjoint style exemplar (do not copy it verbatim):\n{exemplar_list[0]}"
            )
        stages = (
            PromptStage(
                stage_name="neutral-brief-extraction",
                system_prompt=(
                    "You are a neutral brief extractor. Read the audience brief and the active "
                    "rules below. Extract only the neutral atomic brief: discrete facts, "
                    "constraints, and required moves, one atomic item per line, with no "
                    "interpretation and no editorializing."
                ),
                user_template=(
                    f"Audience brief:\n{brief_text}\n\nActive rules:\n{rules_text}\n\n"
                    "Produce the neutral atomic brief inventory."
                ),
            ),
            PromptStage(
                stage_name="fresh-context-composition",
                system_prompt=(
                    "You are a fresh-context composer. Compose the deliverable from the extracted "
                    "neutral brief below in a fresh context: re-express every required move in new "
                    "wording instead of copying the brief, and keep register and tone intact."
                ),
                user_template=(
                    "Extracted neutral brief:\nthe neutral atomic brief inventory from stage 1"
                    "\n\nFresh context: compose the deliverable now."
                    f"{exemplar_block}"
                ),
            ),
        )
    return CompiledPromptBundle(
        tier=tier,
        mode=resolved_mode,
        stages=stages,
        resolution=resolution,
        exemplar_count=len(exemplar_list),
        factual_verification_template=FACTUAL_VERIFICATION_TEMPLATE,
    )


def build_factual_verification_prompt(
    source_text: str,
    claims: list[dict[str, Any]],
    draft_text: str,
) -> str:
    """Build a factual verification prompt supplying BOTH raw source_text and structured claims.

    Raises ``LexisError(code="MISSING_VERIFICATION_INPUT", ...)`` if ``source_text`` or
    ``draft_text`` is empty/whitespace or if ``claims`` is empty.
    """
    if not isinstance(source_text, str) or not source_text.strip():
        raise LexisError(
            "MISSING_VERIFICATION_INPUT",
            "source_text must be non-empty source material",
            {"field": "source_text"},
        )
    if not isinstance(draft_text, str) or not draft_text.strip():
        raise LexisError(
            "MISSING_VERIFICATION_INPUT",
            "draft_text must be a non-empty candidate draft",
            {"field": "draft_text"},
        )
    if not claims or any(not isinstance(claim, dict) or not claim for claim in claims):
        raise LexisError(
            "MISSING_VERIFICATION_INPUT",
            "claims must be a non-empty list of non-empty structured claim objects",
            {"field": "claims"},
        )
    claims_json = json.dumps(claims)
    return (
        "Factual verification: adjudicate the candidate draft against BOTH the raw source_text "
        "and the structured claims inventory.\n\n"
        f"source_text:\n{source_text}\n\n"
        f"claims:\n{claims_json}\n\n"
        f"draft_text:\n{draft_text}\n\n"
        "Verify every claim in the claims inventory against source_text, then report "
        "material_factual_errors, invented_commitments, dropped_critical_holds, and factual_gate."
    )
