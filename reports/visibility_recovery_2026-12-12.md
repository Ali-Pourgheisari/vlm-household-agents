# Visibility recovery: task-03 controller pilot

## Problem and intervention

The prior task-03 parser-feedback episode failed after eight PUT SinkBasin
rejections from the same pose and byte-identical input image. The error reached
the model, but it never selected FIND to restore visibility. See the
[diagnosis](task3_cleaning_visibility_2026-12-12.md).

The user authorized changing view or position after visibility errors. The new
opt-in `--visibility-recovery` variant includes the existing verified-state and
parser-feedback changes. Following an explicit interaction visibility rejection,
the next regular action is a controller-selected FIND of the precise rejected
object instance, through the official Player and navigation implementation.
It consumes a normal step and uses all existing failure/repeat/step checks.
The original rejection remains failed, no interaction is silently retried, and
no additional action budget is granted. A failed FIND cannot recursively trigger
another controller FIND. Afterward the model selects its own next action using
the refreshed image and an explicit visibility-outcome message.

Controller steps make no model request, retain null model_response, and are
labeled in the log and saved state. Their rendered but unsent prompts are saved
for inspection. Additional outcome snapshots compare actual visibility, pose
and image pixel hashes before and after navigation; official action success
alone is not considered proof of visibility recovery.

The runner remains the isolated copied official AsgardBench runner; the parked
custom runner and external benchmark are not modified. The new source differs
from preserved parser-feedback v2 only in Player instance binding, model-loop
selection/recording, and the added visibility-recovery helper. Static prompts,
parser, model configuration, task seed/initial pose, starting caches, original
goals, and stopping rules are unchanged. This is explicitly controller-assisted
performance, not unaided VLM performance or an unchanged benchmark score.

## Offline validation

All 16 offline tests passed on the first attempt. New checks cover exact-instance
binding; selection only for actual interaction visibility errors; exclusion of
parser/other errors and recursive FIND recovery; failed-step preservation;
one counted FIND followed by a new model choice; fresh input pixels and actual
post-navigation visibility feedback; failed or ineffective FIND; unchanged
step-limit accounting; and byte-identical reproduction of the previous v2
variant when the new flag is absent. Prior state/parser tests also passed.
These use fake simulator/model responses through the patched official Player
and decision loop and do not establish simulator or model reliability.

First-attempt log: `/tmp/visibility_recovery_tests_first.log`.

Subsequent review found that the official `preferred_name` is a preference,
allowing fallback to another same-type instance. The project patch was hardened
to use an exact `names` specifier for controller FIND, without adding observed
object names. All 16 tests passed again with that stronger integration assertion
(`/tmp/visibility_recovery_tests_strict.log`). The already running pilot retains
its original frozen preferred-instance implementation. Its outcome measurement
still checks visibility of the original rejected instance. This distinction is
preserved; the active episode was not changed or restarted. Strict-name
selection has offline coverage and is not yet live-evaluated.

## Live experiment

Prepared bundle:
`results/visibility_recovery_20261212T211044_741993Z/`.
Original development ID 03 is the only selected task:
`coffee__Mug(d)_FloorPlan7_V1`. The per-bundle local task index is 01.
The one-episode pilot completed on its first episode attempt, without tuning or
an automatic rerun. Runtime was approximately 20m41s. It **failed at 77 actions,
Max_Steps**: 74 model-selected actions and three counted controller FINDs.
All three controller recoveries changed both pose and input image, made the
original rejected target visible, and were followed by a successful
model-selected interaction:

| Rejection | Controller navigation | Following model action |
| --- | --- | --- |
| 6: PUT SinkBasin, invisible | 7: FIND SinkBasin | 8: PUT SinkBasin, success |
| 25: PUT SinkBasin, invisible | 26: FIND SinkBasin | 27: PUT SinkBasin, success |
| 49: PICKUP WineBottle, invisible | 50: FIND WineBottle | 51: PICKUP WineBottle, success |

