"""Private local author-store path resolver with distributable-repo boundary guard."""

from __future__ import annotations

import os
from pathlib import Path

from lexis.errors import BoundaryViolationError

PRIVATE_STORE_IN_REPO = "PRIVATE_STORE_IN_REPO"


def default_repository_root() -> Path:
    """Return the ``lexis`` package repository root holding this package.

    The root is the nearest ancestor of this module (falling back to the working
    directory) that contains a ``pyproject.toml``.
    """
    here = Path(__file__).resolve()
    for candidate in here.parents:
        if (candidate / "pyproject.toml").is_file():
            return candidate
    cwd = Path.cwd().resolve()
    for candidate in (cwd, *cwd.parents):
        if (candidate / "pyproject.toml").is_file():
            return candidate
    return cwd


def _default_profile_dir() -> Path:
    """Return ``$XDG_CONFIG_HOME/lexis`` or ``~/.config/lexis`` when unset."""
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base) / "lexis"


def resolve_profile_dir(
    profile_dir: Path | None = None,
    *,
    repo_root: Path | None = None,
) -> Path:
    """Resolve the local-only private author state directory.

    Defaults to ``$XDG_CONFIG_HOME/lexis`` (or ``~/.config/lexis`` when ``XDG_CONFIG_HOME`` is unset)
    when ``profile_dir`` is None. Raises ``BoundaryViolationError`` if the resolved path is inside
    ``repo_root`` (which defaults to the ``lexis`` package repository root).
    """
    candidate = _default_profile_dir() if profile_dir is None else Path(profile_dir)
    resolved = candidate.resolve()
    root = Path(repo_root) if repo_root is not None else default_repository_root()
    resolved_root = root.resolve()
    if resolved.is_relative_to(resolved_root):
        raise BoundaryViolationError(
            code=PRIVATE_STORE_IN_REPO,
            message=(
                f"private author state directory {resolved} is inside the distributable "
                f"repository root {resolved_root}"
            ),
            details={"profile_dir": str(resolved), "repo_root": str(resolved_root)},
        )
    return resolved
