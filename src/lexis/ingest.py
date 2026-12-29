"""Local-only authentic writing corpus ingestion with quote/boilerplate/co-author/AI exclusion."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lexis.errors import LexisError
from lexis.paths import resolve_profile_dir

MANIFEST_NAME = "corpus-manifest.json"
DIAGNOSTICS_NAME = "diagnostics-sidecar.json"
READONLY_MODE = 0o444
ELIGIBLE_EXTENSIONS: frozenset[str] = frozenset({".md", ".markdown", ".txt", ".rst", ".org"})

AI_ORIGIN_MARKERS = frozenset({"llm_generated", "tracked_post_edit", "post_edited", "ai_assisted"})
AI_DRAFT_MARKER = "lexis:ai-draft"

_CO_SPAN = re.compile(
    r"<!--\s*co-author:start\s*-->(.*?)<!--\s*co-author:end\s*-->", re.IGNORECASE | re.DOTALL
)
_BOILER_BEGIN = re.compile(r"(?:^[-=*_]{3,}\s*)?begin\s+boilerplate\b", re.IGNORECASE)
_BOILER_END = re.compile(r"(?:^[-=*_]{3,}\s*)?end\s+boilerplate\b", re.IGNORECASE)
_CO_AUTHORED_LINE = re.compile(r"^co-authored\b", re.IGNORECASE)
_SENT_FROM = re.compile(r"^sent from my\b", re.IGNORECASE)
_QUOTE_MARK = re.compile(r"^>")

_BOILER_LINE_PREFIXES: tuple[str, ...] = (
    "confidentiality notice",
    "privileged and confidential",
    "unsubscribe",
    "view in browser",
    "all rights reserved",
    "terms of service",
    "privacy policy",
    "disclaimer",
    "this email and any attachments",
    "if you no longer wish",
    "you are receiving this email",
    "to stop receiving",
    "powered by",
    "copyright",
    "read more",
    "follow us on",
    "registered office",
    "company registration",
    "sent via",
)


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


def _is_boilerplate_line(stripped_lower: str) -> bool:
    if _SENT_FROM.match(stripped_lower):
        return True
    return any(stripped_lower.startswith(prefix) for prefix in _BOILER_LINE_PREFIXES)


def strip_non_author_spans(text: str) -> tuple[str, dict[str, int]]:
    """Strip blockquotes, boilerplate headers/footers, and co-authored markers from ``text``.

    Returns ``(cleaned_text, counts)`` where ``counts`` has keys
    ``"quotes"``, ``"boilerplate"``, and ``"coauthored"``.
    """
    counts: dict[str, int] = {"quotes": 0, "boilerplate": 0, "coauthored": 0}
    spans = list(_CO_SPAN.finditer(text))
    counts["coauthored"] += len(spans)
    for match in reversed(spans):
        text = text[: match.start()] + text[match.end() :]
    lines = text.split("\n")
    kept: list[str] = []
    index = 0
    total = len(lines)
    while index < total:
        line = lines[index]
        stripped = line.strip()
        lowered = stripped.lower()
        if _BOILER_BEGIN.match(stripped):
            end = None
            scan = index + 1
            while scan < total:
                if _BOILER_END.match(lines[scan].strip()):
                    end = scan
                    break
                scan += 1
            counts["boilerplate"] += 1
            index = total if end is None else end + 1
            continue
        if _QUOTE_MARK.match(stripped):
            scan = index + 1
            while scan < total:
                next_stripped = lines[scan].strip()
                if not next_stripped:
                    break
                if _QUOTE_MARK.match(next_stripped):
                    scan += 1
                    continue
                if _BOILER_BEGIN.match(next_stripped) or _CO_AUTHORED_LINE.match(next_stripped):
                    break
                scan += 1
            counts["quotes"] += 1
            index = scan
            continue
        if _CO_AUTHORED_LINE.match(stripped):
            counts["coauthored"] += 1
            index += 1
            continue
        if _is_boilerplate_line(lowered):
            counts["boilerplate"] += 1
            index += 1
            continue
        kept.append(line)
        index += 1
    return "\n".join(kept), counts


def _scalar(value: str) -> Any:
    text_value = value.strip()
    if len(text_value) >= 2 and text_value[0] == text_value[-1] and text_value[0] in ("'", '"'):
        return text_value[1:-1]
    if " #" in text_value:
        text_value = text_value.split(" #", 1)[0].strip()
    lowered = text_value.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if lowered in ("null", "~", ""):
        return None
    try:
        return int(text_value)
    except ValueError:
        return text_value


def split_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Split leading YAML frontmatter (``---`` fences) from the document body."""
    normalized = text.lstrip("\ufeff")
    lines = normalized.split("\n")
    if not lines or lines[0].strip() not in ("---", "---yaml"):
        return {}, text
    end = None
    for position in range(1, len(lines)):
        if lines[position].strip() in ("---", "..."):
            end = position
            break
    if end is None:
        return {}, text
    metadata: dict[str, Any] = {}
    for line in lines[1:end]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or ":" not in stripped:
            continue
        key, _, raw_value = stripped.partition(":")
        metadata[key.strip()] = _scalar(raw_value)
    body = "\n".join(lines[end + 1 :])
    return metadata, body


def _is_binary(data: bytes) -> bool:
    if b"\x00" in data:
        return True
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return True
    return False


