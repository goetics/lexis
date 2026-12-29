"""Frozen sentinel regression runner with atomic rollback to prior approved profile bundle."""

from __future__ import annotations

import fcntl
import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lexis.checker import check_draft
from lexis.errors import BoundaryViolationError, LexisError
from lexis.paths import resolve_profile_dir
from lexis.schemas import validate_document_or_raise

PRIVATE_FILE_MODE = 0o600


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


def _read_bytes_and_json_object(path: Path, label: str) -> tuple[bytes, dict[str, Any]]:
    """Read ``path`` once and parse as a JSON object."""
    try:
        raw = Path(path).read_bytes()
    except OSError as exc:
        raise LexisError(
            code=f"{label.upper()}_READ_FAILED",
            message=f"could not read {label} at {path}",
            details={"path": str(path)},
        ) from exc
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise LexisError(
            code=f"{label.upper()}_INVALID_ENCODING",
            message=f"{label} at {path} is not valid UTF-8",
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
    return raw, parsed


def _atomic_write_bytes(target: Path, payload: bytes) -> None:
    """Replace ``target`` atomically with owner-only temp file; reject symlinked destinations."""
    if target.is_symlink():
        raise BoundaryViolationError(
            code="SYMLINK_DESTINATION_REJECTED",
            message=f"refusing to overwrite symlinked target {target}",
            details={"path": str(target)},
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            os.fchmod(handle.fileno(), PRIVATE_FILE_MODE)
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        tmp_path.replace(target)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def _panel_judge_verdict(judge_verdict: Any, *, panel_path: Path) -> dict[str, Any] | None:
    """Translate a frozen panel adjudication into the ``check_draft`` verdict shape without failing open."""
    if judge_verdict is None:
        return None
    if not isinstance(judge_verdict, dict):
        raise LexisError(
            code="INVALID_SENTINEL_VERDICT",
            message="sentinel judge_verdict must be a JSON object when provided",
            details={"path": str(panel_path)},
        )
    if "factual_gate" in judge_verdict:
        return judge_verdict
    passed = judge_verdict.get("passed")
    if isinstance(passed, bool):
        translated: dict[str, Any] = dict(judge_verdict)
        translated["factual_gate"] = "PASS" if passed else "FAIL"
        if "material_factual_errors" not in translated:
            translated["material_factual_errors"] = 0 if passed else 1
        return translated
    return judge_verdict


def _require_number_list(value: Any, *, field: str, panel_path: Path) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or any(
        isinstance(item, bool) or not isinstance(item, str | int | float) for item in value
    ):
        raise LexisError(
            code="INVALID_SENTINEL_TASK",
            message=f"sentinel task field {field!r} must be a list of strings or numbers",
            details={"field": field, "path": str(panel_path)},
        )
    return [str(item) for item in value]


def _require_string_list(value: Any, *, field: str, panel_path: Path) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise LexisError(
            code="INVALID_SENTINEL_TASK",
            message=f"sentinel task field {field!r} must be a list of strings",
            details={"field": field, "path": str(panel_path)},
        )
    return list(value)


def run_sentinel_regression(
    candidate_profile_path: Path,
    active_profile_path: Path,
    sentinel_panel_path: Path,
    *,
    adopt_on_pass: bool = True,
    repo_root: Path | None = None,
) -> RegressionReport:
    """Run a frozen sentinel task panel before adopting a candidate voice profile.

    - Enforces private-store boundary on ``active_profile_path`` before any write.
    - Reads and validates ``candidate_profile_path`` once so adopted bytes equal validated bytes.
    - Requires a non-empty panel with unique non-empty task IDs and non-blank draft texts.
    - Serializes adoption with a store lock; leaves ``active_profile_path`` untouched on failure.
    """
    active = Path(active_profile_path)
    if active.is_symlink():
        raise BoundaryViolationError(
            code="SYMLINK_DESTINATION_REJECTED",
            message=f"active profile path {active} must not be a symlink",
            details={"path": str(active)},
        )
    resolve_profile_dir(active.parent, repo_root=repo_root)

    candidate_bytes, candidate = _read_bytes_and_json_object(
        Path(candidate_profile_path), "candidate_profile"
    )
    validate_document_or_raise("voice-profile", candidate)

    panel_path = Path(sentinel_panel_path)
    _, panel = _read_bytes_and_json_object(panel_path, "sentinel_panel")
    tasks = panel.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise LexisError(
            code="INVALID_SENTINEL_PANEL",
            message="sentinel panel must carry a non-empty tasks list",
            details={"path": str(panel_path)},
        )

    seen_ids: set[str] = set()
    outcomes: list[SentinelOutcome] = []
    for task in tasks:
        if not isinstance(task, dict):
            raise LexisError(
                code="INVALID_SENTINEL_TASK",
                message="every sentinel task must be a JSON object",
                details={"path": str(panel_path)},
            )
        task_id = task.get("task_id")
        if not isinstance(task_id, str) or not task_id.strip() or task_id in seen_ids:
            raise LexisError(
                code="INVALID_SENTINEL_TASK",
                message="every sentinel task must have a unique non-empty string task_id",
                details={"task_id": task_id, "path": str(panel_path)},
            )
        seen_ids.add(task_id)

        draft_text = task.get("draft_text")
        if not isinstance(draft_text, str) or not draft_text.strip():
            raise LexisError(
                code="INVALID_SENTINEL_TASK",
                message=f"sentinel task {task_id!r} must include non-blank draft_text",
                details={"task_id": task_id, "path": str(panel_path)},
            )
        acb = task.get("acb")
        if not isinstance(acb, dict):
            raise LexisError(
                code="INVALID_SENTINEL_TASK",
                message=f"sentinel task {task_id!r} must include an acb object",
                details={"task_id": task_id, "path": str(panel_path)},
            )
        numbers = _require_number_list(
            task.get("required_numbers"), field="required_numbers", panel_path=panel_path
        )
        exemplars = _require_string_list(task.get("exemplars"), field="exemplars", panel_path=panel_path)
        contrastive = _require_string_list(
            task.get("contrastive_corrections"), field="contrastive_corrections", panel_path=panel_path
        )
        report = check_draft(
            draft_text,
            acb,
            profile=candidate,
            required_numbers=numbers,
            exemplars=exemplars,
            contrastive_corrections=contrastive,
            judge_verdict=_panel_judge_verdict(task.get("judge_verdict"), panel_path=panel_path),
        )
        outcomes.append(
            SentinelOutcome(
                task_id=task_id,
                passed=bool(report.passed),
                violation_codes=tuple(violation.code for violation in report.violations),
            )
        )

    passed_all = all(outcome.passed for outcome in outcomes)
    candidate_adopted = False
    backup: Path | None = None
    rolled_back = not passed_all

    if passed_all and adopt_on_pass:
        active.parent.mkdir(parents=True, exist_ok=True)
        lock_path = active.parent / ".regress.lock"
        with lock_path.open("a+", encoding="utf-8") as lock_file:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                if active.exists():
                    prior_bytes = active.read_bytes()
                    backup = active.with_name(f"{active.name}.sentinel-backup")
                    _atomic_write_bytes(backup, prior_bytes)
                _atomic_write_bytes(active, candidate_bytes)
                candidate_adopted = True
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)

    return RegressionReport(
        passed=passed_all,
        candidate_adopted=candidate_adopted,
        rolled_back=rolled_back,
        outcomes=tuple(outcomes),
        active_profile_path=active,
        backup_path=backup,
    )
