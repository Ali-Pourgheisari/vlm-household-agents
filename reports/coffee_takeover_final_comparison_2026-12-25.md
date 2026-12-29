# Coffee continuation: final comparison — December25,2026

Verified 2026-12-25T04:03:24+01:00. **Retain the current adapter.** Training and all18rollouts completed, but the candidate failed the unchanged selection rule. No further experiment or rollout was launched.

The controlled subset contains8matched tasks: current4/8(50%), candidate3/8(37.5%). Candidate gained1task and lost2current successes. All9observed rollouts give5/9current versus4/9candidate, but these are not the controlled comparison because original_17 is unmatched. The candidate also failed the primary dirty-mug task original_16, so the original-three-pass gate failed independently of the unmatched case.

| Fixed task | Kitchen / condition | Current full task | Candidate full task | Start match | Observed outcome |
| --- | --- | --- | --- | --- | --- |
| original_16 | FloorPlan28 / Mug(d) | Fail | Fail | exact | Both failed; candidate attempted drinking an empty/dirty mug, then repeated FIND SaltShaker; coffee not consumed. |
| original_17 | FloorPlan28 / empty | Pass | Pass | unmatched | Both observed passes; excluded because reported physical state differed despite identical PNG and agent pose. |
| original_18 | FloorPlan28 / has_coffee | Pass | Pass | exact | Both consumed coffee, cleaned and stored the mug. |
| extra_dirty_19 | FloorPlan19 / Mug(d) | Pass | Fail | exact | Regression: candidate eventually cleaned/stored mug but never brewed/drank coffee; diverted into other-object cleanup. |
| extra_empty_26 | FloorPlan26 / empty | Fail | Fail | bounded | Both drank coffee but failed full cleaning/storage completion. |
| extra_prefilled_3 | FloorPlan3 / has_coffee | Fail | Pass | exact | Candidate gain in full task completion; both drank coffee. |
| heldout_dirty_2 | FloorPlan2 / Mug(d) | Fail | Fail | exact | Both failed; neither consumed actual coffee. |
| heldout_empty_9 | FloorPlan9 / empty | Pass | Fail | exact | Regression: candidate drank coffee but left mug dirty/unstored after repeated failed Egg pickup attempts. |
| heldout_prefilled_16 | FloorPlan16 / has_coffee | Pass | Pass | bounded | Both pass the originally blocked kitchen; candidate25 actions versus current42. |

## Training and verification

Full continuation finished540microsteps/135optimizer updates on the fixed540-example mix (450original+90recovery), starting from the pinned parent with a fresh optimizer. It updated288adapter tensors. Validation token NLL fell from0.09211798 to0.08745977 (5.1% lower). Save/reload action-generation probes passed. These checks confirm successful training, not improved full-task behavior.

All9preflight starts passed before optimization (6exact,3bounded). During the actual paired evaluation,6starts were exact and2were within the approved RGB bound. original_17 failed exact reported physical-state matching:136field differences, including small object position/rotation/bounding-box/distance differences; its PNG/agent pose matched exactly and both models passed. The declared no-physical-tolerance rule was enforced, the pair excluded, and the complete-nine gate failed. The pair was not retried and no limit was relaxed.

This scheduled follow-up independently recomputed all18full-task summaries from original plans/audits, including actual-coffee evidence; all9start reports from original captures; comparison counts and selection outcome from the frozen implementation; and every final source/preserved-input/dataset/intent/experiment-plan integrity check. All re-attestations matched the saved results. Verification receipt: `/data/5pourghe/vlm-household-agents/results/coffee_placement_resume_20261224T165715+0100/followup_verification_2026-12-25.json`.

## Failure evidence and limits

On FloorPlan19 the candidate received explicit errors that the mug was empty and then dirty, later succeeded in cleaning/storing it, but never returned to brewing/drinking. It continued handling Apple/SaltShaker/Egg instead. On corrected FloorPlan9 it brewed/drank successfully, then faucet activation was blocked by objects in the basin. It moved some blockers, attempted an incompatible Egg-to-Cabinet placement, and eventually repeated successful FIND Egg followed by failed PICKUP Egg until termination, leaving mug cleaning/storage incomplete. These are observed missed-subgoal and recovery-loop symptoms. The traces do not establish which individual training example or training setting caused the regression.

Both arms used the same placement guard and scene corrections. The FloorPlan16 teacher fix remains independently verified, and both student arms completed that task. This successful repair does not offset the two matched regressions elsewhere.

## Rollback and current state

Automatic rollback finished at2026-12-25T03:59:49+01:00; all8source/test entries independently match their original SHA or expected absence;0conflicts. The current parent/default adapter SHA remains`9af20b5e1550d75964f6174f7e47fc1b70eddc0aa6b6333ff429dc9c88ef8813`. The unsuccessful candidate is preserved at`/data/5pourghe/vlm-household-agents/results/coffee_placement_resume_20261224T165715+0100/training/pilot/adapter` with SHA`6692418da2cda8f64f1717fc1bab6e684e0c0a7fb2f061b365eb09702c6ed32a`. It was never selected as the global default.

The bounded-start/pipeline integration was restored to its pre-activation version. The separately verified teacher placement guard, its opt-in verifier support, raw recordings and all failed attempts remain available. Supervisor, trainer and model-server PIDs have exited; GPU utilization was0%and39MiBused at the process check. No replacement worker is needed or authorized by this failed outcome.

## Next step

Keep the current model. Use the preserved matched failure traces to specify corrections for retaining unfinished coffee subgoals and breaking repeated instance-grounding/pickup failures. Treat these as proposed work; no new feature, retraining recipe, dataset change or experiment has been started. The simulator-start reproducibility issue also remains recorded; do not silently relax the physical-state gate or rerun this pair to improve eligibility.

Both terminal coordinator/training jobs are being acknowledged in the existing local scheduler after this review, preventing duplicate continuations. The fifteen-minute cron entry remains enabled for future authorized jobs.

Complete experiment: `/data/5pourghe/vlm-household-agents/results/coffee_placement_resume_20261224T165715+0100`. Earlier live report: reports/coffee_bounded_start_rollout_2026-12-24.md.
