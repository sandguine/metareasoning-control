# Meta-reasoning and revision control

A small experiment testing whether explicit meta-reasoning and controlled revisions improve task reliability. The comparison holds the model, tools, and inference allowance fixed across copying, reconstruction, and ambiguous requests.

**Implementation in progress.** The design was committed before the implementation. No live model experiment has been run, and no result is claimed for the hypothesis.

Start with the [system design and experiment plan](docs/design.md), including the architecture map, four treatment arms, independent grading, budget policy, and validation plan.

The current source implements the synthetic SVG environment, task cases, and revision policies. The runner, model adapter, reporting, and validation suite are being added next. Source fixtures are synthetic and contain no private research or user images.
