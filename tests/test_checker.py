"""Behavioral tests for the deterministic draft checks and factual gate."""

from typing import Any

import pytest

from lexis.checker import (
    CheckReport,
    CheckViolation,
    adjudicate_factual_gate,
    check_draft,
    compute_copying_metrics,
    find_missing_critical_numbers,
    strip_file_line_locators,
)
from lexis.errors import SchemaValidationError


@pytest.fixture
def acb() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "task_id": "review",
        "recipient_role": "editor",
        "prior_knowledge": "familiar",
        "communication_objective": "understand",
        "genre": "DEL-02-CONSULT",
        "register": {"field": "reporting", "tenor": "professional", "mode": "written_brief"},
        "local_tone": "direct",
    }


@pytest.fixture
def profile() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "profile_id": "editor",
        "revision": 1,
        "language": "en",
        "rules": [],
        "negative_constraints": [
            {
                "pattern": "leverage",
                "match_type": "literal",
                "scope": "global",
                "exceptions": ["financial leverage"],
            },
            {
                "pattern": r"\bphase\s+\d+\b",
                "match_type": "regex",
                "scope": "global",
                "exceptions": ["phase 2 trial"],
            },
        ],
    }


def assert_error(report: CheckReport) -> None:
    assert report.passed is False
    assert any(violation.severity == "ERROR" for violation in report.violations)


@pytest.mark.parametrize(
    ("locator", "numbers"),
    [
        ("hearsay/parse.py:151", ["151"]),
        ("foo.md:78", ["78"]),
        ("parse.py:111,294", ["111", "294"]),
        (":151", ["151"]),
    ],
)
def test_strip_locators_preserves_surrounding_numbers(locator: str, numbers: list[str]) -> None:
    stripped = strip_file_line_locators(f"Before 15 ({locator}) after 8.")
    assert locator not in stripped
    assert all(number not in stripped for number in numbers)
    assert "Before 15" in stripped
    assert "after 8." in stripped


def test_locator_numbers_never_count_as_evidence() -> None:
    required = ["15", "151", "8", "78", "111", "294"]
    draft = "See parse.py:151, :78 and parse.py:111,294."
    assert find_missing_critical_numbers(draft, required) == tuple(required)
    assert find_missing_critical_numbers(f"{draft} Total 151.", required) == ("15", "8", "78", "111", "294")


@pytest.mark.parametrize(
    ("draft", "required"),
    [
        ("$50", "$5"),
        ("$15", "$5"),
        ("150", "15"),
        ("115", "15"),
        ("150%", "15%"),
        ("-10.720", "-10.72"),
        ("10.72", "-10.72"),
        ("5", "$5"),
        ("15", "15%"),
    ],
)
def test_number_boundaries_and_units(draft: str, required: str) -> None:
    assert find_missing_critical_numbers(draft, [required]) == (required,)


@pytest.mark.parametrize("number", ["$5", "15", "15%", "-10.72"])
def test_exact_number_next_to_punctuation(number: str) -> None:
    assert find_missing_critical_numbers(f"Value ({number}).", [number]) == ()


def test_copying_metrics_without_references() -> None:
    assert compute_copying_metrics("one two three four", []) == (0.0, 0)


def test_copying_metrics_below_four_words() -> None:
    assert compute_copying_metrics("one two three", ["ONE, two three!"]) == (0.0, 3)


@pytest.mark.parametrize("reverse", [False, True])
def test_copying_metrics_take_independent_maxima_across_references(*, reverse: bool) -> None:
    draft = "one two three four five six seven eight"
    references = [
        "ONE, two three four. Gap five six seven EIGHT! Gap two three four five.",
        "two three four five six",
        "unrelated",
    ]
    if reverse:
        references.reverse()
    assert compute_copying_metrics(draft, references) == (3 / 5, 5)


def test_copying_metrics_require_contiguous_words() -> None:
    assert compute_copying_metrics("one two three four five", ["one two gap three four five"]) == (0.0, 3)


