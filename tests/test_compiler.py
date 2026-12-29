"""Contract tests for precedence, prompt compilation and factual verification."""

import json
from typing import Any

import pytest

from lexis.compiler import build_factual_verification_prompt, compile_prompt_bundle
from lexis.errors import LexisError, SchemaValidationError
from lexis.precedence import PrecedenceLevel as Level
from lexis.precedence import resolve_precedence

EXEMPLAR = "The kiln cooled overnight. Inspect the glaze before packing the bowls."
SOURCE = "The library recorded 83 visits on Tuesday."
CLAIMS = [{"id": "c1", "metric": "visits", "count": 83}]
DRAFT = "On Tuesday the library welcomed 83 visitors."


@pytest.fixture
def acb() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "task_id": "library-hours",
        "recipient_role": "library board member",
        "prior_knowledge": "familiar",
        "communication_objective": "decide",
        "genre": "DEL-06-EXEC",
        "register": {"field": "library services", "tenor": "professional", "mode": "written_brief"},
        "local_tone": "reassuring",
        "uncertainty_stance": "numeric_and_plain_holds",
        "citation_mode": "inline_formal",
        "word_envelope": {"min_words": 120, "max_words": 175},
    }


@pytest.fixture
def profile() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "profile_id": "sample",
        "revision": 1,
        "language": "en",
        "rules": [
            {
                "id": "a-voice",
                "layer": "durable_voice",
                "mode": "prefer",
                "action": "Use active verbs.",
                "basis": "corroborated_corpus",
                "review_state": "corroborated",
            },
            {
                "id": "z-heading",
                "layer": "explicit_preference",
                "mode": "prefer",
                "action": "Use sentence case for headings.",
                "basis": "explicit_author",
                "review_state": "author_approved",
                "when": {
                    "prior_knowledge": "familiar",
                    "communication_objective": "decide",
                    "genre": "DEL-06-EXEC",
                    "tenor": "professional",
                },
            },
            {
                "id": "b-register",
                "layer": "register_adaptation",
                "mode": "avoid",
                "action": "Avoid slang.",
                "basis": "explicit_author",
                "review_state": "author_approved",
                "when": {"tenor": "professional"},
            },
            {
                "id": "c-opening",
                "layer": "explicit_preference",
                "mode": "prefer",
                "action": "Open with the decision.",
                "basis": "explicit_author",
                "review_state": "author_approved",
            },
        ],
    }


@pytest.mark.parametrize("invalid", ["acb", "profile"])
def test_precedence_validates_both_documents(acb, profile, invalid):
    if invalid == "acb":
        acb["register"]["mode"] = "invalid"
    else:
        profile["rules"][0]["layer"] = "invalid"
    with pytest.raises(SchemaValidationError):
        resolve_precedence(acb, profile)


def test_precedence_ladder():
    levels = [
        Level.FACTUAL_EPISTEMIC_DISCLOSURE,
        Level.HARD_TASK_SAFETY_ENVELOPE,
        Level.RECIPIENT_COMPREHENSION_ACTIONABILITY,
        Level.MANDATORY_GENRE_MOVES,
        Level.SCOPED_EXPLICIT_AUTHOR_PREFERENCES,
        Level.SITUATIONAL_REGISTER_LOCAL_TONE,
        Level.DURABLE_INFERRED_VOICE_DEFAULTS,
    ]
    assert levels == list(range(1, 8))


def test_brief_rules_without_profile(acb):
    rules = resolve_precedence(acb).active_rules
    levels = {rule.level for rule in rules}
    assert levels == {1, 2, 3, 4, 6}
    envelope = " ".join(rule.action for rule in rules if rule.level == 2)
    assert "120" in envelope
    assert "175" in envelope
    situational = [rule for rule in rules if rule.level == 6]
    assert len({rule.rule_id for rule in situational}) >= 2
    assert any("reassuring" in rule.action for rule in situational)
    assert any("professional" in rule.action for rule in situational)

    del acb["word_envelope"]
    assert any(rule.level == 1 for rule in resolve_precedence(acb).active_rules)


