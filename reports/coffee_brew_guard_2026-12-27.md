# Coffee brewing safeguard comparison

**December 28 decision — keep the existing default.** The safeguard passed 5 of 8 matched cases versus 4 of 8 with placement feedback alone. The fixed rule failed because the primary dirty mug task still failed, one previous success was lost, and one pair had different starting states. No new weights were trained or deployed.

| Measure | Placement fix | Fix plus guard |
|---|---:|---:|
| Full success, matched starts | 4/8 | 5/8 |
| Verified coffee consumption, matched starts | 6/8 | 7/8 |
| Full success, all observed runs | 5/9 | 6/9 |
| Verified coffee consumption, all observed runs | 7/9 | 8/9 |

## What the guard actually changed

- **Primary dirty mug, FloorPlan28.** The guard rejected eight attempts to put the mug in the fridge at decisions 26 through 68. The agent repeatedly closed the fridge, put the mug on the counter, picked it up and tried the fridge again. It exhausted the step budget without drinking. The control also failed without drinking.
- **Dirty mug, FloorPlan2.** The guard blocked cabinet storage at decision 44. The agent then closed the cabinet, found the machine at 46, drank coffee at 51 and finished cleanup at 64. This is the only gain where the guard intervened. The initial images differed within the approved limits, so the trace alone cannot isolate the cause.
- **Prefilled mug, FloorPlan3.** Only the guard arm succeeded, but the storage rule never fired. Images first differed at decision 2 and model responses at 17.
- **Empty mug, FloorPlan9.** Only the control succeeded. The guard never fired here either. Initial images differed within tolerance and responses diverged at decision 2. Both drank coffee. The unsuccessful agent failed to clean and store the mug after repeatedly trying to pick up an invisible egg.
- **Empty mug, original_17.** Both succeeded. Identical initial pixels masked 52 reported differences in bounds, rotation, position and distance. The pair is excluded under the unchanged metadata rule.

Four pairs matched exactly and four met the approved image bounds with matching physical metadata. Every comparison uses the same retained weights. The two arms share the placement fix, so this run cannot establish the effect of the placement fix alone.

## Verification and next step

Recomputed all 12 source and 105 input hashes, both adapter identities, all start checks, all 18 goal and consumption outcomes, and all 945 prompt, ordered-image and response receipts. The server recorded 945 successful requests. No supervisor, evaluator or server error occurred. Worker logs contain handled missing SaltShaker failures in the primary control, cabinet visibility errors on FloorPlan26 and collision messages in the successful FloorPlan9 control. All workers finished. No retry or replacement run was launched.

The comparison is complete and the safeguard is rejected. Before another intervention, inspect the six-action fridge loop and the successful return to brewing on FloorPlan2 side by side. The unresolved behavior is choosing a different action after rejection. Further training or deployment is outside this completed comparison.

[Verification and hashes](../results/coffee_brew_guard_20261227T175856+0100/followup_verification_2026-12-28.json) · [Decision audit](../results/coffee_brew_guard_20261227T175856+0100/decision_audit.json) · [Original supervisor report](../results/coffee_brew_guard_20261227T175856+0100/report.md)

## All nine pairs

| Task | Placement fix | Fix plus guard | Matched start |
|---|---|---|---|
| original_16 | fail | fail | True |
| original_17 | pass | pass | False |
| original_18 | pass | pass | True |
| extra_dirty_19 | pass | pass | True |
| extra_empty_26 | fail | fail | True |
| extra_prefilled_3 | fail | pass | True |
| heldout_dirty_2 | fail | pass | True |
| heldout_empty_9 | pass | fail | True |
| heldout_prefilled_16 | pass | pass | True |
