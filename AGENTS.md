# AGENTS.md

Agent contract for `goetics/lexis`. (`GEMINI.md` symlinks here.)

- **Assurance Tier:** `standard`
- **Sensitivity Tier:** `nonsensitive` (public distributable repo; `PRIME / intellect-4` external CLI permitted).
- **Verify:** Run `make check` offline before committing or pushing changes. Do not weaken, skip, or delete tests or linters to pass.
- **Public repo & privacy boundary:** Never commit secrets, PII, machine-local paths, private author writing samples, personal voice profiles, exemplar libraries, or correction logs. Private author state belongs strictly in `$XDG_CONFIG_HOME/lexis/` or an explicit `--profile-dir` outside this repo.
- **Standards:** Follow [goetics/.github/STANDARDS.md](https://github.com/goetics/.github/blob/main/STANDARDS.md).
- **Visual Identity:** Follow [goetics/.github/BRAND.md](https://github.com/goetics/.github/blob/main/BRAND.md) for marks, favicons, and social cards.
- **Skills:** Read [skill/SKILL.md](skill/SKILL.md) when authoring or adapting reader-facing deliverables.
- **Boundaries:**
  - Owned source: `src/`, `tests/`, `schemas/`, `skill/`, `assets/`, `install.sh`
  - Keep `skill/` strictly self-contained (never reach outside `skill/`).
  - Never commit local data, caches, or run artifacts (`/.state/`, `/data/`, `/artifacts/`, `.env`).
  - Keep dependencies minimal; prefer stdlib and commit `uv.lock`.
- **Gates:**
  - Fast Slice Gate (`G1`): `UV_CACHE_DIR=/tmp/uv-cache uv run --no-sync ruff format --check && UV_CACHE_DIR=/tmp/uv-cache uv run --no-sync ruff check && UV_CACHE_DIR=/tmp/uv-cache uv run --no-sync mypy --strict src && UV_CACHE_DIR=/tmp/uv-cache uv run --no-sync pytest -q`
  - Milestone Gate (`G2`): `make check`
- **Commits:** Small, imperative commits (`feat:`, `fix:`, `docs:`, `refactor:`). Never run `git push`, tag, or publish without explicit user authorization.
