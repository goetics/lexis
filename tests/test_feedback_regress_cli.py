"""REQ-08 contract tests for quarantine, feedback, sentinel regression, and the CLI."""

import json
from pathlib import Path
from typing import Any

import pytest

from lexis import cli
from lexis.errors import BoundaryViolationError, QuarantineViolationError, SchemaValidationError
from lexis.feedback import record_feedback_event, reject_synthetic_corpus_ingestion
from lexis.regress import run_sentinel_regression


def _event(**changes: Any) -> dict[str, Any]:
    return {
        "event_id": "edit-1",
        "profile_id": "sample",
        "profile_revision": 1,
        "timestamp_utc": "2026-01-02T03:04:05Z",
        "origin": "tracked_post_edit",
        "synthetic_quarantine": True,
        "change_class": "durable_voice",
        "scope": "global_durable",
        "disposition": "promoted_to_profile",
        **changes,
    }


def _profile(revision: int) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "profile_id": "sample",
        "revision": revision,
        "language": "en",
        "rules": [],
    }


def _acb(task_id: str = "stock") -> dict[str, Any]:
    return {
        "schema_version": 1,
        "task_id": task_id,
        "recipient_role": "warehouse supervisor",
        "prior_knowledge": "familiar",
        "communication_objective": "understand",
        "genre": "DEL-04-EMAIL",
        "register": {"field": "inventory", "tenor": "professional", "mode": "email_message"},
        "local_tone": "direct",
    }


def _write(path: Path, document: dict[str, Any]) -> str:
    path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    return str(path)


@pytest.mark.parametrize(
    "marker",
    [
        {"synthetic_quarantine": True},
        {"ai_assisted": True},
        {"origin": "tracked_post_edit"},
        {"origin": "llm_generated"},
        {"origin": "post_edited"},
    ],
)
def test_each_marker_excludes_record_from_authentic_corpus(marker: dict[str, Any]) -> None:
    with pytest.raises(QuarantineViolationError):
        reject_synthetic_corpus_ingestion({"text": "Stock arrived.", **marker})


@pytest.mark.parametrize(
    "record",
    [
        {"text": "Stock arrived."},
        {"origin": "explicit_author_instruction", "ai_assisted": False, "synthetic_quarantine": False},
        {"ai_assisted": 1, "synthetic_quarantine": "true"},
    ],
)
def test_only_explicit_true_flags_trigger_quarantine(record: dict[str, Any]) -> None:
    assert reject_synthetic_corpus_ingestion(record) is None


def test_feedback_appends_one_json_line_per_event(tmp_path: Path) -> None:
    store = tmp_path / "private"
    log = store / "correction-events.jsonl"
    first = _event(before_span="One\nTwo", after_span="One — two")
    second = _event(
        event_id="edit-2",
        change_class="factual_or_caveat_repair",
        scope="this_draft_only",
        disposition="applied_local",
    )
    assert record_feedback_event(store, first) == log
    original = log.read_bytes()
    assert original.endswith(b"\n")
    assert record_feedback_event(store, second) == log
    assert log.read_bytes().startswith(original)
    assert [json.loads(line) for line in log.read_bytes().splitlines()] == [first, second]


def test_feedback_rejects_nested_repo_store(tmp_path: Path) -> None:
    store = tmp_path / "nested" / "private"
    with pytest.raises(BoundaryViolationError):
        record_feedback_event(store, _event(), repo_root=tmp_path)
    assert not (store / "correction-events.jsonl").exists()


@pytest.mark.parametrize(
    ("event", "error"),
    [
        (_event(synthetic_quarantine=False), QuarantineViolationError),
        (_event(synthetic_quarantine=1), QuarantineViolationError),
        (_event(synthetic_quarantine=None), QuarantineViolationError),
        (_event(profile_revision=0), SchemaValidationError),
        (_event(change_class="factual_or_caveat_repair"), SchemaValidationError),
        (_event(scope="this_draft_only"), SchemaValidationError),
    ],
)
def test_rejected_feedback_preserves_log(
    tmp_path: Path, event: dict[str, Any], error: type[Exception]
) -> None:
    log = tmp_path / "correction-events.jsonl"
    original = json.dumps(_event(event_id="prior")).encode() + b"\n"
    log.write_bytes(original)
    with pytest.raises(error):
        record_feedback_event(tmp_path, event)
    assert log.read_bytes() == original


