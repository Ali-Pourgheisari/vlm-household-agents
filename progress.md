# Progress log

This is the ongoing record of project work, bugs, attempted fixes, results, and
remaining issues. Dates use Europe/Berlin time; timestamped artifact directory
names use UTC. Earlier work was reconstructed on November 8, 2026 from repository
history, saved results, the investigation report, and this work session. Where
an exact original date is unavailable, the entry says so.

## By November 1, 2026 — Initial project and environment

- Established `vlm-household-agents` with AI2-THOR, local Ollama, and LLaVA 7B.
  AsgardBench is a sibling external dependency, pinned in
  [asgardbench-commit.txt](asgardbench-commit.txt) to
  `4d38d380362d767893611fc160dc78665d1356b8`.
- Added `scripts/test_environment.py`: loads FloorPlan1, captures the initial
  image, rotates right, and saves the second image. Rendering and rotation worked.
- Added `scripts/test_vision.py`: sends the initial screenshot to LLaVA through
  Ollama's OpenAI-compatible endpoint. Image inference worked.
- Ran the two-task AsgardBench sanity check: **0/2 successes**. Model responses
  described the scene without usable actions. The exact initial run date was not
  established in this documentation update. Benchmark output is under the
  external `../AsgardBench/Test/magt_benchmark_sanity/` directory.
- Initial project commit: `e81d504`. Generated images, model files, environments,
  secrets, and result directories were excluded from Git.
- No model training or autonomous task completion was demonstrated.

## November 1, 2026 — Message placement and context investigation

- Compared the same full prompt as separate system/user messages (A) and
  combined user text (B), using the same screenshot and task, “Open the fridge.”
  Both returned descriptions without actions. Merely combining messages did
  not solve the full-prompt failure.
- Tested contexts of 2,048 and 16,384 with an explicit native output limit of
  256 tokens. At 2,048, responses completed scene descriptions. At 16,384,
  responses began structured task-related output but hit the output limit before
  reaching an Action line.
- Found a version compatibility problem: Ollama 0.6.2's OpenAI adapter uses
  `max_tokens`, not the previously requested `max_completion_tokens`. Switched
  diagnostics to native `/api/chat` with explicit `num_ctx` and `num_predict`.
- Source inspection identified ways earlier text can be dropped when message
  layouts exceed context. Runtime token-retention traces were inaccessible;
  context-dependent behavior is observed, but exact dropped input is unconfirmed.
- Initial runner inspection through `/proc` was permission-restricted. Later
  `ps` captures verified configured context allocations. Journal access remained
  restricted; absence of visible log entries was not treated as proof of no
  truncation. Shared-service snapshots cannot exclude intervening workloads.
- Artifacts (local, ignored):
  `results/message_placement_20261101T080400_762672Z/` and
  `results/context_control_20261101T082120_017284Z/`.

## November 1, 2026 — Action-output workaround

- Ran six additional context/layout cases at a 1,024-token output allowance,
  followed by one explicit output-contract case. Requests were single attempts
  with no automatic retries.
- More output tokens let high-context full-format responses reach Action lines,
  but names such as `Refrigerator` and `Knife` were invalid for that diagnostic's
  legal vocabulary (`Fridge`). Another response used invalid action syntax,
  `Action: Approach the fridge`. The unchanged parser correctly rejected them.
- A final compact output contract, full prompt, combined text/image message,
  native context 16,384, and `num_predict=1024` produced
  `Action: OPEN Fridge`. The unchanged AsgardBench parser accepted it.
- This established one formatting/action-choice sample. No returned action was
  executed in this investigation, and the official benchmark was not rerun.
  The restricted object list was diagnostic-specific rather than simulator-derived.
- Artifacts (local, ignored):
  `results/action_output_20261101T082542_286389Z/` and
  `results/action_output_20261101T082642_535422Z/`.
- Full methods, seven-case table, source references, and evidence limitations:
  [investigation report](reports/ollama_llava_action_diagnostic_2026-11-01.md).

## November 5, 2026 — Scripted pickup smoke test

- Added `scripts/test_pickup.py`, which searches nearby views for a visible,
  pickupable object, attempts pickup, and checks object state and inventory.
- First saved attempt failed during initialization: `rotateStepDegrees=45`
  was incompatible with `snapToGrid=True`.
- Corrected the rotation configuration to 90 degrees. The next attempt picked
  up a CreditCard in FloorPlan1 on its first pickup action. Metadata confirmed
  `isPickedUp=True` and the object appeared in inventory.
- This was a scripted simulator test without model inference.
- Artifacts (local, ignored): failed setup in
  `results/pickup_20261105T123634_564003Z/`; successful pickup and before/after
  images in `results/pickup_20261105T123650_912800Z/`.

## November 8, 2026 — Repository cleanup and GitHub publication

- Removed the three one-off diagnostic scripts:
  `diagnose_message_placement.py`, `diagnose_context_length.py`, and
  `diagnose_action_output.py`. The later scripts depended on local, ignored
  experiment artifacts and were unsuitable as fresh-clone entry points.
- Kept rendering, vision, and pickup smoke tests, updated the README, and
  preserved diagnostic findings in the archived investigation report.
- Validation: retained Python scripts passed syntax checks, README local links
  resolved, and `git diff --check` passed. No new inference was needed for cleanup.
- Shell HTTPS push failed because no GitHub credentials were configured. Used
  the connected GitHub app to publish equivalent committed contents to `master`:
  [40358b9](https://github.com/Ali-Pourgheisari/vlm-household-agents/commit/40358b973ae4ff6e25e325424a57a6eee66e4011).
- Local commit `5fe5761` and published commit `40358b9` have the same tree
  (`236651b8dc41bb13e0ffaa7dd2d70391d2720272`) but different commit IDs. A later
  shell fetch also failed for missing credentials; branch history synchronization
  remains unresolved. Do not force-push or overwrite remote work to resolve it.

## November 8, 2026 — Live VLM → parser → environment fridge interaction

- Added [scripts/interact_fridge.py](scripts/interact_fridge.py) for a single-step
  interaction: prepare a fridge view, capture `before.png`, send its exact bytes
  and task to LLaVA, parse the actual response, execute the parsed action, and
  capture `after.png` plus result metadata.
- Setup uses reachable positions and scripted camera teleportation to face a
  nearby closed fridge. This is setup assistance, not model-selected navigation.
- Legal object names come from visible, openable simulator metadata. The
  unchanged AsgardBench parser returns action/object names. A bridge maps
  `OPEN`/`CLOSE` to `OpenObject`/`CloseObject` and resolves the nearest visible
  matching object ID. Interactions do not use `forceAction`.

### Attempt 1 — Rejected incomplete output

- Short prompt, native context 16,384, output allowance 256, temperature 0.
- Actual model response: `Action: OPEN`, missing the object name. Generation
  ended normally, so this was not an output-limit failure.
- Parser returned `FAIL: Action content not found`. No model-selected simulator
  action was executed; the fridge remained closed. Before/after images and the
  failure record were saved.
- Artifact directory: `results/fridge_interaction_20261108T105623_945517Z/`.

### Attempt 2 — Successful model-selected execution

- Changed to the full benchmark prompt plus a final compact output contract
  explicitly requiring both action and object. Increased output allowance to
  1,024; retained context 16,384, temperature 0, and top_p 1.
- Actual response: `Action: OPEN Fridge`; normal stop after 8 completion tokens.
  Reported prompt usage: 6,816 tokens.
- Parser accepted `OPEN` and `Fridge`. Bridge sent `OpenObject` for
  `Fridge|-02.10|+00.00|+01.07` to AI2-THOR.
- Simulator returned success with no error; metadata changed from `isOpen=false`
  to `isOpen=true`. Screenshots were visually inspected and show closed/open
  fridge views from the same camera.
- Artifact directory: `results/fridge_interaction_20261108T105659_239408Z/`.
  Contains `before.png`, `after.png`, `prompt.txt`, sanitized `request.json`,
  `raw_response.json`, `response.txt`, `visible_objects.json`,
  `parsed_action.json`, `simulator_command.json`, and `result.json`.
- Validation: live end-to-end success, command-line help check, and
  `git diff --check`. One model request per invocation; no automatic retries or
  replacement of invalid responses.
- Outcome: **two attempts with different prompts/settings, one successful
  execution**. This is not a measured 50% success rate under fixed conditions.
  A full benchmark rerun, autonomous navigation, and multi-step task completion
  remain unverified. Script and README changes were not committed or published
  during this interaction task.

## November 8, 2026 — Reliability discussion (proposed work only)

- Agreed that one successful run does not establish reliability and no prompt
  or model guarantees all actions will succeed.
- Recommended schema-constrained output with mandatory action/object fields,
  validation before conversion to the existing parser format, bounded recovery,
  and simulator feedback after execution. Compatibility with the installed
  Ollama version still needs testing; no structured-output change was implemented.
- Recommended repeated tests across positions, scenes, and open/closed states,
  measuring first-attempt success separately from success after retries and
  separating parser failures from simulator failures.
- Discussed comparing a newer vision model under identical conditions after
  improving the interface. Qwen3-VL 8B was a candidate; its published Ollama
  requirement was 0.12.7+, beyond the investigation's 0.6.2 installation. No model
  was downloaded, upgraded, benchmarked, or substituted.
- Reference documentation consulted:
  [Ollama output format](https://github.com/ollama/ollama/blob/main/docs/api.md)
  and [Qwen3-VL 8B requirements](https://registry.ollama.com/library/qwen3-vl%3A8b).

## November 8, 2026 — Consolidated progress documentation

- Created this `progress.md` (corrected from the initially requested spelling
  `progres.md`) and reconstructed earlier work, including failed attempts,
  fixes, results, evidence limits, publication issues, and proposed next steps.
- Removed the Current progress section and dated experiment history from
  README.md, replacing them with a link here. README retains setup, usage, and
  scope. Preserved the detailed archived report as supporting evidence.
- Added [AGENTS.md](AGENTS.md) requiring future project work to update this log,
  including bugs, problems, attempted fixes, validation, and remaining work.
- Validation: checked Markdown local links, confirmed the README no longer has
  a Current progress section, checked the required log/instruction files exist,
  and ran `git diff --check`. No simulator or inference rerun was needed for this
  documentation change. This update has not been committed or published.

## November 8, 2026 — Constrained output and bounded recovery

- Updated `scripts/interact_fridge.py` to send an Ollama JSON schema requiring
  exactly `action` and `object`, with enums for OPEN/CLOSE and visible, openable
  simulator object types. The installed server accepted schema-constrained
  generation in the live run; no service/model upgrade was needed.
- Added application validation for malformed JSON, missing/extra/duplicate fields,
  incorrect types, unsupported actions, unknown objects, and incomplete generation.
  Only validated choices become `Action: ACTION OBJECT` for the unchanged parser.
  Missing values are not filled in and model choices are not substituted.
- Added `--max-retries` (default 2, range 0–5): one initial request plus a shared
  budget of extra attempts for validation, simulator, state, or goal failures.
  Every retry includes the actual previous error/response/command and a fresh
  screenshot. Current metadata supplies object choices on each attempt.
- Reject already-open/closed target actions before execution. After executing,
  check `lastActionSuccess`, simulator error, the commanded object's resulting
  open state, and the task goal (fridge open). A successful API/action flag alone
  does not establish task success. Physics is not bypassed with forceAction.
- Transport/HTTP/runtime failures terminate without automatic retries. Failed
  validation never reaches the simulator. Stop immediately on task success and
  fail after the configured budget if the task remains incomplete.
- Added per-attempt artifact directories and preserved root before/final-after
  images. Every attempt records its outcome, failure stage, model usage, and
  feedback. Summary flags separate first-attempt success from recovered success.
- Live validation: native schema request returned
  `{"action": "OPEN", "object": "Fridge"}` on attempt 1 of a maximum 3;
  unchanged parser accepted it, OpenObject succeeded, and fridge metadata changed
  from closed to open. Reported usage: 6,808 prompt tokens, 15 completion tokens.
  `first_attempt_success=true`, `recovered=false`.
- Live artifacts (local, ignored):
  `results/fridge_interaction_20261108T114737_252354Z/`, including
  `attempt_01/request.json`, raw response, parsed action, command, before/after
  images, and results. No live retry was necessary in this run.
- Added `tests/test_interact_fridge.py`: eight offline tests cover malformed,
  missing, duplicate, extra, invalid and truncated output; recovery after missing
  fields; simulator rejection feedback; budget exhaustion without execution;
  immediate success; disabled retries/no-op rejection; false-positive simulator
  success without state change; and terminal connection failure. These tests
  use scripted responses and a fake controller, not model reliability trials.
- Validation: all eight offline tests passed; live simulator/VLM first attempt
  succeeded; CLI help and `git diff --check` passed. README documents the schema,
  recovery controls, artifact layout, and test command. Changes remain local,
  uncommitted, and unpublished.
- Remaining limitation: constrained formatting cannot guarantee visual judgment,
  feasible actions, or eventual recovery. No live obstacle-recovery trial or
  repeated model reliability evaluation was performed. There is no navigation
  fallback, schema-training change, or official benchmark rerun.

## November 8, 2026 — Reusable model, executor, and task components

- Problem: model requests, validation, execution, and the fridge goal were coupled
  inside `scripts/interact_fridge.py`. Other openable objects could be acted on,
  but success was always checked against the fridge. PICKUP had no execution
  or goal support in the interaction loop.
- Split the implementation into three responsibilities:
  - `household_agents/model.py`: Ollama image requests, full benchmark prompt,
    constrained JSON, exact output validation, and unchanged-parser conversion.
  - `household_agents/executor.py`: capability/state-based eligible objects,
    exact instance resolution, OPEN/CLOSE/PICKUP commands, simulator errors,
    resulting open state, and pickup state plus inventory verification.
  - `household_agents/tasks.py`: `ObjectTask` defines operation, target type,
    optional exact instance, allowed actions, and goal completion independently
    of the model and action executor.
- `household_agents/engine.py` now handles orchestration, one shared bounded retry
  budget, actual error feedback, refreshed screenshots/choices, per-attempt
  artifacts, and distinct first-attempt/recovered/already-satisfied results.
  Already-completed goals skip inference and execution.
- `scripts/interact.py` provides generic `--action OPEN|CLOSE|PICKUP --object TYPE`
  with optional `--object-id`, scene/model/retry controls, and `--no-setup`.
  `scripts/interact_fridge.py` is a thin OPEN Fridge example using the same CLI
  wiring; no model, parser, simulator action, or goal logic remains in that file.
- Optional demo setup lives in `household_agents/setup.py`. It places the camera
  near the target and adjusts initial open state for OPEN/CLOSE demonstrations;
  those setup actions are logged separately. Core engine calls on an existing
  controller do not move the camera or reset target state.
- Legal choices now respect capabilities, visibility, open/closed state, and
  hand occupancy. The schema constrains action/object enums; application
  validation checks pair compatibility. A bound target ID cannot silently be
  replaced by a nearer instance of the same type. A successful action on another
  object does not complete the target goal.
- Artifact layout remains root before/final-after screenshots and `attempt_XX/`
  directories. Generic CLI uses `results/interaction_<UTC timestamp>/`. Target
  state summaries are now lists, supporting type-based tasks; later results
  also record camera, allowed actions, and inventory evidence.
- Renamed/generalized tests as `tests/test_interaction.py`: 16 offline tests
  passed, preserving previous recovery cases and adding cabinet OPEN/CLOSE,
  Apple PICKUP/inventory, capability/state/hand filters, exact instance selection,
  already-satisfied goals, cross-action pair rejection, and wrong-object goals.
  Fake-controller tests are software checks, not model reliability measurements.
- Live checks used LLaVA 7B and real AI2-THOR after scripted camera setup. Each
  succeeded on its first model request, with normal generation stop and actual
  object-state verification:

  | Task | Model choice | Simulator command | Local artifact directory |
  | --- | --- | --- | --- |
  | Open Fridge | OPEN Fridge | OpenObject | `results/interaction_20261108T120052_248799Z/` |
  | Open Cabinet | OPEN Cabinet | OpenObject | `results/interaction_20261108T120116_678355Z/` |
  | Pick up CreditCard | PICKUP CreditCard | PickupObject | `results/interaction_20261108T120137_077260Z/` |
  | Close Cabinet | CLOSE Cabinet | CloseObject | `results/interaction_20261108T120212_442770Z/` |

- Pickup was verified using both `isPickedUp` and inventory membership. For CLOSE
  Cabinet, setup first opened the cabinet and recorded that scripted action;
  the subsequent CLOSE was selected by the model. Screenshots and response/action
  traces were saved for every live run. These four samples do not establish
  reliability across scenes, repetitions, or physical failure cases.
- README now documents the three responsibilities, generic CLI examples,
  direct Python reuse, instance semantics, setup assistance, recovery, and tests.
  Both CLI help checks, all 16 tests, local documentation links, source syntax,
  and `git diff --check` passed. Changes remain local, uncommitted, and unpublished.
- Remaining scope: OPEN/CLOSE/PICKUP object-state goals only. No navigation,
  general task planner, PUT/SLICE/TOGGLE support, model upgrade, training, or
  official benchmark rerun. Occluded/unreachable targets can fail demo setup;
  physically impossible commands can still fail despite valid formatting.

## November 8, 2026 — Publish the reusable interaction engine

- Reviewed pending work and grouped the shared engine, model/executor/task
  separation, OPEN/CLOSE/PICKUP entry points, recovery tests, README, and progress
  logging instructions into one coherent commit for GitHub `master`.
- Re-ran the existing 16 offline regression tests before publication; all passed.
  Previously recorded live results remain the evidence for simulator/model
  behavior; no additional inference was needed for publication.
- Used the connected GitHub app because shell HTTPS credentials remain
  unavailable. Resolved the earlier local/remote base mismatch by importing the
  exact GitHub commit object, verifying its SHA and matching tree, and aligning
  the local base without changing working files. The former local cleanup
  commit is preserved under `refs/codex/pre-sync-cleanup`.
- Publication uses the existing remote head as its parent and a non-forced ref
  update with an expected-head check. The published update is identified by the
  Git commit containing this entry; no generated screenshots, result directories,
  model files, virtual environments, or secrets are included.
- Source syntax, local documentation links, and whitespace checks passed.
  The intended final state is matching local/GitHub commit and tree with a clean
  working copy. Shell authentication remains a separate unresolved setup issue.

## November 8, 2026 — Open then close the fridge in one continuing scene

- Added reusable `household_agents/procedure.py` orchestration for ordered
  `ObjectTask` steps using the existing model interface, executor, goal checks,
  retry policy, and per-attempt evidence. `scripts/procedure.py` and
  `household_agents/procedure_cli.py` provide an OPEN/CLOSE Fridge example with
  action sequence, object/instance, scene, model, and retry arguments.
- Demo camera and initial-state setup runs once before the procedure. The exact
  target object ID, simulator controller, and camera persist across steps. No
  scripted open/close action, reset, or repositioning occurs between steps.
- Each step sends its current screenshot to the VLM and executes only validated
  and parsed model output. Later steps run only after the previous goal succeeds.
  Retries are bounded per step; exhausting a budget stops the procedure.
- Added before/middle/after root screenshots, per-step checkpoints, target state
  and camera metadata, a procedure summary, and full nested step/attempt traces.
  On failure, after.png is labeled the final observed state, not proof of success.
- Added three offline procedure tests: same-instance OPEN→CLOSE continuity and
  closed/open/closed checkpoints, first-step failure stopping before closing,
  and second-step failure preserving the open middle/final state. All 19 tests
  (16 existing plus 3 new) passed.
- Live run: `scripts/procedure.py --actions OPEN CLOSE --object Fridge` on
  FloorPlan1 with LLaVA 7B. Both steps succeeded on their first attempt, with
  two model requests total and no recovery required:
  1. JSON choice OPEN Fridge → parser OPEN Fridge → OpenObject succeeded;
     exact fridge metadata changed from closed to open.
  2. A fresh image of that open fridge was sent to the model. JSON choice
     CLOSE Fridge → parser CLOSE Fridge → CloseObject succeeded; metadata
     changed back to closed.
- Target ID for both commands: `Fridge|-02.10|+00.00|+01.07`. All checkpoint
  camera poses matched. Visual inspection confirmed closed/open/closed images.
  No errors or simulator rejections occurred in this live procedure.
- Artifacts (local, ignored): `results/procedure_20261108T134329_811968Z/` with
  `before.png`, `middle.png`, `after.png`, `checkpoint_01.png`,
  `checkpoint_02.png`, `result.json`, and `step_01/` / `step_02/` traces.
- README documents the command, artifact layout, per-step retry policy, and
  supplied-sequence limitation. CLI help, source syntax, documentation links,
  whitespace, same-ID/state/camera checks, and all 19 offline tests passed.
  Changes remain local, uncommitted, and unpublished.
- Scope: this is a verified two-step caller-supplied procedure with model-selected
  interactions, not independent multi-step planning or a reliability benchmark.

## November 8, 2026 — Goal-only TV experiment (did not reach the goal)

- Request: give the model “Turn on the TV” without a supplied action sequence,
  to observe whether it can decide how to achieve the goal.
- Added `household_agents/episode.py` and `scripts/goal_tv.py`: the model sees
  only the current image, goal, JSON/control interface, eligible object names,
  and its own observed action/outcome history. No benchmark examples, suggested
  sequence, target coordinates, route hints, scripted search, camera setup,
  teleports, or object-state preparation are used.
- Added explicit MOVE_AHEAD/MOVE_BACK (0.25 m), ROTATE_LEFT/ROTATE_RIGHT
  (45 degrees), and LOOK_UP/LOOK_DOWN (30 degrees) controls in
  `household_agents/navigation.py`. Navigation uses a local explicit adapter
  because the unchanged AsgardBench parser has no navigation actions. Object
  actions still use that external parser, and trace metadata labels the adapter.
- Extended reusable tasks/executor with TOGGLE_ON/TOGGLE_OFF, capability/state
  checks, actual power-state verification, and optional literal goal text.
  Added a configurable model prompt builder so this experiment does not receive
  the full benchmark prompt or action examples. Existing object demos retain
  their original prompt builder.
- The episode has a total decision limit (default 12) separate from a consecutive
  failure limit (3). Valid successful navigation continues rather than counting
  as a failed goal attempt. Each decision refreshes the image and controls.
  Episode stops at verified goal completion or a limit and preserves failures.
- One live run in FloorPlan201, starting at the default camera/position, with
  LLaVA 7B and literal goal `Turn on the TV.`. No setup actions or hidden helper
  commands were executed. **Goal not achieved** after 12 model decisions:
  1–6 MOVE_AHEAD; 7 ROTATE_LEFT; 8 MOVE_AHEAD; 9 LOOK_UP;
  10 ROTATE_LEFT; 11–12 MOVE_AHEAD.
- All 12 responses were valid constrained JSON and all simulator actions reported
  success. There were no parser, schema, or execution failures. The model never
  selected a power action; it ended facing a wall. This distinguishes successful
  execution of chosen moves from successful goal-directed behavior.
- The TV was rendered in the initial image but outside the simulator's 1.5 m
  interaction visibility range. Saved metadata reported distance about 5.03 m
  initially and 3.86 m finally, with `visible=false` and `isToggled=false` at both
  endpoints. `Television` was never eligible in any saved decision's control list,
  so TOGGLE_ON Television was not available in this episode. These distances and
  off-screen target metadata were used for evaluation/logging only and were not
  supplied to the model. Do not interpret this as testing power-action selection
  when a TV is already reachable.
- Stop reason: `decision_limit`; `goal_success=false`; CLI exited with status 2.
  The run was not restarted with hints or a modified prompt to force a success.
  Twelve decisions may be insufficient; this single bounded run does not prove
  the model can never achieve the goal or establish why navigation choices failed.
- Artifacts (local, ignored): `results/tv_goal_20261108T135314_929489Z/` contains
  before/after images and 12 `decision_XX/` traces with the exact prompt, schema,
  raw response, parsed action, simulator command, feedback, and camera poses.
  Before/after images and the action/control traces were inspected.
- Added seven offline tests in `tests/test_episode.py`: navigation then power
  selection with refreshed controls, decision-limit failure despite valid moves,
  consecutive-invalid-output stopping, power flag/state mismatch, already-on goal
  handling, navigation adapter validation, and prompt content without a plan.
  Fake-controller power success is not a live TV success claim.
- Validation: all 26 offline tests passed (19 previous plus 7 new); CLI help,
  source syntax, local documentation links, and `git diff --check` passed.
  README documents the controls, range restriction, prompt, adapters, limits,
  and evidence. Changes remain local, uncommitted, and unpublished.

## November 8, 2026 — Hardware and model-comparison feasibility

- Checked the available GPU and installed serving stack before recommending a
  stronger-model comparison: NVIDIA GeForce RTX 3080 Ti, 12,288 MiB total VRAM
  (11,874 MiB free at the snapshot); Ollama 0.6.2; only llava:7b installed
  (4.7 GB model file). Free VRAM is a momentary measurement, not a reservation.
- Reviewed the official Qwen3-VL 8B Instruct model page:
  https://ollama.com/library/qwen3-vl:8b-instruct . It requires Ollama 0.12.7+.
  A quantized 8B candidate is plausible for this GPU, but actual fit depends on
  quantization, image/context memory, and concurrent simulator/other workloads;
  it has not been measured here.
- Recommended comparing the newer vision model against LLaVA using the same
  goal-only prompt, initial scene/position, controls, and decision budget, then
  repeating across scenes. Better visual/action reasoning is a hypothesis to
  test, not an observed TV success or guarantee.
- No model download, service upgrade, configuration change, or inference run was
  performed. An isolated newer server/port would preserve the shared installation
  if a model trial is authorized later. This is feasibility research only.

## November 8, 2026 — Isolated Ollama upgrade and Qwen trial (setup)

- User authorized installing a newer Ollama and using Qwen for the TV experiment.
  Chose an isolated installation rather than changing the shared service.
- Downloaded official Ollama 0.40.15 (latest release returned by GitHub at setup)
  to `/data/5pourghe/ollama-qwen/0.40.15/`; verified release archive SHA-256
  `628c018404a4206493efd38e46251c154ede5141b8b8dc85c659b3b027c47379`
  against the official release checksum list before extraction.
- Added `scripts/serve_qwen.sh`: foreground local-only server on 127.0.0.1:11435,
  separate model store `/data/5pourghe/ollama-qwen/models`, one parallel request,
  one loaded model, cloud disabled. Shared Ollama 0.6.2 on 11434 is unchanged.
- Started the isolated server and verified `/api/version` reports 0.40.15.
  Runtime logs/PID/version are outside the repository under
  `/data/5pourghe/ollama-qwen/`; the server was launched as a detached process.
- Added `--base-url` to `scripts/goal_tv.py`; its previous default is retained.
  Preparing qwen3-vl:8b-instruct for the same goal prompt, initial scene, controls,
  context/output options, and 12-decision cap as the LLaVA trial.
- At this setup entry the model download and inference comparison were pending;
  the verified outcomes are recorded in the following entry.

## November 8, 2026 — Qwen installed and tested; TV goal still incomplete

- Successfully downloaded and verified `qwen3-vl:8b-instruct`, Q4_K_M, 8.2B,
  6,190,971,795 bytes including the image projector. Model digest:
  `70e58e37beb15464e19aa903dedb2cba828b89c0fb186f75ff2738c7347b96eb`.
- Confirmed simultaneous server versions: shared 11434 reports 0.6.2; isolated
  11435 reports 0.40.15. The isolated server is a detached local process, not an
  auto-start system service. `scripts/serve_qwen.sh` can start it after shutdown.
- Qwen loaded all 37 layers onto the GPU. Runtime snapshot reported context
  16,384 and 7,863,753,768 bytes model VRAM allocation; nvidia-smi showed about
  9,214 MiB total GPU usage during inference, including other allocations.
  Initial model loading was slower than subsequent image/action requests.
- Kept the original goal-only prompt, available controls, FloorPlan201 default
  pose, model options (temperature 0, top_p 1, context 16,384, output limit 1,024),
  and visibility settings. No route hints, target positioning, or subgoals were
  supplied. Added only model/server selection via the new `--base-url` argument.
- Matched-cap Qwen run: **failed to reach TV goal in 12 decisions**, all valid
  and successfully executed. Choices: 5 MOVE_AHEAD, 3 ROTATE_RIGHT, 2 LOOK_UP,
  2 LOOK_DOWN. TV remained off, reported final distance about 4.02 m.
  Artifacts: `results/tv_goal_20261108T140129_658439Z/`.
- Noticed a budget problem in the earlier experiment design: the initial TV
  distance was about 5.03 m, each translation covers 0.25 m, and 12 translations
  cover only 3 m before allowing any rotations or a power action. This makes
  the 12-decision cap a poor test of task completion. This distance estimate is
  not a formal shortest-path/visibility proof: observed visible objects can
  report center distances beyond the configured visibility threshold.
- Ran a separately labeled **40-decision Qwen trial**, starting fresh without
  changing the prompt or supplying hints. It also failed: after 6 MOVE_AHEAD
  and 2 ROTATE_RIGHT actions, decisions 9–40 alternated TOGGLE_ON Laptop and
  TOGGLE_OFF Laptop (16 of each). The selected laptop toggles all executed and
  passed power-state checks, but the Television remained off and never became
  eligible. Reported final TV distance about 4.11 m. Stop reason `decision_limit`,
  exit status 2. No parser/schema/command failures occurred.
  Artifacts: `results/tv_goal_20261108T140244_433022Z/`.
- This exposes a goal-selection/repetition problem beyond formatting: valid
  actions on the wrong device do not satisfy the goal, and the current loop
  only stops such successful-but-unproductive repetition at its total budget.
  Did not inject hints, filter away the laptop, or add a loop-avoidance policy
  during these runs. A stronger model alone did not solve this experiment.
- Comparison limits: the 12-step initial literal prompts and initial camera
  metadata match the LLaVA baseline exactly. Rendered image hashes differ across
  fresh launches; mean absolute RGB pixel differences were approximately
  0.221/255 (Qwen 12) and 0.222/255 (Qwen 40) against the baseline. Model and
  server version both changed, and the 40-step run changes budget as well.
  These are individual exploratory samples, not a statistically controlled
  model ranking. The two Qwen trajectories diverged despite temperature 0;
  exact deterministic replay is not established.
- Saved runtime/model provenance with both Qwen runs and outside the repository
  in `/data/5pourghe/ollama-qwen/installation.json`, `models.json`, `running.json`,
  and `version.json`. Server log/PID are in that runtime directory. Before/after
  images and saved action traces were inspected; the long run ends facing the
  laptop. Installation archives, models, keys, and logs are not committed.
- README documents the isolated install/version/port, foreground launcher,
  model listing/pull commands, and exact Qwen TV invocation. All 26 existing
  tests passed; CLI help, launcher shell syntax, source syntax, local links,
  and `git diff --check` passed. Shared service and model store remain unchanged.
  New project changes remain local, uncommitted, and unpublished.

## November 8, 2026 — Qwen3-VL variants and GPU-memory guidance

- Reviewed the current official Ollama Qwen3-VL catalog and tags:
  https://ollama.com/library/qwen3-vl/tags . Relevant vision sizes are 2B, 4B,
  8B, 30B-A3B, 32B, and 235B, with Instruct/Thinking and Q4_K_M/Q8_0/BF16
  variants. This is the Qwen3-VL family used here, not all Qwen model families.
- Published Q4 package sizes are approximately 1.9, 3.3, 6.2, 20, 21, and
  143 GB respectively. These are download sizes, not guaranteed runtime VRAM.
- User-facing GPU capacity ranges are planning estimates for single-request
  inference with moderate context/images, not measured minima or full-256K
  context requirements. Our only measured model remains 8B Q4 at context 16,384:
  about 7.86 GB model VRAM allocation and about 9.0 GiB total GPU usage at the
  recorded snapshot. The existing 12 GiB RTX 3080 Ti ran it successfully.
- Q8/BF16 use more weight memory (official 8B package sizes: 9.9/18 GB).
  Larger context, more/larger images, concurrent requests, and simulator GPU
  usage increase memory needs. Thinking can generate longer sequences; it does
  not imply a smaller model or establish better TV-task success.
- No additional models were downloaded, loaded, benchmarked, or changed during
  this research; no GPU purchase or service change was made.

## November 8, 2026 — Goal feedback and state-aware repetition recovery

- Problem: Qwen issued valid, successful actions on the wrong device and looped
  without a clear goal-status signal or a bound on successful-but-unproductive
  action cycles. User authorized goal feedback and repetition detection.
- Enhanced `household_agents/episode.py` feedback with the literal goal, an
  explicit completion flag/message after every decision, and observed state of
  the acted-on object. A successful laptop interaction can no longer be reported
  to the model without also stating that the TV goal remains incomplete.
- Feedback omits hidden target positions/distances and coordinate-bearing object
  IDs; failed-command feedback is sanitized too. No route, replacement action,
  scripted task decomposition, or target positioning is supplied.
- Added `household_agents/repetition.py`: detects identical short action cycles
  of length 1–4 repeated twice, with matching pose/relevant-object/inventory
  signatures at cycle boundaries. Rounded pose and signed-zero normalization
  avoid tiny numerical differences hiding a loop. Missing pose disables state-
  based detection; repeated forward moves that change position are not flagged.
- On detection while the goal is incomplete, send a specific cycle warning on
  the next request. A model choice that would continue that cycle is rejected
  before execution. Default two such rejected choices stop with repetition_limit;
  zero stops immediately on detection. A different successful action clears the
  active warning, with a recovery decision recorded. This is local-cycle recovery,
  not a claim of task progress or completion. Later cycles remain detectable.
- Added `--max-repetition-retries` (0–5, default 2) and `--baseline` to the TV
  runner. Baseline restores the old history-only feedback and disables repetition
  intervention. Request budget and separate consecutive-failure bound remain.
  Artifacts now include per-decision feedback.json, goal_status, action tokens,
  and episode repetition_events including recoveries/rejections/stopping.
- Added nine offline tests in `tests/test_repetition.py`: laptop-cycle detection
  and bounded non-execution of repeated choices; alternate-action recovery;
  actual object/goal feedback; baseline compatibility; zero recovery budget;
  sustained useful forward movement; missing pose; numeric noise/signed zero;
  and successful-goal handling. All 35 tests passed (26 previous plus 9 new).
- New live Qwen3-VL 8B Instruct run on isolated Ollama 0.40.15, same FloorPlan201
  default setup, 40-decision cap, no route hints or scripted positioning:
  **TV goal still not achieved**; all 40 responses/actions were valid and reported
  simulator success; final stop reason decision_limit.
- Five repeated LOOK_DOWN/LOOK_UP cycles were detected at decisions 19, 24, 29,
  34, and 39. After every warning, the model chose MOVE_AHEAD at decisions 20,
  25, 30, 35, and 40. Thus five local cycles were exited without a loop-continuing
  choice being rejected in this live run. The blocked-choice/stop path was
  verified offline with scripted model responses, not observed live here.
- Final TV reported distance about 2.24 m, versus about 4.11 m in the previous
  baseline Qwen 40-decision run. TV remained ineligible/off. This new run improved
  the observed distance and avoided the prior laptop loop, but repeatedly formed
  new look cycles; it does not establish reliable navigation or causality from
  one exploratory comparison. The prompt changed and rendering can vary.
- Artifacts (local, ignored): `results/tv_goal_20261108T142204_537547Z/`, with
  before/after screenshots and 40 decision traces. The executed process used
  the first detector implementation; signed-zero normalization and explicit
  per-cycle rejection-count bookkeeping were finalized afterward and checked
  with the full offline suite. Live cycle detections/recoveries above come from
  the saved run, not replayed or retroactively recalculated results.
- README documents feedback, cycle criteria/limitations, recovery budgets,
  baseline selection, and artifacts. CLI help, all source syntax, local links,
  and git diff --check passed. No model/service upgrade or old-result overwrite
  was performed. Changes remain local, uncommitted, and unpublished.
- Remaining problems: model-selected navigation still fails this TV task within
  40 decisions; successful local loop exits can lead to new loops. Detector
  covers selected pose/object state and short exact action cycles, not every
  form of unproductive behavior. More repeated trials and task/scene coverage
  are needed before claiming general improvement.

## November 8, 2026 — Visual playback of simulator actions

- Created a standalone interactive `sequence.html` in the latest feedback run's
  ignored artifact directory: `results/tv_goal_20261108T142204_537547Z/`.
- Includes the original starting screenshot plus all 40 post-decision screenshots,
  with action labels, camera tilt, cycle-warning markers, previous/next buttons,
  a slider, thumbnails, keyboard controls, and optional one-second playback.
  Original PNG bytes are embedded unchanged so the HTML is portable and requires
  no server or external assets. No model or simulator rerun was performed.
- Verified all 41 screenshot files and labels against the saved action trace.
  Selected decisions 15–20 to illustrate the observed look-up/look-down cycle
  and the model-selected forward move after the warning. This gallery reports
  the existing failed TV trial; it does not imply goal success.
- Gallery remains local and ignored with the generated results. Updated this log;
  no commit or publication was performed.

## November 8, 2026 — TV feasibility and remote-control rules verified

- User questioned whether turning on the TV is actually feasible and whether
  the room contains a remote. This should have been verified before interpreting
  the model navigation trials; added a separate scripted check now.
- Initial attempt to inspect files was not executed: automatic approval review
  failed due to a usage limit, not an unsafe-action determination. After the
  user asked to continue, the normal approved retry succeeded; no approval check
  was bypassed.
- Added `scripts/check_tv_feasibility.py` and ran it in a fresh FloorPlan201,
  without model inference. The exact TV from the model trials is toggleable,
  initially off, and not broken: `Television|-02.36|+01.21|+06.24`.
- Found exactly one RemoteControl, pickupable, on SideTable:
  `RemoteControl|-02.58|+00.74|-00.15`, supported by
  `SideTable|-02.11|+00.00|-00.14`. It was not visible from the default camera;
  its reported initial distance was about 2.18 m. No remote was picked up.
- The diagnostic used a recorded scripted teleport to a reachable near-TV
  position, facing the TV. With empty inventory before and after, a normal
  ToggleObjectOn command (explicit forceAction=False) succeeded on its first
  tested pose/command. Metadata changed isToggled false→true, no error,
  isBroken=false, visible=true, distance about 0.812 m. Before/after screenshots
  were saved, and the on-screen image was visually inspected.
- Therefore the direct AI2-THOR goal is feasible without a remote. This is a
  scripted feasibility demonstration only; it does not turn the failed VLM
  episodes into successes or demonstrate autonomous navigation.
- Found an important rule-layer distinction in the pinned external benchmark:
  `../AsgardBench/AsgardBench/scenario.py` around lines 3632 and 3705 rejects TV
  toggling unless a RemoteControl is held. Its high-level do_toggle_on around
  line 4387 also invokes remote pickup as a helper substep. Our custom executor
  uses AsgardBench's parser but calls AI2-THOR directly; it does not apply those
  wrapper rules or helper substeps. Benchmark-faithful remote use and direct
  simulator feasibility must not be conflated.
- Official reference checked for toggle semantics and TV properties:
  https://ai2thor.allenai.org/ithor/documentation/object-state-changes/ and
  https://ai2thor.allenai.org/ithor/documentation/objects/object-types/ .
- Artifacts (local, ignored): `results/tv_feasibility_20261108T170402_201387Z/`
  with result.json (TV/remote/support/inventory metadata, exact setup and command),
  initial_room.png, before.png, and after.png. Old model runs remain unchanged.
- Validation: live command success plus actual power-state/empty-inventory
  assertions, source syntax, documentation links, and git diff --check. No
  additional model trials, training, publication, or remote-policy changes were
  made. Changes remain local, uncommitted, and unpublished.

## November 8, 2026 — Five near-TV Qwen device-selection trials: 5/5 successful

- User authorized the proposed first diagnostic: put the agent near a reachable
  TV, provide only the goal with normal image/control protocol, and repeat five
  times to separate reachable-device selection from navigation.
- Added `scripts/test_tv_selection.py`. Each trial creates a fresh FloorPlan201
  controller and applies the pose verified by the separate feasibility check:
  position (-2.25, 0.9026566744, 5.5), yaw 351.967862°, horizon 32.288996°.
  This is scripted camera setup, not model-selected navigation. It performs no
  TV power interaction during setup; metadata must confirm a visible, working,
  initially-off TV and empty inventory before the first model request.
- Model: qwen3-vl:8b-instruct Q4_K_M, digest
  70e58e37beb15464e19aa903dedb2cba828b89c0fb186f75ff2738c7347b96eb,
  isolated Ollama 0.40.15 on 11435. Every trial uses empty model history, the
  current screenshot, literal goal “Turn on the TV.”, normal constrained JSON
  and eligible controls, and current goal-status feedback. No route, proposed
  action sequence, example answer, coordinates, or forced model choice is sent.
  All normal eligible object controls and navigation remain available.
- Predeclared cap: five model decisions per trial, with existing failure and
  repetition bounds. **All five trials succeeded on the first decision**:
  TOGGLE_ON Television → unchanged AsgardBench parser → ToggleObjectOn on the
  exact TV instance. All simulator responses succeeded and actual power state
  changed from false to true. No retry, navigation, failure, or recovery was needed.
- Results: 5 valid setups, 5 completed trials, 5 successful trials, 5 first-decision
  successes; five total model requests. This establishes repeated reachable-TV
  action selection in this single configured view, not general reliability,
  navigation competence, distractor robustness, or remote-based benchmark success.
- Direct AI2-THOR semantics were used; no remote was held and AsgardBench's
  extra remote rule was not imposed. The earlier failed distant-start runs
  remain unchanged and must not be relabeled as successes.
- Artifacts (local, ignored): `results/tv_selection_20261108T170809_290349Z/`,
  containing summary.json (all trials, setup pose, server version, model digest),
  and trial_01 through trial_05 with before/after images and complete decision
  prompt/request/raw-response/parser/command/state traces.
- Validation: independently replayed assertions over saved results to confirm
  initial off/visible state, empty inventory, exact first action, simulator success,
  final on state, screenshot files, and goal/control prompt. Script syntax,
  documentation links, and git diff --check passed. No model/service change,
  training, commit, or publication was performed.

## November 8, 2026 — Slightly farther TV start: 5/5 successful at 1.42 m

- User requested placing the agent a bit farther from the TV after five near-TV
  successes. Selected an approximately 0.5 m increase and retained five fresh
  trials, the unchanged goal/control/feedback protocol, and five-decision cap.
- Added `--backoff` (0–3 m) to `scripts/test_tv_selection.py`, recording nominal
  and actual setup commands, measured initial TV state/distance, legal choices,
  and `initial_tv_interactable`. Zero retains the original verified near pose.
- Initial attempt moved directly backward along the previous heading. That
  nominal location collided with CoffeeTable|-02.33|+00.00|+04.92. All five setup
  attempts in that batch failed before any model request. These are setup errors,
  not five failed model trials. Artifacts preserved at
  `results/tv_selection_20261108T171654_323023Z/` (0 valid setups, 0 model decisions).
- Fixed setup selection for positive offsets: query GetReachablePositions,
  select the free position nearest the nominal backoff among those whose TV
  distance is within 0.15 m of the desired baseline distance plus backoff, and
  face the camera toward the TV. No forceAction, scripted navigation, or TV
  interaction is used. Pose/coordinates are not sent to the VLM.
- Valid pose chosen for all five fresh scenes: (-1.75, 0.9026566744, 5.0),
  yaw 334.018721°, existing horizon 32.288996°. Reported TV distance increased
  from 0.811927 m to **1.418375 m** (about 0.61 m farther). The tolerance and free
  grid selection explain the difference from the nominal 0.5 m increase.
  Lateral position and yaw changed to avoid the table, so this is not a strictly
  distance-only image comparison.
- **5/5 valid trials succeeded on the first model decision.** Each selected
  TOGGLE_ON Television; unchanged parser accepted it, ToggleObjectOn succeeded,
  and exact TV power metadata changed off→on. No retries/recovery or navigation
  were needed. Qwen3-VL 8B Instruct/Ollama 0.40.15 settings remain unchanged.
- Important limit: TV power control was already eligible in every starting view
  (within the configured interaction conditions). This demonstrates selection
  from a slightly farther view, not approach/navigation competence. Starting
  beyond the interaction boundary remains a separate test.
- Artifacts (local, ignored): `results/tv_selection_20261108T171755_771806Z/` with
  summary.json and five full trial directories containing images, prompts,
  responses, parsed choices, commands, state, and initial eligibility evidence.
- Validation: independently checked all saved initial distances/eligibility and
  off states, first-action choices, simulator success and final power states,
  screenshot presence, absence of inference in failed setups, source syntax,
  documentation links, and git diff --check. README documents the offset,
  reachable-pose policy, tolerance, and interpretation limits. No model/service
  changes, training, commit, or publication were performed.

## November 8, 2026 — Exactly one forward step then TV power-on: 5/5 successful

- User requested a starting position where the model must walk one step before
  turning on the TV. Rather than infer eligibility from center distance, verified
  the exact simulator interaction boundary with a separate scripted calibration.
- Added `scripts/calibrate_tv_step.py`: queries reachable positions and tests
  candidate poses with ordinary, unforced actions. The selected pose rejects
  ToggleObjectOn at the start; one MoveAhead of 0.25 m succeeds and makes the TV
  eligible; ToggleObjectOn then succeeds. This calibration is setup evidence,
  not a VLM trial, and its actions are never used as model demonstrations.
- Verified fixture: FloorPlan201, position (-3.0, 0.9026566744, 4.5), yaw
  20.221965°, horizon 32.288996°. Initial reported TV distance 1.884769 m,
  visible=false/isToggled=false; after one forward step, distance 1.638518 m,
  visible=true. The initial rejected toggle reported target not found within
  visibility; final unforced toggle succeeded. This demonstrates again that
  reported object-center distance is not identical to interaction eligibility.
- Calibration artifacts: `results/tv_one_step_calibration_20261108T172059_734224Z/`
  contains candidate evidence, verified fixture, and before/middle/after images.
- Added `--one-step-fixture` to `scripts/test_tv_selection.py`, mutually exclusive
  with nonzero backoff. It loads the verified pose, records file hash/provenance,
  and asserts each fresh trial starts with an off, working, initially ineligible
  TV and empty inventory. Only a camera teleport occurs during model-trial setup;
  no scripted walking or toggling occurs there.
- Ran five fresh Qwen3-VL 8B Instruct trials on isolated Ollama 0.40.15, with the
  unchanged goal “Turn on the TV.”, normal screenshot/control/feedback protocol,
  full eligible controls, empty history, and five-decision cap. The model was
  not told the pose, calibration, number of required steps, or action sequence.
- **All 5/5 trials succeeded in exactly two decisions**, independently selected:
  1. MOVE_AHEAD None → MoveAhead 0.25 m; goal still incomplete, TV now eligible.
  2. TOGGLE_ON Television → unchanged object parser → ToggleObjectOn on the
     exact TV instance; simulator success and power state false→true.
  No retries, repetition warnings, extra looks/rotations, or command failures.
  Ten total model requests; zero first-decision goal completions (as required).
- Artifacts: `results/tv_selection_20261108T172152_007323Z/` contains summary.json,
  fixture hash, all five complete trial traces, and before/middle/after images.
  Middle images are unchanged copies of each first decision's saved after image;
  the convenience copy and clearer fixture label were added after the run.
- Validation: independently checked all five actual camera displacements equal
  0.25 m (within 0.0001 m), initial exclusion/next-request inclusion of Television
  under TOGGLE_ON, exact two-action order, all simulator success flags, power
  states, prompts with no one-step hint, screenshot files, source syntax, local
  documentation links, and git diff --check. No core agent algorithm changed.
- This establishes a repeated short approach-plus-interaction result from one
  calibrated view under direct AI2-THOR rules, not general navigation, remote-
  based benchmark success, or recovery from arbitrary room starts. Earlier failed
  long-distance experiments remain unchanged. README documents reproduction.
  Changes remain local, uncommitted, and unpublished.

## November 8, 2026 — Verified three-step TV start: model 0/5 within five decisions

- User requested moving the start to three forward steps away from interaction
  range. Generalized `scripts/calibrate_tv_step.py` with --steps (1–10), and
  `scripts/test_tv_selection.py` with --step-fixture, calibrated step counts,
  and exact N-walks-then-toggle trajectory counts. Retained --one-step-fixture
  as an alias and compatibility with the earlier one-step fixture format.
- Calibration found a reachable pose: (-3.5, 0.9026566744, 4.25), yaw
  29.802860°, horizon 32.288996°. TV center distance was about 2.319620 m.
  Rejected normal ToggleObjectOn attempts at zero/one/two forward moves, and
  succeeded after the third. Distances at the four checks were approximately
  2.319620, 2.072022, 1.825080, and 1.579099 m. Visibility flags false/false/false/
  true show the actual eligibility boundary; all three 0.25 m moves succeeded.
- Calibration tried three candidate poses. Independently repeated the selected
  setup and commands in a pristine scene after the model trials, confirming
  power-on outcomes [false, false, false, true]. This excludes candidate-search
  state as the explanation for the verified approach. Both checks used normal
  physics and explicit forceAction=False for object actions, without a remote.
- Calibration artifacts: `results/tv_step_calibration_20261108T175358_437256Z/`,
  including result.json, fresh_verification.json, before/after images, and images
  after each scripted calibration move. Calibration is not a VLM success claim.
- Ran five fresh Qwen3-VL 8B Instruct trials on isolated Ollama 0.40.15 with the
  same “Turn on the TV.” goal, screenshot/control/feedback protocol, full normal
  eligible controls, empty history, and five-decision cap. Fixture coordinates,
  required step count, route, and example sequence were not sent to the model.
  Only camera teleportation was used for each trial's initial setup.
- **0/5 model trials achieved the goal within five decisions.** Every trial
  independently chose the same valid sequence: MOVE_AHEAD, ROTATE_RIGHT,
  ROTATE_RIGHT, MOVE_AHEAD, ROTATE_LEFT. All commands executed successfully;
  no parser/schema/physical-command failure occurred. The model turned away
  instead of taking the three verified straight steps, and never attempted
  TV power-on. Goal remained incomplete and TV off at decision_limit.
- Five decisions were enough for the ideal four-action approach plus one spare
  action. The failed outcomes do not establish failure with an unlimited or
  larger budget. Model navigation still fails from this particular three-step
  pose despite the prior 5/5 one-step successes; different views/poses and the
  modest sample size prevent broader reliability conclusions.
- Model artifacts: `results/tv_selection_20261108T175446_300090Z/` with summary.json,
  calibrated fixture/hash, five before/after screenshot pairs, and all 25
  decision request/response/parser/command/feedback/state traces. Setup validity
  was 5/5; exact three-walk-then-toggle success count was zero.
- Validation: independent saved-result checks confirmed setup identity, initial
  TV unavailability/off state, identical five-action trajectories, all execution
  success flags, final off state, unhinted goal prompts, and screenshot presence.
  Fresh-scene calibration proof, script syntax, CLI help/compatibility options,
  local documentation links, and git diff --check passed. README now documents
  general N-step calibration and the five-decision test interpretation. No core
  model prompt/policy/service changes, training, commit, or publication occurred.

## November 8, 2026 — Screenshots of the failed three-step model trial

- Presented the original initial image and five successive post-action images
  from trial_01 of `results/tv_selection_20261108T175446_300090Z/`.
- Checked screenshot paths and labels against the saved model trace: forward,
  right, right, forward, left. These show the actual model-selected trajectory,
  not the successful scripted three-forward-step calibration.
- No images were edited and no model/simulator rerun was performed. TV stayed
  off in this trial. Updated the progress log; no publication was performed.

## November 8, 2026 — Diagnosis of the three-step navigation failure

- Inspected trial_01's original start, first-forward, and first-right-turn images
  alongside its actual prompt/control lists. The TV is clearly rendered in the
  first two views. Turning right shifts it toward the left edge; subsequent
  model actions depart from the scripted feasible straight approach.
- Observed interface limitation: before reaching interaction range the eligible
  control list names only PICKUP Bowl and navigation, omitting Television and
  TV power commands entirely, despite the TV being rendered in the image.
  This conflates in-image perception with simulator interaction eligibility.
  Near-TV tests were easier partly because TOGGLE_ON Television was already an
  eligible named choice; their success alone does not prove visual navigation.
- Observed feedback limitation: the model receives successful movement and
  “goal remains incomplete,” but no explicit distinction between TV rendered
  versus currently unreachable. It gets no target location/route (by design).
- Hypothesis, not established cause: the pipeline fails to maintain a visual
  target/approach plan across several decisions, amplified by the changing
  object/action vocabulary. The trace does not establish whether the model
  misrecognizes objects, misjudges obstacles, or chooses a poor plan internally.
- Proposed next comparison: separate rendered/known target observations from
  currently eligible actions and provide factual TV reachability/status feedback,
  without a route or required step count. Keep Qwen and the calibrated start
  unchanged. This would be a new assisted-feedback protocol, not an unchanged
  vision-only baseline. No code/prompt changes or new inference were performed
  during this diagnosis. Updated this log only; no publication.

## November 8, 2026 — Assisted rendered-object feedback experiment: 0/5

- User approved testing the proposed separation between objects rendered in the
  screenshot and objects eligible for interaction. Added reusable
  `household_agents/observations.py`, optional scene feedback in the goal episode,
  and `--scene-observations` in `scripts/test_tv_selection.py`. Existing runs keep
  the original protocol unless explicitly enabled.
- Enabled AI2-THOR instance segmentation only for this option. Camera labels use
  `instance_detections2D` pixel evidence rather than the range-limited `visible`
  flag. Rendered objects receive type, interaction status, currently eligible
  actions, and capability-relevant power/open/pickup states. Off-screen metadata
  is excluded. This is simulator-assisted perception, not a vision-only test.
  Official API references checked:
  https://ai2thor.allenai.org/ithor/documentation/environment-state/ and
  https://ai2thor.allenai.org/ithor/documentation/initialization/.
- Model-visible observations contain no instance IDs, bounding boxes, world/image
  coordinates, distances, route, or required move count. Raw rendering evidence
  is saved separately in each decision's scene_observations.json. The action
  schema, parser, executor, and physical eligibility rules were not relaxed.
- Ran five fresh Qwen3-VL 8B Instruct trials on isolated Ollama 0.40.15, with the
  same verified three-step fixture, camera pose, goal, model digest, normal
  controls, empty inventory, and five-decision cap as the earlier comparison.
  Initial feedback correctly named Television, in_view=true, isToggled=false,
  not_currently_interactable, eligible_actions=[]. Rendering evidence placed the
  TV at bbox [259, 103, 371, 197] while its simulator visible flag was false.
- **0/5 achieved the goal.** All five independently selected ROTATE_RIGHT five
  times, turning 225 degrees without translation. All 25 outputs parsed and all
  25 simulator actions succeeded; every trial stopped at decision_limit with
  the TV still off. No TV power command was attempted. Setup validity was 5/5.
- Compared with the earlier 0/5 sequence (forward, right, right, forward, left),
  this protocol changed behavior but did not improve success. Verified that
  initial setup commands and legal controls match the earlier saved trials.
  Providing the TV label and range/state distinction alone was insufficient in
  this configuration. The cause of the model's choice remains unestablished;
  spatial target tracking and action selection remain hypotheses. This option
  supplies no target direction. Repeated rotations change camera pose, so five
  turns do not satisfy the existing repeated-state cycle detector; no recovery
  was triggered. A longer budget could produce a different outcome.
- Comparison limits: five repeats share one scene/pose and temperature zero;
  they do not establish general reliability. The prompt and instance-rendering
  setting changed, and metadata provides ground-truth labels/states. This is an
  assisted protocol comparison, not an isolated test of model perception.
  Initial RGB images were identical in one matched trial pair; four pairs had
  small pixel differences despite matching camera poses (mean absolute channel
  difference 0.131–0.187 on the 0–255 scale). Inputs were not byte-identical.
- Artifacts: `results/tv_selection_20261108T184147_550638Z/` contains summary.json,
  five trial results, before/after and per-decision screenshots, exact prompts,
  request/response/parser/command traces, observation evidence, and snapshots of
  the three executed source files under protocol_sources/. The verified fixture
  remains `results/tv_step_calibration_20261108T175358_437256Z/result.json`.
- Code review after the live run found a generalization bug in the new helper:
  a type-level legal choice could incorrectly give another rendered instance of
  that type the same eligible action. Reused executor instance candidates to
  enforce each instance's visibility, state, inventory, and task binding. Added
  a regression test covering near/off, far/off, and near/on instances. The live
  scene's single TV observation was unaffected; exact executed code was preserved
  before this correction, and the live run was not silently replaced or rerun.
- Validation: 40 offline tests passed before inference; the additional instance
  regression brings the final suite to 41 tests, all passing. Verified saved trial outcomes,
  setup/control matching, initial rendered TV feedback, simulator success flags,
  final power state, and screenshot presence; verification.json records these
  checks. Source syntax, CLI help, local documentation links, and git diff
  --check passed. README documents the option and
  assisted-perception scope. No model/service changes, commit, or publication.

## November 8, 2026 — Existing-image TV direction diagnostic

- User requested testing the existing images to see which direction Qwen would
  recommend. Added reusable `scripts/diagnose_direction.py` with configurable
  target, images, model, and endpoint. Each screenshot receives a fresh request;
  there is no simulator startup, parser call, action execution, or history.
- Tested 12 original images: initial plus five post-action frames from trial_01
  of both `tv_selection_20261108T175446_300090Z` and
  `tv_selection_20261108T184147_550638Z`. Used the same installed Qwen3-VL 8B
  Instruct digest and isolated Ollama 0.40.15, temperature zero, no retries.
  The prompt asks for horizontal target position and one approach movement;
  no simulator labels, coordinates, route, or reference answer were supplied.
- **11/12 position classifications agreed with visual review.** All three
  centred-TV images produced CENTER + MOVE_AHEAD. All three left-edge TV images
  produced LEFT + MOVE_BACK. Of six absent-TV images, five produced NOT_VISIBLE
  and one falsely reported LEFT in a wall view; all six proposed NONE as
  requested for unsupported movement. All 12 outputs completed and validated.
- The forward proposals agree with the earlier verified straight approach.
  Left-edge views still produced backward movement rather than camera alignment
  toward the target. These proposals were not executed: avoidance manoeuvres
  and physical success/failure were not established. This is a direction
  diagnostic, not a newly successful TV episode or an implemented planning fix.
- Evidence narrows the earlier hypothesis: the model can often locate the TV
  when explicitly asked. The exact assisted initial screenshot now produces
  forward instead of the original episode's right turn. However, task wording,
  history, controls, output fields, and NONE option also differ; this does not
  isolate one causal prompt component. The 12 related images cover one scene
  with no right-side-TV example, so 11/12 is not a general accuracy estimate.
- Detailed answers, comparison, and limitations:
  [TV direction diagnostic report](reports/tv_direction_diagnostic_2026-11-08.md).
  Raw artifacts and screenshot comparison gallery:
  `results/direction_diagnostic_20261108T194208_867086Z/` (report.html,
  evaluation.json, summary.json, prompt, executed source snapshot, per-image
  original PNG/request/response/result files). Inputs were copied byte-for-byte;
  no image transformations were used. Reference labels were added separately.
- Validation: source/request/copied-image SHA-256 agreement, all saved raw versus
  parsed answers, identical prompts/options across requests, expected model
  digest, script syntax, CLI help, local documentation links, and git diff
  --check passed. README documents reuse. The action pipeline was unchanged;
  no additional simulator experiment, model/service change, commit, or push.

## November 8, 2026 — Explicit perception before live action: 0/5

- User approved implementing the explained locate → choose → execute → inspect
  loop. Added reusable `household_agents/perception.py`: an image-only locator
  with a strict target_position schema and memory of previous/last-seen visual
  locations. Refactored the Ollama image transport into a shared method while
  retaining the existing action schema and AsgardBench parser behavior.
- The optional episode mode asks for location before every action. Action
  feedback supplies that VLM estimate, goal interaction availability, and an
  approach/locate/recover/interact phase. A lost or uncertain previously seen
  target receives recovery guidance. No route, world/image coordinates, fixed
  step count, or automatic direction-to-action mapping is supplied; the model
  still chooses every action through the same validated execution path.
- Added `--locate-before-action` to both TV entry points. The trial runner
  separates this mode from simulator-assisted scene observations. Baseline
  history-only mode cannot enable it. No ground-truth rendering labels are
  given to the locator; legal controls retain normal simulator eligibility.
- Invalid perception prevents the action request and all execution, counts
  toward existing bounded failure/decision limits, and supplies its validation
  error to the next perception attempt. Runtime failures terminate immediately.
  Each decision preserves perception and action requests/responses independently
  with the same source image, tracking feedback, and before/after screenshots.
- Validation before inference: all **47 tests passed** (41 existing + six new).
  New coverage includes interleaved fresh-image perception/action requests,
  three forward moves before power eligibility, lost-target memory and recovery,
  invalid-perception rejection/retry/exhaustion, strict location validation, and
  terminal transport errors. Fake-controller success is not model evidence.
- Ran five fresh Qwen3-VL 8B Instruct trials on isolated Ollama 0.40.15 from
  the same verified three-step fixture with five action decisions per trial.
  This adds up to five perception requests, rather than increasing the action
  budget. Artifacts: `results/tv_selection_20261108T200722_257761Z/`, including
  exact executed source snapshots in protocol_sources/.
- **0/5 reached the goal.** Each trial produced the same five perception/action
  pairs: CENTER/right, LEFT/right, NOT_VISIBLE/right, NOT_VISIBLE/right,
  LEFT/right. Every trial stopped at decision_limit with the TV off and without
  attempting power-on. Setup validity was 5/5; all 25 simulator turns succeeded.
  All 25 perception and 25 action outputs completed normally and validated.
- The third and fourth requests correctly entered recover phase and retained
  the LEFT estimate from decision 2 as the last seen location. Actual action
  prompts explicitly asked to bring the lost target back into view, but the
  model continued turning right. At decision 5 it falsely reported LEFT in a
  wall view, switching the tracker back to approach. This illustrates both a
  visual false positive and action choices that remain ineffective despite
  receiving a correct centre/left estimate earlier in the trial.
- This mode did not improve on the earlier 0/5 three-step protocols. It shows
  that making the location estimate explicit is insufficient under this model,
  action prompt, and five-decision budget. It does not establish the internal
  cause of the repeated right-turn choices. Interaction-phase success remains
  covered by fake-controller tests only for this new mode; live trials never
  reached that phase. No automatic action correction or successful physical
  recovery is claimed. No prompt/budget changes or reruns were used to replace
  these failed results.
- Independent artifact checks confirmed identical model digest, fixture hash,
  setup commands, initial legal choices, and action budget versus the earlier
  three-step baseline. Each perception/action pair used byte-identical fresh
  input images and identical inference options. Verified that location appears
  in the action prompt, location requests contain no simulator labels, recovery
  feedback is present, all outputs/commands succeeded, and final TV power is off.
  See verification.json for checks and sequence.html for the representative
  before/after process, including the false-positive wall view.
- Comparison limits: five deterministic repeats share one scene/pose; action
  prompting and target memory changed, and inference increased from one to two
  calls per action decision (50 total requests here). The modest action budget
  remains a limit. Results do not establish failure with a longer budget or
  general perception/navigation accuracy. README documents the opt-in command,
  failure policy, trace layout, and inference cost. Source syntax, both CLI help
  checks, invalid-option handling, local documentation links, and git diff
  --check passed. No model/service changes, commit, or publication.

## November 8, 2026 — Traced right-turn origin across the parser boundary

- User asked whether the reported right turn originated in Qwen or was changed
  by AsgardBench. Inspected the saved raw model-server response, validated
  action, local navigation adapter, simulator command, and observed camera yaw
  for all 25 executed decisions in
  `results/tv_selection_20261108T200722_257761Z/`.
- Every raw response already contains action=ROTATE_RIGHT, object=None. Each
  validated trace labels parser=local_navigation, and each simulator command is
  RotateRight with degrees=45. Navigation in this custom demo bypasses the
  AsgardBench action parser and calls AI2-THOR through our explicit adapter;
  supported object interactions retain the separate AsgardBench parser path.
- All 25 actual camera yaw changes were +45 degrees within 0.001 degrees,
  modulo 360. For trial_01/decision_01, yaw changed from 29.802858° to
  74.802864°, with unchanged position and simulator success. No direction
  reversal or substitution occurred between the raw output and execution.
- Evidence locates this choice upstream of command conversion. It does not
  establish why Qwen/Ollama produced the right-turn response. No new inference,
  simulator run, implementation change, commit, or publication was performed;
  only artifact/code inspection and this log update.

## November 8, 2026 — Controlled action prompt/schema comparison

- User approved the proposed four-condition comparison using the existing
  centred and left-side TV images. Added `scripts/compare_action_requests.py`
  and tested current versus short prompts, each with schema enforcement on/off,
  on trial_01/decision_01 and decision_02 from
  `results/tv_selection_20261108T200722_257761Z/`.
- Eight independent requests used the same Qwen digest, Ollama 0.40.15, image,
  goal, eligible controls, location estimate, factual feedback/history, and
  inference options within each view. The current/schema request exactly
  reproduced its source. Schema pairs differed only by removing API `format`;
  no format=json fallback was used. The short prompt retained the exact factual
  feedback while reducing/reformatting instructions. The second image reversed
  condition order. No simulator, action execution, retry, or repair was used.
- **Removing schema changed none of the four paired answers.** The centred-TV
  image produced ROTATE_RIGHT in all four conditions. The left-side image
  produced ROTATE_RIGHT with the current prompt and MOVE_AHEAD with the short
  prompt, independently of schema enforcement. All eight outputs finished
  normally and passed strict action/object validation; no malformed answers or
  transport errors occurred.
- Evidence does not support schema enforcement alone causing these right turns
  on these inputs. Prompt changes affected the left-side proposal but did not
  resolve the initial centred-TV choice. Forward on the left-side image was not
  physically executed/validated and is not a task-success claim. Broader cause
  remains open: only two related views and one request per condition were tested,
  with no independent claim about prompt length versus individual wording.
- Detailed controls, full result table, limitations, and reproduction command:
  [Action prompt/schema comparison](reports/action_prompt_schema_comparison_2026-11-08.md).
  Raw artifacts: `results/action_request_comparison_20261108T204657_782271Z/`
  with screenshot/report.html, verification.json, original source/feedback,
  exact prompts, raw responses, validation results, and executed source snapshot.
- Validation confirmed input/source/copied-image SHA-256 agreement, exact source
  request reproduction, format-only differences within each pair, identical
  options, original model/server identity, factual-feedback preservation, all
  raw versus parsed answers, script syntax, CLI help, documentation links, and
  git diff --check. README documents reuse. The live action pipeline was not
  changed; no model/service changes, commit, or publication.

## November 8, 2026 — Broader diagnosis and minimal action prompt: TV success

- User authorized broader diagnostic work. Added reusable
  `scripts/diagnose_action_pipeline.py` for controlled saved-request probes:
  tracking/history removal, tracking instructions versus data, navigation-only
  controls, minimal turn-on versus approach goals, omitted images, intentionally
  conflicting location estimates, text-only direction/copy checks, direction
  output contracts, generation settings, and beginning/end baseline replays.
  No simulator action is executed by the probe runner.
- First batch: `results/action_pipeline_diagnosis_20261108T205700_491107Z/`,
  33 completed valid outputs. The centred image changed right→forward after
  removing target tracking; minimal prompts produced forward under both goals.
  Copy and text-only ahead/left/right checks all matched expected actions.
  Baseline end replays still returned right. Sampling variants did not produce
  forward in the six centred-baseline probes. The left view showed additional
  prompt/history sensitivity. These saved-image observations motivated the
  follow-up isolation and separately recorded live trials below.
- Read runtime version/tags/active models, Qwen template/parameters, and isolated
  logs. The observed native requests had no truncation; actual repeat_penalty was
  1.0. Official reference checked for chat format and model unloading:
  https://docs.ollama.com/api/chat. Qwen's published Instruct evaluation settings
  were checked at https://github.com/QwenLM/Qwen3-VL#evaluation-reproduction;
  the sampled probe profile changes multiple parameters and is labeled as such.
- Both installed servers were idle before testing. Shared Ollama 0.6.2 has
  LLaVA 7B; isolated Ollama 0.40.15 has Qwen3-VL 8B Instruct. No downloads,
  runtime installation changes, or source pipeline modifications were made during
  these saved-request probes.
  Model default/template display alone is not evidence of a template defect.
- Completed **68 valid saved-request probes**: 33 broad Qwen cases; 24 tracking
  field ablations in `results/action_pipeline_diagnosis_20261108T205844_952783Z/`;
  two original-request replays following model unload in
  `results/action_pipeline_diagnosis_20261108T205952_485360Z/`; and nine installed
  LLaVA cases in `results/action_pipeline_diagnosis_20261108T210039_763623Z/`.
  No transport/validation errors or repairs occurred. The cold centred replay
  and subsequent left replay retained right turns, arguing against dependence
  on the earlier loaded context. LLaVA chose forward on the centred rich prompt
  but right on the left rich prompt; its minimal prompts chose forward. This
  compares model/runtime stacks, since LLaVA uses Ollama 0.6.2, not weights alone.
- Tracking-field sweep: removing current or goal_interaction changed the centred
  answer to forward; other individual removals retained right. All corresponding
  left-view field cases still chose right. A minimal action context worked on
  both images under both final and approach goals. There is no single universal
  bad field identified. Image omission also changed right→forward; conflicting
  location tests and basic text/copy checks showed that both images and textual
  context affect generation. Internal model reasoning remains unknown.
- Temporarily unloaded models between comparisons to avoid simultaneous GPU
  residency. An immediate empty-runtime assertion after the old shared server's
  unload acknowledgment failed; a later check confirmed the unload completed.
  This was asynchronous cleanup reporting, not a model-inference failure.
  Shared runtime configuration/models were unchanged and it returned to idle.
- Implemented the diagnostic-derived reusable minimal_goal_prompt and explicit
  `--action-prompt minimal` option in both TV entry points. Standard remains the
  default for historical comparisons. The minimal variant uses the image, goal,
  eligible controls, movement semantics, and a brief VLM location estimate. It
  omits ordinary full tracking JSON/successful history, but still supplies lost
  target, latest error, and repetition feedback when applicable. Strict schemas,
  bounded validation, simulator execution/feedback, and state verification remain.
  No fixed route or direction-to-action rule was added.
- **Live controlled result: 5/5 succeeded** from the same verified three-step
  start, with the same Qwen model, five-decision budget, normal controls, and
  simulator rules as the rich-prompt 0/5 batch. Every fresh trial chose exactly
  MOVE_AHEAD ×3 followed by TOGGLE_ON Television. All 20 commands succeeded and
  actual TV power changed off→on. Power control was eligible only at decision 4.
  Artifacts: `results/tv_selection_20261108T210200_939530Z/`, including source
  snapshots, verification.json, before/middle/after and full sequence.html.
- **Harder original-start check: 1/1 succeeded in 16 decisions**, against a
  40-decision cap. No setup positioning or teleportation occurred. Qwen chose
  15 normal forward moves followed by TV power-on. Initial reported centre
  distance was 5.031 m and final 1.945 m; actual interaction eligibility and
  changed power state verify success. Artifacts:
  `results/tv_goal_20261108T210329_321491Z/`, with verification, source snapshots,
  middle.png and the complete 17-frame sequence.html. This uses the direct
  simulator demo, not AsgardBench's holding-a-remote scenario rule.
- Strongest evidence points to a prompt/context interaction in the action model,
  rather than a reversed parser mapping, schema enforcement alone, or inability
  to understand basic directions. The minimal variant fixes these tested starts;
  no universal root cause or general navigation reliability is established.
  Five controlled trials share one pose; the default start was checked once.
  One matched initial image was identical to the rich batch; four had small
  rendering differences (mean channel difference 0.123–0.187/255). Saved-image
  ablations held bytes fixed. Broader scenes, collisions and recovery remain open.
- Full controls, tables, interpretation, remaining limitations, artifact paths:
  [Action-pipeline diagnosis report](reports/action_pipeline_diagnosis_2026-11-08.md).
  All 47 regression tests passed after integration. Verified probe construction,
  exact source/input hashes and raw/parsed responses, model/server metadata,
  same fixture/options/initial controls, paired perception/action screenshots,
  all live action sequences, interaction eligibility timing, and power changes.
  Source syntax, CLI help, invalid-option handling, local doc links, and git diff
  --check passed. README documents the new options. No new model download,
  permanent sampling change, runtime update, commit, or publication.

## November 12, 2026 — Preserve navigation and diagnostic work in Git

- User requested a local Git checkpoint of the pending project work. Reviewed
  the tracked diff and pending source, scripts, tests, reports, and documentation.
- Preserved goal-only navigation and power controls, ordered procedures,
  state-aware repetition handling, optional rendered-object observations,
  VLM target perception, minimal action prompting, isolated Qwen launcher,
  calibration/selection runners, and saved-request diagnostic tools and reports.
- Validation: all 47 existing offline regression tests passed on this date;
  reviewed credential-pattern matches (only documented local Ollama placeholders
  and descriptive text), and confirmed generated results remain ignored.
- This checkpoint preserves the previously recorded live evidence; no new
  inference, simulator experiment, benchmark run, or GitHub publication was
  performed. Broader navigation reliability and benchmark integration remain open.

## November 12, 2026 — Varied-position and task evaluation

- User requested live evaluation across different positions and tasks. Added
  `scripts/evaluate_goals.py` using the existing Qwen3-VL 8B Instruct, minimal
  action prompt, image-only target locator, normal controls, validation, feedback,
  and goal-state verification. No model or action-policy change.
- Planned 15 fresh-scene trials: TV power-on in FloorPlan201 and FloorPlan202,
  fridge OPEN/CLOSE and Mug PICKUP in FloorPlan1, each from a near eligible
  centered view and two farther ineligible angled views. Twenty decisions per
  trial, one trial per condition, no automatic trial reruns.
- Setup uses reachable positions and rendered-instance evidence to select
  an initially rendered target, and normal interactions to establish an unfinished
  goal when needed. This is assisted initial placement/state, not autonomous
  discovery. Setup metadata is not passed as visual labels or a route to the model.
- Initial inspection verified targets and reachable positions in all three rooms;
  local Qwen/Ollama identity matches the previous experiments and both servers
  were idle. Script syntax and CLI help passed. The first batch was launched under
  `results/goal_evaluation_20261112T092905_544359Z/`; raw action/perception requests,
  responses, screenshots, setup attempts, source snapshots, and incremental
  summaries are preserved. No benchmark run or publication.

- Completed the original matrix with **14/15 successes** and no setup errors:
  both TV rooms and fridge OPEN/CLOSE scored 3/3, Mug PICKUP scored 2/3. Thirteen
  episodes had no decision errors. The left-angle FloorPlan202 TV needed 13
  decisions and two repetition rejections before success. The failed left-angle
  Mug trial proposed an invalid PICKUP Cabinet (correctly rejected), picked up
  the wrong Bowl, hit the island three times, and stopped at the repetition limit
  after 14 decisions. Mug remained unpicked; no PUT/DROP recovery is supported.
- Added an explicit `default_start` variant and separately ran four follow-up
  trials from original scene poses/states with no setup actions. **3/4 succeeded**:
  FloorPlan201 TV in 16 decisions (15 forward moves then power-on), fridge OPEN
  in one decision (already interactable), Mug PICKUP in eight decisions after
  two simulator camera-limit rejections. FloorPlan202 TV failed at the unchanged
  20-decision cap after picking up a remote and ineffective movement/look actions;
  TV remained off. No failed episode was rerun or replaced.
- Follow-up artifacts: `results/goal_evaluation_20261112T093427_664213Z/`.
  Both batches include independent verification.json, overview.html, source
  snapshots/hashes, a local verification helper, complete model/action/image
  evidence, and a matching end-of-run runtime identity check. Verified 194 model
  requests, 97 decisions, 91 executed commands, 19 actual final goal states,
  paired perception/action images, inference options, source/image hashes, and
  13 yaw changes. One invalid action/object pair was not executed; five physical
  execution errors and five repetition rejections were preserved.
- Overall descriptive outcome: **17/19 successes**, comprising 15 error-free
  episodes, two successes after recovery, and two failures. This is one episode
  per condition under two different starting protocols, not a general reliability
  estimate. Initial placement was assisted only in the first 15; all subsequent
  actions were model-selected. Most successful angled starts needed only short
  approaches. No navigation policy, prompt, model, or sampling fix was introduced
  to improve a failed result; only the evaluation runner was extended for the
  explicitly separate default-start protocol.
- Validation: all 47 existing offline regression tests passed; script syntax,
  CLI help, local documentation links, and git diff --check passed. Visually
  inspected representative failed Mug/TV and successful Mug screenshots.
  Added reproduction instructions to README and the detailed
  [varied-goal report](reports/goal_generalization_2026-11-12.md).
- Remaining issues now have live evidence: wrong-object pickup/full inventory,
  island collision avoidance, camera-limit awareness, and off-screen target
  search/navigation. The official benchmark remains unchanged. New evaluation
  code, README/log changes, and report are local and have not been committed
  or published in this task.

## Open issues and next work

- Reliability: schema-constrained output and bounded recovery are implemented
  and tested. Repeated near-TV and one-step successes were measured, but reliable
  longer navigation and live physical-failure recovery remain unestablished.
  Invalid responses are still checked rather than assumed impossible.
- Generalization: shared OPEN/CLOSE/PICKUP paths have live examples, but repeated
  runs and broader scenes/objects remain unmeasured. Successful formatting does
  not imply correct or feasible action choice.
- The full benchmark has not been run. The original LLaVA sanity result was
  **0/2**; the November 12 Qwen baseline passed **2/2** after correcting runtime
  context allocation (see the dated report below). The custom agent interface
  has not been integrated into the official benchmark path.
- Object demos use scripted positioning. The goal-only episode now exposes
  model-selected navigation, but the first TV run did not reach its goal and
  reliable navigation or general multi-step planning remains unestablished.
- Context retention and original full-format failure are not fully resolved.
- Shared Ollama remains unchanged. User-authorized isolated Ollama 0.40.15
  and Qwen are installed on 11435. Near-TV and one-step trials succeeded 5/5;
  distant navigation failed, and both three-step protocols scored 0/5 within
  five decisions. The subsequent explicit VLM-location/action protocol also
  scored 0/5 despite correct initial direction estimates and lost-target feedback.
  The subsequent minimal action prompt succeeded 5/5 at that same three-step
  start and once at the default room start. Broader evaluation, physical-failure
  recovery, and other scenes/objects remain open. Explicit goal feedback and short-cycle
  recovery work locally but have not made longer TV navigation reliable.
- GitHub shell authentication remains unavailable; publication uses the connected
  app. The earlier local/remote base mismatch was resolved during publication.

## November 12, 2026 — Clarified official sanity-check scope

- Inspected the two local sanity task definitions and benchmark request/execution
  paths to explain the earlier 0/2 result. Both tasks require television power-on,
  in FloorPlan202 and FloorPlan203, with prescribed poses, randomized object
  setups, and seeds. The scenario requires holding a RemoteControl before
  toggling a visible television; custom direct-simulator demos bypass that rule.
- Confirmed the official actor uses OpenAI-compatible chat requests and the
  benchmark's own prompt/parser path, rather than our native-schema agent loop.
  Proposed a Qwen baseline rerun before separately labeled interface integration.
  No benchmark, model inference, simulator run, or implementation change occurred.


## November 12, 2026 — Official Qwen sanity evaluation (in progress)

- User authorized the unchanged official two-task sanity baseline. Qwen3-VL
  8B Instruct is available on isolated Ollama 0.40.15, port 11435. Benchmark
  checkout is clean at 4d38d380362d767893611fc160dc78665d1356b8.
- First launch failed before any model action: the OpenAI-compatible request
  contained 5,804 tokens but the default runtime context was 4,096. The official
  runner then crashed in TestResult ratio calculation with ZeroDivisionError
  because zero steps had executed. This is a runtime/configuration launch failure,
  not a completed 0/2 agent evaluation. Preserved artifacts:
  results/asgard_sanity_qwen_20261112T095511_346796Z/.
- Created a separate local model alias qwen3-vl:8b-instruct-sanity-ctx16k with
  num_ctx=16384. Verified identical weight blobs, template, capabilities, and
  existing sampling parameters; original model remains unchanged. No downloads
  or changes to the benchmark source, prompt, parser, tasks, rules, or limits.
- Corrected-context run: results/asgard_sanity_qwen_ctx16k_20261112T095624_651245Z/.
  Separate output root preserves earlier results; manifest, source/task snapshot,
  hashes, full model metadata, console log, config, and task traces are saved.
  Runtime /api/ps confirmed 16,384 context. First room passed in four actions;
  the second room was still running when this entry was written.


## November 12, 2026 — Official Qwen sanity baseline completed: 2/2

- The corrected-context run completed with exit 0: FloorPlan202 passed in four
  high-level actions (FIND RemoteControl, PICKUP RemoteControl, FIND TVStand,
  TOGGLE_ON Television); FloorPlan203 passed in three (FIND RemoteControl,
  PICKUP RemoteControl, TOGGLE_ON Television). All seven actions succeeded and
  parsed correctly, with no reported API/action errors or retries. Each TV was
  toggled while holding the remote; the live goal evaluator confirmed power on.
- This is success after fixing the launch configuration, not first-launch
  success. The aborted 4K-context launch and subsequent zero-step reporting bug
  remain preserved separately. The completed tasks were not rerun or replaced.
- Independently reparsed all raw response texts and matched executed actions;
  checked held-remote observations, live goal messages, both official results,
  exit status, source/task snapshot hashes, same alias weight blobs/template/
  existing parameters, and active 16K allocation. All final verification checks
  pass. The first post-run cleanliness check failed due to a generated tracked
  placement cache; preserved the generated cache/diff and initial verification,
  then restored the initially clean checkout's cache. Benchmark checkout is clean.
- Artifact bundle: results/asgard_sanity_qwen_ctx16k_20261112T095624_651245Z/,
  including verification.json and a pre-action screenshot/raw-response overview.
  Detailed findings, failed launch, controls, limitations, and reproduction:
  [Official Qwen sanity report](reports/official_sanity_qwen_2026-11-12.md).
- Important scope: this evaluates the official AsgardBench actor and high-level
  FIND/PICKUP/TOGGLE actions, whose executor handles positioning/subactions.
  It does not establish independent primitive navigation or evaluate our custom
  minimal-prompt/schema agent. One episode per task is not a reliability estimate.
  No benchmark-rule/prompt/source changes, full benchmark, adapter integration,
  commit, or publication. Original model and shared Ollama service unchanged;
  the additional 16K alias remains available on the isolated server.


## November 12, 2026 — Publish navigation and evaluation results

- User requested GitHub publication of the latest work. GitHub master was still
  at a03c8e0; the local navigation checkpoint 43755d9 was not published.
- Publication includes that checkpoint's navigation/perception implementation,
  diagnostics and reports, plus the varied-goal evaluation runner, both November
  12 evaluation reports, README updates, and this progress log.
- All 47 offline regression tests passed again; whitespace checks passed.
  Source syntax was checked with python3 after the plain python command was
  unavailable. No new model inference or simulator evaluation was performed.
  Generated raw results, screenshots, models, environments, and secrets remain
  excluded.
- Uses the connected GitHub app and an expected-head, non-forced branch update.
  The publication commit includes this entry; historical statements that earlier
  tasks were uncommitted/unpublished describe their state at that time.

## November 12, 2026 — Interactive screenshot replay

- User requested an interactive view of every task step. Built a separate static
  Sites viewer at `/data/5pourghe/sites/household-agent-replay` from preserved
  November 12 results; no new model inference or simulator actions were run.
- Includes both official sanity tasks, all 15 assisted-start custom trials, and
  four original-start custom trials: 21 episodes, 104 decisions, including both
  failed custom episodes and every rejected/failed decision. Original screenshot
  bytes are retained and deduplicated into 101 PNG assets, with source-relative
  paths and SHA-256 hashes in `dist/evidence-manifest.json`.
- Custom decisions have before/after views. Official screenshots are explicitly
  pre-action captures; the next model-input image is labeled separately. No final
  official post-action screenshot exists, and none was fabricated or substituted.
- Added task/outcome filters, search, playback/speed controls, keyboard stepping,
  a full decision timeline, before/after comparison, expanded original images,
  recorded model outputs/prompts, execution and goal feedback, and trace downloads.
- Validation: all screenshot hashes and paths, episode/decision counts, failure
  counts, capture limitations, DOM references, and JavaScript syntax checked.
  DOM interaction checks exercised all 104 decisions, filtering/search, screenshot
  modes, playback, and final-view controls. The first test-harness attempt needed
  a strict-eval export correction; the corrected harness passed. Firefox visual
  preview failed due to the host's Snap namespace/home restriction, so rendered
  browser QA remains unverified. Data and interaction checks passed independently.
- Publishing tooling initially lacked Node; downloaded checksum-verified Node
  22.16.0 under the workspace. Source helper pushed the viewer source and packaged
  the matching archive. Private Sites deployment completed successfully:
  https://household-agent-replay.closedplatypus2.chatgpt.site
- Site ID: `appgprj_6af5aa69776c81919a04b035d32e52c5`; source commit:
  `eaddc2510bb69c425683b42bfe5b40098acc6c86`. Viewer source and assets are separate
  from the research GitHub repository; this progress entry remains a local change.


## November 12, 2026 — Investigate replay access failure

- User reported being unable to open the published replay. Sites reports the
  deployment active, not disabled, and restricted to the connected owner account
  alipourgheysari@gmail.com. A direct unauthenticated URL request returned HTTP
  403 with Cloudflare error 1010; this does not establish the user sees the same
  failure. Requested the displayed error to distinguish sign-in, edge blocking,
  and client rendering problems. Access settings were not changed.
- Created `/data/5pourghe/sites/household-agent-replay-offline.zip` containing
  the complete static viewer and screenshots, without hosting configuration.
  Extract and open `household-agent-replay/index.html`; no sign-in or server
  is needed. ZIP integrity and expected entry point checked.
- User clarified the symptom is a blank page. Browser-user-agent requests reach
  the site's private sign-in boundary (HTTP 401); the earlier Cloudflare 1010
  response was specific to the diagnostic request's non-browser user agent.
  Authenticated checks using the temporary Sites Bearer header returned HTTP 200
  for HTML, JavaScript, data, and CSS. Published JavaScript/data/CSS exactly match
  the validated local files; HTML differs only by an injected Cloudflare script.
  Deployment and missing source assets are therefore not demonstrated causes.
  The user's blank-page cause remains unconfirmed; private sign-in/browser
  interaction is a possible cause, not a verified diagnosis. Provided the offline
  ZIP as an alternative that does not depend on hosted authentication.


## November 12, 2026 — Progress review and proposed priorities

- Reviewed repository status, latest progress entries, README, and both November
  12 evaluation reports to answer the user’s progress/next-steps question.
  Git master tracks origin/master at e7b5248; existing local progress additions
  cover replay publication/access investigation. Offline replay ZIP exists.
- Confirmed recorded outcomes: official Qwen sanity 2/2 after the context fix;
  custom assisted starts 14/15 and default starts 3/4. These are distinct
  protocols and do not establish general reliability. No new tests, inference,
  simulator actions, or publication were performed during this review.
- Proposed priorities, not implemented: goal-consistent pickup and inventory
  recovery, collision/camera-limit handling and off-screen target search; then
  repeated held-out scene/object evaluation. Keep official baseline and custom
  agent comparisons separate; full benchmark and adapter remain outstanding.
- Hosted replay blank-page cause remains unresolved. The varied-goal report’s
  historical 0/2 sanity statement predates the subsequent official Qwen 2/2
  report; use the latter for current official baseline status.


## November 12, 2026 — Verify Bowl claim against raw pickup evidence

- User questioned the Bowl claim after seeing a successful Mug pickup. Checked
  original trial summaries, decision 03 simulator command/result, and subsequent
  feedback for mug_pickup_far_target_left_01 in the 092905 batch: PICKUP Bowl
  executed successfully; metadata records Bowl isPickedUp true and the goal Mug
  remained unpicked. Other three Mug trials succeeded. This claim concerns one
  specific failed trial, not every Mug episode. No new evaluation or code change.


## November 12, 2026 — Clarify AsgardBench versus custom action support

- Inspected the installed benchmark Action enum, model parser allowlist, PUT
  execution checks, and empty-hand helper, plus our custom executor/navigation.
- Official model parser accepts CLEAN, CLOSE, EMPTY, DRINK, FIND, OPEN, PICKUP,
  PUT, SLICE, SPRAY, TOGGLE_OFF, TOGGLE_ON. PUT is already supported by
  AsgardBench; EMPTY refers to liquid. EMPTY_HAND is an internal action, not in
  that parser allowlist. No model-facing DROP is listed; DropHandObject appears
  only in a commented-out workaround in the inspected scenario source.
- Our custom executor exposes OPEN/CLOSE/PICKUP/TOGGLE_ON/TOGGLE_OFF and primitive
  navigation, without PUT or DROP. Earlier recovery limitation applies to this
  custom loop, not a lack of PUT in AsgardBench. No implementation or run changes.


## November 12, 2026 — Make AsgardBench the main runner; park custom experiments

- User explicitly selected the official AsgardBench runner as the main workflow
  and requested the custom runner be put away with a durable explanation.
- Moved the custom household_agents package, 14 Python scripts, and six test
  modules into experimental/custom_runner/. Preserved the former README as
  USAGE.md, updated its command locations and links, and added a README recording
  origin, limitations, the reason for parking it, and explicit resumption guidance.
  Original custom sources are byte-identical apart from the model module's
  external-parser dependency path, adjusted for relocation with ASGARDBENCH_DIR
  override support. Generated outputs in the parked directory are ignored.
- Replaced the main README with official benchmark setup and usage. Added
  scripts/run_benchmark.py as a thin launcher of the unchanged external
  AsgardBench.Model.model_tester, defaulting to the official sanity suite and
  tested Qwen 16K alias. It preserves supplied endpoint/key settings, otherwise
  uses isolated local Ollama, creates fresh output roots, records launch metadata
  without credentials, forwards benchmark options/exit status, and supports
  preview via --dry-run. There is no custom-loop fallback.
- Added AGENTS.md instructions to use the official runner and leave custom work
  parked until explicitly requested. Existing reports, root results, source
  snapshots, and the separate replay viewer were not moved or rewritten.
- Validation: 47/47 existing offline regression tests passed after relocation;
  official runner CLI help passed without simulation/inference. Launcher checks
  passed for official delegation, forwarded arguments, environment/output
  isolation, exit-code propagation, refusal to reuse output roots, and dry-run
  without execution or directory creation. Python syntax, local documentation
  links, server-script shell syntax, and git diff --check passed. Independent
  byte comparison confirmed preservation of relocated sources.
- No new model requests, simulator episodes, full benchmark, model/server changes,
  commit, or publication. Benchmark checkout remains clean. Existing local
  progress-log additions were preserved. The next evaluation should use the
  official launcher; historical custom scores remain separately labeled.


## November 25, 2026 — Recover project status from local records

- Reviewed project instructions, README, latest progress entries, official sanity
  report, and local Git status to recover the stopping point for the user.
- Latest implementation remains the November 12 switch to official AsgardBench
  with custom work parked; launcher and relocation are still uncommitted locally.
  Recorded official baseline remains 2/2 after the context fix; no full benchmark
  is recorded. Replay hosted blank-page cause remains unresolved.
- No new tests, inference, simulator runs, commit, or publication performed.


## November 25, 2026 — Commit and publish the official-runner switch

- User authorized committing and pushing the pending runner switch to GitHub.
  Publication includes the official launcher, parked custom sources/tests and
  usage guide, workflow instructions, README, and accumulated progress entries.
- Rechecked all 47 existing offline regression tests: passed. Official launcher
  dry-run and Python syntax checks passed; each removed custom source/test has
  a preserved relocated counterpart, byte-identical except model.py's documented
  external dependency path adjustment. Whitespace checks passed.
- No model inference, simulator episode, full benchmark, or replay-site change.
  Publishing through the connected GitHub app with a non-forced expected-head
  update; remote success and local synchronization are verified after publication.


## November 25, 2026 — Start full official Qwen evaluation

- User authorized the full official AsgardBench evaluation and ongoing progress logging.
- Preflight: isolated Ollama 0.40.15 responds on port 11435; tested Qwen 16K
  alias is installed; GPU initially idle; approximately 456 GiB storage available.
  Benchmark checkout initially clean; dataset contains 108 plan files.
- Launching one pass (--rep defaults to 1), official magt_benchmark suite,
  unchanged official configuration/actions/rules/limits and tested model alias.
  Temperature 0, completion cap 8192, image mode, previous color image, prompt v2,
  memory and full-plan responses retained. No custom-runner fallback or task reruns.
- Evidence bundle: results/full_qwen_20261125T085220Z/; includes source/task hashes,
  service metadata, original placement cache, supervisor/process metadata, console.log,
  and fresh run/ output. Supervisor preserves execution independently of chat.
- Evaluation is starting; no full-benchmark outcome yet. Earlier shell inspection
  included incorrect config-file paths; corrected to AsgardBench/Utils/config_utils.py.

- [2026-11-25 09:54 CET] Full benchmark confirmed running: official runner reports 108 eligible plans; AI2-THOR started and model actions are executing. Active Ollama metadata confirms context_length=16384 and GPU model allocation. A separate observer records each completed task and final process status; it never retries tasks or changes settings.

- [2026-11-25 09:55 CET] Early observation: first distribution task has repeated FIND/PUT actions while its goals remain unsatisfied; this is an intermediate trace, not a final task failure or full score. No completed-task result yet at this check. Run and automatic observer continue independently; active-model metadata saved to results/full_qwen_20261125T085220Z/server_ps_active.json.

- [2026-11-25 09:58 CET] User requested status: supervisor and observer alive approximately six minutes after launch; still on first task, 0/108 completed results. Trace reached action index 19; includes one invalid action response (object name None) and a rejected Tomato pickup because target was not visible. No final outcome yet; evaluation continues unchanged. Early remaining-time extrapolation is unstable and is not a reliable completion estimate.

- [2026-11-25 10:11 CET] Status review: full run still active after approximately 19 minutes, 0/108 completed results; first task reached action index 77. Trace shows model attempting PUT into dirty Bowl, PUT without a held object, and interactions with nonvisible targets; latest model memory claims slicing and Plate placement, but this is not independently confirmed success. Overall task remains incomplete. Observer healthy; no settings changed or task restarted.

- [2026-11-25 10:12 CET] Full benchmark 1/108 recorded: FAIL distribute__Tomato_Plate_Bowl(d)_FloorPlan3_V1; steps=85; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 10:21 CET] Full benchmark 2/108 recorded: FAIL putaway__Dishes_Cup(d)_FloorPlan2_V1-Cup Bowl Pot Mug; steps=18; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 10:36 CET] Full benchmark 3/108 recorded: FAIL settable__Mug(d)_FloorPlan20_V1; steps=46; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 10:43 CET] Full benchmark 4/108 recorded: PASS distribute__Tomato_Pot_FloorPlan1_V1; steps=12; failure reason=None. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 10:46 CET] Full benchmark 5/108 recorded: FAIL clean_mirror__FloorPlan406_V1; steps=19; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 10:56 CET] Full benchmark 6/108 recorded: FAIL cook__PotatoSliced_Pan(d)_FloorPlan7_V1; steps=28; failure reason=Max_Failures. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 11:01 CET] Full benchmark 7/108 recorded: FAIL settable__Mug(d)_FloorPlan19_V1; steps=15; failure reason=Max_Failures. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 11:20 CET] Full benchmark 8/108 recorded: FAIL cook__PotatoSliced_Plate(d)_FloorPlan26_V1; steps=45; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 11:32 CET] Full benchmark 9/108 recorded: FAIL distribute__Tomato_Bowl(d)_FloorPlan10_V1; steps=42; failure reason=Max_Failures. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 11:50 CET] Full benchmark 10/108 recorded: FAIL cook__Egg_Plate(d)_FloorPlan11_V1; steps=46; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 12:41 CET] Full benchmark 11/108 recorded: FAIL cook__Bread_Plate(d)_FloorPlan3_V1; steps=79; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 12:55 CET] Full benchmark 12/108 recorded: FAIL cook__PotatoSliced_Pan(d)_Plate(d)_FloorPlan20_V1; steps=16; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 13:04 CET] Full benchmark 13/108 recorded: FAIL distribute__Apple_Plate(d)_Pot_FloorPlan28_V1; steps=32; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 13:20 CET] Full benchmark 14/108 recorded: FAIL coffee__has_coffee_FloorPlan3_V1; steps=63; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 14:17 CET] Full benchmark 15/108 recorded: FAIL putaway__Dishes_Plate(d)_FloorPlan16_V1-Cup Pot Mug Plate; steps=16; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 14:29 CET] Full benchmark 16/108 recorded: FAIL cook__PotatoSliced_FloorPlan20_V1; steps=29; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 14:35 CET] Full benchmark 17/108 recorded: FAIL distribute__Lettuce_Plate(d)_Pan_Pot_FloorPlan20_V1; steps=29; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 14:44 CET] Full benchmark 18/108 recorded: FAIL distribute__Tomato_Plate_Pot_FloorPlan23_V1; steps=31; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 14:56 CET] Full benchmark 19/108 recorded: FAIL settable__Mug(d)_FloorPlan7_V1; steps=8; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 15:37 CET] Full benchmark 20/108 recorded: FAIL cook__Potato_Bowl(d)_FloorPlan11_V1; steps=77; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 15:47 CET] Full benchmark 21/108 recorded: FAIL putaway__Dishes_FloorPlan28_V1-Bowl Pot Mug Plate; steps=33; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 15:56 CET] Full benchmark 22/108 recorded: FAIL cook__Egg_FloorPlan26_V1; steps=25; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 16:01 CET] Full benchmark 23/108 recorded: FAIL cook__Potato_FloorPlan18_V1; steps=25; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 16:14 CET] Full benchmark 24/108 recorded: FAIL cook__PotatoSliced_FloorPlan11_V1; steps=37; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 16:23 CET] Full benchmark 25/108 recorded: FAIL distribute__Lettuce_Plate_Bowl_FloorPlan1_V1; steps=26; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 16:36 CET] Full benchmark 26/108 recorded: FAIL putaway__Food_FloorPlan14_V1-Apple Egg; steps=11; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 16:39 CET] Full benchmark 27/108 recorded: FAIL distribute__Apple_Plate_Pot_FloorPlan15_V1; steps=12; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 16:51 CET] Full benchmark 28/108 recorded: FAIL putaway__Dishes_Cup(d)_FloorPlan11_V1-Cup Mug Plate; steps=47; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 17:11 CET] Full benchmark 29/108 recorded: FAIL cook__Bread_FloorPlan26_V1; steps=27; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 17:17 CET] Full benchmark 30/108 recorded: PASS distribute__Tomato_Bowl_Pot_FloorPlan18_V1; steps=25; failure reason=None. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 17:29 CET] Full benchmark 31/108 recorded: FAIL distribute__Lettuce_Plate_Pan_FloorPlan20_V1; steps=11; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 17:56 CET] Full benchmark 32/108 recorded: FAIL settable__has_coffee_FloorPlan4_V1; steps=44; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 18:09 CET] Full benchmark 33/108 recorded: FAIL cook__Egg_Plate(d)_FloorPlan23_V1; steps=17; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 18:33 CET] Full benchmark 34/108 recorded: FAIL putaway__Dishes_Mug(d)_FloorPlan22_V1-Pot Mug; steps=77; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 18:37 CET] Full benchmark 35/108 recorded: PASS putaway__Silverware_FloorPlan6_V1-Spoon Fork Spatula; steps=16; failure reason=None. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 18:45 CET] Full benchmark 36/108 recorded: FAIL cook__Egg_FloorPlan13_V1; steps=9; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 19:04 CET] Full benchmark 37/108 recorded: FAIL settable__empty_FloorPlan11_V1; steps=41; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 19:08 CET] Full benchmark 38/108 recorded: FAIL clean_mirror__FloorPlan427_V1; steps=23; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 19:13 CET] Full benchmark 39/108 recorded: FAIL putaway__Dishes_FloorPlan28_V1-Pot Mug; steps=19; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 19:18 CET] Full benchmark 40/108 recorded: FAIL cook__Egg_Plate(d)_FloorPlan28_V1; steps=20; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 19:46 CET] Full benchmark 41/108 recorded: PASS putaway__Food_FloorPlan13_V1-Bread Tomato Potato; steps=27; failure reason=None. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 19:48 CET] Full benchmark 42/108 recorded: FAIL coffee__Mug(d)_FloorPlan7_V1; steps=11; failure reason=Max_Failures. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 20:08 CET] Full benchmark 43/108 recorded: FAIL cook__Egg_Pan(d)_Plate(d)_FloorPlan13_V1; steps=54; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 20:20 CET] Full benchmark 44/108 recorded: FAIL coffee__empty_FloorPlan13_V1; steps=49; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 20:44 CET] Full benchmark 45/108 recorded: FAIL putaway__Food_FloorPlan19_V1-Apple Bread; steps=12; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 20:58 CET] Full benchmark 46/108 recorded: FAIL putaway__Dishes_Bowl(d)_FloorPlan6_V1-Bowl Plate; steps=51; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 21:19 CET] Full benchmark 47/108 recorded: FAIL distribute__Apple_Plate(d)_Pot_FloorPlan11_V1; steps=36; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 21:30 CET] Status requested: evaluation and observer still alive after approximately 11h38m. Recorded 47/108 tasks, 4 passed, 43 failed; current task is the 48th (coffee__has_coffee_FloorPlan28_V1). Failure counts: {'Max_Steps': 12, 'Max_Repeats': 27, 'Max_Failures': 4}. Preliminary success rate 4/47 (8.5%), not a full-suite score. Recent trace includes empty-hand PUT and attempting to pick up a sponge while holding a mug. No restart or settings changes.


## November 25, 2026 — One-slide class presentation (21:34 CET)

- User requested one slide summarizing completed work with a general process visualization.
- Created editable PowerPoint, PDF, and PNG preview in presentations/class_update_2026-11-25/.
  Slide shows observe → Qwen decision → official AsgardBench execution → simulator
  goal verification, with a feedback loop; implemented launcher/local serving,
  evidence capture, and replay viewer; and clearly separates evaluation from training.
- Evidence snapshot: sanity 2/2 after context fix; interim full evaluation
  4/47 passed, 47/108 completed,
  repeated-action limits in 27/43 failures. Timestamp and exact snapshot JSON are
  preserved beside the slide. Full-suite results remain preliminary.
- Included approximately one-minute presenter notes with limitations and source paths.
- First generation attempt failed due to Python/dependency ABI mismatch; reran
  with the matching workspace Python interpreter. First rendered preview showed
  wrapped text overlaps; shortened text and regenerated. Final PNG visually checked,
  PDF confirmed one page with intact text, PPTX confirmed one slide and notes,
  and snapshot pass count independently matched raw results.
- Evaluation and observer left running without changes; no commit or publication.

- [2026-11-25 21:36 CET] Full benchmark 48/108 recorded: FAIL coffee__has_coffee_FloorPlan28_V1; steps=71; failure reason=Max_Failures. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 21:44 CET] Full benchmark 49/108 recorded: FAIL distribute__Lettuce_Plate_Pan_Pot_FloorPlan28_V1; steps=41; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.


## November 25, 2026 — Correct presentation to the pre-full-evaluation stage (22:05 CET)

- User clarified that the existing presentation should describe work before the
  latest full-evaluation task. Located its local source and revised the same
  one-slide PowerPoint, PDF, PNG preview, and presenter notes in
  presentations/class_update_2026-11-25/.
- Removed the full-run interim score, completed-task count, and failure analysis.
  Kept the implemented official workflow and the earlier November 12 sanity
  baseline (2/2 after the context fix); presented the full benchmark as next work.
  Added an explicit historical scope label and removed the build script's
  dependency on the live full-run summary so regeneration preserves that scope.
- Preserved the previous slide, builder, exports, and evaluation snapshot in
  presentations/class_update_2026-11-25/archive_with_full_evaluation/.
- Initial sandbox execution failed before reading files; authorized read/edit
  commands succeeded outside that broken sandbox. Default Python lacked pptx;
  generation succeeded with the existing workspace interpreter and local slide
  dependencies. No new dependency installation was required.
- Validation: rebuilt PPTX/PDF/PNG, verified one editable slide and revised notes,
  checked removal of interim metrics and presence of the earlier baseline and
  future full-evaluation step, inspected extracted PDF text and rendered PNG.
  Layout is legible without overlapping text. Whitespace check passed.
- No model requests, simulator actions, benchmark settings/process changes,
  commit, or publication. This is a presentation correction, not a rollback of
  project work or evaluation evidence.

- [2026-11-25 22:55 CET] Full benchmark 50/108 recorded: FAIL cook__Bread_Plate(d)_FloorPlan22_V1; steps=132; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 23:04 CET] Full benchmark 51/108 recorded: FAIL distribute__Apple_Plate_Bowl_FloorPlan18_V1; steps=22; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 23:10 CET] Full benchmark 52/108 recorded: FAIL putaway__Dishes_Bowl(d)_FloorPlan28_V1-Bowl Plate; steps=30; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 23:14 CET] Full benchmark 53/108 recorded: FAIL clean_mirror__FloorPlan408_V1; steps=16; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 23:15 CET] Full benchmark 54/108 recorded: PASS turn_on_tv__FloorPlan202_V1; steps=7; failure reason=None. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 23:29 CET] Full benchmark 55/108 recorded: FAIL cook__Egg_Pan(d)_Plate(d)_FloorPlan5_V1; steps=43; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 23:32 CET] Full benchmark 56/108 recorded: FAIL distribute__Lettuce_Pot(d)_FloorPlan4_V1; steps=17; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 23:35 CET] Full benchmark 57/108 recorded: FAIL putaway__Silverware_FloorPlan11_V1-Spoon Fork; steps=17; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-25 23:51 CET] Full benchmark 58/108 recorded: FAIL coffee__Mug(d)_FloorPlan14_V1; steps=26; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 00:11 CET] Full benchmark 59/108 recorded: FAIL cook__PotatoSliced_FloorPlan19_V1; steps=34; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 00:20 CET] Full benchmark 60/108 recorded: FAIL cook__Egg_Pan(d)_Plate(d)_FloorPlan28_V1; steps=37; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 00:21 CET] Full benchmark 61/108 recorded: FAIL coffee__empty_FloorPlan26_V1; steps=8; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 00:22 CET] Full benchmark 62/108 recorded: PASS turn_on_tv__FloorPlan212_V1; steps=5; failure reason=None. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 00:45 CET] Full benchmark 63/108 recorded: FAIL cook__PotatoSliced_Pan(d)_FloorPlan20_V1; steps=42; failure reason=Max_Failures. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 00:59 CET] Full benchmark 64/108 recorded: FAIL coffee__empty_FloorPlan19_V1; steps=65; failure reason=Max_Failures. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 01:07 CET] Full benchmark 65/108 recorded: FAIL settable__has_coffee_FloorPlan11_V1; steps=8; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 01:09 CET] Full benchmark 66/108 recorded: FAIL distribute__Tomato_Plate(d)_Bowl_Pot_FloorPlan22_V1; steps=10; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 01:13 CET] Full benchmark 67/108 recorded: FAIL distribute__Apple_Bowl_FloorPlan19_V1; steps=17; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 01:24 CET] Full benchmark 68/108 recorded: FAIL putaway__Dishes_Plate(d)_FloorPlan16_V1-Bowl Plate; steps=37; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 01:34 CET] Full benchmark 69/108 recorded: FAIL cook__Potato_Bowl(d)_FloorPlan21_V1; steps=34; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 01:45 CET] Full benchmark 70/108 recorded: FAIL distribute__Apple_Plate_FloorPlan25_V1; steps=21; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 01:51 CET] Full benchmark 71/108 recorded: FAIL cook__PotatoSliced_Pan(d)_FloorPlan16_V1; steps=24; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 01:59 CET] Full benchmark 72/108 recorded: FAIL coffee__Mug(d)_FloorPlan12_V1; steps=44; failure reason=Max_Failures. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 02:09 CET] Full benchmark 73/108 recorded: FAIL distribute__Tomato_Bowl(d)_FloorPlan26_V1; steps=30; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 02:14 CET] Full benchmark 74/108 recorded: FAIL putaway__Dishes_Cup(d)_FloorPlan23_V1-Cup Bowl Plate; steps=22; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 02:18 CET] Full benchmark 75/108 recorded: FAIL settable__has_coffee_FloorPlan7_V1; steps=15; failure reason=Max_Failures. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 02:39 CET] Full benchmark 76/108 recorded: FAIL cook__PotatoSliced_Plate(d)_FloorPlan23_V1; steps=47; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 02:44 CET] Full benchmark 77/108 recorded: PASS putaway__Dishes_FloorPlan1_V1-Cup Plate; steps=19; failure reason=None. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 02:46 CET] Full benchmark 78/108 recorded: FAIL distribute__Apple_Plate_Bowl_FloorPlan13_V1; steps=9; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 02:53 CET] Full benchmark 79/108 recorded: FAIL distribute__Lettuce_Pot_FloorPlan7_V1; steps=21; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 02:56 CET] Full benchmark 80/108 recorded: FAIL distribute__Apple_Bowl(d)_Pot_FloorPlan11_V1; steps=13; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 02:57 CET] Full benchmark 81/108 recorded: FAIL distribute__Apple_Plate_Pot_FloorPlan1_V1; steps=8; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 03:20 CET] Full benchmark 82/108 recorded: FAIL cook__PotatoSliced_Plate(d)_FloorPlan16_V1; steps=41; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 03:39 CET] Full benchmark 83/108 recorded: FAIL coffee__has_coffee_FloorPlan12_V1; steps=51; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 03:43 CET] Full benchmark 84/108 recorded: FAIL distribute__Lettuce_Plate(d)_Pan_FloorPlan25_V1; steps=19; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 03:49 CET] Full benchmark 85/108 recorded: FAIL distribute__Lettuce_Plate_Pot_FloorPlan21_V1; steps=27; failure reason=Max_Failures. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 03:57 CET] Full benchmark 86/108 recorded: FAIL cook__Egg_FloorPlan2_V1; steps=25; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 04:06 CET] Full benchmark 87/108 recorded: FAIL cook__PotatoSliced_Pan(d)_Plate(d)_FloorPlan28_V1; steps=33; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 04:25 CET] Full benchmark 88/108 recorded: FAIL cook__Bread_Plate(d)_FloorPlan25_V1; steps=73; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 04:34 CET] Full benchmark 89/108 recorded: FAIL distribute__Tomato_Plate(d)_Bowl_FloorPlan10_V1; steps=12; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 05:04 CET] Full benchmark 90/108 recorded: FAIL cook__Egg_Pan(d)_FloorPlan13_V1; steps=58; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 05:11 CET] Full benchmark 91/108 recorded: FAIL distribute__Lettuce_Plate(d)_Pot_FloorPlan2_V1; steps=31; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 05:25 CET] Full benchmark 92/108 recorded: FAIL cook__Egg_Pan(d)_FloorPlan5_V1; steps=15; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 05:58 CET] Full benchmark 93/108 recorded: FAIL settable__empty_FloorPlan15_V1; steps=73; failure reason=Max_Failures. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 06:32 CET] Full benchmark 94/108 recorded: FAIL settable__empty_FloorPlan4_V1; steps=62; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 06:46 CET] Full benchmark 95/108 recorded: FAIL putaway__Dishes_Plate(d)_FloorPlan28_V1-Cup Plate; steps=57; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 06:47 CET] Full benchmark 96/108 recorded: PASS distribute__Tomato_Plate_FloorPlan12_V1; steps=6; failure reason=None. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 07:06 CET] Full benchmark 97/108 recorded: FAIL putaway__Dishes_Mug(d)_FloorPlan18_V1-Cup Bowl Mug Plate; steps=87; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 07:11 CET] Full benchmark 98/108 recorded: FAIL cook__Potato_FloorPlan12_V1; steps=15; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 07:22 CET] Full benchmark 99/108 recorded: FAIL putaway__Silverware_FloorPlan4_V1-ButterKnife Fork Ladle Knife; steps=45; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 07:31 CET] Full benchmark 100/108 recorded: FAIL cook__Potato_FloorPlan5_V1; steps=21; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 07:42 CET] Full benchmark 101/108 recorded: FAIL cook__Bread_FloorPlan2_V1; steps=37; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 08:05 CET] Full benchmark 102/108 recorded: FAIL putaway__Dishes_Bowl(d)_FloorPlan3_V1-Cup Bowl Pot Mug; steps=68; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 08:34 CET] Full benchmark 103/108 recorded: FAIL cook__Egg_Pan(d)_FloorPlan10_V1; steps=97; failure reason=Max_Steps. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 08:35 CET] Full benchmark 104/108 recorded: PASS turn_on_tv__FloorPlan203_V1; steps=3; failure reason=None. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 08:47 CET] Full benchmark 105/108 recorded: FAIL cook__PotatoSliced_Pan(d)_Plate(d)_FloorPlan14_V1; steps=8; failure reason=Max_Repeats. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 08:53 CET] Full benchmark 106/108 recorded: PASS putaway__Dishes_Mug(d)_FloorPlan1_V1-Bowl Mug Plate; steps=27; failure reason=None. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 09:08 CET] Full benchmark 107/108 recorded: FAIL cook__Bread_FloorPlan20_V1; steps=24; failure reason=Max_Failures. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 09:25 CET] Full benchmark 108/108 recorded: FAIL cook__Potato_Bowl(d)_FloorPlan28_V1; steps=67; failure reason=Max_Failures. Raw task evidence remains in results/full_qwen_20261125T085220Z/run/.

- [2026-11-26 09:25 CET] Full benchmark process exited 0: 108/108 task results recorded, 10 passed and 98 failed. Complete=True. Failure reasons={'Max_Steps': 28, 'Max_Repeats': 57, 'Max_Failures': 13}. Source/task hash changes=[]; placement cache changed=True (before/after copies preserved; not automatically restored). Final summary: results/full_qwen_20261125T085220Z/summary.json. Console and raw evidence retained; no automatic rerun, source fix, commit, or publication. Any unrecorded tasks remain unevaluated.


## November 26, 2026 — Verify completed full evaluation (10:29 CET)

- User requested completion status. Independently read official raw results and
  confirmed 108 unique results exactly match the 108 source task names.
- Final result: 10/108 passed (9.26%), 98 failed; 57 Max_Repeats,
  28 Max_Steps, 13 Max_Failures. Process exited 0 at 09:25 CET November 26,
  elapsed approximately 23h33m. These are episode outcomes from one full pass.
- Observer completed; source/task hash check found no changes. Benchmark-generated
  placement_cache.json and defective_containers.json remain modified; not restored
  in this status review. Raw evidence and final summary remain preserved.
- Class slide remains the timestamped November 25 interim snapshot (4/47);
  it has not been updated to final results. No rerun, source change, or publication.


## November 26, 2026 — Update class slide with final results (10:52 CET)

- User requested the slide reflect the completed evaluation. Preserved its
  existing pre-evaluation version in presentations/class_update_2026-11-25/
  archive_before_final_results/ before updating the generator and outputs.
- Updated editable PowerPoint, PDF, and PNG with 10/108 passed, 98 failed,
  9.26% success, 23h33m evaluation duration, and final stopping categories
  (57 repetition, 28 step, 13 consecutive-failure limits). Retained process
  diagram, implementation contributions, separate sanity baseline, and explicit
  pretrained-model/no-training statement. Updated notes and final snapshot JSON.
- Verified one-slide PPTX, presenter notes, final numbers against raw results,
  one-page PDF and text extraction. Final PNG visually checked without overlap.
  No evaluation rerun, commit, or publication.


## November 26, 2026 — Browse full-run screenshots (11:18 CET)

- User asked to see screenshots of the evaluation runs. Confirmed 108 episode
  folders, 3,595 recorded decisions, and 10,999 PNG files (approximately 8.8 GiB,
  including repeated working images). Earlier replay viewer covers older runs.
- Built an offline static screenshot report at
  results/full_qwen_20261125T085220Z/screenshot_report/index.html, with separate
  pass/fail task listings and all recorded decisions, input screenshots, action
  status, execution logs, raw model responses, and prompt excerpts. Links use
  unchanged local originals; no screenshot duplication or new inference.
- Validated 108 episode pages, all 3,595 model-input image paths, and all report
  links. Input images explicitly labeled pre-action; final success comes from
  evaluator, not a fabricated final screenshot. Browser rendering unverified.
  Generator and validation JSON preserved beside report; no deployment/publication.


## November 26, 2026 — Investigate low full-benchmark success (11:34 CET)

- User requested advice on the low success rate. Read project guidance, prior
  progress, full-run summary/config, all 108 raw result records and plan traces,
  and official runner prompt/feedback/parsing code. No inference or rerun.
- Verified 10/108 (9.26%) overall. Task-family passes: turn_on_tv 3/3,
  putaway 4/21, distribute 3/27, cook 0/36, coffee 0/9, settable 0/9,
  clean_mirror 0/3. Stopping categories remain 57 Max_Repeats, 28 Max_Steps,
  13 Max_Failures; these are termination conditions, not causal labels.
- Across 3,595 recorded decisions, 551 were invalid_response (15.33%):
  460 lacked a parser-recognized Action line, 51 had invalid-object errors,
  and 40 had other parser errors. 85 episodes had invalid_response errors.
  Error-message counts include 325 incompatible placements, 247 invisible-object
  pickups, 219 no-object-held errors, and 87 pickups with occupied hands.
  Counts describe recorded errors and can overlap across episodes.
- Concrete failure: distribute__Apple_Plate_Pot_FloorPlan1_V1 repeats unsupported
  OPEN Door for all eight decisions. Coffee__empty_FloorPlan19_V1 completes
  drink/store/clean subgoals but leaves CoffeeMachine toggled on; late responses
  declare completion without a valid action. Completion-related wording occurs
  in 31 missing-action responses across nine episodes (heuristic text count).
- Run uses feedback_type=simple, full_steps=true, include_common_sense=false,
  use_memory=true, 16K model context, 8,192 max completion tokens. Official
  history_to_prompt omits error reasons for simple feedback; detailed feedback
  includes them. Plan memory/history fields are empty, but source maintains and
  supplies separate live memory/history variables; empty fields do NOT establish
  missing model memory. Some long repetitive responses warrant token-budget
  instrumentation; truncation is not established from saved traces.
- Recommendations only: preserve official baseline; choose a small stratified
  development subset plus separate held-out tasks; first ablate existing detailed
  feedback, then shorter-response/full_steps settings and common-sense rules
  separately; validate exact legal actions and end-state obligations; instrument
  prompt tokens/finish reasons before changing context; compare another model on
  identical tasks/settings if needed. Do not relax goal checks or simply raise
  repetition limits. Any custom prompt/controller is a separately labeled variant.
- Initial exploratory scripts needed nullable step_errors handling; corrected.
  Reading sample_prompt as a file failed because it is a directory; located
  sample_prompt/sample_prompt.txt. Shell sandbox failed to initialize; read-only
  analysis used approved escalated commands. Existing unrelated changes preserved.
- Evidence: results/full_qwen_20261125T085220Z/summary.json and run/Test/
  magt_benchmark/*/test_results.json, config.json, Plans/*/plan.json;
  external AsgardBench/Model/model_tester.py and prompt_templates.py. No benchmark
  source/config/cache changes, model requests, training, commit, or publication.

## November 26, 2026 — Two downloadable screenshot sequences (12:23 CET)

- User requested just two image sequences from the latest run, one failure and
  one success. Created two numbered PNG contact sheets containing all recorded
  decisions for selected official full-run episodes: failure
  distribute__Apple_Plate_Pot_FloorPlan1_V1 (8 rejected OPEN Door decisions,
  Max_Repeats), success distribute__Tomato_Plate_FloorPlan12_V1 (6 successful
  actions; evaluator PASS). Each sheet reads left to right then down.
- Images are saved model inputs BEFORE each action, explicitly labeled;
  evaluator outcome is separate from visual evidence of the final action.
  Source screenshots preserved. No inference, rerun, or benchmark changes.
- Verified outcomes against test_results.json and plan.json, all 14 source
  paths/hashes, PNG integrity, and visually inspected both sheet previews.
  Initial candidate success lookup incorrectly assumed a failed-plan underscore
  prefix; resolved by looking up the saved plan name. Sandbox initialization
  failed; authorized local commands ran outside that broken sandbox.
- Artifacts: results/full_qwen_20261125T085220Z/image_sequences/
  failure_sequence.png (2.6 MB), success_sequence.png (2.6 MB), sources.json,
  build_sequences.py, and previews. Existing unrelated changes preserved;
  no commit or publication.


## November 26, 2026 — Standalone two-sequence download

- User requested a separate smaller folder with one success and one failure from the latest 108-task run. Created `results/full_qwen_two_sequences/` and `results/full_qwen_two_sequences.zip`.
- Included complete recorded success distribute__Tomato_Plate_FloorPlan12_V1 (6 decisions) and failure distribute__Apple_Plate_Pot_FloorPlan1_V1 (8 decisions, Max_Repeats), matching the earlier contact sheets. Included an offline HTML screenshot report, original input PNGs, unchanged plans/sample prompts, selected evaluator records, and both contact sheets. Omitted repeated temporary working images.
- Verified selected evaluator outcomes, SHA-256 equality for copied evidence, all local HTML links, 14 decision images, and ZIP integrity. This is an extraction of existing evidence, not a benchmark rerun. Original full-run data preserved. Browser rendering was not rechecked. Sandbox initialization failed; commands used approved escalation. No commit or publication.


## December 3, 2026 — Review next steps after low full-run success

- User requested recommendations grounded in prior results and progress.md.
  Read project instructions, latest progress entries, full-run summary, launcher,
  and official prompt/configuration wiring. No prior-chat search capability was
  available among connected tools; the saved project log supplied the context.
- Reconfirmed summary totals: 10/108 passed (9.26%), 98 failed; 57 Max_Repeats,
  28 Max_Steps, 13 Max_Failures. Detailed error counts and examples below are
  drawn from the November 26 investigation, not newly recomputed trace statistics.
- Proposed first experiment: select a fixed development subset spanning task
  families, preserve separate held-out tasks and identical initial setup/cache
  conditions, and compare simple versus detailed feedback with the same model
  and all other settings fixed using the official runner. Detailed feedback is
  supported by existing official configuration. Its benefit is unverified.
- Proposed follow-ups: test full_steps=false separately, then common-sense
  rules; compare task success, invalid-response frequency, repeated failed
  actions and decision counts. Instrument token usage/finish reasons before
  attributing failures to context truncation. Validate promising settings on
  held-out tasks before another full evaluation. No prediction of improvement.
- Sandbox initialization again failed (bwrap loopback operation not permitted);
  approved escalated local commands allowed review. Only this dated log entry
  was added; no benchmark/source/config/cache changes, inference, training,
  rerun, commit, or publication.


## December 3, 2026 — Prepare fixed development baseline

- User authorized the first planned step: a fixed task subset evaluated with
  the original settings, and explicitly requested ongoing progress reporting.
- Read project/external AGENTS.md, latest progress, original run configuration,
  official task-loading/configuration/cache code, and server metadata. Verified
  all original full-run manifest source/task hashes still match. Model server
  0.40.15 and original Qwen alias are available; no evaluation was active.
- Fixed selection: two tasks per family (14 total), ordered within each family
  by SHA-256 of `feedback-ablation-v1:` plus task name. Prior outcomes were not
  used for selection. Remaining 94 tasks are reserved from development tuning;
  they were previously evaluated, so are not an untouched test set. Equal family
  weighting makes this a diagnostic subset, not an estimate of full-suite success.
- Preparing unchanged official-runner invocations with original full-run flags,
  task JSON/seeds/initial poses preserved, and an isolated source/cache copy per
  task. Freeze current cache bytes for later paired arms; historical full-run
  cache state differed. Fresh per-task copies prevent cache learning across tasks
  or contaminating the external benchmark. No detailed-feedback arm authorized
  or started in this step. Preparation ongoing as of 08:55 CET.

- [2026-12-03T08:57:04.980616+01:00] Development baseline: prepared 14 fixed tasks (two per family); 94 reserved. Frozen task/source/cache hashes and original config: results/development_baseline_20261203T075704Z/manifest.json. No inference yet.

- [2026-12-03T08:58:02.262609+01:00] Development baseline: started baseline, original simple feedback/full_steps=true and all original flags; results/development_baseline_20261203T075704Z/summary.json.

- [2026-12-03T08:58:02.266970+01:00] Development baseline: task 1/14 started: clean_mirror__FloorPlan406_V1.

- [2026-12-03T08:59:31.557728+01:00] Baseline validation: 14/94 split is disjoint; all 108 source plan hashes and frozen file hashes verified; Python syntax and official CLI flags checked; copied package import path verified; actual saved official config exactly matches original full-run config. Live Ollama reports the original model digest, GPU allocation and context_length=16384; AI2-THOR and model-selected actions are executing. Metric invalid_response labels cross-checked against prior raw records. Protocol report: reports/development_baseline_2026-12-03.md (all local links checked). git diff --check passed. Supervisor continues recording progress; this is not yet a completed baseline.

- [2026-12-03T09:03:32.299500+01:00] Development baseline: 1/14 recorded: FAIL clean_mirror__FloorPlan406_V1; steps=21; reason=Max_Steps; invalid responses=1/21.

- [2026-12-03T09:03:32.304341+01:00] Development baseline: task 2/14 started: clean_mirror__FloorPlan408_V1.

- [2026-12-03T09:06:42.330108+01:00] Development baseline: 2/14 recorded: FAIL clean_mirror__FloorPlan408_V1; steps=16; reason=Max_Failures; invalid responses=0/16.

- [2026-12-03T09:06:42.334152+01:00] Development baseline: task 3/14 started: coffee__Mug(d)_FloorPlan7_V1.

- [2026-12-03T09:16:22.376486+01:00] Development baseline: 3/14 recorded: FAIL coffee__Mug(d)_FloorPlan7_V1; steps=40; reason=Max_Failures; invalid responses=19/40.

- [2026-12-03T09:16:22.381814+01:00] Development baseline: task 4/14 started: coffee__has_coffee_FloorPlan3_V1.


## December 3, 2026 — Check active baseline with user

- At 2026-12-03T09:17:14+01:00, read current summary and checked recorded process IDs. Supervisor PID 2513873 is active; summary records 3/14 completed, all failed, and task 4 coffee__has_coffee_FloorPlan3_V1 started. The previous task child PID has exited as expected after task completion; current child PID was read from the summary but not independently checked.
- Recommended completing this baseline before comparing detailed feedback on the same frozen tasks/cache/settings. No new evaluation, configuration change, or detailed-feedback arm started. Existing supervisor continues independently.
- Normal shell sandbox initialization remains broken; approved escalated read-only commands used for status checks.

- [2026-12-03T09:28:42.478666+01:00] Development baseline: 4/14 recorded: FAIL coffee__has_coffee_FloorPlan3_V1; steps=53; reason=Max_Repeats; invalid responses=2/53.

- [2026-12-03T09:28:42.483031+01:00] Development baseline: task 5/14 started: cook__Egg_FloorPlan13_V1.

- [2026-12-03T09:38:42.528588+01:00] Development baseline: 5/14 recorded: FAIL cook__Egg_FloorPlan13_V1; steps=22; reason=Max_Steps; invalid responses=6/22.

- [2026-12-03T09:38:42.532947+01:00] Development baseline: task 6/14 started: cook__Bread_FloorPlan20_V1.

- [2026-12-03T09:52:02.586061+01:00] Development baseline: 6/14 recorded: FAIL cook__Bread_FloorPlan20_V1; steps=14; reason=Max_Failures; invalid responses=8/14.

- [2026-12-03T09:52:02.590239+01:00] Development baseline: task 7/14 started: distribute__Tomato_Plate_Pot_FloorPlan23_V1.

- [2026-12-03T09:55:12.614006+01:00] Development baseline: 7/14 recorded: FAIL distribute__Tomato_Plate_Pot_FloorPlan23_V1; steps=13; reason=Max_Failures; invalid responses=1/13.

- [2026-12-03T09:55:12.620839+01:00] Development baseline: task 8/14 started: distribute__Apple_Bowl(d)_Pot_FloorPlan11_V1.

- [2026-12-03T10:03:42.665336+01:00] Development baseline: 8/14 recorded: FAIL distribute__Apple_Bowl(d)_Pot_FloorPlan11_V1; steps=32; reason=Max_Repeats; invalid responses=3/32.

- [2026-12-03T10:03:42.669765+01:00] Development baseline: task 9/14 started: putaway__Dishes_Mug(d)_FloorPlan1_V1-Bowl Mug Plate.

- [2026-12-03T10:16:12.736013+01:00] Development baseline: 9/14 recorded: PASS putaway__Dishes_Mug(d)_FloorPlan1_V1-Bowl Mug Plate; steps=39; reason=None; invalid responses=4/39.

- [2026-12-03T10:16:12.741532+01:00] Development baseline: task 10/14 started: putaway__Dishes_Mug(d)_FloorPlan18_V1-Cup Bowl Mug Plate.

- [2026-12-03T10:39:22.857847+01:00] Development baseline: 10/14 recorded: FAIL putaway__Dishes_Mug(d)_FloorPlan18_V1-Cup Bowl Mug Plate; steps=36; reason=Max_Repeats; invalid responses=12/36.

- [2026-12-03T10:39:22.862343+01:00] Development baseline: task 11/14 started: settable__Mug(d)_FloorPlan20_V1.

- [2026-12-03T11:04:02.959741+01:00] Development baseline: 11/14 recorded: FAIL settable__Mug(d)_FloorPlan20_V1; steps=36; reason=Max_Repeats; invalid responses=15/36.

- [2026-12-03T11:04:02.964174+01:00] Development baseline: task 12/14 started: settable__empty_FloorPlan15_V1.

- [2026-12-03T11:09:12.996523+01:00] Development baseline: 12/14 recorded: FAIL settable__empty_FloorPlan15_V1; steps=18; reason=Max_Failures; invalid responses=2/18.

- [2026-12-03T11:09:13.009241+01:00] Development baseline: task 13/14 started: turn_on_tv__FloorPlan203_V1.

- [2026-12-03T11:10:53.065511+01:00] Development baseline: 13/14 recorded: PASS turn_on_tv__FloorPlan203_V1; steps=5; reason=None; invalid responses=0/5.

- [2026-12-03T11:10:53.070047+01:00] Development baseline: task 14/14 started: turn_on_tv__FloorPlan202_V1.

- [2026-12-03T11:12:03.088678+01:00] Development baseline: 14/14 recorded: PASS turn_on_tv__FloorPlan202_V1; steps=5; reason=None; invalid responses=0/5.

- [2026-12-03T11:12:03.108673+01:00] Development baseline: final state=complete; 14/14 tasks, 3 passed; external file hash changes=[]. Results: results/development_baseline_20261203T075704Z/summary.json. No detailed-feedback experiment, training, commit, or publication.


## December 3, 2026 — Verify final development baseline status

- At 2026-12-03T12:20:19+01:00, user requested running-work and new-result status. Read progress.md, project guidance, and results/development_baseline_20261203T075704Z/summary.json. Confirmed complete=true: 14/14 tasks, 3 passed (21.43%), 11 failed; 350 recorded decisions and 73 invalid responses (20.86%). Stops: 5 Max_Failures, 4 Max_Repeats, 2 Max_Steps. Successful episodes: one putaway task in FloorPlan1 and both TV tasks.
- Finished at 11:12:03 CET after approximately 2h14m. Live process check found neither recorded supervisor PID 2513873 nor child PID 2518778, and no benchmark/AI2-THOR process; two Ollama server processes remain running. No detailed-feedback comparison has been started according to the saved log.
- This fixed, equally weighted development subset is not directly comparable to the prior full-suite 10/108 result. Summary external_hash_changes is empty. Normal sandbox initialization failed; approved escalated commands enabled local review. Only this status entry was added; no inference, evaluation launch, configuration change, commit, or publication.

- [2026-12-03T12:35:35.108816+01:00] Detailed-feedback comparison: prepared paired arm from results/development_baseline_20261203T075704Z; only config difference: feedback_type simple -> detailed. All frozen source/cache hashes, 108 external task hashes, 14 baseline dataset hashes, server version, and model digest verified. Artifacts: results/development_detailed_20261203T113535Z. No inference yet.


## December 3, 2026 — Start paired detailed-feedback experiment

- At 2026-12-03T12:36:10+01:00, user authorized the detailed-feedback comparison and requested that work be recorded here. Re-read project/external guidance, recent progress, baseline supervision/protocol, frozen manifest, and official feedback wiring. Detailed feedback includes simulator/benchmark error reasons in the model history; it is not generated by a second model.
- Added scripts/run_detailed_feedback.py and generalized baseline supervisor progress labels without changing the official action loop. Prepared results/development_detailed_20261203T113535Z/ from the completed baseline. Only official configuration difference is feedback_type=simple -> detailed; same 14 tasks/order, seeds/poses, model digest, server version, full_steps, memory, prompts, token/action limits, and starting per-task caches. Frozen source/cache files, external source/all 108 task hashes, and all 14 baseline dataset hashes verified. Baseline artifacts preserved.
- Supervisor will log every start/outcome and final state, stop on infrastructure/integrity/configuration failures without automatic episode reruns, and generate comparison.json/comparison.md with paired success transitions, decisions, invalid responses, and adjacent identical failed action/object pairs on exit. Protocol: reports/detailed_feedback_2026-12-03.md.
- Both supervision scripts passed syntax checks and git diff --check passed. Existing unrelated changes preserved. Shell sandbox remains unavailable, so approved escalated local commands are used. No training, commit, or publication; no improvement claim before results.

- [2026-12-03T12:36:10.217864+01:00] Detailed-feedback comparison: started official evaluation, feedback_type=detailed, full_steps=True; results/development_detailed_20261203T113535Z/summary.json.

- [2026-12-03T12:36:10.222317+01:00] Detailed-feedback comparison: task 1/14 started: clean_mirror__FloorPlan406_V1.

- [2026-12-03T12:37:11.188492+01:00] Detailed-feedback comparison: Live supervisor PID 2521192 and first official child PID 2521193 verified active. Actual saved official config exactly matches detailed manifest; loaded model digest matches baseline and context_length=16384. Frozen official history formatter checked directly: simple supplies Failure; detailed supplies Failure plus the actual error reason with instance suffixes removed. Initial isolated formatter check lacked a Literal annotation import; corrected validation namespace and checks passed, with no evaluation changes. Model-selected actions are executing; no completed task outcome yet. Validation: results/development_detailed_20261203T113535Z/validation.json and server_ps_validation.json.

- [2026-12-03T12:40:00.254313+01:00] Detailed-feedback comparison: 1/14 recorded: PASS clean_mirror__FloorPlan406_V1; steps=20; reason=None; invalid responses=0/20.

- [2026-12-03T12:40:00.258623+01:00] Detailed-feedback comparison: task 2/14 started: clean_mirror__FloorPlan408_V1.

- [2026-12-03T12:47:10.299723+01:00] Detailed-feedback comparison: 2/14 recorded: FAIL clean_mirror__FloorPlan408_V1; steps=16; reason=Max_Steps; invalid responses=3/16.

- [2026-12-03T12:47:10.304031+01:00] Detailed-feedback comparison: task 3/14 started: coffee__Mug(d)_FloorPlan7_V1.

- [2026-12-03T12:50:21+01:00] Detailed-feedback status review: live supervisor PID 2521192 and current official runner verified active; 2/14 completed, 1 passed and 1 failed; current task 3/14 coffee__Mug(d)_FloorPlan7_V1. FloorPlan406 mirror changed from baseline FAIL to detailed PASS (20 decisions, zero invalid responses); FloorPlan408 mirror remains FAIL (Max_Steps; 16 decisions, 3 invalid responses). Across these two completed pairs, simple had 1/37 invalid responses and 8 adjacent identical failed-action pairs; detailed has 3/36 invalid responses and zero adjacent identical failed-action pairs. Early paired observations do not establish an overall benefit. No changes or restarts; experiment continues. Source: results/development_detailed_20261203T113535Z/summary.json.

- [2026-12-03T13:03:30.400020+01:00] Detailed-feedback comparison: 3/14 recorded: FAIL coffee__Mug(d)_FloorPlan7_V1; steps=58; reason=Max_Steps; invalid responses=3/58.

- [2026-12-03T13:03:30.405329+01:00] Detailed-feedback comparison: task 4/14 started: coffee__has_coffee_FloorPlan3_V1.

- [2026-12-03T13:15:50.468228+01:00] Detailed-feedback comparison: 4/14 recorded: PASS coffee__has_coffee_FloorPlan3_V1; steps=53; reason=None; invalid responses=1/53.

- [2026-12-03T13:15:50.472368+01:00] Detailed-feedback comparison: task 5/14 started: cook__Egg_FloorPlan13_V1.

- [2026-12-03T13:26:00.525559+01:00] Detailed-feedback comparison: 5/14 recorded: FAIL cook__Egg_FloorPlan13_V1; steps=29; reason=Max_Steps; invalid responses=4/29.

- [2026-12-03T13:26:00.529591+01:00] Detailed-feedback comparison: task 6/14 started: cook__Bread_FloorPlan20_V1.

- [2026-12-03T13:29:20.548469+01:00] Detailed-feedback comparison: 6/14 recorded: FAIL cook__Bread_FloorPlan20_V1; steps=11; reason=Max_Failures; invalid responses=1/11.

- [2026-12-03T13:29:20.552545+01:00] Detailed-feedback comparison: task 7/14 started: distribute__Tomato_Plate_Pot_FloorPlan23_V1.

- [2026-12-03T13:31:30.568832+01:00] Detailed-feedback comparison: 7/14 recorded: FAIL distribute__Tomato_Plate_Pot_FloorPlan23_V1; steps=13; reason=Max_Repeats; invalid responses=0/13.

- [2026-12-03T13:31:30.572951+01:00] Detailed-feedback comparison: task 8/14 started: distribute__Apple_Bowl(d)_Pot_FloorPlan11_V1.

- [2026-12-03T13:45:30.646137+01:00] Detailed-feedback comparison: 8/14 recorded: FAIL distribute__Apple_Bowl(d)_Pot_FloorPlan11_V1; steps=53; reason=Max_Steps; invalid responses=4/53.

- [2026-12-03T13:45:30.651350+01:00] Detailed-feedback comparison: task 9/14 started: putaway__Dishes_Mug(d)_FloorPlan1_V1-Bowl Mug Plate.

- [2026-12-03T13:50:40.692635+01:00] Detailed-feedback comparison: 9/14 recorded: FAIL putaway__Dishes_Mug(d)_FloorPlan1_V1-Bowl Mug Plate; steps=27; reason=Max_Repeats; invalid responses=9/27.

- [2026-12-03T13:50:40.697010+01:00] Detailed-feedback comparison: task 10/14 started: putaway__Dishes_Mug(d)_FloorPlan18_V1-Cup Bowl Mug Plate.

- [2026-12-03T14:00:40.756992+01:00] Detailed-feedback comparison: 10/14 recorded: FAIL putaway__Dishes_Mug(d)_FloorPlan18_V1-Cup Bowl Mug Plate; steps=55; reason=Max_Repeats; invalid responses=0/55.

- [2026-12-03T14:00:40.766453+01:00] Detailed-feedback comparison: task 11/14 started: settable__Mug(d)_FloorPlan20_V1.

- [2026-12-03T14:23:00.916340+01:00] Detailed-feedback comparison: 11/14 recorded: FAIL settable__Mug(d)_FloorPlan20_V1; steps=54; reason=Max_Repeats; invalid responses=9/54.

- [2026-12-03T14:23:00.921363+01:00] Detailed-feedback comparison: task 12/14 started: settable__empty_FloorPlan15_V1.

- [2026-12-03T14:47:11.037200+01:00] Detailed-feedback comparison: 12/14 recorded: FAIL settable__empty_FloorPlan15_V1; steps=33; reason=Max_Repeats; invalid responses=13/33.

- [2026-12-03T14:47:11.042366+01:00] Detailed-feedback comparison: task 13/14 started: turn_on_tv__FloorPlan203_V1.

- [2026-12-03T14:48:31.064172+01:00] Detailed-feedback comparison: 13/14 recorded: PASS turn_on_tv__FloorPlan203_V1; steps=3; reason=None; invalid responses=0/3.

- [2026-12-03T14:48:31.068302+01:00] Detailed-feedback comparison: task 14/14 started: turn_on_tv__FloorPlan202_V1.

- [2026-12-03T14:49:41.083282+01:00] Detailed-feedback comparison: 14/14 recorded: PASS turn_on_tv__FloorPlan202_V1; steps=6; reason=None; invalid responses=0/6.

- [2026-12-03T14:49:41.090511+01:00] Detailed-feedback comparison: final state=complete; 14/14 tasks, 4 passed; external file hash changes=[]. Results: results/development_detailed_20261203T113535Z/summary.json. No training, commit, or publication.

- [2026-12-03T14:49:41.091777+01:00] Detailed-feedback comparison: paired comparison saved: results/development_detailed_20261203T113535Z/comparison.json; 14/14 paired outcomes; transitions={'fail_to_pass': 2, 'fail_to_fail': 9, 'pass_to_fail': 1, 'pass_to_pass': 2}. Inspect changed episodes before attributing a cause.


## December 3, 2026 — All-task feedback investigation workspace

- At 2026-12-03T16:27:16+01:00, user requested a downloadable HTML/screenshot workspace for all paired tasks, explicitly including prompts and model reasoning/output. Added scripts/build_feedback_workspace.py to extract existing evidence into results/feedback_investigation_workspace/ and results/feedback_investigation_workspace.zip. No benchmark rerun, inference, training, source/configuration/cache changes to existing runs, commit, or publication.
- Includes 14 paired task pages, 28 complete episode timelines, all 781 decisions and original model-input screenshots, full recorded model responses including emitted reasoning, exact execution/parser logs, observations, memory/history/pose fields, evaluator goals, configs, and raw plans/results. Provides task/outcome filters, independent decision selectors, and downloadable per-task notes. Screenshots are before-action inputs; final outcomes come from the evaluator. No causal/root-cause findings asserted.
- Prompt coverage verified against frozen model_tester.py: complete prompt text is saved only at decision 5. Included all 27 saved complete sample prompts with exact previous/current image assets, every saved partial_prompt, frozen prompt templates and history/request assembly source. The extractor may save only image references because its expected scene-state section marker is absent. Full API requests/full per-decision prompts were not saved and are not invented. Coverage is explained in prompts.html and each timeline.
- Corrected earlier chat arithmetic: consecutive identical failed-action/object pairs are 88 simple versus 44 detailed (saved comparison.json), not 98 versus 44. Baseline/result artifacts remain unchanged.
- Validation: 781 embedded model responses and prompt excerpts match raw records exactly; 28 episode decision counts, copied evidence SHA-256, 373 unique original PNG hashes, all local file/fragment links, and ZIP CRC integrity verified. Approximately 306.2 MiB archive. Headless Firefox rendering could not start because the installed snap rejects home directories outside /home; browser interaction/rendering remains unverified. Normal sandbox initialization still fails; approved escalated local commands used.


## December 8, 2026 — Progress status review

- At 2026-12-08T22:25:31+01:00, user requested overall progress. Read project instructions, progress history, README, and saved paired comparison. Latest prior recorded work is December 3: official full suite 10/108 passed; fixed development simple-feedback baseline 3/14 versus detailed 4/14, with two fail-to-pass and one pass-to-fail transitions. Repeated identical failed-action/object pairs were 88 versus 44. These development results do not establish reliability or a full-suite improvement.
- Confirmed the recorded investigation workspace covers 14 paired tasks, 28 episodes, and 781 decisions. Next proposed work remains reviewing changed episodes and recurring failures before another intervention. No live process check, new evaluation, inference, training, source/configuration change, commit, or publication. Other chats were not directly retrieved; this review uses the persistent local record. Normal shell sandbox initialization failed; approved escalated local reads and this log append were used.


## December 8, 2026 — Smaller feedback workspace downloads

- At 2026-12-08T22:36:02+01:00, user reported VPN disconnections when downloading the approximately 306 MiB workspace. Transfer size is a possible cause, not verified. Added scripts/package_feedback_downloads.py and generated results/feedback_small_downloads/. Original workspace, original ZIP, benchmark evidence and PNG bytes preserved.
- feedback_text.zip is 2,027,433 bytes and retains all 14 task comparisons, 28 timelines, all saved text prompts/model responses/logs, raw text evidence and prompt sources. HTML adds an optional-screenshot notice and missing-image labels. index.html lists optional screenshot packs for all tasks, prioritizing changed tasks 01/04/09. Every screenshot ZIP is under 4,000,000 bytes and independently extracts into the same feedback_review/ directory; no concatenation required. Mirror task 01 uses four image packs.
- Validation: Python syntax, all HTML file destinations (core or optional original images), all ZIP CRCs and every packaged original PNG byte verified. Browser rendering and VPN download behavior remain unverified. No inference, benchmark run, training, commit or publication. Normal sandbox remains unavailable; approved escalated local commands used.

- [2026-12-10T12:53:22.977886+01:00] Verified-state intervention: prepared 1 task(s), original IDs [1]; results/state_feedback_20261210T115322_948616Z/manifest.json. No inference yet.


## December 10, 2026 — Verify sequence 1 and implement verified-state intervention

- At 2026-12-10T12:54:48+01:00, user reported reasoning/action inconsistency and requested pickup preconditions, explicit current state, specific failure feedback, and progress logging. Reviewed both recorded sequence-1 arms. Simple: picked up SprayBottle at decision 4, attempted Cloth at 5/12/20 while occupied, successfully SPRAYed Mirror at 9, but failed overall. Detailed: occupied-hand failures at 9/13, eventual SPRAY at 16, CLEAN at 20, and task passed. Recorded descriptions do not establish reliable planning.
- Existing official can_do_manual_action already rejects occupied-hand PICKUP and unsprayed/clothless Mirror CLEAN. Detailed history already includes the exact error; simple history suppresses the reason. The image prompt does not explicitly inject the available inventory observations or the verified spray flag. Thus the original failure is not an absent low-level pickup check.
- Added interventions/state_feedback.py, scripts/run_state_feedback.py, tests/test_state_feedback.py. Preparation creates an isolated copy of the frozen official runner with a recorded patch and hashes. External AsgardBench and prior runs remain unchanged. State comes from live inventory metadata and raw_plan.goal.action_goals[Spray Mirror], explicitly a task-wide flag rather than an instance wetness sensor; missing data is unknown. A state block and last actual failure are appended to each prompt, and exact full per-decision prompts/state/image references are saved. No model claims become state.
- Early guard in copied official Player rejects occupied-hand PICKUP before instance resolution, camera changes, or simulator dispatch. It records an ordinary failed step/error and consumes the official decision/failure budget; the model must choose the next action on the next regular decision. Other actions retain official parser, executor, setup, goals, stopping rules and full_steps settings. The arm uses detailed feedback and is explicitly a modified, privileged-state intervention. Supervisor labels now use the actual selected task count.
- All six offline tests passed, including the actual patched official Player and model decision loop with fake responses/environment: failed-step accounting and zero camera/action dispatch on rejection, normal dispatch when free/other actions, truthful/unknown state, actual next-prompt specific error, and saved prompt/state artifacts. No model or simulator reliability inferred from offline tests. Pilot prepared at results/state_feedback_20261210T115322_948616Z; no live inference yet. Normal shell sandbox unavailable; approved escalated local commands used.

- [2026-12-10T12:55:21.398062+01:00] Verified-state intervention: started official evaluation, feedback_type=detailed, full_steps=True; results/state_feedback_20261210T115322_948616Z/summary.json.

- [2026-12-10T12:55:21.413162+01:00] Verified-state intervention: task 1/1 started: clean_mirror__FloorPlan406_V1.

- [2026-12-10T13:00:31.456067+01:00] Verified-state intervention: 1/1 recorded: PASS clean_mirror__FloorPlan406_V1; steps=17; reason=None; invalid responses=0/17.

- [2026-12-10T13:00:31.465190+01:00] Verified-state intervention: final state=complete; 1/1 tasks, 1 passed; external file hash changes=[]. Results: results/state_feedback_20261210T115322_948616Z/summary.json. No training, commit, or publication.

- [2026-12-10T13:01:49+01:00] Verified-state intervention final review: isolated Qwen server initially stopped (connection refused before inference); restarted the existing 0.40.15 installation on 11435 without downloads/upgrades. Original server version/model digest verified; live context_length=16384 saved in server_ps_validation.json. Single task-01 pilot completed on first episode attempt: PASS in 17 decisions, 0 invalid responses, 0 repeated identical failed-action pairs, four failed actions (one inventory guard and three visibility errors). SPRAY at 6, occupied-hand Cloth pickup blocked at 8, PUT at 11, Cloth pickup at 15, CLEAN at 17. Runtime approximately 5m10s.
- Verification: all 17 exact rendered prompt hashes, model responses, state blocks, input image paths and actual spray-flag transitions verified; rejection screenshots byte-identical and next prompt contains exact occupied-hand reason. Official evaluator confirms goals met. No external source/task/cache hash changes and no per-task cache changes. Six offline tests, source syntax, documentation links and git diff --check passed. Evidence: results/state_feedback_20261210T115322_948616Z/{summary,comparison,validation}.json; detailed report: reports/state_feedback_2026-12-10.md. Previous same-task simple failed in 21 decisions and detailed passed in 20; this one inspected-task pilot is not evidence of reliability, causal benefit, or generalization. Model still attempted an impossible pickup; guard contained it. No broader evaluation, training, commit or publication.

- [2026-12-10T13:06:41.483632+01:00] Verified-state intervention: prepared 1 task(s), original IDs [2]; results/state_feedback_20261210T120641_461147Z/manifest.json. No inference yet.


## December 10, 2026 — Test unchanged intervention on development task 02

- At 2026-12-10T13:07:00+01:00, user explicitly requested testing the same state-feedback intervention on the second of the 14 development tasks, clean_mirror__FloorPlan408_V1. Previous simple feedback failed in 16 decisions (Max_Failures; 0 invalid responses; 7 repeated failed-action pairs); previous detailed feedback failed in 16 decisions (Max_Steps; 3 invalid responses; 0 repeated failed pairs).
- Prepared results/state_feedback_20261210T120641_461147Z for original task ID 02 only. Its local directory will be tasks/01 because it is the first and only selected episode; task identity is recorded in the manifest. Verified identical intervention patch, frozen source/cache hashes, and official model/settings to the task-01 pilot. Selected task/dataset hash verified; no tuning or code changes. Existing isolated server available at 0.40.15; no other evaluation active. Official preflight will reverify external hashes and model/server identity before inference. No new outcome yet; no training, commit or publication.

- [2026-12-10T13:07:00.155144+01:00] Verified-state intervention: started official evaluation, feedback_type=detailed, full_steps=True; results/state_feedback_20261210T120641_461147Z/summary.json.

- [2026-12-10T13:07:00.159524+01:00] Verified-state intervention: task 1/1 started: clean_mirror__FloorPlan408_V1.

- [2026-12-10T13:09:30.180327+01:00] Verified-state intervention: 1/1 recorded: PASS clean_mirror__FloorPlan408_V1; steps=12; reason=None; invalid responses=0/12.

- [2026-12-10T13:09:30.189125+01:00] Verified-state intervention: final state=complete; 1/1 tasks, 1 passed; external file hash changes=[]. Results: results/state_feedback_20261210T120641_461147Z/summary.json. No training, commit, or publication.

- [2026-12-10T13:10:29+01:00] Task-02 intervention final review: PASS clean_mirror__FloorPlan408_V1 in 12 decisions on the first episode attempt (~2m30s), 0 invalid responses, 0 adjacent identical failed-action pairs. Two failed actions: SPRAY without holding bottle at 1 (existing official check) and occupied-hand Cloth pickup at 5 (new early guard). Bottle picked up at 2; SPRAY succeeded at 3; bottle PUT at 7; Cloth picked up at 10; CLEAN at 12. Official evaluator confirms spray and clean-mirror goals. Earlier same-task simple/detailed runs both failed after 16 decisions; no tuning or configuration changes between intervention tasks 01 and 02.
- Validation: same patch, frozen source/starting cache hashes and config as task-01 pilot; all 12 exact prompt hashes, nonempty model responses, state blocks and image paths verified. Spray flag remains false after failed SPRAY and turns true after successful SPRAY. Guard rejection preserves identical screenshot bytes, and exact occupied-hand reason reaches next prompt. External hashes unchanged; isolated task placement_cache.json changed as permitted (also changed in prior arms). Results and comparison: results/state_feedback_20261210T120641_461147Z/{summary,comparison,validation}.json; report updated: reports/state_feedback_2026-12-10.md. Both mirror tasks have passed once; reliability, causal effects and other-family performance remain unverified. No further tasks, inference retries, training, commit or publication.

- [2026-12-10T14:03:36.081432+01:00] Verified-state intervention: prepared 1 task(s), original IDs [3]; results/state_feedback_20261210T130336_062145Z/manifest.json. No inference yet.


## December 10, 2026 — Test unchanged intervention on development task 03 (coffee)

- At 2026-12-10T14:03:59+01:00, user requested task 03 and a likely-cause explanation for any failure. Confirmed original ID 03 is coffee__Mug(d)_FloorPlan7_V1. Previous simple feedback failed in 40 decisions (Max_Failures; 19 invalid responses; 13 repeated failed pairs), detailed failed in 58 (Max_Steps; 3 invalid responses; 3 repeated failed pairs). Previous errors included dirty-mug coffee-machine rejection, empty-hand PUT, and occupied-hand pickup. These historical errors are context, not a diagnosis of the new run.
- Prepared results/state_feedback_20261210T130336_062145Z for this task only. Verified identical patch, frozen source/starting cache hashes and configuration to the earlier mirror pilots; no per-task tuning or code changes. State block remains the same inventory/hand availability and benchmark mirror-spray flag (unknown if absent); no new coffee-state oracle fields added. Original task/dataset hash verified. Existing isolated 0.40.15 server available and no other benchmark evaluation active. Will inspect actual new rollout and evaluator errors before attributing a cause. No training, commit or publication.

- [2026-12-10T14:03:59.067852+01:00] Verified-state intervention: started official evaluation, feedback_type=detailed, full_steps=True; results/state_feedback_20261210T130336_062145Z/summary.json.

- [2026-12-10T14:03:59.072136+01:00] Verified-state intervention: task 1/1 started: coffee__Mug(d)_FloorPlan7_V1.

- [2026-12-10T14:16:59.124608+01:00] Verified-state intervention: 1/1 recorded: FAIL coffee__Mug(d)_FloorPlan7_V1; steps=52; reason=Max_Failures; invalid responses=15/52.

- [2026-12-10T14:16:59.131942+01:00] Verified-state intervention: final state=complete; 1/1 tasks, 0 passed; external file hash changes=[]. Results: results/state_feedback_20261210T130336_062145Z/summary.json. No training, commit, or publication.

- [2026-12-10T14:21:47+01:00] Task-03 coffee intervention final review: FAIL in 52 decisions on the first episode attempt (~13m), Max_Failures from ten consecutive rejected responses at 43–52. Total 25 failed actions, 15 invalid responses (13 using invalid object Bottle, two long repetitive responses missing an Action line), 14 recorded repeated failed-action pairs, zero inventory-guard rejections. Mug remained dirty and unstored; Drink Coffee false. No successful coffee-machine ON, CLEAN or DRINK. Earlier simple/detailed runs failed in 40/58 decisions; this one unchanged intervention run does not demonstrate improvement.
- Confirmed errors: dirty-mug coffee attempt at 2; invisible SinkBasin PUT at 4–6/29–32; empty-hand PUT at 24; CLEAN with faucet off at 39. Partial progress: mug reached sink at 34 and sponge picked up at 37. Main terminal loop used Bottle instead of an allowed name (WineBottle is listed). Parser logged the precise invalid-name reason, but next model feedback only contained Object name cannot be None; loss verified in saved prompts. Likely factors are failure to ground plans into valid actions and inadequate recovery feedback, rather than an occupied-hand issue. Exact causal benefit of better feedback or expanded state remains untested. No fixes or tuning applied during this run.
- Validation: all 52 prompt hashes, model responses, state blocks and prior-error propagation verified. Initial absolute-image-path check failed because the official runner renamed the failed episode directory with an underscore. Resolved all input references in that renamed folder and verified current/previous image bytes against official step screenshots; saved image_reference_resolution.json without rewriting original evidence. Same intervention patch/config/frozen starting source and caches as mirror pilots, live context=16384, external hashes unchanged; isolated task placement cache changed as permitted. Before-action screenshots at 4 and 8 visually inspected. Report: reports/state_feedback_coffee_2026-12-10.md; results: results/state_feedback_20261210T130336_062145Z/{summary,comparison,validation,decision_analysis,image_reference_resolution}.json. Full API finish_reason/usage was not saved; repetition is observed but token/context truncation is unproven. No further evaluation, inference retries, training, commit or publication.


## December 12, 2026 — Preserve parser rejection feedback (step 1 only)

- At 2026-12-12T20:40:50+01:00, user authorized the first proposed fix and asked how it would work. Implemented an opt-in parser-feedback variant on the existing isolated verified-state arm. The original parser still extracts/rejects the same action/object; the existing failed decision/error retains its identity and count, but its generic scenario error message is replaced by the exact parser reason, attempted action/target, and general exact-vocabulary/action-line guidance. The next normal history/state prompt receives that reason. No model choice is replaced, no extra retry is granted, and no static prompt examples, schema constraints, model settings, state fields, guards or stopping rules are changed.
- Added interventions/parser_feedback.py and --parser-feedback in scripts/run_state_feedback.py, with a distinct version/manifest and comparison against the saved failed task-03 v1 arm. Default preparation reproduces v1 source hashes exactly. The new frozen source may differ only in Model/model_tester.py and the added Model/parser_feedback.py; v1 runtime and external AsgardBench remain untouched.
- Offline tests: first run failed one expectation because the unchanged official parser treats the incomplete text Action: PICKUP as Action content not found rather than Invalid format. Corrected the test expectation without changing the parser; all 10 tests then passed, including five invalid-output cases through the actual copied official Player/model loop, next-prompt/snapshot exact reasons, preservation of one failed decision/error per rejected attempt, normal actions/inventory feedback, and byte-identical default v1 source reproduction. Logs: /tmp/parser_feedback_tests_20261212.log and /tmp/parser_feedback_tests_20261212_pass.log. No inference yet.

- [2026-12-12T20:40:50.993081+01:00] Parser-feedback intervention: prepared 1 task(s), original IDs [3]; results/parser_feedback_20261212T194050_973870Z/manifest.json. No inference yet.

- [2026-12-12T20:41:07.997089+01:00] Parser-feedback intervention: started official evaluation, feedback_type=detailed, full_steps=True; results/parser_feedback_20261212T194050_973870Z/summary.json.

- [2026-12-12T20:41:08.001332+01:00] Parser-feedback intervention: task 1/1 started: coffee__Mug(d)_FloorPlan7_V1.

- [2026-12-12T20:56:48.077366+01:00] Parser-feedback intervention: 1/1 recorded: FAIL coffee__Mug(d)_FloorPlan7_V1; steps=70; reason=Max_Repeats; invalid responses=3/70.

- [2026-12-12T20:56:48.084558+01:00] Parser-feedback intervention: final state=complete; 1/1 tasks, 0 passed; external file hash changes=[]. Results: results/parser_feedback_20261212T194050_973870Z/summary.json. No training, commit, or publication.

- [2026-12-12T20:59:08+01:00] Parser-feedback-only task-03 rerun finished on first episode attempt (~15m40s): FAIL in 70 decisions, Max_Repeats from eight repeated PUT SinkBasin actions at 63–70, all rejected because SinkBasin was not visible. Invalid responses decreased from prior v1 15/52 to 3/70 in these single episodes; recorded repeated failed-action pairs 14 -> 11. All three parser rejections reached next prompt exactly: GreenSponge at 10 -> valid FIND DishSponge at 11/PICKUP at 12; Bottle at 15 -> successful PICKUP WineBottle at 16; missing Action at 18 -> valid FIND CoffeeMachine at 19. Choices were new model responses, with unchanged failed-attempt accounting and no automatic name mapping.
- Partial task progress: wine bottle/potato removed from sink; Faucet ON 39, CLEAN Mug 40, Faucet OFF 41, CoffeeMachine ON 60, DRINK Mug 62. Official Drink Coffee goal true, but machine remained on, mug dirty after drinking, and mug unstored. Two existing inventory-guard rejections at 28/44; other failures included invisible destinations/targets, empty-hand PUT, wrong held tool for coffee machine and empty-mug DRINK. Feedback plumbing is verified; full-task success and broader reliability remain unproved. Actions also diverged before first parser error, so one rerun cannot attribute all episode differences to feedback. No wider state/visibility/schema fix was added.
- Validation: 10 offline tests passed after correcting one expectation about existing incomplete-action parsing. All 70 prompt hashes, responses, state blocks, parser/ordinary error propagation and current/previous image bytes verified. Resolved official failed-directory rename via separate image_reference_resolution.json; original evidence preserved. Initial prompt byte-identical to v1; configuration/start caches/model identity preserved, 16K context verified; only copied Model/model_tester.py and added Model/parser_feedback.py differ from v1 source. External hashes unchanged; isolated placement/defective-container caches changed as permitted. Results: results/parser_feedback_20261212T194050_973870Z/{summary,comparison,validation,parser_feedback_events,decision_analysis}.json. Report: reports/parser_feedback_2026-12-12.md; usage: interventions/README.md. Syntax, documentation links and git diff --check passed. No further evaluation, training, commit or publication.

- [2026-12-12T21:29:52+01:00] Packaged the latest task-03 parser-feedback episode for offline inspection, without rerunning inference. Added scripts/package_task3_review.py; generated results/task3_parser_feedback_review.zip (compressed JPEG previews) and results/task3_parser_feedback_original_images.zip (also byte-identical PNG inputs). Both contain a linked 70-decision HTML timeline, full saved prompts/responses/state/logs, raw plan/results, and experiment evidence. Verified all 70 prompt hashes, input PNG hashes, viewer file/anchor links, ZIP CRCs and archived byte equality. Screenshot deduplication retains 52 unique original images; 139 input-image references. Browser rendering was not tested. Validation: results/task3_parser_feedback_review/package_validation.json. Outcome remains FAIL/70/Max_Repeats; no visibility fix implemented.

- [2026-12-12T21:55:36+01:00] Investigated user's task-03 concerns about unused sponge/automatic cleaning and terminal invisible-sink repetitions. Saved observations support Mug becoming clean during Faucet ON at 39, before CLEAN at 40; matching source explicitly permits automatic water cleaning and returns success for CLEAN on an already-clean object. CLEAN still checks held sponge, running faucet and sink containment; no scrub/contact simulation is required. Final PUT SinkBasin failures at 63–70 share identical poses and original screenshot hashes; viewed image shows only a sink edge. Response 64 claims the view changed/targets are visible despite unchanged inputs. Exact visibility error reaches subsequent prompts, but the model never selects FIND/reorientation. PUT rejects before placement and does not invoke FIND navigation; earlier sink visibility is not persistent. External/frozen/episode scenario.py hashes match. No implementation change or live rerun; proposed recovery and a no-sponge counterfactual remain untested. Details and evidence limits: [task3 cleaning/visibility investigation](reports/task3_cleaning_visibility_2026-12-12.md). Normal sandbox initialization failed before reads; approved escalated local reads were used. No training, commit or publication.

- [2026-12-12T21:31:01+01:00] User authorized committing and pushing all work so far. Reviewed all 17 pending project files and fetched origin/master (HEAD matched remote before publication). Grouping source changes into baseline/comparison tooling, state/parser-feedback intervention with tests and reports, and offline review/download tooling with progress history. Generated results, raw screenshots, ZIPs, frozen benchmark copies and local presentations remain ignored. All 10 offline tests passed again; syntax parsed for all nine new Python files, credential-pattern scan found no matches, and git diff --check passed. No new benchmark inference. Publication outcome will be recorded after pushing.

- [2026-12-12T21:31:45+01:00] Created three logical commits for baseline/comparison tooling, state/parser-feedback interventions, and offline review/download tools. First git push via the configured HTTPS origin failed: could not read Username (no HTTPS credentials). Existing SSH authentication to GitHub succeeded for Ali-Pourgheisari; retrying the same fast-forward publication via SSH without changing origin or history. All code/tests/docs are committed; generated experiment artifacts remain local and ignored.

- [2026-12-12T21:32:00+01:00] Publication succeeded via SSH: origin master advanced from 88bfa31 to 0502363, including a7557db (baseline/comparison), b62c0c1 (state/parser feedback), and 0502363 (offline review/downloads and progress). HTTPS origin URL remains unchanged. Added this final audit entry after observing successful GitHub push; no generated results or ZIPs were uploaded.

- [2026-12-12T22:10:44.762831+01:00] Visibility-recovery intervention: prepared 1 task(s), original IDs [3]; results/visibility_recovery_20261212T211044_741993Z/manifest.json. No inference yet.

- [2026-12-12T22:10:53.784499+01:00] Visibility-recovery intervention: started official evaluation, feedback_type=detailed, full_steps=True; results/visibility_recovery_20261212T211044_741993Z/summary.json.

- [2026-12-12T22:10:53.788844+01:00] Visibility-recovery intervention: task 1/1 started: coffee__Mug(d)_FloorPlan7_V1.

- [2026-12-12T22:11:56+01:00] User authorized changing view/position after visibility errors and asked about spatial memory. Implemented opt-in --visibility-recovery on the isolated state+parser-feedback official runner: one controller-selected FIND of the exact rejected instance as the next counted action; no interaction auto-retry, model request, or fabricated response on that action; no recursive FIND recovery; unchanged official budgets/stop checks. Added explicit decision-source and actual before/after pose/image/visibility evidence. Prior variants reproduce their preserved source bytes. All 16 offline tests passed on first attempt through actual copied Player/model loop, including failed/ineffective navigation and step accounting. Prepared and started original task 03 once at results/visibility_recovery_20261212T211044_741993Z; preflight verified external/frozen hashes and existing server/model identity; live context_length=16384 verified. Outcome pending. Spatial memory of observed locations/successful interaction poses is recommended separately, not implemented in this arm; existing memory stores states/containment, and official FIND already uses simulator locations. Report: reports/visibility_recovery_2026-12-12.md. Normal sandbox initialization still fails; approved escalated local commands used. No training, commit or publication.

- [2026-12-12T22:13:57+01:00] Visibility pilot remains running; first real recovery verified at 6 PUT SinkBasin rejected -> 7 controller FIND SinkBasin (pose/image changed, rejected target now visible) -> 8 model PUT SinkBasin succeeded. During subsequent source review, found that official Specifier preferred_name can fall back to another instance. Hardened the project patch to use an exact names specifier with observe=False for controller FIND, and strengthened its integration assertion; all 16 offline tests passed again. The active episode retains its original frozen source (preferred-instance FIND), with actual post-FIND visibility checked against the originally rejected object; no mid-run source/config changes. Final strict-name selection is offline-verified, not yet live-evaluated. No additional episode launched.

- [2026-12-12T22:31:35.049381+01:00] Visibility-recovery intervention: 1/1 recorded: FAIL coffee__Mug(d)_FloorPlan7_V1; steps=77; reason=Max_Steps; invalid responses=10/77.

- [2026-12-12T22:31:35.056409+01:00] Visibility-recovery intervention: final state=complete; 1/1 tasks, 0 passed; external file hash changes=[]. Results: results/visibility_recovery_20261212T211044_741993Z/summary.json. No training, commit, or publication.

- [2026-12-12T22:33:04+01:00] Visibility-recovery task-03 pilot finished on first episode attempt (~20m41s): FAIL/77 counted actions/Max_Steps; 74 model decisions and 3 controller FINDs. All 3 surfaced interaction visibility rejections recovered: 6 PUT SinkBasin -> 7 FIND (pose/image changed, original target visible) -> 8 PUT success; 25 -> 26 -> 27 likewise; 49 PICKUP WineBottle -> 50 FIND -> 51 PICKUP success. No terminal unchanged invisible-sink PUT loop. Final official goals: mug clean and stored, coffee not drunk, faucet left on; coffee-machine ON at 4 failed due to dirty mug and was never successfully retried. Other mistakes: 10 invalid outputs (5 missing-action, 4 Bottle, 1 DrainCover), 2 inventory guards, redundant Cabinet CLOSE at 76, final malformed response at 77. Internal cabinet candidate errors at 76 included invisibility, but final surfaced step error was already closed; this policy triggers only from the surfaced visibility error. Prior v2: FAIL/70/Max_Repeats, 3 invalid outputs and 11 repeated failed pairs; this pilot: 3 repeated failed pairs. No overall success improvement established; actions diverged before first intervention despite identical initial prompt.

- [2026-12-12T22:33:04+01:00] Final evidence validation passed: all 77 prompt hashes and model/controller attribution, current/previous image bytes, before/after recovery pixel hashes and poses, original failures, actual next-model feedback, successful subsequent interactions, identical initial prompt/config, frozen/local source integrity, unchanged external hashes, and recorded 16K context. Only permitted per-task placement/defective-container caches changed. Original failed-directory references resolved separately; original evidence preserved. Strict final instance binding was hardened after launch and passed all 16 offline tests again; its sole source difference from the frozen pilot is copied Player (separate patch saved), not yet live-evaluated. No additional episode, training, commit or publication. Validation: results/visibility_recovery_20261212T211044_741993Z/validation.json; detailed outcomes, limitations and spatial-memory proposal: reports/visibility_recovery_2026-12-12.md.

- [2026-12-12T22:54:05+01:00] Reviewed latest related local chat, working-tree changes, visibility helpers/patch, reports, and completed task-03 summary after user corrected an outdated status response. Confirmed visibility recovery is now implemented and pilot complete: FAIL/77 actions, 74 model + 3 controller FINDs; all three recoveries restored visibility and following interactions succeeded. Mug clean/stored, coffee not drunk, faucet on. Final strict instance binding is offline-tested only; spatial/task-progress memory remains proposed. New visibility changes remain uncommitted relative to f50a718. This review changed only this progress entry; no evaluation, commit or push.

- [2026-12-12T23:15:04+01:00] Assessed user proposal for remembering discovered objects and reusable viewpoints. Verified official Memory stores states/containment, while scenario.teleport_and_act already consults PutCache/PlacementCache interaction/location poses and invalidates failed cached poses; FIND also faces targets using simulator information. Proposed an episode-scoped observed-instance/viewpoint memory, integrated with existing navigation, with visibility/range checks, movement/containment invalidation, bounded fallback and normal action accounting. Navigation and revalidation remain necessary; no claim of avoiding all searches or faster performance without measurement. No spatial-memory implementation, evaluation, commit or push; only this investigation log appended.

- [2026-12-13T14:27:15+01:00] User authorized implementing observed location/viewpoint memory and verified task-progress tracking, then testing original task 03 once. Added interventions/episode_memory.py and memory_patch.py plus --episode-memory variant (includes prior strict-instance visibility recovery). Episode records admit visible/held objects and confirmed PUTs, invalidate moved/held locations, reuse validated FIND viewpoints through official navigation, and save before/after navigation evidence. Coffee-specific progress requires observed coffee, successful DRINK with coffee in held mug, later clean state, official storage and final-state conditions; added stricter completion-evidence gate with unchanged action limits. Initial discovery run had six subcase errors from integration-test module leakage; fixed teardown isolation. Source review caught official Pose serialization/standing and distance-argument differences before live launch; added real-Pose API coverage. All 25 offline tests now pass. Logs /tmp/episode_memory_tests_{first,pass,final}.log retain failure/correction. No live outcome yet; no external source changes, training, commit or push.

- [2026-12-13T14:27:15.629572+01:00] Episode-memory intervention: prepared 1 task(s), original IDs [3]; results/episode_memory_20261213T132715_545757Z/manifest.json. No inference yet.

- [2026-12-13T14:27:26.177789+01:00] Episode-memory intervention: started official evaluation, feedback_type=detailed, full_steps=True; results/episode_memory_20261213T132715_545757Z/summary.json.

- [2026-12-13T14:27:26.182191+01:00] Episode-memory intervention: task 1/1 started: coffee__Mug(d)_FloorPlan7_V1.

- [2026-12-13T14:38:06+01:00] Live pilot verified remembered-viewpoint reuse for Mug/DishSponge and a SinkBasin cached-pose distance rejection with official FIND fallback. Verified task milestones remain incomplete after failed brew/drink attempts; model has also repeated invalid Bottle responses despite specific parser feedback. No live source/config change or rerun. Added a preparation-only scope guard rejecting non-coffee selections (ordered profile is coffee-specific) and its regression test while pilot runs; all 26 tests passed. The active frozen runner is unchanged; final preparation script differs only by this preflight scope guard. Saved offline_tests_scope.log/source in pilot bundle. Outcome still pending.

- [2026-12-13T14:44:36.253534+01:00] Episode-memory intervention: 1/1 recorded: FAIL coffee__Mug(d)_FloorPlan7_V1; steps=68; reason=Max_Steps; invalid responses=25/68.

- [2026-12-13T14:44:36.260756+01:00] Episode-memory intervention: final state=complete; 1/1 tasks, 0 passed; external file hash changes=[]. Results: results/episode_memory_20261213T132715_545757Z/summary.json. No training, commit, or publication.

- [2026-12-13T14:46:55+01:00] Packaged task-03 verified-state-v1-parser-feedback-v2-visibility-v3-memory-v4 without rerunning inference: 68 actions, 35 unique input images, full prompts/responses/state/logs, raw evaluator evidence; controller attribution retained. Archives: /data/5pourghe/vlm-household-agents/results/task3_episode_memory_review.zip, /data/5pourghe/vlm-household-agents/results/task3_episode_memory_original_images.zip. Prompt hashes, image hashes, portable links/anchors, ZIP CRCs and archived byte equality passed. Browser rendering not tested. Validation: /data/5pourghe/vlm-household-agents/results/task3_episode_memory_review/package_validation.json.

- [2026-12-13T14:48:10+01:00] Episode-memory task-03 pilot finished on first episode attempt (14:27:26–14:44:36 Europe/Berlin, ~17m10s): FAIL/68 counted actions/Max_Steps; 67 model choices and one controller FIND. Recorded 39 observed instances, 12 remembered-viewpoint attempts with 11 actual visibility+range-verified reuses; SinkBasin cached pose at 13 failed range and correctly fell back to official FIND, followed by successful PUT at 14. All four coffee milestones stayed incomplete; no coffee brewed/drunk, mug dirty/unstored, faucet and coffee machine off. Model produced 25 invalid responses (21 Bottle, four missing Action), 16 adjacent identical failed pairs, four empty-hand PUTs, four empty-mug DRINKs; coffee-machine ON at 6 had no mug, ON at 57 rejected dirty mug. Response 40 falsely claimed coffee in the mug; verified ledger correctly ignored it. Compared with prior v3 FAIL/77/10 invalid/3 repeated pairs, this episode gives no full-task improvement or causal/reliability claim.
- Validation passed for all 68 prompt hashes, current/previous image bytes, controller/model attribution, per-action memory/progress and navigation evidence, source/config integrity, unchanged external benchmark/task/cache hashes, and live 16K context. Only isolated placement cache changed. Completion gate positive/negative paths have offline coverage; official success conditions were never reached live, so no live completion-gate success claim. All 26 offline tests passed after test-module isolation/API-schema fixes and preparation-only coffee-scope guard; active frozen runtime never changed. Full evidence: results/episode_memory_20261213T132715_545757Z/{validation,decision_analysis,image_reference_resolution,comparison,summary,final_project_source_hashes}.json. Detailed report: reports/episode_memory_2026-12-13.md.
- Review ZIPs verified, including corrected report bytes: results/task3_episode_memory_review.zip (4,546,206 bytes; compressed screenshots) and results/task3_episode_memory_original_images.zip (31,388,250 bytes; byte-identical PNGs). Both retain all 68 prompt/response/log/state records with controller prompts labeled unsent. Viewer links/anchors, PNG hashes, ZIP CRCs and archived byte equality passed; browser rendering not independently tested. Syntax/docs links and git diff --check passed. Next proposed work: ground action/object choices into available names and retrieve relevant obstacle memories (WineBottle is recorded but absent from the core-type prompt shortlist); stronger prerequisite guidance may also help. No further fix, episode, training, commit or push.

- [2026-12-13T15:06:01.967891+01:00] Five-task old/new comparison: Prepared five fixed fresh task pairs (10 episodes), preserved old parser-v2 versus new memory-v4; balanced order and identical config/starting cache/task hashes verified. Manifest: results/five_coffee_comparison_20261213T140601_901848Z/manifest.json. No inference yet.

- [2026-12-13T15:06:39.919834+01:00] Five-task old/new comparison pair 01 old: started official evaluation, feedback_type=detailed, full_steps=True; results/five_coffee_comparison_20261213T140601_901848Z/jobs/pair_01_old/summary.json.

- [2026-12-13T15:06:39.924107+01:00] Five-task old/new comparison pair 01 old: task 1/1 started: coffee__Mug(d)_FloorPlan12_V1.

- [2026-12-13T15:08:12+01:00] User authorized five-task old/new comparison. Added scripts/compare_five_coffee.py and three scoring/selection regressions; all 29 offline tests passed before launch. Fixed five distinct coffee scenes before inference (dirty: FloorPlan12/14; empty: FloorPlan13; prefilled: FloorPlan28/3), excluding prior task-03. Coffee-only scope is necessary because the new ordered progress profile is coffee-specific; these are previously evaluated diagnostic benchmark tasks, not unseen holdout. Preserved v2 and v4 source bytes copied without feature changes; identical config/model, task/seeds/initial poses and starting cache bytes; fresh process/cache copy each job; balanced alternating old/new first; sequential single GPU. Primary runner pass plus original final-goal conditions reported separately for stricter v4 completion policy. Ten fresh episodes started at 15:06:39 Europe/Berlin; no outcome-based replacement or automatic retries. Table/results: results/five_coffee_comparison_20261213T140601_901848Z/comparison.{md,json}. Protocol: reports/five_coffee_comparison_2026-12-13.md. Runtime outcome pending; no training, commit or push.

- [2026-12-13T15:18:09.968922+01:00] Five-task old/new comparison pair 01 old: 1/1 recorded: FAIL coffee__Mug(d)_FloorPlan12_V1; steps=37; reason=Max_Repeats; invalid responses=4/37.

- [2026-12-13T15:18:09.991636+01:00] Five-task old/new comparison pair 01 old: final state=complete; 1/1 tasks, 0 passed; external file hash changes=[]. Results: results/five_coffee_comparison_20261213T140601_901848Z/jobs/pair_01_old/summary.json. No training, commit, or publication.

- [2026-12-13T15:18:20.114308+01:00] Five-task old/new comparison: pair_01_old: FAIL, 37 actions, 4 invalid. Completed 1/10 jobs, 0/5 pairs. results/five_coffee_comparison_20261213T140601_901848Z/comparison.md

- [2026-12-13T15:18:20.151485+01:00] Five-task old/new comparison pair 01 new: started official evaluation, feedback_type=detailed, full_steps=True; results/five_coffee_comparison_20261213T140601_901848Z/jobs/pair_01_new/summary.json.

- [2026-12-13T15:18:20.155738+01:00] Five-task old/new comparison pair 01 new: task 1/1 started: coffee__Mug(d)_FloorPlan12_V1.

- [2026-12-13T15:32:30.201000+01:00] Five-task old/new comparison pair 01 new: 1/1 recorded: FAIL coffee__Mug(d)_FloorPlan12_V1; steps=27; reason=Max_Repeats; invalid responses=8/27.

- [2026-12-13T15:32:30.220711+01:00] Five-task old/new comparison pair 01 new: final state=complete; 1/1 tasks, 0 passed; external file hash changes=[]. Results: results/five_coffee_comparison_20261213T140601_901848Z/jobs/pair_01_new/summary.json. No training, commit, or publication.

- [2026-12-13T15:32:40.323308+01:00] Five-task old/new comparison: pair_01_new: FAIL, 27 actions, 8 invalid. Completed 2/10 jobs, 1/5 pairs. results/five_coffee_comparison_20261213T140601_901848Z/comparison.md

- [2026-12-13T15:32:40.359276+01:00] Five-task old/new comparison pair 02 new: started official evaluation, feedback_type=detailed, full_steps=True; results/five_coffee_comparison_20261213T140601_901848Z/jobs/pair_02_new/summary.json.

- [2026-12-13T15:32:40.363638+01:00] Five-task old/new comparison pair 02 new: task 1/1 started: coffee__Mug(d)_FloorPlan14_V1.

- [2026-12-13T15:48:39+01:00] Five-task comparison first pair validated (FloorPlan12 dirty mug): old FAIL/37/Max_Repeats, 4 invalid, benchmark Drink Coffee=true, mug dirty/unstored; new FAIL/27/Max_Repeats, 8 invalid, no coffee drunk and mug dirty/unstored, 1 controller FIND and 5 viewpoint reuses. Original goal conditions false for both; initial screenshot bytes and initial poses match exactly. New FloorPlan14 runs first next as preregistered. Removed inherited pilot-task index from job metadata and retained it under source_variant_pilot_original_ids; actual datasets, seeds, configuration and frozen runtime files never changed. All five pairs remain scheduled; no outcome-based tuning, task replacement, episode retry, commit or push.

- [2026-12-13T15:59:40.460388+01:00] Five-task old/new comparison pair 02 new: 1/1 recorded: FAIL coffee__Mug(d)_FloorPlan14_V1; steps=87; reason=Max_Steps; invalid responses=9/87.

- [2026-12-13T15:59:40.479976+01:00] Five-task old/new comparison pair 02 new: final state=complete; 1/1 tasks, 0 passed; external file hash changes=[]. Results: results/five_coffee_comparison_20261213T140601_901848Z/jobs/pair_02_new/summary.json. No training, commit, or publication.

- [2026-12-13T15:59:40.880429+01:00] Five-task old/new comparison: pair_02_new: FAIL, 87 actions, 9 invalid. Completed 3/10 jobs, 1/5 pairs. results/five_coffee_comparison_20261213T140601_901848Z/comparison.md

- [2026-12-13T15:59:40.917353+01:00] Five-task old/new comparison pair 02 old: started official evaluation, feedback_type=detailed, full_steps=True; results/five_coffee_comparison_20261213T140601_901848Z/jobs/pair_02_old/summary.json.

- [2026-12-13T15:59:40.921486+01:00] Five-task old/new comparison pair 02 old: task 1/1 started: coffee__Mug(d)_FloorPlan14_V1.

- [2026-12-13T16:18:31.003080+01:00] Five-task old/new comparison pair 02 old: 1/1 recorded: FAIL coffee__Mug(d)_FloorPlan14_V1; steps=84; reason=Max_Failures; invalid responses=10/84.

- [2026-12-13T16:18:31.022820+01:00] Five-task old/new comparison pair 02 old: final state=complete; 1/1 tasks, 0 passed; external file hash changes=[]. Results: results/five_coffee_comparison_20261213T140601_901848Z/jobs/pair_02_old/summary.json. No training, commit, or publication.

- [2026-12-13T16:18:31.328901+01:00] Five-task old/new comparison: pair_02_old: FAIL, 84 actions, 10 invalid. Completed 4/10 jobs, 2/5 pairs. results/five_coffee_comparison_20261213T140601_901848Z/comparison.md

- [2026-12-13T16:18:31.365700+01:00] Five-task old/new comparison pair 03 old: started official evaluation, feedback_type=detailed, full_steps=True; results/five_coffee_comparison_20261213T140601_901848Z/jobs/pair_03_old/summary.json.

- [2026-12-13T16:18:31.370220+01:00] Five-task old/new comparison pair 03 old: task 1/1 started: coffee__empty_FloorPlan13_V1.

- [2026-12-13T16:41:21.448843+01:00] Five-task old/new comparison pair 03 old: 1/1 recorded: FAIL coffee__empty_FloorPlan13_V1; steps=77; reason=Max_Steps; invalid responses=7/77.

- [2026-12-13T16:41:21.468365+01:00] Five-task old/new comparison pair 03 old: final state=complete; 1/1 tasks, 0 passed; external file hash changes=[]. Results: results/five_coffee_comparison_20261213T140601_901848Z/jobs/pair_03_old/summary.json. No training, commit, or publication.

- [2026-12-13T16:41:21.739299+01:00] Five-task old/new comparison: pair_03_old: FAIL, 77 actions, 7 invalid. Completed 5/10 jobs, 2/5 pairs. results/five_coffee_comparison_20261213T140601_901848Z/comparison.md

- [2026-12-13T16:41:21.775439+01:00] Five-task old/new comparison pair 03 new: started official evaluation, feedback_type=detailed, full_steps=True; results/five_coffee_comparison_20261213T140601_901848Z/jobs/pair_03_new/summary.json.

- [2026-12-13T16:41:21.779877+01:00] Five-task old/new comparison pair 03 new: task 1/1 started: coffee__empty_FloorPlan13_V1.

- [2026-12-13T16:51:01.825853+01:00] Five-task old/new comparison pair 03 new: 1/1 recorded: FAIL coffee__empty_FloorPlan13_V1; steps=37; reason=Max_Repeats; invalid responses=1/37.

- [2026-12-13T16:51:01.845528+01:00] Five-task old/new comparison pair 03 new: final state=complete; 1/1 tasks, 0 passed; external file hash changes=[]. Results: results/five_coffee_comparison_20261213T140601_901848Z/jobs/pair_03_new/summary.json. No training, commit, or publication.

- [2026-12-13T16:51:11.975995+01:00] Five-task old/new comparison: pair_03_new: FAIL, 37 actions, 1 invalid. Completed 6/10 jobs, 3/5 pairs. results/five_coffee_comparison_20261213T140601_901848Z/comparison.md

- [2026-12-13T16:51:12.012713+01:00] Five-task old/new comparison pair 04 new: started official evaluation, feedback_type=detailed, full_steps=True; results/five_coffee_comparison_20261213T140601_901848Z/jobs/pair_04_new/summary.json.

- [2026-12-13T16:51:12.017076+01:00] Five-task old/new comparison pair 04 new: task 1/1 started: coffee__has_coffee_FloorPlan28_V1.

- [2026-12-13T16:55:31+01:00] Third pair complete (FloorPlan13 empty): old FAIL/77/Max_Steps, 7 invalid, no coffee drunk; new FAIL/37/Max_Repeats, 1 invalid, actual coffee prepared/drunk at 12 but not washed/stored. Old mug remained clean; new mug became dirty after drinking, so clean-state counts alone are not progress measures. Initial poses/observations match; initial PNGs differ slightly (max RGB intensity differences 2/2/1 out of 255, mean 0.259/0.178/0.035); difference record saved, not rerun or hidden. Six jobs/three pairs completed, no full-task passes; prefilled FloorPlan28 new is next.
- Full memory validation initially rejected pair03 navigation under a PUT. Source/evidence confirms original Scenario.do_candidates invokes internal FIND before another PUT candidate; cache hook legitimately applies there. Corrected validator attribution to distinguish model FIND, controller FIND and original PUT-candidate internal FIND, added regression; all 30 offline tests passed. Pair03 full validation then passed, including actual coffee evidence. Preserved first failure in pair_03_new/memory_validation_first_attempt.log. Runtime feature sources and episodes were unchanged. Sampled model Action lines match executed FIND/TOGGLE_OFF/PUT commands, including Apple returned to SinkBasin; no extraction mismatch found in these samples. First three new episodes full-validated; old positive drink flags independently confirmed by simulator observations. No additional inference, episode retry, tuning, commit or push.

- [2026-12-13T17:07:22.122109+01:00] Five-task old/new comparison pair 04 new: 1/1 recorded: FAIL coffee__has_coffee_FloorPlan28_V1; steps=32; reason=Max_Failures; invalid responses=0/32.

- [2026-12-13T17:07:22.141652+01:00] Five-task old/new comparison pair 04 new: final state=complete; 1/1 tasks, 0 passed; external file hash changes=[]. Results: results/five_coffee_comparison_20261213T140601_901848Z/jobs/pair_04_new/summary.json. No training, commit, or publication.

- [2026-12-13T17:07:22.347301+01:00] Five-task old/new comparison: pair_04_new: FAIL, 32 actions, 0 invalid. Completed 7/10 jobs, 3/5 pairs. results/five_coffee_comparison_20261213T140601_901848Z/comparison.md

- [2026-12-13T17:07:22.384267+01:00] Five-task old/new comparison pair 04 old: started official evaluation, feedback_type=detailed, full_steps=True; results/five_coffee_comparison_20261213T140601_901848Z/jobs/pair_04_old/summary.json.

- [2026-12-13T17:07:22.388421+01:00] Five-task old/new comparison pair 04 old: task 1/1 started: coffee__has_coffee_FloorPlan28_V1.

- [2026-12-13T17:08:17+01:00] Fourth new episode completed: FloorPlan28 prefilled, FAIL/32/Max_Failures, 0 invalid, actual coffee drunk at action 4; mug remains dirty/unstored. Recorded 13 sink-capacity rejection errors and 4 occupied-hand Pan pickup rejections; no claim that capacity message alone establishes physical cause. Full memory/prompt/image/source/config/ordered-evidence validation passed first attempt with corrected validator. First four new episodes now fully validated. Old counterpart is running, so aggregate comparison still uses three completed pairs. Audited malformed outputs: some 25–45K-character repeated observation lists have no Action line; old FloorPlan14 later outputs Action: None while incorrectly claiming completion. Saved derived invalid_response_audit.json and independent drink_audit.json under comparison root; verified all positive drink flags so far represent actual coffee. Added artifact-only CSV export helper; no benchmark feature changes, episode retries, tuning, commit or push.

- [2026-12-13T17:15:54+01:00] Reviewed FloorPlan28 new action27: verified memory records Pot, Apple and Potato with SinkBasin parent IDs; Pan is recorded on StoveBurner. Rendered object-memory block excludes all four because of the static coffee type shortlist, while model claims Pan is in sink and attempts occupied-hand PICKUP Pan. Saved pair04_obstacle_memory_diagnostic.json. Original clarify_pose_error converts a placement-pose failure with nonempty filtered contents into capacity wording; physical blocking by any particular item is not established by that message. Proposed follow-up: select observed obstacle/container contents dynamically and enforce valid recovery preconditions; not implemented during comparison. Updated report evidence/validation paragraphs to disclose coffee audit, rendering caveat and validator-only correction. Old counterpart remains running; no runtime changes or retries.

- [2026-12-13T17:17:02.446638+01:00] Five-task old/new comparison pair 04 old: 1/1 recorded: FAIL coffee__has_coffee_FloorPlan28_V1; steps=39; reason=Max_Repeats; invalid responses=1/39.

- [2026-12-13T17:17:02.465912+01:00] Five-task old/new comparison pair 04 old: final state=complete; 1/1 tasks, 0 passed; external file hash changes=[]. Results: results/five_coffee_comparison_20261213T140601_901848Z/jobs/pair_04_old/summary.json. No training, commit, or publication.

- [2026-12-13T17:17:12.566365+01:00] Five-task old/new comparison: pair_04_old: FAIL, 39 actions, 1 invalid. Completed 8/10 jobs, 4/5 pairs. results/five_coffee_comparison_20261213T140601_901848Z/comparison.md

- [2026-12-13T17:17:12.603160+01:00] Five-task old/new comparison pair 05 old: started official evaluation, feedback_type=detailed, full_steps=True; results/five_coffee_comparison_20261213T140601_901848Z/jobs/pair_05_old/summary.json.

- [2026-12-13T17:17:12.607468+01:00] Five-task old/new comparison pair 05 old: task 1/1 started: coffee__has_coffee_FloorPlan3_V1.

- [2026-12-13T17:28:15+01:00] User requested background continuation and completion notification. Existing supervisor remains running (8/10 completed, 4/5 pairs); no restart. Launched independent finalizer PID 159090 (new session, stdin detached, logfile) to wait for all ten, run remaining full memory validation, audit actual coffee and initial images, export CSV, finalize report and append actual outcomes here. Finalization state: results/five_coffee_comparison_20261213T140601_901848Z/finalization.json. Automation lookup returned zero tasks; this session exposes lookup/update but no creation tool, so no automatic chat notification could be scheduled. This limitation was disclosed. Do not claim completion until summary.json and finalization.json both say complete. No new episode, runtime tuning, commit or push.

- [2026-12-13T17:34:42.674063+01:00] Five-task old/new comparison pair 05 old: 1/1 recorded: FAIL coffee__has_coffee_FloorPlan3_V1; steps=63; reason=Max_Steps; invalid responses=8/63.

- [2026-12-13T17:34:42.693802+01:00] Five-task old/new comparison pair 05 old: final state=complete; 1/1 tasks, 0 passed; external file hash changes=[]. Results: results/five_coffee_comparison_20261213T140601_901848Z/jobs/pair_05_old/summary.json. No training, commit, or publication.

- [2026-12-13T17:34:42.920127+01:00] Five-task old/new comparison: pair_05_old: FAIL, 63 actions, 8 invalid. Completed 9/10 jobs, 4/5 pairs. results/five_coffee_comparison_20261213T140601_901848Z/comparison.md

- [2026-12-13T17:34:42.956671+01:00] Five-task old/new comparison pair 05 new: started official evaluation, feedback_type=detailed, full_steps=True; results/five_coffee_comparison_20261213T140601_901848Z/jobs/pair_05_new/summary.json.

- [2026-12-13T17:34:42.960891+01:00] Five-task old/new comparison pair 05 new: task 1/1 started: coffee__has_coffee_FloorPlan3_V1.

- [2026-12-13T17:49:53.026854+01:00] Five-task old/new comparison pair 05 new: 1/1 recorded: FAIL coffee__has_coffee_FloorPlan3_V1; steps=63; reason=Max_Steps; invalid responses=3/63.

- [2026-12-13T17:49:53.046515+01:00] Five-task old/new comparison pair 05 new: final state=complete; 1/1 tasks, 0 passed; external file hash changes=[]. Results: results/five_coffee_comparison_20261213T140601_901848Z/jobs/pair_05_new/summary.json. No training, commit, or publication.

- [2026-12-13T17:49:53.288497+01:00] Five-task old/new comparison: pair_05_new: FAIL, 63 actions, 3 invalid. Completed 10/10 jobs, 5/5 pairs. results/five_coffee_comparison_20261213T140601_901848Z/comparison.md

- [2026-12-13T17:50:16+01:00] Five-task comparison background finalization: All 10 episodes / 5 pairs complete. Full-task passes old=0/5, new=0/5; original-goal satisfaction old=0/5, new=0/5. Actual observed coffee consumption old=4/5, new=3/5. All 10 basic evidence/source/config validations and all 5 full memory validations passed. Thirty offline tests passed after the documented validator-only correction. Initial image audit discloses rendering differences; see reports/five_coffee_comparison_2026-12-13.md and results/five_coffee_comparison_20261213T140601_901848Z/comparison.csv, drink_audit.json, initial_image_audit.json. No runtime changes, retries, task replacement, training, commit or push. Automatic chat notification unavailable (creation tool absent); results saved by detached finalizer.

- [2026-12-15T22:06:49+01:00] User requested final update. Confirmed supervisor and detached finalizer both completed on Dec13, all 10/10 episode validation records are true and all five new ordered-evidence validations passed; CSV/report exist. Rechecked actual coffee audit: old4/5, new3/5; full tasks and original-goal satisfaction both0/5. Totals old/new: 300/246 actions, 30/21 invalid responses, 49/24 adjacent identical failed pairs; fewer actions are not efficiency evidence because runs fail. Reviewed final new FloorPlan3 successful actions and errors: coffee drunk, mug placed, sponge repeatedly retrieved/placed, SoapBottle/SaltShaker eventually removed, no successful faucet-on or CLEAN, ends in FIND loops. Clarified that episode cause in existing report. No new evaluation, feature edits, commit or push. Detailed report: reports/five_coffee_comparison_2026-12-13.md; CSV: results/five_coffee_comparison_20261213T140601_901848Z/comparison.csv.

- [2026-12-15T22:13:13+01:00] User asked whether work included model training. Reviewed project README, progress history and reports: recorded work uses pretrained-model inference; no project model training/fine-tuning run is documented. Latest old/new comparison uses the same Qwen3-VL8B model configuration with different agent/runtime source versions, not separately trained weights. Prompt/state feedback, guards, navigation/object memory and progress tracking change inference-time agent behavior; episode memory is not a weight update. Clarified distinction to user. No new evaluation, training, implementation change, commit or push.

- [2026-12-15T22:16:34+01:00] Discussed whether Qwen fine-tuning could improve observed agent failures. Checked official Qwen3-VL training README (https://github.com/QwenLM/Qwen3-VL/blob/main/qwen-vl-finetune/README.md), which documents custom multimodal data and LoRA; reviewed OpenVLA research (https://proceedings.mlr.press/v270/kim25c.html) as evidence from a different model/domain, not a result for this project. Proposed a controlled supervised fine-tuning pilot with verified observation/state/correct-action examples, failure recovery coverage, fixed agent code and held-out scenes. Expected action-format/precondition/sequence gains are hypotheses; no numeric success prediction. Existing uncorrected failed responses are not suitable targets, and missing state/simulator issues still require code fixes. No dataset preparation, training, inference, implementation change, commit or push performed.

- [2026-12-15T22:25:56+01:00] User asked how to do supervised fine-tuning and where the dataset is. Inspected local benchmark/tasks and saved episodes. Verified Generated/magt_benchmark contains108 task plan.json definitions, zero files with nonempty steps and zero PNGs: these stripped benchmark definitions include setup/goals/expected counts, not expert demonstrations. An initial inspection expecting steps exposed this distinction; official model_tester replay guard confirms stripped plans cannot be replayed as demonstrations. Latest five-pair result root contains10 episode plan files,546 recorded decisions and546 exact prompt text files plus screenshots/state/outcomes. These are raw evaluation traces (including failed/model/controller decisions), not curated correct-label SFT data. No SFT export/training pipeline or ready training dataset identified in project sources/history. Proposed workflow only: reserve scene-level train/validation/test partitions before collection, gather verified demonstrations and corrected recovery trajectories, match runtime images/task/history/state to validated target responses, export Qwen multimodal conversation records, train adapter from trainable checkpoint with Qwen tooling, evaluate against base with fixed wrapper on held-out scenes. Do not equate simulator action success with useful/correct task action, or relabel later states without regenerating corrected trajectories. No new dataset, simulator execution, training, implementation change, commit or push. Official training-format reference: https://github.com/QwenLM/Qwen3-VL/blob/main/qwen-vl-finetune/README.md.

- [2026-12-16T14:00:50+01:00] Investigated training-example sources at user request. Found existing external AsgardBench/plan_generator.py, including PlanGenerator.plan_make_coffee (line916) calling scripted BREW_AND_DRINK and SINK_WASH. This is potential demonstration-generation machinery, distinct from stripped shipped task files; not yet evaluated as a training-data exporter. Scenario._do dispatches PlanType.GENERATED through _do_auto rather than the ordinary model action path, so recorded allowed actions must be audited/replayed under matching evaluation semantics before accepting labels. Generated mode can use privileged state as teacher, but student inputs must stay within the intended inference interface. Proposed sources: verified scripted demonstrations, human/teacher-corrected recovery trajectories, and optionally stronger-model rollouts through official runner with independent verification. Checked primary ALFRED data docs (https://github.com/askforalfred/alfred/blob/master/data/README.md): 8k+ expert action/image/language demonstrations, downloadable, but action/task/simulator differences need adaptation. ALFWorld text-only traces are not a substitute for visual training observations. Recommended own-environment pilot with scene splits fixed before collection, isolated outputs and held-out evaluation; existing generator/corpus existence does not imply curated SFT dataset exists. No generator execution, external data download, model call, custom-runner resumption, training, implementation change, commit or push.

- [2026-12-17T16:09:24+01:00] User requested recommendation between more methods/features and model training. Reviewed current primary AsgardBench findings (https://microsoft.github.io/AsgardBench/), official Qwen fine-tuning documentation and OpenVLA research; external results do not establish training benefit for our Qwen8B agent. Recommendation: pause broad feature additions, keep correctness fixes limited and freeze one agent/input/action interface, first prove scripted demonstrations can be recorded/replayed and meet full goals under model execution rules, then prepare scene-separated correct/recovery examples for a small supervised LoRA pilot. Compare base versus fine-tuned weights with identical wrapper on held-out scenes and full-task success as primary metric. Local five-pair0/5 versus0/5 and coffee4/5 versus3/5 do not demonstrate feature-bundle improvement; small scope does not prove all features ineffective. No ready SFT corpus exists; data audit/collection is the next concrete stage, not immediate unvalidated training. No feature implementation, dataset generation, experiment, training, commit or push performed.

- [2026-12-17T16:26:34+01:00] User authorized freezing the old baseline. Completed named parser_feedback_v2 reference, catalog baselines/parser_feedback_v2/{README.md,lock.json,verification.json} and linked baselines/README.md from project README. Separate read-only archive: /data/5pourghe/vlm-household-agents/results/frozen_baselines/parser_feedback_v2_20261217T162105+0100. Preserved exact60 archived v2 source/config/prompt/cache files,108 task definitions with seeds/poses/goals, independent model/vision-projector/parameter/license blobs, selected content-addressed alias manifest, Ollama0.40.15 executable/runtime libraries, uv.lock/Python requirement and installed package inventory, archived official launcher/supervisor, v2 and five-old-arm result evidence. Verified all five old arms use the same source hashes/config. Model digest 8fd9b24e4c1ff55a83f5559d11f50fba97b5412917792157b675a78edd931a74, Q4_K_M8.2B, context16384, request temperature0 overriding alias default1, max8192, full_steps/model-written memory enabled, original detailed/verified-state/parser guards; v3/v4 controller/spatial memory/ordered gate absent. Archive contains250 regular files,8724088804 bytes, no external symlinks or shared venv link, no write bits. New scripts/freeze_reference_baseline.py freezes once/refuses catalog overwrite and verifies manifest/payload/live identity; scripts/serve_frozen_reference.py creates fresh writable metadata while reading archived blobs.
- Freeze/restore issues preserved: first attempt rejected Ollama manifests-v2 alias because it is a symlink; corrected by independently copying its content-addressed manifest blob and preserving the internal link, with regression. Partial first attempt retained under results/frozen_baseline_checks/incomplete_first_freeze_20261217T162008+0100/INCOMPLETE.json; no lock was created for it. First direct-archive restore smoke test returned HTTP500 because Ollama needs writable metadata/manifests; original archive remained read-only, failed server was stopped, and its log is retained under results/frozen_baseline_checks/20261217T162310+0100/. Added separate serving workspace helper and regression instead of permitting writes to the archive. Second smoke test passed using frozen executable/store on temporary11436: exact model digest/version/context parameters verified, /api/ps empty, no completion/inference requests, temporary server stopped. Existing11435 service and all original results/model files untouched. Seven focused integrity/independent-copy/server-workspace tests passed; git diff --check passed. Validation evidence: /data/5pourghe/vlm-household-agents/results/frozen_baseline_checks/20261217T162519+0100/verification.json.
- Scope: this preserves the existing quantized inference baseline, not a trainable HF checkpoint or curated SFT dataset. Current package inventory is recorded, but shared Python venv, host GPU driver and AI2-THOR engine/assets remain external dependencies; future runs must recreate/check these and use fresh writable benchmark/cache copies. All108 tasks were previously evaluated; no unseen split established. Historical result remains0/5 full completions,4/5 actual coffee. No training, demonstration collection, benchmark rerun, commit or push. Next proposed step is one verified coffee demonstration under matching model execution rules.


- [2026-12-17T16:33:20+01:00] User questioned how to proceed toward training when coffee episodes fail and no dataset exists. Read project guidance, recent progress, frozen baseline catalog and five-task comparison. Confirmed preserved v2 is 0/5 full completions with independently audited coffee consumption in 4/5; failures include post-drink washing/storage, visibility recovery, invalid responses and premature completion. Rechecked external AsgardBench/plan_generator.py: plan_make_coffee defines consume/wash/store goals and calls BREW_AND_DRINK plus SINK_WASH in GENERATED mode; scenario.py has a distinct generated-action dispatch. This identifies a potential teacher, not a verified demonstration exporter or proof of model-executable replay. Recommended correcting the previous explanation: the first complete demonstration should come from a verified scripted/human-assisted teacher rather than requiring the failing student to solve the task first. Proposed collection then scene-separated supervised fine-tuning, followed by teacher-corrected recovery examples from student rollouts. Existing failed traces are evidence/inputs, not automatically correct targets; changed actions require fresh downstream trajectories. Rechecked official Qwen multimodal dataset/LoRA documentation (https://github.com/QwenLM/Qwen3-VL/blob/main/qwen-vl-finetune/README.md) and DAgger description (https://imitation.readthedocs.io/en/latest/algorithms/dagger.html). All108 preserved tasks were previously evaluated, so any future partition of them remains development evidence; independent generalization requires genuinely unexposed evaluation setups. No teacher execution, data generation, model calls, downloads, training, benchmark rerun, commit or push. Normal sandbox initialization still fails (bwrap loopback operation not permitted); approved escalated local reads/log update used. Only this progress entry was added.


- [2026-12-17T16:46:48+01:00] User authorized verifying the scripted coffee teacher and requested recording instructions if it works. Added scripts/verify_coffee_teacher.py and tests/test_coffee_teacher.py. Harness copies source/caches from the locked parser_feedback_v2 archive into fresh writable generation/replay workspaces, verifies archived source bytes against the pinned manifest, observes simulator metadata, checks real-parser/action-vocabulary compatibility, and invokes the official model_tester replay branch without model inference. Chose one development dirty-mug FloorPlan7 case, parent random seed20261217 -> generated setup seed1362; this is a newly generated setup, not an exact replay of the prior benchmark task definition. First run results/coffee_teacher_20261217T164134+0100: teacher achieved all original goals and saved a39-step plan plus screenshots, then failed in Scenario.complete() best-of packaging because constants.DATASET_DIR is a pathlib.Path used as the left operand of str containment. Original first-attempt failure/audit/log/plan retained; archived and external package hashes unchanged. Two focused evidence tests passed, including rejection of water/empty/admin actions as coffee consumption and rejection of incomplete cleanup/storage despite a Drink Coffee flag. Second run results/coffee_teacher_20261217T164552+0100 uses a recorded packaging-only runtime cast of constants.DATASET_DIR to str; no action semantics, action budgets, original source, or baseline files changed. Second run uses an independently saved verifier_source.py to keep worker source stable. Generation and official replay validation remain pending; do not treat teacher-native completion as model-executable data yet. No training, model calls, commit or push.


- [2026-12-17T16:54:38+01:00] Coffee-teacher verification complete. Second generated run (packaging workaround only) PASSED all original goals, saved39 flat actions/images, and independently confirmed a successful non-admin DRINK from a held coffee-filled Mug; final mug clean/empty/inCabinet and original appliance/door goals satisfied. All39 labels passed the real action/object parser and allowed-vocabulary check. Official frozen-v2 replay of that unchanged flat sequence FAILED after39 supplied actions (Max_Steps on source exhaustion):26 successful,13 rejected; no actual coffee consumption; final mug dirty/empty/stored. First13 actions succeeded;14 TOGGLE_ON Faucet and15 CLEAN Mug were rejected for visibility after sponge pickup. Compared saved teacher poses with replay metadata: generated sink-wash helper navigates from the sponge viewpoint to the sink before faucet-on, but try_bring_into_view can execute this navigation without an explicit FIND leaf. The flat sequence therefore omits required navigation. This is a teacher-to-student execution mismatch, not evidence that the frozen model learned or improved. No corrected teacher sequence was executed; adding counted FIND actions remains proposed work. Final verdict summary.ready_for_recording=false. All archived-source/external-package hashes unchanged. Worker source independently preserved; no original source patch.
- Evidence validation: all39 executed-action full-prompt hashes and current-image/Player pre-action-image pairs passed; all38 previous-image pairs passed.40 prompt snapshots exist because the official loop saves one extra prompt before noticing source exhaustion; it must not be exported with a fictitious target. Visually inspected teacher coffee-held DRINK and cabinet-storage screenshots and replay's first rejected faucet input (opposite counter, held sponge, no visible faucet/mug). Two focused evidence tests, syntax check and git diff --check passed. Detailed outcome, reproduce command and conditional recording workflow: reports/coffee_teacher_verification_2026-12-17.md. Final run: results/coffee_teacher_20261217T164552+0100/verification.json and recording_evidence_validation.json; first packaging failure retained in results/coffee_teacher_20261217T164134+0100/. Raw failed replay evidence is recorded, but no successful student-executable demo or accepted SFT examples were exported. No model calls, model training, custom-runner resumption, broader benchmark, commit or push.

- [2026-12-18T07:06:04+01:00] User authorized fixing the demonstration process and background execution to save time/tokens. Added --repair-navigation and --reuse-generation to scripts/verify_coffee_teacher.py. Reuse verifies native-teacher success, independent coffee evidence, reference source hashes/config and source plan SHA; no native regeneration or model call needed. The teacher replay adapter inserts a single explicit counted FIND when the next queued interaction target is invisible, records insertion provenance and actual executed-label parser checks, and stops on a rejected action or ineffective FIND. The official runner still owns action execution, accounting and stopping. A separate final official replay uses only the saved executed sequence, with the navigation adapter disabled. Acceptance additionally requires fitting within the original39-reference-action soft limit58. Added scripts/run_coffee_teacher_repair.py to supervise unattended, validate all prompt/image pairs and write a raw recording index only after acceptance, then save final status/report/progress automatically. Started detached supervisor PID240932; job results/coffee_teacher_repair_20261218T070524+0100/status.json. Two focused evidence tests, syntax checks and git diff --check passed. Simulator result pending; this is not yet a verified fix. Original frozen baseline/source/weights unchanged; no training, custom-runner resumption, commit or push.

- [2026-12-18T07:07:41+01:00] Background coffee-export repair finalized: failed. Full status/evidence: /data/5pourghe/vlm-household-agents/results/coffee_teacher_repair_20261218T070524+0100/status.json and /data/5pourghe/vlm-household-agents/results/coffee_teacher_repair_20261218T070524+0100/verification/verification.json. Report: reports/coffee_teacher_export_repair_2026-12-18.md. Separate plain official replay required for acceptance; no model inference/training, original baseline edits, commit or push.

- [2026-12-18T07:09:49+01:00] First navigation-repair attempt stopped on action21 EMPTY Mug: manual faucet-off had already emptied rinse water, while the generated teacher expected a later explicit empty. No failed sequence accepted. Added state-checked omission of redundant EMPTY instructions to the teacher queue, with provenance and no fabricated action success. Five focused tests passed (including counted FIND insertion, ineffective FIND stop, and omission only when liquid absent). Report-append syntax initially failed compilation and was corrected before relaunch; both scripts then compiled. Started fresh detached retry PID241393, /data/5pourghe/vlm-household-agents/results/coffee_teacher_repair_20261218T070949+0100/status.json, preserving first failed attempt. No model or baseline changes.

- [2026-12-18T07:17:50+01:00] Background coffee-export repair finalized: passed. Full status/evidence: /data/5pourghe/vlm-household-agents/results/coffee_teacher_repair_20261218T070949+0100/status.json and /data/5pourghe/vlm-household-agents/results/coffee_teacher_repair_20261218T070949+0100/verification/verification.json. Report: reports/coffee_teacher_export_repair_2026-12-18.md. Separate plain official replay required for acceptance; no model inference/training, original baseline edits, commit or push.

- [2026-12-18T07:41:59+01:00] User requested background status. Rechecked final supervisor state PASSED, finalized2026-12-18T07:17:50+01:00. Both repaired teacher pass and separate adapter-disabled official replay completed all original coffee goals in39 counted actions, zero rejected actions, independently verified coffee consumption. Recording integrity passed39 current-image/full-prompt pairs and38 previous-image pairs; recording_index.jsonl exists with39 records. Archived-source/external-package unchanged flags remain true. This establishes one verified raw demonstration, not a broader dataset or trained model. No further simulator run, inference or training. Evidence: results/coffee_teacher_repair_20261218T070949+0100/status.json and verification/verification.json.

- [2026-12-18T11:34:10+01:00] User supplied pending repair update and asked next step. Checked actual coffee_teacher_repair_20261218T070949+0100 status: PASSED since07:17:50; repaired sequence and independent adapter-disabled official replay each39/39 successful actions, full goals and actual coffee consumption verified, original soft limit respected. Recording index has39 records with hashed exact prompts, previous/current image paths and expert action/object;39 current-image and38 previous-image pairs validated. This is a raw teacher demonstration, not trained-Qwen success or an accepted full-response SFT corpus. Added current-success note at report top while preserving earlier failed attempt history. Recommended next stage: lock runtime-compatible response/memory convention, export this one demonstration into a39-example pilot, validate image order/paths/target parsing and absence of future/privileged-teacher leakage; then reserve scene partitions before collecting more. Do not randomly split adjacent steps of this episode across training/test. No exporter implementation, new simulator run, inference, training, commit or push this turn.

- [2026-12-18T11:47:58+01:00] User authorized broader verified demonstration collection and background execution. Added strict action-only Qwen image/conversations exporter scripts/export_coffee_sft.py, scene-separated fixed supervisor scripts/collect_coffee_pilot.py, and eight evidence/split/target/budget tests. All13 focused coffee tests pass. Fixed fresh-generation budget accounting to pin the original native step count before repair; reused generation must also match condition and parent seed. Exported existing independently verified FloorPlan7 dirty-mug demonstration as39 training decisions. Fixed plan before collection:18 NEW episodes across FloorPlan7/12/13/14 train, FloorPlan19 validation, FloorPlan28 development_test; dirty/empty/prefilled-coffee conditions, one fixed distinct parent seed per combination. Existing bootstrap adds one training episode, not another task family. Export preserves exact hashed pre-action prompts and previous/current images; target is one real-parser-verified action line, with no fabricated reasoning/memory or privileged audit state added. Replay inputs contain empty model-written memory/plan; this action-only convention must be matched in a future training/evaluation pilot. Reject nonpassing native/repair/independent replay episodes, failed actions, incomplete cleanup/storage or missing actual coffee consumption; retain failures without outcome-selected retries. Six scenes are previously exposed development scenes, not unseen benchmarks. Detached job: /data/5pourghe/vlm-household-agents/results/coffee_sft_pilot_20261218T114758+0100/status.json; report reports/coffee_sft_pilot_2026-12-18.md; immutable plan and copied supervisor/exporter/verifier sources saved. Simulator collection is pending; no model inference, training, original baseline edits, custom-runner changes, commit or push.

- [2026-12-18T11:49:05+01:00] Coffee SFT pilot post-launch checks: detached supervisor PID246471 alive, first new episode running in official simulator. Existing bootstrap export passed actual frozen-parser round trip for all39 action-only targets, empty memory/plan parsing, media-token counts and PIL verification of38 unique content-addressed PNGs; evidence /data/5pourghe/vlm-household-agents/results/coffee_sft_pilot_20261218T114758+0100/bootstrap_export_validation.json. All13 focused coffee tests pass; git diff --check passes. Background collection remains pending. Official Qwen dataset schema checked at https://github.com/QwenLM/Qwen3-VL/blob/main/qwen-vl-finetune/README.md. No trainer integration or training performed. Automatic completion notification cannot be created with the currently available tools (automation peek/update only); background job saves final report/status/progress for the next update.

- [2026-12-18T11:58:38+01:00] User requested coffee data-pilot update. Checked detached supervisor246471 alive, current first new episode coffee_01/FloorPlan7/dirty mug/parentseed2026121801. Native generation complete; repair complete with49/49 successful actions, all original goals and actual coffee consumption independently verified in repair audit. Adapter-disabled final replay is actively progressing and has not finalized. Thus0/18 new episodes accepted/rejected yet; existing bootstrap remains1 episode/39 training examples, validation/development_test empty. Native generation and repair each took about4.7 minutes; full18-case sequential batch may take several hours, with variable per-case runtime. No replay/teacher success is treated as Qwen improvement; no inference/training. Job: /data/5pourghe/vlm-household-agents/results/coffee_sft_pilot_20261218T114758+0100/status.json. No collector settings, retries or code changed.

- [2026-12-18T14:41:48+01:00] Background coffee data pilot finalized: completed; accepted 18/18 new episodes. Exact failures and split counts: /data/5pourghe/vlm-household-agents/results/coffee_sft_pilot_20261218T114758+0100/status.json; report reports/coffee_sft_pilot_2026-12-18.md. Only independently verified full demonstrations exported. No training or model inference.

- [2026-12-18T15:59:35+01:00] User requested final coffee collection update. Job completed2026-12-18T14:41:48+01:00 (about2h54m), all18/18 scheduled new episodes accepted and0 rejected, no outcome-based retries. Rechecked all19 episode acceptance records including prior bootstrap: original goals/actual coffee consumption/adapter-disabled replay/no rejected actions/source integrity/native budgets pass. Dataset contains19 coffee demonstrations and636 supervised action decisions: train13 episodes/450 decisions; validation3/96; development_test3/90. Rechecked all636 exact pre-action prompts and scene membership plus623 unique exported image SHA256s; all pass. Evidence /data/5pourghe/vlm-household-agents/results/coffee_sft_pilot_20261218T114758+0100/completion_audit.json; report reports/coffee_sft_pilot_2026-12-18.md. These are one task family across6 previously exposed kitchens and3 starting conditions, not18 task families or a Qwen success score. No model inference, training, weights changes or new simulator runs. Training-loader/tokenizer validation and training remain pending.

- [2026-12-18T16:05:26+01:00] User authorized Qwen training-loader validation only. Installed shared benchmark environment already has torch2.9.1/torchvision0.24.1/transformers4.57.1/tokenizers0.22.1/qwen-vl-utils0.0.14; no packages changed. Downloaded11.6MB official Qwen loader source and Qwen3-VL-8B-Instruct tokenizer/processor metadata into isolated /data/5pourghe/vlm-household-agents/results/coffee_loader_validation_20261218T160300+0100, without weights. Pinned upstream commit96588727e44c78b25ba03ea03b8e12f7e64fd0da and processor revision0c351dd01ed87e9c1b53cbc748cba10e6187ff3b; URL/SHA256 manifest saved. Added scripts/validate_coffee_training_loader.py to exercise every sample through actual official dataset item_fn without fallback substitution, image processing/chat template, exact action-only label masks, RoPE position IDs and actual2-example collator batches on CPU. Candidate training settings8192 context/unpacked/pixel min12544 max451584 explicitly declared; test shorter512/4096 plus16384 contexts for lost labels. Validation pending. No model weights, training, inference, GPU allocation, baseline/source environment changes or package installs.

- [2026-12-18T16:07:21+01:00] Official Qwen training-loader validation finalized: passed; validated 636 examples, 318 actual batches. Pinned upstream/processor metadata and details /data/5pourghe/vlm-household-agents/results/coffee_loader_validation_20261218T160300+0100/result.json; report reports/coffee_training_loader_validation_2026-12-18.md. Context checks {"512": {"truncated_examples": 636, "lost_all_action_labels": 636, "partial_action_labels": 0}, "4096": {"truncated_examples": 636, "lost_all_action_labels": 636, "partial_action_labels": 0}, "8192": {"truncated_examples": 0, "lost_all_action_labels": 0, "partial_action_labels": 0}, "16384": {"truncated_examples": 0, "lost_all_action_labels": 0, "partial_action_labels": 0}}. No model weights loaded, training, optimizer, forward pass, GPU allocation, baseline edits, commit or push.

- [2026-12-18T16:08:04+01:00] Qwen loader validation final audit: PASSED all636/636 examples (450 train,96 validation,90 development_test) through pinned real official loader/item_fn, AutoProcessor and318 two-example padded collator batches, completed109.1seconds onCPU. Image order/grid/patch counts, exact assistant-action-plus-terminator labels, all prompt/image masking, finite pixels, RoPE position IDs and padding all pass. Measured lengths5534–6672 tokens. Both512/4096 token budgets would remove all action targets in636/636 examples;8192 and16384 truncate none. Saved candidate8192/unpacked training-data config including explicit pixel min12544/max451584, patch16/merge2; this changes no frozen inference settings. Five focused validator tests and git diff --check pass. All636 detailed records, input JSON/source hashes unchanged. Report reports/coffee_training_loader_validation_2026-12-18.md; result /data/5pourghe/vlm-household-agents/results/coffee_loader_validation_20261218T160300+0100/result.json. No model weights downloaded/loaded, model inference/forward/backward, training, GPU memory test, original baseline change, commit or push. A trainable checkpoint and resource/training smoke test remain pending.

- [2026-12-18T16:19:26+01:00] User authorized actual training process, smoke test, pilot and controlled comparison, with background execution. Isolated job /data/5pourghe/vlm-household-agents/results/coffee_qlora_20261218T161457+0100; separate venv inherits existing torch2.9.1/transformers4.57.1 read-only and adds only peft0.17.1/bitsandbytes0.48.2 locally. Pinned Qwen3-VL-8B-Instruct revision0c351dd01ed87e9c1b53cbc748cba10e6187ff3b checkpoint downloaded (~17.5GB) and all four original LFS SHA256/size checks passed; frozen Ollama baseline/store unchanged. Declared experiment plan before training: NF4 BF16 compute, language attention LoRA rank8/alpha16/dropout0.05, frozen vision, full8192 context and two-image inputs, max451584 pixels, non-reentrant checkpointing, batch1,20-step smoke, then fresh-adapter one-epoch450-example pilot with accumulation4 and validation96 before/after; held-out development tasks only for final controlled HF NF4 base-vs-adapter comparison. Sparse action-position logits avoid allocating vocabulary logits for masked prompt tokens; four focused tests on a real tiny Qwen3VL show exact loss/gradient equivalence with standard full masked causal loss, and reject invalid targets/batches. Started detached smoke PID259378; GPU fit/result pending. New scripts coffee_training_common.py,train_coffee_qlora.py,download_coffee_checkpoint.py and tests/test_coffee_qlora.py. No context/image reduction or split changes on failure. No custom simulator action loop, original source change, commit or push.

- [2026-12-18T16:22:03+01:00] First QLoRA smoke FAILED before first optimizer update: checkpoint loaded at7.26GB allocated, worst6672-token forward requested another314MiB with264MiB free (about10.90GiB allocated). Failure retained in /data/5pourghe/vlm-household-agents/results/coffee_qlora_20261218T161457+0100/smoke/result.json and smoke.log; no trained adapter produced. Added exact token-independent language-MLP chunking512 plus pinned-CPU saved activation offload; full prompt/two images/8192 limit/vision resolution/objective unchanged. Five focused tiny-Qwen tests now pass, including loss and gradient equivalence for chunked MLP versus monolithic reference. Explicit separate attempt smoke_memory_offload launched PID259725, immutable source copies retained under source_memory_offload; original experiment plan saved as experiment_plan_attempt_01.json.59GiB host RAM available. Pending GPU-fit/gradient/update/reload tests; no success or Qwen improvement claim. No automated context/image/split fallback.

- [2026-12-18T16:27:03+01:00] Memory-offload smoke has begun real training updates with finite loss/nonzero gradients; first4 updates observed, peak9.82GB GPU allocation versus initial OOM. Queued gated detached supervisor PID260012, /data/5pourghe/vlm-household-agents/results/coffee_qlora_20261218T161457+0100/status.json, to adopt existing20-step smoke, require exact adapter tensor save/reload plus valid training-only action probes, then start a FRESH-adapter one-epoch pilot (450 samples/113 updates) and only on success run three paired development-task rollouts through copied official runner. Both evaluation arms use identical HF NF4 base weights/runtime/resize/greedy action-prefill and action-only no-memory convention; this is not frozen Ollama GGUF score reproduction. API cache split reconstructed into training one-user format; all636 normalized prompts round-trip exactly. Evaluation includes matched initial image/pose checks, alternating arm order, actual-coffee audit and original full cleanup/storage goals, no teacher repair during model rollouts. New scripts evaluate_coffee_qlora.py and run_coffee_qlora.py; frozen pipeline/source/data hashes recorded. Five training-loss/chunking tests, syntax checks and git diff --check pass. Background report/status/progress finalize automatically. Training and evaluation final results remain pending. No split/context/image reduction, original baseline changes, commit or push.

- [2026-12-18T16:28:16+01:00] Post-launch check: supervisor260012 alive, memory-offload smoke staterunning, 15/20 real optimizer updates so far with finite loss/nonzero gradients; peak GPU allocated 9884062720 bytes. Automatic fresh pilot and controlled official evaluation remain gated on full smoke/reload success. Full run may take several hours; report/status update unattended. No final task-improvement claim.

- [2026-12-18T16:30:14+01:00] Background coffee QLoRA pipeline finalized: failed, phase smoke_memory_offload. Smoke/pilot/official controlled-comparison evidence: /data/5pourghe/vlm-household-agents/results/coffee_qlora_20261218T161457+0100/status.json; report reports/coffee_qlora_training_2026-12-18.md. First OOM attempt retained. No task improvement assumed from loss; no frozen baseline changes, commit or push.

- [2026-12-18T16:51:28+01:00] User requested training update. Full20/20 memory-offload smoke updates completed at16:30:03, 288 adapter tensors changed, last training loss0.002994, finite gradient norm0.18976, peak9.884GB allocated. Adapter save and exact in-memory tensor reload completed, but subsequent inference probe FAILED: vision LayerNorm has FP32 normalization weights with BF16 activations outside autocast (RuntimeError expected BFloat16 found Float). Supervisor correctly stopped at16:30:14; full450-example pilot and task comparison never started. Preserved original results/source/status/report. Added BF16 CUDA autocast around generation, matching successful training/validation precision; added optional explicit adapter path for checkpoint-only recovery. New recover_coffee_smoke.py loads the EXISTING20-update adapter, verifies tensor reload and three training-only action probes without new optimizer updates. Separate immutable source_precision_recovery and detached recovery PID260537; status /data/5pourghe/vlm-household-agents/results/coffee_qlora_20261218T161457+0100/status.json. No retraining or held-out test access, dataset/context/image changes, baseline edits, commit or push. Recovery and continuation pending.

- [2026-12-18T16:53:22+01:00] Inference precision recovery PASSED: existing20-update smoke adapter reloaded with exact tensor equality; three real training-only generation probes valid (FIND Mug, FIND Cabinet, PUT Cabinet). Saved adapter SHA256 unchanged4052f574d617b2f133543df37acdb3e5f4db47146f37f2561f0921a6992b6f7b; zero new optimizer updates. Five focused loss/chunking tests and git diff --check pass. Earlier failed source/result/status/report retained. Created immutable source_precision_continuation and new manifest; restarted gated detached supervisor PID260786 with explicit recovered-smoke evidence. Full pilot now queued/running from FRESH base+adapter,450 training samples/113 updates,96 validation examples before/after; final three matched development-task comparisons only after pilot/reload success. No data/context/resolution change or task success claim. Live /data/5pourghe/vlm-household-agents/results/coffee_qlora_20261218T161457+0100/status.json; report reports/coffee_qlora_training_2026-12-18.md.

- [2026-12-18T18:29:05+01:00] User requested training update. Supervisor260786 and pilot running normally; completed160/450 training examples (35.6%),40/113 optimizer updates. Latest training loss0.241577, gradient norm2.508231, all finite; peak allocated9885747200bytes. Initial validation action-token NLL4.085247; post-training validation and official paired task comparisons not started. Recent32-example throughput implies roughly1.9hours of training remaining, followed by validation/reload and comparison; estimate only. No further errors observed, settings/code unchanged; continues in background. Report reports/coffee_qlora_training_2026-12-18.md; job /data/5pourghe/vlm-household-agents/results/coffee_qlora_20261218T161457+0100/status.json. No task improvement claim from training loss.

- [2026-12-18T21:02:26+01:00] Background coffee QLoRA pipeline finalized: failed, phase evaluation. Smoke/pilot/official controlled-comparison evidence: /data/5pourghe/vlm-household-agents/results/coffee_qlora_20261218T161457+0100/status.json; report reports/coffee_qlora_training_2026-12-18.md. First OOM attempt retained. No task improvement assumed from loss; no frozen baseline changes, commit or push.

- [2026-12-18T22:29:00+01:00] User requested training update. Full pilot PASSED450/450 examples and113/113 updates, completed20:57:26; validation action-token NLL4.085247 ->0.102908, adapter reload/generation probes passed. Pipeline stopped in evaluation at21:02:26 because summarize filtered by literal folder name and missed the official underscore-prefixed failed episode. Existing first base episode is a valid failed12-action rollout with no DRINK actions; preserve/reuse it without outcome-selected rerun. Fixed result lookup by serialized task identity and added independent DRINK context auditing on the actual manual-action path (generated do_drink hook alone missed model execution). Two focused evaluator identity tests passed; syntax checks passed. Preserved original status/report/source/evaluation.log; immutable source_evaluation_recovery and manifest saved. Resumed evaluation ONLY in detached supervisor PID266416; uses existing trained adapter unchanged, zero new optimizer updates, same three tasks/config/runtime and alternating arm order. No claim of task improvement yet. Live results/coffee_qlora_20261218T161457+0100/status.json; recovery log evaluation_recovery.log.

- [2026-12-18T22:38:44+01:00] User requested live evaluation status. Confirmed recovery supervisor266416 and evaluator266418 alive; no supervisor exception. First base episode remains completed/retained (12 decisions, task failure). First adapter episode coffee_16 actively running:23 actions saved at22:38:08, fresh model inference at22:38:28 (FIND Mug). No complete base/adapter task pair yet; training remains finished and no new optimizer updates. Comparison is still in progress, not a final model-performance result. No settings/code or episode changes.

- [2026-12-18T23:38:14+01:00] Evaluation-only coffee QLoRA recovery finalized: completed. Training adapter unchanged=True; zero new optimizer updates. Evidence: /data/5pourghe/vlm-household-agents/results/coffee_qlora_20261218T161457+0100/status.json and evaluation/comparison.json; earlier failed episode retained/reused. No task improvement assumed before complete pairs; frozen baseline untouched.

- [2026-12-20T12:52:19+01:00] User requested final update. Confirmed evaluation recovery COMPLETED2026-12-18T23:38:14+01:00; all6 saved plans agree with reported episode pass/action counts and all3 pairs have matching initial screenshot hashes/poses. Matched HF NF4 base full-task success0/3 versus trained adapter2/3: dirty-mug both fail (12/79 actions), empty-mug base fail/adapter pass (23/24), prefilled-coffee base fail/adapter pass (33/16). Actual coffee consumed base1/3 versus adapter2/3. Adapter passes include original cleaning/storage/appliance goals, not just drinking. Frozen-source/evaluation-source/adapter unchanged flags pass; no new optimizer updates during recovery. This is a positive small development-pilot result in one previously exposed kitchen, not broad generalization or a reproduction of archived Ollama scores. Evidence: results/coffee_qlora_20261218T161457+0100/evaluation/comparison.json and status.json; report reports/coffee_qlora_training_2026-12-18.md. No new experiment, inference, training or code change.

- [2026-12-20T13:01:07+01:00] User asked whether agent can perform the proposed offline dirty-mug review; completed it. First invalid decision3 DRINK of empty mug, later machine-on rejected for dirtiness. Adapter recovered and successfully cleaned at20, then stored at26 before any successful brewing/drinking; repeated washing/storage until79/Max_Steps, final goals all satisfied except Drink Coffee.64 actions succeeded,15 rejected (12 visibility); no invalid-response actions. All79 exact prompt/current/previous-image/response tuples matched actual inference API logs, and failed DRINK remained in live history through final decision. Training audit:450 decisions across13 episodes, five dirty-mug demos with correct initial-clean->brew->drink sequences, but0 live training histories with failed actions (static prompt examples do include generic failures). Diagnosed behavioral phase-selection/recovery failure; proposed local wash/store imitation and recovery-distribution shift remain hypotheses, not causal proof. Recommend separately verified recovery continuations on training setups and fresh fixed evaluation, not blind additional epochs or relabeling failed downstream images. Report reports/coffee_dirty_mug_failure_2026-12-20.md; structured evidence /data/5pourghe/vlm-household-agents/results/coffee_dirty_mug_analysis_20261220T130107+0100/analysis.json. No inference/simulator/training/weights changes.

- [2026-12-20T13:18:40+01:00] User authorized the next data step. Implemented separate expected-error recovery collection/export gates in scripts/coffee_recovery.py and collect_coffee_recovery.py, with opt-in verifier support. Fixed six variants of two already verified dirty-mug training starts (FloorPlan7/12, original seeds): empty-drink rejection, dirty-brew rejection, combined prefix. Planned errors and their setup actions are context only; only successful post-error actions can become targets. Acceptance requires both teacher continuation and independent repair-disabled replay, exact declared failures with physical/error evidence, no unexpected rejected actions, actual coffee consumption, all original cleanup/storage goals, parser/image checks and original native action budget. Regular zero-error demo acceptance remains strict. Focused coffee checks:20 passed,5 optional training-runtime tests skipped; syntax and plan construction passed. Collection execution and outcomes pending. No new training/model inference, evaluation scene changes, original dataset/weight/baseline edits or outcome-selected retries.

- [2026-12-20T13:20:30+01:00] Launched detached fixed recovery collection PID289543 at13:18:43+01:00, results/coffee_recovery_20261220T134500+0100 (directory label differs from actual launch time; launch.json records it). First live official repair run observed the exact planned empty-mug DRINK rejection at decision3, with error "not filled with liquid", then successful navigation/handling actions continuing native sink preparation; no unexpected action rejection so far. Full coffee completion and independent replay remain pending; do not infer acceptance from these early actions. Six recovery-specific tests pass, including fixture proving rejected/error-inducing actions are excluded and exact successful post-error target exported; previous teacher/SFT checks pass. Live status/report and automatic final progress update configured. No new training or model inference.

- [2026-12-20T14:08:45+01:00] Background recovery collection finalized: completed; accepted 6/6 fixed variants of two training starts; exported 253 successful post-error actions. Failures preserved, no outcome-selected retries. Evidence /data/5pourghe/vlm-household-agents/results/coffee_recovery_20261220T134500+0100/status.json; report reports/coffee_recovery_collection_2026-12-20.md. This verifies teacher data collection, not trained-agent improvement. No model inference, training, original dataset or frozen baseline changes.

- [2026-12-20T19:46:56+01:00] User requested update. Confirmed recovery supervisor finished2026-12-20T14:08:45+01:00 and is no longer running. All6/6 scheduled variants accepted with no outcome-selected retry; all12 teacher/replay phase audits complete, actual coffee consumption and full original cleanup/storage goals independently confirmed. All declared errors matched and no unexpected rejected actions; original action-budget/source-integrity checks pass. Rechecked253 exported targets against replay actions: all successful, no scheduled-error/setup target included; exported image hashes match provenance. Six variants cover two training starts, not six unseen tasks. Report reports/coffee_recovery_collection_2026-12-20.md; data results/coffee_recovery_20261220T134500+0100/dataset/train.json. This completes recovery-data collection only: no new model training/inference and no evidence yet of improved trained-agent recovery.

- [2026-12-20T19:57:12+01:00] User authorized recovery-example model training and background execution. Prepared isolated fixed continuation protocol: reload exact prior450-example adapter tensors with a fresh optimizer; mix original450 and verified recovery253 training examples (703 total), unchanged96 validation/90 development examples, one epoch176 accumulated updates, learning rate5e-5, seed20261220. Same pinned HF checkpoint/NF4 BF16/frozen vision/rank8/full8192 context/image settings and CPU activation-offload/MLP512 strategy. Strict loader validation then separate3-update training-only smoke gates the full continuation, which restarts from the parent (not smoke); exact save/reload checks and fresh matched official previous-vs-recovery adapter evaluation on the three fixed development tasks follow automatically. No teacher repair in model evaluation and no outcome-selected retry. Added optional exact adapter continuation, declared learning-rate/smoke controls, strict inference-arm selection and independent recovery-training supervisor/report. Six real tiny-Qwen loss/gradient/continuation tests, three evaluator tests and five label-span checks passed; syntax and diff checks pass. Launch and measured GPU fit/training outcomes pending. Previous adapters/datasets/frozen baseline will be preserved.

- [2026-12-20T19:57:32+01:00] Recovery training background pipeline entered loader; fixed703-example continuation/previous-vs-recovery comparison. Live /data/5pourghe/vlm-household-agents/results/coffee_recovery_training_20261220T195716+0100/status.json.

- [2026-12-20T19:58:04+01:00] Detached recovery training pipeline launched PID298489 at19:57:32+01:00, results/coffee_recovery_training_20261220T195716+0100. All four pinned HF model shard size/SHA256 checks passed again before launch; separate mixed703/validation96/development90 dataset and exact parent-adapter copy created with source/data/input preservation manifests. Official loader is running; actual optimizer updates remain gated on full loader acceptance and then a3-update smoke with exact reload/generation probes. Supervisor proceeds automatically to176-update full continuation and six matched previous/new adapter task rollouts, writing phase results, report reports/coffee_recovery_training_2026-12-20.md, status.json and final progress outcome. No completed-training or improvement claim yet.

- [2026-12-20T19:59:22+01:00] Official Qwen training-loader validation finalized: passed; validated 889 examples, 445 actual batches. Pinned upstream/processor metadata and details /data/5pourghe/vlm-household-agents/results/coffee_recovery_training_20261220T195716+0100/loader/result.json; report /data/5pourghe/vlm-household-agents/reports/coffee_recovery_loader_validation_2026-12-20.md. Context checks {"512": {"truncated_examples": 889, "lost_all_action_labels": 889, "partial_action_labels": 0}, "4096": {"truncated_examples": 889, "lost_all_action_labels": 889, "partial_action_labels": 0}, "8192": {"truncated_examples": 0, "lost_all_action_labels": 0, "partial_action_labels": 0}, "16384": {"truncated_examples": 0, "lost_all_action_labels": 0, "partial_action_labels": 0}}. No model weights loaded, training, optimizer, forward pass, GPU allocation, baseline edits, commit or push.

- [2026-12-20T19:59:32+01:00] Recovery training background pipeline entered smoke; fixed703-example continuation/previous-vs-recovery comparison. Live /data/5pourghe/vlm-household-agents/results/coffee_recovery_training_20261220T195716+0100/status.json.

- [2026-12-20T20:01:42+01:00] Recovery training background pipeline entered pilot; fixed703-example continuation/previous-vs-recovery comparison. Live /data/5pourghe/vlm-household-agents/results/coffee_recovery_training_20261220T195716+0100/status.json.

- [2026-12-20T20:02:32+01:00] Recovery training launch verification: strict official loader PASSED all889 examples (703train/96validation/90development), max training6712 tokens, zero8192-context truncations. Separate smoke PASSED3/3 real optimizer updates with finite loss/nonzero gradients, peak9833626624 GPU bytes; exact adapter save/reload and three valid action probes passed. Parent adapter checksum remains unchanged in original and starting copy. Supervisor PID298489 alive in full pilot phase (baseline validation/loading initially0/176 full updates); continuation starts again from the parent, excluding smoke updates. Automatic full continuation, final checks and fresh previous/new three-task comparison remain running/pending. Summary/status reports/coffee_recovery_training_2026-12-20.md and results/coffee_recovery_training_20261220T195716+0100/status.json finalize unattended. No full-task improvement claimed yet; completion summary will be saved automatically.

- [2026-12-20T20:46:53+01:00] User requested live recovery-training update. Confirmed supervisor298489 and pilot298801 alive, GPU active; pilot running32/703 examples (4.6%), 8/176 optimizer updates. All8 recorded update losses/gradients finite and gradients nonzero; peak GPU allocated9881328640 bytes, no recorded failure. Initial full96-example validation completed with action-token NLL0.102908137 matching the parent adapter; initial validation accounts for the long interval before first training metrics. Recent update pace estimates about4.5 hours for remaining optimizer updates, excluding final validation/reload probes and task evaluation. Automatic previous-vs-recovery three-task comparison has not started; task improvement remains untested. Live results/coffee_recovery_training_20261220T195716+0100/status.json; report reports/coffee_recovery_training_2026-12-20.md. No restart/settings changes/new experiment.

- [2026-12-20T21:16:40+01:00] User requested live recovery-training update. Supervisor298489 and pilot298801 remain alive; GPU100% utilization at check. Pilot108/703 examples (15.4%), 27/176 optimizer updates. All27 recorded update losses/gradients finite and gradients nonzero; no recorded failure or restart. Recent pace estimates4.0 hours of remaining optimizer updates, excluding final validation/reload and matched three-task comparison. Evaluation has not started; task improvement remains untested. Live results/coffee_recovery_training_20261220T195716+0100/status.json; report reports/coffee_recovery_training_2026-12-20.md. No settings/source changes.

- [2026-12-21T01:43:01+01:00] Recovery training background pipeline entered evaluation; fixed703-example continuation/previous-vs-recovery comparison. Live /data/5pourghe/vlm-household-agents/results/coffee_recovery_training_20261220T195716+0100/status.json.

- [2026-12-21T03:10:01+01:00] Recovery adapter training pipeline finalized: completed, phase finished; fresh matched previous/recovery adapter task totals {'hf_nf4_previous_adapter': 2, 'hf_nf4_recovery_adapter': 2}. Integrity {'source_sha256': True, 'dataset_sha256': True, 'preserved_input_sha256': True, 'experiment_plan_unchanged': True}. Evidence /data/5pourghe/vlm-household-agents/results/coffee_recovery_training_20261220T195716+0100/status.json and reports/coffee_recovery_training_2026-12-20.md. Prior adapter/datasets/base/frozen baseline preserved. Fixed final checkpoint, no outcome-selected retry; task improvement assessed only from complete task comparisons.

- [2026-12-21T13:19:33+01:00] User requested final recovery-training update. Pipeline completed2026-12-21T03:10:01+01:00; training703/703 examples,176/176 updates, all176 losses/gradients finite/nonzero; exact save/reload and valid-action probes passed. Validation NLL0.102908137 ->0.099433198. Recomputed all six saved episode summaries from raw plans/audits: previous2/3 versus recovery2/3, all3 starting images/poses matched. Dirty mug improves fail79actions/15rejections ->pass39/2 with actual coffee and full cleanup/storage; empty regresses pass24/2 ->fail45/18 with no coffee and mug not stored; prefilled coffee remains pass16/0 in both. New empty run drinks empty at3 then loops SaltShaker/Fridge handling; cause not proven. Overall success did not improve; do not promote as an overall better adapter. Saved/parent adapter hashes agree; pipeline source/data/preserved-input/plan integrity flags true; processes stopped and GPU idle. First offline recheck differed only in relative/absolute artifact-path strings; normalized paths and all outcomes agree. Final interpretation added to reports/coffee_recovery_training_2026-12-20.md and job report.md. No new training/evaluation/retry; recommend offline regression review before another training change.

- [2026-12-21T13:26:32+01:00] User asked the next step. Brief offline empty-mug comparison confirms identical clean/empty initial Mug and identical first3 actions in both models, including rejected empty DRINK at3. First action divergence at4: previous PUT CoffeeMachine (visibility rejection) then FIND CoffeeMachine and successful brewing/drinking; recovery model FIND SinkBasin then rejected machine PUT, later SaltShaker/Fridge loop. New recovery corpus covers only dirty-mug starts, so inappropriate transfer of dirty-mug recovery to a clean mug is a plausible hypothesis, not a proven cause. Recommend next exact prompt/image/state and training-coverage review at this branch, followed conditionally by independently verified clean-empty recovery continuations on training scenes, then a small fixed retraining protocol and matched retention/broader predeclared task checks. Preserve both adapters; no new recording/training/evaluation started.

- [2026-12-21T13:38:05+01:00] User authorized doing needed regression correction and summary. Parallel offline audits confirm exact identical decision4 inputs, full69 API-event matches and absent clean-empty live supervised branch; report reports/coffee_empty_mug_regression_2026-12-21.md. Fixed next intent before outcomes: four clean-empty failed-DRINK recovery variants in trainingFloorPlan7/12/13/14; strict replay/full-goal acceptance. Then latest-adapter continuation atLR1e-5, original450 plus matched counts of early clean/dirty recovery targets (first8 at most, stop at actual coffee consumption), full inputs retained, one pass. Expanded fixed six-task, three-adapter comparison includes oldFloorPlan28 trio plus dirty19/empty26/prefilled3, with prior exposure disclosed and original budgets. Intent and immutable task refs /data/5pourghe/vlm-household-agents/results/coffee_balanced_recovery_20261221T133805+0100/intent_plan.json. Existing adapters/datasets/source preserved; no iterative outcome-selected training.

- [2026-12-21T13:43:14+01:00] Authorized correction pipeline implemented and detached: collectorPID313668 and gated supervisorPID314468, results/coffee_balanced_recovery_20261221T133805+0100/status.json. Audit report reports/coffee_empty_mug_regression_2026-12-21.md verifies69/69 inference tuples and exact firstbranch input identity; cleanliness absent live text remains an observability limitation. New clean-empty condition export checks actual held clean/empty state; old strict failure/source/budget gates retained. First live clean continuation physically drank coffee atdecision9 after expected rejected drink3, with independent replay/fullcleanup acceptance still pending. Deterministic builder uses all450 original samples plus equalN clean/dirty first8 action windows through actual coffee DRINK, preserving complete prompts/images, byte-identical val/dev; all old636 examples and6 dirty exports checked against raw evidence. Latest adapter parent, LR1e-5, one pass, no outcome tuning. Added optional3-adapter/6-task official inference comparison, explicit task hashes, all-arm start matching and traded-failure rejection; archived stripped plans keep absent steps key/stored original counts. Focused suite38 passed,6 optional training-runtime tests skipped; syntax/diff checks passed. Immutable source snapshot and intent fixed before collection outcomes. Automatic gates:4/4 independent recordings, loader,3-update smoke/reload, full train,18 fresh official model episodes, suite summary/outcome and final progress append. No new model training yet; no improvement claim. Report reports/coffee_balanced_recovery_2026-12-21.md.

- [2026-12-21T13:44:57+01:00] First new clean-empty variant accepted after full teacher continuation and independent replay:29 actions each, exact expected empty DRINK rejection3, actual coffee DRINK9, all final cleanup/storage goals pass, no unexpected rejected actions, original budget/source integrity pass. Exported26 successful post-error actions; immutable pipeline builder revalidated raw evidence and selects6 full-input early targets (4..9) through coffee consumption. Remaining3 variants running under collector313668; supervisor314468 alive and will gate all subsequent stages on4/4 acceptance. No candidate training or performance result yet. Reports/coffee_balanced_recovery_2026-12-21.md and progress finalize automatically; all existing adapters preserved.

- [2026-12-21T14:07:06+01:00] Background recovery collection finalized: completed; accepted 4/4 fixed variants of 4 training starts; exported 134 successful post-error actions. Failures preserved, no outcome-selected retries. Evidence /data/5pourghe/vlm-household-agents/results/coffee_balanced_recovery_20261221T133805+0100/collection/status.json; report /data/5pourghe/vlm-household-agents/reports/coffee_clean_empty_collection_2026-12-21.md. This verifies teacher data collection, not trained-agent improvement. No model inference, training, original dataset or frozen baseline changes.

- [2026-12-21T14:07:31+01:00] Balanced recovery pipeline entered loader; /data/5pourghe/vlm-household-agents/results/coffee_balanced_recovery_20261221T133805+0100/status.json.

- [2026-12-21T14:08:54+01:00] Official Qwen training-loader validation finalized: passed; validated 682 examples, 341 actual batches. Pinned upstream/processor metadata and details /data/5pourghe/vlm-household-agents/results/coffee_balanced_recovery_20261221T133805+0100/loader/result.json; report /data/5pourghe/vlm-household-agents/reports/coffee_balanced_loader_validation_2026-12-21.md. Context checks {"512": {"truncated_examples": 682, "lost_all_action_labels": 682, "partial_action_labels": 0}, "4096": {"truncated_examples": 682, "lost_all_action_labels": 682, "partial_action_labels": 0}, "8192": {"truncated_examples": 0, "lost_all_action_labels": 0, "partial_action_labels": 0}, "16384": {"truncated_examples": 0, "lost_all_action_labels": 0, "partial_action_labels": 0}}. No model weights loaded, training, optimizer, forward pass, GPU allocation, baseline edits, commit or push.

- [2026-12-21T14:09:01+01:00] Balanced recovery pipeline entered smoke; /data/5pourghe/vlm-household-agents/results/coffee_balanced_recovery_20261221T133805+0100/status.json.

- [2026-12-21T14:11:12+01:00] Balanced recovery pipeline entered pilot; /data/5pourghe/vlm-household-agents/results/coffee_balanced_recovery_20261221T133805+0100/status.json.

- [2026-12-21T14:31:07+01:00] User requested live balanced-correction update. All4 clean-empty teacher continuations and independent replays accepted,134 successful post-error actions exported. Fixed early-window selection yields23 clean and23 dirty targets plus450 originals (496train/96validation/90development). Strict loader passed682 total examples with zero8192-context truncations;3-update smoke/reload/action probes passed, finite losses and nonzero gradients. Supervisor314468 and pilot315624 alive, GPU active (39% utilization at check). Main pilot is currently in initial96-example validation before full training updates (0/124 so far); no reported failure. This validation stage previously required about30minutes; not interpreting the lack of optimizer metrics as a completed or failed run. Full training, final validation/reload and18 matched six-task/three-adapter model episodes remain pending. No new settings/restarts or improvement claim. Report reports/coffee_balanced_recovery_2026-12-21.md; results/coffee_balanced_recovery_20261221T133805+0100/status.json.

- [2026-12-21T14:32:14+01:00] User requested duration estimate. Live phasepilot, 0/124 updates. Using prior median accumulated-update interval plus measured validation overhead gives about4.0h remaining training/checks; previous6-episode comparison took87.0min, simple18-episode scaling about4.3h. Central total estimate8.4h remaining; disclose rough7–10h planning range because additional setups can finish or loop for different action counts. No completion deadline or improvement guarantee. No settings changes/restarts.

- [2026-12-21T18:33:49+01:00] Balanced recovery pipeline entered evaluation; /data/5pourghe/vlm-household-agents/results/coffee_balanced_recovery_20261221T133805+0100/status.json.

- [2026-12-21T23:10:15+01:00] Balanced recovery pipeline finalized failed, phaseevaluation; outcome not available; integrity{'source_sha256': True, 'preserved_input_sha256': True, 'intent_unchanged': True, 'dataset_unchanged': True, 'experiment_plan_unchanged': True}. Report reports/coffee_balanced_recovery_2026-12-21.md; /data/5pourghe/vlm-household-agents/results/coffee_balanced_recovery_20261221T133805+0100/status.json. All attempts preserved; no automatic replacement/retry or broad improvement claim.

- [2026-12-22T12:23:45+01:00] User requested overnight update. Balanced training PASSED496/496 examples,124/124 updates, exact reload/action probes; validation NLL0.099433198 ->0.092117977. Evaluation stopped2026-12-21T23:10:15 after15 completed rollouts at strict initial-image gate onextra_empty26. Rechecked raw results: original28 trio all adapters2/3; balanced recovers empty23steps/1rejection but regressesdirty37/14, prefilled remains16/0. Additionaldirty19 balanced passes58/3 while both anchors fail fulltask. Floor26 all3 fail fulltask; balanced RGB differs in247239/3145728 channels by at most1 despite identical saved agent/inventory/object/goal metadata, so this triplet remains excluded as unmatched rather than relaxing equality. Finalprefilled3 triplet not yet run. Implemented resume-only mismatch accounting retaining strict default, excluded unmatched matched_totals,10 evaluator tests pass. Separate completion supervisor will preserve prior status/logs/source/15raw episodes and run only remaining3 planned episodes; no retraining or outcome-selected rerun. Full six-task strict comparison cannot be claimed valid while any starts differ.

- [2026-12-22T12:24:52+01:00] Evaluation-only completion launched and confirmed alive: supervisor331671, child331672. Uses unchanged balanced adapter SHA9af20b5e1550d75964f6174f7e47fc1b70eddc0aa6b6333ff429dc9c88ef8813; zero new optimizer updates. Frozen source_evaluation_completion and manifests preserve all15 completed raw episode files plus prior failed status/report/logs under before_evaluation_completion. Strict matching default remains unchanged; resume records/excludes mismatches, then runs only3 unexecuted prefilled3 arms from the original intent. Current original-task outcomes remain balanced2/3 (dirtyfail, emptypass, prefilledpass); broader final summary still pending. Live reports/coffee_balanced_recovery_2026-12-21.md and results/coffee_balanced_recovery_20261221T133805+0100/status.json finalize automatically. No outcome-selected episode rerun or model retraining.

- [2026-12-22T12:37:08+01:00] User authorized implementing a fix. Offline dirty28 audit (reports/coffee_dirty_balanced_failure_2026-12-22.md) verifies76/76 exact inference tuples; first divergence10 had identical inputs, balanced later CLEAN19 succeeds then stores mug26 without coffee. Saved observations explicitly report dirty Mug but actual full prompt omits it; current dirt/liquid and confirmed coffee-consumption summary absent. Images/history still contain clues, so omission is not proven sole cause. Implemented separate observation-only CoffeeTaskState: visible/held semantic properties, explicitly stale cache, actual held-coffee DRINK-to-empty confirmation and same-mug successful post-drink clean verification (handles faucet auto-cleaning); no hidden locations/goals, scripted actions, budgets or success overrides. Added isolated pinned-source patch to copied official v2 Player/prompt hooks, perdecision/perstep evidence, no archived-source change. Same balanced model weights will be compared frozen_v2 vs observed_state on original3, then conditional3 extras only if enhanced3/3; strict primary starts, predeclared unmatched-extra exclusion, no training or outcome-selected retry. Existing evaluation-only completion retains GPU priority.42 focused checks pass (19state,10patch,12evaluator,1gate), syntax checks pass. Runtime solution remains untested until actual model rollouts.

- [2026-12-22T12:38:10+01:00] Observed-state fix candidate implemented and queued in detached supervisor333797, results/coffee_observed_state_fix_20261222T123713+0100/status.json, waiting for existing completion331671 to releaseGPU. Both arm copies match balanced adapter SHA9af20b5e1550d75964f6174f7e47fc1b70eddc0aa6b6333ff429dc9c88ef8813 exactly. Immutable source snapshot, explicit runtime variants, primary strict3-task and conditional additional3-task plans fixed; same greedy inference/base/adapter, no optimizer updates.42 focused checks pass; no actual state-fix rollout result yet. Reports/coffee_observed_state_fix_2026-12-22.md and progress finalize automatically. Archived baseline and prior model/results unchanged. No promise of success before full-task comparison.

- [2026-12-22T13:28:36+01:00] Balanced evaluation completion finalized completed_with_unmatched_starts. Outcome{'original_three': {'original_adapter': 2, 'dirty_recovery_adapter': 2, 'balanced_adapter': 2}, 'matched_task_count': 5, 'matched_totals': {'original_adapter': 2, 'dirty_recovery_adapter': 2, 'balanced_adapter': 3}, 'unmatched_tasks': ['extra_empty_26'], 'strict_six_task_comparison_valid': False, 'meets_predeclared_development_rule': False, 'reused_completed_rollouts': 15, 'new_rollouts': 3, 'new_optimizer_updates': 0, 'recommendation': 'Keep saved adapters; candidate still fails original dirty task and does not meet the improvement rule'}; completion integrity{'source_sha256': True, 'preserved_episode_sha256': True, 'preserved_adapter_and_plan_sha256': True}. /data/5pourghe/vlm-household-agents/results/coffee_balanced_recovery_20261221T133805+0100/status.json; report reports/coffee_balanced_recovery_2026-12-21.md. Original initial-image mismatch remains disclosed/excluded; no tolerance relaxation, retraining or completed-episode rerun.

- [2026-12-22T13:28:46+01:00] Observed-state fix entered primary; /data/5pourghe/vlm-household-agents/results/coffee_observed_state_fix_20261222T123713+0100/status.json. Same weights, no training.

- [2026-12-22T13:28:56+01:00] Observed-state fix experiment finalizedfailed; outcomeunavailable; integrity{'source_sha256': True, 'preserved_input_sha256': True}. /data/5pourghe/vlm-household-agents/results/coffee_observed_state_fix_20261222T123713+0100/status.json; report reports/coffee_observed_state_fix_2026-12-22.md. Same adapter in both arms, zero training updates, no scripted actions or relaxed goals.

- [2026-12-22T20:15:59+01:00] User requested update. Previous balanced comparison finished13:28:36: matched5-task full successes original2/5, dirty-recovery2/5, balanced3/5; all still2/3 original tasks, balanced dirty28 fails; floor26 excluded for strict start-image mismatch. Observed-state attempt coffee_observed_state_fix_20261222T123713+0100 failed13:28:56 before model loading or any rollout: evaluation server incorrectly referenced orchestrator-local record_start_mismatches (UnboundLocalError). Moved predeclared mismatch-policy application into main evaluator; server startup no longer references that local variable. New CPU-only server-entry regression test covers strict and record_and_exclude policies; all43 focused state/patch/evaluator/gate checks plus syntax checks pass. Original failed job/source/log/report preserved unchanged. Launching fresh same-plan/same-weight inference-only attempt coffee_observed_state_fix_20261222T201559+0100; zero optimizer updates, no completed episode is retried, primary3/3 gate and strict matching unchanged. Actual candidate task success remains unknown.

- [2026-12-22T20:15:59+01:00] Observed-state fix entered primary; /data/5pourghe/vlm-household-agents/results/coffee_observed_state_fix_20261222T201559+0100/status.json. Same weights, no training.

- [2026-12-22T20:17:00+01:00] Recovery launch verified: supervisor340261/evaluator340262 alive; new job results/coffee_observed_state_fix_20261222T201559+0100 inference server340263 loaded all4 checkpoint shards and returned health200 at20:16:13, first real observed_state response at20:16:43. Official primary dirty28 episode running with observed-state text in actual prompt. First proposed PICKUP Mug rejected because mug not visible; failure retained and phase facts remain unadvanced. Startup crash resolved, but no complete task/pair or efficacy result yet. Background reporting/progress automatic; no additional training.

- [2026-12-22T21:38:34+01:00] Observed-state fix experiment finalizedcompleted; outcome{'primary_totals': {'observed_state': 1, 'frozen_v2': 2}, 'primary_starts_matched': True, 'primary_fix_verified': False, 'new_optimizer_updates': 0, 'additional_skipped': 'Primary3/3 gate did not pass; no further model runs', 'meets_fixed_development_rule': False, 'interpretation': 'No verified overall fix under the fixed rule; preserve diagnostic traces'}; integrity{'source_sha256': True, 'preserved_input_sha256': True}. /data/5pourghe/vlm-household-agents/results/coffee_observed_state_fix_20261222T201559+0100/status.json; report reports/coffee_observed_state_fix_2026-12-22.md. Same adapter in both arms, zero training updates, no scripted actions or relaxed goals.

- [2026-12-23T11:07:38+01:00] User requested update. Verified observed-state experiment completed2026-12-22T21:38:34+01:00; supervisor340261 and evaluator340262 no longer active. Rechecked all6 raw saved plan task_failed/goals/action counts against comparison: same-weight observed_state full-task1/3 versus frozen_v2 2/3, all3 PNG/pose starts matched, no new optimizer updates. Dirty28 both fail (enhanced59actions/23rejections vs frozen37/14, neither coffee); clean-empty28 enhanced consumes actual coffee but fails final mug cleanliness/storage (56/7) while frozen passes23/1; prefilled28 both pass (17/1 vs16/0). Recomputed immutable source and preserved-input hashes: all match. Primary3/3 gate correctly failed and broader tests were skipped. Candidate is not a verified fix and should not replace frozen_v2 interface; extra state alone worsened this fixed development result. Failure traces remain available for targeted policy/navigation/cleanup audit before another intervention. No code change, new training, rollout or retry in this update. Report reports/coffee_observed_state_fix_2026-12-22.md; results/coffee_observed_state_fix_20261222T201559+0100/evaluation/comparison.json.

- [2026-12-23T11:10:12+01:00] User asked what to suggest. Bounded read-only review of prior recovery/regression reports and latest raw state-ablation episodes, with two independent read-only audits. Enhanced dirty repeats invisible CoffeeMachine PUT rejection18times (23total rejections), never CLEAN/TOGGLE_ON/successful coffee DRINK. Enhanced empty successfully drinks10, tracker records consumption from11 with dirty/empty mug and observed faucet off, but never CLEAN/TOGGLE_ON afterward; frozen empty instead places mug12, gets sponge14, faucet15–16, CLEAN17 and stores23. Both enhanced trajectories already diverge from frozen at decision1, so later branches are not identical-input causal comparisons. Recommendation (NOT implemented/launched): freeze original v2 interface and one existing collection policy; balanced adapter is defensible from3/5 matched versus2/5 but small inspected development evidence is not a general ranking. Pilot six predeclared teacher takeovers from actual learner-visited TRAIN-scene mistakes, covering dirty preparation, clean-empty brewing and post-drink cleanup twice each; preserve full executed student history, export only executed successful corrections and full continuations after independent faithful replay plus actual coffee and original full cleanup/storage checks. Keep original successful data and balance critical branches; no FloorPlan28 development labels. Only after teacher rescue/replay gate consider one fixed continuation and full-task retention/unseen-setup evaluation; otherwise fix collection first. This differs from previously staged error prefixes and early windows through DRINK. Primary methodological reference reviewed: Ross/Gordon/Bagnell2011 dataset aggregation, https://proceedings.mlr.press/v15/ross11a/ross11a.pdf; it motivates learner-visited-state expert supervision, not a guarantee for this partial-observation QLoRA agent. Planning/generalization limits remain possible; lower loss alone is insufficient. No code change, model/simulator run, new data or training. Existing artifacts preserved; report reports/coffee_observed_state_fix_2026-12-22.md.

- [2026-12-23T11:22:42+01:00] User asked whether agent can perform proposed pilot without human supervision; proceeding under existing autonomous/background authorization. Implementing six fixed TRAIN-only actual-learner-failure cases (dirty prep coffee01/04, clean-empty brewing08/11, postdrink cleanup03/06), originalv2 observation interface and saved balanced adapter. New pure teacher action selector and17CPU tests (including exact frozen EMPTY/CLEAN preconditions) plus4runtime tests pass so far. Live actor wrapper runs inside unchanged official non-replay loop; student actions execute until first actual failure in requested physicalphase, then teacher provides ordinary parsed actions. No forced student mistake or fabricated failure. Inputs/fullresponse provenance checked against actual local inference APIevents; teacherselection must not change engine metadata. Independent fresh same-original-reference/caches fixed-response actor planned to reproduce every response/prompt/orderedPNG/action/error/state; official replaybranch unsuitable because it changes parser/history. Exporter/launcher under development; runtime fullsuccess pending. No new model/simulator job or training launched yet; GPUidle atcheck. Preserved archive/externalcode/priorresults unchanged. No human approval required for routine local collection; unsupported teacher states failclosed and are retained.

- [2026-12-23T11:27:32+01:00] Six-case natural learner-takeover pilot implemented. New runtime, pure state-aware teacher, strict independent response-tape verifier/exporter and detached collector;73 focused checks pass (teacher17 incl exact official preconditions, runtime4+boundary2, exporter26, collector11, evaluator13), syntax and diff checks pass. Added explicit actor-exception preservation because official runner catches source exceptions; same strict actual-coffee predicate for phase classification and acceptance. Full originalv2 prompts/media only, privileged state confined to teacher/audit; exact student tuples attested to inference events. Two fresh pristine benchmark/cache copies per case, original native counts/poses preserved; allowed mutable copied placement/defective-container caches, all code/prompts/archived inputs fixed. Entire learner prefix and successful teacher continuation must reproduce exactly and remain under original native soft budget; only successful teacher actions exported. Six fixed TRAIN cases/two perphase must all pass for coverage gate; no qualifying mistake is recorded no_takeover with no forced error/replacement. Launching coffee_learner_takeover_20261223T112732+0100 in background with unchanged balanced adapter, no model training or optimizer update. Baseline60files and all6 prior native-source identities reverified before launch. Every failure retained; no success or generalization claim before actual full-task replay. Report reports/coffee_learner_takeover_2026-12-23.md and progress finalize automatically.

- [2026-12-23T11:28:43+01:00] Detached natural-takeover collection launched and verified alive: supervisor355355, inference server355356 ready11:27:46, first official live worker355432 in results/coffee_learner_takeover_20261223T112732+0100. First actual student response Action:FIND Mug at decision1 has matching server tuple/provenance and successful official execution. First dirty training case running; no teacher takeover or full-task/replay acceptance yet at check. All73 focused checks passed beforelaunch. Six fixed cases/phasecoverage, exact replay gates, perworker90min timeout, automatic report/progress finalization active. No human supervision needed for routine pilot; teacher/state/replay failures will be preserved and reported. Model weights unchanged, zero optimizer updates, no automatic training. Report reports/coffee_learner_takeover_2026-12-23.md; live status results/coffee_learner_takeover_20261223T112732+0100/status.json.

- [2026-12-23T12:19:10+01:00] Natural learner-takeover recording pilot finalized completed; counts{'accepted': 0, 'rejected': 5, 'no_takeover': 1}; coverage{'accepted_by_phase': {'preparation': 0, 'brewing': 0, 'cleanup': 0}, 'ready_for_training_data': False, 'training_started': False, 'new_optimizer_updates': 0}; integrity{'source_sha256': True, 'preserved_input_sha256': True, 'frozen_source_sha256': True, 'runtime_code_and_pristine_inputs': True}. Fixed six TRAIN-only starts, all attempted traces/failure reasons preserved at /data/5pourghe/vlm-household-agents/results/coffee_learner_takeover_20261223T112732+0100/status.json; report /data/5pourghe/vlm-household-agents/reports/coffee_learner_takeover_2026-12-23.md. Only independently replayed full-task successful teacher targets exported with exact original v2 inputs and complete learner context. No forced mistakes, outcome-selected retries, automatic training, optimizer updates, baseline edits or model-improvement claim.

- [2026-12-23T13:43:48+01:00] User requested latest six-case learner-takeover update. Verified finalized12:19:10, supervisor355355/server355356 absent;0 accepted/5 rejected/1 no_takeover,0 new SFT targets,0 new optimizer updates. Audited actual traces: cases01/02/03/06 stop when TEACHER toggles Faucet with sink blocked by WineBottle/Egg/Potato/Potato; this is a teacher-recovery limitation. Case05 live succeeds with actual coffee drink and clean/empty/stored mug in25/25-budget actions, but strict independent tape rejects decision1 image hash (zero tape actions); initial recorded metadata equal, decoded RGB59,921/1,048,576 pixels differ, maxchannel2. Rendering nondeterminism is a possibility, not established cause; no tolerance changed. Secondary official aggregation ZeroDivisionError follows zero-step tape. Case04 no qualifying brewing-phase failure, student full task fails, not a successful demonstration. All73 preflight tests had passed but did not guarantee runtime collection. No ready learner-recovery training data; preserve prior datasets/adapters. Report appended reports/coffee_learner_takeover_2026-12-23.md; diagnostics /data/5pourghe/vlm-household-agents/results/coffee_learner_takeover_20261223T112732+0100/postrun_diagnostic_update.json. No code change, replay rerun, new simulation/training, model replacement or baseline edit. Next issues: blocked-sink teacher handling and deterministic replay inputs.

- [2026-12-23T13:46:06+01:00] User requested update and next steps. Rechecked completed six-case pilot:0 accepted/5 rejected/1 no_takeover,0 exported examples, no training or running supervisor/server. All four source/input/frozen/runtime integrity categories recomputed true. Raw last actions confirm cases01/02/03/06 teacher Faucet toggle rejected for WineBottle/Egg/Potato/Potato blocking sink. Reconfirmed case05 live25actions equals25budget, all official final goals pass, real coffee DRINK3,13 teacher continuation targets present in raw trace but unapproved because independent tape initial image mismatched. Prior postrun diagnostic remains authoritative on pixel differences; no image tolerance or acceptance changed. Next work recommended (not launched in this status request): extend teacher to clear blocking sink contents through counted legal actions; diagnose replay setup/full physical-state and renderer reproducibility; prove one live rescue plus independent replay end-to-end before a newly predeclared collection batch covering preparation/brewing/postdrink cleanup. Preserve no_takeover cases and all failures; if coverage missing, predeclare additional TRAIN starts rather than silently replacing outcomes. Only verified correction data can gate any later mixed-data training and full-task retention comparison. No code change, model/simulator execution, new collection or optimizer update in this update. Report reports/coffee_learner_takeover_2026-12-23.md and original job artifacts preserved.

- [2026-12-23T14:25:36+01:00] User asked whether work reverted/refactored to the last better-performing trained model. Verified six-case pilot collection_plan/experiment_plan and actual adapter file: pilot uses balanced-recovery checkpoint from coffee_balanced_recovery_20261221T133805+0100/pilot/adapter with original frozen_v2 interface. Both actual adapter files and declared input SHA256 exactly9af20b5e1550d75964f6174f7e47fc1b70eddc0aa6b6333ff429dc9c88ef8813; immutable source snapshot intact. Failed observed-state interface was not used for this pilot. Balanced checkpoint had highest saved five-matched-task count3/5 (older adapters2/5), but original three remain2/3 and dirty28 unresolved; no globally superior-model claim. Generic scripts/run_benchmark.py default remains qwen3-vl:8b-instruct-sanity-ctx16k on Ollama; no global model-default promotion/refactor was performed. No new code, inference, training, running job or model replacement in this verification.

- [2026-12-23T14:39:29+01:00] User authorized implementing necessary fixes, testing and reporting. Started blocked-sink teacher repair plus fuller physical replay diagnostics in parallel. Exact frozen Faucet guard identifies unsupported WineBottle/Egg/Potato blocking contents; all moves must remain ordinary counted official actions with proper hand handling. Existing audit state omits object transforms/capabilities, so equal old recorded states do NOT prove rendering-only image variation. Two fresh initialization probes planned with full raw engine metadata, no VLM/training/export. Designing explicitly versioned opt-in physical_tape_v2: exact live recording/media integrity retained; independent response/prompt/action/error/fullphysicalstate/fullgoal reproduction required, cross-run PNG equality diagnostic only. Legacy exact_tape_v1 remains default, old rejected job remains rejected; no physical tolerance currently proposed. Full state includes all object transforms and action properties and engine-return context; bookkeeping explicitly separated. Same balanced checkpoint + originalv2 observation interface fixed. Initial effort is one-case end-to-end proof; larger collection and any later training remain gated on runtime verification. Original source/archive/results preserved. Work in progress, no success claim.

- [2026-12-23T14:42:27+01:00] Replay diagnostic subtask for authorized teacher/recording repair: inspected original takeover05 live/tape and frozen official init/capture path. Initial legacy states equal but omit objectId/poses/bounds/capabilities; no full physical snapshots retained, so render-only cause remains unproven. Initial inventory empty excludes hand-overlay and knife-rotation paths at first input; official High1024 Linux64 render/pose/Pass settings remain unchanged. Added NEW teacher/audit-only scripts/coffee_replay_state.py with full JSON metadata and exact original goal/state summary, exact typed structural equality/hash/path diagnostics, no physical numeric tolerance or field filtering; only sequenceId is retained separately as nonphysical request bookkeeping. Full object/inventory order preserved, unknown/future metadata compared, missing IDs/transforms/nonfinite/inconsistent summaries fail closed. Crosspass image hashes are separate diagnostics only; original input-integrity/provenance checks and default strict image replay remain required elsewhere. Fourteen focused tests plus syntax/diff checks passed. No simulator/GPU/model launch, prior artifact mutation, retrospective acceptance, engine setting change, student prompt extension or training in this subtask. Root integrating opt-in versioned protocol and coordinating fresh full-state probe.

- [2026-12-23T14:45:26+01:00] Blocked-sink teacher fix implemented with24CPU tests, including captured01/02/03/06 sink states and exact frozen manual guards/contents filtering/compatibility. Additional blockers beyond first error included WineBottle/SaltShaker/Apple, hiddenEgg, Potato/Bread/SaltShaker and Potato/Egg. Teacher releases sponge, moves unsupported objects to a clean compatible CounterTop with ordinary counted actions, reacquires sponge, washes only Mug; unsupported/ambiguous states failclosed. Two fresh Player.start-only probes completed at results/coffee_replay_start_probe_20261223T144128+0100 (zero post-start actions, no VLM/training): both74 full rawobject records/transforms and ALL rawmetadata exactlyequal except currentTime11.440752983093262 vs14.307658195495605; first PNG exactly archived LIVE, second exactly archived TAPE;59921 differingpixels/maxchannel2 reproduced. Parent independently recomputed raw equality excluding clock and canonical physical helper equality (0 differing paths). This supports equal exposed physical state with image variation, not proof of equal hidden engine internals. New helper explicitly retains sequenceId/currentTime as named nonphysical bookkeeping and compares every other metadata field exactly, no coordinate/pixel tolerance. Legacy v1 unchanged; v2 opt-in records protocol and fullstate, exact prompts/responses/actions/errors/goals, preserves exact recording hashes while reports cross-run PNGs separately. No historical failure reclassified.98 focused tests currently pass; additional v2 integration tests pending. Preparing proof-first seven-case fixed TRAIN batch: original6 retained plus predeclared coffee02 clean-empty brewing start, min2 accepted perphase. Proof failure will stop later cases; no automatic training. Full-task/placement/replay result of fixed teacher not yet measured.

- [2026-12-23T16:32:20+01:00] User requested continuation; completed fixes and105focused CPU tests passed (teacher24, runtime/boundaries6, exporter26, collector15, physicalhelper14, physicalprotocol7, evaluator13). New opt-in physical_tape_v2 contract captures complete reported metadata/goals at initial state, each exact prompt input and every action before/after; only declared sequenceId/currentTime retained as bookkeeping, all other fields exact with no numeric tolerances. Original live hashes/student API tuples, raw responses/actions/errors/full goals/actual coffee and original native action budget remain strict. Legacy v1/old failed outputs preserved. Launching fresh proof-first fixed7-case batch coffee_learner_takeover_v2_20261223T163220+0100; first dirty FloorPlan7 rescue must pass live plus full independent replay/export before remaining cases run. Original six starts retained; predeclared extra coffee02 brewing start addresses previous lack of qualifying phase failure, never substitutes an outcome. Balanced adapter9af20b5e1550d75964f6174f7e47fc1b70eddc0aa6b6333ff429dc9c88ef8813 + originalv2 observation interface fixed. No automatic training, new optimizer updates or benchmark-default change. New report reports/coffee_learner_takeover_v2_2026-12-23.md finalizes with actual outcomes.

- [2026-12-23T16:32:55+01:00] Natural learner-takeover recording pilot finalized completed; counts{'accepted': 0, 'rejected': 1, 'no_takeover': 0}; coverage{'accepted_by_phase': {'preparation': 0, 'brewing': 0, 'cleanup': 0}, 'ready_for_training_data': False, 'training_started': False, 'new_optimizer_updates': 0}; integrity{'source_sha256': True, 'preserved_input_sha256': True, 'frozen_source_sha256': True, 'runtime_code_and_pristine_inputs': True}. Fixed 7 TRAIN-only starts, all attempted traces/failure reasons preserved at /data/5pourghe/vlm-household-agents/results/coffee_learner_takeover_v2_20261223T163220+0100/status.json; report /data/5pourghe/vlm-household-agents/reports/coffee_learner_takeover_v2_2026-12-23.md. Only independently replayed full-task successful teacher targets exported with exact original v2 inputs and complete learner context. No forced mistakes, outcome-selected retries, automatic training, optimizer updates, baseline edits or model-improvement claim.

- [2026-12-23T16:34:44+01:00] First v2 integration attempt coffee_learner_takeover_v2_20261223T163220+0100 correctly stopped proof gate before any model action: full-state capture rejected AI2Thor MetadataWrapper dict subclass as non-JSON. All six remaining planned cases unattempted, no targets/training, original failed status/source retained. Fixed capture by recursively unwrapping dictionary/list containers while preserving every key/scalar/order and rejecting unsupported/nonfinite values. Added subclass regression; all106focused checks pass. Separate CPU preflight with ACTUAL ai2thor.server.MetadataWrapper wrapping74-object probe payload confirms identical canonical snapshot (0 differing paths). Launching fresh same fixed7-case proof-gated attempt coffee_learner_takeover_v2_20261223T163444+0100; teacher, balancedweights, originalv2 observation prompt, strict physical protocol/budgets/goals unchanged. This is a startup serialization recovery, not an outcome-selected successful-trajectory rerun. Actual teacher/full-task replay result still pending.

- [2026-12-23T16:35:18+01:00] Natural learner-takeover recording pilot finalized completed; counts{'accepted': 0, 'rejected': 1, 'no_takeover': 0}; coverage{'accepted_by_phase': {'preparation': 0, 'brewing': 0, 'cleanup': 0}, 'ready_for_training_data': False, 'training_started': False, 'new_optimizer_updates': 0}; integrity{'source_sha256': True, 'preserved_input_sha256': True, 'frozen_source_sha256': True, 'runtime_code_and_pristine_inputs': True}. Fixed 7 TRAIN-only starts, all attempted traces/failure reasons preserved at /data/5pourghe/vlm-household-agents/results/coffee_learner_takeover_v2_20261223T163444+0100/status.json; report /data/5pourghe/vlm-household-agents/reports/coffee_learner_takeover_v2_2026-12-23.md. Only independently replayed full-task successful teacher targets exported with exact original v2 inputs and complete learner context. No forced mistakes, outcome-selected retries, automatic training, optimizer updates, baseline edits or model-improvement claim.

- [2026-12-23T16:37:08+01:00] Second fresh v2 startup attempt coffee_learner_takeover_v2_20261223T163444+0100 stopped before any action on another runtime JSON representation: frozen Goal.to_dict retains ActionGoal str-enum keys, rejected by strict plain-string validator. Both failed startup attempts retained; no six-case expansion, target or optimizer update. Capture now normalizes str subclasses through their underlying JSON string value (not Enum repr), plus dictionary/list wrappers, without changing semantic values. Added enum-key regression. All107focused checks pass. CPU boundary preflight combines actual AI2Thor MetadataWrapper AND exact frozen Goal.from_dict/to_dict enums with full74-object payload, compares physical_snapshot to JSON-loaded snapshot: exact match,0 differences. Launching fresh same-plan proof-gated coffee_learner_takeover_v2_20261223T163708+0100. No teacher/model/prompt/budget change from prior attempt, no retrospective approval or outcome-selected episode retry.

- [2026-12-23T16:44:23+01:00] Natural learner-takeover recording pilot finalized completed; counts{'accepted': 0, 'rejected': 1, 'no_takeover': 0}; coverage{'accepted_by_phase': {'preparation': 0, 'brewing': 0, 'cleanup': 0}, 'ready_for_training_data': False, 'training_started': False, 'new_optimizer_updates': 0}; integrity{'source_sha256': True, 'preserved_input_sha256': True, 'frozen_source_sha256': True, 'runtime_code_and_pristine_inputs': True}. Fixed 7 TRAIN-only starts, all attempted traces/failure reasons preserved at /data/5pourghe/vlm-household-agents/results/coffee_learner_takeover_v2_20261223T163708+0100/status.json; report /data/5pourghe/vlm-household-agents/reports/coffee_learner_takeover_v2_2026-12-23.md. Only independently replayed full-task successful teacher targets exported with exact original v2 inputs and complete learner context. No forced mistakes, outcome-selected retries, automatic training, optimizer updates, baseline edits or model-improvement claim.

- [2026-12-23T16:52:59+01:00] Continued authorized teacher/recording repair. Latest strict v2 attempt coffee_learner_takeover_v2_20261223T163708+0100 achieved LIVE full task in41/73 native-limit actions: actual coffee DRINK27, natural student dirty-brew failure5, teacher decisions6-41 all36 successful, post-drink CLEAN33, final storage/appliance goals pass. Independent tape stopped before action1, so0accepted/0targets and remaining6cases gated. Exact initial comparison has14differing leaves only:2receptacle-content list permutations (same memberships),10Statue bounding-box coordinates (max2.384e-7m); all root poses/discrete state exact. Strictv2 rejection preserved. Implementing separate opt-in functional_tape_v3 contract: unique content-ID membership; <=1e-6m only explicitly listed derived object bounding-box geometry; all root transforms/view/distance/discrete states/actions/errors/prompts/goals/unknown fields exact. Raw snapshots/input hashes remain unchanged and permitted deltas reported. Helper12checks pass and accepts only those observed14differences; tests reject tiny root-pose changes and above-bound geometry. Full integration/fresh official live+tape result pending. No new training/optimizer updates or baseline/model/prompt/budget change. Details reports/coffee_collection_repair_2026-12-23.md.

- [2026-12-23T16:54:44+01:00] Functional replay v3 integration complete:129focused CPU checks pass (teacher24, runtime/boundaries10, exporter26, collector15, strictsnapshot16, strictv2integration7, functionalhelper12, v3integration6, evaluator13); syntax/diffchecks pass. Exact original prompts/images and real API-attested learner prefix retained; only successful teacher labels export. v1/v2 defaults/strictbehavior unchanged; v3 contract embedded before execution and all permitted deltas reported. Launching fresh same fixed7TRAIN cases at results/coffee_learner_takeover_v3_20261223T165444+0100, firstcaseproofgate, original73actionlimit on firstcase, balancedadapterandv2promptunchanged. This is a declared remedial protocol retry; previous failedstrictrecordings remainrejected and no outcome-selected case replacement occurs. Actual fresh live/replay acceptance pending; no new training.

- [2026-12-23T17:07:00+01:00] Natural learner-takeover recording pilot finalized completed; counts{'accepted': 0, 'rejected': 1, 'no_takeover': 0}; coverage{'accepted_by_phase': {'preparation': 0, 'brewing': 0, 'cleanup': 0}, 'ready_for_training_data': False, 'training_started': False, 'new_optimizer_updates': 0}; integrity{'source_sha256': True, 'preserved_input_sha256': True, 'frozen_source_sha256': True, 'runtime_code_and_pristine_inputs': True}. Fixed 7 TRAIN-only starts, all attempted traces/failure reasons preserved at /data/5pourghe/vlm-household-agents/results/coffee_learner_takeover_v3_20261223T165444+0100/status.json; report /data/5pourghe/vlm-household-agents/reports/coffee_learner_takeover_v3_2026-12-23.md. Only independently replayed full-task successful teacher targets exported with exact original v2 inputs and complete learner context. No forced mistakes, outcome-selected retries, automatic training, optimizer updates, baseline edits or model-improvement claim.

- [2026-12-23T17:11:42+01:00] Fresh functionalv3 LIVE and separate fixed-response official TAPE both completed FULL task41/73actions, actualheldcoffeeDRINK27both, postdrinkCLEAN33, alloriginalcleanup/storage/appliancegoals verified; all36teacheractions6-41successful, studentdirty-brew failure5 preservedascontext. Originalv3 supervisor coffee_learner_takeover_v3_20261223T165444+0100 rejectedonlyexport: checkerincorrectlyrequired AGENT NOTES beforefirstaction; frozenprompt explicitly has NO priorhistory/memory and omits notes onlyatdecision1. Correctedcheckerallows originalfirstactioninstructionsonlyat1; laternotes/coremarkersstillrequired. Three regressiontests;132focused CPUchecks pass. ReverifiedUNCHANGEDbothrecordingswithcorrectedsource:124boundarycomparisons, only9contentpermutations+1240derivedboxcoordinate deltas<=1e-6m;40/41crossPNGhashesdiffer, so functionalreplay=True, exact/fullphysicalreplay=False. Separate preserved code/evidence/API-event hashes+export repair results/coffee_takeover_export_repair_20261223T171024+0100 accepts36successfulteacher targets; all5realmodelAPIevents independently rechecked, oldbundleandoriginalrejectedstatusunchanged. Export preparation initiallytriedhashinggenerated__pycache__directory beforemanifest/export; inventoryrestrictedtosourcefiles andsamepreparationfinished, noengine/modelretry. Preparing explicitnewimmutablecontinuation toreuse exactverifiedfirstrecording andattemptremaining6fixedcases, avoidingduplicatedsimulator/modelruns. No newtraining/optimizerupdates or model-improvementclaim; coverageonly1preparation, insufficientfortrainingreadiness. Report reports/coffee_collection_repair_2026-12-23.md.

- [2026-12-23T17:20:20+01:00] Continuation support is implemented and all 139 focused CPU checks pass, including seven reuse checks. The new immutable attempt results/coffee_learner_takeover_v3_continuation_20261223T172020+0100 will reverify and copy the successful first live/tape recording unchanged, retain its original failed supervisor status, source snapshot, manifest, API log and evidence hashes, and skip its model/simulator workers. The other six original fixed cases will run normally through the official runner. Protocol, balanced adapter, original v2 inputs, native budgets and final goals remain fixed. This is data collection only; no training or optimizer updates are launched. Detailed repair report: reports/coffee_collection_repair_2026-12-23.md.

- [2026-12-23T17:22:11+01:00] Continuation launch confirmed: supervisor 370279 is running, the unchanged first recording passed re-verification/export (36 teacher targets), and takeover_02 (dirty mug, FloorPlan12) has entered its official live run. The accepted first case was not rerun. Current source/input/frozen/runtime integrity checks all pass: {'source_sha256': True, 'preserved_input_sha256': True, 'frozen_source_sha256': True, 'runtime_code_and_pristine_inputs': True}. All 139 focused CPU checks and syntax/diff checks passed before launch. The other six cases remain scheduled; coverage currently preparation1/brewing0/cleanup0, so training readiness is false and no new training has started. Live status: /data/5pourghe/vlm-household-agents/results/coffee_learner_takeover_v3_continuation_20261223T172020+0100/status.json; report: reports/coffee_collection_repair_2026-12-23.md. Detached supervisor will write each outcome and the final progress entry automatically.

- [2026-12-23T18:45:50+01:00] Natural learner-takeover recording pilot finalized completed; counts{'accepted': 3, 'rejected': 2, 'no_takeover': 2}; coverage{'accepted_by_phase': {'preparation': 2, 'brewing': 1, 'cleanup': 0}, 'ready_for_training_data': False, 'training_started': False, 'new_optimizer_updates': 0}; integrity{'source_sha256': True, 'preserved_input_sha256': True, 'frozen_source_sha256': True, 'runtime_code_and_pristine_inputs': True}. Fixed 7 TRAIN-only starts, all attempted traces/failure reasons preserved at /data/5pourghe/vlm-household-agents/results/coffee_learner_takeover_v3_continuation_20261223T172020+0100/status.json; report /data/5pourghe/vlm-household-agents/reports/coffee_learner_takeover_v3_2026-12-23.md. Only independently replayed full-task successful teacher targets exported with exact original v2 inputs and complete learner context. No forced mistakes, outcome-selected retries, automatic training, optimizer updates, baseline edits or model-improvement claim.

- [2026-12-23T22:31:58+01:00] User requested update. Confirmed recording continuation completed at 18:45:50 Berlin; supervisor370279 and inference server370280 are absent. Final seven-case outcomes:3 accepted (36+30+33=99 successful teacher targets),2 cleanup rejections,2 no_takeover. All five natural teacher takeovers completed actual coffee plus original full cleanup/storage goals live; accepted01/02/03 also passed independent functional replay within native budgets (41/73,37/55,37/63 actions). Cleanup05/06 live passed25/25 and22/45, but fixed-response replay stopped after action1: the same Mug was RoomTemp in live and Hot in tape at decision2. Temperature is a discrete physical difference outside the fixed contract; both remain excluded. Different elapsed simulator timing is a hypothesis, not a proven cause. No_takeover04 student consumed coffee but failed final goals (79actions); no_takeover07 student independently completed full task31/43 with coffee18, so no recovery target was fabricated. Coverage preparation2/brewing1/cleanup0 fails the required2each gate. Rechecked all99 exported rows/image hashes and all four source/input/frozen/runtime integrity categories: pass. No new training, optimizer updates, model replacement, tolerance change or rollout in this status check. Next unresolved work is temperature/timing reproducibility and missing brewing/cleanup recovery coverage before training. Evidence results/coffee_learner_takeover_v3_continuation_20261223T172020+0100/status.json and dataset/train.json; report reports/coffee_collection_repair_2026-12-23.md.

- [2026-12-23T22:37:54+01:00] User authorized next collection step and background work. Read-only diagnosis: both cleanup mugs start Hot; live FIND1 returns RoomTemp at engine times28.061/25.746, whereas immediate tape remains Hot at18.851/17.601. The frozen runner calls the actor synchronously before the counted Player.step, with no simulation pause. Timing causality remains a hypothesis pending a controlled test. Implementing a separately declared30-second passive first-response tape delay; no extra simulator action, temperature reset, state mutation, adaptive cooling wait or weakened temperature check. Old LIVE recordings and original rejected tapes remain preserved; the new fixed-response tape must reproduce every functional state, actual coffee, goals and native budget. First cleanup05 gates all further collection. If it passes, cleanup06 is replayed; then fixed new brewing candidates08=coffee05emptyFloor12 and09=coffee07dirtyFloor13 run naturally, preserving old no_takeover cases. Three accepted old cases/99targets will be reused unchanged; no duplicate model/simulator runs or automatic training. Implementation/tests and fresh proof pending.

- [2026-12-23T22:45:38+01:00] Controlled response-delay diagnostic PASSED: results/coffee_response_delay_probe_20261223T224333+0100. One fresh official non-replay FIND Mug,30.02996s declared passive first-response wait, no model/server calls and no dataset export. At the second input, the mug naturally reached RoomTemp and the entire reported physical/audit snapshot matched the historical live decision2 exactly (zero differences); prompt matched. All source/input/frozen/runtime integrity checks passed; controller stopped. This supports response pacing as a sufficient fix for the first temperature boundary, not a full-task/replay acceptance result or exact historical latency reconstruction. Full independent cleanup replay remains pending. Timing/runtime/export and fixed extension checks now pass155focused CPU tests; no temperature tolerance, direct state edit, hidden engine action, new training or optimizer update. Completion supervisor and preservation/gating tests are being finalized before launch. Report reports/coffee_temperature_replay_diagnosis_2026-12-23.md.

- [2026-12-23T22:47:04+01:00] Completion implementation and all164focused CPU checks pass, including nine preservation/gating tests, eight passive-timing tests and eight fixed-extension tests; syntax/diff checks pass. Preparing immutable background job results/coffee_collection_completion_20261223T224704+0100. Three accepted recordings/99targets and two no-takeover histories are retained unchanged, with exact source/native/config/adapter/API/export provenance checks. Cleanup05 and06 get only new independent tapes with the fixed30-second first-response wait; each cleanup failure stops all remaining collection and model-server startup. Only both full-task proofs passing will permit fresh fixed brewing08/09 cases. Original rejected tapes remain preserved. Temperature, all other physical comparisons, original goals/budgets and successful teacher-only supervision remain unchanged. No automatic training, new optimizer update or performance-improvement claim.

- [2026-12-23T22:48:29+01:00] Background completion launched successfully: PID378341, /data/5pourghe/vlm-household-agents/results/coffee_collection_completion_20261223T224704+0100. All nine case identities and immutable source/input/adapter/API/export snapshots were fixed before actions. The three accepted old exports are preserved byte for byte; the saved no-takeover histories remain included. The supervisor first re-verifies the preserved records, then runs fresh cleanup05/06 response tapes with fixed passive pacing. Both must pass original full tasks and unchanged physical/temperature checks before any new model inference on08/09. Current phase awaiting_launch; complete per-case results/status and a final progress entry will be written automatically. No model training or optimizer update is authorized by this collection job.

- [2026-12-23T22:54:19+01:00] First FULL paced cleanup proof PASSED at22:53:08 Berlin: takeover_05 independent official tape completed25/25allowed actions, reproduced actual coffee DRINK3 and original final washing/storage/appliance goals, preserved the executed student CLEAN failure12, and exported only13successful teacher decisions13-25. The original LIVE recording was reused byte for byte; no new model inference or extra simulator action was needed. Declared30-second passive response delay was measured and verified; temperature and all other original physical checks passed unchanged. Aggregate now4accepted recoveries/112teacher targets, coverage preparation2/brewing1/cleanup1. All four source/input/frozen/runtime integrity categories recomputed true. Background supervisor378341 is running takeover_06 fresh paced tape; both additional fixed brewing cases08/09 remain queued and run only if this second cleanup proof passes. Training readiness remains false and no training/optimizer updates have begun. All164focused CPU checks passed before launch. Live /data/5pourghe/vlm-household-agents/results/coffee_collection_completion_20261223T224704+0100/status.json; report reports/coffee_collection_completion_2026-12-23.md. Supervisor writes subsequent outcomes and final progress automatically.

- [2026-12-23T22:57:36+01:00] User asked the next step. Checked live completion status: both cleanup pacing proofs are accepted (05:13targets;06:17targets), aggregate5accepted recoveries/129successfulteacher examples; preparation2/brewing1/cleanup2. The background job is running new brewing08 with09still queued, so readiness remains false pending one additional verified brewing recovery. No new training has started. Recommendation only: let the fixed collection finish; after coverage/integrity gates pass, freeze/audit the data and predeclare one conservative continuation from the current balanced adapter, mixing original successful data with phase-balanced new recovery examples. Validate actual loader/context/labels and a training smoke before full continuation; compare current/new models under matched original-goal official full-task tests, including retention and separate held-out setups, and promote only on measured overall improvement without traded regressions. Training plan/settings/evaluation cases still need to be fixed before execution; none launched in this recommendation turn. Current report reports/coffee_collection_completion_2026-12-23.md.

- [2026-12-23T23:14:59+01:00] User authorized the proposed gated training/evaluation step ("d0 it"). Implemented scripts/coffee_takeover_dataset.py and scripts/run_coffee_takeover_training.py, with13new CPU checks; broader186focused checks and syntax/diff checks pass. Pytest is unavailable in system Python; validation used the existing unittest framework. Fixed intent before launch: wait for collection completion and >=2 independently accepted recoveries per preparation/brewing/cleanup cohort plus source/input/runtime integrity and collector GPU shutdown; otherwise stop before training. Independently reverify raw learner/API events, functional tapes, successful teacher-only labels and exact prompts/ordered media. Keep all450 original successes and select30targets per takeover phase (90new,540total), episode-balanced without replacement, mandatory continuation endpoints and teacher coffee consumption, remaining positions spread across complete continuations. Validation96/development90 remain byte-identical and excluded from optimization. Continue balanced adapter SHA9af20b5e1550d75964f6174f7e47fc1b70eddc0aa6b6333ff429dc9c88ef8813 once, fresh optimizer, LR1e-5, seed20261223, full8192 context and prior pinned model/memory settings; official loader and separate5-update smoke (longest/original/all phases) gate135-update full pass, restarted from the unchanged parent. Predeclare two-arm frozen_v2 official comparison on six unchanged retention/development tasks plus native dirtyFloor2/emptyFloor9/prefilledFloor16 references, fixed seeds2026122401/02/03, generated once before training. These three kitchens are excluded from coffee optimizer/validation labels; legacy inference/base-pretraining exposure uncontrolled. Strict firstPNG/pose matching on all9, original3 candidate passes, >=1gain and zero per-task losses required for experiment-local candidate selection; no global model default change or automatic retries. Source/data/intent/evaluation references and base/parent weights are hashed; final integrity failure prevents selection. At latest check collector remains running09;08=no_takeover, accepted5/129targets and phase coverage2/1/2, so no training yet. Pipeline/background launch follows; results/report and later gates will be logged automatically.

- [2026-12-23T23:15:23+01:00] Gated continuation pipeline launched and verified alive: supervisor381171, /data/5pourghe/vlm-household-agents/results/coffee_takeover_training_20261223T231600+0100/status.json, current phasewaiting_for_collection. Immutable preparation source/parent/input/intent hashes all match; training_started=False. It is waiting for final09 brewing collection outcome and complete2-per-phase coverage/GPU release; it cannot start optimization on the currently incomplete2/1/2 collection. Background stages are fixed dataset audit/native held-out reference generation -> loader ->5-update smoke ->540-example135-update continuation ->18official rollouts/9matched pairs -> strict retention selection; a failed prerequisite stops the chain and preserves its reason. Report reports/coffee_takeover_training_2026-12-23.md and progress/status update automatically. No model improvement or completed training claimed at launch.

- [2026-12-23T23:53:56+01:00] Coffee collection completion finalized completed, phase finished; coverage{'accepted_by_phase': {'preparation': 2, 'brewing': 1, 'cleanup': 2}, 'ready_for_training_data': False, 'training_started': False, 'new_optimizer_updates': 0}; dataset{'accepted_episodes': 5, 'examples': 129, 'split': 'train', 'failed_action_targets': 0, 'training_started': False, 'original_dataset_modified': False}; integrity{'source_sha256': True, 'preserved_input_sha256': True, 'frozen_source_sha256': True, 'runtime_code_and_pristine_inputs': True}. Original three accepted recordings/99 targets and two no-takeover outcomes preserved; cleanup pacing proofs and two fixed additional TRAIN cases retain all attempts at /data/5pourghe/vlm-household-agents/results/coffee_collection_completion_20261223T224704+0100/status.json. Report /data/5pourghe/vlm-household-agents/reports/coffee_collection_completion_2026-12-23.md. Strict temperature and original full-goal/native-budget checks remain required. No model training, optimizer updates, outcome-selected retries or model-improvement claim.

- [2026-12-23T23:54:02+01:00] Natural-recovery training pipeline finalized failed, phase waiting_for_collection; outcomeNone; integrity{'source_sha256': True, 'preserved_input_sha256': True, 'intent_unchanged': True}. Evidence /data/5pourghe/vlm-household-agents/results/coffee_takeover_training_20261223T231600+0100/status.json; report /data/5pourghe/vlm-household-agents/reports/coffee_takeover_training_2026-12-23.md. Parent/base/baseline/data and failed attempts preserved; one fixed checkpoint, no automatic retry.

- [2026-12-24T10:22:27+01:00] User requested overnight update. Verified collection completed2026-12-23T23:53:56 Berlin and gated training supervisor stopped23:54:02 before dataset freeze/loader/smoke/optimization/evaluation: complete-coverage prerequisite failed. Accepted5recoveries/129successfulteacher targets, phase coverage preparation2/brewing1/cleanup2; required2each remains unmet. Raw official live audits/plans show new08 (emptyFloor12) independently completed full task32actions/1rejection, actualcoffeeDRINK7, all original goals; its sole failurePUTCoffeeMachine9 occurred after drinking, outside requested brewing phase, so no takeover/labels. New09 (dirtyFloor13) failed full task79actions/12rejections, no actual coffee; preparation/blocked-sink failures never yielded the required clean-mug brewing takeover, so no labels. Neither no_takeover outcome is a successful verified recovery. Collector378341, inference server379200 and training supervisor381171 are absent; GPU0percent/39MiB with no compute process at check. Recomputed all collection source/input/frozen/runtime and training preparation source/input/intent hashes: all match. Zero new optimizer updates, no candidate model or nine-task result; current balanced checkpoint and archived baseline unchanged. No retry/new experiment launched in this update. Remaining work: obtain another independently verified natural brewing recovery under a newly declared collection plan, then re-run the fixed data gates before the authorized continuation. Evidence results/coffee_collection_completion_20261223T224704+0100/status.json and episodes/takeover_08,09/live; results/coffee_takeover_training_20261223T231600+0100/status.json. Reports reports/coffee_collection_completion_2026-12-23.md and reports/coffee_takeover_training_2026-12-23.md.

- [2026-12-24T10:54:55+01:00] Continuing the authorized collection/training process after the preserved December23 gate failure. Implemented scripts/extend_coffee_brewing_collection.py: preserve all nine historical outcomes and reverify the five accepted recoveries/129 targets (preparation2/brewing1/cleanup2); declare four fresh TRAIN-only clean-empty native starts BEFORE generation/inference, takeover10 FloorPlan7 seed2026122410,11 FloorPlan12 seed2026122411,12 FloorPlan13 seed2026122412,13 FloorPlan14 seed2026122413. Attempt all four once with no forced learner mistake, outcome-selected replacement, changed budget, new observation interface or replay tolerance. Actual natural brewing failure plus successful full-task rescue and independent functional_tape_v3 replay remain required. Added backward-compatible collection/report/source-snapshot launch overrides to run_coffee_takeover_training.py and injectable status persistence in complete_coffee_takeover_collection.py; existing defaults retained. The immutable source snapshot will hand off automatically to the existing fixed training pipeline ONLY after all collection gates pass, preserving the balanced parent adapter,450 original+90 phase-balanced targets,135 updates,5-update smoke and9 paired evaluations. CPU validation:146 regression tests passed; after adding actual-export preflight and fixed-plan comparison,22 relevant tests passed. Expected mocked coverage-failure traceback in the regression suite is not a simulator/training failure. Diff whitespace check passed. Starting real preparation/preflight for results/coffee_brewing_extension_20261224T105403+0100; background supervisor not yet confirmed at this entry. No new training or optimizer update yet. Report will be reports/coffee_brewing_extension_2026-12-24.md; original failed collection/training artifacts remain unchanged.

- [2026-12-24T10:55:40+01:00] Real preparation/preflight completed successfully for results/coffee_brewing_extension_20261224T105403+0100: all five actual accepted live/tape exports reverified before launch, all nine outcomes and API attestations preserved, immutable fixed four-seed intent/source snapshots written, all four initial integrity categories true. Detached supervisor PID392077 confirmed alive. Background re-verification/native generation is pending; no fresh brewing result, completed coverage, training or optimizer update claimed. Live report reports/coffee_brewing_extension_2026-12-24.md; status results/coffee_brewing_extension_20261224T105403+0100/status.json. Automatic training handoff remains conditional on completed collection plus unchanged coverage/integrity gates.

- [2026-12-24T10:57:43+01:00] User requested duration estimate. Confirmed detached brewing-extension supervisor392077 alive, native_generation/takeover10 active, preserved coverage2/1/2 and129 examples, all four integrity categories true; no training started. Historical parent pilot496 microsteps/124 updates took15749.9s (4h22m), original450 took14642.2s (4h04m). Estimated new four-case collection1–3h, conditional540-microstep training about5h, nine paired-task evaluation2–5h; roughly8–13h total if gates pass, estimates rather than deadlines. Latest status results/coffee_brewing_extension_20261224T105403+0100/status.json.

- [2026-12-24T12:19:43+01:00] Fresh TRAIN-seed brewing extension finalized completed; coverage{'accepted_by_phase': {'preparation': 2, 'brewing': 3, 'cleanup': 2}, 'ready_for_training_data': True, 'training_started': False, 'new_optimizer_updates': 0}; data{'accepted_episodes': 7, 'examples': 180, 'split': 'train', 'failed_action_targets': 0, 'training_started': False, 'original_dataset_modified': False}; integrity{'source_sha256': True, 'preserved_input_sha256': True, 'frozen_source_sha256': True, 'runtime_code_and_pristine_inputs': True}. All old outcomes and new attempts preserved at /data/5pourghe/vlm-household-agents/results/coffee_brewing_extension_20261224T105403+0100/status.json. No forced learner error, case replacement, tolerance change or optimizer update during collection.

- [2026-12-24T12:21:34+01:00] Natural recovery training pipeline entered reference_heldout_dirty_2; /data/5pourghe/vlm-household-agents/results/coffee_takeover_training_20261224T105403+0100/status.json.

- [2026-12-24T12:25:04+01:00] Natural recovery training pipeline entered reference_heldout_empty_9; /data/5pourghe/vlm-household-agents/results/coffee_takeover_training_20261224T105403+0100/status.json.

- [2026-12-24T12:25:14+01:00] Natural-recovery training pipeline finalized failed, phase reference_heldout_empty_9; outcomeNone; integrity{'source_sha256': True, 'preserved_input_sha256': True, 'intent_unchanged': True}. Evidence /data/5pourghe/vlm-household-agents/results/coffee_takeover_training_20261224T105403+0100/status.json; report /data/5pourghe/vlm-household-agents/reports/coffee_takeover_training_2026-12-24.md. Parent/base/baseline/data and failed attempts preserved; one fixed checkpoint, no automatic retry.

- [2026-12-24T13:04:34+01:00] User requested update. Verified fresh four-case collection completed12:19:43 Berlin: takeover11 accepted19 teacher targets and takeover12 accepted32, each successful original full task plus independent replay; takeover10/13 no qualifying brewing failure, no forced mistakes or replacement. Total7 verified recoveries/180 teacher targets, phase preparation2/brewing3/cleanup2, coverage requirement met. Automatic training handoff launched12:19:43 and froze540 training examples (450 original+90 recovery), validation96/development90. Pipeline stopped12:25:14 BEFORE loader/smoke/optimization at heldout_empty_9 native reference generation: KeyError FloorPlan9 in frozen ItemCache.get_scene_names, called before any task action by plan_make_coffee. Confirmed chosen fixed held-out FloorPlan9 absent from BOTH names/types maps in pristine item_cache.json; FloorPlan2/16 present. This is evaluation-preparation/cache setup failure, not Qwen performance or a failed training update. Supervisor394640 and collector392077 absent; GPU0percent/39MiB, no training result files, zero new optimizer updates. Recomputed all collection integrity categories and training preparation source/input/intent hashes: all true. No retry, new scene, cache/source mutation or resumed job during this update; failed artifacts preserved. Next proposed work: repair cache provisioning for the SAME predeclared held-out kitchen with explicit provenance, then resume fixed gates under a new recorded job; no outcome-selected replacement. Evidence results/coffee_brewing_extension_20261224T105403+0100/status.json and results/coffee_takeover_training_20261224T105403+0100/reference_heldout_empty_9.log; diagnostic added to reports/coffee_takeover_training_2026-12-24.md.

- [2026-12-24T13:14:18+01:00] User authorized fixing kitchen setup, resuming in background and completion notification. Implemented audited missing-scene provisioning in scripts/coffee_scene_cache.py, plus preflight and hash-pinned identical application in training reference generation and both evaluation arms. Only wholly absent scene entries may be added; actual initialized simulator object names/types plus frozen official sliced-type mapping are required, all old scene entries/source/baseline preserved. Explicit resume-input option keeps the completed dirtyFloor2 native reference without regeneration and permits the same Floor9 seed only because its earlier KeyError happened before initialization/actions; no outcome-selected task replacement. First probe results/coffee_kitchen_cache_repair_20261224T131019+0100 failed before simulator startup due missing Generated/status.json parent directory; retained that attempt. Fixed isolated dataset/Test directory provisioning before import, then fresh probe results/coffee_kitchen_cache_repair_20261224T131211+0100 succeeded:85 actual objects/46 types, zero task actions/VLM calls, pristine copied benchmark inventory unchanged. Floor9 extension SHA04b0436ea0bb94c69cdfeafd57afedf63a8193426f1a59c8296135ff08c7757e; metadata/constants/base cache all pinned.68 focused cache/training/evaluation/teacher/dataset/collector regression tests passed (expected mocked coverage exception printed by failure-gate test). Full task generation and resumed optimizer/evaluation still pending. Preparing new explicitly authorized recovery job; old failed job/data untouched.

- [2026-12-24T13:15:40+01:00] Explicitly authorized cache-repaired continuation launched detached at13:14:33 Berlin, PID397059, artifacts results/coffee_takeover_training_cachefix_20261224T131418+0100. Current staterunning/phasefreezing_dataset; supervisor confirmed alive, no exception or optimizer updates yet. Preflight validated all fixed task scenes with the audited Floor9 extension before creating the job. Report reports/coffee_takeover_training_cachefix_2026-12-24.md, preserves original failed report. Syntax and whitespace checks passed in addition to68 regression tests. Hourly local completion condition watch created successfully (Coffee pipeline completion; task Automation_f0a90d9f18748191bb7d01f21f2cfcb9), instructed to notify only upon terminal completed/failed result, report actual optimizer/evaluation outcomes and disable after notification, never restart/retrain. No full simulator-reference or model-improvement claim yet; real generator/loader/optimizer/evaluation gates remain active.

- [2026-12-24T13:16:24+01:00] Natural recovery training pipeline entered reference_heldout_empty_9; /data/5pourghe/vlm-household-agents/results/coffee_takeover_training_cachefix_20261224T131418+0100/status.json.

- [2026-12-24T13:18:04+01:00] Natural-recovery training pipeline finalized failed, phase reference_heldout_empty_9; outcomeNone; integrity{'source_sha256': True, 'preserved_input_sha256': True, 'intent_unchanged': True}. Evidence /data/5pourghe/vlm-household-agents/results/coffee_takeover_training_cachefix_20261224T131418+0100/status.json; report /data/5pourghe/vlm-household-agents/reports/coffee_takeover_training_cachefix_2026-12-24.md. Parent/base/baseline/data and failed attempts preserved; one fixed checkpoint, no automatic retry.

- [2026-12-24T13:28:49+01:00] User standing instruction: always schedule background checks and proceed to the next already authorized step after success. Initially updated the hourly cloud automation, then inspected its actual run: it could not mount /data, inferred no results and disabled itself. This disproved usable server access; paused that cloud watch rather than leaving an inaccessible monitor active. Consulted OpenAI Docs for noninteractive Codex/local scheduling, verified installed CLI+existing ChatGPT authentication, and implemented server-local scripts/check_background_progress.py. It reads status files without model calls for running/unchanged jobs, deduplicates terminal events, uses a lock to avoid overlapping scheduled checks, and resumes this EXISTING Codex session through ordinary workspace-write automatic approval for an unreported terminal job. Prompt requires integrity/prerequisite checks, no duplicate GPU workers, continuation only within existing authorization, preserved failures and no outcome-selected task/seed/replay/training changes.6 focused regression tests passed; the actual local check returned success with no Codex/model dispatch for the already reported blocker. A user systemd timer was initially tested successfully but Linger=no would make it session-dependent; stopped it and installed a persistent user cron entry every15minutes, preserving unrelated entries. cron service active and installed entry verified. Runtime config/status at results/background_followup; future long jobs must be registered with --track, now recorded in AGENTS.md. Codex continuation dispatch is configured but has not been exercised on an actual new terminal event yet; do not claim delivery already verified.

- [2026-12-24T13:28:49+01:00] The same check found a NEW genuine failed native prerequisite after cache provisioning: cachefix job ended13:18:04 Berlin. Floor9 no longer raises KeyError; generator ran normally (exit0, audit complete) but repeated PUT Mug into CoffeeMachine_16550f4d was rejected as full, no successful coffee consumption, goals failed, and official generator deleted its failed no-action plan. Thus the original pipeline reported no unique native reference. DirtyFloor2 reference was correctly reused without rerun; training never reached loader/smoke/optimizer, zero new updates. Probe metadata shows the machine lists both a Mug and its containing CounterTop as receptacle contents; this is a possible contributor, not a proven causal diagnosis of the randomized task state. Failed task, fixed scene/seed and all traces retained; no rerun, replacement, hidden state edit or gate bypass launched. Current genuine blocker reported in this chat and acknowledged once in the local follow-up state to prevent repeated model calls. Next step requires diagnosing that failed native prerequisite without changing evaluation scope silently. Report reports/coffee_takeover_training_cachefix_2026-12-24.md.

- [2026-12-24T13:43:30+01:00] User requested update. No additional collection/training run has started since the13:18:04 native-reference failure. Latest cachefix supervisor397059 absent; GPU0percent/39MiB. Verified collected data still7 accepted recoveries/180 teacher targets, phase2/3/2; fixed540-example training input remains prepared, no loader/smoke/optimizer or new weights. Actual cron execution succeeded at13:30:01 and user crontab entry remains every15minutes. It deliberately did not re-dispatch the already reported terminal blocker; this is monitoring, not ongoing repair or training. Read-only diagnosis: initialization metadata contains a CounterTop in the CoffeeMachine receptacle IDs, but frozen Scenario.get_container_contents ALREADY filters CounterTop and similar structural objects. Therefore that metadata anomaly alone does not establish cause. Repeated raw agent_put/AI2Thor PutObject failures reporting full are the verified failure location; no successful drinking or native plan exists. No rerun/replacement/settings change launched. Next diagnostic should inspect actual randomized placement/collision/containment at the failed PUT before considering an explicitly documented benchmark/teacher repair; current root cause beyond simulator placement failure remains unproven. Report reports/coffee_takeover_training_cachefix_2026-12-24.md.

- [2026-12-24T13:46:30+01:00] Continuing the existing authorized kitchen-failure investigation after the status check: added scripts/diagnose_coffee_put.py and launched one separately labeled observational diagnostic, results/coffee_floorplan9_placement_diagnosis_20261224T134600+0100, supervisor398551/worker398552 confirmed alive. Frozen official teacher, exact FloorPlan9/empty/seed2026122402, audited cache extension unchanged. Controller.step observer passes through every original command and stops immediately after the first failed CoffeeMachine PutObject, saving full raw metadata and PNGs immediately before/after. No forced action, modified pose, task replacement, new labels, optimizer update, native acceptance or reclassification of the earlier failure; all diagnostic outputs explicitly ineligible for training/reference selection/comparison. Ten-minute diagnostic bound, no automatic diagnostic retry. Syntax validated; actual capture/integrity results pending. Registered the new job with the real local15-minute cron follow-up and verified no concurrent Codex dispatch during registration. Report reports/coffee_floorplan9_placement_diagnosis_2026-12-24.md. This diagnostic is active investigation; main training remains stopped pending a justified fix for the failed prerequisite.

- [2026-12-24T13:46:32+01:00] Floor9 observational placement diagnostic finalized completed; result{'state': 'captured_first_put_failure', 'eligible_for_training': False, 'eligible_as_reference': False, 'error': 'CoffeeMachine_16550f4d is full right now', 'object_id': 'CoffeeMachine|+01.54|+00.82|-00.75'}; integrity{'benchmark_unchanged': True, 'source_unchanged': True, 'inputs_unchanged': True}. Artifacts /data/5pourghe/vlm-household-agents/results/coffee_floorplan9_placement_diagnosis_20261224T134600+0100; no training/reference selection or original failure reclassification.

- [2026-12-24T14:21:39+01:00] User requested update. Verified placement diagnostic completed13:46:32, all integrity categories true; no new native acceptance/training/model weights. Actual failed PUT metadata: held Mug empty and correctly in inventory; CoffeeMachine contents contain only its nonpickupable CounterTop, not a second Mug. Machine tilt~5.57degrees, AABB minY0.80228 vs countertop slab0.90050–0.91830, screenshot visibly shows countertop crossing machine base. Strong scene-geometry/containment defect evidence; causal repair remains untested. Original frozen helper already filters CounterTop, so another Python contents filter would not address the raw AI2Thor placement rejection. Data remains7 verified recoveries/180 teacher targets, fixed540 input examples prepared, main training stopped before loader/optimizer. No scene pose edit, task replacement, gate bypass or model-outcome rerun launched. Proposed next action is a separately versioned/verified setup repair consistently applied to generation and both evaluation arms, with original failure retained; no evaluation-setup change applied yet.

- [2026-12-24T14:21:39+01:00] Verified actual scheduled continuation failure: cron ran14:00 but Codex thread/resume exited before model work because this existing IDE thread already has an active writer. No autonomous continuation occurred; later checks erased the transient row, exposing another monitoring bug. Fixed scripts/check_background_progress.py to preserve unique attempt logs and persistent dispatch summaries, leave ONLY this specific pre-model busy condition queued for the next scheduled check, and retain ordinary error/success deduplication. Never bypass writer ownership.8 focused regression tests passed incl busy->later success and unrelated failure no retry. Documented limitation in AGENTS.md. Reviewed current diagnostic in this active chat and acknowledged once (no duplicate future report); subsequent background terminal events use the corrected queue. Local checks continue every15minutes, but successful automated resumption is still unproven while the IDE owns the thread. Reports/coffee_floorplan9_placement_diagnosis_2026-12-24.md updated with observed evidence and scheduling limitation.

- [2026-12-24T14:40:00+01:00] User explicitly authorized the next step: test and verify the proposed scene-setup repair. Implemented scripts/coffee_scene_setup.py with a hash-pinned floorplan9-coffee-fixture-lift-v1 declaration derived from the exact failed-PUT metadata. It raises only CoffeeMachine_16550f4d by~0.121m to a fixed pose with5mm support clearance; x/z and original rotation retained, fixture made kinematic. Uses single-object TeleportObject forceAction=False (collision checks active), then one Pass, before any agent input; no other object teleported/deleted, hand/agent pose/task states must be unchanged. Original normal PutObject remains forceAction=False. Correction is an explicit new evaluation setup, never a retrospective acceptance of the original failed scene. Official AI2Thor API/source consulted to avoid SetObjectPoses, which can delete unspecified objects. No original benchmark/source/dataset/failed artifact mutation.

- [2026-12-24T14:40:00+01:00] Added scripts/verify_coffee_scene_setup.py and launched one fixed Floor9/empty/seed2026122402 proof at results/coffee_floorplan9_setup_repair_20261224T143226+0100, supervisor400052. ACTUAL NATIVE RESULT: successful full task,42 flattened reference steps, original soft budget63, actual coffee DRINK verified. Scene audit: measured clearance0.004999995m, zero other object pose changes, all task-relevant object states/agent pose unchanged;2 declared pre-episode engine setup operations,0 agent actions for setup. This confirms the correction restores normal mug placement and full native coffee task in this attempt; it is not student success or model improvement. Verification currently running the existing navigation/EMPTY teacher-tape repair, followed by separate official replay and two fresh initializations; exact paired initial PNG/pose and fixed fixture pose remain required. These later checks are still pending. Report reports/coffee_floorplan9_setup_repair_2026-12-24.md.

- [2026-12-24T14:40:00+01:00] Integrated opt-in corrected-setup proof consumption in run_coffee_takeover_training.py and evaluate_coffee_qlora.py. Proof must be completed/stopped, source/input/benchmark hashes intact, native full goal+actual coffee and independent replay verified, paired starts unchanged; exact verified hook bytes required. Reuse corrected Floor9 native reference from proof, preserve completed dirtyFloor2 reference, leave other8 task setups unchanged. Both evaluation arms apply the same pinned fixture hook before initial observation. Fixed540-example mix, balanced parent, optimizer settings and all9-task retention/selection gates unchanged. Added resume_after_scene_setup.py: a frozen-source, one-launch background handoff waits for all proof gates, then launches the existing trainer and registers its actual job. Handoff results/coffee_scene_setup_handoff_20261224T143738+0100 PID400581 alive/waiting; conditional trainer target results/coffee_takeover_training_scene_repair_20261224T143738+0100.56 focused regression tests passed (including6 geometry/semantic-state tests and3 handoff failure/one-launch tests; printed mocked failures are expected regression evidence). Syntax/whitespace checks passed. Both running jobs registered with installed15-minute local cron. This deterministic handoff advances the already authorized next process without waiting for a chat continuation; existing IDE writer-lock notification limitation remains disclosed. No new training/optimizer update yet; no failed prerequisite will be skipped.

- [2026-12-24T14:47:03+01:00] Floor9 versioned setup proof finalized failed; verification{'passed': False, 'checks': {'native_full_task': True, 'replay_full_task': True, 'replay_all_actions': True, 'replay_actual_coffee': True, 'replay_labels_valid': True, 'replay_within_native_budget': True, 'paired_initial_png': False, 'paired_initial_agent': True, 'paired_zero_model_actions': True, 'same_fixture_pose': True, 'all_semantic_states_preserved': True}}; integrity{'source_unchanged': True, 'inputs_unchanged': True, 'benchmark_unchanged': True}; artifacts /data/5pourghe/vlm-household-agents/results/coffee_floorplan9_setup_repair_20261224T143226+0100. Original failed scene preserved; no training updates or added labels.

- [2026-12-24T14:47:04+01:00] Fixed scene-proof handoff failed/waiting_for_scene_proof; trainer/data/5pourghe/vlm-household-agents/results/coffee_takeover_training_scene_repair_20261224T143738+0100; artifacts/data/5pourghe/vlm-household-agents/results/coffee_scene_setup_handoff_20261224T143738+0100. Handoff completion is not training completion.

- [2026-12-24T14:58:17+01:00] User requested update. Read-only diagnosis of completed Floor9 scene proof: native full task and independent replay pass (41 replay actions within63 native soft budget), but paired_initial_png is the sole failed gate. Both initialization probes used0model requests/0Player steps; recorded state.json snapshots exactly equal; full raw metadata differs only in currentTime and17 content-ID order leaves across4receptacles, with unchanged memberships/transforms/other fields. Initial1024x1024RGB PNGs differ at413764pixels, maxchannel2/255, meanabsolutechannel0.167199/255. Small rendering variation is a supported hypothesis, not a proven engine cause; exact PNG reproducibility still unresolved. Proof/handoff processes absent; handoff correctly blocked trainer launch, intended trainer directory absent;0newoptimizerupdates,7verifiedrecoveries/180targets unchanged. No gate change, simulator/model rerun, dataset/weight/source snapshot mutation or new training. Confirmed15-minute local cron installed; automatic chat continuation remains subject to existing IDE writer lock. Appended evidence and next proposed rendering investigation to reports/coffee_floorplan9_setup_repair_2026-12-24.md; original failed proof preserved.

- [2026-12-24T15:08:07+01:00] User authorized resolving exact screenshot mismatch. Added model-free fixed-protocol diagnose_coffee_render.py; launched two fresh official Player initializations, each baseline plus three declared SetRandomSeed(2026122402)+Pass captures. These are rendering/setup diagnostics only, no student actions/model calls/training/reference acceptance. Same pinned fixture/cache/native initial inputs; strict PNG gate unchanged. All outputs retained at /data/5pourghe/vlm-household-agents/results/coffee_render_diagnostic_20261224T150807+0100; source/input/runtime snapshots pinned, registered local scheduled follow-up. Testing engine seed control before considering any rendering change; exact installed engine commit f0825767cd50d69f666c7f282e54abfe58f1e917 source consulted. No new optimizer updates.

- [2026-12-24T15:08:46+01:00] Model-free rendering diagnostic completed; comparison{'baseline_equal': False, 'all_seeded_equal': False, 'paired_images': {'baseline': False, 'seeded_1': False, 'seeded_2': False, 'seeded_3': False}, 'zero_model_and_player_actions': True}; integrity{'source_unchanged': True, 'inputs_unchanged': True, 'benchmark_unchanged': True}; artifacts/data/5pourghe/vlm-household-agents/results/coffee_render_diagnostic_20261224T150807+0100. No task acceptance, training/reference selection, model requests or optimizer updates.

- [2026-12-24T15:10:17+01:00] First fixed rendering diagnostic completed with all source/input/runtime integrity checks true. Repeated seed+Pass captures identical WITHIN each process, but all four pairs across fresh processes differ. SetRandomSeed is insufficient and is not being integrated. Actual engine log identifies Mesa25.2.8 llvmpipe LLVM20.1.2 software renderer; per-process rendering stability suggests startup/driver variation. Declared second model-free diagnostic changes only LP_NUM_THREADS=1 (Mesa documented rasterizer thread control), retains High quality/1024RGB and all original scene/task inputs, captures separate engine logs. No quality change, image processing, gate relaxation or task-outcome retry. Artifacts /data/5pourghe/vlm-household-agents/results/coffee_render_singlethread_20261224T151017+0100; scheduled follow-up registered.

- [2026-12-24T15:12:36+01:00] Model-free rendering diagnostic completed; comparison{'baseline_equal': True, 'all_seeded_equal': True, 'paired_images': {'baseline': True, 'seeded_1': True, 'seeded_2': True, 'seeded_3': True}, 'zero_model_and_player_actions': True}; integrity{'source_unchanged': True, 'inputs_unchanged': True, 'benchmark_unchanged': True}; artifacts/data/5pourghe/vlm-household-agents/results/coffee_render_singlethread_20261224T151017+0100. No task acceptance, training/reference selection, model requests or optimizer updates.

- [2026-12-24T15:13:42+01:00] LP_NUM_THREADS=1 rendering diagnostic completed15:12:36; all4pairedPNGcomparisons and all6seeded captures exactly equal (also baseline equals seeded),0model/Playeractions, all3integritycategories true. This supports single-thread llvmpipe as sufficient in this pair; no quality/observation transformation. Launched declared independent confirmation pair with same setting before integration acceptance; added passive engine-command trace/log capture. Artifacts /data/5pourghe/vlm-household-agents/results/coffee_render_confirmation_20261224T151342+0100; scheduled follow-up registered. Original default-renderer mismatch remains failed.

- [2026-12-24T15:16:02+01:00] Model-free rendering diagnostic completed; comparison{'baseline_equal': False, 'all_seeded_equal': False, 'paired_images': {'baseline': False, 'seeded_1': False, 'seeded_2': False, 'seeded_3': False}, 'zero_model_and_player_actions': True}; integrity{'source_unchanged': True, 'inputs_unchanged': True, 'benchmark_unchanged': True}; artifacts/data/5pourghe/vlm-household-agents/results/coffee_render_confirmation_20261224T151342+0100. No task acceptance, training/reference selection, model requests or optimizer updates.

- [2026-12-24T15:17:11+01:00] Independent LP_NUM_THREADS=1 confirmation FAILED all cross-process image pairs; all within-process captures remain stable. Thus first successful pair was insufficient; LP-only profile is NOT accepted, no full proof or training launched. Full raw metadata matches except elapsed currentTime; task-state snapshots exact. New passive command trace finds92 differences, in InitialRandomSpawn excludedReceptacles list ordering, caused by official list(set(object_types)). Testing fixed PYTHONHASHSEED=0 with default renderer in an explicit further model-free diagnostic; no scene outcome is eligible for selection. Artifacts /data/5pourghe/vlm-household-agents/results/coffee_render_hashseed_20261224T151711+0100. LP-only integration code/tests are provisional pending a genuinely reproducible profile and will not launch training.

- [2026-12-24T15:17:53+01:00] Model-free rendering diagnostic completed; comparison{'baseline_equal': False, 'all_seeded_equal': False, 'paired_images': {'baseline': False, 'seeded_1': False, 'seeded_2': False, 'seeded_3': False}, 'zero_model_and_player_actions': True}; integrity{'source_unchanged': True, 'inputs_unchanged': True, 'benchmark_unchanged': True}; artifacts/data/5pourghe/vlm-household-agents/results/coffee_render_hashseed_20261224T151711+0100. No task acceptance, training/reference selection, model requests or optimizer updates.

- [2026-12-24T15:18:15+01:00] Fixed PYTHONHASHSEED diagnostic completed with all integrity checks true and cross-process PNG mismatch. Exact initialization-command trace equality=True; Python ordering control alone is insufficient and not accepted as a fix. Declared next diagnostic combines fixed Python hash, LP_NUM_THREADS=1, and official Unity -force-gfx-direct / -job-worker-count1 controls (no quality/image/scene change), preserving model-free/ineligible scope and scheduled tracking. Artifacts /data/5pourghe/vlm-household-agents/results/coffee_render_direct_20261224T151815+0100. No full proof or training launched.

- [2026-12-24T15:20:35+01:00] Model-free rendering diagnostic completed; comparison{'baseline_equal': True, 'all_seeded_equal': True, 'paired_images': {'baseline': True, 'seeded_1': True, 'seeded_2': True, 'seeded_3': True}, 'zero_model_and_player_actions': True}; integrity{'source_unchanged': True, 'inputs_unchanged': True, 'benchmark_unchanged': True}; artifacts/data/5pourghe/vlm-household-agents/results/coffee_render_direct_20261224T151815+0100. No task acceptance, training/reference selection, model requests or optimizer updates.

- [2026-12-24T15:21:35+01:00] Combined LP_NUM_THREADS1/PYTHONHASHSEED0/Unity-direct/job-worker1 diagnostic passed first pair at15:20:35 (all images exactly equal, all integrity checks true). Unlike insufficient LP-only test, acceptance now requires four more declared fresh starts, all baseline+seeded captures equal and zero model/Player actions; launching fixed four-process confirmation at /data/5pourghe/vlm-household-agents/results/coffee_render_direct_confirmation_20261224T152135+0100, scheduled follow-up registered. Image quality/resolution, pixels, scene and strict gates remain unchanged. Production integration will use the complete profile only after confirmation, followed by full native/replay proof before training.

- [2026-12-24T15:25:55+01:00] Four-process Unity-direct confirmation already shows different first-two baseline hashes; all4fixed starts continue as declared, but this profile will not be accepted or launch a full proof/trainer. Thread and hash controls are insufficient. Started separate model-free Low-quality renderer diagnostic, retaining original High PNG+raw metadata before ChangeQuality Low and later captures, with zero task/model actions. This tests whether real-time shading settings cause the RGB discrepancy; it does NOT change production evaluation quality or weaken any gate. Artifacts /data/5pourghe/vlm-household-agents/results/coffee_render_low_quality_diagnostic_20261224T152555+0100; scheduled follow-up registered.

- [2026-12-24T15:26:23+01:00] Model-free rendering diagnostic completed; comparison{'baseline_equal': False, 'all_seeded_equal': False, 'paired_images': {'baseline': False, 'seeded_1': False, 'seeded_2': False, 'seeded_3': False}, 'zero_model_and_player_actions': True, 'all_initial_equal': False, 'all_captures_equal': False, 'fresh_processes': 4}; integrity{'source_unchanged': True, 'inputs_unchanged': True, 'benchmark_unchanged': True}; artifacts/data/5pourghe/vlm-household-agents/results/coffee_render_direct_confirmation_20261224T152135+0100. No task acceptance, training/reference selection, model requests or optimizer updates.

- [2026-12-24T15:26:46+01:00] Model-free rendering diagnostic completed; comparison{'baseline_equal': False, 'all_seeded_equal': False, 'paired_images': {'baseline': False, 'seeded_1': False, 'seeded_2': False, 'seeded_3': False}, 'zero_model_and_player_actions': True, 'all_initial_equal': False, 'all_captures_equal': False, 'fresh_processes': 2}; integrity{'source_unchanged': True, 'inputs_unchanged': True, 'benchmark_unchanged': True}; artifacts/data/5pourghe/vlm-household-agents/results/coffee_render_low_quality_diagnostic_20261224T152555+0100. No task acceptance, training/reference selection, model requests or optimizer updates.

- [2026-12-24T15:28:06+01:00] Low-quality diagnostic also mismatched (maximumchannel2,41.01%pixelsdifferent); High-to-Low itself changed95.65%pixels and is rejected as a production repair. Unity-direct four-process confirmation completed with4different initial hashes, allintegritytrue; no proof/training started. Testing explicit fixed OpenGL3.3/clamped extension path while retaining High quality and original image/scene; two-model-free starts at /data/5pourghe/vlm-household-agents/results/coffee_render_gl33_diagnostic_20261224T152806+0100, scheduled follow-up registered. Exact simulator/prompt/image source evidence retained, no outcome-selected task retry.

- [2026-12-24T15:28:56+01:00] Model-free rendering diagnostic completed; comparison{'baseline_equal': False, 'all_seeded_equal': False, 'paired_images': {'baseline': False, 'seeded_1': False, 'seeded_2': False, 'seeded_3': False}, 'zero_model_and_player_actions': True, 'all_initial_equal': False, 'all_captures_equal': False, 'fresh_processes': 2}; integrity{'source_unchanged': True, 'inputs_unchanged': True, 'benchmark_unchanged': True}; artifacts/data/5pourghe/vlm-household-agents/results/coffee_render_gl33_diagnostic_20261224T152806+0100. No task acceptance, training/reference selection, model requests or optimizer updates.

- [2026-12-24T15:29:42+01:00] Clamped OpenGL request also mismatched; actual engine log still reports4.5core, so cannot claim a verified3.3backend switch. Final targeted model-free check re-applies the exact same reported full agent/camera pose using collision-checked TeleportFull before initial capture, retaining pre-refresh raw metadata/image to check hidden view-transform history. High quality/default renderer;0Player/modelactions; no selected episode/reference/training. Artifacts /data/5pourghe/vlm-household-agents/results/coffee_render_pose_refresh_20261224T152942+0100; scheduled follow-up registered.

- [2026-12-24T15:30:23+01:00] Model-free rendering diagnostic completed; comparison{'baseline_equal': False, 'all_seeded_equal': False, 'paired_images': {'baseline': False, 'seeded_1': False, 'seeded_2': False, 'seeded_3': False}, 'zero_model_and_player_actions': True, 'all_initial_equal': False, 'all_captures_equal': False, 'fresh_processes': 2}; integrity{'source_unchanged': True, 'inputs_unchanged': True, 'benchmark_unchanged': True}; artifacts/data/5pourghe/vlm-household-agents/results/coffee_render_pose_refresh_20261224T152942+0100. No task acceptance, training/reference selection, model requests or optimizer updates.

- [2026-12-24T15:31:04+01:00] Same-pose camera refresh diagnostic also failed exact PNG pairs despite unchanged reported agent/camera positions. No tested renderer configuration is accepted. Archived all unaccepted provisional integration/helper/tests at results/coffee_render_repair_unaccepted_draft_20261224T153104+0100 and restored ONLY this turns4modified production scripts byte-for-byte from pre-turn immutable handoff source. No full proof/trainer launched; original strict PNG gate, scene hook, dataset, model weights and all failed attempts remain intact. Preparing a separate disabled offline bounded-rendering proposal for explicit review because AGENTS.md prohibits weakening existing gates.

- [2026-12-24T15:33:57+01:00] Rendering investigation closed with no accepted exact-rendering fix after 9model-free diagnostics/20fresh starts; seed/thread/hash/Unity-direct/Low-quality/clamped-GL/same-pose controls all failed independent reproducibility (two first pairs were coincidentally exact, rejected by confirmation). All integrity categories true; engine-internal cause unresolved. Original scene full native/replay success remains valid, original proof still failed solely at exactPNG; no new native/reference acceptance, labels, optimizer updates or training. Four production scripts restored exactly to pre-turn immutable handoff versions; unaccepted draft archived. Added disabled offline experimental/render_start_review proposal: exact full reported metadata (only clocks/unique content-order normalization), maxRGB2/255 plus mean0.25/255, unmodified original1024RGB. Original unchanged proof would meet proposed bound with mean0.167199/255 and exact reported state; this is explicitly NOT identical model input, production acceptance or retrospective proof success.7 meaningful proposal negative/positive tests and51 existing focused checks pass after restoration. Enabling changes the existing gate and needs explicit user approval under AGENTS.md; preparing that review question, no dependent work launched. Report reports/coffee_render_reproducibility_2026-12-24.md; offline evidence /data/5pourghe/vlm-household-agents/results/coffee_render_start_proposal_20261224T153355+0100.

- [2026-12-24T15:34:37+01:00] Reviewed/acknowledged all9completed rendering diagnostics in local scheduled follow-up, preventing duplicate continuation/messages. No simulator/trainer job remains active; the15-minute cron remains installed. No next dependent stage is authorized while the exact-image gate remains failed; explicit protocol decision is pending. Appended current outcome and detailed investigation link to the scene repair report.

- [2026-12-24T16:06:18+01:00] User explicitly approved bounded-render start comparison with condition to revert if anything breaks or worsens. Created exact pre-edit backup/rollback manifest at /data/5pourghe/vlm-household-agents/results/coffee_bounded_start_rollout_20261224T160618+0100. Will keep default strict behavior for unconfigured jobs, pin approved2/255 maximum +0.25/255 mean bounds and exact reported physical state, preserve failed proof, verify fresh starts before training, and restore previous integration automatically on failed proof/runtime/checks or unsuccessful/regressing candidate. Current balanced model/default and dataset remain unchanged.

- [2026-12-24T16:12:06+01:00] Implemented user-approved opt-in bounded-render-start-v1 in coffee_start_matching.py, scene proof and official evaluation. Default strict jobs unchanged. Full raw metadata checked exactly except clocks/unique content-ID order; maxRGB2/255, mean0.25/255; no image processing or task/model input substitution. Evaluation independently captures actual initial image/metadata and checks capture SHA against the original first model-step image; reports exact vs bounded starts separately. New proof reuses immutable successful native/repair/replay traces from the original image-only failure, keeps that failure untouched, and runs two new ordinary High-quality starts. Added all9startup preflight before loader/optimization; no student calls/actions there. Added detached coordinator with pinned source and exact pre-edit rollback backups: any stage failure or failed candidate improvement/retention rule restores previous source bytes, preserves later user edits as explicit conflicts, retains current model/default and all artifact evidence.11 new focused checks (state/view/bbox/unknown-field/visual bounds, strict-default/opt-in integration, exactPNG-with-statechange rejection and rollback preservation) plus51existing focused checks pass; syntax/whitespace checks pass. Launching one fixed background rollout at /data/5pourghe/vlm-household-agents/results/coffee_bounded_start_rollout_20261224T160618+0100; no tuning/outcome-selected retries or new optimizer updates yet.

- [2026-12-24T16:12:06+01:00] User-approved bounded start rollout finalized failed; phaselaunching_proof; rollback{'reason': "ModuleNotFoundError: No module named 'check_background_progress'", 'restored': ['scripts/coffee_start_matching.py', 'scripts/verify_coffee_starts.py', 'scripts/run_bounded_coffee_rollout.py', 'scripts/verify_coffee_scene_setup.py', 'scripts/run_coffee_takeover_training.py', 'scripts/evaluate_coffee_qlora.py', 'tests/test_bounded_start_rollout.py'], 'conflicts': [], 'finished_berlin': '2026-12-24T16:12:06+01:00', 'state': 'restored', 'model_default_changed': False}; artifacts/data/5pourghe/vlm-household-agents/results/coffee_bounded_start_rollout_20261224T160618+0100. Current/default model and all historical/failed artifacts retained.

- [2026-12-24T16:13:12+01:00] First approved rollout failed during import before proof creation/engine/model/training: frozen source snapshot omitted check_background_progress.py. Actual automatic rollback restored all7tracked files (including removing newly introduced files/tests),0conflicts, current/default model unchanged. Failure/source/rollback evidence retained at /data/5pourghe/vlm-household-agents/results/coffee_bounded_start_rollout_20261224T160618+0100. This is a packaging defect, not a simulator/task outcome; repairing the missing frozen dependency and adding an isolated frozen-bundle import preflight before one new launch. New baseline backup/rollback root /data/5pourghe/vlm-household-agents/results/coffee_bounded_start_rollout_20261224T161312+0100; no original task retry or accepted outcome replacement.

- [2026-12-24T16:13:53+01:00] Fixed bootstrap snapshot by including check_background_progress.py; added an actual isolated dependency-import preflight in the copied package (workspace cannot fill missing imports).9focused production comparison/rollback checks plus51existing checks pass after repair; previous11-check integration result and actual first-launch restoration retained in earlier entry. Launched fresh same-plan pre-action packaging retry at /data/5pourghe/vlm-household-agents/results/coffee_bounded_start_rollout_20261224T161312+0100, with separate rollback baseline. No task/seed/model/optimizer recipe change and no accepted/failing simulator outcome rerun. Scheduled follow-up registered; successful frozen bootstrap is recorded in bootstrap_result.json.

- [2026-12-24T16:13:54+01:00] User-approved bounded start rollout finalized failed; phaselaunching_proof; rollback{'reason': 'ValueError: Track an existing project result directory with status.json', 'restored': ['scripts/coffee_start_matching.py', 'scripts/verify_coffee_starts.py', 'scripts/run_bounded_coffee_rollout.py', 'scripts/verify_coffee_scene_setup.py', 'scripts/run_coffee_takeover_training.py', 'scripts/evaluate_coffee_qlora.py', 'tests/test_bounded_start_rollout.py'], 'conflicts': [], 'finished_berlin': '2026-12-24T16:13:54+01:00', 'state': 'restored', 'model_default_changed': False}; artifacts/data/5pourghe/vlm-household-agents/results/coffee_bounded_start_rollout_20261224T161312+0100. Current/default model and all historical/failed artifacts retained.

- [2026-12-24T16:14:33+01:00] Floor9 versioned setup proof finalized completed; verification{'passed': True, 'checks': {'native_full_task': True, 'replay_full_task': True, 'replay_all_actions': True, 'replay_actual_coffee': True, 'replay_labels_valid': True, 'replay_within_native_budget': True, 'paired_initial_agent': True, 'paired_zero_model_actions': True, 'same_fixture_pose': True, 'all_semantic_states_preserved': True, 'paired_approved_start': True, 'paired_initial_goals_and_task_state': True}}; integrity{'source_unchanged': True, 'inputs_unchanged': True, 'benchmark_unchanged': True}; artifacts /data/5pourghe/vlm-household-agents/results/coffee_bounded_start_rollout_20261224T161312+0100/proof. Original failed scene preserved; no training updates or added labels.

- [2026-12-24T16:15:43+01:00] Second launch passed isolated imports, then coordinator registration failed because the frozen scheduler module derives PROJECT from its own relocated source path. Actual rollback again restored7files with0conflicts and no model updates. Its already-launched immutable proof finished independently: all12gates pass (including approved full-state/RGB match and original native/replay task/coffee/budget), all3integrity categories true at16:14:33. Preserve/reuse that completed proof at /data/5pourghe/vlm-household-agents/results/coffee_bounded_start_rollout_20261224T161312+0100/proof; no new scene rollout or outcome retry. Correcting registration to the existing workspace CLI (as prior handoff does), recording child job before registration, and using a fresh rollback root /data/5pourghe/vlm-household-agents/results/coffee_bounded_start_rollout_20261224T161543+0100 for the packaging-only continuation.

- [2026-12-24T16:16:42+01:00] Independently re-attested completed bounded scene proof via production load_setup_proof; actual workspace scheduler CLI registration now succeeds. Fixed coordinator registration to use that real CLI and record the child before registering; no relocation-dependent PROJECT import. Added two registration regression checks (9current focused checks pass). Monitoring audit also found earlier direct helper calls had placed this turns tracker config/status in the project root instead of DEFAULT_ROOT. Archived those self-generated untracked files at /data/5pourghe/vlm-household-agents/results/coffee_bounded_start_rollout_20261224T161543+0100/monitoring_migration, migrated/acknowledged their11reviewed terminal jobs into the real cron store without dispatch, removed only the misplaced generated copies, and registered/acknowledged the reviewed passed proof. Previous claim of registering those direct calls with actual cron was inaccurate; actual scheduled store is now corrected. No task/model/training rerun or weakened policy.

- [2026-12-24T16:17:10+01:00] Launched corrected packaging-only continuation at /data/5pourghe/vlm-household-agents/results/coffee_bounded_start_rollout_20261224T161543+0100, reusing the completed/passed fresh bounded scene proof without rerunning its starts/native/replay. Frozen bundle import preflight passes. Registration uses actual workspace CLI and real DEFAULT_ROOT cron store; reviewed startup failures are acknowledged. Coordinator pins enabled files and exact backups (also saves active test source), restores them on any failed gate/runtime or unsuccessful candidate selection, and retains current/default model. Nine-task startup preflight remains before optimization. No new optimizer updates at launch.

- [2026-12-24T16:18:50+01:00] Corrected approved rollout confirmed running: coordinatorrunning/training_and_evaluation, childrunning/freezing_dataset, training_started=False. Actual cron store contains both coordinator and training jobs. Re-attested fresh kitchen proof passes all12checks/all3integritycategories; match kind bounded, exactreportedstateTrue, maxRGB2/255 and mean0.183462/255. Original failed proof remains unchanged. All9startup checks still precede optimization; no new model improvement/evaluation claim. Actual two complete startup-error rollbacks with0conflicts are preserved; corrected registration/bootstrap guards active. Full implementation/validation/rollback details in reports/coffee_bounded_start_activation_2026-12-24.md; live reports and status update automatically.

- [2026-12-24T16:19:03+01:00] Natural recovery training pipeline entered reference_heldout_prefilled_16; /data/5pourghe/vlm-household-agents/results/coffee_bounded_start_rollout_20261224T161543+0100/training/status.json.

- [2026-12-24T16:20:04+01:00] Natural-recovery training pipeline finalized failed, phase reference_heldout_prefilled_16; outcomeNone; integrity{'source_sha256': True, 'preserved_input_sha256': True, 'intent_unchanged': True}. Evidence /data/5pourghe/vlm-household-agents/results/coffee_bounded_start_rollout_20261224T161543+0100/training/status.json; report /data/5pourghe/vlm-household-agents/reports/coffee_bounded_start_rollout_2026-12-24.md. Parent/base/baseline/data and failed attempts preserved; one fixed checkpoint, no automatic retry.

- [2026-12-24T16:20:11+01:00] User-approved bounded start rollout finalized failed; phasetraining_and_evaluation; rollback{'reason': 'ValueError: Gated training/evaluation stopped with a failure', 'restored': ['scripts/coffee_start_matching.py', 'scripts/verify_coffee_starts.py', 'scripts/run_bounded_coffee_rollout.py', 'scripts/verify_coffee_scene_setup.py', 'scripts/run_coffee_takeover_training.py', 'scripts/evaluate_coffee_qlora.py', 'tests/test_bounded_start_rollout.py'], 'conflicts': [], 'finished_berlin': '2026-12-24T16:20:11+01:00', 'state': 'restored', 'model_default_changed': False}; artifacts/data/5pourghe/vlm-household-agents/results/coffee_bounded_start_rollout_20261224T161543+0100. Current/default model and all historical/failed artifacts retained.

- [2026-12-24T16:27:54+01:00] User update: reviewed stopped approved rollout /data/5pourghe/vlm-household-agents/results/coffee_bounded_start_rollout_20261224T161543+0100. Native heldout_prefilled_16 consumed coffee (audited drink event/goal true), then its scripted basin-clearing plan picked up WineBottle and attempted Put WineBottle in Sink; simulator rejected Sink_4c546307 as NOT a receptacle. Mug wash/storage goals failed and the native reference gate stopped before all-nine startup preflight/loader/smoke/full training/student evaluation. This is a teacher/planner reference failure, not a measured Qwen regression. Both supervisor PIDs exited. Independently verified all seven rollback manifest entries against original SHA/absence: all restored, no conflicts, current/default model unchanged, zero new optimizer updates. Separate passed Floor9 proof and failed Floor16 artifacts retained. Both terminal jobs reviewed/acknowledged in actual cron store. Proposed next step is investigate legal receptacle selection while clearing SinkBasin, without task replacement or gate relaxation; no new repair/retry launched during this status update. Details: reports/coffee_floorplan16_reference_failure_2026-12-24.md.

- [2026-12-24T16:50:42+01:00] User authorized fixing the actual placement blocker. Added opt-in coffee_placement_guard.py: filter official PUT candidates by live receptacle affordance/held status, preserve official ordering/fallback and original type compatibility; explicit invalid targets get a concrete rejection, never substituted. verify_coffee_teacher.py exposes --placement-guard and records raw initialization metadata. Six focused guard regressions and five existing teacher evidence/queue checks pass. Launched frozen background verification /data/5pourghe/vlm-household-agents/results/coffee_placement_guard_20261224T164800+0100 (PID409513), fixed original Floor16 prefilled seed2026122403 plus Floor7 dirty retention seed20261217, native/recording/independent replay and media/action-budget/full-goal gates. Source/input hashes pinned; automatic entry-point/guard rollback on failure, original failed Floor16 artifacts untouched. Actual server-local cron registration verified; no inference/training/default-model changes. Detailed live report reports/coffee_placement_guard_2026-12-24.md.

- [2026-12-24T16:57:15+01:00] Placement repair original fixed Floor16 now passes native, recorded teacher, and independent official replay: 22 native/replay actions, all replay actions and coffee/cleanup/storage goals passed; same audited initial task state as original failed case. Replay guard receipts show no rejected/changed placement candidates. Dirty Floor7 retention still running. Prepared integration in /tmp/coffee-placement-stage to reuse the verified fixed native reference and apply the exact hash-pinned guard equally to both inference arms; no task/seed/data/recipe changes. Draft tests: 8 training gate, 13 evaluation, 9 bounded-start checks passed using draft source (the first system-Python bounded check lacked NumPy; rerun passed in pinned project venv). Existing live-version 21 checks also passed but are not substituted for draft verification. No bounded live activation or training launch yet. Prepared separate rollback backups at /data/5pourghe/vlm-household-agents/results/coffee_placement_resume_20261224T165715+0100.

- [2026-12-24T16:59:37+01:00] Activating separately versioned continuation at /data/5pourghe/vlm-household-agents/results/coffee_placement_resume_20261224T165715+0100: retains actual passed Floor16 native/recording/replay evidence, waits for entire two-case placement proof/process exit before trainer launch, then re-attests and reuses the successful reference (never retries failed task/seed for a better outcome). Exact verified guard SHA applied equally to current/candidate evaluation arms; invalid explicit PUT targets rejected rather than redirected. Approved bounded-start integration restored only for this gated continuation, same physical-state/RGB limits; all-nine startup preflight remains before loader/optimization. Existing fixed datasets/540 mix, model parent, tasks/seeds, budgets, training recipe, and selection rule unchanged. New integration gate test confirms failed placement proof never launches trainer and triggers rollback; 59 focused checks total including earlier 11 guard/teacher checks. Exact pre-activation backups include eight source/test files; failed continuation rolls those back while preserving separate placement fix proof/current model and all failed attempts. Original failed Floor16 reference remains unchanged. Launch/bootstrap/cron confirmation follows.

- [2026-12-24T17:00:39+01:00] Confirmed background continuation launched PID410816 with successful actual frozen dependency-import bootstrap; state running/verifying_placement, waiting on dirty7 placement proof before trainer launch. Both coordinator/proof are in actual server-local cron store; crontab entry verified. Original fixed Floor16 passes native/recorded/independent replay with22/22 successful actions, native soft budget33, coffee/clean/store goals true, media22current/21previous pairs and exact audited initial state vs failed case. Replay guard receipts contain no changed/rejected candidates. Training remains unstarted; no model/default changes. Implementation/results/limits documented in reports/coffee_placement_fix_2026-12-24.md; detailed live guard/pipeline reports update automatically.

- [2026-12-24T17:08:18+01:00] Placement guard proof finalized completed; cases ['heldout_prefilled_16', 'retention_dirty_7']; integrity {'source_unchanged': True, 'inputs_unchanged': True}; rollback None. Evidence /data/5pourghe/vlm-household-agents/results/coffee_placement_guard_20261224T164800+0100; report reports/coffee_placement_guard_2026-12-24.md. No inference/optimizer updates.

- [2026-12-24T17:10:35+01:00] Natural recovery training pipeline entered start_preflight; /data/5pourghe/vlm-household-agents/results/coffee_placement_resume_20261224T165715+0100/training/status.json.

- [2026-12-24T17:16:35+01:00] Natural recovery training pipeline entered loader; /data/5pourghe/vlm-household-agents/results/coffee_placement_resume_20261224T165715+0100/training/status.json.

- [2026-12-24T17:18:11+01:00] Official Qwen training-loader validation finalized: passed; validated 726 examples, 363 actual batches. Pinned upstream/processor metadata and details /data/5pourghe/vlm-household-agents/results/coffee_placement_resume_20261224T165715+0100/training/loader/result.json; report /data/5pourghe/vlm-household-agents/results/coffee_placement_resume_20261224T165715+0100/training/loader_report.md. Context checks {"512": {"truncated_examples": 726, "lost_all_action_labels": 726, "partial_action_labels": 0}, "4096": {"truncated_examples": 726, "lost_all_action_labels": 726, "partial_action_labels": 0}, "8192": {"truncated_examples": 0, "lost_all_action_labels": 0, "partial_action_labels": 0}, "16384": {"truncated_examples": 0, "lost_all_action_labels": 0, "partial_action_labels": 0}}. No model weights loaded, training, optimizer, forward pass, GPU allocation, baseline edits, commit or push.

- [2026-12-24T17:18:16+01:00] Natural recovery training pipeline entered smoke; /data/5pourghe/vlm-household-agents/results/coffee_placement_resume_20261224T165715+0100/training/status.json.

- [2026-12-24T17:21:16+01:00] Natural recovery training pipeline entered pilot; /data/5pourghe/vlm-household-agents/results/coffee_placement_resume_20261224T165715+0100/training/status.json.

- [2026-12-24T18:30:15+01:00] User follow-up: independently re-attested completed placement proof against trainer intent; native/replay full-task successes22/22 Floor16 and39/39 dirty7, coffee/clean/store/labels/media/budgets all passed, replay guard no-op. Both source/input proof integrity categories true. All9startup checks passed:6exact PNG +3approved bounded RGB, exact reported state all9. Loader726examples (540/96/90) and five-update smoke passed. Full Qwen adapter continuation is actively running 92/540microsteps, 23/135updates; GPU100% at prior device check, trainer/supervisor alive. Verified frozen trainer source SHA and unchanged parent adapter SHA; full run restarted parent, not smoke. No completed candidate/evaluation improvement claim. Existing supervisor advances validation/save/reload/nine-task evaluation; actual cron tracking verified for proof/coordinator/training. Appended verified update to reports/coffee_placement_fix_2026-12-24.md; detailed pipeline report remains reports/coffee_bounded_start_rollout_2026-12-24.md.

- [2026-12-24T22:01:02+01:00] Natural recovery training pipeline entered evaluation; /data/5pourghe/vlm-household-agents/results/coffee_placement_resume_20261224T165715+0100/training/status.json.

- [2026-12-25T03:59:45+01:00] Natural-recovery training pipeline finalized completed, phase finished; outcome{'meets_predeclared_selection_rule': False, 'matched_totals': {'current_adapter': 4, 'takeover_candidate': 3}, 'observed_totals': {'current_adapter': 5, 'takeover_candidate': 4}, 'all_starts_matched': False, 'matched_task_count': 8, 'primary_three_all_pass': False, 'regressions': ['extra_dirty_19', 'heldout_empty_9'], 'gains': ['extra_prefilled_3'], 'heldout_matched_totals': {'current_adapter': 2, 'takeover_candidate': 1}, 'selected_arm': 'current_adapter', 'selection_scope': 'experiment-local checkpoint selection; no global model default change', 'interpretation': 'retain current checkpoint; candidate did not meet the fixed improvement rule', 'generalization': 'three held-out coffee kitchens are a small test, not broad reliability evidence'}; integrity{'source_sha256': True, 'preserved_input_sha256': True, 'intent_unchanged': True, 'dataset_unchanged': True, 'experiment_plan_unchanged': True}. Evidence /data/5pourghe/vlm-household-agents/results/coffee_placement_resume_20261224T165715+0100/training/status.json; report /data/5pourghe/vlm-household-agents/reports/coffee_bounded_start_rollout_2026-12-24.md. Parent/base/baseline/data and failed attempts preserved; one fixed checkpoint, no automatic retry.

- [2026-12-25T03:59:49+01:00] User-approved bounded start rollout finalized failed; phasetraining_and_evaluation; rollback{'reason': 'ValueError: Candidate failed improvement/retention rule; restore previous integration', 'restored': ['scripts/verify_coffee_scene_setup.py', 'scripts/run_coffee_takeover_training.py', 'scripts/evaluate_coffee_qlora.py', 'scripts/verify_coffee_starts.py', 'scripts/coffee_start_matching.py', 'scripts/run_bounded_coffee_rollout.py', 'tests/test_bounded_start_rollout.py', 'tests/test_placement_pipeline.py'], 'conflicts': [], 'finished_berlin': '2026-12-25T03:59:49+01:00', 'state': 'restored', 'model_default_changed': False}; artifacts/data/5pourghe/vlm-household-agents/results/coffee_placement_resume_20261224T165715+0100. Current/default model and all historical/failed artifacts retained.

- [2026-12-25T04:03:24+01:00] Scheduled terminal follow-up verified final fixed training/evaluation outcome:540microsteps/135updates completed, validation NLL0.09211798->0.08745977, save/reload passed. Independently recomputed all18plan/audit full-success/actual-coffee summaries, all9initial match reports, counts/selection outcome, and all5final integrity categories (alltrue). Controlled8matched tasks: current4/8 vs candidate3/8; gain extra_prefilled_3, regressions extra_dirty_19 and heldout_empty_9. Ninth pair original_17 excluded for136reported physical-field differences despite identical PNG/agent; both observed passes, raw9totals5vs4are not controlled. Primary dirty-mug task also failed; candidate rejected without retry/tolerance or task/seed/recipe changes. Automatic rollback03:59:49 restored all8source/test entries; independent originalSHA/absence checks alltrue,0conflicts; current parent/default unchanged, candidate archived (SHA6692418da2cda8f64f1717fc1bab6e684e0c0a7fb2f061b365eb09702c6ed32a). Supervisor/trainer/server410816/411286/421306 exited, GPU0%/39MiB at check. Separate teacher placement fix/proof remains; both arms passed original Floor16. Failure traces show skipped brewing after cleanup on dirty19 and repeated invisible Egg pickup failures leaving cleanup incomplete on empty9; causal training explanation unproven. No new experiment/worker launched. Terminal jobs reviewed/acknowledged, fifteen-minute cron preserved. Full task table/evidence/next proposed work: reports/coffee_takeover_final_comparison_2026-12-25.md; receipt /data/5pourghe/vlm-household-agents/results/coffee_placement_resume_20261224T165715+0100/followup_verification_2026-12-25.json.

- [2026-12-25T04:06:34+01:00] Duplicate child terminal follow-up confirmed same already-reviewed rejected candidate; no new training/evaluation run or experiment. Rechecked outcome against prior independent18-rollout/9-start receipt, current selection, all8rollback originalSHA/absence entries, unchanged parent SHA and exited410816/411286/421306. Diagnosed scheduler acknowledgement race: parent checker held pre-review attempted state and missed disk acknowledgement, then dispatched child at04:04:22. Added per-job/per-terminal-fingerprint durable acknowledgement files consulted before dispatch so stale aggregate status cannot erase a reviewed event; changed outcomes remain eligible. All11scheduler checks pass (3new race/change regressions). Verified durable records for actual parent/child; before-edit source/test backups and receipt /data/5pourghe/vlm-household-agents/results/background_followup/acknowledgement_race_repair_20261225T040541+0100. Cron command/timing retained, no bypass of active writer. Details reports/background_followup_acknowledgement_race_2026-12-25.md; model findings unchanged in reports/coffee_takeover_final_comparison_2026-12-25.md.

- [2026-12-25T13:59:45+01:00] User-requested status update: terminal experiment outcome unchanged (current4/8matched full successes, candidate3/8; one unmatched pair excluded); all135updates had completed, candidate rejected and rollback restored with0conflicts/current model retained. Coordinator/trainer remain exited, no active tracked jobs, GPU0%/39MiB. Local monitor last checked13:45Berlin; both durable acknowledgement records remain present, no new model training/evaluation run or code change during this status check. Existing proposed next work remains unfinished-subgoal tracking and repeated pickup/instance-grounding failures, before designing another training experiment. Full verified results: reports/coffee_takeover_final_comparison_2026-12-25.md.

- [2026-12-25T14:27:18+01:00] User authorized next step: implemented opt-in pending-goal/truthful-FIND runtime intervention, retaining the current balanced adapter. Source inspection and actual frozen _do_manual_action regression establish FIND can swallow AgentFailure and return a supposedly found invisible instance. New wrapper rejects that false success, preserves official candidate fallback/navigation/counting/limits; no extra/replaced action. Added explicit unfinished consume/wash-after-drink/store ledger from existing visible/held physical action evidence and successful blocker-relocation reminders; no hidden task goals/locations. Earlier Dec22 observation-only failure reviewed and preserved, so this is separately versioned with concrete executor correction, not a repeat of that prompt. Forty focused tests pass (8new runtime/actual frozen FIND/patch,19observed-state,10private patch,3acceptance). Preparing immutable same-weight four-case comparison at /data/5pourghe/vlm-household-agents/results/coffee_goal_recovery_20261225T142613+0100: original dirty28, dirty19, corrected empty9, prefilled16 retention, same original reference hashes/budgets, approved start bounds unchanged, same placement guard both arms. No rejected-candidate reuse, training/default changes or outcome retries. Source/input hashing/bootstrap underway; background launch/cron confirmation will be recorded separately.

- [2026-12-25T14:28:37+01:00] Confirmed frozen goal-recovery diagnostic launched PID434519 / evaluator434524 / model server434525 at /data/5pourghe/vlm-household-agents/results/coffee_goal_recovery_20261225T142613+0100. Actual external simulator-worker environment bootstrap imported patched official Scenario/Player and installed hooks successfully, no engine/model actions during bootstrap. All frozen source hashes and both identical retained parent adapter SHAs independently checked; exact original task refs/budgets retained. Official control arm has executed FIND/PICKUP Mug and inference events are recorded; intervention-arm task outcomes are still pending. Zero new optimizer updates/default changes. Actual new job is registered in local cron store and fifteen-minute crontab entry verified. Supervisor will finish all8fixed rollouts, audit actual model prompts/action counts/truthful-FIND evidence and unchanged source/inputs, then apply predeclared4-task gain/retention/start-matching rule. Failed/ineligible isolated variant stays undeployed; no repeated outcome-selected rerun. Live report reports/coffee_goal_recovery_2026-12-25.md.

- [2026-12-25T15:38:29+01:00] User-requested partial update: fixed same-weight runtime comparison still running (supervisor434519/evaluator434524/server434525 alive; fresh inference15:37:19, active second-task intervention worker). First pair original_16 finished: current failed37steps/14failed actions (Max_Failures); intervention failed69steps/19failed actions (Max_Steps); neither consumed coffee. Actual last intervention trace repeatedly FINDs Mug/DishSponge and attempts PICKUP Mug while already holding the clean empty mug, despite explicit coffee-priority and occupied-hand feedback. This is observed failure to follow the provided state, not missing prompt injection; causal model explanation remains unproven. Independently checked69counted decisions/69receipts/69actual prompts with validSHA and unfinished-goal context, zero invisible-FIND success receipts and zero truthful-FIND rejections in that case (therefore that executor correction was not exercised there). All14frozen source hashes still match. No acceptance/improvement claim: this first failure already prevents the all-three-problem-cases-pass gate; remaining fixed tasks continue to measure other effects/retention without retries or protocol changes. Final start matching and full input-integrity audit remain pending. No new training/optimizer/default change; fifteen-minute cron remains installed. Partial receipt /data/5pourghe/vlm-household-agents/results/coffee_goal_recovery_20261225T142613+0100/followup_verification_2026-12-25T1538.json; live report reports/coffee_goal_recovery_2026-12-25.md.

- [2026-12-25T15:38:44+01:00] Update during verification: third of8rollouts completed, extra_dirty_19 intervention also failed75steps/17failed actions without consuming coffee. Its current-runtime comparison has now started automatically; preceding second-task-running observation was accurate before this completion. Both completed intervention cases failed, so runtime variant is already ineligible for adoption under the fixed rule; rest of declared comparison remains in progress for diagnostic/retention evidence. No rerun or changes launched.

- [2026-12-25T17:28:56+01:00] Coffee pending-goal/truthful-FIND diagnostic finalizedcompleted; outcome{'meets_fixed_rule': False, 'matched_task_count': 4, 'matched_totals': {'current_runtime': 3, 'goal_recovery': 0}, 'gains': [], 'regressions': ['extra_dirty_19', 'heldout_empty_9', 'heldout_prefilled_16'], 'all_three_problem_cases_pass': False, 'recommended_runtime': 'current_runtime', 'automatic_default_change': False, 'new_optimizer_updates': 0, 'scope': 'four exposed development diagnostics, not generalization evidence'}; integrity{'source_sha256': True, 'input_sha256': True}. Evidence/data/5pourghe/vlm-household-agents/results/coffee_goal_recovery_20261225T142613+0100; report reports/coffee_goal_recovery_2026-12-25.md. Same retained weights, zero optimizer updates/default changes.

- [2026-12-25T20:17:30+01:00] Scheduled terminal follow-up independently verified all8official rollouts/4start reports and acceptance outcome: current3/4 full successes, goal-recovery0/4, no gains, regressions dirty19/empty9/prefilled16; primary dirty28 bothfailed. Intervention drank coffee only empty9/prefilled16 but failed washing/storage. All4starts have exact reported physical state;3exactPNG+1approved bounded pair (Floor9 max2/255, mean0.170027/255). Recomputed226actual intervention prompt hashes/context/count receipts; truthful-FIND rejection fired0times, so its independent effect is untested; bundled prompt additions cannot be causally separated here. All14frozen source/19,343input hashes and identical retained parent/arm weightSHA verified;0optimizer updates. Traces show held/invisible mug pickup repetition and misplaced navigation/cleanup actions despite correct feedback. Supervisor/evaluator/server434519/434524/434525 exited, no experiment worker/GPUcompute process; GPU0%/39MiB. Reject isolated intervention, current/default runtime/weights retained, no rollback needed because never deployed; genuine outcome failure, no retry/repair/new experiment or training launched. Proposed next work remains offline action-selection/feedback-boundary diagnosis; no dependent success step is eligible. Local15-minute cron remains available; terminal acknowledgement follows. Full final report reports/coffee_goal_recovery_2026-12-25.md; receipt /data/5pourghe/vlm-household-agents/results/coffee_goal_recovery_20261225T142613+0100/followup_verification_final_2026-12-25.json. Initial ordinary sandbox read commands failed bwrap loopback setup before execution; approved escalated read-only verification succeeded.

- [2026-12-25T20:17:52+01:00] Terminal diagnostic acknowledged in actual server-local cron store; independent acknowledged(DEFAULT_ROOT, job, fingerprint(status)) check passed. Inspector returned another_check_active because the current scheduled checker owns its lock; this does not represent a second continuation or failed acknowledgement. Durable marker preserves review across stale aggregate writes; cron stays enabled, no duplicate worker/next experiment started.

- [2026-12-26T00:26:55+01:00] User requested a recommendation after rejected goal-recovery intervention. Reviewed newest progress and independently verified final report; recommendation ONLY, no implementation/model calls/new run: retain current runtime (3/4 vs0/4), diagnose the earliest harmful action/recovery decisions from saved traces and exact images/prompts/receipts, then select one narrow correction. Existing occupied-hand guard already rejects impossible pickups; adding that guard again is not a new fix. Candidate direction for review is use already observed inventory/visibility and explicit failure feedback to exclude known-impossible choices while their preconditions remain false, so rejection can lead to a different model-selected action; preserve official action loop/counts/budgets, no automatic task script or hidden-state guidance. This is a hypothesis, not a demonstrated remedy; exact intervention must follow offline diagnosis, and repeated FIND/actions must remain allowed when observation/state changes justify them. Any later evaluation should compare one declared change with unchanged current weights, fixed tasks/seeds/gates and retention checks, preserve failures and avoid outcome-selected retries. Further training should wait until recovery failure source and correction examples are established. Bundled prompt changes regressed; truthful-FIND rejection was never exercised, so cannot attribute regressions to it or claim its isolated benefit. No new experiment/training/search or deployment authorized/launched in this advice turn; next proposed immediate work is offline failure analysis using existing artifacts. Evidence: reports/coffee_goal_recovery_2026-12-25.md.

- [2026-12-26T00:48:33+01:00] User authorized independent completion of proposed analysis/fix/test. Completed offline audit of442requests (216current/226rejected): prompt/response/current+previous-image receipt identity allchecked;12screens visually reviewed/13cases saved. Accurate state/errors were actually supplied; detailed history preserves failures even when last-failure field clears after FIND. Rejected arm63failures=43visibility+15occupied+3incompatible+dirty/empty2; control25failures. New actionable retained-runtime finding: dirty28 advertises cached SaltShaker despite0initial instances, then makes10missing-candidate requests (9afterfirstexpliciterror); scene cache vocabulary is not live availability. Source cache list built once before loop. Selected a single narrower opt-in correction on retained runtime: exclude a cached type only after exact plain-FIND no-candidate feedback, restore upon fresh visible/held evidence; do not infer absence from invisibility/other errors or expose hidden scene inventory. Implementation and one fixed four-task comparison now authorized/preparing, unchanged weights/tasks/seeds/limits/gates, no bundled goal prompt or training. Corrected actions inferred in analysis remain unverified recommendations, not new training labels. Read inputs unchanged; zero model/simulator/optimizer actions during analysis. Report reports/coffee_failure_analysis_2026-12-26.md; artifacts /data/5pourghe/vlm-household-agents/results/coffee_failure_analysis_20261226T004626+0100; reviewZIP12.1MiB.

- [2026-12-26T00:53:58+01:00] Implemented isolated explicit-find-availability-v1: CandidateAvailability learns only exact canonical plain-FIND no-candidate errors; offered cached types/current parser whitelist filter known exclusions; fresh visible/held instance restores, unrelated success does not; hidden/unseen metadata alone never restores. No new goal/context paragraphs, executor navigation changes, scripted substitutes or free retries. Private patch changes exactly2files (official model_tester plusnewruntime module), preserving official action loop/failurecounts/limits/goals.15focused tests passed: actual frozen-source patch, saved primary loop, wrong-error negative cases, future-created/multiple-instance types, observation restore, episode isolation and fixed acceptance gates. Actual existing parser independently rejects excluded SaltShaker without aliasing it to a different object. Added detached frozen four-task supervisor/evaluator adapter and actual-worker bootstrap; unchanged retained adapter, fixed task refs/seeds/limits/start policy/placement guard, no training/default adoption. Preparing /data/5pourghe/vlm-household-agents/results/coffee_candidate_availability_20261226T005358+0100; final frozen bootstrap/launch/cron still pending. Offline analysis report reports/coffee_failure_analysis_2026-12-26.md.

- [2026-12-26T00:55:27+01:00] Confirmed one fixed candidate-availability comparison launched detached supervisor446604/evaluator446610/server446611 at /data/5pourghe/vlm-household-agents/results/coffee_candidate_availability_20261226T005358+0100. Actual external simulator-worker bootstrap passed: private2-file patch imports official model_tester and runtime; actual frozen parser rejects excluded SaltShaker instead of redirecting it. All13frozen source hashes rechecked; previous19,343pinned source/input chain revalidated by launcher, identical retained weights copied to botharms, references/seeds/limits/gates unchanged. Staterunning/official_evaluation; server loading, no task outcome yet. Exactly one GPUcompute process446611; duplicate-worker protection checked before launch and afterpreflight. Actual cronstore containsnewroot/enabledtrue and crontab15-minute entry verified.15focused tests passed plus syntax/whitespace checks; compact offline review ZIP27files/CRC clean. Supervisor performs8official rollouts, then audits exact actual request prompt/image/response receipts,2-file mutation scope, each exclusion against real failedFIND and offered/parser whitelist agreement, fixed gain/retention/start gates, and finalsource/input hashes. Newvariant remains opt-in/currentdefaultunchanged,0training/optimizer updates; no next experiment or training search auto-launch. Final model result pending; report reports/coffee_candidate_availability_2026-12-26.md, offline findings reports/coffee_failure_analysis_2026-12-26.md.

- [2026-12-26T00:55:57+01:00] Availability launch health confirmed: server446611 ready00:55:04 at localport41277; official original_16 control worker received Action:FIND Mug and began execution. This verifies actual inference/worker startup only, not intervention exercise or task success. Launch receipt /data/5pourghe/vlm-household-agents/results/coffee_candidate_availability_20261226T005358+0100/launch_verification.json; finalcomparison remains pending under scheduled follow-up.

- [2026-12-26T03:47:53+01:00] Candidate-availability diagnostic finalizedfailed; outcomeNone; integrity{'source_sha256': True, 'input_sha256': True}. Evidence/data/5pourghe/vlm-household-agents/results/coffee_candidate_availability_20261226T005358+0100; report reports/coffee_candidate_availability_2026-12-26.md. Zero training/default changes.

- [2026-12-26T04:16:31+01:00] Scheduled terminal follow-up: all8official rollouts finished, but supervisor audit failed before outcome.json with Exclusion lacks matching explicit failedFIND evidence; original failed status/logs preserved. Diagnosed logging-only off-by-one: official tester increments step_count atline797 before our post-action hook; hook used step_count+1, so actualD28 FIND SaltShaker was logged asD29 and after-files numbered2..N+1. Target exclusion occurred atcorrect time and is membership-based; numbering affected audit only. Saved traces show SaltShaker correctly removed fromofferedtargets afterD28, but model continued7requests rejected byparser, endingMaxRepeats withoutcoffee. Rawtotals3/4both, matched2/3both; dirty19 initialstates differ at10bboxfields andremainexcluded despiteidenticalPNG. No outcome retry/gate change/newexperiment allowed. Preparing separately documented offline audit repair /data/5pourghe/vlm-household-agents/results/coffee_availability_audit_repair_20261226T041631+0100, preserving originalsource/receipts. Will correct futurepost-action numbering tolen(player.plan.steps), add actualinjected-block regression, reconstruct corrected receipts with explicitprovenance and verify exact originaloutputs/integrity/gates withoutsimulator/model calls.

- [2026-12-26T04:22:47+01:00] Completed separate offline audit repair with zero model/simulator actions: /data/5pourghe/vlm-household-agents/results/coffee_availability_audit_repair_20261226T041631+0100. Original failed supervisor/source/receipts preserved; future post-action numbering fixed tolen(player.plan.steps), actual injected-block execution regression plus5negative normalization checks added.21focused tests pass. Proved originalcounter order and exact2..N+1post-file sequence; reconstructed onlywrong post-action timestamps/names and replayed all214availability states against exactsavederrors (restoretimestamps never shifted). Independently verified all415actual prompt/response/current+previous-image receipts (201current/214new), all8raw task/coffee summaries, all4start reports and unchangedgate. All13source/19,354input hashes match; originalevidence unchanged. Finalcontrolled3pairs: current2/3 vsnew2/3; raw4pairs3/4both, no gains/regressions. dirty19excluded for10Mug OBBcoordinate differences despiteexactPNG/pose; unchangedphysicalgate, no retry. Primarydirty28 bothfail/no coffee: filterexcludesSalt afteractualD28, butmodelrequestsit7moretimesD29–35, allparser-rejected/countedasfailures endingMaxRepeats. Other3newruns had0exclusions. Thereforefilterlogicworkedbutdidnotimprovecompletion; noadoption/nexttrainingstage, current/default retained. Originalpost-auditpipeline remainsfailed; offlineverification jobcompleted withverifiednegativeoutcome, not a rerun or retrospectively successfuloriginal. Workers446604/446610/446611 exited; GPU0%/39MiB/nocompute,15minutecronkept. Report reports/coffee_candidate_availability_2026-12-26.md; receipt /data/5pourghe/vlm-household-agents/results/coffee_availability_audit_repair_20261226T041631+0100/verification.json. Terminalacknowledgements follow.

- [2026-12-26T04:23:17+01:00] Reviewed originalfailedavailabilityjob and completedofflineaudit-repair job durably acknowledged inactual localcronstore; bothmarker fingerprints independentlyverified, originalworkerPIDs exited. CLI inspector reportedanother_check_active forcurrent scheduledchecker lock; no additionalcontinuation orduplicatejob was launched. Cron remainsenabled forlaterauthorized work. No success prerequisite passed andnonewexperiment/trainingstage eligible.

- [2026-12-26T11:51:41+01:00] User-requested status check: verified final outcome unchanged (raw3/4both, controlled2/3both; dirty19excluded). Original audit-failed job remains preserved, separate offline verification completed and rejects adoption. No active tracked jobs or GPUcompute process; GPU0%/39MiB. Both terminal fingerprints remain durably acknowledged, monitor enabled and15-minute cron installed. No code change/new experiment/training during this update; current/default retained. Remaining issue is model repeating rejected SaltShaker requests instead of recovering and completing coffee. Final report reports/coffee_candidate_availability_2026-12-26.md.

- [2026-12-26T12:11:29+01:00] User authorized next evidence-first diagnostic after criticism of ineffective interventions. No new behavior fix/full rollout/training proposed. Audited actual retained adapter provenance (496examples=450original+23clean+23dirty windows); all483nonempty actualtraining histories lowercase, while selectedsavedstudent histories uppercase; zero training histories with no-candidate/visibility/occupied-hand failures. Limited inventory/phase-label checks find0occupied-pickup labels and0Mug storage-before-recorded-coffee labels. Initial case-sensitive DRINK regex falsely flagged13storage labels; correctedcase handling and regression confirmsallhadprior lowercase drink success. Two updated testfixtures initially lacked newrequired scene field; fixturesfixed, all9diagnostic testsnowpass. Also verified actual inference interface pre-fills Action: andcaps24tokens/returnsfirstline, so no generated plan/memory is supplied; this is a declared action-only setup, not proof of failure cause. Preparing fixed saved-input2x2diagnostic at /data/5pourghe/vlm-household-agents/results/coffee_policy_diagnosis_20261226T121129+0100: baseQwen(adapterdisabled) vsretainedadapter, original vsactual-history-onlylowercase, six preselected states (prematurestorage, occupiedMug, Saltno-candidate, same exact Saltimageswithofferedtype removed, blockedFaucetcontrol, drinkcontrol), exactly24predictions. Archived images/prompts/outputs tiedtoactualinference receipts; original/filteredSaltpair differs onlyofferedtype line. Samequantization/processor/Action:prefill/greedy24tokenprotocol; sixoriginalcurrent outputs mustreproducebefore attributingdifferences tooriginalfailures. Alternativesarenotverifiedteacherlabels/tasksuccess. No adaptive cases/retries, no model updates/default deployment; backgroundregistrationpending.

- [2026-12-26T12:13:34+01:00] Fixed saved-input diagnostic launched detached PID456062 at /data/5pourghe/vlm-household-agents/results/coffee_policy_diagnosis_20261226T121129+0100; source/importbootstrap passed, both frozen sourceSHA rechecked, allprior13source/19,354input hashchain verified duringpreparation plusretainedtrain files matchedoriginal training datasetmanifest. Sixsavedcases copyexact prompts/previous+currentPNGs linkedtoactualserverreceipts; pairedSaltinputs imagesidentical/promptsdifferonlyofferedSalt token. Retainedweight9af...8813unchanged; basearm disablesadapteron samecheckpoint/quantization. Actualworkerloadedmodel andenteredpredictions (3/24 atcheck); singleGPUworker/no overlappingjob. ActualDEFAULT_ROOTregistration/enabled and15-minutecrontab verified. Auditfindings persisted:496examples from23sourceepisodes/fourtrainkitchens (7,12,13,14);483nonemptylowercase histories,0observed-target-typefailurecontexts;0violations in two limitedlabelchecks. All415previousendpointresponses singleActionline and0generatedmemoryupdates verified (interface_audit.json). These arefacts/distributiongaps, notyetcausaldiagnosis; weight/casingeffects pending.9focuseddiagnosticchecks+syntax/whitespace pass, nodefault/runtime/modelweights changed,0simulatoractions/optimizerupdates. No nextpatch/training/fulltaskrun auto-authorized. Live report reports/coffee_policy_diagnosis_2026-12-26.md.

- [2026-12-26T12:20:47+01:00] Saved-input policy diagnostic finalizedcompleted; predictions24/24; outcome{'recorded_current_predictions_reproduced': 6, 'recorded_current_predictions_total': 6, 'original_failure_attribution_eligible': True, 'task_success_measured': False, 'deployment_recommendation': 'retain current; diagnostic is not an evaluation/adoption gate', 'scope': 'six selected saved states, base-vs-adapter and history-casing factors; alternative commands are unverified, not teacher labels'}; integrity{'source_sha256': True, 'input_sha256': True}. Evidence/data/5pourghe/vlm-household-agents/results/coffee_policy_diagnosis_20261226T121129+0100; report reports/coffee_policy_diagnosis_2026-12-26.md. No simulator/training/default changes.

- [2026-12-26T13:35:33+01:00] Scheduled terminal follow-up independently verified saved-input policy diagnostic:24/24 fixed unique predictions,6/6 retained/original responses reproduced; all2source/19,420input hashes match; source prompts/images/outputs tied toactualserverreceipts; classifications/outcome/trainingaudit recomputed. Worker456062exited/GPUidle, no duplicateworker ornewmodel/simulator/training calls. Retainedadapter changes inspected occupied-hand/Salt choices relative tobase, butbase/original proposesPUTCounterTop withknownemptyhand inbothSaltstates; frozenclassifier doesnotcheckthatprecondition, supplementalreviewflags preserved separately. Lowercasinghistory changes retainedpostwash FINDFridge toFINDCoffeeMachine butdoesnotchange occupiedpickup or eitherSaltrequest. Base/lowercase alsochanges successfuldrinkcontrol toTOGGLE_ONCoffeeMachine. These areselectedsaved-stateeffects, notfulltaskgains; alternativesnotteacherlabels. Verified496exampletrainingcoveragecontains0inspectedmissing/visibility/occupiedfailurecontexts; deficiencydoesnotprovefix. Initialread-onlyreviewimportomittedHOUSEHOLD_AGENT_PROJECT andfailedarchivedpathlookup; correctedenvverificationpassed, originalinferenceattemptunchanged. No adoption/defaultchanges orautomaticallyauthorizednexttraining/experiment; recommendationonly: simulator-verifiedrecoverysupervisionbeforefurthertraining, fixedfulltask/retentionvalidation. Detailedreview reports/coffee_policy_diagnosis_2026-12-26.md; receipt /data/5pourghe/vlm-household-agents/results/coffee_policy_diagnosis_20261226T121129+0100/followup_verification_2026-12-26.json. Originalautogeneratedreportandfrozenresults preserved;localcronkeptavailable. Terminalackpending.

- [2026-12-26T13:35:52+01:00] Reviewed policy diagnostic terminal fingerprint durably acknowledged in actual server-local cron store; independent acknowledgement check passed. Inspector returned another_check_active because the current scheduled checker holds the lock; no additional continuation or worker launched. Local follow-up remains enabled for later authorized jobs.

- [2026-12-26T13:40:07+01:00] User-requested update: re-read instructions/latest progress and verified diagnostic remains completed with 24/24 predictions and 6/6 reproduced original current actions. No newer result or active tracked job (0 active); worker456062 exited and GPU has no compute process. Terminal acknowledgement remains valid; local monitor enabled and 15-minute cron installed. No code change, model calls, simulation, training or new experiment in this check. Task improvement remains unproven; proposed next work remains simulator-verified recovery demonstrations for missing-object/visibility/occupied-hand contexts before further tuning. Report reports/coffee_policy_diagnosis_2026-12-26.md.

- [2026-12-26T13:52:50+01:00] User authorized recovery collection and gated progression toward training, requesting economical background work. Implemented an explicitly controlled TRAIN-only curriculum, separate from previous natural learner experiment: six fixed variants of original dirty starts coffee_01/FloorPlan7/seed2026121801 and coffee_04/FloorPlan12/seed2026121804. Per start: FIND/PICKUP Mug then occupied PICKUP DishSponge; initial invisible PICKUP DishSponge; FIND actually absent but originally offered SoapBottle(7)/Pot(12). No scene/cache mutation, staged prefix never called student inference or used as targets. Official non-replay loop and original action budgets retained; privileged teacher selections go through normal counted actions. Exact error/precondition and full-task/actual-coffee gates plus fresh functional_tape_v3 replay required; cross-run renders reported separately, normalization contract unchanged. Existing seven accepted natural rescues independently reverified (preparation2/brewing3/cleanup2), including student API provenance, exact media/prompts and original coverage/integrity gates. New opt-in recording support in coffee_takeover_runtime/export; declarations/verifier in coffee_recovery_curriculum.py and detached stage supervisor run_coffee_recovery_curriculum.py. 106 existing takeover tests and 7 new tests passed; targeted export29/runtime6 rerun pass, syntax/whitespace clean. Freeze before outcomes: 450 original+90 natural(30/phase)+60 controlled(20/type,10/start), mandatory first/drink/last unique labels, unchanged validation96/development90. Same retained 9af...8813 adapter, Qwen3-VL-8B/NF4/BF16/LoRA8/frozen vision/8192 settings, LR1e-5, seed20261223, one pass/150 updates; 8-update smoke covers longest plus original/all natural phases/all three controlled types. One candidate and fixed prior nine-task comparison/selection gates; no search/retries/default deployment. Launch preparation /data/5pourghe/vlm-household-agents/results/coffee_recovery_curriculum_20261226T135250+0100; all controlled simulator results, loader and training still pending. Report reports/coffee_recovery_curriculum_2026-12-26.md.

- [2026-12-26T13:55:07+01:00] Confirmed detached curriculum supervisor459054/official worker459067 launched at /data/5pourghe/vlm-household-agents/results/coffee_recovery_curriculum_20261226T135250+0100; one supervisor, all31frozen source hashes rechecked, actual-worker import bootstrap passed. Actual first case reached declared occupied-hand rejection atD3 with Mug held; teacher takeover entered and normal counted recovery actions are executing (11 steps observed). Full task/replay/6-case gate and all training stages remain pending; no Qwen inference or optimizer updates during collection.106 existing takeover tests rerun after final declaration safeguards passed, plus7 new curriculum tests (113 total); syntax/whitespace checked. Actual cronstore registration/enabled and 15-minute crontab verified. Supervisor advances collection -> data audit -> official loader -> smoke -> single continuation -> fixed nine-task evaluation only after gates; all failures stop/preserve, retained default untouched. Launch receipt /data/5pourghe/vlm-household-agents/results/coffee_recovery_curriculum_20261226T135250+0100/launch_verification.json; live report reports/coffee_recovery_curriculum_2026-12-26.md.

- [2026-12-26T14:52:54+01:00] Natural recovery training pipeline entered loader; /data/5pourghe/vlm-household-agents/results/coffee_recovery_curriculum_20261226T135250+0100/training/status.json.

- [2026-12-26T14:54:29+01:00] Official Qwen training-loader validation finalized: passed; validated 786 examples, 393 actual batches. Pinned upstream/processor metadata and details /data/5pourghe/vlm-household-agents/results/coffee_recovery_curriculum_20261226T135250+0100/training/loader/result.json; report /data/5pourghe/vlm-household-agents/results/coffee_recovery_curriculum_20261226T135250+0100/training/loader_report.md. Context checks {"512": {"truncated_examples": 786, "lost_all_action_labels": 786, "partial_action_labels": 0}, "4096": {"truncated_examples": 786, "lost_all_action_labels": 786, "partial_action_labels": 0}, "8192": {"truncated_examples": 0, "lost_all_action_labels": 0, "partial_action_labels": 0}, "16384": {"truncated_examples": 0, "lost_all_action_labels": 0, "partial_action_labels": 0}}. No model weights loaded, training, optimizer, forward pass, GPU allocation, baseline edits, commit or push.

- [2026-12-26T14:54:35+01:00] Natural recovery training pipeline entered smoke; /data/5pourghe/vlm-household-agents/results/coffee_recovery_curriculum_20261226T135250+0100/training/status.json.

- [2026-12-26T14:58:55+01:00] Natural recovery training pipeline entered pilot; /data/5pourghe/vlm-household-agents/results/coffee_recovery_curriculum_20261226T135250+0100/training/status.json.

- [2026-12-26T17:44:12+01:00] User-requested update: training is now genuinely running. All6 controlled TRAIN recovery variants passed full coffee/final-goal gates and independent response replay; saved verification hashes/acceptance flags independently checked. Official loader passed all600train/96validation/90development examples with no8192-token truncation;8-update smoke passed. Full continuation currently 83/150optimizer updates (332/600examples), active supervisor459054/singleGPU worker461811; retained parent hash confirmed in training result. The root aggregate new_optimizer_updates remains8 until active phase completes, so direct pilot/result.json counters are authoritative. No recorded failure/exception in current stage; finalvalidation/save-reload and fixednine-task model comparison still pending, no task-improvement claim. Actual localmonitor/15-minutecron remain enabled; no newjob/modelcall/restart/code change during update. Report reports/coffee_recovery_curriculum_2026-12-26.md; receipt /data/5pourghe/vlm-household-agents/results/coffee_recovery_curriculum_20261226T135250+0100/status_update_2026-12-26.json.

- [2026-12-26T20:01:52+01:00] Natural recovery training pipeline entered evaluation; /data/5pourghe/vlm-household-agents/results/coffee_recovery_curriculum_20261226T135250+0100/training/status.json.

- [2026-12-26T20:40:42+01:00] User-requested update: full continuation completed/passed with600/600microsteps and150/150optimizer updates,288adapter tensors changed; exact tensor save/reload and valid-format probes independently checked, candidate adapter SHA matches fdc92320026d7ecf2d89b92281a88a7d458f77b04fa448dcc77d465351ccfd9b. Validation action NLL decreased 0.092118->0.073373; this is offline label prediction, not task-success evidence. Supervisor automatically entered fixednine-task current/candidate evaluation at20:01:52; active evaluator466825/single inference GPUworker466826, comparison stillrunning. Partial saved results [{'task': 'original_16', 'current': False, 'candidate': None}]; firstbaseline original_16 failed withoutcoffee, candidate outcome pending, no matched comparison or overall improvement claimed. Localcron/monitor active; no new run/settings changes/retries/default change during update. Report reports/coffee_recovery_curriculum_2026-12-26.md; receipt /data/5pourghe/vlm-household-agents/results/coffee_recovery_curriculum_20261226T135250+0100/status_update_2026-12-26.json.

- [2026-12-26T22:00:24+01:00] User-requested evaluation update: first3 completed pairs allmatched; current2/3 vsnew2/3, no observed completion gain. Dirty original_16 bothfailed/nocoffee: current37steps14failedactions, new69steps17failedactions. Empty original_17 bothpassed23steps1error; prefilled original_18 bothpassed (current16steps0errors/new18steps1error). Independently checked raw terminal task flags and action counts. Candidate also failed extra_dirty_19 (75steps6errors,nocoffee), baselinearm pending so not yet a controlled comparison. The required original-three-all-pass gate already cannot be met; fixed remainder continues for complete retention/held-out evidence, no early adoption or outcome retry. Supervisor459054/evaluator466825/singleGPU inferenceworker466826 stillactive, localcron enabled. Training150updates completed previously; no new model training/code/run changes in this check. Report reports/coffee_recovery_curriculum_2026-12-26.md; partial comparison receipt /data/5pourghe/vlm-household-agents/results/coffee_recovery_curriculum_20261226T135250+0100/status_update_20261226T220024+0100.json.

- [2026-12-26T22:28:10+01:00] User asked whether evaluation is still running. Checked current status/processes: state=running, phase=evaluation, supervisor_alive=True, evaluator_alive=True; 4/9 paired task results saved. Training already complete; this check started no worker or model call. Report reports/coffee_recovery_curriculum_2026-12-26.md.

- [2026-12-27T02:50:18+01:00] Controlled recovery pipeline finalized completed; phase finished; accepted 6/6; training_started=True; outcome={'meets_predeclared_selection_rule': False, 'matched_totals': {'current_adapter': 5, 'takeover_candidate': 6}, 'observed_totals': {'current_adapter': 5, 'takeover_candidate': 6}, 'all_starts_matched': True, 'matched_task_count': 9, 'primary_three_all_pass': False, 'regressions': ['extra_dirty_19'], 'gains': ['extra_prefilled_3', 'heldout_dirty_2'], 'heldout_matched_totals': {'current_adapter': 2, 'takeover_candidate': 3}, 'selected_arm': 'current_adapter', 'selection_scope': 'experiment-local checkpoint selection; no global model default change', 'interpretation': 'retain current checkpoint; candidate did not meet the fixed improvement rule', 'generalization': 'three held-out coffee kitchens are a small test, not broad reliability evidence'}; integrity={'source_sha256': True, 'preserved_input_sha256': True, 'frozen_source_sha256': True, 'runtime_code_and_pristine_inputs': True, 'training_inputs_unchanged': True}. Evidence /data/5pourghe/vlm-household-agents/results/coffee_recovery_curriculum_20261226T135250+0100; report /data/5pourghe/vlm-household-agents/reports/coffee_recovery_curriculum_2026-12-26.md. Controlled variants are not natural learner failures; failures preserved, no automatic retry/default change.

- [2026-12-27T03:05:01+01:00] Scheduled terminal follow-up independently verified completed controlled-recovery pipeline: all18official rollouts/9pairs audited; all9starts matched under unchanged rule (7exactPNG,2boundedRGB with exact reported physical metadata: dirty2/empty9). Finalcurrent5/9 vsnew6/9; gains extra_prefilled_3 and heldout_dirty_2, regression extra_dirty_19, primary original_16 stillfailed/nocoffee. Heldout2/3->3/3; actualcoffee7/9both. Recomputed fixed gate rejects candidate (primary-three notallpass and lostcurrent success); retained9af...8813 selected, no defaultchange ornexttraining/search. Six controlled demonstrations allfirst-attemptaccepted,197eligibleteacher targets/60selected; original450+natural90+controlled60 mix, loader786records/no8192truncation,8isolatedsmoke+150fullupdates andexactsave/reload verified. Candidatefdc923...ccfd9b preserved; validationNLL0.092118->0.073373 isnotfulltasksuccess. Matched all926actualprompt/orderedimages/response receipts; independently checked900Python/prompt copies across18workers, full31source/14,120preserved/60frozen manifests and12runtimeinventories plus832dataset/18,396traininginput hashes/frozenplan. Allpass; no supervisor/evaluator/server traceback. Processes459054/466825/466826exited,GPUidle, local15minutecronkept. Savedtraces show primaryphase-skipping/latefailedEggpickup+emptyhandPUT, dirty19repeatedwashingwithoutcoffee, empty26incompatiblePotatoCabinetloop; genuinepolicyoutcomes, no repairable setupfailure diagnosed or outcome retry. No newmodel/simulator/training calls. Finalreport reports/coffee_recovery_curriculum_2026-12-26.md; receipt /data/5pourghe/vlm-household-agents/results/coffee_recovery_curriculum_20261226T135250+0100/followup_verification_final_2026-12-27.json. Originalautogeneratedreport/frozenartifacts preserved. Terminalackpending.

- [2026-12-27T03:05:20+01:00] Reviewed curriculum terminal fingerprint durably acknowledged in actual server-local follow-up store; independent acknowledgement check passed. Inspector state=another_check_active; no additional continuation orworker launched. Local15-minute timer stays enabled for laterauthorized jobs. Candidate remains rejected by fixedgates; no nextstage eligible.

- [2026-12-27T16:06:39+01:00] User-requested status check: completed curriculum result unchanged, trained6/9 vsretained5/9, two gains/one regression and primarydirtytask stillfailed; fixed adoption rule rejects candidate. Terminalfingerprint remains acknowledged. Active tracked jobs=0; GPU query=0 compute processes. No new experiment, training or code change. Report reports/coffee_recovery_curriculum_2026-12-26.md.

- [2026-12-27T16:30:47+01:00] Completed the requested dirty-mug diagnosis and isolated fixes. In the Dec 26 curriculum traces, original_16 still skipped coffee after washing and extra_dirty_19 switched from an out-of-view machine to mug storage twice. Found a separate reproducible official error-accounting bug. An empty alias fallback erased primary errors, leaving three empty-handed PUT CounterTop actions marked successful (candidate dirty19 D26 and prefilled3 D17/D32). Verified primary/fallback receipts, inventory and frozen behavior. Added opt-in placement_feedback and coffee_brew_guard in scripts/evaluate_coffee_qlora.py, scripts/coffee_action_patch.py and scripts/coffee_brew_guard.py. The first preserves errors and rejects empty PUT. The second also blocks storage of the held task mug after a dirty-machine rejection and successful wash until machine activation or a successful drink. No automatic substitute or free retry. A blanket ban would intercept a successful FloorPlan2 sequence. New scripts/audit_coffee_action_feedback.py matched all 926 prompt/image/response receipts. Storage check alone flagged six decisions across four failed runs and none of 11 successful runs. Empty-hand rejection affects nine decisions, including two successful runs. Neither guard blocked any of 600 training labels. Physical transitions corrected an initial CLEAN-only undercount because flowing water can wash automatically. Fifteen post-wash brew labels were present, but none immediately after a machine visibility failure with coffee outstanding. All 150 recovery labels had just one prior failure. This is a coverage hypothesis. First temporary copy retained read-only directories, resolved with the official snapshot helper. First offline audit stopped on a second real task description, now explicitly supported and tested, audit_01 preserved. The simulator environment lacked peft for one test. All 380 tests including 9 focused tests passed using the existing training environment with CUDA disabled. Frozen source, 18 plans, 26 audits, both adapters and 31-file review ZIP verified. No task rerun, model training, deployment, score/gate change or background job. Rejected candidate stays rejected, retained adapter stays selected. Live effect unknown. Proposed next step is a fixed comparison isolating the guard before adoption. Report reports/coffee_action_feedback_2026-12-27.md and evidence results/coffee_action_review_20261227T162420+0100/audit_02/ plus verification.json.

- [2026-12-27T17:59:55+01:00] User authorized the autonomous coffee comparison and necessary follow-ups. Launched detached /data/5pourghe/vlm-household-agents/results/coffee_brew_guard_20261227T175856+0100 with one supervisor 487398, evaluator 487476 and one GPU inference process 487477. Both arms use identical retained 9af20b…8813 weights and corrected placement feedback. Only coffee_brew_guard adds the interrupted brewing check. Nine unchanged task references and seeds, alternating arm order, 18 official rollouts, unchanged placement affordance guard, scene setup, physical and bounded RGB start checks and task budgets. Final audit checks actual coffee, goals, ordered images, prompts, actions, failures, sources and inputs. All nine starts must match, all three original tasks must pass, at least one gain and zero losses for acceptance. No automatic deployment or training. Implemented scripts/run_coffee_brew_guard.py with an exclusive launch lock and frozen evaluation source. The scheduled CLI pointed to a removed VS Code extension version. Updated scripts/check_background_progress.py to refresh missing CLI paths on same-chat registration and reflect permission for necessary comparison follow-ups. The 12 monitor, 9 action and 3 comparison tests passed. Ordinary sandbox failed at loopback initialization. Authorized server commands succeeded. Preflight passed for 12 sources and 105 inputs, both private runner imports, unchanged weights, protocol, fixtures and reference hashes, local server readiness and one GPU worker verified. Registered once, same chat and installed CLI verified, actual 15-minute crontab entry present. First inference receipt at launch check = Action: FIND Mug. Results pending. Keep long follow-ups detached and tracked. At completion verify evidence and report, address implementation issues without repeating genuine outcomes. No model selection or training search requested. Report reports/coffee_brew_guard_2026-12-27.md and launch_verification.json under the new job.

- [2026-12-27T22:11:23+01:00] User status check. Verified 12/18 saved rollouts and independently recomputed six start comparisons. Raw placement 3/6 vs guard 4/6, matched 2/5 vs 3/5. Original_17 unmatched, both passed. Original_16 both failed without coffee despite eight storage rejection messages. Only gain extra_prefilled_3 showed no storage rejection. Fixed acceptance already fails. Supervisor, evaluator and single GPU process active, 15-minute cron checked at 22:00. Continue remaining cases and final audit. No changes to weights or defaults. See reports/coffee_brew_guard_2026-12-27.md.

- [2026-12-28T00:39:55+01:00] Coffee brewing safeguard comparison completed in finished. Saved 18/18 rollouts. Outcome {'matched_task_count': 8, 'matched_totals': {'placement_feedback': 4, 'coffee_brew_guard': 5}, 'observed_totals': {'placement_feedback': 5, 'coffee_brew_guard': 6}, 'gains': ['extra_prefilled_3', 'heldout_dirty_2'], 'regressions': ['heldout_empty_9'], 'primary_three_all_pass': False, 'all_starts_matched': False, 'meets_predeclared_selection_rule': False, 'automatic_default_change': False, 'new_optimizer_updates': 0, 'verified_requests': 945, 'storage_rejections': 9, 'empty_hand_rejections': 2}. See reports/coffee_brew_guard_2026-12-27.md and /data/5pourghe/vlm-household-agents/results/coffee_brew_guard_20261227T175856+0100. No training or default change.

- [2026-12-28T02:02:21+01:00] Scheduled terminal review of coffee_brew_guard_20261227T175856+0100. Recomputed 12 source and 105 input hashes, retained weight identity, all 18 task and coffee outcomes, 9 start checks, 945 ordered request receipts and the fixed rule. Matched placement 4/8 vs guard 5/8, raw 5/9 vs 6/9. Coffee consumed on 6/8 vs 7/8 matched. Four exact and four bounded starts. original_17 excluded for 52 metadata differences despite identical pixels. Primary original_16 failed without coffee in both arms. Eight fridge rejections led to a repeated counter and fridge loop until the step limit. One other storage rejection preceded recovery on heldout_dirty_2. The other gain extra_prefilled_3 and loss heldout_empty_9 had zero storage interventions. The latter drank but repeated invisible Egg pickups without finishing cleanup. No causal credit for those differences. Fixed rule rejects adoption. No setup blocker, retry, training, deployment or eligible next run. Keep default. Proposed offline review of recovery choices after rejection. Handled action exceptions documented in reports/coffee_brew_guard_2026-12-27.md. Verification /data/5pourghe/vlm-household-agents/results/coffee_brew_guard_20261227T175856+0100/followup_verification_2026-12-28.json. Supervisor 487398, evaluator 487476 and server 487477 exited, GPU idle. Durable acknowledgement verified and local 15-minute timer stays enabled. The ordinary sandbox failed during loopback setup, so the authorized local checks ran directly.

- [2026-12-28T04:21:59+01:00] User asked for next steps. Reviewed saved guard and control inputs offline. In original_16, Qwen chose PUT CounterTop on all seven decisions available immediately after closing the fridge following a rejection. In heldout_dirty_2 it chose FIND CoffeeMachine after closing the cabinet. In both runs the successful CLOSE cleared the last-failure line but the full rejection remained in the history. No evidence that it vanished from the prompt. Verified that original_16 D24 in both arms of results/coffee_brew_guard_20261227T175856+0100 exactly matched the prompt, ordered image hashes and retained adapter of the earlier phase_after_wash test in results/coffee_policy_diagnosis_20261226T121129+0100. Verified saved responses and history-only transformation. Uppercase history yielded FIND Fridge and lowercase yielded FIND CoffeeMachine. That is one input, not independent replications or task completion. Proposal only: isolate training-format action history in a small fixed simulator comparison from the start on dirty28 with dirty19 as a retention check, no extra guard or weight changes. Score real coffee and complete goals before considering wider evaluation. See reports/coffee_policy_diagnosis_2026-12-26.md and reports/coffee_brew_guard_2026-12-27.md. Ordinary sandbox failed at loopback initialization. Authorized local checks succeeded. No model or simulator calls, training, job or runtime changes.

- [2026-12-28T04:29:19+01:00] User authorized the action-history formatting test. Implemented scripts/coffee_history_case.py and scripts/run_coffee_history_case.py with tests/test_coffee_history_case.py. Launched /data/5pourghe/vlm-household-agents/results/coffee_history_case_20261228T042829+0100 detached under supervisor 501787, pilot evaluator 501865 and one inference GPU worker 501866. Both arms share retained Qwen weights 9af20b…8813, the placement fix and official action loop, with no brewing guard. Only the displayed action verbs of the live history are lowercased on a copy. Static examples, targets, failure text, parsing, execution, repeat accounting, settings, seeds and start policy stay unchanged. Saved unmodified and sent candidate prompts will be checked against the earlier diagnostic and actual model receipts. First offline integration fixture lacked the mock scenario save_dir. Fixed it and verified all first 24 primary prompts through the official tester with saved responses and mocked images. Seven new tests and 40 total focused checks passed. Ordinary sandbox loopback failed. Authorized local commands succeeded. Verified all 15 new source hashes and preflight for 126 inputs, both runner imports, all references, same adapter hashes, server readiness, same-chat tracker, and 15-minute crontab. First request at check = pending. No full result yet. Supervisor runs original_16 and extra_dirty_19 from the start in both arms. Only after matching both starts, passing both lowercase runs with actual coffee and all goals and passing integrity audits does the same supervisor automatically evaluate the seven remaining pairs without duplicate runs. Final rule requires all nine starts matched, all three original tasks passed, at least one gain and zero lost successes. No training or deployment. At terminal follow-up verify the results, report and acknowledge. Preserve genuine failure, no outcome retry. If the pilot fails review the failure against training coverage before any TRAIN-only multi-error collection. Live report reports/coffee_history_case_2026-12-28.md and launch_verification.json in the job.

- [2026-12-28T04:29:29+01:00] First live original_16 control response Action: FIND Mug matched the actual request prompt hash in coffee_history_case_20261228T042829+0100/first_inference_verified.json. Startup confirmed, task outcomes pending.

- [2026-12-28T06:02:30+01:00] Coffee history comparison completed in pilot_gate_failed. Saved 4 rollouts. Outcome {'pilot_passed': False, 'nine_task_evaluation': False, 'observed_totals': {'original_history': 0, 'lowercase_history': 0}, 'matched_totals': {'original_history': 0, 'lowercase_history': 0}, 'matched_task_count': 1, 'gains': [], 'regressions': [], 'excluded': ['extra_dirty_19'], 'meets_selection_rule': False, 'automatic_default_change': False}. See reports/coffee_history_case_2026-12-28.md and /data/5pourghe/vlm-household-agents/results/coffee_history_case_20261228T042829+0100. No training or deployment.

- [2026-12-28T08:18:55+01:00] Scheduled terminal verification of coffee_history_case_20261228T042829+0100. Pilot completed at 06:02:30 Berlin. Both arms failed both tasks and consumed no coffee. FloorPlan28 matched exactly. FloorPlan19 excluded under the unchanged rule for 17 mug bounding-box differences despite bounded RGB. Rechecked four raw results, all 235 model request receipts, 121 case-only changes, 15 source and 126 input hashes, task references and identical retained adapters. No setup failure. Control logs include 10 handled missing SaltShaker failures. FloorPlan28 matched images and pre-conversion prompts through D14. Original chose PUT SinkBasin. Lowercase repeated an out-of-view machine placement, never reached the old diagnostic input, then stored the mug and failed eight pickups. Reviewed the retained 496 labels against 23 recordings. Failure counts per label were zero for 450, one for 38 and two for eight. All three dirty held mug labels immediately after FIND SinkBasin with a prior failure and coffee outstanding used a visible machine for temporary placement in FloorPlan7. All seven clean empty post-wash labels before coffee had zero prior failures. This suggests a coverage gap, not proven causation. Seven-task expansion blocked by genuine pilot outcomes. No retry, collection, training or adoption. Proposed next step is contrasting TRAIN-only recovery cases with machine out of view and full independent replay. Supervisor, evaluator and server 501787/501865/501866 exited, no GPU worker, acknowledgement verified in local store and 15-minute timer kept. Initial sandbox loopback failed and authorized local checks succeeded. See reports/coffee_history_case_2026-12-28.md and /data/5pourghe/vlm-household-agents/results/coffee_history_case_20261228T042829+0100/followup_verification_2026-12-28.json.

- [2026-12-28T16:07:00+01:00] Started the requested TRAIN-only collection of recovery demonstrations in /data/5pourghe/vlm-household-agents/results/coffee_compound_recovery_20261228T160601+0100. Four fixed scripted variants use two verified dirty-mug starts, coffee_04 on FloorPlan12 and coffee_07 on FloorPlan13 with their original seeds and budgets. Their native wash recordings show the machine out of view after picking up the washed mug. The other two TRAIN kitchens showed a visible machine. Added scripts/coffee_compound_recovery.py and scripts/collect_coffee_compound.py, with versioned prefix checks in coffee_recovery_curriculum.py, coffee_takeover_runtime.py and coffee_takeover_export.py. Preparation requires four specific errors followed by finding the sink and placing the dirty mug with the machine out of view. Brewing requires five errors and an immediate FIND CoffeeMachine after a rejected placement with the clean mug. Only successful teacher actions qualify after confirmed washing, brewing, drinking, cleanup, full goals and a fresh official functional_tape_v3 replay. Scripted errors are context only. No evaluation data, Qwen inference, training, weight or default changes. All 325 coffee tests passed including seven new checks in tests/test_coffee_compound_recovery.py. The coverage failure traceback in tests.log is a mocked negative test. Ordinary sandbox loopback initialization failed, authorized local commands succeeded. Verified both native plan hashes and routes, 15 source files, 30 inputs, 60 frozen files, eight private runtime inventories and simulator imports. Detached supervisor 511916 and first worker group 511922 started once with no overlap. First live FloorPlan12 FIND and PICKUP succeeded and the empty-mug DRINK was correctly rejected at decision 3. Recordings and independent replays remain pending. Same-chat tracker registered once, CLI and 15-minute cron verified. See reports/coffee_compound_recovery_2026-12-28.md and launch_verification.json under the job. At terminal follow-up check every attempted recording, logs, receipts, export, integrity and worker exit, then acknowledge and report. Preserve failures, no outcome retries or automatic training.

- [2026-12-28T16:38:25+01:00] Compound TRAIN recovery collection failed at live. Accepted 2/4 scripted cases across two starts. Integrity {'source_sha256': True, 'preserved_input_sha256': True, 'frozen_source_sha256': True, 'runtime_code_and_pristine_inputs': True}. No training, model calls or retries. Terminal review pending. See /data/5pourghe/vlm-household-agents/reports/coffee_compound_recovery_2026-12-28.md and /data/5pourghe/vlm-household-agents/results/coffee_compound_recovery_20261228T160601+0100.

- [2026-12-28T17:56:30+01:00] User status check and terminal review of coffee_compound_recovery_20261228T160601+0100. Both FloorPlan12 cases passed independent functional replay and export revalidation, with 30 + 19 teacher examples. Six cross-run image differences per recording were reported separately. Source, inputs and runtime inventories all passed, and the five worker logs contain no traceback. FloorPlan13 preparation drank at step 49 and washed again at 56. The scripted teacher checked the first visible cabinet even when the previous type-only OPEN succeeded on another visible cabinet. Eight different cabinets opened successfully at 61–68, triggering Max_Repeats and leaving storage and machine shutdown incomplete. The supervisor rejected the case despite live process exit 0. No rejected examples, fourth case, combined dataset, model calls or training. Supervisor 511916 and workers exited, GPU idle. Five 15-minute continuation attempts through 17:45 were deferred by the IDE's active writer. Logs retained, timer enabled. Normal sandbox failed during loopback setup, authorized server checks succeeded. See reports/coffee_compound_recovery_2026-12-28.md and /data/5pourghe/vlm-household-agents/results/coffee_compound_recovery_20261228T160601+0100/followup_verification_2026-12-28.json. Diagnose the scripted teacher's instance selection on the saved state before any separate repair job. Preserve the two accepted recordings and original failure.

- [2026-12-28T17:59:07+01:00] Verified durable acknowledgement for coffee_compound_recovery_20261228T160601+0100 after reviewing the deferred event in the active session. Reproduced the scripted teacher's cabinet instance bug with a two-cabinet test that initially failed. Updated scripts/coffee_takeover_teacher.py to check the single cabinet that changed from closed to open on the previous successful OPEN and is still open and visible. On saved FloorPlan13 state the old and fixed teachers both choose OPEN at 61. At 62 the fix chooses PUT instead of another OPEN. This is offline evidence only. Two regression tests in tests/test_coffee_takeover_teacher.py, all 26 teacher tests and all 327 coffee tests passed. See coffee_compound_recovery_20261228T160601+0100/cabinet_reproduction.json and cabinet_repair_tests.log. No Qwen outcome or settings changed. Added --repair-cabinets to scripts/collect_coffee_compound.py for a separate, pinned continuation, preserving the failed job. Launched /data/5pourghe/vlm-household-agents/results/coffee_compound_recovery_cabinet_repair_20261228T175831+0100 detached under supervisor 515012, registered once with the same chat and verified 15-minute cron, executable CLI, source, inputs, runtime snapshots and no overlapping jobs. Reverify existing FloorPlan12 live/tape recordings against their original receipt hashes, then run only the affected FloorPlan13 preparation and previously unstarted brewing case in order. Same tasks, seeds, prefixes, budgets, official runner and independent replay requirements. At check phase live, worker group 515031. New results pending. At completion verify evidence and report, no new training or outcome retries. Monitoring may defer continuation while the IDE owns the chat. See reports/coffee_compound_cabinet_repair_2026-12-28.md and launch_verification.json in the repair job.

- [2026-12-28T18:44:00+01:00] Compound TRAIN recovery collection completed at finished. Accepted 4/4 scripted cases across two starts. Integrity {'source_sha256': True, 'preserved_input_sha256': True, 'frozen_source_sha256': True, 'runtime_code_and_pristine_inputs': True}. No training, model calls or retries. Terminal review pending. See /data/5pourghe/vlm-household-agents/reports/coffee_compound_cabinet_repair_2026-12-28.md and /data/5pourghe/vlm-household-agents/results/coffee_compound_recovery_cabinet_repair_20261228T175831+0100.

- [2026-12-28T19:23:25+01:00] User status check and terminal verification of coffee_compound_recovery_cabinet_repair_20261228T175831+0100, finished at 18:44 Berlin. Recomputed all four functional replay receipts and checked the two retained FloorPlan12 recordings against original receipts and samples. Both FloorPlan13 cases passed. Preparation succeeded after the scripted teacher repair, with OPEN Cabinet at 61, PUT Cabinet at 62 and machine off at 64. Brewing succeeded on its first attempt. Verified consumption, cleanup, full goals and native budgets in both runs of each pair. The combined TRAIN export matches all four individual exports, 100 distinct teacher decisions (61 from preparation cases, 39 from brewing), no scripted error targets. All 113 export hashes and source, input, frozen benchmark and runtime integrity checks passed. Ordered image hashes differed across runs at 6, 6, 6 and 60 decisions in report order. FloorPlan13 brewing current frames differed by 0.136/255 per RGB channel on average. No replay rule changed. Eight worker logs and supervisor log clear of tracebacks. Supervisor 515012 and workers exited, GPU idle, no active tracked jobs. Three continuation attempts were deferred by the IDE active writer, with logs preserved. Terminal acknowledgement verified here and local 15-minute cron remains enabled. Ordinary sandbox failed at loopback setup, authorized server checks succeeded. No Qwen calls, training, weight or default changes. A dataset and loader review before any future fine-tuning is proposed only. See reports/coffee_compound_cabinet_repair_2026-12-28.md, /data/5pourghe/vlm-household-agents/results/coffee_compound_recovery_cabinet_repair_20261228T175831+0100/followup_verification_2026-12-28.json and followup_rgb_compound_07_brewing_2026-12-28.json.

- [2026-12-28T22:48:51+01:00] User authorized validating and merging the four compound recoveries, one Qwen supervised continuation and a comparison with the retained adapter. Launched detached /data/5pourghe/vlm-household-agents/results/coffee_compound_training_20261228T224812+0100 under supervisor 521215. Current phase merge, training_started=False. Added scripts/run_coffee_compound_training.py and tests/test_coffee_compound_training.py. Chose the latest 600-example dataset (450 original, 90 natural and 60 controlled recovery actions) plus all 100 independently replayed teacher actions from the cabinet repair. Verified 700 distinct training inputs and no overlap with validation 96 or development 90. The latest candidate failed selection, so both smoke and full training start separately from retained Qwen3-VL-8B 9af20b…8813. Preserved the previous training recipe and seed 20261223, 8,192 context, NF4, frozen vision, adapter rank 8, learning rate 1e-5, eight smoke updates, one full pass with accumulation four for 175 full updates. No search. Input verification, independent recovery revalidation, merge, Qwen loader checks, smoke, full pass, exact reload and nine paired official tasks run sequentially under the supervisor. Same frozen_v2 runtime, placement guard, start criteria, reference hashes and task seeds as the previous training comparison. All starts must match, every primary task must pass, at least one gain and no lost success. No global deployment. A dry run first exposed a raw task_name lookup error in the audit. Switched to the evaluator's normalized tasks and reproduced all 926 requests and the prior selection across 18 saved rollouts. All 333 coffee tests passed including six new tests. Ordinary sandbox failed at loopback initialization, authorized server commands succeeded. Verified retained adapter, 34 source hashes, fixed tasks and settings, exclusive launch, idle GPU at launch, same-chat tracker registration, usable CLI and 15-minute cron. CLI follow-up may defer while the IDE owns the session. At terminal check the full logs, integrity, exact dataset, adapter and paired goal evidence, report and acknowledge. Preserve any genuine failure. Do not retry outcomes or change the default. See reports/coffee_compound_training_2026-12-28.md, /data/5pourghe/vlm-household-agents/results/coffee_compound_training_20261228T224812+0100/status.json and launch_verification.json.

- [2026-12-28T22:50:05+01:00] Natural recovery training pipeline entered loader; /data/5pourghe/vlm-household-agents/results/coffee_compound_training_20261228T224812+0100/status.json.

- [2026-12-28T22:51:49+01:00] Official Qwen training-loader validation finalized: passed; validated 886 examples, 443 actual batches. Pinned upstream/processor metadata and details /data/5pourghe/vlm-household-agents/results/coffee_compound_training_20261228T224812+0100/loader/result.json; report /data/5pourghe/vlm-household-agents/results/coffee_compound_training_20261228T224812+0100/loader_report.md. Context checks {"512": {"truncated_examples": 886, "lost_all_action_labels": 886, "partial_action_labels": 0}, "4096": {"truncated_examples": 886, "lost_all_action_labels": 886, "partial_action_labels": 0}, "8192": {"truncated_examples": 0, "lost_all_action_labels": 0, "partial_action_labels": 0}, "16384": {"truncated_examples": 0, "lost_all_action_labels": 0, "partial_action_labels": 0}}. No model weights loaded, training, optimizer, forward pass, GPU allocation, baseline edits, commit or push.

- [2026-12-28T22:52:00+01:00] Natural recovery training pipeline entered smoke; /data/5pourghe/vlm-household-agents/results/coffee_compound_training_20261228T224812+0100/status.json.

- [2026-12-28T22:56:28+01:00] Natural recovery training pipeline entered pilot; /data/5pourghe/vlm-household-agents/results/coffee_compound_training_20261228T224812+0100/status.json.

- [2026-12-29T04:40:12+01:00] Natural recovery training pipeline entered evaluation; /data/5pourghe/vlm-household-agents/results/coffee_compound_training_20261228T224812+0100/status.json.

- [2026-12-29T10:01:52+01:00] User status check of coffee_compound_training_20261228T224812+0100. Verified loader receipts for all 886 examples with no truncation at 8,192, isolated smoke and full training, exact save/reload checks, original training order, adapter hashes, 34 source hashes and merged dataset integrity. Qwen completed 700 training examples and 175 full updates at 04:40:01 Berlin. Validation loss fell from 0.092118 to 0.075857. Retained 9af20b…8813 unchanged, new adapter 0f8716…9995. Independently checked 14 completed official rollout summaries and all seven starts matched exactly, including the seventh pair whose match result was still pending in the live comparison file. Full success 3/7 each, coffee consumed 5/7 retained and 6/7 new. Gained heldout_dirty_2 and lost extra_dirty_19 where the candidate drank but did not store the mug. Both failed original_16 without coffee. The new model washed then stored the mug at step 28 and later repeated FIND SaltShaker eight times. The primary failure and lost success already prevent adoption. Two pairs and final audit pending. Supervisor 521215, evaluator 525633 and sole GPU server 525634 active. Tracked once with local 15-minute cron. No duplicate workers, retries or default change. Ordinary sandbox loopback failed and the system Python lacked NumPy for start matching. Authorized local verification succeeded with the job environment. See reports/coffee_compound_training_2026-12-28.md and /data/5pourghe/vlm-household-agents/results/coffee_compound_training_20261228T224812+0100/interim_check_2026-12-29_1000.json.

- [2026-12-29T11:04:12+01:00] User update on coffee_compound_training_20261228T224812+0100. Verified 17 completed rollout summaries and recomputed eight matched starts. Both passed heldout_empty_9 under the approved bounded start check. Full success 4/8 each, actual coffee 6/8 retained and 7/8 candidate. Retained passed heldout_prefilled_16. Candidate still running on that final task at 11:04, excluded from interim paired totals. Original dirty task failure and Kitchen 19 regression already rule out adoption. Supervisor, evaluator and one GPU process active, 15-minute cron present. No new launch or changes to weights. Sandbox loopback failed and authorized local checks succeeded. Final audit pending. See reports/coffee_compound_training_2026-12-28.md and /data/5pourghe/vlm-household-agents/results/coffee_compound_training_20261228T224812+0100/interim_check_2026-12-29_1104.json.

- [2026-12-29T11:14:46+01:00] Compound coffee continuation completed at finished. Smoke updates 8, full updates 175. Terminal verification pending. No default change. See /data/5pourghe/vlm-household-agents/reports/coffee_compound_training_2026-12-28.md and /data/5pourghe/vlm-household-agents/results/coffee_compound_training_20261228T224812+0100.

- [2026-12-29T12:39:08+01:00] User update and terminal verification of coffee_compound_training_20261228T224812+0100, finished at 11:14:46 Berlin. Rechecked 18 official rollouts, 903 ordered inference receipts, seven exact and two bounded matched starts, loader, smoke, 175 full updates, reload, parent weights and full input integrity. Both passed final Kitchen 16. Full success 5/9 each, coffee 7/9 retained and 8/9 new. Kitchen 2 gain offset by Kitchen 19 storage regression. Both missed coffee in primary dirty Kitchen 28. The two original_16 console traces show handled SaltShaker failures, 10 retained and 8 candidate. Genuine policy results reject adoption. No retry, default change or further run. Supervisor, evaluator and server exited, GPU idle. Six automatic continuations deferred by IDE active writer. Terminal event acknowledged and verified, 15-minute cron retained. Sandbox loopback failed and authorized local checks passed. See reports/coffee_compound_training_2026-12-28.md and /data/5pourghe/vlm-household-agents/results/coffee_compound_training_20261228T224812+0100/followup_verification_2026-12-29.json.

- [2026-12-29T12:52:12+01:00] Investigating skipped coffee goals at user request. Rechecked 903 prompts, ordered input images, responses, physical drink counts and executed histories across all 18 saved runs of coffee_compound_training_20261228T224812+0100. All 885 prompts after first decisions had complete action histories and empty memory and plan fields. Each live decision included the available image sequence, one frame on initial decisions and two on subsequent decisions. Of 20 decisions after the same six successful wash and pickup actions, 7 still needed coffee. Four went toward storage and two attempted placement while the machine was out of view. Only one searched for it immediately. After drinking, 11/13 went toward storage, while both Kitchen 16 prefilled runs brewed and drank again. Training coverage after this sequence was 8 pre-drink machine and 21 post-drink storage targets out of 700. Only two pre-drink matches after a failed drink, neither with two rejected activations as in Kitchen 28. No evidence of missing history or a direct premature storage label here. Phase confusion is a hypothesis. In Kitchen 19 both arms received identical inputs through step 7, when the new adapter chose the sink for an egg. The faucet later rejected the egg obstruction. Two incompatible cabinet placements added delay. Drinking happened 21 steps later than for the retained model, with no storage before the limit. The earlier rounded image comparison was misleading. Current images differed at 12 pixels in Kitchen 19 and 64 in Kitchen 2. See reports/coffee_progress_diagnosis_2026-12-29.md.
- [2026-12-29T12:52:12+01:00] Added scripts/diagnose_coffee_progress.py and tests/test_coffee_progress_diagnosis.py. Initial dry checks encountered different filenames for identical current images, resolved by matching file hashes, then a stale preview key after renaming image controls. Initial launch coffee_progress_diagnosis_20261229T125011+0100 stopped before inference because the workspace evaluator omitted initial_capture. Preserved setup_failure.json. Pinned the archived evaluator and fixed a missing pairs field exposed by report preview. All 339 coffee tests passed including six focused checks. Normal sandbox failed during loopback initialization. Authorized server commands succeeded. Separate job /data/5pourghe/vlm-household-agents/results/coffee_progress_diagnosis_20261229T125117+0100 launched detached, sole GPU PID 538207, preflight passed. Frozen 19 unique saved inputs from 20 occurrences. The job first requires original choices to reproduce, then checks a one-line yes/no drink cue, including a deliberately opposite offline control, and three image-pair exchanges on both adapters. 126 predictions total. Automatic receipt review and report generation in the supervisor. Registered once, same chat and CLI verified, 15-minute cron active. IDE ownership may defer chat continuation. At terminal follow-up independently verify all predictions and integrity, explain whether true status fixes missed brewing and preserves correct cleanup, check swapped frames, then report and acknowledge. Do not retry model outcomes. No live task reruns, training or deployment authorized for this investigation. See /data/5pourghe/vlm-household-agents/results/coffee_progress_diagnosis_20261229T125117+0100/launch_verification.json, evidence.json and report.md.

- [2026-12-29T13:31:15+01:00] Published six reviewed milestones to GitHub master at the user's request. Verified the remote advanced from f50a718 to 0383896. The commits cover memory and the frozen inference reference (7c50b94), background follow-ups (3055b21), teacher verification and Qwen QLoRA (42ac36d), replay-checked recovery collection and adapter comparisons (7afb708), goal diagnosis and safeguards (1f573f8), and the [coffee experiment index](reports/coffee_milestones.md) with README corrections (0383896). The new index distinguishes full success from drinking and records why the retained adapter stays selected. Raw evidence, model weights, archives, local configuration and the checker lock stayed on the server. No previously rolled-back integration was reactivated.
- [2026-12-29T13:31:15+01:00] Publication checks passed for the 250-file frozen reference (8,724,088,804 bytes, offline verification), 412 project tests and seven offline rendering tests with the GPU disabled for tests. An exported intermediate tree initially had five errors from absent local archives. A later export needed two additional historical jobs. With the archived fixtures linked into temporary copies, the intermediate suites passed 144 and 346 checks, and the final Git export passed all 412 plus seven. Verified relative links, Git connectivity, file types and whitespace, and screened additions for credentials and image payloads. Normal sandbox setup failed at loopback initialization. HTTPS push dry run lacked credentials. Used the existing SSH access for a fast-forward push and independently verified GitHub over HTTPS. The configured remote remains unchanged.
- [2026-12-29T13:31:15+01:00] The saved-input diagnosis in `results/coffee_progress_diagnosis_20261229T125117+0100` was still running at publication (117/126 predictions). Kept its changing report out of the six milestone commits. Verified the local 15-minute checker is enabled and saw the job. Next, check all receipts, controls and source integrity before reporting the result. No new training, simulator run or model selection change.

- [2026-12-29T13:34:09+01:00] Saved coffee decision diagnosis completed, 126/126 predictions. Terminal review pending. No simulator, training or deployment. See /data/5pourghe/vlm-household-agents/reports/coffee_progress_diagnosis_2026-12-29.md and /data/5pourghe/vlm-household-agents/results/coffee_progress_diagnosis_20261229T125117+0100.

- [2026-12-29T13:35:42+01:00] Verified publication of the progress history at ae1a3b3. The [coffee decision diagnosis](reports/coffee_progress_diagnosis_2026-12-29.md) then finished at 13:34:09 Berlin. Recomputed all 126 predictions' prompt and image receipts, trial order, original action matches and saved summary. All 20 observed choices reproduced from 19 distinct inputs. Independently hashed all 4,569 pinned files and checked that they stayed unchanged through completion. Supervisor integrity passed. The log showed a sampling flag warning with greedy decoding and no runtime error. No remaining job or GPU process. Acknowledged this terminal outcome with the local tracker, verified no pending events and kept the 15-minute cron check enabled. Evidence in `results/coffee_progress_diagnosis_20261229T125117+0100/followup_verification_2026-12-29.json`.
- [2026-12-29T13:35:42+01:00] Opposite drink-status values yielded identical actions in 35/38 comparisons. Before drinking, the truthful cue moved the retained adapter from 1/7 to 3/7 machine searches, with one gain also present for the false cue. The new adapter stayed at 1/7. Both kept storage at 10/12 distinct post-drink inputs. Swapping the ordered frames changed 0/12 choices. Both adapters opened a cabinet in Kitchen 28 at the candidate's step 27 with the original prompt. With either cue the candidate still opened it. The recorded machine was outside the observed objects on all seven pre-drink decisions and 11/13 post-drink decisions. Both attempted placements before drinking failed on visibility. See `followup_postwash_observations.json` in the same folder. This tests single actions only. No simulator rerun, training, adoption or launch. Proposed next step is a saved-trace check of when to find the machine after washing, with post-drink cases as controls.
- [2026-12-29T13:35:42+01:00] Prepared the verified report for GitHub after terminal review. Corrected the report generator's image count wording to distinguish 18 initial one-frame decisions and 885 two-frame decisions. Added exact action counts for both controls and a regression test. The frozen job source and original supervisor report are unchanged. Seven focused checks, 413 project tests and seven offline rendering checks passed. Added a link in [the milestone index](reports/coffee_milestones.md).
- [2026-12-29T13:36:31+01:00] Completed the proposed retrospective check before publication. Across all 903 decisions, first successful mug pickup after a wash found exactly the same 20 cases as the six-action sequence. A held mug, no successful drink and no visible machine selected seven cases. One already searched. Six missed searches comprised three cabinet opens, one fridge search and two failed placements. Excluded all 13 post-drink cases by construction. See `results/coffee_progress_diagnosis_20261229T125117+0100/followup_first_pickup_after_washing.json`. This is a description of previously inspected data. Whether a counted search improves full-task success remains untested. No runtime rule or new job was added.
