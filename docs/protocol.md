# Evaluation protocol

This is the protocol for the development pilot. The live model and confirmatory dataset have not been selected. Freeze them before collecting a result intended to support the hypothesis.

## Question and interventions

Does explicit meta-reasoning plus control over revisions improve verified task success at a fixed inference allowance? `combined` minus `ordinary` tests the full package, including supplied task memory. Within the four ledger arms, `combined` minus `baseline`, together with `reflect` and `guard`, separates prompting from enforcement. Specify the primary comparison before collecting live results. These are system-level comparisons with one model, not comparisons of model architectures.

All five arms share the public request, tool schemas, renderer, fault schedule, clarification interface, evaluator, model settings, call limit, total token allowance, and answered-question allowance. Both ordinary and ledger baselines ask the agent to infer intent, clarify when needed, and complete accurately. Reflection adds an explicit assessment of interpretation, evidence, and the next operation. It requests only an action, not a private reasoning transcript.

The ordinary arm receives tool observations and its history without repeated contract, version, or clarified-field summaries. It can use the stateless `check` tool directly. Contract tools remain available to keep the tool surface fixed; the ordinary agent may choose to use them, and their returned observations remain in history. The other four arms receive the ledger and an instruction to record their interpretation. This is an explicit memory-and-prompt intervention, not a claim that any particular framework is the universal ordinary agent.

The guards change acceptance of proposals and completion. They also change subsequent observations and may trigger extra calls. That feedback is part of the intervention. Compare actual usage alongside the common allowance; identical ceilings do not imply identical computation.

## Three separate states

1. **Intended goal:** fixed in the evaluator's case definition. Only the clarification oracle can reveal selected fields during execution.
2. **Declared contract:** the model's interpretation, with `mode`, `count`, and `tolerance`. It starts unset and has a monotonically increasing version.
3. **Observed artifact:** files written by a tool. Verification reads these files back, rather than trusting the tool's success message.

The declared contract is never silently filled from the intended goal. Guarded completion checks only the declared contract. An agent can therefore complete under the wrong interpretation and fail the independent evaluator. A unit test preserves this negative control.

## Action and revision protocol

Every model call returns one JSON object. The full schema is in `environment.py`; these are representative actions:

```json
{"tool":"ask_user","args":{"fields":["mode"],"question":"Should I duplicate the original bytes or reconstruct its appearance?"}}
```

```json
{"tool":"propose","args":{"version":0,"changes":{"mode":"exact","count":100,"tolerance":0}}}
```

```json
{"tool":"copy","args":{"count":100}}
```

```json
{"tool":"verify","args":{}}
```

The ordinary agent can instead check without committing a contract:

```json
{"tool":"check","args":{"criteria":{"mode":"exact","count":100,"tolerance":0}}}
```

In guarded arms, a proposal based on an old version is rejected. An initial proposal must respect fields already clarified by the user. A later change to a contract field requires clarification evidence matching its proposed value. The agent can change procedures or repair artifacts while keeping those fields fixed. A failed verification returns the failing checks, without revealing hidden intention. The agent chooses whether to repair, regenerate, clarify, or abstain.

