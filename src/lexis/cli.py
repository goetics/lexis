"""Command-line interface for goetics/lexis."""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    """Entry point for the ``lexis`` CLI.

    Subcommands: ``validate``, ``compile``, ``check``, ``ingest``,
    ``select-exemplars``, ``feedback``, ``regress``.
    """
    raise NotImplementedError


if __name__ == "__main__":
    sys.exit(main())
