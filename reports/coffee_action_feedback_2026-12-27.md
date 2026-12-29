# Coffee placement errors and interrupted brewing

27 December 2026 · Offline review of [the nine-task comparison](coffee_recovery_curriculum_2026-12-26.md)

**One confirmed runner bug and one separate model behavior problem.** The new evaluator options passed offline tests. Their effect on task completion is unknown. The retained adapter remains selected. Historical full-task scores remain 5/9 for the retained adapter and 6/9 for the rejected candidate.

## What went wrong

Decisions below start at 1. The error for decision N appears in the input to N+1. A recorded action success alone cannot establish that the agent consumed coffee.

| Task | Retained adapter | Trained candidate |
|---|---|---|
| Dirty mug, FloorPlan28, original_16 | Tried to drink from an empty mug at D3. The machine rejected a dirty mug at D6. After washing, stored the mug in the fridge at D26 and pursued an unavailable salt shaker. | Same first 11 actions and outcomes. D12 released the mug, avoiding an occupied pickup. D13 started an egg detour. D24 and D26 repeated an out-of-view placement. D45 opened a cabinet after eight earlier failures. D46 stored the mug before drinking. Five failed egg pickups led to five empty-handed fridge placements. |
| Dirty mug, FloorPlan19, extra_dirty_19 | After washing, D39 failed to place the mug at the unseen machine. D40 found the machine, D41 placed the mug, and D45 drank coffee. Cleanup succeeded. | First divergence at D3 was a failed drink. Both runs later cleared the soap bottle and washed the mug. After D44 failed to place it at the unseen machine, D45 opened a cabinet and D46 put the mug away. The sequence recurred at D60–62. The agent washed again without drinking. |

The machine was out of view and the agent held the mug at both FloorPlan19 recovery decisions. Their histories and image hashes differed. The retained run demonstrates one successful recovery, without establishing how the candidate would respond to a changed input. The objects were valid and the visibility error reached the prompt.

## Confirmed runner bug

The official Scenario.do method tried an empty list of alternate surfaces after a failed placement. The empty result replaced the primary errors. Player.step then saw no recorded error and marked the step successful. The official scenario test reproduces this behavior on the frozen source using controlled candidate returns.

Of nine historical empty-handed PUT attempts, six failed normally. Three PUT CounterTop attempts incorrectly reported success. All three had empty inventories before and after the action, a nonempty primary batch with no held object, and an empty fallback batch. They occurred in the candidate at FloorPlan19 D26 and FloorPlan3 D17 and D32. FloorPlan3 finished successfully. The evidence does not establish that the accounting bug caused the FloorPlan19 regression.

## Implemented changes

The project [Qwen evaluator](../scripts/evaluate_coffee_qlora.py) accepts two explicit values under `evaluation.runtime_variants` per arm. Unspecified arms keep `frozen_v2`. Both variants patch a fresh, hash-checked working copy of the official runner and save the diff and source hashes. Existing frozen jobs do not acquire the new code.

- **placement_feedback** rejects PUT before dispatch when the inventory is known empty. An empty fallback cannot erase an earlier failure. A real successful fallback remains valid, a failed fallback can return its own error, and a single-target PUT with all candidates filtered out reports failure. [Patch implementation](../scripts/coffee_action_patch.py)
- **coffee_brew_guard** includes the placement fixes and adds [one coffee-specific rule](../scripts/coffee_brew_guard.py). It requires the exact dirty-mug rejection from the machine followed by successful CLEAN Mug. While brewing is unresolved, it rejects storage of the held mug in a cabinet, drawer or fridge. It reports the earlier visibility failure when relevant. Successful machine activation or a successful drink clears the restriction. A failed drink cannot clear it.

Rejections consume ordinary decisions and return feedback on the next prompt. The model still chooses the next action. No automatic navigation, free retry, teacher action, new goal credit or prompt-wide reminder was added. The rule assumes a single task mug, recognizes the two recorded coffee instructions, and requires explicit CLEAN. It can miss automatic washing and may interfere with deliberate temporary storage after a dirty-mug rejection. It does not prevent unrelated detours or guarantee a return to brewing.

## Offline validation

The [audit](../scripts/audit_coffee_action_feedback.py) matched all 926 model responses with the saved prompt and ordered input image hashes across 18 official rollouts. It checked the rules at each recorded decision independently. Once a decision changes, later saved actions cannot predict the new trajectory.

| Check on original recordings | Result |
|---|---|
| Empty-hand PUT | 9 actions in 4 candidate rollouts, including 2 successful rollouts |
| Interrupted-brew storage check alone | 6 actions across 4 failed rollouts, 0 across the 11 successful rollouts |
| Storage decisions flagged | FloorPlan28 retained D26 and candidate D46, FloorPlan19 candidate D46 and D62, FloorPlan2 retained D44 and D67 |
| Selected training labels blocked by either precondition | 0/600 |

An unconditional storage ban would also have intervened at D45 in the successful FloorPlan2 candidate run. That run recovered, brewed and drank at D57. This is why the optional rule requires evidence of an interrupted brew.

**Training coverage remains limited.** All 450 original examples contained zero prior failures. All 90 natural and 60 controlled recovery examples contained exactly one. At the comparable FloorPlan19 decisions the retained model had three recorded failures and the candidate had five. Of four examples immediately after an invisible-machine placement failure, three taught FIND CoffeeMachine with an initially clean mug and one taught cleanup after drinking. None combined a prior wash, coffee still outstanding and this failure.

Physical before/after records found 26 clean, empty, held mug examples before consumption. All targeted FIND or PUT CoffeeMachine. Fifteen followed an actual dirty-to-clean transition, including at least one per controlled variant. Counting CLEAN commands alone missed automatic washing. These findings support a gap in compound recovery examples. They do not prove a training cause or a selector defect.

**Tests** — [9 focused tests](../tests/test_coffee_action_feedback.py) and the full 380-test suite passed in the existing training environment with GPU access disabled for the full rerun. The official-loop test uses a mock model and simulator. The original source, both adapter hashes, 18 plans, 26 training audits and review ZIP integrity were checked. No live model rollout, simulator episode, training run or deployment was performed.

## Evidence and next decision

[Offline audit](../results/coffee_action_review_20261227T162420+0100/audit_02/audit.json) · [10 decisions with input images and prompts, 14 MiB](../results/coffee_action_review_20261227T162420+0100/audit_02/decisions.zip) · [Verification](../results/coffee_action_review_20261227T162420+0100/verification.json) · [Suite log](../results/coffee_action_review_20261227T162420+0100/suite_training_env.log)

Before adoption, compare placement feedback alone against the same feedback plus the brew guard with the retained weights and fixed start, scoring and retention requirements. Include the previously successful cases. Further training should wait for verified TRAIN-only examples of post-wash machine failures with multiple prior mistakes. No evaluation trajectory was used as training data.
