# Empty-mug regression audit — 21 December 2026

The regression is confirmed. Both adapters receive identical inputs through the first different action at decision 4. The previous adapter then brews and drinks coffee and completes the task; the recovery adapter never drinks successfully and ends at `Max_Failures` after 45 decisions.

| Evidence | Previous adapter | Recovery adapter |
|---|---|---|
| First three actions | FIND Mug, PICKUP Mug, rejected DRINK Mug | Same |
| Decision 4 | PUT CoffeeMachine (rejected because invisible) | FIND SinkBasin (successful) |
| Subsequent behavior | FIND machine, place, brew, drink at decision 10 | Rejected machine placement, then SaltShaker/Fridge handling loops |
| Full task | Pass, 24 decisions, 2 rejected actions | Fail, 45 decisions, 18 rejected actions |
| Exact saved inference alignment | 24/24 decisions, one matching event each | 45/45 decisions, one matching event each |

## First-branch input evidence

The complete decision-4 prompt is byte-identical across arms. Its SHA256 is `9028c5b7ab24aac314ae960b2efd53e33bbfcbe830736f5623b3dc043f3dc79b`. Ordered previous/current image hashes also match:

- Previous: `7446f81037a8d15cabc5e2740c5aa2ad0fa30e89b252f8aae9261586296d4d27`
- Current: `589f3cb8c16495584e035782bcb2b2c65a146c2290830a9de37adc54239684e0`

All 69 saved exact prompt/image/response tuples match the actual inference event log once, including all first eight decisions in both arms. There is no saved-input mismatch at the branch.

Initial physical audits establish the same mug is clean and empty (`isDirty=false`, `isFilledWithLiquid=false`). The shared first three actions do not dirty it. The current image shows a held empty mug, but cleanliness is less explicit visually. Live text after `<<CACHE_BOUNDARY>>` states holding Mug and the empty-liquid error; it contains neither “clean” nor “dirty.” The physical audit is privileged verification evidence, not an additional student input.

## Training coverage and limits

The original 450 examples contain zero live failure histories: 202 dirty-start, 141 empty-start and 107 prefilled-start decisions. Normal clean-empty demonstrations already teach machine placement and brewing after pickup.

All 253 recovery examples contain live failure history and derive from six variants of only two dirty-empty starts (FloorPlan7 and FloorPlan12). Only two supervised targets immediately follow the empty-DRINK rejection: `recovery_01` decision 4 teaches `FIND SinkBasin`; `recovery_04` decision 4 teaches `PUT CounterTop` to prepare initial washing. Later recovery steps can contain cleaned mugs; the missing branch is specifically **a clean-empty initial mug after rejected DRINK, followed by brewing recovery**.

The shared static few-shot prompt already discusses brewing after an empty DRINK. Therefore this is a gap in executed live supervised recovery coverage, not an absence of written instructions.

Applying dirty-mug handling to the clean-empty case is a plausible hypothesis. One matched task and this data audit do not prove the internal causal mechanism, which examples caused it, or a general failure rate. The first sink navigation alone does not establish that later failure was inevitable.

## Recommended action

Collect fresh independently replayed clean-empty failed-DRINK continuations on fixed training kitchens. Retain original no-error trajectories and dirty-recovery examples. Use new executed trajectories rather than relabeling failed downstream SaltShaker/Fridge images. Evaluate one fixed checkpoint against both saved adapters on the three retention tasks plus predeclared additional setups.

## Artifacts

- [Structured audit](../results/coffee_empty_mug_analysis_20261221/analysis.json)
- [Comparison](../results/coffee_recovery_training_20261220T195716+0100/evaluation/comparison.json)
- [Actual inference events](../results/coffee_recovery_training_20261220T195716+0100/evaluation/inference_events.jsonl)
- [Previous initial/final physical audit](../results/coffee_recovery_training_20261220T195716+0100/evaluation/coffee_17_hf_nf4_previous_adapter/audit.json)
- [Recovery initial/final physical audit](../results/coffee_recovery_training_20261220T195716+0100/evaluation/coffee_17_hf_nf4_recovery_adapter/audit.json)
- [Mixed training provenance](../results/coffee_recovery_training_20261220T195716+0100/dataset/train_provenance.json)

Exact per-arm plan, decision-4 prompt/image paths and recovery replay audit paths are recorded in the structured audit. This investigation used existing artifacts only; no model, simulator, training or evaluation was run.