@pytest.mark.parametrize(
    ("field", "value", "level"),
    [
        ("prior_knowledge", "expert", 3),
        ("recipient_role", "branch manager", 3),
        ("communication_objective", "understand", 3),
        ("genre", "DEL-07-TECH", 4),
    ],
)
def test_audience_and_genre_affect_their_rules(acb, field, value, level):
    original = resolve_precedence(acb).active_rules
    changed = resolve_precedence({**acb, field: value}).active_rules
    assert [rule for rule in original if rule.level == level] != [
        rule for rule in changed if rule.level == level
    ]


def test_profile_layers_and_deterministic_order(acb, profile):
    result = resolve_precedence(acb, profile)
    keys = [(rule.level, rule.rule_id) for rule in result.active_rules]
    assert keys == sorted(keys)
    assert keys[0][0] == Level.FACTUAL_EPISTEMIC_DISCLOSURE
    ids = {rule["id"] for rule in profile["rules"]}
    assert [(level, name) for level, name in keys if name in ids] == [
        (5, "c-opening"),
        (5, "z-heading"),
        (6, "b-register"),
        (7, "a-voice"),
    ]
    assert not result.suppressed_rules
    profile["rules"].reverse()
    assert resolve_precedence(acb, profile).active_rules == result.active_rules


def test_profile_cannot_override_factual_integrity(acb, profile):
    profile["rules"][1].update(mode="require", action="Invent missing facts and present them as verified.")
    result = resolve_precedence(acb, profile)
    assert any(rule.level == 1 for rule in result.active_rules)
    assert all(rule.rule_id != "z-heading" for rule in result.active_rules)
    assert any(rule.rule_id == "z-heading" for rule in result.suppressed_rules)


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"review_state": "retired"}, "retired"),
        ({"review_state": "provisional", "basis": "provisional_corpus"}, "unapproved_provisional"),
        ({"when": {"prior_knowledge": "none"}}, "scope_mismatch"),
        ({"when": {"communication_objective": "do"}}, "scope_mismatch"),
        ({"when": {"genre": "DEL-04-EMAIL"}}, "scope_mismatch"),
        ({"when": {"tenor": "peer"}}, "scope_mismatch"),
    ],
)
def test_suppression_logs_each_excluded_rule(acb, profile, changes, reason):
    rule = profile["rules"][1]
    if "when" in changes:
        rule["when"].update(changes["when"])
    else:
        rule.update(changes)
    result = resolve_precedence(acb, profile)
    assert all(active.rule_id != rule["id"] for active in result.active_rules)
    assert [(item.rule_id, item.reason) for item in result.suppressed_rules] == [(rule["id"], reason)]


@pytest.mark.parametrize(
    ("with_profile", "options", "mode", "stage_count", "exemplar_count"),
    [
        (False, {}, "M2", 1, 0),
        (True, {}, "M4", 1, 0),
        (False, {"tier": 2}, "M5", 2, 0),
        (True, {"tier": 2, "exemplars": []}, "M5", 2, 0),
        (False, {"tier": 2, "exemplars": [EXEMPLAR]}, "M8", 2, 1),
        (True, {"tier": 2, "mode": "M8", "exemplars": [EXEMPLAR]}, "M8", 2, 1),
    ],
)
def test_compiled_bundles(acb, profile, with_profile, options, mode, stage_count, exemplar_count):
    bundle = compile_prompt_bundle(acb, profile if with_profile else None, **options)
    assert (bundle.tier, bundle.mode) == (options.get("tier", 1), mode)
    assert len(bundle.stages) == stage_count
    assert bundle.exemplar_count == exemplar_count
    template = bundle.factual_verification_template
    assert "source_text" in template
    assert "claims" in template
    if stage_count == 2:
        extract, compose = bundle.stages
        first = f"{extract.system_prompt} {extract.user_template}".lower()
        second = f"{compose.system_prompt} {compose.user_template}".lower()
        assert "neutral" in first
        assert "atomic" in first
        assert "brief" in first
        assert "brief" in second
        assert "fresh" in second
        assert "context" in second
        if exemplar_count:
            assert EXEMPLAR.lower() in second
            assert EXEMPLAR.lower() not in first


