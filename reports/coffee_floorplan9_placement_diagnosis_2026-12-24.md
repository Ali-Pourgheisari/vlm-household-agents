# FloorPlan9 coffee placement diagnostic

Status: **completed**; phase **finished**; updated 2026-12-24T13:46:32+01:00.

One observational run with the original scene/seed and unchanged official teacher. Stop immediately after the first failed CoffeeMachine PutObject. Capture full raw metadata and screenshots before/after; change no simulator action. No generated output may be used for training, reference replacement or model comparison. The original failed evaluation remains failed.

Result: `{'state': 'captured_first_put_failure', 'eligible_for_training': False, 'eligible_as_reference': False, 'error': 'CoffeeMachine_16550f4d is full right now', 'object_id': 'CoffeeMachine|+01.54|+00.82|-00.75'}`

Integrity: `{'benchmark_unchanged': True, 'source_unchanged': True, 'inputs_unchanged': True}`

Failure: `None`

Artifacts: `/data/5pourghe/vlm-household-agents/results/coffee_floorplan9_placement_diagnosis_20261224T134600+0100`.

Inspection update 2026-12-24T14:21:39+01:00: the observational diagnostic finished13:46:32 with all three integrity checks true and captured the first raw PutObject failure. The held Mug is empty and held correctly. Immediately before/after the rejected PUT, CoffeeMachine_16550f4d lists only CounterTop_93a0498e as its contents; there is no other mug inside it. The machine is tilted about5.57degrees and its AABB spans y0.80228–1.24240 while the countertop slab spans y0.90050–0.91830. The before/after screenshots show the countertop passing through the lower machine area. These observations strongly suggest incorrect scene geometry/containment; a controlled repair has not yet been tested, so exact causality is not established by this capture alone. Frozen Python get_container_contents already ignores CounterTop; the rejection comes directly from AI2Thor PutObject. No Qwen call, training update or successful native reference occurred. Proposed next step: an explicitly versioned scene-setup repair verified in isolation and applied identically to native-reference generation and both evaluation arms, retaining the failed original scene/result; this has NOT been applied to the evaluation.

Scheduled follow-up verification: the local cron check ran14:00, but Codex could not resume this chat because the IDE owned its active writer; no continuation/repair ran. The previous checker incorrectly consumed that event despite dispatch failure. It now queues only this specific pre-model busy condition for a later scheduled attempt, retains unique logs and persistent dispatch status, and continues to deduplicate successful/non-transient attempts. Eight regression tests passed. This result is now reviewed/reported by the active chat and acknowledged once to avoid duplicate updates.