@pytest.mark.parametrize(
    "verdict",
    [
        None,
        {"factual_gate": "PASS", "material_factual_errors": 0},
        {
            "factual_gate": "PASS",
            "material_factual_errors": 0,
            "invented_commitments": 0,
            "dropped_critical_holds": 0,
        },
    ],
)
def test_factual_gate_passes_clean_verdicts(verdict: dict[str, Any] | None) -> None:
    assert adjudicate_factual_gate(verdict) == ("PASS", [])


@pytest.mark.parametrize(
    "verdict",
    [
        {"factual_gate": "FAIL", "material_factual_errors": 1},
        {"factual_gate": "PASS", "material_factual_errors": 1},
        {"factual_gate": "PASS", "material_factual_errors": 0, "invented_commitments": 1},
        {"factual_gate": "PASS", "material_factual_errors": 0, "dropped_critical_holds": 1},
    ],
)
def test_factual_failure_blocks_clean_draft(acb: dict[str, Any], verdict: dict[str, Any]) -> None:
    status, violations = adjudicate_factual_gate(verdict)
    assert status == "FAIL"
    assert isinstance(violations, list)
    assert violations
    assert all(isinstance(item, CheckViolation) for item in violations)
    report = check_draft("Review complete.", acb, judge_verdict=verdict)
    assert report.factual_gate == "FAIL"
    assert report.passed is False


def test_contradictory_verdict_has_deterministic_code(acb: dict[str, Any]) -> None:
    verdict = {"factual_gate": "PASS", "material_factual_errors": 1}
    result = adjudicate_factual_gate(verdict)
    assert result == adjudicate_factual_gate(verdict)
    assert any(item.code == "CONTRADICTORY_FACTUAL_VERDICT" for item in result[1])
    report = check_draft("Review complete.", acb, judge_verdict=verdict)
    assert any(item.code == "CONTRADICTORY_FACTUAL_VERDICT" for item in report.violations)


def test_clean_draft_passes(acb: dict[str, Any], profile: dict[str, Any]) -> None:
    report = check_draft("Review complete.", acb, profile=profile)
    assert isinstance(report, CheckReport)
    assert report.passed is True
    assert report.factual_gate == "PASS"
    assert report.word_count == 2
    assert report.violations == ()
    assert (report.max_exemplar_4gram_overlap, report.max_exemplar_lcs_words) == (0.0, 0)


def test_invalid_register_rejected(acb: dict[str, Any]) -> None:
    acb["register"]["mode"] = "invalid"
    with pytest.raises(SchemaValidationError):
        check_draft("Review complete.", acb)


def test_invalid_profile_rejected(acb: dict[str, Any], profile: dict[str, Any]) -> None:
    profile["negative_constraints"][0]["match_type"] = "invalid"
    with pytest.raises(SchemaValidationError):
        check_draft("Review complete.", acb, profile=profile)


@pytest.mark.parametrize(
    "tag", ["[EMPIRICAL]", "[SYNTHETIC-MODEL]", "[INFERENCE]", "[OPEN]", "[VENDOR]", "[THEORETICAL]"]
)
def test_epistemic_tags_depend_on_genre(acb: dict[str, Any], tag: str) -> None:
    draft = f"Finding {tag} pending."
    report = check_draft(draft, acb)
    assert_error(report)
    assert report.leaked_epistemic_tags
    academic = check_draft(draft, {**acb, "genre": "DEL-01-ACAD"})
    assert academic.passed is True
    assert academic.leaked_epistemic_tags == ()


@pytest.mark.parametrize(
    ("draft", "passed"),
    [
        ("Use leverage.", False),
        ("Start phase 3.", False),
        ("Use financial leverage.", True),
        ("Start the phase 2 trial.", True),
        ("Use financial leverage in phase 3.", False),
        ("Review the phase 2 trial and leverage.", False),
    ],
)
def test_negative_constraints_and_exceptions(
    acb: dict[str, Any], profile: dict[str, Any], draft: str, *, passed: bool
) -> None:
    report = check_draft(draft, acb, profile=profile)
    assert report.passed is passed
    if passed:
        assert report.negative_constraint_hits == ()
    else:
        assert_error(report)
        assert len(report.negative_constraint_hits) == 1


