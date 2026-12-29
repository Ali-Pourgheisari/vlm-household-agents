# Coffee recovery curriculum — final results, December 27, 2026

**The trained candidate passed 6/9 tasks versus 5/9 for the retained model, but is rejected by the fixed acceptance rule.** It gained FloorPlan3 prefilled-coffee cleanup and held-out FloorPlan2 dirty-mug completion, lost the previously successful FloorPlan19 dirty-mug task, and still failed the primary FloorPlan28 dirty-mug task. The retained model remains selected.

Pipeline finished at 02:50:18 Europe/Berlin on December 27. Independent terminal review completed 2026-12-27T03:05:01+01:00. Training, all 18 official rollouts, and evidence checks finished. No workers or GPU compute processes remain.

## Full-task comparison

All nine pairs passed the unchanged start-matching gate. Seven had exact PNGs; FloorPlan2 dirty and FloorPlan9 empty used the previously approved RGB bound with exact normalized reported physical metadata. Full success requires actual coffee consumption and all original cleanup/storage/appliance goals. Drinking alone is insufficient.

| Task | Current | Trained | Steps current / trained | Failed actions current / trained | Change |
| --- | --- | --- | ---: | ---: | --- |
| Dirty mug · FloorPlan28 (primary) | Fail | Fail | 37 / 69 | 14 / 17 | Same outcome |
| Empty mug · FloorPlan28 (primary) | Pass | Pass | 23 / 23 | 1 / 1 | Same outcome |
| Prefilled coffee · FloorPlan28 (primary) | Pass | Pass | 16 / 18 | 0 / 1 | Same outcome |
| Dirty mug · FloorPlan19 | Pass | Fail | 58 / 75 | 3 / 6 | Regression |
| Empty mug · FloorPlan26 | Fail | Fail | 81 / 67 | 6 / 19 | Same outcome |
| Prefilled coffee · FloorPlan3 | Fail | Pass | 63 / 52 | 11 / 6 | Gain |
| Dirty mug · FloorPlan2 (held out) | Fail | Pass | 75 / 68 | 6 / 7 | Gain |
| Empty mug · FloorPlan9 (held out) | Pass | Pass | 79 / 50 | 8 / 5 | Same outcome |
| Prefilled coffee · FloorPlan16 (held out) | Pass | Pass | 42 / 30 | 0 / 2 | Same outcome |

Overall: current **5/9**, trained **6/9**. The three held-out coffee kitchens were **2/3 versus 3/3**. Both models physically drank coffee in **7/9** tasks; their failures differ. This is a small, fixed, previously exposed development/retention suite plus three kitchens held out from coffee training/validation, not evidence of broad reliability.

The candidate fails two declared adoption requirements: all three primary tasks must pass, and no existing matched success may be lost. It fails the dirty primary task and regresses on FloorPlan19. Two gains and a higher total do not override those requirements. All cases remained included under the original policy; no seeds, settings, goals or gates were changed after outcomes.

## What failed in the saved traces

- **Primary dirty mug, FloorPlan28:** the candidate never drank coffee. Its final goal record shows the mug clean, empty and put away, with Drink Coffee still false. Late actions repeatedly FIND/PICKUP Egg, receive visibility failures, and then attempt PUT Fridge with no held object. It used 69 actions with 17 failures versus the current model’s 37 actions with 14 failures. The previous missing-SaltShaker failure has not become reliable end-to-end coffee completion.
- **Regression, FloorPlan19:** current completes coffee and all goals in 58 actions; candidate uses 75 actions without consuming coffee. Its final sequence washes the mug again, releases the sponge and picks up the mug; Drink Coffee and final put-away goals remain false.
- **Empty mug, FloorPlan26:** both drink coffee but fail cleanup/storage. Candidate repeatedly tries to put a held Potato in incompatible Cabinets and receives incompatible/visibility/already-closed errors; its mug remains dirty and not put away.

These are genuine model/task failures with preserved official traces, not setup or implementation exceptions. They show unreliable phase progression and repeated interactions after specific errors. They do not isolate a single training mechanism or prove which data component caused either gain or regression.

## Collection and training actually completed

All six declared controlled demonstrations passed on their first attempts, including fresh independent response-tape verification: occupied-hand, visibility and missing-candidate failures in each of two original dirty-mug TRAIN starts (FloorPlan7 and FloorPlan12). They produced 197 eligible teacher continuation targets; 60 were selected by the predeclared rule. These are six variants of two starts, explicitly not six natural learner recoveries or six independent tasks. Scripted setup/failure actions remain history and are excluded from loss targets. The teacher used privileged state only for action selection; student-facing prompts/images stayed unchanged.

