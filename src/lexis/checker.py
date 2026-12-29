"""Deterministic pre-release checker and binary hard factual gate adjudicator."""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any, Literal

from lexis.schemas import validate_document_or_raise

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


_LOCATOR = re.compile(
    r"(?:[\w./\\-]+\.[\w-]+|(?:Makefile|Dockerfile|Jenkinsfile|Vagrantfile|Procfile|Gemfile|Rakefile)|(?<!\w)):\d+(?:[:,-]\d+)*"
)
_EPISTEMIC_TAG = re.compile(
    r"\[(?:EMPIRICAL|SYNTHETIC-MODEL|INFERENCE|OPEN|VENDOR|THEORETICAL)\]",
    re.IGNORECASE,
)
_LOCAL_PATH = re.compile(
    r"(?:(?<![\w.])/(?:home|Users)/[^/\s<>\"']+(?:/[^\s<>\"']*)?|C:\\Users\\[^\s<>\"']*|file:///[^\s<>\"']*)",
    re.IGNORECASE,
)


def strip_file_line_locators(text: str) -> str:
    """Strip ``file:line`` and standalone ``:line`` locators before numeric matching."""
    return _LOCATOR.sub(" ", text)


def find_missing_critical_numbers(draft_text: str, required_numbers: list[str]) -> tuple[str, ...]:
    """Return required numbers/units absent from ``draft_text`` using boundary-safe non-locator matching.

    Must strip ``file:line`` locators first so ``:151`` never matches ``15``, and enforce token/digit
    boundaries so ``$50`` never matches ``$5`` and ``150`` never matches ``15``.
    """
    text = strip_file_line_locators(draft_text)
    return tuple(
        number
        for number in required_numbers
        if not re.search(rf"(?<![\w$€£¥.\-\u2212/])(?<!\d,){re.escape(number)}(?![\w%/]|\.\d|,\d)", text)
    )


def compute_copying_metrics(draft_text: str, reference_texts: list[str]) -> tuple[float, int]:
    """Return ``(max_4gram_containment, max_lcs_words)`` across ALL ``reference_texts``."""
    draft = re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)?", draft_text.lower())
    draft_grams = [tuple(draft[i : i + 4]) for i in range(len(draft) - 3)]
    max_overlap = 0.0
    max_lcs = 0
    for reference in reference_texts:
        words = re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)?", reference.lower())
        if draft_grams:
            ref_grams = {tuple(words[i : i + 4]) for i in range(len(words) - 3)}
            overlap = sum(gram in ref_grams for gram in draft_grams) / len(draft_grams)
            max_overlap = max(max_overlap, overlap)
        match = SequenceMatcher(None, draft, words, autojunk=False).find_longest_match()
        max_lcs = max(max_lcs, match.size)
    return max_overlap, max_lcs


def _is_zero_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value == 0


def adjudicate_factual_gate(
    judge_verdict: dict[str, Any] | None,
) -> tuple[FactualGateStatus, list[CheckViolation]]:
    """Enforce the binary per-output hard factual gate invariant.

    - If ``judge_verdict`` is None, returns ``("PASS", [])`` (no judge verdict supplied).
    - ``factual_gate == "PASS"`` REQUIRES ``material_factual_errors == 0`` (and zero invented
      commitments / dropped critical holds if present). Any verdict claiming ``PASS`` with
      missing, non-zero, or non-integer error counts is deterministically adjudicated as
      ``"FAIL"`` with a ``CONTRADICTORY_FACTUAL_VERDICT`` violation.
    """
    if judge_verdict is None:
        return "PASS", []

    reported = judge_verdict.get("factual_gate")
    errors = judge_verdict.get("material_factual_errors")
    invented = judge_verdict.get("invented_commitments", 0)
    dropped_holds = judge_verdict.get("dropped_critical_holds", 0)
    has_clean_counts = (
        "material_factual_errors" in judge_verdict
        and _is_zero_int(errors)
        and _is_zero_int(invented)
        and _is_zero_int(dropped_holds)
    )
    if reported == "PASS" and has_clean_counts:
        return "PASS", []

    code = "CONTRADICTORY_FACTUAL_VERDICT" if reported == "PASS" else "FACTUAL_GATE_FAILED"
    return "FAIL", [
        CheckViolation(
            code,
            "ERROR",
            "The judge verdict failed the factual gate.",
            {
                "factual_gate": reported,
                "material_factual_errors": errors,
                "invented_commitments": invented,
                "dropped_critical_holds": dropped_holds,
            },
        )
    ]


