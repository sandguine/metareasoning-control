# Preparing the first live experiment

Design recorded before the next implementation pass. Implemented and validated in version 0.2; see the [validation record](validation.md). Model selection remains deferred.

## Comparisons

Keep the existing four-arm reflection/enforcement experiment. Add `ordinary`, which receives the request and action observations without a continuously supplied contract ledger. All arms can use a new stateless `check(criteria)` operation. Thus the ordinary agent can verify competently without adopting the ledger protocol. The combined-versus-ordinary comparison tests the full package; the original factorial comparison tests its reflection and enforcement components conditional on the shared ledger.

## Evaluation data

Generate immutable, checksummed manifests with development, validation, and test template pools. Keep ambiguous counterfactual pairs together. Audit cross-split IDs, normalized requests, source artifacts, and template identities. Record scenario clusters so repeated variants do not count as independent task families in uncertainty estimates. Generated test cases remain same-domain candidates; independent authorship and a freeze before model selection are still needed for a strong confirmatory test.

## Grading and costs

Record every clarification, including redundant fields and repeated questions. Apply the same question allowance to every arm. Require a structured limitation claim and supporting observable evidence for a credited abstention. Export a blinded human-review queue for question wording and explanation quality; automated checks will not claim to understand those texts.

Count verification work, tool execution, model time, actual tokens, and user questions separately. In particular, completion guards perform work even when that work requires no model call.

## Coordination

Make message delivery delay configurable. Add a snapshot scheduler: two actors propose against the same state, then the runtime applies their actions in order. This creates genuine stale proposals while keeping execution deterministic and the inference budget shared. It simulates overlapping decisions; it does not provide distributed execution or parallel API latency measurements.

## Validation before publication

Test ordinary completion without a ledger, unsupported abstention, question budgets, manifest tampering, cross-split leakage, cluster statistics, delayed delivery, conflicting proposals, and accounting for both actions when one actor terminates a snapshot round. Run scripted scenarios on validation data with both weak and competent drivers. These runs validate the machinery; live model results remain pending.
