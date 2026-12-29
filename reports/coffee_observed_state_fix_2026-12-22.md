# Coffee observed-state fix — December 22, 2026

Status: **completed**, phase **finished**, updated 2026-12-22T21:38:34+01:00.

The balanced model cleans a dirty mug but may store it before coffee is brewed/drunk. Raw traces contain a dirty-mug observation omitted from the actual model prompt. The existing live text also lacks explicit successful-coffee/after-drink-clean facts. Images and complete history still provide information, so this is a concrete omission and a testable hypothesis, not a proven sole cause.

Controlled intervention: the same saved balanced adapter in both arms. frozen_v2 uses the immutable reference interface; observed_state adds current visible/held object properties, stale last-observed facts clearly marked, and episode-local confirmed coffee-consumption/post-drink-clean facts. It reads no hidden locations or teacher goals, executes/selects no action, and changes no budgets or final success conditions. Visible/held simulator semantic properties extend the observation interface; this is an agent-context diagnostic, not new model training or a vision-only benchmark.

Primary test: three original FloorPlan28 conditions, same initial PNG/pose, alternating arm order, exact official runner, actual-coffee audit and original full cleanup/storage goals. If observed_state passes all3, automatically test the three predeclared additional setups19/26/3. Additional mismatched starts are recorded/excluded under the declared policy; primary starts remain strict. No outcome-selected retries or replacement tasks.

Model weights, processor/resize, greedy action-only decoding and source baseline are fixed. No optimizer update or new teacher demonstration is run.

## Primary comparison

| Task | Observed state | Frozen v2 | Matched starts |
| --- | --- | --- | --- |
| original_16 | False | False | True |
| original_17 | False | True | True |
| original_18 | True | True | True |

Outcome: `{'primary_totals': {'observed_state': 1, 'frozen_v2': 2}, 'primary_starts_matched': True, 'primary_fix_verified': False, 'new_optimizer_updates': 0, 'additional_skipped': 'Primary3/3 gate did not pass; no further model runs', 'meets_fixed_development_rule': False, 'interpretation': 'No verified overall fix under the fixed rule; preserve diagnostic traces'}`.

Artifacts: `/data/5pourghe/vlm-household-agents/results/coffee_observed_state_fix_20261222T201559+0100`; immutable primary/expanded plans, module/patch/source hashes, per-job runtime diffs, full prompt/state/action traces, comparison and outcome JSON. This fixed development experiment does not establish broad or unseen-task reliability.
