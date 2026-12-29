# Coffee pending goals and truthful FIND — December25,2026

Status: **completed**; phase **finished**; updated 2026-12-25T17:28:56+01:00.

Same retained balanced adapter in both arms. The intervention adds explicit unfinished coffee goals based on visible/held physical action evidence, remembers successful blocker relocations, and rejects a FIND result that leaves the executor-selected target invisible. The original runner swallows some navigation failures and returns success anyway. Candidate fallback, navigation, actions, limits and final goal evaluation remain official. No scripted action is added, no teacher goal/hidden location is exposed, and no training is performed.

Fixed diagnostic cases, chosen before inference: dirty28, dirty19, corrected empty9, prefilled16 retention. All have already been exposed in development; this is not an unseen-test claim. Both arms share the same verified placement guard, scene setup and original task references/budgets. Model input differs by declared observation context; initial RGB/state must pass the unchanged approved policy. No outcome-selected retry or task replacement.

Acceptance: all4starts matched; all3problem cases pass under intervention; at least1gain; no lost current success; source/input/prompt/action audit integrity. A failed gate retains the current/default runtime and preserves all results. This opt-in variant is isolated in copied source, so no default deployment needs to be undone.

| Task | Current runtime | Goal recovery | Start matched |
| --- | --- | --- | --- |
| original_16 | False | False | True |
| extra_dirty_19 | True | False | True |
| heldout_empty_9 | True | False | True |
| heldout_prefilled_16 | True | False | True |

outcome: `{'meets_fixed_rule': False, 'matched_task_count': 4, 'matched_totals': {'current_runtime': 3, 'goal_recovery': 0}, 'gains': [], 'regressions': ['extra_dirty_19', 'heldout_empty_9', 'heldout_prefilled_16'], 'all_three_problem_cases_pass': False, 'recommended_runtime': 'current_runtime', 'automatic_default_change': False, 'new_optimizer_updates': 0, 'scope': 'four exposed development diagnostics, not generalization evidence'}`

integrity: `{'source_sha256': True, 'input_sha256': True}`

Artifacts: `/data/5pourghe/vlm-household-agents/results/coffee_goal_recovery_20261225T142613+0100`; original prior failed training preserved. Source/bootstrap/plan manifests, full original prompts/images/action traces, per-instance FIND/PICKUP attempts and honest-result receipts retained.

## Independent terminal verification — 2026-12-25T20:17:30+01:00

**Reject this runtime intervention and retain the current runtime.** The pipeline completed all eight official rollouts successfully as an evaluation process, but the intervention failed the task-success/retention prerequisite. This is a genuine negative model/task result, not a setup failure eligible for repair and retry. There were no gains and three regressions. The variant was isolated and never became the default; no default rollback or model-weight rollback is needed. No new training, worker, experiment, commit or push was launched by this follow-up.

| Fixed task | Current full success | Intervention full success | Intervention drank coffee | Steps current / intervention |
| --- | --- | --- | --- | --- |
| Dirty mug, FloorPlan28 (original_16) | Fail | Fail | No | 37 / 69 |
| Dirty mug, FloorPlan19 (extra_dirty_19) | Pass | Fail | No | 58 / 75 |
| Empty mug, corrected FloorPlan9 (heldout_empty_9) | Pass | Fail | Yes | 79 / 37 |
| Prefilled mug, FloorPlan16 (heldout_prefilled_16) | Pass | Fail | Yes | 42 / 45 |

Full success requires the official pass, every original task goal, and audited physical coffee consumption; drinking alone is insufficient. The last two intervention tasks consumed coffee but left washing/storage goals incomplete.

Verification independently recomputed all eight saved plan/action/physical-coffee summaries, all four start comparisons, and the final selection rule. All four starts matched the approved policy with exact reported physical state: three exact PNG pairs and one bounded FloorPlan9 pair (maximum channel difference2/255, mean0.170027/255; input images unmodified and not identical in that pair). All14 frozen source hashes and all19,343 preserved input hashes match. Both arms and the retained parent have adapter SHA `9af20b5e1550d75964f6174f7e47fc1b70eddc0aa6b6333ff429dc9c88ef8813`.

All226 intervention decisions have matching actual model prompt records and executor receipts; actual prompt hashes and the unfinished-goal context were checked. No invisible FIND was falsely reported successful in the intervention receipts, but the new truthful-FIND rejection fired **zero times** across these tasks. Thus this comparison does not demonstrate that correction's benefit or establish it caused the regressions. Observation-state context and new goal/relocation reminders were bundled; the experiment cannot isolate which prompt addition caused the behavior change.

Observed failure traces:

- FloorPlan28: the intervention repeatedly searched for Mug/DishSponge and tried to pick up the mug already held, despite explicit occupied-hand and unfinished-coffee context; it exhausted the step budget. The control failed separately on repeated nonexistent SaltShaker candidates.
- FloorPlan19: the intervention repeatedly moved/retrieved the mug and returned to other objects, never drank coffee and exhausted the step budget. Its final actions include finding SaltShaker, trying to pick up a mug outside visibility, finding/retrieving it again. The control completed coffee, washing and cabinet storage.
- FloorPlan9: after drinking, the intervention repeatedly attempted PICKUP Mug while it was invisible and stopped at Max_Repeats. Washing/storage remained incomplete.
- FloorPlan16: after drinking, the intervention failed PUT SinkBasin outside visibility and attempted to pick up DishSponge/Mug with the mug already held; washing/storage remained incomplete.

These traces establish failure to select/recover valid actions despite supplied state. They do not prove an underlying model-training cause, and more goal text is not established as a solution.

Supervisor434519, evaluator434524 and model server434525 have exited; no experiment worker remains. GPU inspection showed0% utilization/39MiB and no compute process. The server-local fifteen-minute follow-up cron remains installed. The original task/seed/budget/gate and all failed attempts are preserved.

**Remaining blocker and proposed next work:** action selection still repeats invalid pickups and visibility-dependent actions after concrete feedback. Keep the current runtime; review that action-selection/feedback boundary from the saved failures before proposing a narrowly scoped correction. No further experiment, ablation, training search or automatic adoption is authorized by this terminal follow-up.

Independent machine-readable receipt: `/data/5pourghe/vlm-household-agents/results/coffee_goal_recovery_20261225T142613+0100/followup_verification_final_2026-12-25.json`.