def test_feedback_requires_quarantine_key(tmp_path: Path) -> None:
    event = _event()
    del event["synthetic_quarantine"]
    with pytest.raises(QuarantineViolationError):
        record_feedback_event(tmp_path, event)
    assert not (tmp_path / "correction-events.jsonl").exists()


def _panel(tmp_path: Path, *, regress: bool) -> tuple[Path, Path, Path]:
    candidate = tmp_path / "candidate.json"
    active = tmp_path / "active.json"
    panel = tmp_path / "panel.json"
    _write(candidate, _profile(2))
    active.write_bytes(json.dumps(_profile(1)).encode() + b"\r\n")
    tasks = [
        {
            "task_id": task_id,
            "acb": _acb(task_id),
            "draft_text": "The warehouse received 12 boxes.",
            "required_numbers": [number],
            "exemplars": [],
            "contrastive_corrections": [],
            "judge_verdict": {"passed": True, "violation_codes": []},
        }
        for task_id, number in [("first", 12), ("middle", 37 if regress else 12), ("last", 12)]
    ]
    _write(panel, {"tasks": tasks})
    return candidate, active, panel


def test_passing_panel_atomically_adopts_candidate_by_default(tmp_path: Path) -> None:
    candidate, active, panel = _panel(tmp_path, regress=False)
    original = active.read_bytes()
    with active.open("rb") as prior:
        report = run_sentinel_regression(candidate, active, panel)
        assert prior.read() == original
    assert report.passed
    assert report.candidate_adopted
    assert not report.rolled_back
    assert report.active_profile_path == active
    assert {outcome.task_id for outcome in report.outcomes} == {"first", "middle", "last"}
    assert all(outcome.passed for outcome in report.outcomes)
    assert active.read_bytes() == candidate.read_bytes()


def test_passing_panel_can_run_without_adoption(tmp_path: Path) -> None:
    candidate, active, panel = _panel(tmp_path, regress=False)
    original = active.read_bytes()
    report = run_sentinel_regression(candidate, active, panel, adopt_on_pass=False)
    assert report.passed
    assert not report.candidate_adopted
    assert not report.rolled_back
    assert active.read_bytes() == original


def test_failed_task_rolls_back_and_remaining_tasks_still_run(tmp_path: Path) -> None:
    candidate, active, panel = _panel(tmp_path, regress=True)
    original = active.read_bytes()
    report = run_sentinel_regression(candidate, active, panel)
    assert not report.passed
    assert not report.candidate_adopted
    assert report.rolled_back
    assert active.read_bytes() == original
    assert len(report.outcomes) == 3
    outcomes = {outcome.task_id: outcome for outcome in report.outcomes}
    assert outcomes["first"].passed
    assert outcomes["last"].passed
    assert not outcomes["middle"].passed
    assert outcomes["middle"].violation_codes
    assert all(outcomes["middle"].violation_codes)


def test_invalid_candidate_leaves_active_untouched(tmp_path: Path) -> None:
    candidate, active, panel = _panel(tmp_path, regress=False)
    _write(candidate, _profile(0))
    original = active.read_bytes()
    with pytest.raises(SchemaValidationError):
        run_sentinel_regression(candidate, active, panel)
    assert active.read_bytes() == original


def _cli(capsys: pytest.CaptureFixture[str], expected: int, *argv: str) -> None:
    assert cli.main(list(argv)) == expected
    json.loads(capsys.readouterr().out)


