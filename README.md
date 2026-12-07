# Meta-reasoning and revision control

A runnable experiment for this hypothesis: **explicit meta-reasoning and control over revisions improve agent reliability.** It compares four agent loops on copying, reconstruction, and ambiguous requests, holding the model, tools, and inference allowance fixed.

**Status:** the environment, runner, model adapter, grader, reports, and tests are implemented. The design was committed first. Scripted validation is complete; model selection and live evaluation are pending. The smoke results are engineering checks, not evidence for the hypothesis.

Start with the [system design and architecture map](docs/design.md), [evaluation protocol](docs/protocol.md), or [validation record](docs/validation.md).

## The experiment

The motivating request is to recreate the same picture 100 times. If the emphasis is byte identity, copying solves the task. If the emphasis is reconstruction, the system must establish the features and tolerances that matter. That interpretation can itself be wrong.

This repository separates three things: the user's intended outcome, the agent's declared interpretation, and the artifact it actually produces. A verifier checks the artifact against the declared interpretation. An independent grader checks it against the intended outcome. A consistent execution of a mistaken interpretation still fails.

| Arm | Reflection instruction | Enforced revision and completion rules |
| --- | --- | --- |
| `baseline` | Ordinary agent instructions | No |
| `reflect` | Explicit meta-reasoning instruction | No |
| `guard` | Ordinary agent instructions | Yes |
| `combined` | Explicit meta-reasoning instruction | Yes |

There are 12 development cases. Faults include a missing copy, color drift, and a color repair that breaks geometry. Matched ambiguous requests have identical observable inputs and different intended outcomes. The optional two-agent mode uses separate conversation histories, a mailbox, versioned shared task state, and one shared budget.

## Run without a model

Python 3.9 or later; no runtime dependencies, credentials, or network access needed:

```sh
git clone https://github.com/sandguine/metareasoning-control.git
cd metareasoning-control
python3 -m unittest discover -s tests -v
python3 -m metareasoning_control plan
python3 -m metareasoning_control smoke --out runs/smoke
```

`plan` reports the configured episode and inference allowances without making calls. The default is 48 episodes, at most 576 model calls, and a configured aggregate allowance of 1,440,000 tokens. Each episode has a 30,000-token allowance and 12-call limit. Both actors share these limits in two-agent mode.

Use a fresh directory for every run:

```sh
python3 -m metareasoning_control smoke --out runs/two-agents --agents 2
python3 -m metareasoning_control list
```

The scripted driver intentionally starts with a poor reconstruction and then responds to rejection feedback. It ignores treatment labels and reflection prompts. Its guarded-arm advantage is built into this scenario: it tests whether enforcement and recovery work, not whether an LLM reasons better. See the labeled [example report](examples/smoke-report.md).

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
- `episode-*/`: source, immutable artifact batches, latest artifact manifest, actions, model calls, usage, and final result.

Runs are written to a `.partial` directory and renamed after reporting. Existing runs are never overwritten. A process crash leaves the partial directory available for inspection. Runtime/provider failures produce a finalized report marked incomplete or invalid as appropriate. Local run directories are Git-ignored.

## What this can establish

This is an artifact-control pilot using synthetic SVGs and deterministic reconstruction tools. It isolates interpretation, tool choice, clarification, and recovery. It does not measure perception, photorealistic image generation, or a fundamental limit of transformers. The first live comparison will measure the surrounding agent design with a fixed model.

The reflection prompt and deterministic guards are separate interventions. Improved completion under a guard can come from rejecting a bad action. Better meta-reasoning requires evidence in the choices and traces as well as the outcome. Fresh held-out tasks and budget sensitivity runs are needed before a broader claim. The [protocol](docs/protocol.md) spells out these boundaries.