def test_missing_number_blocks_passing_verdict(acb: dict[str, Any]) -> None:
    required = ["$5", "151"]
    report = check_draft(
        "Cost $5. See parse.py:151.",
        acb,
        required_numbers=required,
        judge_verdict={"factual_gate": "PASS", "material_factual_errors": 0},
    )
    assert report.factual_gate == "PASS"
    assert report.missing_critical_numbers == ("151",)
    assert_error(report)
    assert check_draft("Cost $5 for 151 items.", acb, required_numbers=required).passed is True


@pytest.mark.parametrize("source", ["exemplars", "contrastive_corrections"])
@pytest.mark.parametrize(
    ("overlap", "words", "passed"),
    [(0.5, 4, True), (0.49, 4, False), (0.5, 3, False)],
)
def test_copying_thresholds_apply_independently_to_each_source(
    acb: dict[str, Any], source: str, overlap: float, words: int, *, passed: bool
) -> None:
    references = {"exemplars": ["unrelated"], "contrastive_corrections": ["unrelated"]}
    references[source].append("one two three four")
    report = check_draft(
        "one two three four five",
        acb,
        **references,
        max_4gram_overlap=overlap,
        max_lcs_words=words,
    )
    assert report.passed is passed
    if not passed:
        assert_error(report)


def test_default_copying_limits(acb: dict[str, Any]) -> None:
    draft = "one two three four five six seven eight nine"
    assert_error(check_draft(draft, acb, exemplars=["one two three four"]))
    assert_error(check_draft(draft, acb, contrastive_corrections=[draft], max_4gram_overlap=1.0))


@pytest.mark.parametrize(("count", "passed"), [(1, False), (2, True), (3, True), (4, False)])
def test_inclusive_word_envelope(acb: dict[str, Any], count: int, *, passed: bool) -> None:
    acb["word_envelope"] = {"min_words": 2, "max_words": 3}
    report = check_draft(" ".join(["word"] * count), acb)
    assert report.word_count == count
    assert report.passed is passed
    if not passed:
        assert_error(report)


@pytest.mark.parametrize(
    "path",
    [
        "/home/example/report.md",
        "/Users/example/report.md",
        r"C:\Users\example\report.md",
        "file:///reports/report.md",
    ],
)
def test_machine_local_paths_block_release(acb: dict[str, Any], path: str) -> None:
    report = check_draft(f"See {path} for details.", acb)
    assert report.leaked_local_paths
    assert_error(report)


def test_comma_grouped_numbers_and_column_locators_do_not_false_match() -> None:
    assert find_missing_critical_numbers("Budget is $1,500.", ["$1", "500"]) == ("$1", "500")
    assert find_missing_critical_numbers("See parse.py:151:15.", ["15"]) == ("15",)


@pytest.mark.parametrize(
    "verdict",
    [
        {"factual_gate": "PASS"},
        {"factual_gate": "PASS", "material_factual_errors": -1},
        {"factual_gate": "PASS", "material_factual_errors": None},
        {"factual_gate": "PASS", "material_factual_errors": False},
    ],
)
def test_factual_gate_rejects_missing_or_invalid_error_counts(verdict: dict[str, Any]) -> None:
    status, violations = adjudicate_factual_gate(verdict)
    assert status == "FAIL"
    assert any(v.code == "CONTRADICTORY_FACTUAL_VERDICT" for v in violations)


def test_public_urls_and_pragmatic_review_constraints_pass(
    acb: dict[str, Any], profile: dict[str, Any]
) -> None:
    profile["negative_constraints"].append(
        {
            "pattern": "[unbalanced prose guidance",
            "match_type": "pragmatic_review",
            "scope": "global",
            "exceptions": [],
        }
    )
    report = check_draft(
        "See https://docs.example.com/users/guide/intro for details.",
        acb,
        profile=profile,
    )
    assert report.leaked_local_paths == ()
    assert report.passed is True
