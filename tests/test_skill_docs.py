"""Deterministic hygiene checks for SKILL.md, genre move cards, and methodology docs."""

from __future__ import annotations

import re
from pathlib import Path

from lexis.schemas import CANONICAL_GENRES

REPO_ROOT = Path(__file__).resolve().parents[1]
LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
LOCAL_PATH_RE = re.compile(
    r"(?:(?<![\w.])/(?:home|Users)/[^/\s]+/|C:\\Users\\|file:///)",
    re.IGNORECASE,
)


def test_skill_md_is_thin_and_links_resolve() -> None:
    skill_path = REPO_ROOT / "SKILL.md"
    assert skill_path.is_file()
    lines = skill_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) <= 120

    text = "\n".join(lines)
    assert "name: lexis" in text
    assert not LOCAL_PATH_RE.search(text)

    links = LINK_RE.findall(text)
    assert links
    for target in links:
        if target.startswith(("http://", "https://")):
            continue
        assert (REPO_ROOT / target).is_file(), f"Broken link in SKILL.md: {target}"


def test_all_seven_benchmark_genre_cards_exist_and_are_clean() -> None:
    expected_genres = [g for g in CANONICAL_GENRES if g != "other"]
    assert len(expected_genres) == 7
    for genre in expected_genres:
        card = REPO_ROOT / "genres" / f"{genre}.md"
        assert card.is_file(), f"Missing genre card: {card}"
        content = card.read_text(encoding="utf-8")
        assert genre in content
        assert "Mandatory Genre Contract Moves" in content
        assert not LOCAL_PATH_RE.search(content)


def test_methodology_guides_exist_and_have_no_local_paths() -> None:
    for name in ("composition.md", "adaptation.md", "revision.md", "evaluation.md"):
        guide = REPO_ROOT / "methodology" / name
        assert guide.is_file(), f"Missing methodology guide: {guide}"
        content = guide.read_text(encoding="utf-8")
        assert len(content.splitlines()) <= 80
        assert not LOCAL_PATH_RE.search(content)
