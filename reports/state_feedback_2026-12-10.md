# Sequence-1 investigation and verified-state intervention — December 10, 2026

The model sometimes described its held object correctly but selected actions
incompatible with it. Sequence 1 supports this observation; the text alone does
not establish that reasoning or planning is reliable.

## Recorded evidence

Sources: the preserved workspace's
[simple plan](../results/feedback_investigation_workspace/evidence/01_simple/plan.json)
and [detailed plan](../results/feedback_investigation_workspace/evidence/01_detailed/plan.json).
Decision numbers here are one-based.

| Arm | Recorded sequence | Outcome |
| --- | --- | --- |
| Simple | PICKUP SprayBottle at 4; rejected PICKUP Cloth at 5; successful SPRAY Mirror at 9; rejected PICKUP Cloth again at 12 and 20 while holding SprayBottle | Task failed after 21 decisions |
| Detailed | SPRAY rejected at 8 while holding Cloth; occupied-hand PICKUP rejections at 9 and 13; successful SPRAY at 16; PUT at 17; empty-hand PUT rejected at 18; PICKUP Cloth at 19; CLEAN Mirror at 20 | Task passed |

The object's benchmark name is `Cloth`. The simple arm did eventually spray,
so the problem includes tool switching and placement after spraying as well as
initial action ordering.

## Existing behavior and proposed mechanism

Official `Scenario.can_do_manual_action` already rejects occupied-hand PICKUP,
SPRAY without SprayBottle, and Mirror CLEAN without the spray flag and Cloth.
Detailed feedback already exposes the actual error in action history; simple
feedback exposes only failure. The original image prompt does not explicitly
insert the current simulator inventory observations or the verified spray flag.
The original manual path may adjust the view before rejecting an invalid action.

The implemented intervention supplies authoritative state at each decision,
highlights the last actual failure, and moves the occupied-hand pickup guard
before object resolution or environment changes. It does not generate a plan,
choose another action for the model, claim SPRAY occurred based on model text,
or release the bottle automatically.

## Implementation and protocol

- [Runtime state and guard](../interventions/state_feedback.py)
- [Isolated official-runner preparation/launch](../scripts/run_state_feedback.py)
- [Usage and limitations](../interventions/README.md)
- [Offline integration tests](../tests/test_state_feedback.py)
- [Pilot manifest](../results/state_feedback_20261210T115322_948616Z/manifest.json)
- [Exact official-runner patch](../results/state_feedback_20261210T115322_948616Z/intervention.patch)
- [Pilot summary](../results/state_feedback_20261210T115322_948616Z/summary.json)

The arm copies the frozen December 3 baseline source and caches, adds a module,
and patches only `player.py` and `Model/model_tester.py`. External benchmark
source and existing result artifacts are preserved. Source/cache/task hashes
and model digest/server version are checked before running. All official
configuration values match the detailed arm. This is a modified official-runner
intervention with privileged state, not an unchanged official baseline.

Inventory is taken from `controller.last_event.metadata.inventoryObjects`;
object types are resolved from that event's metadata. `Mirror sprayed` uses
`raw_plan.goal.action_goals[Spray Mirror]`, a benchmark task flag. It is not a
per-instance wetness measurement, and absence is reported as unknown. No
hidden object positions or future/reference actions are provided to the model.

Every rejected pickup remains a recorded failed step with an `UNDOABLE` error
and consumes the usual decision, repetition, and failure budgets. The next
regular request receives the error; there are no extra uncounted retries.
The copied Player does not call scenario capture/rotation on a rejection.
Each decision saves the exact full rendered prompt, SHA-256, state, last error,
and image references; partial_prompt also explicitly contains the new block.

The initial pilot is task 01 only: clean_mirror__FloorPlan406_V1, the episode
already inspected by the user. Prior simple/detailed runs remain the historical
comparison. This pilot is a development check, not independent generalization
or an isolated ablation of the three additions. Do not infer overall improvement
from a single success or failure.

## Validation

All six offline tests passed on the first test execution. They use the actual
patched official Player and model decision loop with fake model/environment:
occupied-hand rejection before any dispatch or camera capture; normal dispatch
for an empty-hand pickup and SPRAY; inventory lookup and unknown-state handling;
actual next-prompt error propagation; exact saved prompt/state artifacts.
These are integration checks, not model reliability trials.