The existing natural recovery source was independently reverified with preparation2/brewing3/cleanup2 accepted rescues. The fixed mix was 450 original successes +90 natural recovery examples (30 per phase) +60 controlled examples (20 per failure type, ten per kitchen), totaling 600. Mandatory first correction, actual teacher drink and final action were retained without replacement. Validation96 and development90 stayed byte-identical. No held-out kitchen supplied optimizer labels.

Official loader checks passed all 786 examples and 393 batches, with zero truncation or lost labels at context8192. A separate eight-update smoke covered the longest sample, original data, all natural phases and all controlled failure types. The full continuation then restarted from the retained parent with a fresh optimizer: pinned Qwen3-VL-8B-Instruct, NF4/BF16, frozen vision, LoRA8, original image/context settings, learning rate1e-5, seed20261223, microbatch1/accumulation4, one pass of600 examples and150 updates. Thus 158 updates ran across the isolated smoke and full candidate stages; the candidate itself received150.

Validation action NLL decreased **0.092118 → 0.073373**. All288 adapter tensors changed; exact tensor save/reload and valid-format generation probes passed. These checks verify training mechanics and held-out label prediction, not task correctness. The data mix and continuation changed together, so gains cannot be attributed solely to one correction type.

## Independent terminal verification

- Recomputed all18 official rollout summaries from raw plans and audited physical coffee events; recomputed the fixed nine-task selection outcome.
- Matched all926 actual inference-server receipts to exact saved prompt, ordered previous/current images and model responses (474 current,452 candidate). No missing or extra inference receipt.
- Recomputed all nine full-state/start-image comparisons: seven exact; two within the predeclared bound. FloorPlan2 maximum RGB-channel delta1/mean0.085773; FloorPlan9 maximum2/mean0.184539. No coordinate tolerance was introduced into evaluation.
- Rechecked all31 source,14,120 preserved-input and60 frozen benchmark manifest entries; all12 collection runtime inventories match outside the two declared writable caches. Rechecked832 dataset hashes,18,396 training preserved-input hashes and the frozen training plan.
- Independently checked900 Python/prompt source copies across18 official evaluation workers; no code/prompt drift. Saved controlled verification receipts, loader/context gates, smoke/full update counts, candidate hash, retained parent hash and exact reload evidence passed.
- Supervisor459054, evaluator466825 and inference server466826 exited; GPU compute list is empty. Supervisor/evaluator/server logs contain no traceback. The local15-minute cron remains enabled for later authorized jobs; the reviewed terminal fingerprint is durably acknowledged and independently verified in the actual local store.

Retained adapter: `9af20b5e1550d75964f6174f7e47fc1b70eddc0aa6b6333ff429dc9c88ef8813`. Rejected candidate: `fdc92320026d7ecf2d89b92281a88a7d458f77b04fa448dcc77d465351ccfd9b`. Both are preserved. No global default was changed; experiment-local selection points to the retained adapter.

## Next state

**No further training or experiment is launched.** Candidate adoption is blocked by genuine failed primary/retention prerequisites. The authorized fixed pipeline is complete. Further corrections should first be grounded in the saved phase-skipping and regression traces; a new training search or altered acceptance rule is not authorized by this follow-up. No model/simulator calls or optimizer updates occurred during terminal review.

## Evidence

- [Independent final verification](/data/5pourghe/vlm-household-agents/results/coffee_recovery_curriculum_20261226T135250+0100/followup_verification_final_2026-12-27.json)
- [Final task comparison and start reports](/data/5pourghe/vlm-household-agents/results/coffee_recovery_curriculum_20261226T135250+0100/training/evaluation/comparison.json)
- [Predeclared selection outcome](/data/5pourghe/vlm-household-agents/results/coffee_recovery_curriculum_20261226T135250+0100/outcome.json)
- [Exact inference events](/data/5pourghe/vlm-household-agents/results/coffee_recovery_curriculum_20261226T135250+0100/training/evaluation/inference_events.jsonl)
- [Training and validation result](/data/5pourghe/vlm-household-agents/results/coffee_recovery_curriculum_20261226T135250+0100/training/pilot/result.json)
- [Selected retained adapter](/data/5pourghe/vlm-household-agents/results/coffee_recovery_curriculum_20261226T135250+0100/training/selected_adapter.json)
- [Evaluation evidence SHA-256 inventory](/data/5pourghe/vlm-household-agents/results/coffee_recovery_curriculum_20261226T135250+0100/followup_evaluation_evidence_sha256_2026-12-27.json)
- [Original autogenerated report](/data/5pourghe/vlm-household-agents/results/coffee_recovery_curriculum_20261226T135250+0100/report.md)
