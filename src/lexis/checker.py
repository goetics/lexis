"""Deterministic pre-release checker and binary hard factual gate adjudicator."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

FactualGateStatus = Literal["PASS", "FAIL"]


@dataclass(frozen=True)
class CheckViolation:
    """Single deterministic check failure."""

    code: str
    severity: Literal["ERROR", "WARNING"]
    message: str
    details: dict[str, Any]


@dataclass(frozen=True)
class CheckReport:
    """Complete deterministic pre-release check outcome."""

    passed: bool
    factual_gate: FactualGateStatus
    word_count: int
    leaked_epistemic_tags: tuple[str, ...]
    negative_constraint_hits: tuple[str, ...]
    missing_critical_numbers: tuple[str, ...]
    max_exemplar_4gram_overlap: float
    max_exemplar_lcs_words: int
    leaked_local_paths: tuple[str, ...]
    violations: tuple[CheckViolation, ...]


def strip_file_line_locators(text: str) -> str:
    """Strip ``file:line`` and standalone ``:line`` locators before numeric matching."""
    raise NotImplementedError


def find_missing_critical_numbers(draft_text: str, required_numbers: list[str]) -> tuple[str, ...]:
    """Return required numbers/units absent from ``draft_text`` using boundary-safe non-locator matching.

    Must strip ``file:line`` locators first so ``:151`` never matches ``15``, and enforce token/digit
    boundaries so ``$50`` never matches ``$5`` and ``150`` never matches ``15``.
    """
    raise NotImplementedError


def compute_copying_metrics(draft_text: str, reference_texts: list[str]) -> tuple[float, int]:
    """Return ``(max_4gram_containment, max_lcs_words)`` across ALL ``reference_texts``."""
    raise NotImplementedError


def adjudicate_factual_gate(judge_verdict: dict[str, Any] | None) -> tuple[FactualGateStatus, list[CheckViolation]]:
    """Enforce the binary per-output hard factual gate invariant.

    - If ``judge_verdict`` is None, returns ``("PASS", [])`` (no judge verdict supplied).
    - ``factual_gate == "PASS"`` REQUIRES ``material_factual_errors == 0`` (and zero invented
      commitments / dropped critical holds if present). Any verdict claiming ``PASS`` with
      ``material_factual_errors > 0`` is deterministically adjudicated as ``"FAIL"`` with a
      ``CONTRADICTORY_FACTUAL_VERDICT`` violation.
    """
    raise NotImplementedError


def check_draft(
    draft_text: str,
    acb: dict[str, Any],
    *,
    profile: dict[str, Any] | None = None,
    required_numbers: list[str] | None = None,
    exemplars: list[str] | None = None,
    contrastive_corrections: list[str] | None = None,
    judge_verdict: dict[str, Any] | None = None,
    max_4gram_overlap: float = 0.02,
    max_lcs_words: int = 8,
) -> CheckReport:
    """Run all deterministic pre-release checks against ``draft_text``."""
    raise NotImplementedError
