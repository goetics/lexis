"""Lowest-complexity-first prompt compiler (Tier-1 M2/M4 default, opt-in Tier-2 M5/M8)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from lexis.precedence import PrecedenceResolution

PromptTier = Literal[1, 2]
PromptMode = Literal["M2", "M4", "M5", "M8"]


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
    raise NotImplementedError


def build_factual_verification_prompt(
    source_text: str,
    claims: list[dict[str, Any]],
    draft_text: str,
) -> str:
    """Build a factual verification prompt supplying BOTH raw source_text and structured claims.

    Raises ``LexisError(code="MISSING_VERIFICATION_INPUT", ...)`` if ``source_text`` or
    ``draft_text`` is empty/whitespace or if ``claims`` is empty.
    """
    raise NotImplementedError