@pytest.mark.parametrize(
    ("kind", "valid", "invalid"),
    [
        ("acb", _acb(), {**_acb(), "genre": "email"}),
        ("voice-profile", _profile(1), _profile(0)),
        ("correction-event", _event(), _event(scope="this_draft_only")),
    ],
)
def test_cli_validate(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    kind: str,
    valid: dict[str, Any],
    invalid: dict[str, Any],
) -> None:
    path = tmp_path / "document.json"
    _cli(capsys, 0, "validate", "--kind", kind, _write(path, valid))
    _cli(capsys, 2, "validate", "--kind", kind, _write(path, invalid))


@pytest.mark.parametrize(
    ("tier", "mode", "expected", "use_profile", "use_exemplar"),
    [
        ("1", "M2", 0, False, False),
        ("1", "M4", 0, True, False),
        ("2", "M5", 0, True, False),
        ("2", "M8", 0, True, True),
        ("2", "M2", 2, True, False),
        ("2", "M8", 2, True, False),
        ("2", "M3", 2, True, False),
    ],
)
def test_cli_compile_modes(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    tier: str,
    mode: str,
    expected: int,
    *,
    use_profile: bool,
    use_exemplar: bool,
) -> None:
    acb = _write(tmp_path / "acb.json", _acb())
    argv = ["compile", "--acb", acb, "--tier", tier, "--mode", mode]
    if use_profile:
        argv.extend(["--profile", _write(tmp_path / "profile.json", _profile(1))])
    if use_exemplar:
        ex_path = tmp_path / "ex.txt"
        ex_path.write_text("Topic-disjoint exemplar prose.", encoding="utf-8")
        argv.extend(["--exemplar", str(ex_path)])
    assert cli.main(argv) == expected
    payload = json.loads(capsys.readouterr().out)
    if expected == 0:
        assert payload["mode"] == mode
    else:
        assert payload["error"]["code"] == "INVALID_COMPILER_MODE"


def test_cli_compile_schema_error(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    acb = _write(tmp_path / "acb.json", _acb())
    _cli(capsys, 0, "compile", "--acb", acb, "--tier", "1")
    _write(tmp_path / "acb.json", {})
    _cli(capsys, 2, "compile", "--acb", acb, "--tier", "1")


def test_cli_check_distinguishes_violation_from_schema_error(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    draft = tmp_path / "draft.txt"
    draft.write_text("The warehouse received 12 boxes and 4 crates.", encoding="utf-8")
    acb = tmp_path / "acb.json"
    args = ["check", "--draft", str(draft), "--acb", _write(acb, _acb()), "--number", "12"]
    _cli(capsys, 0, *args, "--number", "4")
    _cli(capsys, 1, *args, "--number", "37")
    _write(acb, {})
    _cli(capsys, 2, *args)


def test_cli_feedback(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    store = tmp_path / "private"
    event = tmp_path / "event.json"
    args = ["feedback", "--profile-dir", str(store), "--event", _write(event, _event())]
    _cli(capsys, 0, *args)
    log = store / "correction-events.jsonl"
    assert json.loads(log.read_bytes()) == _event()
    original = log.read_bytes()
    for invalid in [_event(synthetic_quarantine=False), _event(scope="this_draft_only")]:
        _write(event, invalid)
        _cli(capsys, 2, *args)
        assert log.read_bytes() == original


def test_cli_feedback_rejects_repo_store(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    event = _write(tmp_path / "event.json", _event())
    _cli(capsys, 2, "feedback", "--profile-dir", str(Path(__file__).parent), "--event", event)


@pytest.mark.parametrize("expected", [0, 1, 2])
def test_cli_regress(capsys: pytest.CaptureFixture[str], tmp_path: Path, expected: int) -> None:
    candidate, active, panel = _panel(tmp_path, regress=expected == 1)
    original = active.read_bytes()
    if expected == 2:
        _write(candidate, _profile(0))
    _cli(
        capsys,
        expected,
        "regress",
        "--candidate",
        str(candidate),
        "--active",
        str(active),
        "--panel",
        str(panel),
    )
    assert active.read_bytes() == (candidate.read_bytes() if expected == 0 else original)
