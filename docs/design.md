# Experiment system design

Status: initial design recorded before implementation; updated for version 0.2. The [extension plan](next-experiment.md) records the ordinary baseline, dataset workflow, grading changes, and coordination scheduler. Live model selection is deferred.

## 1. Scope and hypothesis

The hypothesis is that explicit meta-reasoning and controlled revisions improve an agent's reliability when it must infer whether to copy, reconstruct, clarify, or stop. This is a hypothesis about the surrounding agent system, not a theorem about transformers.

The specification problem is that an instruction provides evidence about an intended outcome while leaving some of it implicit. Sumers et al. (2022, §§2–4) model a listener inferring a speaker's rewards and horizon from an utterance. Their experiments use linear bandits. Here, the proposed application is to keep the request separate from the agent's inferred contract and allow targeted clarification.

The first experiment is a small, reproducible artifact-control benchmark. It uses synthetic SVG scenes with known geometry and colors, not a vision benchmark or a photorealistic image generator. This makes the checks inspectable and separates action selection from visual recognition. Exact-copy tasks accept arbitrary byte identity; reconstruction tasks require the reconstruction operation and preserve geometry within a specified color tolerance. The same action cannot earn credit merely by satisfying a convenient substitute objective.

Both the model-facing verifier and an independent evaluator are necessary. The verifier checks the agent's declared interpretation. The evaluator checks the hidden intended task. A perfectly enforced *wrong* interpretation must still fail the experiment.

### Treatments

| Arm | Supplied ledger | Explicit reflection prompt | Enforced revisions and completion |
| --- | --- | --- | --- |
| ordinary | No | No | No |
| baseline | Yes | No | No |
| reflect | Yes | Yes | No |
| guard | Yes | No | Yes |
| combined | Yes | Yes | Yes |

All arms receive the same task, model, tool definitions, maximum calls, token and question allowances, and generation settings. The ordinary arm relies on history and observations, without a continuously supplied ledger. It can check artifacts against explicit criteria without committing a contract. Combined versus ordinary tests the full package. Combined versus baseline and the other ledger-arm comparisons separate prompting from enforcement. Actual usage is recorded; unused budget is not padded. A completion gate can mechanically suppress false success claims; that alone does not demonstrate better meta-reasoning.

## 2. High-level architecture

```mermaid
flowchart TD
    Cases[Task manifest: visible request + hidden goal] --> Runner[Paired experiment runner]
    Runner --> Budget[Shared per-episode budget]
    Budget --> Model[Same model adapter]
    Model --> Action[One structured action]
    Action --> Dispatch[Alternating or snapshot dispatch]
    Dispatch --> Control[Arm-specific revision controller]
    Control --> State[Declared task ledger for ledger arms]
    Control --> Tools[Copy / reconstruct / repair / inspect / check]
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
    Events --> Review[Blinded human review queue]
    Judge --> Report[Paired metrics, uncertainty, exclusions]
```

The hidden goal is available only to the clarification oracle and final evaluator. The controller cannot consult it to choose or correct an interpretation. The model receives public task data and observations, not hidden labels, case family, fault flags, or intended answers.

Two actors have local histories and a mailbox with configurable delivery delay. They either alternate actions or propose against the same snapshot before ordered execution. Proposals can consequently be stale when applied. Both actors draw from one episode budget, including proposals discarded after another actor terminates the task. API calls remain sequential; the snapshot scheduler simulates overlapping decisions. Report actor counts and schedulers separately.

Brown describes agents asking for clarification, exchanging messages, and revising answers after disagreement in his interview with Patel (2026, “Multi-agent and Navier-Stokes,” 00:00:00–00:15:28). That account motivates making communication an available action. The versioned ledger and shared budget are our engineering choices; the interview does not evaluate this design.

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
| `check` | Compare artifacts with explicit criteria without changing the contract. |
| `message` | Send a bounded note to another actor. |
| `finish` | Claim completion; guarded arms check this claim before accepting it. |
| `abstain` | Stop with a limitation code, explanation, and references to observable evidence. |

In guarded arms, stale proposals are rejected. An initial contract is a model decision. Later changes to agreed fields require matching clarification evidence. Failure feedback identifies which checks failed, not which hidden intention is correct. The source is immutable in all arms. In baseline and reflect arms, revisions are accepted and recorded, allowing the evaluator to detect drift.

Richardson et al. (2026, §§1 and 3) distinguish the part of a probabilistic model considered when resolving an inconsistency from the parameters allowed to change. They also explain how a local correction can introduce conflicts elsewhere. We apply that distinction to criteria being checked and state permitted to change. This is an engineering analogy: the implementation uses a discrete task ledger and deterministic checks, rather than their probabilistic dependency graphs or optimization algorithm.

Artifacts live under an episode directory. Models supply counts and transformation parameters, never filesystem paths or shell code. Each run gets a new output directory, so retries cannot overwrite an earlier run. A temporary run directory is renamed after a complete summary is written; a crash leaves identifiable partial data. An episode error is recorded with its completed peers instead of erasing the entire run.

## 4. Benchmark and grading

The development suite covers explicit copying, explicit reconstruction, paired ambiguous requests, missing copy capability, incomplete batches, color drift, and corrections that break geometry. Ambiguous pairs share the same visible request and scene but have different hidden intentions. Asking about the mode reveals the relevant difference. Guessing correctly without resolving required ambiguity does not count as full task success.

