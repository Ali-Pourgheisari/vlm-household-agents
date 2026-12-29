# Episode memory and verified coffee-task progress

Implemented object/viewpoint memory and verified coffee-task progress, then ran
development task 03 once. **The task failed after 68 actions, Max_Steps.**
Eleven remembered viewpoints were successfully reused; the ledger correctly
kept unfinished milestones incomplete. The model still made 25 invalid responses
and did not brew or drink coffee. This run does not demonstrate improved task
success. All 26 offline tests passed after the corrections described below.

## Changes

- `interventions/episode_memory.py`: episode-scoped visible/held instance records,
  observed state/location and container, successful-placement updates, useful
  viewpoints, invalidation, navigation outcome evidence, and coffee progress.
- `interventions/memory_patch.py`: hooks in isolated copied Player, Scenario and
  model tester; pre-prompt records, cached-viewpoint FIND, after-action updates,
  prompt blocks, and stricter completion-evidence gate.
- `scripts/run_state_feedback.py --episode-memory`: distinct frozen variant,
  source/config integrity checks, unchanged baseline and earlier variants,
  comparison with saved v1/v2/v3 episodes.
- `tests/test_episode_memory.py`: observed-only admission, movement/pickup and
  occluded-placement updates, validated navigation and fallback, chronological
  coffee evidence, goal regression, official Pose API, actual copied loop and
  actual copied Scenario FIND path.
- `scripts/validate_episode_memory.py`: post-run prompt/image/attribution/source
  and chronological evidence checks.
- `scripts/package_task3_review.py`: parameterized episode, variable action count,
  controller request attribution and extra memory/recovery evidence.

Existing model-written memories remain visible but cannot update verified
progress. The object-memory prompt is bounded to 16 recently observed relevant
instances; complete records and poses are retained in the evidence.

## Behavior and limits

Only visible/held object metadata and successful placements update object
records. A discovered sink can be revisited from a remembered useful pose.
FIND tries this pose through the same simulator teleport primitive used by the
official navigator, verifies actual visibility and distance, and invalidates
the viewpoint/falls back to official navigation if it fails. A successful FIND
does not imply any subsequent interaction will succeed. Movement while unseen
cannot be known in advance; arrival checks remain necessary. Memory resets for
each episode and is not a general learned spatial map.

Coffee preparation is recorded when coffee is observed in a mug. Drinking
requires a successful DRINK with coffee observed in the held mug immediately
before it; an official Drink Coffee flag alone is insufficient. Washing must be
confirmed after that drink, on the same mug. Later dirt invalidates the clean
state. Storage uses the official storage condition plus chronological clean
and drink evidence. Appliance/faucet/final-state outcomes are supplied by the
official evaluator and are privileged feedback. The coffee ordering is an
explicit task-family adapter, not a general natural-language task compiler.

Completion requires the original evaluator conditions and ordered evidence;
existing stopping budgets remain unchanged. Preparation now rejects non-coffee
task selections because their ordered profiles are not implemented. This arm
includes strict-instance recovery hardening not live-tested
in the earlier v3 pilot. Changes are therefore evaluated together; a single
episode cannot establish their independent causal effect or reliability.

The external AsgardBench source, original task, original cache bytes, static
prompt templates, model configuration and parked custom runner are preserved.
Only isolated source copies receive hooks. The frozen manifest and patches
describe the modified official runner. Performance is controller-assisted.

## Offline validation

All 25 tests passed before launch. The first combined run exposed six older
integration-test subcase errors due to imported memory-variant modules leaking
into earlier-variant tests. Teardown now unloads its package modules; all 24
then-existing tests passed. Further source review found the official Pose
object/serialization key and mandatory distance-argument differences; these were
corrected before inference and an actual-Pose regression was added. All 25
passed afterward. During the live run, a preparation-only scope guard and its
regression test were added to prevent accidentally selecting a non-coffee task;
all 26 tests passed. This did not change the active frozen runtime, prompts,
configuration or episode. Original logs and both test-source versions are copied
into the episode bundle. The completion gate's rejection/acceptance cases have
offline coverage; this episode never reached the official success conditions,
so the additional completion gate was not triggered live.

## Live protocol

One episode, original development ID 03:
`coffee__Mug(d)_FloorPlan7_V1` (bundle-local index 01).
Bundle: `results/episode_memory_20261213T132715_545757Z/`.
Started December 13 at 14:27 Europe/Berlin. Same frozen dataset, initial pose,
seeds, starting caches, original model/configuration and limits. Model:
Qwen3-VL 8B, Ollama 0.40.15; live context_length=16384 verified and saved.
No live source/config changes, automatic reruns, training, commit or push. One
preparation-only guard was added to the project script after launch; the frozen
runtime remained unchanged. Started at 14:27:26 and finished at 14:44:36
Europe/Berlin, approximately 17m10s.

## Live result

