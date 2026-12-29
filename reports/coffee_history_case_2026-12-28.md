# Coffee action history comparison

**December 28, 2026 · Pilot finished. The seven additional tasks were not launched.** Neither version drank coffee or completed either task. Only FloorPlan28 met the start-matching requirements. The retained model and default runtime are unchanged.

| Dirty mug task | Original history | Lowercase history | Starting state |
|---|---|---|---|
| FloorPlan28, original_16 | Failed in 37 decisions, 14 failed actions | Failed in 48 decisions, 13 failed actions | Exact match |
| FloorPlan19, extra_dirty_19 | Failed in 75 decisions, 4 failed actions | Failed in 75 decisions, 10 failed actions | Excluded from paired scoring |

Both arms used the retained Qwen adapter, corrected placement feedback and the official action loop. The brewing guard was off. The candidate changed only action verbs in the current episode’s displayed history. Each run started from the original setup. The pilot required both lowercase runs to drink coffee and complete all goals, both starts to match, and all evidence checks to pass.

## Why the saved example did not predict the live outcome

In FloorPlan28 the ordered images and prompts before case conversion matched through decision 14. Both agents had already tried to place the mug at an out-of-view coffee machine at decision 10. After finding the sink again, **the original agent chose PUT SinkBasin at 14 and the lowercase agent repeated PUT CoffeeMachine**. The second placement failed for the same visibility reason.

The original agent reached the exact input from the [saved-input diagnostic](coffee_policy_diagnosis_2026-12-26.md) at decision 24. It chose the fridge and later exhausted its failure budget looking for a missing salt shaker. The lowercase agent was still cleaning at 24 and never encountered that diagnostic input. After washing, it stored the mug in a cabinet at 30, found the machine at 32 and then failed eight times to pick up the invisible mug. It reached the repeat limit.

In FloorPlan19 both agents put the mug away before drinking and exhausted the step budget. The initial images were within the approved RGB bounds, but 17 coordinates of the mug’s oriented bounding box differed, by at most 2.39 × 10⁻⁷ m. The existing physical-state rule requires exact equality. These outcomes are descriptive only. No retries were made.

## Training evidence and next step

The **retained adapter** used 496 examples. Of these, 450 had no prior failures, 38 had one and eight had two. None had four or five prior failures like the lowercase FloorPlan28 decisions at 14 and 29. The separate 600-example candidate was previously rejected and did not run here.

Three retained labels combined a held dirty mug, no prior coffee, at least one failure and a just-completed FIND SinkBasin. All three came from FloorPlan7, where the machine was visible and the teacher temporarily put the mug there to clear the sink. One had exactly the same nine-action history as the FloorPlan28 lowercase run at decision 10. That placement failed in FloorPlan28. All seven retained examples of holding a clean empty mug after washing and before drinking had zero prior failures. This gap is a plausible explanation for the behavior. The comparison cannot establish why Qwen made those choices.

**Recommended next work** is to verify contrasting TRAIN-only examples where the machine is out of view, including the recovery after a failed placement and the return to brewing after washing. Require actual consumption, cleanup and independent replay before using labels. Keep evaluation traces out of training. No data collection, training or deployment was started during this follow-up.

## Verification

The supervisor finished at 06:02:30 Berlin time. The follow-up recomputed 15 source and 126 input hashes, both start comparisons, all four task and drink outcomes, and 235 ordered image, prompt and response receipts. All 121 noninitial candidate prompts changed only the intended verbs. Both initial prompts stayed unchanged. All 235 model requests returned HTTP 200. Ten handled missing-object errors in the control log corresponded to its salt shaker attempts. No supervisor, evaluator or inference failure was found. All workers exited and the local 15-minute checker remains enabled.

[Verification and training evidence](../results/coffee_history_case_20261228T042829+0100/followup_verification_2026-12-28.json) · [Decision audit](../results/coffee_history_case_20261228T042829+0100/pilot/decision_audit.json) · [Original supervisor report](../results/coffee_history_case_20261228T042829+0100/report.md)
