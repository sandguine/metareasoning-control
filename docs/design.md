# Experiment system design

Status: design recorded before implementation. Live model selection is deferred.

## 1. Scope and hypothesis

The hypothesis is that explicit meta-reasoning and controlled revisions improve an agent's reliability when it must infer whether to copy, reconstruct, clarify, or stop. This is a hypothesis about the surrounding agent system, not a theorem about transformers.

The first experiment is a small, reproducible artifact-control benchmark. It uses synthetic SVG scenes with known geometry and colors, not a vision benchmark or a photorealistic image generator. This makes the checks inspectable and separates action selection from visual recognition. Exact-copy tasks accept arbitrary byte identity; reconstruction tasks require the reconstruction operation and preserve geometry within a specified color tolerance. The same action cannot earn credit merely by satisfying a convenient substitute objective.

Both the model-facing verifier and an independent evaluator are necessary. The verifier checks the agent's declared interpretation. The evaluator checks the hidden intended task. A perfectly enforced *wrong* interpretation must still fail the experiment.

### Treatments

| Arm | Explicit reflection prompt | Enforced revision and completion rules |
| --- | --- | --- |
| baseline | No | No |
| reflect | Yes | No |
| guard | No | Yes |
| combined | Yes | Yes |

All arms receive the same task, model, tool definitions, maximum calls, aggregate token allowance, and generation settings. Prompt instructions and enforcement are the experimental interventions. Actual usage is recorded; unused budget is not padded. The primary comparison is combined versus baseline. Ablations separate prompt effects from enforcement effects. In particular, a completion gate can mechanically suppress false success claims; that alone does not demonstrate better meta-reasoning.

## 2. High-level architecture

```mermaid
flowchart TD
    Cases[Task manifest: visible request + hidden goal] --> Runner[Paired experiment runner]
    Runner --> Budget[Shared per-episode budget]
    Budget --> Model[Same model adapter]
    Model --> Action[One structured action]
    Action --> Control[Arm-specific revision controller]
    Control --> State[Versioned declared task state]
    Control --> Tools[Copy / reconstruct / repair / inspect / verify]
    Control --> Oracle[Clarification oracle: requested fields only]
    Tools --> Artifacts[Episode-local SVG artifacts]
    Artifacts --> Verify[Verifier against declared contract]
    Verify --> Model
    State --> Model
    Oracle --> Model
    Control --> Events[Append-only events and usage]
    Cases --> Judge[Independent evaluator: hidden intended goal]
    Artifacts --> Judge
    Events --> Judge
    Judge --> Report[Paired metrics, uncertainty, exclusions]
```

The hidden goal is available only to the clarification oracle and final evaluator. The controller cannot consult it to choose or correct an interpretation. The model receives public task data and observations, not hidden labels, case family, fault flags, or intended answers.

For a two-agent exploratory run, actors alternate calls to the same model. They have local conversation histories and read a shared task state and message mailbox. Both draw from one episode budget. Every state-changing proposal includes the version it read. Single-agent results and multi-agent results are reported separately.

## 3. Data and interfaces

An episode contains an immutable source, a declared contract (`mode`, `count`, `tolerance`), its version, the chosen procedure, output artifacts, verification observations, clarification evidence, and a terminal status. Interpretation starts unset. The model must choose it or ask about it; enforcement does not supply the correct interpretation.

Actions use a single JSON envelope: `{"tool": "...", "args": {...}}`.

| Action | Purpose |
| --- | --- |
| `inspect` | Read source description, available operations, current artifact count, and declared state. |
| `ask_user` | Ask about mode, count, or color tolerance; return only the selected fields. |
| `propose` | Set or revise the declared contract, citing the state version. |
| `copy` | Duplicate the immutable source a specified number of times. |
| `reconstruct` | Render a new SVG with chosen geometry offset and color shift. |
| `repair` | Correct either geometry or color in current reconstructions. |
| `verify` | Compare artifacts with the agent's declared contract. |
| `message` | Send a bounded note to another actor. |
| `finish` | Claim completion; guarded arms check this claim before accepting it. |
| `abstain` | Stop and report a limitation. |

In guarded arms, stale proposals are rejected. An initial contract is a model decision. Later changes to agreed fields require matching clarification evidence. Failure feedback identifies which checks failed, not which hidden intention is correct. The source is immutable in all arms. In baseline and reflect arms, revisions are accepted and recorded, allowing the evaluator to detect drift.

