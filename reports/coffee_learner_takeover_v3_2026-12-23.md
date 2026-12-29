# Coffee learner-takeover recording pilot — December 23, 2026

Status: **completed**; phase **finished**; updated 2026-12-23T18:45:50+01:00.

Fixed 7 training cases: 3 accepted, 2 rejected, 2 without a qualifying natural failure.

Verification protocol: **functional_tape_v3**. First-case gate: **True**.

The saved balanced adapter acts through the original frozen-v2 prompt and official non-replay action loop. The teacher takes over only AFTER an executed learner failure in the requested phase. No learner error is staged, no unseen state is added to model inputs, and no budget or final goal is relaxed. Cases that do not encounter a qualifying failure remain no_takeover; they are not replaced.

Each successful rescue is checked by a separate fixed-response tape actor in the same official non-replay loop, using a fresh pristine source/cache copy and the original task count and pose. Exact full prompts, responses, executed failures and audited physical outcomes must match. Legacy exact_tape_v1 also requires cross-run PNG equality. Opt-in physical_tape_v2 instead requires full engine metadata/state equality at every input and action; cross-run image differences are reported separately. Opt-in functional_tape_v3 permits only unique receptacle-content ID permutations and derived per-object bounding-box coordinate differences <=1e-6 metre. All root poses, discrete states, actions, errors, prompts, goals and unknown metadata remain exact. Raw snapshots and every permitted difference remain recorded; this is functional training-data verification, not exact visual or physical replay. Original recording PNG/prompt hashes are always exact. Only successful teacher actions become targets; the full learner prefix remains input history.

This verifies recordings, not model improvement. All scenes are previously exposed TRAIN kitchens (7/12/13/14). There is no model training in this job.

First recording `takeover_01` is copied unchanged from `/data/5pourghe/vlm-household-agents/results/coffee_learner_takeover_v3_20261223T165444+0100` and reverified before export; its live/tape simulator runs are not repeated. The original status, source, API log, manifest and evidence hashes are preserved under `reused_first/`. Remaining fixed cases run normally.

| Case | Original episode | Requested phase | Scene | Result | Targets |
| --- | --- | --- | --- | --- | --- |
| takeover_01 | coffee_01 | preparation | FloorPlan7 | accepted | 36 |

takeover_01: Unchanged prior live/tape recording independently reverified and exported; no rerun

| takeover_02 | coffee_04 | preparation | FloorPlan12 | accepted | 30 |

takeover_02: Faithful independent replay and original full-task gates passed

| takeover_03 | coffee_08 | brewing | FloorPlan13 | accepted | 33 |

takeover_03: Faithful independent replay and original full-task gates passed

| takeover_04 | coffee_11 | brewing | FloorPlan14 | no_takeover | — |

takeover_04: No executed student failure in the predeclared phase; no error forced

| takeover_05 | coffee_03 | cleanup | FloorPlan7 | rejected | — |

takeover_05: Independent response tape failed; inspect tape artifacts

| takeover_06 | coffee_06 | cleanup | FloorPlan12 | rejected | — |

takeover_06: Independent response tape failed; inspect tape artifacts

| takeover_07 | coffee_02 | brewing | FloorPlan7 | no_takeover | — |

takeover_07: No executed student failure in the predeclared phase; no error forced


Coverage: `{'accepted_by_phase': {'preparation': 2, 'brewing': 1, 'cleanup': 0}, 'ready_for_training_data': False, 'training_started': False, 'new_optimizer_updates': 0}`.


Integrity: `{'source_sha256': True, 'preserved_input_sha256': True, 'frozen_source_sha256': True, 'runtime_code_and_pristine_inputs': True}`.


Artifacts: `/data/5pourghe/vlm-household-agents/results/coffee_learner_takeover_v3_continuation_20261223T172020+0100`; immutable intent/source/inputs, `status.json`, all live/tape traces, rejected attempts and accepted `dataset/train.json` with provenance. At least six accepted rescues, two per phase, are required for `ready_for_training_data`; training never starts automatically.