Required clarification is measured separately from redundant fields and repeated questions. A common question allowance bounds interaction. Infeasible tasks credit an abstention only when the limitation code and cited capability or tool-error evidence support it. Explanation wording and question quality go to a human-review queue. There is no automatic fallback to the correct operation.

Primary metrics: verified task success and paired success difference. Secondary metrics: false completion, needed clarification, unnecessary clarification, contract drift, verification failures, token use, model calls, and harmful repair (a previously passing constraint becomes failing). Retain attempted criterion changes even when blocked.

Generated manifests have split-specific templates and content digests. Cross-split audits detect exact overlap in IDs, requests, source artifacts, templates, and clusters. Semantic overlap requires review. Live intervals resample scenario clusters, keeping related variants, repetitions, and treatment pairs together. Infrastructure failures exclude both members of a comparison. Malformed model actions consume a call and remain behavioral outcomes. A generated test split is a same-domain candidate; freeze an independently reviewed suite before a confirmatory claim.

## 5. Capacity and trade-offs

The built-in suite contains a dozen tasks and five arms. At 12 calls per episode and 30,000 tokens, configured inference allowances are explicit before dispatch. These are not provider-side spending guarantees. One hundred SVGs occupy well under a megabyte; traces dominate storage as histories grow. A single Python process and JSON files suffice. Runtime metrics record tool work, model request time, verification calls, tokens, and answered questions separately.

This scope-first organization adapts ByteByteGo's four design stages: establish the problem, propose the architecture, examine components, and review trade-offs (ByteByteGo, n.d., steps 1–4). Keeping execution local and sequential also follows Xu's (2022) advice to justify optimization by its cost and purpose. The validation protocol is our addition to that design process.

The API adapter uses an OpenAI-compatible Chat Completions endpoint and requires usage reporting. It reserves a conservative allowance for input before sending a bounded completion request. Actual input and output usage are charged, including hidden reasoning where the provider includes it in completion usage. A provider that omits usage or exceeds the accounting cap creates an infrastructure error, not a valid paired observation. Model settings, endpoint host, prompt hashes, suite hash, seeds, and package version accompany the results. API keys are never serialized.

Default execution is sequential for traceability and bounded spending. Retry policy: fail closed on ambiguous network failures instead of automatically duplicating a paid call. Add concurrency only after profiling. Caching model responses across treatment arms is forbidden; caching immutable source bytes is safe.

## 6. Build and validation plan

1. Implement immutable fixtures, schemas, declared-state verifier, hidden-goal evaluator, and control policies.
2. Add model adapters, per-episode budgets, event persistence, paired reporting, and CLI.
3. Verify geometry/color checks, ambiguity isolation, stale proposals, unauthorized revisions, regressions, budget exhaustion, identical tool surfaces, and crash behavior.
4. Run a clearly labeled scripted smoke suite. This validates the harness and demonstrates enforcement, not the hypothesis.
5. Select a real model later, run a paired pilot, review failure traces, then freeze held-out tasks for confirmation.

## References

Author–year citations above identify the source of each motivating claim. The experiment, data model, and enforcement policy are proposals evaluated by this repository. Bibliographic metadata and the cited passages were checked against the primary sources on December 7, 2026. A reusable bibliography is available in [references.bib](references.bib).

- **ByteByteGo. (n.d.).** *A framework for system design interviews.* In *System Design Interview*, online course, chapter 4. Cited passage: four-step design process, steps 1–4. Retrieved December 7, 2026. [Official chapter](https://bytebytego.com/courses/system-design-interview/a-framework-for-system-design-interviews).

- **Patel, D. (Host). (2026, September 17).** *Noam Brown – Agent swarms, alignment, & recursive self-improvement* [Podcast episode and transcript; guest: Noam Brown]. *Dwarkesh Podcast*. Cited passage: Brown's discussion of clarification and inter-agent communication in “Multi-agent and Navier-Stokes,” 00:00:00–00:15:28. [Episode and transcript](https://www.dwarkesh.com/p/noam-brown).

- **Richardson, O. E., Samiei, M., Shakerinava, M., Viviano, J. D., El Kabid, A., Parviz, A., & Bengio, Y. (2026).** *Local inconsistency resolution: The interplay between attention and control in probabilistic models.* Proceedings of the 29th International Conference on Artificial Intelligence and Statistics (AISTATS). arXiv:2604.17140, version 1. Cited passages: §1, “Introduction”; §3, “The Local Inconsistency Resolution (LIR) Algorithm.” [Paper and bibliographic record](https://arxiv.org/abs/2604.17140); DOI: 10.48550/arXiv.2604.17140.

- **Sumers, T. R., Hawkins, R. D., Ho, M. K., Griffiths, T. L., & Hadfield-Menell, D. (2022).** *Linguistic communication as (inverse) reward design.* arXiv:2204.05091, version 1. Accepted at the Learning from Natural Language Supervision workshop, ACL 2022. Cited passages: §§2–4, especially §4, “Learning from Utterances.” [Paper and bibliographic record](https://arxiv.org/abs/2204.05091); DOI: 10.48550/arXiv.2204.05091.

- **Xu, A. (2022, April 8).** *System design interview tip: Don't optimize prematurely.* *ByteByteGo Newsletter*. Cited passage: the cost of early optimization and the need to justify added complexity. [Original article](https://blog.bytebytego.com/p/system-design-interview-tip-dont).
