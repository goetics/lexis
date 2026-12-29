---
name: lexis
description: >-
  Portable, evidence-backed writing, audience-adaptation, and voice-control router.
  Load on demand when authoring, adapting, revising, or validating reader-facing deliverables.
---

# Lexis Writing & Adaptation Router

Load **only** the 1–2 files matching your active task. Do not bulk-load this skill into base system prompts.

## 1. Progressive-Disclosure Task Router

| Active Task | Read Only |
|---|---|
| Draft or compile prompts (Tier-1 `M2`/`M4` default, opt-in Tier-2 `M5`/`M8`) | [methodology/composition.md](methodology/composition.md) |
| Adapt dense research or source material to a new audience/register | [methodology/adaptation.md](methodology/adaptation.md) |
| Revise drafts, apply edits, or log quarantined corrections | [methodology/revision.md](methodology/revision.md) |
| Verify factual fidelity, run `lexis check`, or run sentinel regressions | [methodology/evaluation.md](methodology/evaluation.md) |

## 2. Genre Move Cards (`genres/`)

Load only the target deliverable card matching `acb.genre`:

| Genre ID | Deliverable | Card |
|---|---|---|
| `DEL-01-ACAD` | Academic / Research Synthesis | [genres/DEL-01-ACAD.md](genres/DEL-01-ACAD.md) |
| `DEL-02-CONSULT` | Consulting / Advisory Brief | [genres/DEL-02-CONSULT.md](genres/DEL-02-CONSULT.md) |
| `DEL-03-FIELD` | Operator Field Guide / Runbook | [genres/DEL-03-FIELD.md](genres/DEL-03-FIELD.md) |
| `DEL-04-EMAIL` | Direct / Conversational Email | [genres/DEL-04-EMAIL.md](genres/DEL-04-EMAIL.md) |
| `DEL-05-ACTION` | Action Checklist / Decision Memo | [genres/DEL-05-ACTION.md](genres/DEL-05-ACTION.md) |
| `DEL-06-EXEC` | Executive Summary / Go-No-Go | [genres/DEL-06-EXEC.md](genres/DEL-06-EXEC.md) |
| `DEL-07-TECH` | Technical Engineering Guide | [genres/DEL-07-TECH.md](genres/DEL-07-TECH.md) |

## 3. Non-Negotiable Invariants

1. **7-Level Canonical Precedence Ladder:**
   `1. Factual, Epistemic & Disclosure Integrity (non-overridable)` > `2. Hard Task, Safety & Envelope Constraints` > `3. Recipient Comprehension & Actionability (ACB)` > `4. Mandatory Genre Contract Moves` > `5. Scoped Explicit Author Preferences` > `6. Situational Register & Local Tone (kept distinct)` > `7. Durable Inferred Voice Defaults`.
2. **Lowest-Complexity-First Generation:** Default to single-pass Tier-1 (`M2` lean rules or `M4` compact profile + ACB). Escalate to two-stage Tier-2 (`M5`/`M8`, neutral atomic factual brief -> fresh-context composition with `1` topic-disjoint exemplar) **only** when source and target registers are far apart or one neutral brief serves multiple deliverables.
3. **Per-Output Binary Hard Factual Gate:** Style polish never compensates for factual errors, invented commitments, or dropped decision-critical holds (`factual_gate == "PASS"` requires `material_factual_errors == 0`). Automated factual verifiers MUST receive **both** raw `source_text` and structured `claims`.
4. **Private Local Store Boundary & Quarantine:** Never store private writing samples, personal voice profiles, exemplars, or correction logs in `goetics/lexis` or any public repo. Keep private state strictly in `$XDG_CONFIG_HOME/lexis/` (or `--profile-dir`), enforce `synthetic_quarantine: true` on all corrections, and run `lexis check` before release.

## 4. Local CLI Quick Reference

- `lexis validate --kind <acb|voice-profile|correction-event> <file>` — validate Draft 2020-12 schema + runtime invariants.
- `lexis compile --acb <acb.json> [--profile <vp.json>] [--tier 1|2] [--mode M2|M4|M5|M8]` — compile portable prompt bundle + precedence log.
- `lexis check --draft <draft.md> --acb <acb.json> [--profile <vp.json>] [--numbers ...]` — deterministic pre-release gate.
- `lexis ingest <dir> [--profile-dir <dir>]` — local-only corpus ingestion + provisional profile proposal.
- `lexis feedback --profile-dir <dir> --event <event.json>` — log quarantined correction event.
- `lexis regress --candidate <vp.json> --active <vp.json> --panel <panel.json>` — frozen sentinel regression + atomic rollback.