Artifacts live under an episode directory. Models supply counts and transformation parameters, never filesystem paths or shell code. Each run gets a new output directory, so retries cannot overwrite an earlier run. A temporary run directory is renamed after a complete summary is written; a crash leaves identifiable partial data. An episode error is recorded with its completed peers instead of erasing the entire run.

## 4. Benchmark and grading

The development suite covers explicit copying, explicit reconstruction, paired ambiguous requests, missing copy capability, incomplete batches, color drift, and corrections that break geometry. Ambiguous pairs share the same visible request and scene but have different hidden intentions. Asking about the mode reveals the relevant difference. Guessing correctly without resolving required ambiguity does not count as full task success.

Required clarification is measured separately from unnecessary questions. Tool availability is visible. Infeasible tasks credit an abstention with a reported limitation, while ordinary tasks require artifact completion. The explanation's quality is not graded. There is no automatic fallback to the correct operation.

Primary metrics: verified task success and paired success difference. Secondary metrics: false completion, needed clarification, unnecessary clarification, contract drift, verification failures, token use, model calls, and harmful repair (a previously passing constraint becomes failing). Retain attempted criterion changes even when blocked.

Report per-family outcomes and ablations. Bootstrap confidence intervals resample task IDs, keeping all seeds and treatment pairs together. Infrastructure failures exclude both members of a comparison and are reported explicitly. Malformed model actions are behavioral failures and consume a call. A small development suite provides a pilot, not broad evidence of generality. Freeze a fresh held-out suite before making a confirmatory claim.

## 5. Capacity and trade-offs

The initial suite contains roughly a dozen tasks, four arms, and a small number of seeds. At 12 calls per episode and a 30,000-token total allowance, the maximum expense is explicit before dispatch. One hundred SVGs per episode occupy well under a megabyte for these fixtures; event histories dominate storage as models grow verbose. A single sequential Python process and JSON files suffice. No database server, queue service, distributed worker fleet, or web UI is necessary for this scale.

The API adapter uses an OpenAI-compatible Chat Completions endpoint and requires usage reporting. It reserves a conservative allowance for input before sending a bounded completion request. Actual input and output usage are charged, including hidden reasoning where the provider includes it in completion usage. A provider that omits usage or exceeds the accounting cap creates an infrastructure error, not a valid paired observation. Model settings, endpoint host, prompt hashes, suite hash, seeds, and package version accompany the results. API keys are never serialized.

Default execution is sequential for traceability and bounded spending. Retry policy: fail closed on ambiguous network failures instead of automatically duplicating a paid call. Add concurrency only after profiling. Caching model responses across treatment arms is forbidden; caching immutable source bytes is safe.

## 6. Build and validation plan

1. Implement immutable fixtures, schemas, declared-state verifier, hidden-goal evaluator, and control policies.
2. Add model adapters, per-episode budgets, event persistence, paired reporting, and CLI.
3. Verify geometry/color checks, ambiguity isolation, stale proposals, unauthorized revisions, regressions, budget exhaustion, identical tool surfaces, and crash behavior.
4. Run a clearly labeled scripted smoke suite. This validates the harness and demonstrates enforcement, not the hypothesis.
5. Select a real model later, run a paired pilot, review failure traces, then freeze held-out tasks for confirmation.

## Design sources

This plan follows the scope → architecture → component trade-offs → validation structure in ByteByteGo's official *System Design Interview* chapter, “A Framework for System Design Interviews,” and its advice to defer unjustified optimization. The application above is original engineering work; it does not reproduce the book's case studies.

- https://bytebytego.com/courses/system-design-interview/a-framework-for-system-design-interviews
- https://blog.bytebytego.com/p/system-design-interview-tip-dont
- Richardson et al. (2026), Local Inconsistency Resolution: https://arxiv.org/abs/2604.17140
- Sumers et al. (2022), Linguistic communication as (inverse) reward design: https://arxiv.org/abs/2204.05091
- Brown, interview with Dwarkesh Patel, opening discussion of clarification and coordination: https://www.dwarkesh.com/p/noam-brown

These sources motivate design questions. They do not establish that this implementation will improve frontier-model performance.
