"""Public schema and runtime validation contracts."""

import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from lexis.errors import SchemaValidationError
from lexis.schemas import (
    SchemaKind,
    ValidationIssue,
    ValidationResult,
    load_schema,
    validate_document,
    validate_document_or_raise,
    validate_file,
)

Document = dict[str, Any]
KINDS = ("acb", "voice-profile", "correction-event")
ACB = {
    "schema_version": 1,
    "task_id": "t",
    "recipient_role": "editor",
    "prior_knowledge": "familiar",
    "communication_objective": "decide",
    "genre": "DEL-04-EMAIL",
    "register": {"field": "publishing", "tenor": "peer", "mode": "written_brief"},
    "local_tone": "direct",
}
PROFILE = {
    "schema_version": 1,
    "profile_id": "p",
    "revision": 1,
    "language": "en",
    "rules": [],
}
RULE = {
    "id": "r",
    "layer": "durable_voice",
    "mode": "prefer",
    "action": "Use active verbs",
    "basis": "explicit_author",
    "review_state": "author_approved",
}
CONSTRAINT = {
    "pattern": "very",
    "match_type": "literal",
    "scope": "global",
    "exceptions": [],
}
EVENT = {
    "event_id": "e",
    "profile_id": "p",
    "profile_revision": 1,
    "timestamp_utc": "2026-01-01T00:00:00Z",
    "origin": "tracked_post_edit",
    "synthetic_quarantine": True,
    "change_class": "durable_voice",
    "scope": "global_durable",
    "disposition": "promoted_to_profile",
}
MINIMAL = {
    "acb": ACB,
    "voice-profile": PROFILE,
    "correction-event": {
        **EVENT,
        "change_class": "factual_or_caveat_repair",
        "scope": "this_draft_only",
        "disposition": "applied_local",
    },
}
FULL = {
    "acb": {
        **ACB,
        "speech_act": "request",
        "decision_context": "Approve the draft",
        "uncertainty_stance": "numeric_and_plain_holds",
        "citation_mode": "inline_formal",
        "word_envelope": {"min_words": 10, "max_words": 20},
        "assumed_defaults": [],
    },
    "voice-profile": {
        **PROFILE,
        "rules": [
            {
                **RULE,
                "when": {
                    "prior_knowledge": "expert",
                    "communication_objective": "understand",
                    "genre": "DEL-07-TECH",
                    "tenor": "professional",
                },
                "exceptions": [],
                "evidence_refs": ["sample-1"],
                "counterexample_refs": ["sample-2"],
            }
        ],
        "negative_constraints": [{**CONSTRAINT, "replacement": ""}],
        "coverage_gaps": [],
    },
    # The event contract lists only required fields.
    "correction-event": EVENT,
}


def assert_valid(kind: SchemaKind, data: Document) -> None:
    assert validate_document(kind, data) == ValidationResult(valid=True, kind=kind)
    validate_document_or_raise(kind, data)


def assert_invalid(kind: SchemaKind, data: Document) -> None:
    result = validate_document(kind, data)
    assert result.valid is False
    assert result.kind == kind
    assert isinstance(result.issues, tuple)
    assert result.issues
    assert all(isinstance(issue, ValidationIssue) for issue in result.issues)
    with pytest.raises(SchemaValidationError) as error:
        validate_document_or_raise(kind, data)
    assert error.value.code
    assert isinstance(error.value.details, dict)


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("documents", [MINIMAL, FULL], ids=["minimal", "full"])
def test_valid_document(kind: SchemaKind, documents: dict[str, Document]) -> None:
    assert_valid(kind, documents[kind])


@pytest.mark.parametrize("kind", KINDS)
def test_closed_schema(kind: SchemaKind) -> None:
    schema = load_schema(kind)
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert schema["additionalProperties"] is False
    Draft202012Validator.check_schema(schema)
    assert_invalid(kind, {**MINIMAL[kind], "unexpected": True})


@pytest.mark.parametrize("kind", KINDS)
def test_required_fields(kind: SchemaKind) -> None:
    for field in MINIMAL[kind]:
        data = MINIMAL[kind].copy()
        del data[field]
        assert_invalid(kind, data)


