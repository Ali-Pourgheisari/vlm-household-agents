# Coffee recovery collection completion

Status: **completed**; phase **finished**; updated 2026-12-23T23:53:56+01:00.

The original seven cases and their outcomes remain preserved. Three accepted recordings and all 99 original examples are reused byte for byte; the two no-takeover cases are historical context and have no new model calls. The two successful cleanup live traces remain unchanged. Each receives one new independent official response-tape run with a predeclared passive 30-second wait before returning response 1. This wait adds no simulator action and changes no state directly. Temperature and every existing discrete/full-goal check remain exact. The first failed cleanup proof stops all remaining work, including GPU/model startup. Only if both pass are the two additional fixed TRAIN brewing cases attempted once.

Functional replay retains the existing <=1e-6 metre derived bounding-box allowance and unique receptacle-content permutations; no other normalization is added. No training or optimizer updates run in this job. Successful collection does not show model improvement.

| Case | Source | Phase | Result | Targets |
| --- | --- | --- | --- | --- |
| takeover_01 | coffee_01 | preparation | accepted | 36 |

takeover_01: Original accepted recording/export retained unchanged; no rerun

| takeover_02 | coffee_04 | preparation | accepted | 30 |

takeover_02: Original accepted recording/export retained unchanged; no rerun

| takeover_03 | coffee_08 | brewing | accepted | 33 |

takeover_03: Original accepted recording/export retained unchanged; no rerun

| takeover_04 | coffee_11 | brewing | no_takeover | — |

takeover_04: Original no-takeover outcome retained; no new model or simulator calls

| takeover_05 | coffee_03 | cleanup | accepted | 13 |

takeover_05: Independent functional replay and original full-task gates passed

| takeover_06 | coffee_06 | cleanup | accepted | 17 |

takeover_06: Independent functional replay and original full-task gates passed

| takeover_07 | coffee_02 | brewing | no_takeover | — |

takeover_07: Original no-takeover outcome retained; no new model or simulator calls

| takeover_08 | coffee_05 | brewing | no_takeover | — |

takeover_08: No executed student failure in the predeclared phase; no error forced

| takeover_09 | coffee_07 | brewing | no_takeover | — |

takeover_09: No executed student failure in the predeclared phase; no error forced


coverage: `{'accepted_by_phase': {'preparation': 2, 'brewing': 1, 'cleanup': 2}, 'ready_for_training_data': False, 'training_started': False, 'new_optimizer_updates': 0}`


integrity: `{'source_sha256': True, 'preserved_input_sha256': True, 'frozen_source_sha256': True, 'runtime_code_and_pristine_inputs': True}`


Artifacts: `/data/5pourghe/vlm-household-agents/results/coffee_collection_completion_20261223T224704+0100`. Original provenance and rejected tapes: `prior_collection/`.
