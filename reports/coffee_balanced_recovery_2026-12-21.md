# Balanced coffee recovery — evaluation completion

Status: **completed_with_unmatched_starts**, phase **finished**, updated 2026-12-22T13:28:36+01:00.

Training passed496/496 examples and124/124 optimizer updates, with exact adapter save/reload and valid-action probes. Validation NLL0.099433 ->0.092118. The four clean-empty teacher demonstrations passed full independent replay; the fixed training mix retained450 original examples plus23 clean and23 dirty early recovery targets.

The original evaluation stopped after15 completed rollouts because extra_empty_26 had different initial pixels in the balanced arm. All recorded initial agent/object metadata matched; 247239 of3145728 RGB channel values differed by at most1. This actual image difference remains excluded under the strict matching requirement. No pixel tolerance or score acceptance was relaxed.

Completion reuses every completed episode, including failures, and runs only the three remaining prefilled-FloorPlan3 episodes. No optimizer updates, outcome-selected retries or replacement task are introduced. Original failure/status/logs are preserved under `before_evaluation_completion`.

| Setup | Original adapter | Dirty-recovery adapter | Balanced adapter | Initial starts matched |
| --- | --- | --- | --- | --- |
| original_16 | False | True | False | True |
| original_17 | True | False | True | True |
| original_18 | True | True | True | True |
| extra_dirty_19 | False | False | True | True |
| extra_empty_26 | False | False | False | False |
| extra_prefilled_3 | False | False | False | True |

The original three-task result is2/3 for every adapter: balanced restores the empty task but fails dirty28; prefilled28 remains successful. Balanced also passes dirty19, where both anchors fail the full task. The complete strict six-task comparison is invalid while any setup is unmatched. Full-task passes require actual coffee and all cleanup/storage goals.

Completion outcome: `{'original_three': {'original_adapter': 2, 'dirty_recovery_adapter': 2, 'balanced_adapter': 2}, 'matched_task_count': 5, 'matched_totals': {'original_adapter': 2, 'dirty_recovery_adapter': 2, 'balanced_adapter': 3}, 'unmatched_tasks': ['extra_empty_26'], 'strict_six_task_comparison_valid': False, 'meets_predeclared_development_rule': False, 'reused_completed_rollouts': 15, 'new_rollouts': 3, 'new_optimizer_updates': 0, 'recommendation': 'Keep saved adapters; candidate still fails original dirty task and does not meet the improvement rule'}`.

Artifacts: `/data/5pourghe/vlm-household-agents/results/coffee_balanced_recovery_20261221T133805+0100`; `evaluation/comparison.json`, `evaluation_completion_manifest.json`, `evaluation_completion.log`, `status.json`, `outcome.json`, and preserved earlier evidence. The suite contains previously exposed development setups; no broad/unseen reliability claim follows.