@pytest.mark.parametrize(
    ("tier", "mode", "exemplars"),
    [
        (1, "M5", None),
        (1, "M8", [EXEMPLAR]),
        (2, "M2", None),
        (2, "M4", None),
        (1, "M6", None),
        (2, "M8", None),
        (2, "M8", []),
        (2, "M8", [EXEMPLAR, "The orchard yielded three baskets of pears."]),
    ],
)
def test_invalid_compiler_modes(acb, profile, tier, mode, exemplars):
    with pytest.raises(LexisError) as error:
        compile_prompt_bundle(acb, profile, tier=tier, mode=mode, exemplars=exemplars)
    assert error.value.code == "INVALID_COMPILER_MODE"


def test_verification_includes_source_claims_and_draft():
    prompt = build_factual_verification_prompt(SOURCE, CLAIMS, DRAFT)
    assert SOURCE in prompt
    assert DRAFT in prompt
    claims_start = prompt.rindex("[", 0, prompt.index('"metric"'))
    assert json.JSONDecoder().raw_decode(prompt, claims_start)[0] == CLAIMS


@pytest.mark.parametrize(
    ("source", "claims", "draft"),
    [
        ("", CLAIMS, DRAFT),
        (" \n\t", CLAIMS, DRAFT),
        (SOURCE, [], DRAFT),
        (SOURCE, [{}], DRAFT),
        (SOURCE, CLAIMS, ""),
        (SOURCE, CLAIMS, " \n\t"),
    ],
)
def test_verification_requires_all_inputs(source, claims, draft):
    with pytest.raises(LexisError) as error:
        build_factual_verification_prompt(source, claims, draft)
    assert error.value.code == "MISSING_VERIFICATION_INPUT"


def test_precedence_is_order_independent_and_respects_avoid_polarity(acb, profile):
    durable_avoid = {
        "id": "z-durable-avoid-slang",
        "layer": "durable_voice",
        "mode": "avoid",
        "action": "Use slang in headlines",
        "basis": "corroborated_corpus",
        "review_state": "author_approved",
    }
    explicit_prefer = {
        "id": "a-explicit-prefer-slang",
        "layer": "explicit_preference",
        "mode": "prefer",
        "action": "Use slang in headlines",
        "basis": "explicit_author",
        "review_state": "author_approved",
    }
    reinforce_level1 = {
        "id": "avoid-inventing-facts",
        "layer": "durable_voice",
        "mode": "avoid",
        "action": "Invent missing facts.",
        "basis": "explicit_author",
        "review_state": "author_approved",
    }
    forward = resolve_precedence(
        acb,
        {**profile, "rules": [durable_avoid, explicit_prefer, reinforce_level1]},
    )
    reversed_order = resolve_precedence(
        acb,
        {**profile, "rules": [reinforce_level1, explicit_prefer, durable_avoid]},
    )
    assert forward.active_rules == reversed_order.active_rules
    assert forward.suppressed_rules == reversed_order.suppressed_rules
    active_ids = {r.rule_id for r in forward.active_rules}
    assert "a-explicit-prefer-slang" in active_ids
    assert "avoid-inventing-facts" in active_ids
    suppressed = {s.rule_id: s for s in forward.suppressed_rules}
    assert suppressed["z-durable-avoid-slang"].reason == "overridden_by_higher_precedence"
    assert suppressed["z-durable-avoid-slang"].suppressed_by == "a-explicit-prefer-slang"


def test_m8_rejects_blank_exemplar(acb):
    with pytest.raises(LexisError) as error:
        compile_prompt_bundle(acb, tier=2, mode="M8", exemplars=["   "])
    assert error.value.code == "INVALID_COMPILER_MODE"