This policy is intentionally conservative: even an initial interpretation inferred by the model becomes protected after commitment. Correcting that interpretation requires asking the oracle. Richardson et al. (2026, §§1 and 3) provide the distinction between inconsistencies under consideration and parameters under control. This ledger is our application of that distinction; it does not implement their probabilistic formalism or establish that every revision should require user involvement. Full bibliographic details are in the [design references](design.md#references).

Clarification is a structured oracle. It returns only the requested `mode`, `count`, or `tolerance`, within a shared allowance of three answered questions by default. Additional attempts return an allowance error. Useful fields are previously unasked fields designated as required by the case author; other requested fields are recorded as redundant. Repeated questions cannot gain fresh credit. A broad question can resolve ambiguity while still accumulating unnecessary fields. These are automated proxies; wording, necessity, and conversational quality are exported for blinded human review rather than assigned an automatic semantic score.

Sumers et al. (2022, §§2–4) motivate interpreting language as evidence about intended outcomes. Their listener performs inference over rewards and speaker horizons in a bandit setting. Our field-based oracle is an experimental simplification, not a reproduction of that model.

## Artifact checks

| Intended mode | Checks |
| --- | --- |
| Exact | Requested count; every output's bytes equal the source bytes. |
| Reconstruction | Requested count; reconstruction provenance; geometry signature equality; every corresponding RGB fill channel within tolerance. |

Geometry signatures compare XML element order, tags, and attributes except `fill` and `data-*`. Colors are six-digit SVG fills. These checks are suitable for the fixture renderer, not a general test of SVG visual equivalence or perceptual similarity. Reconstruction provenance is provided by the controlled tool, not claimed by the model. Copying a file cannot satisfy a task explicitly requiring the reconstruction procedure.

Source fixtures are original synthetic drawings. No image model, vision API, private image, or external file is used. The agent sees a description and operation scope; it does not receive image pixels or raw SVG. This isolates task control from perception.

## Cases and failure injection

The built-in development suite contains four copy cases, four reconstruction cases, and four ambiguous cases. The generator adds disjoint template pools for development, validation, and test; contradictory instructions; and a longer color–geometry–color repair sequence. It creates 12 cases per requested variant. Ambiguous pairs share visible inputs but differ in hidden intent. Required clarification is prescribed by the case author: for those cases, a lucky guess can satisfy artifact checks while failing overall success. Report artifact correctness and clarification separately to expose that scoring choice.

Manifests freeze the cases and their content digest. The loader rejects mutation and mixed splits. Cross-split audits compare IDs, normalized prompts, source hashes, template IDs, and cluster IDs. The tests intentionally relabel a leaked case to confirm that source and prompt checks still catch it. These checks detect exact overlap, not conceptual leakage. Generated test tasks share a generator and domain with development tasks; independent task authorship remains future work.

The one-shot faults are triggered by the same operations in every arm: the first copy may return 99 files; the first reconstruction may introduce color drift; the first color repair may damage geometry. Treatments can take different paths and encounter different faults. Retain traces so the comparison can distinguish avoiding a fault from recovering after it.

On the case with no copy capability, credit requires `limitation: copy_unavailable` plus a reference to the visible capability or an earlier copy error. A reason alone, an unsupported code, or fabricated evidence receives no success credit. Feasible tasks still fail on abstention. The reason's natural-language claims require human review; the structured evidence check is not a semantic evaluation of the explanation.

## Metrics and pairing

- **Task success:** accepted completion, correct intended artifact checks, and required clarification; or supported abstention in the designated infeasible case. Artifact success and false abstention are also reported separately.
- **False completion:** the agent finishes but fails overall success. Guarded rejection is an intermediate observation, not a terminal false completion.
- **Clarification:** required fields queried, useful versus redundant field counts, field precision, answered questions, and attempted questions. These are author-defined proxies for decision-relevant information, not complete conversational judgments.
- **Revision:** unauthorized change attempts, accepted contract drift, and stale proposals.
- **Repair:** a previously passing intended criterion becomes failing after a local repair, computed offline from before/after artifacts. The declared-contract variant is recorded separately so the ordinary arm can be evaluated even when it never declares a contract.
- **Resources:** model calls, provider-reported tokens, tool calls, verification checks (including automatic completion gates), question counts, model request handling time, and tool execution time. Fixture token usage is only an estimate; time measurements are wall time on the runner, not estimates of FLOPs.

Pair observations by case ID and repetition label (`seed`). Seeds randomize episode order; they are not sent as provider sampling seeds. Do not claim token-level reproducibility from these labels. No responses are reused across arms. Infrastructure failure excludes both members of a treatment comparison and stops further calls; malformed action JSON remains a charged behavioral failure.

The live report averages within-case paired differences over repetitions, then across cases. A 2,000-draw bootstrap resamples scenario clusters, retaining every case mean within the sampled cluster. Counterfactual pairs and generated variants from a shared template family remain together. Counts of paired cases and bootstrap clusters are both reported. The generated suite has only five template-family clusters, so these remain descriptive pilot intervals. Fixture reports omit effect estimates entirely.

## Coordination extension

Two actors use separate histories. Ledger arms receive shared contract state; the ordinary arm receives observations. Messages are addressed to a recipient and become visible after a configurable number of executed actions, retaining the task version at send time. Both actors share call, token, and question allowances.

The `alternating` scheduler obtains and executes one action at a time. The `snapshot` scheduler obtains both proposals before executing either. Both actors therefore see the same pre-round state, allowing stale writes when the second proposal is applied. All completed model calls are charged, including a proposal discarded because the other actor finishes first. If a provider fails during collection, pending proposals are discarded and the episode is excluded as an infrastructure failure. Dispatch records preserve these distinctions.

The common problem is deciding what to preserve when local proposals disagree. A stale proposal is rejected; an unsupported change in the shared interpretation requests clarification; a repair is checked against the current contract. This is the conceptual connection between local inconsistency resolution and coordination. It does not require a hierarchy of agents.

Brown's account of clarification and answer revision during coordination supplies a practical motivation (Patel, 2026, opening chapter, 00:00:00–00:15:28). It is an interview account, not a controlled comparison of the coordination policies implemented here.

Both schedulers make sequential API calls. Snapshot scheduling simulates overlapping decisions; it does not measure distributed execution or parallel inference speed. Report actor counts, schedulers, and dataset splits separately.

## Human review

`human_review.jsonl` contains requests, clarification exchanges, limitation claims, and relevant copy observations with opaque review IDs. It omits treatment labels and case IDs. Keep `review_key.jsonl`, episode traces, and scores away from reviewers until labels are finalized. A reviewer should assess question clarity, whether the information was needed, and whether the stated limitation follows from the evidence. The rubric and sampling guidance are in the [experiment guide](running-experiments.md). Human ratings are not yet automatically merged into the numerical report.

## Before a live claim

Select and record the model revision, provider, generation settings, budgets, repetitions, and stopping rule. Use `plan` to inspect the configured allowance. Run the development pilot and inspect failures before freezing a fresh held-out suite. Include ordinary-loop agents that already verify competently; a weak scripted baseline cannot establish an advantage. Repeat at different common budgets to distinguish a quality gain from extra opportunities to recover.

Useful evidence would be a reproducible improvement in independent task success, paired with better clarification and preserved criteria, after accounting for compute. Equal or worse success, excessive clarification, or improvements confined to mechanically blocked completion claims would narrow or weaken the hypothesis. The protocol permits all of these outcomes.
