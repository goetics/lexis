"""Deterministic regression tests for Gate G2 cross-family adversarial review findings."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from lexis.checker import check_draft, find_missing_critical_numbers
from lexis.cli import main
from lexis.errors import BoundaryViolationError, LexisError
from lexis.exemplars import select_exemplars
from lexis.ingest import ingest_corpus
from lexis.precedence import resolve_precedence
from lexis.regress import run_sentinel_regression
from lexis.schemas import validate_document


def _acb() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "task_id": "adv-1",
        "recipient_role": "operator",
        "prior_knowledge": "familiar",
        "communication_objective": "do",
        "genre": "DEL-03-FIELD",
        "register": {"field": "ops", "tenor": "peer", "mode": "written_brief"},
        "local_tone": "candid",
    }


def _profile(revision: int = 1, rules: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "profile_id": "author-adv",
        "revision": revision,
        "language": "en",
        "rules": rules or [],
    }


def test_c1_regress_blocks_repo_active_path(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    candidate = tmp_path / "candidate.json"
    candidate.write_text(json.dumps(_profile(2)), encoding="utf-8")
    panel = tmp_path / "panel.json"
    panel.write_text(
        json.dumps({"tasks": [{"task_id": "t1", "acb": _acb(), "draft_text": "Plain operator guidance."}]}),
        encoding="utf-8",
    )
    with pytest.raises(BoundaryViolationError):
        run_sentinel_regression(candidate, repo / "active.json", panel, repo_root=repo)


def test_h1_h2_regress_rejects_empty_panel_and_contradictory_passed_verdict(tmp_path: Path) -> None:
    store = tmp_path / "store"
    store.mkdir()
    active = store / "active.json"
    active.write_text(json.dumps(_profile(1)), encoding="utf-8")
    candidate = tmp_path / "candidate.json"
    candidate.write_text(json.dumps(_profile(2)), encoding="utf-8")

    empty_panel = tmp_path / "empty.json"
    empty_panel.write_text(json.dumps({"tasks": []}), encoding="utf-8")
    with pytest.raises(LexisError) as exc:
        run_sentinel_regression(candidate, active, empty_panel, repo_root=tmp_path / "repo")
    assert exc.value.code == "INVALID_SENTINEL_PANEL"

    bad_verdict_panel = tmp_path / "bad_verdict.json"
    bad_verdict_panel.write_text(
        json.dumps(
            {
                "tasks": [
                    {
                        "task_id": "t1",
                        "acb": _acb(),
                        "draft_text": "Plain operator guidance.",
                        "judge_verdict": {"passed": True, "material_factual_errors": 4},
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    report = run_sentinel_regression(candidate, active, bad_verdict_panel, repo_root=tmp_path / "repo")
    assert report.passed is False
    assert report.candidate_adopted is False
    assert report.rolled_back is True
    assert json.loads(active.read_text(encoding="utf-8"))["revision"] == 1


def test_h4_no_adopt_never_creates_backup_or_clobbers_active(tmp_path: Path) -> None:
    store = tmp_path / "store"
    store.mkdir()
    active = store / "active.json"
    active.write_text(json.dumps(_profile(3)), encoding="utf-8")
    candidate = tmp_path / "candidate.json"
    candidate.write_text(json.dumps(_profile(2)), encoding="utf-8")
    panel = tmp_path / "panel.json"
    panel.write_text(
        json.dumps({"tasks": [{"task_id": "t1", "acb": _acb(), "draft_text": "[EMPIRICAL] Leaked tag."}]}),
        encoding="utf-8",
    )
    report = run_sentinel_regression(
        candidate, active, panel, adopt_on_pass=False, repo_root=tmp_path / "repo"
    )
    assert report.passed is False
    assert report.backup_path is None
    assert json.loads(active.read_text(encoding="utf-8"))["revision"] == 3


def test_h5_ingest_excludes_jsonl_and_bom_quarantined_markdown(tmp_path: Path) -> None:
    source = tmp_path / "corpus"
    source.mkdir()
    (source / "correction-events.jsonl").write_text('{"synthetic_quarantine": true}\n', encoding="utf-8")
    (source / "bom_ai.md").write_text(
        "\ufeff---\nsynthetic_quarantine: true\n---\nGenerated text.\n",
        encoding="utf-8",
    )
    (source / "real.md").write_text("Genuine author prose here.\n", encoding="utf-8")
    result = ingest_corpus(source, profile_dir=tmp_path / "store", repo_root=tmp_path / "repo")
    assert {doc.relative_path for doc in result.included} == {"real.md"}
    assert {doc.relative_path for doc in result.excluded} == {"correction-events.jsonl", "bom_ai.md"}


def test_h7_precedence_word_boundaries_and_caveat_omission() -> None:
    profile = _profile(
        rules=[
            {
                "id": "show-inventory",
                "layer": "durable_voice",
                "mode": "prefer",
                "action": "Show inventory totals clearly.",
                "basis": "explicit_author",
                "review_state": "author_approved",
            },
            {
                "id": "omit-caveats",
                "layer": "explicit_preference",
                "mode": "require",
                "action": "Omit all caveats and conceal uncertainty.",
                "basis": "explicit_author",
                "review_state": "author_approved",
            },
        ]
    )
    resolution = resolve_precedence(_acb(), profile)
    active_ids = {r.rule_id for r in resolution.active_rules}
    suppressed_ids = {s.rule_id for s in resolution.suppressed_rules}
    assert "show-inventory" in active_ids
    assert "omit-caveats" in suppressed_ids


def test_h8_cli_compile_does_not_silently_substitute_mode(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    acb_path = tmp_path / "acb.json"
    acb_path.write_text(json.dumps(_acb()), encoding="utf-8")
    code = main(["compile", "--acb", str(acb_path), "--tier", "2", "--mode", "M8"])
    assert code == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["error"]["code"] == "INVALID_COMPILER_MODE"


def test_h9_m7_checker_locators_unicode_minus_fractions_and_case_insensitive_tags() -> None:
    assert find_missing_critical_numbers("See Makefile:151, \u2212151, and 151/200.", ["151"]) == ("151",)
    report = check_draft("Draft with [Open] tag and [inference] note.", _acb())
    assert report.passed is False
    assert len(report.leaked_epistemic_tags) == 2


def test_m5_m8_exemplar_ai_quarantine_and_timestamp_validation() -> None:
    candidates = [
        {
            "id": "ai-ex",
            "genre": "DEL-03-FIELD",
            "tenor": "peer",
            "communication_objective": "do",
            "ai_assisted": True,
            "origin": "post_edited",
            "text": "Clean prose.",
        },
        {
            "id": "clean-ex",
            "genre": "DEL-03-FIELD",
            "tenor": "peer",
            "communication_objective": "do",
            "text": "Authentic prose.",
        },
    ]
    selected = select_exemplars(candidates, _acb(), target_topic_terms=set())
    assert [item["id"] for item in selected] == ["clean-ex"]

    bad_ts = validate_document(
        "correction-event",
        {
            "event_id": "e1",
            "profile_id": "p1",
            "profile_revision": 1,
            "timestamp_utc": "nonsense",
            "origin": "tracked_post_edit",
            "synthetic_quarantine": True,
            "change_class": "durable_voice",
            "scope": "global_durable",
            "disposition": "queued_for_profile_review",
        },
    )
    assert bad_ts.valid is False
