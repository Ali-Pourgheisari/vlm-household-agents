# Verified-state feedback intervention

This optional arm patches an isolated copy of the frozen official AsgardBench
runner. Normal `scripts/run_benchmark.py` usage remains unchanged. It does not
use the parked custom runner. Results must be labeled as a modified official
runner with privileged state feedback, rather than an unchanged benchmark.

The runtime adds a short block before each model request:

```text
SECTION: VERIFIED CURRENT STATE
Holding: SprayBottle
Hand available: no
Mirror sprayed (benchmark task flag, not per-instance): no
```

Inventory is read from the current AI2-THOR event; names are resolved using its
object metadata. The spray status comes from AsgardBench's `Spray Mirror` action
goal flag, not the model's description or a visual wetness estimate. Unavailable
state is `unknown`. The last actual failure is included on the next decision.
This deliberately adds state information to image input and should be reported
as an intervention, including its limitations for real-world deployment.

An early occupied-hand `PICKUP` guard runs before object resolution, camera
adjustments, or simulator dispatch. Rejections are saved as failed official
steps, consume the existing budgets, and return a specific reason. They do not
replace the action, reset inventory, choose a placement, or provide free retries.
Other action checks, parser, object resolution, executor, setup, goals, and
stopping rules remain in the official runner. The original runner already has
an occupied-hand check later in its execution path; the early guard prevents
its incidental camera movement on this invalid action.

The arm retains detailed feedback, full_steps, memory, model identity, context,
task data and seeds/poses, and each task's original frozen starting caches.
It saves a patch, source hashes and a manifest. Every model decision saves the
exact rendered prompt, input image references, state snapshot and prompt hash
under the episode's `state_feedback/` directory. Model responses and actions
remain in the usual official plan artifacts.

Prepare a new isolated mirror-task arm without inference:

```bash
python3 scripts/run_state_feedback.py
```

Run that prepared bundle once (replace the path with the printed bundle):

```bash
python3 scripts/run_state_feedback.py --run-bundle results/state_feedback_TIMESTAMP
```

Alternatively `--run` prepares and immediately runs a fresh arm. `--tasks 1 4 9`
selects original development-subset IDs; task 1 is the default focused pilot.
No automatic episode reruns are performed. Completed outcomes and guard counts
are compared with the saved simple and detailed runs in `comparison.json`.
A single pilot cannot establish improvement or distinguish the effect of the
state block, early guard, and highlighted last failure.

Offline verification uses fake model responses and a fake environment through
the actual patched official Player and decision loop:

```bash
uv run --project ../AsgardBench --no-sync python -B -m unittest discover -s tests -v
```

See [the investigation report](../reports/state_feedback_2026-12-10.md) and
[progress.md](../progress.md) for verified results and limitations.

## Optional parser-error feedback variant

`--parser-feedback` adds only error-feedback preservation to the verified-state
arm. After the unchanged official parser rejects a response, the runner updates
the existing failed-step error with that precise reason, attempted action/target,
and general guidance to use exact available names and the required action line.
The next regular decision receives this error in history and the state block.
The action remains invalid, and its normal failure/decision accounting remains.
No object names are substituted and no additional recovery inference is issued.
The default arm remains v1, reproduced byte-for-byte in an offline regression.

Prepare the feedback-only coffee comparison without inference:

```bash
python3 scripts/run_state_feedback.py --tasks 3 --parser-feedback
```

Run the printed bundle with `--run-bundle`, or add `--run` when preparing.
The new manifest identifies `verified-state-v1-parser-feedback-v2`; it verifies
that only the copied `Model/model_tester.py` and added `Model/parser_feedback.py`
differ from the preserved v1 source. Static prompt templates, original parser,
state fields, guards, settings, caches and stopping rules remain unchanged.
Comparison output includes the previous v1 coffee result. See the
[parser-feedback report](../reports/parser_feedback_2026-12-12.md).

## Optional visibility recovery

