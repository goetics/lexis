# Genre Move Card: `DEL-07-TECH` (Technical Engineering Guide)

- **Target Objective:** `do` or `understand` | **Typical Tenor:** `peer` or `professional` | **Mode:** `written_brief` or `written_longform`
- **Epistemic Tags:** **Forbidden**. State verified behavior vs. unverified assumptions in plain engineering language.
- **Citation Mode:** `action_plus_keyed_links` (repo-relative paths only; zero machine-local paths).

## Mandatory Genre Contract Moves
1. **Problem / Symptom & Scope:** Define the exact failure mode, environment, and affected component.
2. **Root Cause & Invariant:** Explain the mechanism concisely without leaking raw research-note tags.
3. **Concrete Fix / Implementation:** Provide exact commands, config changes, or code contract steps.
4. **Verification & Rollback:** Supply deterministic pass/fail checks and safe recovery steps.

## Anti-Leakage & Failure Checks
- Strip machine-local paths (absolute home directories, Windows user paths, or local `file:` URIs) and raw epistemic brackets.
- Preserve exact error codes, flags, versions, and numeric limits.
