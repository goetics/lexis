# Audience Adaptation & Anti-Leakage Methodology

## 1. Audience & Communication Brief (`acb.v1.json`)

Lock situational inputs before drafting:
- `recipient_role` and `prior_knowledge` (`none | familiar | expert`).
- `communication_objective` (`understand | decide | feel | do`) and optional `speech_act` / `decision_context`.
- `genre` (`DEL-01-ACAD`..`DEL-07-TECH` or `other`).
- `register` (`field`, `tenor`, `mode`) kept strictly distinct from `local_tone` (affective stance such as `candid`, `reassuring`, `urgent`, `neutral`).
- `word_envelope` (`min_words >= 1`, `min_words <= max_words`) when length is bounded.

## 2. Preventing Source-Style Leakage

1. **Genre-Conditioned Tag Stripping:** Never emit `[EMPIRICAL]`, `[SYNTHETIC-MODEL]`, `[INFERENCE]`, `[OPEN]`, `[VENDOR]`, or `[THEORETICAL]` on non-academic genres (`genre != "DEL-01-ACAD"`). Translate epistemic caveats into plain-language holds attached directly to the actions they govern.
2. **Distant-Register Decoupling:** When adapting dense research into `DEL-03-FIELD`, `DEL-04-EMAIL`, or `DEL-06-EXEC`, use Tier-2 (`M5`/`M8`) neutral brief extraction if single-pass output echoes source headings or bureaucratic syntax.
3. **Topic-Disjoint Exemplars:** Any exemplar supplied to `M8` MUST be matched by metadata (`genre`, `tenor`, `communication_objective`) and strictly topic-disjoint from the target deliverable.