`--visibility-recovery` includes the parser-feedback variant and adds a small
controller policy to the copied official decision loop. Following an explicit
interaction rejection because its target is not visible, the next action is
`FIND` for that exact rejected instance. This is a separate, counted official
action using the existing FIND navigation. The failed interaction stays failed;
the model chooses what to do next from the fresh image. No model request is
made for the controller action and its `model_response` remains null.

Each visibility rejection can schedule one FIND. FIND failures never schedule
another FIND recursively. Original step, failure, and repeated-sequence limits
still apply; recovery adds no action budget and does not guarantee visibility
or task completion. Other errors and normal model decisions are unchanged.

Prepare task 03, then run its printed bundle once:

```bash
python3 scripts/run_state_feedback.py --tasks 3 --visibility-recovery
python3 scripts/run_state_feedback.py --run-bundle results/visibility_recovery_TIMESTAMP
```

The manifest identifies `verified-state-v1-parser-feedback-v2-visibility-recovery-v3`
and checks source differences against the preserved parser-feedback arm. The
base state/parser patch and additional recovery patch are saved separately.
Each state snapshot labels `decision_source` and `model_request_sent`. A rendered
prompt for a controller step is retained for inspection but was not sent to a
model. Additional `decision_NNNN_recovery.json` files record the source failure,
exact object instance, before/after pose and image hash, actual target visibility,
and official action outcome. `[VISIBILITY RECOVERY]` logs distinguish these actions
from model-selected FINDs. Comparison metrics separate model decisions and
controller actions. Treat results as a controller-assisted intervention, not
unaided VLM performance or an unchanged official benchmark score.

Spatial location/interaction-pose memory is not part of this intervention.

## Optional episode memory and ordered task progress

`--episode-memory` includes the strict-instance visibility variant and adds
episode-scoped records of visible/held object instances, observed states,
locations/containers, and useful agent positions/camera angles. Successful PUTs
update containment even when an object becomes occluded. Observed movement or
pickup invalidates old viewpoints. No unseen object coordinates are admitted
to this memory. Existing official navigation and placement caches remain in use.

A FIND for a remembered object tries its saved viewpoint using the official
teleport primitive, validates actual visibility and interaction distance, and
falls back to the existing FIND path if validation fails. It remains one counted
FIND action, with no automatic interaction retry. This is simulator-assisted
navigation; it is not evidence that a physical robot can replay a route.
The official PUT candidate-search path can itself invoke internal FINDs. These
also use the memory hook; their attempts belong to the existing counted PUT
macro and are distinguished from model/controller FIND actions in validation.
Memory adds no new interaction retries to that existing candidate-search path.

The first ordered progress profile is explicitly for the coffee task family:
prepare coffee, drink observed coffee from the held mug, wash that mug after
drinking, and store it clean. Initial washing can be a prerequisite for brewing
but does not complete the later washing requirement. Official goal outcomes
also expose outstanding final conditions, including appliances and faucet.
The completion gate requires both the original evaluator conditions and the
ordered evidence. Original action/failure/repeat budgets are preserved.
This opt-in variant currently accepts coffee tasks only. Other task families
need their own ordered instruction profiles before enabling this arm.

```bash
python3 scripts/run_state_feedback.py --tasks 3 --episode-memory
python3 scripts/run_state_feedback.py --run-bundle results/episode_memory_TIMESTAMP
```

The prompt includes bounded object and task-progress blocks. All full records,
navigation attempts/outcomes, and progress evidence are saved in prompt metadata
and `decision_NNNN_memory_after.json`. The model's existing free-text memory is
retained but cannot mark these verified requirements complete. Privileged final
goal feedback and precise simulator identities/poses make this a modified,
controller-assisted benchmark arm, not an unchanged baseline.

See [the memory report](../reports/episode_memory_2026-12-13.md). The frozen v3
pilot predated strict instance hardening; the memory arm includes that hardening
as well as both memory features, so it is not a single-variable comparison.
