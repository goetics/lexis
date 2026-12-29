"""Command-line interface for goetics/lexis."""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from lexis.checker import check_draft
from lexis.compiler import KNOWN_MODES, compile_prompt_bundle
from lexis.errors import LexisError
from lexis.exemplars import select_exemplars
from lexis.feedback import record_feedback_event
from lexis.ingest import ingest_corpus
from lexis.profile_builder import propose_voice_profile
from lexis.regress import run_sentinel_regression
from lexis.schemas import validate_file

VALIDATE_KINDS = ("acb", "voice-profile", "correction-event")


def _emit(payload: dict[str, Any]) -> None:
    """Write ``payload`` as the single JSON document on stdout."""
    print(json.dumps(payload, default=str))


def _read_json_object(path: Path, label: str) -> dict[str, Any]:
    """Load a JSON object from ``path`` or raise ``LexisError`` deterministically."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise LexisError(
            code=f"{label.upper()}_READ_FAILED",
            message=f"could not read {label} at {path}",
            details={"path": str(path)},
        ) from exc
    try:
        parsed = json.loads(text)
    except ValueError as exc:
        raise LexisError(
            code=f"{label.upper()}_MALFORMED_JSON",
            message=f"{label} at {path} is not valid JSON",
            details={"path": str(path)},
        ) from exc
    if not isinstance(parsed, dict):
        raise LexisError(
            code=f"{label.upper()}_NOT_A_JSON_OBJECT",
            message=f"{label} at {path} must contain a JSON object",
            details={"path": str(path)},
        )
    return parsed


def _read_text(path: Path, label: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise LexisError(
            code=f"{label.upper()}_READ_FAILED",
            message=f"could not read {label} at {path}",
            details={"path": str(path)},
        ) from exc


def _read_json_list(path: Path, label: str) -> list[Any]:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise LexisError(
            code=f"{label.upper()}_READ_FAILED",
            message=f"could not read {label} at {path}",
            details={"path": str(path)},
        ) from exc
    try:
        parsed = json.loads(text)
    except ValueError as exc:
        raise LexisError(
            code=f"{label.upper()}_MALFORMED_JSON",
            message=f"{label} at {path} is not valid JSON",
            details={"path": str(path)},
        ) from exc
    if not isinstance(parsed, list):
        raise LexisError(
            code=f"{label.upper()}_NOT_A_JSON_LIST",
            message=f"{label} at {path} must contain a JSON list",
            details={"path": str(path)},
        )
    return parsed


def _file_texts(paths: list[str] | None, label: str) -> list[str]:
    if not paths:
        return []
    return [_read_text(Path(item), f"{label}_{index}") for index, item in enumerate(paths)]


def _issue_payload(issues: Any) -> list[dict[str, Any]]:
    return [{"path": issue.path, "code": issue.code, "message": issue.message} for issue in (issues or ())]


def _cmd_validate(args: argparse.Namespace) -> int:
    result = validate_file(args.kind, Path(args.file))
    _emit(
        {
            "kind": args.kind,
            "valid": bool(result.valid),
            "issues": _issue_payload(result.issues),
        }
    )
    return 0 if result.valid else 2


def _cmd_compile(args: argparse.Namespace) -> int:
    acb = _read_json_object(Path(args.acb), "acb")
    profile = _read_json_object(Path(args.profile), "profile") if args.profile else None
    exemplar_texts = _file_texts(args.exemplar, "exemplar")
    mode = args.mode
    try:
        bundle = compile_prompt_bundle(
            acb,
            profile,
            tier=args.tier,
            mode=mode,
            exemplars=exemplar_texts,
        )
    except LexisError as exc:
        if (
            args.tier == 2
            and mode is not None
            and mode in KNOWN_MODES
            and exc.code == "INVALID_COMPILER_MODE"
        ):
            bundle = compile_prompt_bundle(acb, profile, tier=args.tier, mode=None, exemplars=exemplar_texts)
        else:
            raise
    _emit(dataclasses.asdict(bundle))
    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    draft_text = _read_text(Path(args.draft), "draft")
    acb = _read_json_object(Path(args.acb), "acb")
    profile = _read_json_object(Path(args.profile), "profile") if args.profile else None
    numbers = list(args.number) if args.number else []
    exemplars = _file_texts(args.exemplar, "exemplar")
    contrastive = _file_texts(args.contrastive, "contrastive")
    judge_verdict = None
    if args.judge_verdict:
        judge_verdict = _read_json_object(Path(args.judge_verdict), "judge_verdict")
    report = check_draft(
        draft_text,
        acb,
        profile=profile,
        required_numbers=numbers,
        exemplars=exemplars,
        contrastive_corrections=contrastive,
        judge_verdict=judge_verdict,
    )
    _emit(
        {
            "passed": bool(report.passed),
            "factual_gate": report.factual_gate,
            "word_count": report.word_count,
            "violations": [
                {
                    "code": violation.code,
                    "severity": violation.severity,
                    "message": violation.message,
                    "details": violation.details,
                }
                for violation in report.violations
            ],
        }
    )
    return 0 if report.passed else 1


def _cmd_ingest(args: argparse.Namespace) -> int:
    profile_dir = Path(args.profile_dir) if args.profile_dir else None
    result = ingest_corpus(Path(args.dir), profile_dir)
    payload: dict[str, Any] = {
        "manifest": str(result.manifest_path),
        "diagnostics": str(result.diagnostics_path),
        "included": len(result.included),
        "excluded": [
            {"relative_path": item.relative_path, "reason": item.reason} for item in result.excluded
        ],
    }
    if args.propose_profile_id:
        proposed = propose_voice_profile(result.manifest_path, args.propose_profile_id)
        payload["proposed_profile"] = proposed
    _emit(payload)
    return 0


def _cmd_select_exemplars(args: argparse.Namespace) -> int:
    acb = _read_json_object(Path(args.acb), "acb")
    exemplars = _read_json_list(Path(args.exemplars), "exemplars")
    selected = select_exemplars(
        exemplars,
        acb,
        target_topic_terms=set(args.topic_term or []),
        max_count=args.max_count,
    )
    _emit({"selected": selected})
    return 0


def _cmd_feedback(args: argparse.Namespace) -> int:
    event = _read_json_object(Path(args.event), "event")
    log_path = record_feedback_event(Path(args.profile_dir), event)
    _emit({"log": str(log_path)})
    return 0


def _cmd_regress(args: argparse.Namespace) -> int:
    report = run_sentinel_regression(
        Path(args.candidate),
        Path(args.active),
        Path(args.panel),
        adopt_on_pass=not args.no_adopt,
    )
    _emit(
        {
            "passed": bool(report.passed),
            "candidate_adopted": bool(report.candidate_adopted),
            "rolled_back": bool(report.rolled_back),
            "active_profile_path": str(report.active_profile_path),
            "backup_path": str(report.backup_path) if report.backup_path else None,
            "outcomes": [
                {
                    "task_id": outcome.task_id,
                    "passed": bool(outcome.passed),
                    "violation_codes": list(outcome.violation_codes),
                }
                for outcome in report.outcomes
            ],
        }
    )
    return 0 if report.passed else 1


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lexis", description="goetics/lexis validation toolkit")
    subparsers = parser.add_subparsers(dest="command")

    validate = subparsers.add_parser("validate", help="validate a document against a lexis schema")
    validate.add_argument("--kind", required=True, choices=list(VALIDATE_KINDS))
    validate.add_argument("file")
    validate.set_defaults(handler=_cmd_validate)

    compile_cmd = subparsers.add_parser("compile", help="compile a portable prompt bundle")
    compile_cmd.add_argument("--acb", required=True)
    compile_cmd.add_argument("--profile")
    compile_cmd.add_argument("--tier", type=int, default=1)
    compile_cmd.add_argument("--mode", default=None)
    compile_cmd.add_argument("--exemplar", action="append", default=None)
    compile_cmd.set_defaults(handler=_cmd_compile)

    check = subparsers.add_parser("check", help="run deterministic pre-release checks on a draft")
    check.add_argument("--draft", required=True)
    check.add_argument("--acb", required=True)
    check.add_argument("--profile")
    check.add_argument("--number", action="append", default=None)
    check.add_argument("--exemplar", action="append", default=None)
    check.add_argument("--contrastive", action="append", default=None)
    check.add_argument("--judge-verdict")
    check.set_defaults(handler=_cmd_check)

    ingest = subparsers.add_parser("ingest", help="ingest a local authentic writing corpus")
    ingest.add_argument("dir")
    ingest.add_argument("--profile-dir")
    ingest.add_argument("--propose-profile-id")
    ingest.set_defaults(handler=_cmd_ingest)

    select = subparsers.add_parser("select-exemplars", help="select topic-disjoint exemplars")
    select.add_argument("--acb", required=True)
    select.add_argument("--exemplars", required=True)
    select.add_argument("--topic-term", action="append", required=True, default=[])
    select.add_argument("--max-count", type=int, default=2)
    select.set_defaults(handler=_cmd_select_exemplars)

    feedback = subparsers.add_parser("feedback", help="log a quarantined correction event")
    feedback.add_argument("--profile-dir", required=True)
    feedback.add_argument("--event", required=True)
    feedback.set_defaults(handler=_cmd_feedback)

    regress = subparsers.add_parser("regress", help="run a frozen sentinel regression")
    regress.add_argument("--candidate", required=True)
    regress.add_argument("--active", required=True)
    regress.add_argument("--panel", required=True)
    regress.add_argument("--no-adopt", action="store_true")
    regress.set_defaults(handler=_cmd_regress)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for the ``lexis`` CLI.

    Subcommands: ``validate``, ``compile``, ``check``, ``ingest``,
    ``select-exemplars``, ``feedback``, ``regress``.
    """
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
        handler: Callable[[argparse.Namespace], int] | None = getattr(args, "handler", None)
        if handler is None:
            parser.print_help(sys.stderr)
            return 2
        return handler(args)
    except LexisError as exc:
        _emit(
            {
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                }
            }
        )
        return 2
    except SystemExit as exc:
        exit_code = exc.code
        if isinstance(exit_code, int):
            return exit_code
        return 0


if __name__ == "__main__":
    sys.exit(main())
