"""Frozen sentinel regression runner with atomic rollback to prior approved profile bundle."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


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
    raise NotImplementedError
