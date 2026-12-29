"""Private local author-store path resolver with distributable-repo boundary guard."""

from __future__ import annotations

from pathlib import Path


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
    raise NotImplementedError