def _negative_constraint_hits(text: str, constraints: list[dict[str, Any]]) -> tuple[str, ...]:
    hits = []
    for constraint in constraints:
        kind = constraint["match_type"]
        if kind == "pragmatic_review":
            continue
        pattern = constraint["pattern"]
        expression = re.escape(pattern) if kind == "literal" else pattern
        exceptions = [
            match.span()
            for exception in constraint["exceptions"]
            if exception
            for match in re.finditer(re.escape(exception), text, re.IGNORECASE)
        ]
        for match in re.finditer(expression, text, re.IGNORECASE):
            if not any(start <= match.start() and match.end() <= end for start, end in exceptions):
                hits.append(pattern)
                break
    return tuple(hits)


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
    validate_document_or_raise("acb", acb)
    if profile is not None:
        validate_document_or_raise("voice-profile", profile)

    violations: list[CheckViolation] = []
    tags = () if acb["genre"] == "DEL-01-ACAD" else tuple(_EPISTEMIC_TAG.findall(draft_text))
    if tags:
        violations.append(
            CheckViolation(
                "EPISTEMIC_TAG_LEAKAGE", "ERROR", "Epistemic tags leaked into the draft.", {"tags": tags}
            )
        )

    hits = _negative_constraint_hits(draft_text, (profile or {}).get("negative_constraints", []))
    if hits:
        violations.append(
            CheckViolation(
                "NEGATIVE_CONSTRAINT_VIOLATION",
                "ERROR",
                "The draft violates negative constraints.",
                {"patterns": hits},
            )
        )

    missing = find_missing_critical_numbers(draft_text, required_numbers or [])
    if missing:
        violations.append(
            CheckViolation(
                "MISSING_CRITICAL_NUMBERS", "ERROR", "Critical numbers are missing.", {"numbers": missing}
            )
        )

    references = list(exemplars or []) + list(contrastive_corrections or [])
    overlap, lcs = compute_copying_metrics(draft_text, references)
    if overlap > max_4gram_overlap or lcs > max_lcs_words:
        violations.append(
            CheckViolation(
                "EXEMPLAR_COPYING_EXCEEDED",
                "ERROR",
                "Copying exceeds the allowed limits.",
                {"4gram_overlap": overlap, "lcs_words": lcs},
            )
        )

    word_count = len(re.findall(r"\b\w+(?:['-]\w+)*\b", draft_text))
    envelope = acb.get("word_envelope")
    if envelope is not None and not envelope["min_words"] <= word_count <= envelope["max_words"]:
        violations.append(
            CheckViolation(
                "WORD_ENVELOPE_VIOLATION",
                "ERROR",
                "Word count is outside the requested range.",
                {"word_count": word_count, **envelope},
            )
        )

    paths = tuple(path.rstrip(".,;:!?)]}") for path in _LOCAL_PATH.findall(draft_text))
    if paths:
        violations.append(
            CheckViolation(
                "LOCAL_PATH_LEAKAGE", "ERROR", "Machine-local paths leaked into the draft.", {"paths": paths}
            )
        )

    factual_gate, gate_violations = adjudicate_factual_gate(judge_verdict)
    violations.extend(gate_violations)
    return CheckReport(
        passed=factual_gate == "PASS" and not any(v.severity == "ERROR" for v in violations),
        factual_gate=factual_gate,
        word_count=word_count,
        leaked_epistemic_tags=tags,
        negative_constraint_hits=hits,
        missing_critical_numbers=missing,
        max_exemplar_4gram_overlap=overlap,
        max_exemplar_lcs_words=lcs,
        leaked_local_paths=paths,
        violations=tuple(violations),
    )
