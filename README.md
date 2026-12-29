<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/lexis-lockup-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/lexis-lockup-light.svg">
    <img alt="lexis" src="assets/lexis-lockup-light.svg" width="240">
  </picture>
</p>

**Status:** `experimental`

Portable, evidence-backed writing, audience-adaptation, and voice-control skill and local validation toolkit.

## Overview

`goetics/lexis` ships only public, distributable writing contracts and deterministic local tooling:

- Self-contained [`skill/`](skill/SKILL.md) payload: thin on-demand `skill/SKILL.md` router, 7 genre move cards (`skill/genres/DEL-01-ACAD.md`..`DEL-07-TECH.md`), and progressive-disclosure methodology guides (`skill/methodology/`).
- Hardened Draft 2020-12 JSON schemas (`schemas/acb.v1.json`, `schemas/voice-profile.v1.json`, `schemas/correction-event.v1.json`).
- Deterministic Python CLI (`lexis`) for schema validation, precedence-resolved prompt compilation (Tier-1 `M2`/`M4` default, opt-in Tier-2 `M5`/`M8`), pre-release linting (`lexis check`), local-only voice profile acquisition (`lexis ingest`, `lexis select-exemplars`), and quarantined refinement/regression testing (`lexis feedback`, `lexis regress`).

Private author writing samples, personal voice profiles, exemplar libraries, and correction logs are **never** stored in this repository. They live strictly in a user-controlled local directory (`$XDG_CONFIG_HOME/lexis/` or explicit `--profile-dir`).

## Repository Layout

Only **`skill/`** is symlinked into agent harnesses, keeping repository tooling, schemas, tests, branding assets, and non-skill documentation out of the installed skill surface:

```text
skill/                   # Self-contained installed skill payload (symlink target)
  SKILL.md               # Thin on-demand task router
  genres/                # 7 deliverable genre move cards (DEL-01-ACAD..DEL-07-TECH)
  methodology/           # Composition, adaptation, revision & evaluation guides
schemas/                 # Draft 2020-12 JSON schemas bundled with the CLI
src/lexis/               # Deterministic validation, compilation, lint & regression CLI
tests/                   # Automated test suite
assets/                  # Repository branding & README lockups
install.sh               # Idempotent skill symlink + editable CLI installer
```

## Installation

Use `install.sh` to symlink `skill/` into your harness skill directory and install the editable `lexis` CLI (`uv tool install --editable`):

```bash
./install.sh                  # Install ~/.agents/skills/lexis -> ./skill + editable lexis CLI
./install.sh --all            # Also link ~/.claude/skills, ~/.codex/skills, ~/.config/omp/skills
./install.sh --target <dir>   # Override target skills directory (repeatable)
./install.sh --check          # Verify symlink(s) and CLI
./install.sh --uninstall      # Remove managed symlink(s) and CLI
./install.sh --no-cli         # Manage symlink(s) only
```

## Development & Verification

```bash
uv sync
make check
```
