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

- Thin on-demand `SKILL.md` router, 7 genre move cards (`DEL-01-ACAD`..`DEL-07-TECH`), and progressive-disclosure methodology guides.
- Hardened Draft 2020-12 JSON schemas (`schemas/acb.v1.json`, `schemas/voice-profile.v1.json`, `schemas/correction-event.v1.json`).
- Deterministic Python CLI (`lexis`) for schema validation, precedence-resolved prompt compilation (Tier-1 `M2`/`M4` default, opt-in Tier-2 `M5`/`M8`), pre-release linting (`lexis check`), local-only voice profile acquisition (`lexis ingest`, `lexis select-exemplars`), and quarantined refinement/regression testing (`lexis feedback`, `lexis regress`).

Private author writing samples, personal voice profiles, exemplar libraries, and correction logs are **never** stored in this repository. They live strictly in a user-controlled local directory (`$XDG_CONFIG_HOME/lexis/` or explicit `--profile-dir`).

## Development & Verification

```bash
uv sync
make check
```
