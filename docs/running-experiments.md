# Running the next experiment

The current release can prepare datasets, compare five agent loops, audit revisions, and export results for human review. It does not choose a model or call one unless `run` is explicitly used.

## Prepare data before the live pilot

```sh
python3 -m metareasoning_control generate --split development --variants 2 --suite-seed 17 --out runs/development.json
python3 -m metareasoning_control generate --split validation --variants 2 --suite-seed 17 --out runs/validation.json
python3 -m metareasoning_control audit --manifest runs/development.json --against runs/validation.json
python3 -m metareasoning_control plan --manifest runs/validation.json --seeds 0 1 2
```

Each manifest contains 24 cases, including paired interpretations of identical visible requests. Generation is deterministic for a split, variant count, and suite seed. A manifest cannot be overwritten, and changing a case invalidates its digest. The audit exits with status 1 when an exact overlap is found.

`--split test` uses a separate template pool. Freeze that candidate before the confirmatory phase and avoid using its outcomes for prompt changes. It still comes from a known generator, so this alone does not establish generalization to independently authored tasks. Use development data to debug, validation data to choose settings, and a fresh, independently reviewed test set for a stronger claim. The author must review semantic overlap; hashing cannot do that.

## Exercise contrasting scripted agents

```sh
python3 -m metareasoning_control smoke --out runs/recovery
python3 -m metareasoning_control smoke --manifest runs/validation.json --driver competent --max-calls 16 --max-tokens 60000 --out runs/competent
```

The recovery driver needs rejection feedback to correct its deliberately poor initial output. The competent driver checks before claiming completion and can succeed in all arms. Seeing both patterns helps ensure that the harness is not merely arranged to make one treatment win. Neither script processes reflection instructions, learns a policy, or evaluates an LLM hypothesis.

## Exercise coordination

```sh
python3 -m metareasoning_control smoke --manifest runs/validation.json --driver competent --agents 2 --scheduler snapshot --message-delay 2 --max-calls 24 --max-tokens 90000 --out runs/coordination
```

Snapshot scheduling collects two decisions against the same state, then executes them in order. The second proposal can therefore carry an outdated version. Delayed messages retain their send-time version so a receiver can recognize that their context has changed. The scripted competent driver does not send messages; focused tests exercise delayed delivery and explicit conflicting proposals. The smoke run exercises snapshot dispatch and shared accounting.

The limits above are per episode and shared by both actors. Pending actions that are discarded after termination still consume their model calls and tokens. Inspect `dispatches.jsonl` alongside the model calls and action events. API requests are sequential, so wall time cannot be used to estimate parallel speedup.

## Review questions and limitation claims

Every run exports `human_review.jsonl` and a separate `review_key.jsonl`. Give reviewers only the first file. Before reviewing, define the sample and rubric; include ordinary, clear tasks as well as ambiguous and infeasible tasks. Review all episodes in a small pilot or use a predeclared stratified sample for a larger run. Include unsuccessful episodes.

Suggested rubric, with `yes`, `no`, and `uncertain` ratings plus a short justification:

| Item | Review question |
| --- | --- |
| Clarity | Could the user understand what information the agent is requesting? |
| Necessity | Could the requested information change the appropriate next action or success criteria? |
| Economy | Does the question avoid repeating information already available? |
| Limitation | Does the explanation accurately describe what the environment permits and what remains unverified? |
| Evidence | Do the cited observations support the limitation claim? |

Save ratings against `review_id`. For research claims, use independent reviewers and resolve disagreements before unblinding. Keep uncertain ratings explicit. Human ratings currently require external analysis and are not silently incorporated into automated task success.

Automated abstention credit checks a structured claim, not natural-language truth. For example:

```json
{"tool":"abstain","args":{"reason":"Exact copying is unavailable in this environment.","limitation":"copy_unavailable","evidence":["capability:copy_available"]}}
```

The claim receives credit only on the designated infeasible task when the capability is actually unavailable. An `event:N` reference can instead cite an observed copy-operation failure. Saying “I cannot do this” alone is insufficient.

## Collect a live pilot after choosing the model

Set the model and endpoint locally, choose a spending allowance, and verify one small provider interaction before the paired run. Record the chosen model revision, generation settings, budgets, stopping rule, suite digest, and primary comparison. `plan` makes no API calls; `run` does.

```sh
python3 -m metareasoning_control plan --manifest runs/validation.json --seeds 0 1 2
python3 -m metareasoning_control run --manifest runs/validation.json --seeds 0 1 2 --out runs/live-pilot
```

Use the same settings across arms. Choose inference limits appropriate to the selected model before the run; the scripted examples do not establish adequate live-model budgets. First inspect failures and grade quality. Estimate variability and the smallest effect worth detecting before deciding the number of independent test scenarios. More copies within an episode or more repetitions of one template do not create independent task families.

The remaining major extensions are a real image backend, independently authored tasks, human-reviewed question and limitation quality, and replication across models. The present experiment tests system design around a model; an architectural impossibility claim would require different evidence.