def _quarantine_reason(metadata: dict[str, Any], text: str) -> str | None:
    ai_flag = metadata.get("ai_assisted")
    if ai_flag is True or (ai_flag is not None and ai_flag is not False):
        return "ai-assisted draft (frontmatter ai_assisted)"
    sq_flag = metadata.get("synthetic_quarantine")
    if sq_flag is True or (sq_flag is not None and sq_flag is not False):
        return "quarantined synthetic draft (frontmatter synthetic_quarantine)"
    origin = metadata.get("origin")
    if isinstance(origin, str) and origin.strip().lower() in AI_ORIGIN_MARKERS:
        return f"ai-assisted origin ({origin})"
    if AI_DRAFT_MARKER in text:
        return "ai-assisted draft marker (<!-- lexis:ai-draft -->)"
    return None


def _iter_corpus_files(source: Path, *, exclude_dir: Path | None = None) -> list[Path]:
    found: list[Path] = []
    resolved_exclude = exclude_dir.resolve() if exclude_dir is not None else None
    for root, dirs, files in os.walk(source, followlinks=False):
        root_path = Path(root)
        kept_dirs: list[str] = []
        for name in sorted(dirs):
            if name == ".git":
                continue
            candidate = (root_path / name).resolve()
            if resolved_exclude is not None and (
                candidate == resolved_exclude or resolved_exclude in candidate.parents
            ):
                continue
            kept_dirs.append(name)
        dirs[:] = kept_dirs
        found.extend(root_path / name for name in sorted(files))
    return sorted(found)


def _atomic_write(path: Path, payload: Any, *, read_only: bool = False) -> None:
    serialized = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(serialized)
            handle.flush()
            if read_only:
                os.fchmod(handle.fileno(), READONLY_MODE)
        tmp_path.replace(path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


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
    profile = resolve_profile_dir(profile_dir, repo_root=repo_root)
    source = Path(source_dir)
    if not source.is_dir():
        raise LexisError(
            code="SOURCE_DIR_MISSING",
            message=f"corpus source directory {source} does not exist",
            details={"source_dir": str(source)},
        )
    resolved_source = source.resolve()
    resolved_profile = profile.resolve()
    if resolved_source == resolved_profile or resolved_profile in resolved_source.parents:
        raise LexisError(
            code="SOURCE_INSIDE_PROFILE_DIR",
            message=f"corpus source directory {source} must not be inside profile directory {profile}",
            details={"source_dir": str(source), "profile_dir": str(profile)},
        )
    profile.mkdir(parents=True, exist_ok=True)
    included: list[IngestedDocument] = []
    excluded: list[ExcludedDocument] = []
    for path in _iter_corpus_files(source, exclude_dir=profile):
        relative_path = path.relative_to(source).as_posix()
        if path.suffix.lower() not in ELIGIBLE_EXTENSIONS:
            excluded.append(
                ExcludedDocument(
                    relative_path,
                    f"unsupported corpus file format ({path.suffix or 'no extension'})",
                )
            )
            continue
        try:
            data = path.read_bytes()
        except OSError:
            excluded.append(ExcludedDocument(relative_path, "unreadable file"))
            continue
        if len(data) > max_file_bytes:
            excluded.append(
                ExcludedDocument(
                    relative_path,
                    f"oversized ({len(data)} bytes exceeds {max_file_bytes} byte limit)",
                )
            )
            continue
        if _is_binary(data):
            excluded.append(ExcludedDocument(relative_path, "binary file excluded from corpus"))
            continue
        text = data.decode("utf-8")
        metadata, body = split_frontmatter(text)
        reason = _quarantine_reason(metadata, text)
        if reason is not None:
            excluded.append(ExcludedDocument(relative_path, reason))
            continue
        cleaned, counts = strip_non_author_spans(body)
        digest = hashlib.sha256(data).hexdigest()
        included.append(
            IngestedDocument(
                doc_id=digest[:16],
                relative_path=relative_path,
                sha256=digest,
                word_count=len(cleaned.split()),
                stripped_quotes=counts["quotes"],
                stripped_boilerplate=counts["boilerplate"],
                stripped_coauthored=counts["coauthored"],
                metadata=metadata,
            )
        )
    documents = [
        {
            "doc_id": doc.doc_id,
            "relative_path": doc.relative_path,
            "sha256": doc.sha256,
            "word_count": doc.word_count,
            "genre": doc.metadata.get("genre"),
            "stripped_quotes": doc.stripped_quotes,
            "stripped_boilerplate": doc.stripped_boilerplate,
            "stripped_coauthored": doc.stripped_coauthored,
            "metadata": doc.metadata,
        }
        for doc in included
    ]
    manifest = {
        "schema_version": 1,
        "documents": documents,
        "excluded": [{"relative_path": doc.relative_path, "reason": doc.reason} for doc in excluded],
    }
    manifest_path = profile / MANIFEST_NAME
    diagnostics_path = profile / DIAGNOSTICS_NAME
    _atomic_write(manifest_path, manifest, read_only=True)
    _atomic_write(diagnostics_path, {"prompt_eligible": False})
    return IngestResult(
        manifest_path=manifest_path,
        diagnostics_path=diagnostics_path,
        included=tuple(included),
        excluded=tuple(excluded),
    )
