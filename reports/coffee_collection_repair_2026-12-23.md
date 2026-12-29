# Coffee collection repair — December 23, 2026

Latest follow-up (2026-12-23T22:54:19+01:00): the first full cleanup timing repair passed, adding
13 accepted targets; the new aggregate has4recoveries/112targets. The second
cleanup replay is running, with two fixed brewing cases gated afterward.
[Current completion report](coffee_collection_completion_2026-12-23.md) ·
[Timing diagnosis and proof](coffee_temperature_replay_diagnosis_2026-12-23.md).
The earlier completed-collection results below remain historical.

## Latest completed collection update

Checked 2026-12-23T22:31:58+01:00. The continuation finished at **18:45:50 Berlin**. Its supervisor
and inference server have stopped; no training is running.

- **3 accepted recoveries, 99 successful teacher targets**: two preparation
  recoveries and one brewing recovery. Actual coffee and all original final goals
  pass in both live and independent functional replay, within native budgets.
- **2 cleanup recordings rejected**: both teacher continuations completed the full
  task live (25/25 and 22/45 actions), but replay stopped after its first action.
  The mug was `RoomTemp` in live versus `Hot` in replay at decision 2. This is a
  discrete physical mismatch outside the contract; neither recording is accepted.
  Elapsed simulator timing is a possible cause that has not yet been established.
- **2 cases without a qualifying takeover**: one student task failed final goals;
  the other succeeded independently (31/43 actions). No mistakes were forced and
  neither became a recovery demonstration.

All five natural teacher takeovers completed the full task live, while three
passed the independent data-acceptance checks. This verifies teacher collection
progress; it is not evidence of improved trained-student performance.

Rechecked all 99 sample/media hashes and all source, input, frozen-baseline and
runtime integrity checks: passed. Coverage is preparation **2**, brewing **1**,
cleanup **0**, below the fixed requirement of two accepted recoveries per phase.
Training has not started. The unresolved work is temperature/timing reproducibility
and the missing brewing/cleanup coverage, without weakening physical checks.

[Final status](../results/coffee_learner_takeover_v3_continuation_20261223T172020+0100/status.json) ·
[Exported dataset summary](../results/coffee_learner_takeover_v3_continuation_20261223T172020+0100/dataset/summary.json)

The teacher completed the blocked-sink recovery and all original task goals in
41 actions, within the original 73-action limit. A fresh independent fixed-response
run also passed. All 36 successful teacher actions have been exported under the
explicit functional v3 contract. The balanced checkpoint and original v2
observation interface remain fixed; no model training has occurred. This is one
verified training case, with broader collection still needed.

## Changes and checks

The teacher now checks the same sink contents and faucet prerequisites as the
official simulator. It puts down a held sponge, moves unsupported sink contents
to a clean compatible countertop, retrieves the sponge and resumes washing the
task mug. These remain ordinary actions dispatched and counted by the official
runner. Ambiguous or unsupported states are rejected.

All **139 focused CPU checks passed**, including tests against the captured
blocked-sink states and frozen official action guards, image and state integrity,
teacher and student label separation, failure handling and the new replay mode.
Unit checks alone do not establish simulator success.

Two fresh initialization probes reproduced both historical initial images
exactly. All 74 complete object records, transforms, agent, inventory and other
raw metadata matched exactly except the simulator's `currentTime`. The images
differed in 59,921 pixels, with maximum per-channel difference 2. This establishes
different images at identical exposed physical metadata; it does not establish
equality of unreported engine internals or identify the renderer mechanism.

Probe evidence: [summary](../results/coffee_replay_start_probe_20261223T144128+0100/summary.json)
and [physical-state clarification](../results/coffee_replay_start_probe_20261223T144128+0100/physical_comparison_clarification.json).

## Explicit verification protocol

The legacy `exact_tape_v1` remains the default and its historical rejected
recordings remain rejected. The new job explicitly selects `physical_tape_v2`:

- Every recorded original prompt and ordered PNG retains its exact hash.
- Actual student input/response tuples must match inference-server evidence.
- A separate fresh run executes the exact recorded responses through the same
  official non-replay loop, with the original task count, pose and starting caches.
- Exact prompts, parsed actions, success/error results, full reported physical
  state and goal outcomes must match at every input and action boundary.
- All object metadata, transforms, ordering and capabilities remain exact.
  Only `sequenceId` and `currentTime` are retained separately as declared request
  and clock bookkeeping. No numeric physical tolerance is used.
- Cross-run image hashes are reported separately; they do not replace physical
  verification. This mode does not claim exact visual replay.
- Both runs must verify actual held-coffee consumption, all original cleanup and
  storage goals and the original native action budget. Only successful teacher
  actions become training targets; learner mistakes remain input history.

Full metadata remains audit-only and is never added to student prompts or labels.

## Runtime experiment

Completed strict v2 job: `results/coffee_learner_takeover_v2_20261223T163708+0100`.

The first v2 attempt (`coffee_learner_takeover_v2_20261223T163220+0100`)
stopped before any action because the capture checker rejected AI2Thor's custom
`MetadataWrapper` dictionary. The failed attempt is retained. The capture now
unwraps dictionary/list containers without changing their keys or scalar values.
A regression check and a CPU check with the actual AI2Thor wrapper both pass;
the latter reproduces the complete 74-object snapshot exactly.

