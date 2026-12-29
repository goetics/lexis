"""Frozen sentinel regression runner with atomic rollback to prior approved profile bundle."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lexis.checker import check_draft
from lexis.errors import LexisError
from lexis.schemas import validate_document_or_raise


@dataclass(frozen=True)
class SentinelOutcome:
    """Result of evaluating one frozen sentinel task against a candidate profile."""

    task_id: str
    passed: bool
    violation_codes: tuple[str, ...] = ()


@dataclass(frozen=True)
class RegressionReport:
    """Aggregate sentinel regression outcome with atomic adoption/rollback state."""

    passed: bool
    candidate_adopted: bool
    rolled_back: bool
    outcomes: tuple[SentinelOutcome, ...]
    active_profile_path: Path
    backup_path: Path | None = None


def _read_document(path: Path, label: str) -> dict[str, Any]:
    """Load a JSON object from ``path`` or raise ``LexisError`` with a deterministic code."""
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


def _atomic_write_bytes(target: Path, payload: bytes) -> None:
    """Replace ``target`` atomically with ``payload`` via a same-directory temp file."""
    temporary = target.with_name(f".{target.name}.tmp-{os.getpid()}")
    temporary.write_bytes(payload)
    temporary.replace(target)


def _panel_judge_verdict(judge_verdict: Any) -> dict[str, Any] | None:
    """Translate a frozen panel adjudication into the ``check_draft`` verdict shape."""
    if judge_verdict is None:
        return None
    if not isinstance(judge_verdict, dict):
        return None
    if "factual_gate" in judge_verdict:
        return judge_verdict
    passed = judge_verdict.get("passed")
    if passed is True:
        return {
            "factual_gate": "PASS",
            "material_factual_errors": 0,
            "invented_commitments": 0,
            "dropped_critical_holds": 0,
        }
    if passed is False:
        return {
            "factual_gate": "FAIL",
            "material_factual_errors": 1,
            "invented_commitments": 0,
            "dropped_critical_holds": 0,
        }
    return None


def run_sentinel_regression(
    candidate_profile_path: Path,
    active_profile_path: Path,
    sentinel_panel_path: Path,
    *,
    adopt_on_pass: bool = True,
) -> RegressionReport:
    """Run a frozen sentinel task panel before adopting a candidate voice profile.

    - Validates the candidate profile via ``validate_document_or_raise("voice-profile", ...)``.
    - Snapshots ``active_profile_path`` (if present) before any mutation.
    - Runs ``check_draft`` on every task in ``sentinel_panel_path``.
    - If all sentinel tasks pass and ``adopt_on_pass`` is True, atomically replaces
      ``active_profile_path`` (temp file + ``os.replace``).
    - If any sentinel task fails, preserves/restores the prior approved ``active_profile_path``
      atomically and sets ``passed=False, candidate_adopted=False, rolled_back=True``.
    """
    candidate = _read_document(Path(candidate_profile_path), "candidate_profile")
    validate_document_or_raise("voice-profile", candidate)
    candidate_bytes = Path(candidate_profile_path).read_bytes()

    active = Path(active_profile_path)
    backup: Path | None = None
    if active.exists():
        backup = active.with_name(f"{active.name}.sentinel-backup")
        backup.write_bytes(active.read_bytes())

    panel = _read_document(Path(sentinel_panel_path), "sentinel_panel")
    tasks = panel.get("tasks")
    if not isinstance(tasks, list):
        raise LexisError(
            code="INVALID_SENTINEL_PANEL",
            message="sentinel panel must carry a tasks list",
            details={"path": str(sentinel_panel_path)},
        )

    outcomes: list[SentinelOutcome] = []
    for task in tasks:
        if not isinstance(task, dict):
            raise LexisError(
                code="INVALID_SENTINEL_TASK",
                message="every sentinel task must be a JSON object",
                details={"path": str(sentinel_panel_path)},
            )
        numbers = [str(number) for number in (task.get("required_numbers") or []) if number is not None]
        report = check_draft(
            str(task.get("draft_text") or ""),
            task.get("acb") or {},
            profile=candidate,
            required_numbers=numbers,
            exemplars=list(task.get("exemplars") or []),
            contrastive_corrections=list(task.get("contrastive_corrections") or []),
            judge_verdict=_panel_judge_verdict(task.get("judge_verdict")),
        )
        outcomes.append(
            SentinelOutcome(
                task_id=str(task.get("task_id") or ""),
                passed=bool(report.passed),
                violation_codes=tuple(violation.code for violation in report.violations),
            )
        )

    passed_all = all(outcome.passed for outcome in outcomes)
    candidate_adopted = False
    if passed_all and adopt_on_pass:
        _atomic_write_bytes(active, candidate_bytes)
        candidate_adopted = True
    if not passed_all:
        if backup is not None:
            _atomic_write_bytes(active, backup.read_bytes())
        rolled_back = True
    else:
        rolled_back = False
    return RegressionReport(
        passed=passed_all,
        candidate_adopted=candidate_adopted,
        rolled_back=rolled_back,
        outcomes=tuple(outcomes),
        active_profile_path=active,
        backup_path=backup,
    )
