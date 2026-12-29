"""Acquisition contracts for private author state and eligible writing samples."""

import json
import re
import stat
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from lexis.errors import BoundaryViolationError, LexisError, SchemaValidationError
from lexis.exemplars import select_exemplars
from lexis.ingest import ingest_corpus, strip_non_author_spans
from lexis.paths import resolve_profile_dir
from lexis.profile_builder import propose_voice_profile


def test_profile_defaults(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    assert resolve_profile_dir(repo_root=repo) == tmp_path / ".config" / "lexis"

    config = tmp_path / "config"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    assert resolve_profile_dir(repo_root=repo) == config / "lexis"
    assert resolve_profile_dir(tmp_path / "repo-private", repo_root=repo) == (tmp_path / "repo-private")


def test_private_store_rejects_resolved_repo_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    source = tmp_path / "source"
    source.mkdir()
    alias = tmp_path / "alias"
    alias.symlink_to(repo, target_is_directory=True)
    for path in (repo, repo / "nested" / "profile", alias / "profile"):
        with pytest.raises(BoundaryViolationError):
            resolve_profile_dir(path, repo_root=repo)
        with pytest.raises(BoundaryViolationError):
            ingest_corpus(source, path, repo_root=repo)

    monkeypatch.setenv("XDG_CONFIG_HOME", str(repo))
    with pytest.raises(BoundaryViolationError):
        resolve_profile_dir(repo_root=repo)
    with pytest.raises(BoundaryViolationError):
        ingest_corpus(source, repo_root=repo)
    assert not list(repo.iterdir())


@pytest.mark.parametrize(
    ("span", "category"),
    [
        ("> Quoted passage", "quotes"),
        (
            "--- BEGIN BOILERPLATE ---\nStandard header\n--- END BOILERPLATE ---",
            "boilerplate",
        ),
        ("Confidentiality Notice: For the recipient only.", "boilerplate"),
        ("Sent from my phone", "boilerplate"),
        ("Unsubscribe", "boilerplate"),
        ("<!-- co-author:start -->\nShared draft\n<!-- co-author:end -->", "coauthored"),
        ("Co-authored-by: Contributor <writer@example.invalid>", "coauthored"),
    ],
)
def test_strip_non_author_spans(span: str, category: str) -> None:
    cleaned, counts = strip_non_author_spans(f"First paragraph.\n\n{span}\n")
    assert cleaned.strip() == "First paragraph."
    expected = dict.fromkeys(("quotes", "boilerplate", "coauthored"), 0)
    expected[category] = 1
    assert counts == expected
    assert all(type(count) is int for count in counts.values())


def test_strip_preserves_intervening_author_text() -> None:
    cleaned, counts = strip_non_author_spans(
        "Before.\n\n> Quoted.\n\nMiddle.\n\n"
        "<!-- co-author:start -->\nShared.\n<!-- co-author:end -->\n\n"
        "After.\n\nSent from my tablet"
    )
    assert cleaned.split() == ["Before.", "Middle.", "After."]
    assert counts == {"quotes": 1, "boilerplate": 1, "coauthored": 1}


def test_ingest_quarantine_and_private_outputs(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    profile = tmp_path / "profile"
    repo = tmp_path / "repo"
    repo.mkdir()
    excluded = {
        "assisted.md": b"---\nai_assisted: true\n---\nDraft text.",
        "synthetic.md": b"---\nsynthetic_quarantine: true\n---\nDraft text.",
        "marked.md": b"Draft text.\n<!-- lexis:ai-draft -->",
        "binary.txt": b"Text\x00\xff",
        "oversized.txt": b"a" * 127 + "é".encode(),
    }
    for name, data in excluded.items():
        (source / name).write_bytes(data)
    (source / "eligible.txt").write_bytes(b"Author text. " + b"a" * 115)

    result = ingest_corpus(source, profile, repo_root=repo, max_file_bytes=128)
    assert [doc.relative_path for doc in result.included] == ["eligible.txt"]
    assert sorted(doc.relative_path for doc in result.excluded) == sorted(excluded)
    assert all(doc.reason.strip() for doc in result.excluded)
    assert result.manifest_path == profile / "corpus-manifest.json"
    assert stat.S_IMODE(result.manifest_path.stat().st_mode) == 0o444
    assert isinstance(json.loads(result.manifest_path.read_text()), dict)
    assert result.diagnostics_path == profile / "diagnostics-sidecar.json"
    assert json.loads(result.diagnostics_path.read_text())["prompt_eligible"] is False


@pytest.mark.parametrize("document_count", [1, 2])
def test_proposed_profile_with_limited_coverage(tmp_path: Path, document_count: int) -> None:
    source = tmp_path / "source"
    source.mkdir()
    repo = tmp_path / "repo"
    repo.mkdir()
    for index in range(document_count):
        (source / f"note-{index}.md").write_text(
            "---\ngenre: DEL-04-EMAIL\n---\n"
            f"The shipment arrives on day {index + 1}. Please clear the loading bay."
        )
    result = ingest_corpus(source, tmp_path / "profile", repo_root=repo)
    assert len(result.included) == document_count
    profile = propose_voice_profile(result.manifest_path, "sample")
    schema_path = Path(__file__).resolve().parents[1] / "schemas" / "voice-profile.v1.json"
    Draft202012Validator(json.loads(schema_path.read_text())).validate(profile)
    assert profile["profile_id"] == "sample"
    assert profile["language"] == "en"
    assert profile["coverage_gaps"]
    for rule in profile["rules"]:
        assert rule["review_state"] == "provisional"
        assert "evidence_refs" in rule
        assert "counterexample_refs" in rule
        assert not re.search(
            r"\b(?:\d+|N)(?:\s*(?:[-\u2013\u2014]|to)\s*\d+)?\s+sentences?\b",
            rule["action"],
            re.IGNORECASE,
        )


@pytest.fixture
def acb() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "task_id": "brief",
        "recipient_role": "editor",
        "prior_knowledge": "familiar",
        "communication_objective": "decide",
        "genre": "DEL-04-EMAIL",
        "register": {"field": "planning", "tenor": "peer", "mode": "email_message"},
        "local_tone": "direct",
    }


def exemplar(identifier: str, **overrides: Any) -> dict[str, Any]:
    return {
        "id": identifier,
        "genre": "DEL-04-EMAIL",
        "tenor": "peer",
        "communication_objective": "decide",
        "text": "The garden opens in May.",
        "topic_terms": ["garden"],
        "synthetic_quarantine": False,
        **overrides,
    }


def test_invalid_acb_rejected(acb: dict[str, Any]) -> None:
    del acb["register"]["tenor"]
    with pytest.raises(SchemaValidationError):
        select_exemplars([exemplar("a")], acb, target_topic_terms=set())


@pytest.mark.parametrize("limit", [-1, 0, 3])
def test_invalid_exemplar_limit(acb: dict[str, Any], limit: int) -> None:
    with pytest.raises(LexisError) as error:
        select_exemplars([exemplar("a")], acb, target_topic_terms=set(), max_count=limit)
    assert error.value.code == "INVALID_EXEMPLAR_LIMIT"


def test_exemplar_exclusions(acb: dict[str, Any]) -> None:
    eligible = exemplar("d", text="The album is ready.")
    candidates = [
        exemplar("a", topic_terms=["BUDGET"]),
        exemplar("b", text="The budget, revised yesterday, is ready."),
        exemplar("c", synthetic_quarantine=True),
        eligible,
    ]
    terms = {"Budget", "bum"}
    assert select_exemplars(candidates, acb, target_topic_terms=terms) == [eligible]
    assert select_exemplars(candidates[:3], acb, target_topic_terms=terms) == []


def test_exemplar_ranking_and_ties(acb: dict[str, Any]) -> None:
    candidates = [
        exemplar("a", genre="DEL-07-TECH"),
        exemplar("b", tenor="formal"),
        exemplar("c", communication_objective="understand"),
        exemplar("z"),
        exemplar("y"),
        exemplar("x"),
    ]
    for ordered in (candidates, candidates[::-1]):
        selected = select_exemplars(ordered, acb, target_topic_terms=set())
        assert [item["id"] for item in selected] == ["x", "y"]
        assert select_exemplars(ordered, acb, target_topic_terms=set(), max_count=1) == [exemplar("x")]


def test_exemplar_partial_matches(acb: dict[str, Any]) -> None:
    candidates = [
        exemplar("a", genre="DEL-07-TECH", tenor="formal", communication_objective="do"),
        exemplar("b", genre="DEL-07-TECH", tenor="formal"),
        exemplar("c", genre="DEL-07-TECH"),
        exemplar("d", tenor="formal"),
    ]
    selected = select_exemplars(candidates, acb, target_topic_terms=set(), max_count=2)
    assert [item["id"] for item in selected] == ["d", "c"]
    assert select_exemplars(candidates[:1], acb, target_topic_terms=set()) == []


def test_ingest_commented_quarantine_lazy_quotes_and_profile_pruning(tmp_path: Path) -> None:
    source = tmp_path / "corpus"
    source.mkdir()
    profile_dir = source / "lexis-profile"
    (source / "commented.md").write_text(
        "---\nsynthetic_quarantine: true # generated\n---\nGenerated text.\n",
        encoding="utf-8",
    )
    (source / "lazy_quote.md").write_text(
        "> Quoted first line\ncontinued quotation line\n\nAuthor sentence here.\n",
        encoding="utf-8",
    )
    first = ingest_corpus(source, profile_dir=profile_dir, repo_root=tmp_path / "repo")
    assert {doc.relative_path for doc in first.included} == {"lazy_quote.md"}
    assert {doc.relative_path for doc in first.excluded} == {"commented.md"}
    cleaned, counts = strip_non_author_spans("> Quoted first line\ncontinued quotation\n\nReal text.")
    assert "continued quotation" not in cleaned
    assert counts["quotes"] == 1
    second = ingest_corpus(source, profile_dir=profile_dir, repo_root=tmp_path / "repo")
    assert {doc.relative_path for doc in second.included} == {"lazy_quote.md"}


def test_exemplar_non_word_topic_terms_excluded(acb: dict[str, Any]) -> None:
    candidates = [
        exemplar("cpp-topic", topic_terms=["C++"], text="General note."),
        exemplar("cpp-prose", topic_terms=["systems"], text="Migrating C++ modules safely."),
        exemplar("clean", topic_terms=["gardening"], text="Prune in late winter."),
    ]
    selected = select_exemplars(candidates, acb, target_topic_terms={"C++"})
    assert [item["id"] for item in selected] == ["clean"]