A second startup attempt (`coffee_learner_takeover_v2_20261223T163444+0100`)
also stopped before any action because the official goal dictionary uses
string-enum keys. Capture now preserves their underlying JSON string values.
The combined CPU boundary check with the actual metadata wrapper and frozen
official Goal class passes with zero snapshot differences. Both failed startups
are preserved, and neither expanded to the remaining cases.

The first dirty-mug training case must pass live recording, independent replay
and export before the remaining cases run. The seven starts are fixed in the
immutable collection plan: the original six plus a declared clean-empty brewing
start. The earlier case without a qualifying takeover is retained. No mistake
is staged and no failed case is silently replaced.

At least two accepted cases per phase are required for data readiness. This job
never starts training automatically. All attempted cases and rejected evidence
are preserved; final status and progress are written by the detached supervisor.

[Live collection report](coffee_learner_takeover_v2_2026-12-23.md) ·
[Live status](../results/coffee_learner_takeover_v2_20261223T163708+0100/status.json)

The student made a natural dirty-brewing error at action 5. The teacher cleared
WineBottle, Apple and SaltShaker from the sink using normal actions, washed the
mug, brewed and drank actual coffee at action 27, washed it again at action 33,
stored it and completed the original appliance/cleanup goals by action 41.

The independent tape stopped at initialization. Its initial metadata differed
at 14 leaves: four reflected two content-list permutations with exactly equal
memberships; ten were the unrelated Statue's derived bounding-box coordinates,
with maximum difference 2.384e-7 metre. Root positions/rotations and all other
physical and task state matched exactly. The strict v2 job remains rejected,
with zero targets and the remaining six cases unattempted.

## Explicit functional replay v3

The opt-in `functional_tape_v3` is a new training-data verification contract,
fixed before its fresh live and independent replay runs. It permits only:

- Permutations of unique `receptacleObjectIds` with unchanged membership.
- At most 1e-6 metre absolute differences on explicit derived per-object
  bounding-box coordinates (center, size and ordered corner points).

Object and agent root poses, rotations, distances, camera view, global object
order, parent receptacles, inventory, capabilities, discrete states, unknown
fields, prompts, actions, failures and goals remain exact. Raw snapshots and
permitted differences are retained. The complete contract is embedded in the
immutable reference before execution. Exact original input hashes, real student
inference attestation, native budget, actual coffee consumption, full cleanup and
successful teacher-only labels remain mandatory.

This verifies a functionally matching execution for training data; it does not
claim exact physical or visual replay, nor model improvement. All earlier strict
failures remain preserved and excluded.

Fresh v3 job launched at 16:54:44 Berlin:
`results/coffee_learner_takeover_v3_20261223T165444+0100` (supervisor PID 368099).
Both fresh live and independent replay completed successfully at 41 actions,
with actual coffee consumption at 27 and final washing/storage verified. All 36
teacher actions succeeded. The original supervisor nevertheless rejected export:
the checker required `SECTION: AGENT NOTES` even before the first action, where
the frozen prompt explicitly has no history or memory. That checker bug has been
fixed and covered by three regression tests; later prompts still require notes.
The original rejected supervisor status is preserved.

The corrected exporter reverified the unchanged recordings and all five original
student inference API events. All 124 state boundaries pass the fixed v3
contract: nine content permutations and 1,240 permitted derived-box coordinate
differences were reported. Forty of 41 ordered image inputs differ across runs.
The result explicitly records functional replay true, exact replay false and
exact full-physical replay false. Raw snapshots, images, prompts, actions,
failures, goals, budgets and source recording remain unchanged.

The separate export repair preserves its source snapshot and evidence hashes and
contains **36 accepted targets**. Student decisions 1–5 remain context only.
The preparation wrapper initially attempted to hash its generated `__pycache__`
directory; its source inventory was corrected before the manifest/export ran.
No additional simulator or model attempt was made for this export repair.

[Accepted export result](../results/coffee_takeover_export_repair_20261223T171024+0100/result.json) ·
[Verification](../results/coffee_takeover_export_repair_20261223T171024+0100/dataset/verification/takeover_01.json)

An explicit immutable continuation launched at 17:20:20 Berlin (PID 370279):
`results/coffee_learner_takeover_v3_continuation_20261223T172020+0100`.
It revalidates and copies the first recording unchanged, preserving its original
source, manifest, status, API log and evidence hashes under `reused_first/`.
It skips the first case's workers and attempts the remaining six fixed starts
through the official runner. Seven new reuse tests verify that behavior and
reject altered inputs, task identities or provenance. All prior rejections remain
preserved. Status, per-case results and the final progress entry are written by
the detached supervisor.

Coverage is currently one
preparation case, below the required two accepted cases in each phase. No model
training or performance-improvement claim follows from this recording result.

At 17:21 Berlin, the continuation accepted the unchanged first recording (36
targets) and began the second case, dirty-mug FloorPlan12. Current source/input,
frozen baseline and runtime-code integrity checks all pass. Six scheduled cases
remain in progress or pending.

[Current continuation status](../results/coffee_learner_takeover_v3_continuation_20261223T172020+0100/status.json)

[Current v3 report](coffee_learner_takeover_v3_2026-12-23.md) ·
[Current v3 status](../results/coffee_learner_takeover_v3_20261223T165444+0100/status.json)