The model server was stopped at the first preflight (connection refused), so
no inference occurred then. Restarted the already installed isolated Ollama
server on 11435 using the existing launcher; no download or model/server upgrade.
The focused live pilot completed successfully on its first episode attempt:
**17 decisions, zero invalid responses, zero consecutive identical failed-action
pairs, and four rejected actions** (one inventory guard and three visibility
failures). It took approximately 5 minutes 10 seconds after launch.

The sequence was SPRAY Mirror at 6, occupied-hand PICKUP Cloth rejected by the
early guard at 8, PUT CounterTop rejected as not visible at 9, FIND CounterTop
at 10, successful PUT at 11, successful PICKUP Cloth at 15, and CLEAN Mirror at
17. The mirror-spray flag changed only after successful SPRAY. The screenshots
before and after the guarded rejection are byte-identical; the next prompt
contains the exact occupied-hand reason. The final official evaluator passed.

Historical comparison for this same task: simple failed in 21 decisions, detailed
passed in 20, and this intervention passed in 17. This single pilot does not
establish a causal benefit, reliability, or improvement on other tasks. It also
shows that explicit state did not prevent the model from attempting an invalid
pickup; the guard contained that mistake and the subsequent rollout recovered.

[Comparison](../results/state_feedback_20261210T115322_948616Z/comparison.json)
and [validation](../results/state_feedback_20261210T115322_948616Z/validation.json)
record the outcomes. All 17 full prompt hashes, model responses, partial state
blocks, image paths, and spray-flag transitions were verified. Summary reports
no external benchmark/source/task hash changes and no per-task cache changes.
The six offline tests, syntax, documentation links and git diff --check passed.
No broader evaluation, training, commit or publication was performed.


## Unchanged intervention on development task 02

The user next requested testing the same intervention on the second development
task, `clean_mirror__FloorPlan408_V1`. The intervention patch, frozen source and
starting cache hashes, model and official settings were verified identical to
the task-01 pilot. Only original task ID 02 was selected; its local bundle uses
`tasks/01/` because it is the only selected episode. No tuning or retries of the
episode were performed.

| Feedback arm | Outcome | Decisions | Invalid responses | Repeated failed-action pairs |
| --- | --- | --- | --- | --- |
| Previous simple | FAIL — Max_Failures | 16 | 0 | 7 |
| Previous detailed | FAIL — Max_Steps | 16 | 3 | 0 |
| Verified-state intervention | PASS | 12 | 0 | 0 |

The first action attempted SPRAY without the bottle and was rejected by the
existing official check. The model picked up SprayBottle at decision 2 and
successfully sprayed at 3. At 5 the early guard rejected PICKUP Cloth while the
bottle was held; the next prompt contained the exact inventory error. At 7 it
put down the bottle, at 10 picked up Cloth, and at 12 cleaned the mirror. The
final official evaluator confirms the spray action goal and clean Mirror state.
There were two failed actions in total: the initial spray and guarded pickup.

The run completed on its first episode attempt in approximately 2m30s. All 12
rendered prompt hashes, state blocks, nonempty model responses and input image
paths were verified. The spray flag remained false after the failed SPRAY and
became true after the successful one. Screenshots across the guarded pickup are
byte-identical. External source/task/cache hashes remain unchanged; only the
isolated task's placement cache changed, which is an allowed official behavior
and also occurred in the prior two arms. No implementation changes were needed,
so the previously passed offline tests were not repeated.

- [Task-02 manifest](../results/state_feedback_20261210T120641_461147Z/manifest.json)
- [Official summary](../results/state_feedback_20261210T120641_461147Z/summary.json)
- [Comparison](../results/state_feedback_20261210T120641_461147Z/comparison.json)
- [Validation](../results/state_feedback_20261210T120641_461147Z/validation.json)

Both mirror tasks have now passed once with the same intervention. This supports
further evaluation, but two single episodes do not establish reliability, causal
attribution, or generalization to the other task families. The model still made
precondition mistakes. No other tasks were evaluated in this request, and there
was no training, commit or publication.