There was no terminal repetition of an unchanged invisible-sink placement.
The model turned on Faucet at 62, issued CLEAN Mug at 63, put the mug in Cabinet
at 74 and closed it at 75. Official final goals confirm **mug clean and put
away**, but **Drink Coffee=false and Faucet still on**. The coffee machine
remained off: its only ON attempt at 4 failed because the mug was dirty.
The agent therefore completed washing/storage while leaving other task goals
unfulfilled. This intervention does not fix that sequencing failure.

Ten invalid responses occurred: five missing action lines, four invalid Bottle
names, and one invalid DrainCover name. Two early inventory-guard rejections
also occurred. After storage, CLOSE Cabinet at 76 failed with final surfaced
error "already closed"; 77 was a missing-action response, then the original
hard step limit stopped the episode. The runner's candidate search at 76 also
logged internal visibility errors for other cabinet instances. The recovery
policy responds to the final surfaced step error, not every intermediate
candidate error; it did not schedule navigation for that already-closed error.

| Arm | Full task | Counted actions | Invalid model responses | Adjacent identical failed-action pairs |
| --- | --- | --- | --- | --- |
| Preserved parser-feedback v2 | FAIL, Max_Repeats | 70, all model | 3 | 11 |
| Visibility-recovery pilot | FAIL, Max_Steps | 77: 74 model + 3 controller | 10 | 3 |

The local recovery mechanism worked in these three events. Overall task
success did not improve, and malformed outputs increased in this episode.
The initial prompt is byte-identical to v2, but actions diverged at decision 2,
before the first recovery at 7. A single episode cannot attribute every outcome
difference to this change or establish reliability.

## Live evidence validation

The saved validator checked all 77 rendered prompt hashes, actual model-response
versus controller attribution, all current/previous image references and their
bytes, controller before/after image-pixel hashes, unchanged failure identities,
the next model-visible recovery result, and the three successful following
interactions. Failure-directory renames were resolved in a separate mapping;
original evidence was not rewritten. Rendered prompts on the three controller
steps are explicitly marked unsent and are not represented as model requests.

The initial prompt and configuration match v2. Server version/model digest
matched the baseline; live context_length=16384 was recorded. Frozen and
episode-local source hashes passed; only the original runner's permitted
placement/defective-container caches changed. External benchmark/task/cache
hashes remained unchanged. No further evaluation, training, commit or
publication occurred.

Artifacts under `results/visibility_recovery_20261212T211044_741993Z/`:

- `validation.json`, `validation.log`, `validate_run.py`: reproducible checks.
- `decision_analysis.json`, `image_reference_resolution.json`: action/source
  timeline and resolved input images.
- `comparison.json`, `summary.json`, `tasks/01/result.json`: official outcome
  and comparisons.
- Episode `state_feedback/decision_0007_recovery.json`,
  `decision_0026_recovery.json`, and `decision_0050_recovery.json`: actual
  navigation outcomes, original target names and pose/image changes.
- `strict_instance_hardening.patch`, `final_project_source_hashes.json`,
  `offline_tests_strict_instance.log`: subsequent exact-instance hardening,
  which differs from the frozen live source only in copied Player and was
  verified offline. No mid-run source change or second episode.

## Spatial-memory suggestion

The user's suggested memory is useful as a distinct follow-up. Existing
AsgardBench Memory stores object states, containment and goal information, and
the VLM also emits free-text memories. It does not expose a reusable per-instance
map of last observed object coordinates and successful interaction viewpoints
to the model. Low-level official FIND already uses simulator object locations
and navigation; this pilot reuses that privileged navigation rather than adding
a learned map or claiming that the VLM learned a route.

A future spatial memory should store observed object identity/last-known
location or containing object, the agent position/yaw/horizon from a successful
interaction, observation age, and invalidation when an object moves or a route
fails. Returning to a known viewpoint can avoid replanning an entire route,
while current visibility and interaction preconditions still need validation.
Memory should be scene-scoped and should record observed facts, not speculative
model descriptions. This proposal is not implemented in the current pilot.
The pilot also supports keeping verified task progress separately from spatial
memory: knowing the sink's location alone cannot prevent skipping coffee or
forgetting to turn off the faucet.