| Metric | Previous visibility v3 | Memory v4 pilot |
| --- | --- | --- |
| Full task | FAIL, Max_Steps | FAIL, Max_Steps |
| Counted actions | 77 | 68 |
| Model / controller actions | 74 / 3 | 67 / 1 |
| Invalid responses | 10 | 25 |
| Adjacent identical failed-action pairs | 3 | 16 |
| Coffee drunk | No | No |
| Mug clean / stored | Yes / yes | No / no |
| Faucet off | No | Yes |

The model chose FIND/return actions that exercised episode memory 12 times.
Eleven reused remembered poses with actual visibility and interaction distance
confirmed. These were for Mug (9, 16, 21, 43), DishSponge (19, 48, 52), and
CoffeeMachine (42, 44, 50, 54). The one rejected cache attempt, SinkBasin at 13,
arrived with the sink visible but outside interaction range; it invalidated
that viewpoint and fell back to the official FIND implementation. The complete
FIND succeeded and the next PUT SinkBasin at 14 succeeded. Action 13 was the
only controller-selected recovery, after the visibility rejection at 12;
the other FINDs were model choices. Memory navigation stayed inside those normal
counted FIND actions. The final memory contained 39 observed instances.

No terminal invisible-sink interaction loop occurred. However, the task sequence
failed substantially earlier than its goals:

- Four PUTs failed with no object held (3, 47, 49, 51).
- Four DRINKs failed because the mug was empty (5, 11, 39, 40).
- CoffeeMachine ON failed at 6 because no mug was in it. The mug was later
  placed there, but ON at 57 failed because it was dirty. No successful brew
  or coffee observation occurred.
- Twenty-one invalid names were Bottle: nine FIND and twelve PICKUP responses.
  Four other responses had no Action line. Exact parser feedback reached the
  following prompts but did not reliably change these choices. Responses 60–68
  were all rejected Bottle attempts; final stop reason was Max_Steps.
- The model claimed in response 40 that the mug was full of coffee and described
  an earlier failure as a system error. The input state and execution error
  showed an empty mug. The structured ledger retained Prepare coffee=false and
  Drink coffee=false, correctly ignoring those unsupported model claims.

Official final goals: Drink Coffee=false; mug dirty and not put away; mug empty;
coffee machine and faucet off; other appliance/door final conditions satisfied.
All four ordered milestones remained incomplete throughout this episode. The
agent never issued a successful wash or storage action. This validates negative
progress accounting here, not the live positive sequence of drinking/washing/
storage (that sequence has offline coverage only).

## Evidence validation and review package

`scripts/validate_episode_memory.py` passed for all 68 rendered prompts and hashes,
current/previous image bytes, controller/model attribution, per-action memory
records and navigation outcomes, original/recovered error propagation,
chronological coffee evidence, frozen/episode source hashes, configuration and
16K live context. External benchmark/task/cache hashes remained unchanged;
only isolated placement_cache.json changed, as allowed by the original runner.
Original absolute image paths affected by the official failed-directory rename
are resolved in a separate mapping without rewriting evidence.

Evidence under `results/episode_memory_20261213T132715_545757Z/`:

- `validation.json` and `validation.log`: all validation checks and navigation
  attempts with actual visibility/distance outcomes.
- `decision_analysis.json`, `image_reference_resolution.json`: action/progress
  timeline and portable image resolution.
- `summary.json`, `comparison.json`, `tasks/01/result.json`: evaluator outcome
  and previous-arm comparisons.
- Episode `state_feedback/decision_NNNN.json/.txt`: exact prompts, input paths,
  recorded state, full pre-action memory, and request attribution.
- `decision_NNNN_memory_after.json`: after-action memory, navigation events and
  evaluated task progress. Controller prompts are saved but explicitly unsent.
- `episode_memory.patch`, frozen source and source hashes; original offline test
  logs including the first failed discovery attempt and corrected passing runs.

Offline browser review: `results/task3_episode_memory_review.zip`, with compressed
JPEG previews and unchanged full prompt/response text; extract and open
`index.html`. Optional `results/task3_episode_memory_original_images.zip` also
contains byte-identical input PNGs. ZIP CRCs/bytes and local links are checked
by the packager; browser rendering is not independently tested.

## Interpretation and next work

The memory mechanism was exercised successfully, but remembering a location
does not make the model select valid object names or follow the task order.
The new checklist recorded the lack of progress accurately; it did not prevent
the model from spending actions on invalid names and contradictory plans.
Neither faster navigation nor higher overall reliability is established by
this single episode. Prompt content, both memory features and strict-instance
hardening changed together; the worse full-task result cannot be attributed
to any one component from this comparison.

The clearest next experiment is action/object grounding: restrict or validate
object selection against the available vocabulary and visible/remembered exact
types (Bottle versus WineBottle), while retaining failed-attempt accounting.
The current prompt's object-memory shortlist is limited to 16 instances from
core coffee-task types; full records include other observed objects, but
obstacles such as WineBottle are not in that shortlist. Retrieving the relevant
observed obstacle and its valid type is a candidate improvement, not a tested
fix. Stronger prerequisite guidance for dirty mug -> initial wash -> brew is
also proposed. No further fix, live episode, training or publication was run.
