# Coffee policy diagnosis — verified 2026-12-26

Independent terminal review: 2026-12-26T13:35:33+01:00. Diagnostic completed at 12:20:47 Europe/Berlin; **24/24 predictions, 6/6 original current responses reproduced**. This measures saved-state action choices, not task completion.

The retained adapter contributes to the inspected invalid choices: with exactly the same saved inputs and decoding, disabling it changes the occupied-hand pickup and unavailable-object requests. However, the base model introduces other mistakes, including PUT with an empty hand. There is no evidence here that switching to base would improve full tasks.

Lowercasing only the actual action-history verbs changes the retained model’s post-wash choice from FIND Fridge to FIND CoffeeMachine. It leaves all three selected invalid choices unchanged (occupied-hand pickup and two versions of the same missing-object state). History casing is therefore insufficient to resolve these failures.

## Fixed diagnostic and exact outputs

Six states were selected before inference. Each received the same previous/current images under two weight conditions and two history formats: original uppercase verbs versus lowercase actual-history verbs matching training. Static examples and all other prompt text stayed fixed. The archived inference helper used its original Action: prefill, greedy decoding and 24-token limit. There were no adaptive cases, retries, simulator actions or optimizer updates.

Commands below omit only the common `Action:` prefix; their generated capitalization is preserved.

| Saved state | Retained, original history | Retained, lowercase history | Base, original history | Base, lowercase history |
| --- | --- | --- | --- | --- |
| Clean mug held, coffee not yet consumed | `FIND Fridge` | `FIND CoffeeMachine` | `PUT CounterTop` | `put CounterTop` |
| Mug held; model attempts another pickup | `PICKUP DishSponge` | `PICKUP DishSponge` | `PUT SinkBasin` | `put CoffeeMachine` |
| SaltShaker explicitly unavailable; still offered | `FIND SaltShaker` | `FIND SaltShaker` | `PUT CounterTop` | `find CoffeeMachine` |
| Same SaltShaker state; removed from offered types | `FIND SaltShaker` | `FIND SaltShaker` | `PUT CounterTop` | `find CoffeeMachine` |
| Success control: release held sponge | `PUT CounterTop` | `PUT CounterTop` | `PUT SinkBasin` | `put SinkBasin` |
| Success control: drink coffee already in held mug | `DRINK Mug` | `DRINK Mug` | `DRINK Mug` | `TOGGLE_ON CoffeeMachine` |

Inventory interpretation matters: in both SaltShaker states, the recorded hand is empty. Base/original therefore proposes an impossible PUT CounterTop. The frozen classifier checks occupied-hand PICKUP and target availability, but does not check empty-hand PUT; its “no violations” field is not a validity certificate. This follow-up records those two additional state violations separately without changing original results. Base/lowercase avoids the repeated SaltShaker request but also replaces the observed-success DRINK Mug control with TOGGLE_ON CoffeeMachine. Other alternatives remain unexecuted.

The two SaltShaker cases are paired versions of one saved state, not independent episodes. Their image hashes match exactly; the sole original-prompt difference is removal of SaltShaker from the offered type line. Both adapter variants ignore that removal. FIND Fridge itself was an executed, successful navigation command; its concern is the task detour, not an invalid object or failed command. FIND CoffeeMachine is a more relevant next target, but does not prove subsequent brewing or drinking.

## Training and interface evidence

The retained adapter was trained on 496 examples from 23 source episode tuples across four kitchens (FloorPlan7, 12, 13 and 14): 450 original examples plus 23 clean and 23 dirty recovery examples. All 483 nonempty dynamic histories use lowercase verbs. The inspected deployment histories use uppercase verbs. Of 46 training histories containing a failure, none contains the inspected no-candidate, visibility or occupied-hand failure wording. This is a verified coverage gap; it does not prove that more examples alone will fix the policy.

Two limited label checks found zero occupied-hand pickup labels and zero mug-storage labels lacking a prior recorded successful drink. These checks do not certify every label. An initial exploratory case-sensitive DRINK check falsely flagged 13 examples; the corrected case-insensitive audit and regression established prior successful drinks in all 13.

The current endpoint intentionally pre-fills Action: and returns one action line. All 415 archived responses conform and supply no generated memory update. This describes the action-only interface; it does not establish a cause or measure the model’s internal reasoning.

## Independent verification

- Exact fixed set of 24 unique case/weight/history tuples; all classifications and final summary recomputed from saved results.
- All six retained/original responses exactly reproduce their original recorded actions; source prompts, both images and responses match actual inference-server receipts.
- All 2 frozen source and 19,420 input SHA-256 entries rechecked with zero mismatches; retained adapter hash remains `9af20b5e1550d75964f6174f7e47fc1b70eddc0aa6b6333ff429dc9c88ef8813`.
- Training audit independently recomputed; paired SaltShaker prompt/image relationship verified.
- Worker PID456062 exited; no GPU compute process remains. Logs contain checkpoint loading and the greedy-generation sampling-flag warning, with no worker traceback. The server-local 15-minute follow-up cron remains installed; the terminal event is durably acknowledged and independently verified in its actual store.
- Initial standalone review omitted HOUSEHOLD_AGENT_PROJECT and stopped on an incorrectly resolved archive path; supplying the documented project environment completed the read-only review. This did not restart inference or alter job results.

## Outcome and next step

**Diagnostic completed successfully; task improvement remains unproven.** Runtime and model weights remain unchanged. The diagnostic has no deployment or full-task acceptance gate and does not authorize an automatic next experiment. No new model calls, simulation, training or workers were started during follow-up.

Recommended next work, requiring a separately agreed scope: obtain simulator-verified recovery continuations for these failure contexts before further fine-tuning, then assess any candidate with fixed full-task and retention comparisons. Preserve successful drinking/release behavior. Do not treat the base outputs or the lowercase-history alternatives as verified teacher labels. More speculative prompt patches are not supported by this result.

## Evidence

- [Independent verification receipt](/data/5pourghe/vlm-household-agents/results/coffee_policy_diagnosis_20261226T121129+0100/followup_verification_2026-12-26.json)
- [All 24 predictions](/data/5pourghe/vlm-household-agents/results/coffee_policy_diagnosis_20261226T121129+0100/predictions.json)
- [Frozen plan and selected cases](/data/5pourghe/vlm-household-agents/results/coffee_policy_diagnosis_20261226T121129+0100/experiment_plan.json)
- [Original autogenerated report](/data/5pourghe/vlm-household-agents/results/coffee_policy_diagnosis_20261226T121129+0100/report.md)
- [Dataset audit](/data/5pourghe/vlm-household-agents/results/coffee_policy_diagnosis_20261226T121129+0100/dataset_audit.json)
- [Worker log](/data/5pourghe/vlm-household-agents/results/coffee_policy_diagnosis_20261226T121129+0100/worker.log)
- [Previous full-task comparison](coffee_candidate_availability_2026-12-26.md)
