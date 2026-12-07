# Validation record

Version 0.2 validation completed on December 7, 2026, using Python 3.9.6. No live model was called. Model selection is deferred.

## Automated checks

```sh
python3 -m unittest discover -s tests -v
```

**53 tests passed.** Coverage includes byte identity and count, reconstruction provenance, persisted-file verification, identical observable ambiguous pairs, limited clarification disclosure, mistaken declared contracts, unauthorized changes, authorized corrections, stale proposals, targeted and delayed messages, harmful repairs, unavailable operations, shared budgets, malformed actions, provider accounting, paired exclusions, and partial-run recovery.

New tests cover ordinary completion without a contract, stateless checks that cannot relax guarded criteria, unsupported abstention, redundant clarification fields, question allowances, manifest tampering, renamed leaked cases, split isolation, blinded review exports, statistical clusters, conflicting snapshot proposals, discarded proposals that still consume tokens, and CLI generation/auditing without a model.

The negative-control test deliberately sets an incorrect contract, satisfies it, and passes the completion guard. The independent evaluator still records failure. This is necessary to distinguish enforcing a specification from understanding one.

The API adapter is tested using mocked transport and usage responses. Actual provider compatibility remains to be checked after model selection.

## End-to-end scripted runs

```sh
python3 -m metareasoning_control smoke --out runs/recovery
python3 -m metareasoning_control generate --split validation --variants 2 --suite-seed 17 --out runs/validation.json
python3 -m metareasoning_control smoke --manifest runs/validation.json --driver competent --max-calls 16 --max-tokens 60000 --out runs/competent
python3 -m metareasoning_control smoke --manifest runs/validation.json --driver competent --agents 2 --scheduler snapshot --message-delay 2 --max-calls 24 --max-tokens 90000 --out runs/coordination
```

| Check | Recovery driver | Competent driver | Competent snapshot pair |
| --- | ---: | ---: | ---: |
| Cases × arms | 12 × 5 | 24 × 5 | 24 × 5 |
| Episodes completed | 60/60 | 120/120 | 120/120 |
| Infrastructure errors | 0 | 0 | 0 |
| Maximum calls in an episode | 8 | 11 | 10 |
| Maximum estimated tokens in an episode | 13,213 | 21,701 | 12,902 |
| Hypothesis tested | No | No | No |

The recovery script intentionally makes a poor initial reconstruction and corrects it after a rejection. Its guarded arms succeed while unguarded arms fail. The competent script verifies before claiming completion and succeeds in all five arms. Both ignore treatment labels and reflection instructions. These contrasting outcomes exercise the harness; they provide no estimate of LLM improvement. Reports omit effect estimates and confidence intervals.

Snapshot validation exercises decisions made against the same state, separate histories, and shared accounting. The competent script does not send messages; focused tests exercise delayed-message delivery and conflicting writes. The validation is not an experiment in emergent collaboration or parallel inference speed.

The checked-in [recovery report](../examples/smoke-report.md), [competent report](../examples/competent-report.md), and [coordination report](../examples/coordination-report.md) have accompanying summaries and metadata. Full episode artifacts and candidate manifests are reproducible locally and excluded from Git. The development/validation manifest audit found no overlap in IDs, normalized prompts, source hashes, template IDs, or clusters. That audit does not establish semantic independence.

## CI

The GitHub Actions workflow runs tests on Python 3.9 and 3.13, checks the no-network planning command, and executes a two-actor smoke run. It requires no model credentials and makes no model API calls. Action versions are pinned to the commits published by the official [checkout](https://github.com/actions/checkout) and [setup-python](https://github.com/actions/setup-python) repositories.

## Remaining empirical work

Choose a model, verify its usage accounting, freeze generation settings and budgets, then run the paired pilot. Inspect failure traces before selecting held-out tasks for confirmation. No claim about the hypothesis or transformer limitations follows from the validation above.
