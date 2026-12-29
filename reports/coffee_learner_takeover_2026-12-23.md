# Coffee learner-takeover recording pilot — December 23, 2026

Status: **completed**; phase **finished**; updated 2026-12-23T12:19:10+01:00.

Fixed six training cases: 0 accepted, 5 rejected, 1 without a qualifying natural failure.

The saved balanced adapter acts through the original frozen-v2 prompt and official non-replay action loop. The teacher takes over only AFTER an executed learner failure in the requested phase. No learner error is staged, no unseen state is added to model inputs, and no budget or final goal is relaxed. Cases that do not encounter a qualifying failure remain no_takeover; they are not replaced.

Each successful rescue is checked by a separate fixed-response tape actor in the same official non-replay loop, using a fresh pristine source/cache copy and the original task count and pose. Exact full prompts, ordered images, responses, executed failures and physical outcomes must match. Only successful teacher actions become targets; the full learner prefix remains input history.

This verifies recordings, not model improvement. All scenes are previously exposed TRAIN kitchens (7/12/13/14). There is no model training in this job.

| Case | Original episode | Requested phase | Scene | Result | Targets |
| --- | --- | --- | --- | --- | --- |
| takeover_01 | coffee_01 | preparation | FloorPlan7 | rejected | — |

takeover_01: Live worker failed; preserve audit and console.log

| takeover_02 | coffee_04 | preparation | FloorPlan12 | rejected | — |

takeover_02: Live worker failed; preserve audit and console.log

| takeover_03 | coffee_08 | brewing | FloorPlan13 | rejected | — |

takeover_03: Live worker failed; preserve audit and console.log

| takeover_04 | coffee_11 | brewing | FloorPlan14 | no_takeover | — |

takeover_04: No executed student failure in the predeclared phase; no error forced

| takeover_05 | coffee_03 | cleanup | FloorPlan7 | rejected | — |

takeover_05: Independent response tape failed; inspect tape artifacts

| takeover_06 | coffee_06 | cleanup | FloorPlan12 | rejected | — |

takeover_06: Live worker failed; preserve audit and console.log


Coverage: `{'accepted_by_phase': {'preparation': 0, 'brewing': 0, 'cleanup': 0}, 'ready_for_training_data': False, 'training_started': False, 'new_optimizer_updates': 0}`.


Integrity: `{'source_sha256': True, 'preserved_input_sha256': True, 'frozen_source_sha256': True, 'runtime_code_and_pristine_inputs': True}`.


Artifacts: `/data/5pourghe/vlm-household-agents/results/coffee_learner_takeover_20261223T112732+0100`; immutable intent/source/inputs, `status.json`, all live/tape traces, rejected attempts and accepted `dataset/train.json` with provenance. Six accepted rescues, two per phase, are required for `ready_for_training_data`; training never starts automatically.


## Verified post-run update — 2026-12-23T13:43:48+01:00

The pilot finished at12:19:10 Berlin time. No supervisor or inference server remains active. **0 accepted,5 rejected,1 no_takeover;0 new training examples and0 optimizer updates.**

| Cases | What actually failed |
| --- | --- |
| takeover_01/02/03/06 | Teacher attempted TOGGLE_ON Faucet while SinkBasin contained WineBottle/Egg/Potato/Potato. Teacher did not clear the blocking contents first. These actions were rejected by the official simulator. |
| takeover_05 | Live rescue completed all goals in25 actions (original budget25), with actual held-coffee DRINK and final clean/empty/stored mug. Independent response replay rejected its first input image before any action. |
| takeover_04 | No qualifying brewing-phase learner failure; no takeover forced. The learner did not complete the task, so this is not a successful rescue. |

For takeover_05, recorded initial-state metadata matches, but decoded RGB images differ in59,921/1,048,576 pixels by at most2 intensity values per channel. This is a real pixel difference, not solely a PNG encoding difference; its source is not established by this check. Strict acceptance was preserved. The replay's later ZeroDivisionError is a secondary official-result aggregation error after zero actions, not the initial rejection cause.

The73 preflight checks did not establish runtime recording success. Next collection issues to address are teacher handling of blocked sinks and reproducibility of the initial replay image. No new rollout, retry, training, model change or acceptance-rule relaxation was performed in this update. Detailed diagnostics: `/data/5pourghe/vlm-household-agents/results/coffee_learner_takeover_20261223T112732+0100/postrun_diagnostic_update.json`.
