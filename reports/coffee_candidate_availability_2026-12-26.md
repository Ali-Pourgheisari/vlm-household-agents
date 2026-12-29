# Coffee candidate availability — verified final outcome, 2026-12-26

**Retain the current runtime. The correction did not solve the primary task or demonstrate an improvement.** All eight official rollouts completed. Raw full-task successes were3/4 for each version; the controlled result is2/3 for each because dirty19 failed the fixed initial-state gate. No gains or lost successes among matched pairs. The all-four-starts/all-three-problem-cases/gain prerequisite failed, so there is no authorized successful next stage.

| Fixed task | Current full success | Availability full success | Start eligibility | Steps current / availability |
| --- | --- | --- | --- | --- |
| Dirty mug, FloorPlan28 (original_16) | Fail | Fail | Exact matched | 37 / 35 |
| Dirty mug, FloorPlan19 (extra_dirty_19) | Pass | Pass | **Excluded: physical metadata differs** | 58 / 58 |
| Empty mug, corrected FloorPlan9 (heldout_empty_9) | Pass | Pass | Approved bounded match | 64 / 79 |
| Prefilled mug, FloorPlan16 (heldout_prefilled_16) | Pass | Pass | Exact matched | 42 / 42 |

Full success combines the official pass, every original goal and audited actual coffee consumption. Both versions consumed coffee on the three observed successful tasks; neither did on dirty28. This is a fixed exposed development comparison, not broad generalization evidence.

## What the correction actually did

On dirty28 the first28prompt texts, model responses and actions/outcomes match between arms;26/28current images match byte-for-byte (two post-washing frames differ). ActualD28 FIND SaltShaker returns no candidates. BeforeD29, the intervention removes SaltShaker from the offered object types and current parser whitelist. OnD29–35 the model nevertheless emits `Action: FIND SaltShaker` seven times. The parser rejects each without executing that requested FIND; every failed attempt remains counted. The run stops atMax_Repeats. The control continues invalid requests and stops atMax_Failures. Fewer steps here are an earlier failure, not successful task efficiency.

Only dirty28 triggers an exclusion. The other three intervention runs have zero exclusions, so differences in their trajectory/step count cannot establish a benefit from this filter. In particular, Floor9 image starts differ within the approved bound (maxchannel2/255, mean0.116118/255) and subsequent trajectories differ.

The filter behavior worked as specified, but the model did not choose a useful alternative. Removing impossible targets from the offered vocabulary and rejecting them is insufficient to teach task recovery. Premature mug storage and skipped brewing also remain unresolved.

## Initial-state blocker retained

Dirty19 has identical initialPNG/agent pose but10differing full reported object-oriented bounding-box coordinates on Mug_61ceff58. The existing policy permits no physical-coordinate tolerance. The pair stays excluded even though both runs pass; no tolerance widening, task substitution, restart or favorable-result retry was performed. The remaining two exact pairs and bounded Floor9 pair independently reproduce their saved start reports.

## Audit implementation failure and offline repair

The original supervisor ended **failed** at03:47:53 because the exclusion audit referencedD29 rather than actualD28. Its source, status, logs, receipts and failed automatic report remain unchanged at `/data/5pourghe/vlm-household-agents/results/coffee_candidate_availability_20261226T005358+0100`. This is separate from the genuine negative task result.

Cause: the official tester increments `step_count` before executing the action. The added post-action hook incorrectly logged `step_count+1`, giving receipt filenames2..N+1 and exclusion timestamps one too high. The future patch now uses `len(player.plan.steps)` for post-action event numbers and receipt names. Pre-action numbering is unchanged. The decision number is audit metadata; the exclusion policy uses dictionary membership, not that number.

A separate **offline-only** repair at `/data/5pourghe/vlm-household-agents/results/coffee_availability_audit_repair_20261226T041631+0100` proved the frozen source counter order and exact +1 filename sequence in all214intervention receipts. It reconstructed only the erroneous post-action exclusion/blocked timestamps and receipt names; restore timestamps, vocabulary, prompts, model responses, actions, goals and images were preserved. All214availability states were replayed in order against their exact saved executor failures. The exclusion at correctedD28 matches a failed FIND of the same canonical type with the exact no-candidate error. This was not an approximate +/-1 lookup or a skipped audit. The original failed job was not changed to successful.

Twenty-one focused checks pass (16runtime/private-patch/counting checks including execution of the actual injected post-action AST, plus5audit-normalization/negative-evidence checks). The known bad index is still rejected; wrong targets, visibility failures and successful FIND cannot satisfy the repaired audit.

## Verification and process state

Independent saved-data verification recomputed all8task/drink summaries, all4start reports and the unchanged selection rule. All415requests (201current,214availability) match actual inference-server prompt SHA, response and current/previous image identity/order. All counted prompts and action receipts are present; offered target text matches the audited whitelist. All13frozen source hashes and19,354preserved input hashes match. Original evidence remained unchanged throughout repair. Same retained adapter in both arms; zero training or optimizer updates.

Supervisor446604, evaluator446610, server446611 and their experiment workers have exited. GPU inspection showed0%/39MiB and no compute process. The default runtime/model remains current; the unaccepted availability variant stays isolated. No new model experiment, simulator run, training search, commit or push was launched. Server-local15-minute monitoring remains available; terminal jobs are acknowledged after review.

**Remaining blocker:** the model repeats rejected commands instead of returning to unfinished coffee preparation. This failed task prerequisite prevents automatic advancement. Any further action-generation/recovery intervention would be new proposed work, not an already authorized successful next stage.

[Offline analysis](/data/5pourghe/vlm-household-agents/reports/coffee_failure_analysis_2026-12-26.md). Verification artifacts: `/data/5pourghe/vlm-household-agents/results/coffee_availability_audit_repair_20261226T041631+0100/verification.json`, `verified_outcome.json`, `normalization_map.json`, `read_input_sha256.json`, `counter_fix.patch`, `source/` and `validation.json`. The original automatic failure report remains `/data/5pourghe/vlm-household-agents/results/coffee_candidate_availability_20261226T005358+0100/report.md`.

Verified follow-up: 2026-12-26T04:22:47+01:00.
