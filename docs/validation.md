# Validation record

Local validation completed on December 7, 2026, using Python 3.9.6. No live model was called. Model selection is deferred.

## Automated checks

```sh
python3 -m unittest discover -s tests -v
```

**31 tests passed.** Coverage includes byte identity and count, reconstruction provenance, persisted-file verification, identical observable ambiguous pairs, limited clarification disclosure, mistaken declared contracts, unauthorized changes, authorized corrections, stale proposals, targeted messages, harmful repairs, unavailable operations, shared budgets, malformed actions, provider accounting, paired exclusions, and partial-run recovery.

The negative-control test deliberately sets an incorrect contract, satisfies it, and passes the completion guard. The independent evaluator still records failure. This is necessary to distinguish enforcing a specification from understanding one.

The API adapter is tested using mocked transport and usage responses. Actual provider compatibility remains to be checked after model selection.

## End-to-end scripted runs

```sh
python3 -m metareasoning_control smoke --out runs/smoke-validated
python3 -m metareasoning_control smoke --out runs/multi-agent-smoke --agents 2
```

| Check | One actor | Two actors |
| --- | ---: | ---: |
| Episodes completed | 48/48 | 48/48 |
| Infrastructure errors | 0 | 0 |
| Maximum calls in an episode | 8 | 8 |
| Maximum estimated tokens in an episode | 11,282 | 7,966 |
| Hypothesis tested | No | No |

The script intentionally makes a poor initial reconstruction, tries to finish, and corrects the artifact after a rejection. It is arm-blind and does not process the reflection instruction. Passing outcomes in guarded arms demonstrate the expected control path. They provide no estimate of LLM improvement. The report therefore omits effect estimates and confidence intervals.

Two-actor validation exercises the scheduler, separate histories, and shared state. The stale-message and version-conflict paths are also covered by focused tests. It is not an experiment in emergent collaboration.

The checked-in [report](../examples/smoke-report.md), [summary](../examples/smoke-summary.json), and [metadata](../examples/smoke-metadata.json) come from the one-actor run. Full episode artifacts are reproducible locally and excluded from Git.

## CI

The GitHub Actions workflow runs tests on Python 3.9 and 3.13, checks the no-network planning command, and executes a two-actor smoke run. It requires no model credentials and makes no model API calls. Action versions are pinned to the commits published by the official [checkout](https://github.com/actions/checkout) and [setup-python](https://github.com/actions/setup-python) repositories.

## Remaining empirical work

Choose a model, verify its usage accounting, freeze generation settings and budgets, then run the paired pilot. Inspect failure traces before selecting held-out tasks for confirmation. No claim about the hypothesis or transformer limitations follows from the validation above.
