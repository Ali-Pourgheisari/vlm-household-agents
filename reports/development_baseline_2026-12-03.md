# Fixed development baseline — December 3, 2026

The first experiment reruns 14 fixed tasks with the original official benchmark
settings. It measures the baseline for later changes to feedback and response
format. No alternative configuration is included in this run.

## Live status and evidence

- [Live summary](../results/development_baseline_20261203T075704Z/summary.json)
- [Frozen protocol, task split, and hashes](../results/development_baseline_20261203T075704Z/manifest.json)
- [Per-task console logs, original decisions, and screenshots](../results/development_baseline_20261203T075704Z/tasks/)
- [Progress log](../progress.md)
- [Preparation and supervision script](../scripts/run_development_baseline.py)

The supervisor appends each task's start, outcome, and final run status to
`progress.md`. A task failure is a measured episode outcome. An infrastructure
or integrity failure stops the experiment and leaves remaining tasks unevaluated;
the supervisor does not restart episodes automatically. Existing retry behavior
inside the official runner and model client is preserved.

## Selection

For each task family, sort task names by SHA-256 of the literal prefix
`feedback-ablation-v1:` followed by the name, and choose the first two.
Previous outcomes do not influence selection. The remaining 94 tasks are reserved
from development tuning. They were evaluated in the previous full run, so they
are not an untouched test set.

| Family | First task | Second task |
| --- | --- | --- |
| clean_mirror | FloorPlan406 | FloorPlan408 |
| coffee | Mug(d), FloorPlan7 | has_coffee, FloorPlan3 |
| cook | Egg, FloorPlan13 | Bread, FloorPlan20 |
| distribute | Tomato, Plate/Pot, FloorPlan23 | Apple, Bowl(d)/Pot, FloorPlan11 |
| putaway | Dishes, Mug(d), FloorPlan1 | Dishes, Mug(d), FloorPlan18 |
| settable | Mug(d), FloorPlan20 | empty, FloorPlan15 |
| turn_on_tv | FloorPlan203 | FloorPlan202 |

Exact names, source plan hashes, seeds, initial poses, and order are in the
manifest. Equal family representation makes this a diagnostic subset; its
aggregate success rate does not estimate the full 108-task benchmark rate.

## Settings and isolation

Configuration matches the November 25–26 full evaluation: Qwen3-VL 8B Instruct
alias `qwen3-vl:8b-instruct-sanity-ctx16k`, 16K context, simple feedback,
`full_steps=true`, memory enabled, common-sense rules disabled, prompt v2,
current and previous color images, hand transparency 60, temperature 0,
and 8,192 maximum completion tokens. Server version is Ollama 0.40.15.

Every task runs through the project launcher and unchanged official
`AsgardBench.Model.model_tester`. Each receives a separate source copy and the
same frozen starting placement and defective-container cache bytes. Original
task JSON, seeds, initial poses, action limits, and goal checks are preserved.
Source/task integrity and exact official configuration equality are checked.
The external benchmark's source, tasks, and caches are hash-checked after the run.

The starting caches are frozen from December 3, rather than reconstructed from
each episode of the historical full run. Each task also uses a separate official
process. This is a new controlled baseline; later arms must use this manifest,
the same frozen inputs, and the same per-task isolation policy.

## Measurements

The live summary records evaluator success, stopping reason, decision count,
invalid responses, and adjacent identical failed action/object pairs per task.
An invalid response is a recorded decision with action `invalid_response`.
Adjacent failed pairs measure observable repetition, not its cause. Repetition,
step, and failure limits are termination conditions, not causal diagnoses.

Results are final only when the live summary reports `state=complete`,
`complete=true`, all 14 unique expected task outcomes, and no external file hash
changes. No success improvement is claimed before the comparison experiment.
