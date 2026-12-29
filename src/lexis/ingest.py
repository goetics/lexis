"""Local-only authentic writing corpus ingestion with quote/boilerplate/co-author/AI exclusion."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class IngestedDocument:
    """Metadata and cleaned text stats for one eligible authentic writing sample."""

    doc_id: str
    relative_path: str
    sha256: str
    word_count: int
    stripped_quotes: int
    stripped_boilerplate: int
    stripped_coauthored: int
    metadata: dict[str, Any]


@dataclass(frozen=True)
class ExcludedDocument:
    """Record of a file quarantined or skipped during ingestion."""

    relative_path: str
    reason: str


@dataclass(frozen=True)
class IngestResult:
    """Outputs written to the private local store after corpus ingestion."""

    manifest_path: Path
    diagnostics_path: Path
    included: tuple[IngestedDocument, ...]
    excluded: tuple[ExcludedDocument, ...]


def strip_non_author_spans(text: str) -> tuple[str, dict[str, int]]:
    """Strip blockquotes, boilerplate headers/footers, and co-authored markers from ``text``.

    Returns ``(cleaned_text, counts)`` where ``counts`` has keys
    ``"quotes"``, ``"boilerplate"``, and ``"coauthored"``.
    """
    raise NotImplementedError


def ingest_corpus(
    source_dir: Path,
    profile_dir: Path | None = None,
    *,
    repo_root: Path | None = None,
    max_file_bytes: int = 2_000_000,
) -> IngestResult:
    """Scan ``source_dir`` for authorized local text/markdown files and write manifest + sidecar.

    - Enforces private store boundary via ``resolve_profile_dir``.
    - Quarantines/excludes files marked as AI-assisted/generated (e.g., frontmatter
      ``ai_assisted: true``, ``synthetic_quarantine: true``, or ``<!-- lexis:ai-draft -->``),
      binary files, and files exceeding ``max_file_bytes``.
    - Writes a read-only ``corpus-manifest.json`` (mode ``0o444``) and a separate
      ``diagnostics-sidecar.json`` (explicitly marked ``prompt_eligible: false``) into
      ``profile_dir`` atomically.
    """
    raise NotImplementedError