@pytest.mark.parametrize(
    ("field", "values"),
    [
        ("prior_knowledge", ["none", "familiar", "expert"]),
        ("communication_objective", ["understand", "decide", "feel", "do"]),
        (
            "genre",
            [
                "DEL-01-ACAD",
                "DEL-02-CONSULT",
                "DEL-03-FIELD",
                "DEL-04-EMAIL",
                "DEL-05-ACTION",
                "DEL-06-EXEC",
                "DEL-07-TECH",
                "other",
            ],
        ),
        ("tenor", ["intimate", "peer", "professional", "formal", "public"]),
    ],
)
def test_shared_enums(field: str, values: list[str]) -> None:
    acb = Draft202012Validator(load_schema("acb"))
    profile = Draft202012Validator(load_schema("voice-profile"))
    for value in [*values, "unknown"]:
        condition = {field: value}
        brief = {**ACB, **condition}
        if field == "tenor":
            brief = {**ACB, "register": {**ACB["register"], **condition}}
        voice = {**PROFILE, "rules": [{**RULE, "when": condition}]}
        assert acb.is_valid(brief) == (value in values), value
        assert profile.is_valid(voice) == (value in values), value
        if value not in values:
            assert_invalid("acb", brief)
            assert_invalid("voice-profile", voice)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("register", {**ACB["register"], "unexpected": True}),
        ("word_envelope", {"min_words": 1, "max_words": 2, "unexpected": True}),
        ("word_envelope", {"min_words": 0, "max_words": 1}),
        ("word_envelope", {"min_words": 1, "max_words": 0}),
        ("word_envelope", {"min_words": 2, "max_words": 1}),
        ("word_envelope", {"min_words": 2.0, "max_words": 1}),
        ("word_envelope", {"min_words": 2, "max_words": 1.0}),
        ("word_envelope", {"min_words": 2.0, "max_words": 1.0}),
    ],
)
def test_invalid_acb(field: str, value: Document) -> None:
    assert_invalid("acb", {**ACB, field: value})


def test_single_word_envelope() -> None:
    assert_valid("acb", {**ACB, "word_envelope": {"min_words": 1, "max_words": 1}})
    assert_valid("acb", {**ACB, "word_envelope": {"min_words": 2.0, "max_words": 2.0}})


@pytest.mark.parametrize("field", ["layer", "mode", "basis", "review_state"])
def test_invalid_rule_enum(field: str) -> None:
    assert_invalid("voice-profile", {**PROFILE, "rules": [{**RULE, field: "unknown"}]})


def test_invalid_profile() -> None:
    assert_invalid("voice-profile", {**PROFILE, "revision": 0})
    constraint = {**CONSTRAINT, "match_type": "unknown"}
    assert_invalid("voice-profile", {**PROFILE, "negative_constraints": [constraint]})


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("profile_revision", 0),
        ("synthetic_quarantine", False),
        ("origin", "unknown"),
        ("change_class", "unknown"),
        ("scope", "unknown"),
        ("disposition", "unknown"),
        ("change_class", "factual_or_caveat_repair"),
        ("scope", "this_draft_only"),
    ],
)
def test_invalid_event(field: str, value: object) -> None:
    data = {**EVENT, field: value}
    if field in {"synthetic_quarantine", "change_class", "scope"}:
        assert not Draft202012Validator(load_schema("correction-event")).is_valid(data)
    assert_invalid("correction-event", data)


@pytest.mark.parametrize("kind", KINDS)
def test_validate_file(tmp_path: Path, kind: SchemaKind) -> None:
    path = tmp_path / "document.json"
    path.write_text(json.dumps(FULL[kind]), encoding="utf-8")
    assert validate_file(kind, path) == ValidationResult(valid=True, kind=kind)
    path.write_text(json.dumps({**FULL[kind], "unexpected": True}), encoding="utf-8")
    assert validate_file(kind, path).valid is False


def test_malformed_json(tmp_path: Path) -> None:
    path = tmp_path / "broken.json"
    path.write_text("{", encoding="utf-8")
    try:
        result = validate_file("acb", path)
    except (json.JSONDecodeError, SchemaValidationError):
        return
    assert result.valid is False
