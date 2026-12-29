# Coffee learner-takeover recording pilot — December 23, 2026

Status: **completed**; phase **proof_gate_failed**; updated 2026-12-23T16:44:23+01:00.

Fixed 7 training cases: 0 accepted, 1 rejected, 0 without a qualifying natural failure.

Verification protocol: **physical_tape_v2**. First-case gate: **True**.

The saved balanced adapter acts through the original frozen-v2 prompt and official non-replay action loop. The teacher takes over only AFTER an executed learner failure in the requested phase. No learner error is staged, no unseen state is added to model inputs, and no budget or final goal is relaxed. Cases that do not encounter a qualifying failure remain no_takeover; they are not replaced.

Each successful rescue is checked by a separate fixed-response tape actor in the same official non-replay loop, using a fresh pristine source/cache copy and the original task count and pose. Exact full prompts, responses, executed failures and audited physical outcomes must match. Legacy exact_tape_v1 also requires cross-run PNG equality. Opt-in physical_tape_v2 instead requires full engine metadata/state equality at every input and action; cross-run image differences are reported separately. Original recording PNG/prompt hashes are always exact. Only successful teacher actions become targets; the full learner prefix remains input history.

This verifies recordings, not model improvement. All scenes are previously exposed TRAIN kitchens (7/12/13/14). There is no model training in this job.

| Case | Original episode | Requested phase | Scene | Result | Targets |
| --- | --- | --- | --- | --- | --- |
| takeover_01 | coffee_01 | preparation | FloorPlan7 | rejected | — |

takeover_01: Independent response tape failed; inspect tape artifacts

| takeover_02 | coffee_04 | preparation | FloorPlan12 | pending | — |
| takeover_03 | coffee_08 | brewing | FloorPlan13 | pending | — |
| takeover_04 | coffee_11 | brewing | FloorPlan14 | pending | — |
| takeover_05 | coffee_03 | cleanup | FloorPlan7 | pending | — |
| takeover_06 | coffee_06 | cleanup | FloorPlan12 | pending | — |
| takeover_07 | coffee_02 | brewing | FloorPlan7 | pending | — |

Coverage: `{'accepted_by_phase': {'preparation': 0, 'brewing': 0, 'cleanup': 0}, 'ready_for_training_data': False, 'training_started': False, 'new_optimizer_updates': 0}`.


Integrity: `{'source_sha256': True, 'preserved_input_sha256': True, 'frozen_source_sha256': True, 'runtime_code_and_pristine_inputs': True}`.


Artifacts: `/data/5pourghe/vlm-household-agents/results/coffee_learner_takeover_v2_20261223T163708+0100`; immutable intent/source/inputs, `status.json`, all live/tape traces, rejected attempts and accepted `dataset/train.json` with provenance. At least six accepted rescues, two per phase, are required for `ready_for_training_data`; training never starts automatically.
