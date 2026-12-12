# Task-03 coffee test and failure analysis — December 10, 2026

The unchanged verified-state intervention **failed** on
`coffee__Mug(d)_FloorPlan7_V1`. The official runner stopped after 52 decisions
because the final 10 actions failed consecutively (`Max_Failures`). This was one
episode attempt, with no tuning, automatic episode rerun or settings changes.

## Comparison and final result

| Arm | Outcome | Decisions | Invalid responses | Recorded repeated failed pairs |
| --- | --- | --- | --- | --- |
| Previous simple feedback | FAIL — Max_Failures | 40 | 19 | 13 |
| Previous detailed feedback | FAIL — Max_Steps | 58 | 3 | 3 |
| Unchanged verified-state intervention | FAIL — Max_Failures | 52 | 15 | 14 |

The new run took approximately 13 minutes including initialization and exit.
There were 25 failed actions and zero inventory-guard rejections. The mug remained
dirty and unstored; `Drink Coffee` was false. No successful coffee-machine ON,
CLEAN Mug or DRINK action occurred. Other satisfied appliance/off/closed goals
explain the evaluator's 70% goal figure; that is not 70% task success or proof
that coffee was prepared.

## Confirmed failure evidence

| Decisions | Recorded behavior | Confirmed reason |
| --- | --- | --- |
| 2 | TOGGLE_ON CoffeeMachine | Mug was dirty |
| 4–6, 29–32 | Repeated PUT SinkBasin | SinkBasin not visible |
| 10, 18 | Long repetitive model output without an Action line | Parser: Action content not found |
| 13, 21, 41, 43–52 | FIND/PICKUP Bottle | Bottle is not in the allowed object vocabulary; WineBottle is listed |
| 24 | PUT SinkBasin with empty inventory | No object held |
| 39 | CLEAN Mug while holding DishSponge | Faucet was off |

The model did successfully pick up the mug at 3 and 28, put it on the counter at
8, put it in the sink at 34, pick up DishSponge at 37, and put the sponge down at
40. These partial steps did not meet the overall coffee goal.

The final ten decisions, 43–52, all used the invalid object name Bottle. Some
were FIND and some PICKUP; all became the recorded action `invalid_response`.
The existing repeated-failed-pair metric operates on these recorded enum/object
pairs, rather than the original FIND/PICKUP text.

At decision 13, for example, the model's output described clearing the sink and
ended with `Action: PICKUP Bottle`. The parser logged the precise error
`Invalid object extracted: [Bottle]`, but the next model prompt received only
`Object name cannot be None` as its last failure. This mismatch was verified at
13→14, 21→22, 41→42 and 43→44. The prompt's available-object list contains
WineBottle, not Bottle. No automatic object-name substitution was introduced.

The screenshot before decision 4 was visually inspected: the camera still
faces the coffee machine and held dirty mug, with no visible sink. The screenshot
before 8 shows the sink containing other objects, including a green bottle.
These images support the distinction between recognizing a future destination
and having it visible for the current action. The run did not successfully
remove the bottle or potato. No new simulator probing or inference was used
for this postmortem.

## Interpretation and next proposed changes

The immediate terminal cause is confirmed: ten consecutive invalid-object
responses exhausted the existing failure budget. The main recoverability defect
is also confirmed: the specific parser validation reason was lost before it
reached model history/state feedback. The precise counterfactual effect of
fixing that feedback requires another controlled experiment.

My interpretation is that the model often produced a plausible washing plan
without reliably converting it into legal actions or tracking all prerequisites.
Repeated invisible-destination actions, an empty-hand PUT, and cleaning before
the faucet was on support this interpretation. The current intervention handles
inventory occupancy; it cannot resolve arbitrary object vocabulary, current
visibility, faucet state or task-stage errors. No occupied-hand pickup occurred
in this episode, so the new guard never activated.

The state block remains exactly the same as in the mirror pilots: holding,
hand availability, last failure and the mirror-spray flag (unknown throughout
this coffee task). No explicit mug cleanliness/location, faucet state, coffee
prepared/drunk flags or sink-content state was added. Those omissions are design
limitations, not proven individual causes of this failed run.

Recommended next work, **not implemented in this test**:

1. Preserve exact parser errors in the next model feedback, including the invalid
   name and legal object choices, rather than replacing them with a generic null
   object error.
2. Validate or constrain action/object output to the allowed vocabulary; keep
   original invalid attempts counted and never silently substitute model choices.
3. Evaluate generalized verified current state for the target mug, faucet, current
   visible objects and task progress, with unknown states labeled explicitly.

Two missing-Action responses show text repetition ending mid-sentence. The
actor saves content, not API finish_reason/usage, so output-limit exhaustion or
context truncation cannot be established from these artifacts. No claim is made
about an internal model cause or the statistical effect of the intervention.

## Integrity and artifacts

The patch, model settings and frozen source/starting cache hashes match the
mirror pilots. Task JSON/seeds/initial pose are preserved. The runtime model
digest/server version were checked, and live context length was 16,384. External
benchmark/source/task/cache hashes did not change. Only the isolated task's
placement cache changed, which is an allowed official-runner behavior.

All 52 exact rendered prompt hashes, nonempty model responses, current-state
blocks and previous-error propagation were verified. The first image-path
validation failed because the official runner renames failed episode directories
with an underscore prefix. Original snapshot absolute paths therefore become
stale. All current and previous image references were resolved in the renamed
directory and verified byte-for-byte against the corresponding official
before-action screenshots. An explicit reference map was saved; original
prompts, snapshots and screenshots were not rewritten.

No intervention code changes, extra simulator runs, training, commit or
publication were performed; existing offline tests were not repeated for an
unchanged patch.

- [Manifest](../results/state_feedback_20261210T130336_062145Z/manifest.json)
- [Official summary](../results/state_feedback_20261210T130336_062145Z/summary.json)
- [Historical comparison](../results/state_feedback_20261210T130336_062145Z/comparison.json)
- [Validation](../results/state_feedback_20261210T130336_062145Z/validation.json)
- [Per-decision analysis](../results/state_feedback_20261210T130336_062145Z/decision_analysis.json)
- [Resolved image references](../results/state_feedback_20261210T130336_062145Z/image_reference_resolution.json)
- [Raw rollout and prompt evidence](../results/state_feedback_20261210T130336_062145Z/tasks/01/run/)
- [Intervention design and mirror results](state_feedback_2026-12-10.md)
