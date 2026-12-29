# Evaluation, Hard Factual Gate & Regression Methodology

## 1. Per-Output Binary Hard Factual Gate

- Style quality NEVER compensates for factual errors, invented commitments, or dropped decision-critical holds.
- Invariant: `factual_gate == "PASS"` requires `material_factual_errors == 0` (plus zero invented commitments and zero dropped critical holds). Any contradictory judge output is deterministically adjudicated as `FAIL`.
- Every automated factual verification prompt MUST supply **both** raw `source_text` and the structured `claims` inventory (use `build_factual_verification_prompt`).

## 2. Deterministic Pre-Release Gate (`lexis check`)

Run `lexis check` before releasing any reader-facing deliverable:
1. Zero leaked epistemic tags on non-academic genres (`genre != "DEL-01-ACAD"`).
2. Negative-constraint / AI-slop phrase checks honoring explicit `exceptions`.
3. Boundary-safe, non-locator critical-number/unit recall (locators like `parse.py:151` stripped first; `$50` never matches `$5`).
4. 4-gram containment and LCS copying checks across ALL supplied exemplars AND contrastive corrections.
5. Word-envelope compliance (`min_words <= wc <= max_words`) and zero machine-local path leakage.

## 3. Sentinel Regression & Atomic Rollback (`lexis regress`)

Before adopting any updated `voice-profile.v1.json` or base-model change, run `lexis regress` against a frozen sentinel task panel. On any regression, atomically retain or restore the last approved profile bundle.
