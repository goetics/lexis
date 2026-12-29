# Revision & Quarantined Feedback Methodology

## 1. Separating Edits by Scope

Every post-draft edit or author correction belongs to one of two buckets:
- **Non-Promotable (`this_draft_only` or `factual_or_caveat_repair`):** Repairs to facts, numbers, caveats, or one-off task tweaks apply ONLY to the current draft. Both `correction-event.v1.json` and `lexis feedback` forbid setting `disposition: "promoted_to_profile"` on these events.
- **Candidate Profile Updates (`scoped_context` or `global_durable`):** Explicit author preferences or edits recurring across `>= 2` independent contexts queue as `queued_for_profile_review` with counterexamples checked. Unedited acceptance carries zero affirmative weight.

## 2. Mandatory Synthetic Quarantine

- Every `correction-event.v1.json` MUST set `synthetic_quarantine: true`.
- Never ingest LLM-generated or post-edited drafts back into the author's authentic baseline corpus (`lexis feedback` and `lexis ingest` enforce this quarantine boundary).
- Store all correction logs and voice profiles strictly in `$XDG_CONFIG_HOME/lexis/` or an explicit `--profile-dir` outside `goetics/lexis`.
