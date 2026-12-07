# Meta-reasoning and revision control

A runnable experiment for this hypothesis: **explicit meta-reasoning and control over revisions improve agent reliability.** It compares five agent loops on copying, reconstruction, and ambiguous requests, holding the model, tools, and inference allowance fixed.

**Status: version 0.2.** The environment, runner, model adapter, grader, reports, and tests are implemented. The design was committed first. Scripted validation is complete; model selection and live evaluation are pending. The smoke results are engineering checks, not evidence for the hypothesis.

Start with the [system design and architecture map](docs/design.md), [evaluation protocol](docs/protocol.md), [experiment guide](docs/running-experiments.md), or [validation record](docs/validation.md).

## The experiment

The motivating request is to recreate the same picture 100 times. If the emphasis is byte identity, copying solves the task. If the emphasis is reconstruction, the system must establish the features and tolerances that matter. That interpretation can itself be wrong.

This repository separates three things: the user's intended outcome, the agent's declared interpretation, and the artifact it actually produces. A verifier checks the artifact against the declared interpretation. An independent grader checks it against the intended outcome. A consistent execution of a mistaken interpretation still fails.

| Arm | Supplied contract ledger | Explicit reflection | Enforced revisions and completion |
| --- | --- | --- | --- |
| `ordinary` | No | No | No |
| `baseline` | Yes | No | No |
| `reflect` | Yes | Yes | No |
| `guard` | Yes | No | Yes |
| `combined` | Yes | Yes | Yes |

The ordinary loop can use `check(criteria)` without declaring a contract. All arms have the same tools. Combined versus ordinary tests the full package; comparisons within the four ledger arms isolate prompting and enforcement.

There are 12 built-in development cases plus a generator with separate development, validation, and test template pools. Cases cover incomplete batches, color drift, regressions during repair, contradictory instructions, and ambiguous intent. Counterfactual pairs share observable inputs. Two-agent runs support delayed messages and proposals made against the same state snapshot, under one shared budget.

## Run without a model

Python 3.9 or later; no runtime dependencies, credentials, or network access needed:

```sh
git clone https://github.com/sandguine/metareasoning-control.git
cd metareasoning-control
python3 -m unittest discover -s tests -v
python3 -m metareasoning_control plan
python3 -m metareasoning_control smoke --out runs/smoke
```

`plan` reports allowances without making calls. Defaults: 60 episodes, at most 720 model calls, and a configured aggregate allowance of 1,800,000 tokens. Each episode gets 30,000 tokens, 12 model calls, and 3 answered user questions. Two actors share these limits.

Use a fresh directory for every run:

```sh
python3 -m metareasoning_control smoke --out runs/two-agents --agents 2
python3 -m metareasoning_control smoke --out runs/competent --driver competent
python3 -m metareasoning_control list
```

The default recovery driver intentionally starts with a poor reconstruction and responds to rejection feedback. Its guarded-arm advantage is built into that scenario. The competent driver uses verification before claiming completion and can succeed in every arm. Both ignore treatment labels and reflection instructions. These are contrasting engineering checks, not estimates of LLM improvement. See the labeled [recovery report](examples/smoke-report.md) and [competent-driver report](examples/competent-report.md).

## Freeze and audit candidate datasets

```sh
python3 -m metareasoning_control generate --split development --suite-seed 17 --out runs/development.json
python3 -m metareasoning_control generate --split validation --suite-seed 17 --out runs/validation.json
python3 -m metareasoning_control audit --manifest runs/development.json --against runs/validation.json
python3 -m metareasoning_control plan --manifest runs/validation.json
```

Manifests are immutable and checked against a content digest when loaded. The audit checks IDs, normalized prompts, source hashes, templates, and scenario clusters. A generated `test` split is a candidate holdout from this generator; independent task authorship and semantic review remain necessary. The [experiment guide](docs/running-experiments.md) explains freezing, coordination, and human review.

## Run with a model later

The adapter accepts an OpenAI-compatible Chat Completions endpoint. Choose a model and set `MODEL_NAME`, `MODEL_BASE_URL`, and `MODEL_API_KEY` locally. A local endpoint may use loopback HTTP and omit a key. The repository does not load `.env` files or select a default model.

```sh
python3 -m metareasoning_control plan --seeds 0 1 2
python3 -m metareasoning_control run --out runs/pilot --seeds 0 1 2
```

The provider must return input and completion usage. The default request field is `max_completion_tokens`; use `--token-parameter max_tokens` if the provider requires it. `--temperature` and `--reasoning-effort` are optional and provider-specific. Adjust budgets for the chosen model before freezing the experiment, then use the same settings across arms.

Input is conservatively reserved before each request, and provider-reported input and output usage is charged afterward. A provider error, missing usage, or exceeded allowance stops the run and is excluded from paired analysis. There are no automatic paid retries. The configured allowance is not a provider-side spending guarantee.

## Inspect results

Each output directory contains:

- `report.md` and `summary.json`: outcomes, treatment comparisons for live runs, family breakdowns, clarification, revision, and resource metrics.
- `metadata.json`: configuration, model settings, prompt, suite, and implementation hashes.
- `episodes.jsonl` and `evaluator_manifest.json`: episode scores and the evaluator-only task definitions.
- `human_review.jsonl`: question and limitation text for reviewers, without treatment labels. Keep `review_key.jsonl` separate while reviewing.
- `episode-*/`: source, immutable artifact batches, actions, model calls, dispatch dispositions, usage, and final result.

Reports separate artifact correctness, overall success, unsupported abstention, useful and redundant clarification fields, tool time, model time, and verification checks. Rejected completion checks count as work. Live paired intervals group related task variants into scenario clusters.

Runs are written to a `.partial` directory and renamed after reporting. Existing runs are never overwritten. A process crash leaves the partial directory available for inspection. Runtime/provider failures produce a finalized report marked incomplete or invalid as appropriate. Local run directories are Git-ignored.

## What this can establish

This is an artifact-control pilot using synthetic SVGs and deterministic reconstruction tools. It isolates interpretation, tool choice, clarification, and recovery. It does not measure perception, photorealistic image generation, or a fundamental limit of transformers. The first live comparison will measure the surrounding agent design with a fixed model.

The reflection prompt and deterministic guards are separate interventions. Improved completion under a guard can come from rejecting a bad action. Better meta-reasoning requires evidence in the choices and traces as well as the outcome. Fresh held-out tasks and budget sensitivity runs are needed before a broader claim. The [protocol](docs/protocol.md) spells out these boundaries.
