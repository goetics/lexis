# Composition Methodology (Lowest-Complexity-First)

## 1. Tier Selection

- **Default — Tier 1 Single-Pass Lean Control (`M2` / `M4`):**
  - Use `M2` (concise ACB + genre moves + anti-leakage editorial rules) when no local Voice Profile is active.
  - Use `M4` (compact layered `voice-profile.v1.json` + ACB) when an approved local Voice Profile is supplied.
  - Single-pass control eliminates epistemic tag leakage at ~1.01x input tokens and lowest latency.
- **Opt-In Escalation — Tier 2 Two-Stage Decoupled Composition (`M5` / `M8`):**
  - Escalate ONLY when (a) source and target registers are far apart and Tier-1 still leaks source phrasing/structure, or (b) one neutral factual brief serves multiple deliverables.
  - Stage 1 extracts an immutable neutral atomic factual brief (claims, exact numbers/units, decision-critical holds, provenance).
  - Stage 2 composes in a fresh context from the neutral brief without raw source prose (`M5` without exemplar; `M8` with `1` topic-disjoint exemplar).

## 2. Precedence Enforcement

Compile every prompt with `lexis compile` so conflicts across the 7-level ladder are resolved deterministically and logged (`active_rules` vs `suppressed_rules`).

## 3. Explicitly Deferred Patterns (Do NOT Use)

- Always-on 3-stage `M6` planning (higher latency/tokens without outperforming `M5`).
- Co-generated inline clause maps inside reader-facing prose.
- Raw stylometric, function-word, or sentence-count generation quotas.
- Vector embedding style-RAG for small exemplar libraries or per-user LoRA/DPO fine-tuning.
