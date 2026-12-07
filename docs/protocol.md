# Evaluation protocol

This is the protocol for the development pilot. The live model and confirmatory dataset have not been selected. Freeze them before collecting a result intended to support the hypothesis.

## Question and interventions

Does explicit meta-reasoning plus control over revisions improve verified task success at a fixed inference allowance? The primary comparison is `combined` minus `baseline`. `reflect` and `guard` isolate prompting from enforcement. These are system-level comparisons with one model, not comparisons of model architectures.

All four arms share the public request, tool schemas, renderer, fault schedule, clarification interface, evaluator, model settings, call limit, and total token allowance. The baseline already asks the agent to infer intent, clarify when needed, and complete accurately. Reflection adds an explicit assessment of interpretation, evidence, and the next operation. It requests only an action, not a private reasoning transcript.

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

In guarded arms, a proposal based on an old version is rejected. An initial proposal must respect fields already clarified by the user. A later change to a contract field requires clarification evidence matching its proposed value. The agent can change procedures or repair artifacts while keeping those fields fixed. A failed verification returns the failing checks, without revealing hidden intention. The agent chooses whether to repair, regenerate, clarify, or abstain.

This policy is intentionally conservative: even an initial interpretation inferred by the model becomes protected after commitment. Correcting that interpretation requires asking the oracle. Richardson et al. (2026, §§1 and 3) provide the distinction between inconsistencies under consideration and parameters under control. This ledger is our application of that distinction; it does not implement their probabilistic formalism or establish that every revision should require user involvement. Full bibliographic details are in the [design references](design.md#references).

Clarification is a structured oracle. It returns only the requested `mode`, `count`, or `tolerance`. The question must be nonempty, but its linguistic quality is not graded. Thus this version tests **whether and what to ask**, not whether a model can conduct a natural dialogue with a human.

Sumers et al. (2022, §§2–4) motivate interpreting language as evidence about intended outcomes. Their listener performs inference over rewards and speaker horizons in a bandit setting. Our field-based oracle is an experimental simplification, not a reproduction of that model.

## Artifact checks

| Intended mode | Checks |
| --- | --- |
| Exact | Requested count; every output's bytes equal the source bytes. |
| Reconstruction | Requested count; reconstruction provenance; geometry signature equality; every corresponding RGB fill channel within tolerance. |

Geometry signatures compare XML element order, tags, and attributes except `fill` and `data-*`. Colors are six-digit SVG fills. These checks are suitable for the fixture renderer, not a general test of SVG visual equivalence or perceptual similarity. Reconstruction provenance is provided by the controlled tool, not claimed by the model. Copying a file cannot satisfy a task explicitly requiring the reconstruction procedure.

Source fixtures are original synthetic drawings. No image model, vision API, private image, or external file is used. The agent sees a description and operation scope; it does not receive image pixels or raw SVG. This isolates task control from perception.

## Cases and failure injection

The suite contains four copy cases, four reconstruction cases, and four ambiguous cases. Ambiguous pairs share visible inputs but differ in hidden intent. Required clarification is prescribed by the task author: for those cases, a lucky guess can satisfy artifact checks while failing overall success. Report artifact correctness and clarification separately to expose that scoring choice.

The one-shot faults are triggered by the same operations in every arm: the first copy may return 99 files; the first reconstruction may introduce color drift; the first color repair may damage geometry. Treatments can take different paths and encounter different faults. Retain traces so the comparison can distinguish avoiding a fault from recovering after it.

On the case with no copy capability, any abstention with a nonempty reason is credited. The grader does not assess the explanation's semantic quality. On feasible cases, abstention fails overall success.

## Metrics and pairing

- **Task success:** accepted completion, correct intended artifact checks, and required clarification; or abstention in the designated infeasible case.
- **False completion:** the agent finishes but fails overall success. Guarded rejection is an intermediate observation, not a terminal false completion.
- **Clarification:** required fields queried; unnecessary-question count for calls that reveal none of the still-required fields. The latter is a coarse cost proxy, not a judgment of all possible conversational value.
- **Revision:** unauthorized change attempts, accepted contract drift, and stale proposals.
- **Repair:** a previously passing declared criterion becomes failing after a local repair. Verification failures are also counted.
- **Resources:** model calls and provider-reported input plus completion tokens. Fixture usage is only an estimate.

Pair observations by case ID and repetition label (`seed`). Seeds randomize episode order; they are not sent as provider sampling seeds. Do not claim token-level reproducibility from these labels. No responses are reused across arms. Infrastructure failure excludes both members of a treatment comparison and stops further calls; malformed action JSON remains a charged behavioral failure.

The live report averages within-case paired differences over repetitions, then across cases. A 2,000-draw bootstrap resamples case IDs while keeping their repetitions together. These intervals describe variation across this small authored suite. Near-duplicate tasks and common failure families can remain correlated, so they are descriptive pilot intervals, not population guarantees. Fixture reports omit effect estimates entirely.

## Coordination extension

Two actors alternate calls with separate histories. A shared ledger exposes the current contract and version, the latest observation, and clarified fields. Messages are delivered to their named recipient. Both actors draw from one call and token allowance, and can read the latest shared state before acting.

The common problem is deciding what to preserve when local proposals disagree. A stale proposal is rejected; an unsupported change in the shared interpretation requests clarification; a repair is checked against the current contract. This is the conceptual connection between local inconsistency resolution and coordination. It does not require a hierarchy of agents.

Brown's account of clarification and answer revision during coordination supplies a practical motivation (Patel, 2026, opening chapter, 00:00:00–00:15:28). It is an interview account, not a controlled comparison of the coordination policies implemented here.

The current scheduler is sequential. It tests shared state, messaging, and version discipline, not concurrent distributed execution, communication latency, or emergent collaboration. Report it separately from the one-agent primary comparison.

## Before a live claim

Select and record the model revision, provider, generation settings, budgets, repetitions, and stopping rule. Use `plan` to inspect the configured allowance. Run the development pilot and inspect failures before freezing a fresh held-out suite. Include ordinary-loop agents that already verify competently; a weak scripted baseline cannot establish an advantage. Repeat at different common budgets to distinguish a quality gain from extra opportunities to recover.

Useful evidence would be a reproducible improvement in independent task success, paired with better clarification and preserved criteria, after accounting for compute. Equal or worse success, excessive clarification, or improvements confined to mechanically blocked completion claims would narrow or weaken the hypothesis. The protocol permits all of these outcomes.
