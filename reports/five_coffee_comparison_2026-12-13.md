# Five-task comparison: preserved old and new versions

Status: complete. All five task pairs (10 episodes) finished and were validated.

## Versions and scope

Old is the preserved parser-feedback v2 from
`results/parser_feedback_20261212T194050_973870Z/frozen_benchmark`.
It includes verified current state, occupied-hand pickup guard, exact parser
feedback, and the original model-written memory/full suggested plans.

New is the preserved memory v4 from
`results/episode_memory_20261213T132715_545757Z/frozen_benchmark`.
It adds strict-instance controller visibility recovery, observed object/location
and viewpoint memory, coffee-specific verified task progress, and a stricter
ordered-evidence completion gate. This is a whole-version comparison, not an
ablation isolating the two memory features or a comparison with an unchanged
official benchmark. No feature or prompt changes are made for these episodes.

The ordered progress profile currently supports coffee tasks only. We therefore
selected five different coffee tasks in five scenes, covering dirty mugs,
initially empty mugs, and mugs with existing coffee. Mixed household families
would require new task profiles and would change the feature being evaluated.
These are diagnostic tasks from the already evaluated full benchmark, not an
unseen holdout or proof of general household-task reliability.

## Fixed selection and controls

Selection was fixed and saved before inference. Exclude the previously reviewed
FloorPlan7 coffee task; choose two dirty-mug cases, two prefilled cases and one
empty case, with distinct scenes. Within strata, use ascending
SHA-256(`old-new-five-coffee-v1:` + task_name), reserving the dirty-case scenes
before selecting prefilled cases; finally sort selected task names. No tasks
are replaced based on outcomes.

| Pair | Initial condition | Scene | Reference actions | Run order |
| --- | --- | --- | --- | --- |
| 1 | Dirty mug | FloorPlan12 | 38 | Old, new |
| 2 | Dirty mug | FloorPlan14 | 43 | New, old |
| 3 | Empty mug | FloorPlan13 | 51 | Old, new |
| 4 | Existing coffee | FloorPlan28 | 35 | New, old |
| 5 | Existing coffee | FloorPlan3 | 31 | Old, new |

Each episode gets identical original task bytes, seed/initial pose, model
configuration and starting cache bytes across arms, with a fresh process and
isolated copy. Snapshot hashes and external hashes are checked. The five
runtime-file differences between the preserved versions are recorded; no other
source differences are introduced. Jobs run sequentially on the single GPU,
alternating the first arm to reduce systematic order effects. No automatic
episode retry or result-based tuning is allowed.

Configuration stays Qwen3-VL 8B / Ollama 0.40.15, temperature 0, 16K context,
8192 maximum completion tokens, detailed feedback, full_steps, model-written
memory enabled, previous color image, and original official action limits.
Live context/model identity and configuration are recorded per episode.

## Scoring and evidence

Primary metric is full-task pass reported by each preserved runner. We also
record satisfaction of the original final-goal conditions separately: the new
version's ordered-evidence gate is stricter, so that distinction must remain
visible. Secondary metrics are counted actions, invalid responses, adjacent
identical failed-action pairs, controller/model attribution, benchmark Drink
Coffee flag, mug clean, mug stored, appliance/faucet state, and memory viewpoint
reuse. The benchmark Drink Coffee flag is recorded separately from an independent
audit of successful DRINK actions. The audit uses simulator observations in the
old version and pre-action held-instance liquid metadata in the new version,
never the model's claims. This matters because the original action flag alone
does not distinguish coffee from other liquids.

All saved prompt hashes, input screenshot bytes and model/controller attribution
are checked. Frozen/episode source hashes, task/configuration and allowed cache
changes are verified. Initial input-image and pose equality are recorded for
each completed pair. Some initial renders have small pixel-level differences despite identical
poses and observations; the final image audit below reports every pair. These
are disclosed rather than rerunning pairs or claiming exact screenshot equality. Only
completed pairs enter aggregate comparisons; a pending
arm is never treated as a failure. Infrastructure/validation errors stop the
schedule and are reported separately from benchmark failures.

New tooling: `scripts/compare_five_coffee.py` prepares/runs archived variants,
preserves per-job evidence and updates comparison JSON/Markdown. Three initial
tests cover stable stratified selection, original-goal versus variant-pass
scoring, and exclusion of incomplete pairs from aggregate totals. All 29 offline
tests passed before launch. A fourth regression test was added after the full
memory validator incorrectly assumed every navigation event belonged to a FIND
action. The original official PUT candidate loop can also invoke internal FIND;
the validator now distinguishes those events from model and controller FINDs.
All 30 offline tests then passed. The first validation failure and successful
correction are preserved. No benchmark runtime source or episode was changed.

## Results

All 10 scheduled episodes completed. Finalized 2026-12-13T17:50:16+01:00. No episode retry, task replacement, feature tuning, training, commit or push.

| Task / initial condition | Old result (actions; stop reason) | New result (actions; stop reason) | Actual coffee drunk old/new | Mug clean old/new | Mug stored old/new |
| --- | --- | --- | --- | --- | --- |
| FloorPlan12: dirty mug | FAIL (37; Max_Repeats) | FAIL (27; Max_Repeats) | yes / no | no / no | no / no |
| FloorPlan14: dirty mug | FAIL (84; Max_Failures) | FAIL (87; Max_Steps) | yes / no | no / no | yes / no |
| FloorPlan13: empty mug | FAIL (77; Max_Steps) | FAIL (37; Max_Repeats) | no / yes | yes / no | no / no |
| FloorPlan28: existing coffee | FAIL (39; Max_Repeats) | FAIL (32; Max_Failures) | yes / yes | no / no | no / no |
| FloorPlan3: existing coffee | FAIL (63; Max_Steps) | FAIL (63; Max_Steps) | yes / yes | yes / no | no / no |

Mug clean/stored are final simulator goal states. A clean mug can simply mean the agent never drank; storage can contain a dirty mug. These are not substitutes for full completion. `Max_Repeats`, `Max_Failures` and `Max_Steps` are the preserved runner stop reasons. Controller recovery actions count toward the action total.

| Metric over five tasks | Old | New |
| --- | --- | --- |
| Full-task passes | 0 | 0 |
| Original final-goal conditions all met | 0 | 0 |
| Counted actions | 300 | 246 |
| Invalid responses | 30 | 21 |
| Adjacent identical failed-action pairs | 49 | 24 |
| Independently verified coffee consumed | 4 | 3 |

Neither version completed a full task; there is no demonstrated overall success improvement.

A smaller action count can mean earlier failure. Fewer adjacent failed pairs can coexist with long successful FIND loops that make no task progress. Neither metric establishes better task execution. The original-goal score is reported separately so the new ordered gate cannot silently make this an unfair pass/fail comparison.

### Failure evidence and interpretation

- FloorPlan12: old brewed/drank then repeatedly failed sink visibility; new never drank and ended in repeated responses without an Action line.
- FloorPlan14: old cleaned before drinking, then stored the dirty mug and left the coffee machine on. New never drank, looped on object/tool retrieval and ended with the faucet on. Remembered viewpoints did not ensure task progress.
- FloorPlan13: new prepared and drank actual coffee where old did not. New then returned an apple to the sink, changed targets and repeated FIND Pencil until termination; neither washed/stored the mug after drinking.
- FloorPlan28: both drank, then failed washing/storage. Old ended on repeated invisible sink placement; new recovered sink visibility but hit placement/capacity errors and occupied-hand Pan pickup rejections. New action27 memory records Pot, Apple and Potato in the sink and Pan on StoveBurner, yet the fixed prompt shortlist omits these objects. The model claims Pan is in the sink. This is a concrete information-selection gap; causation of the complete episode failure is not isolated.
- FloorPlan3: old successfully drank and cleaned, then falsely claimed storage/completion, emitted Action: None and claimed an environment reset that did not occur; the mug remained unstored. New drank and placed the mug in the sink, but repeatedly retrieved/placed the sponge and failed tool visibility or occupied-hand checks while trying to clear the SoapBottle. It eventually removed SaltShaker and SoapBottle, but spent the remaining budget on FIND loops. It never successfully turned on the faucet or executed CLEAN Mug. Its verified progress correctly remained incomplete; it did not solve the pending requirement.

FloorPlan3 old, final eight actions: 56: put CounterTop (success); 57: invalid_response (failure); 58: find CoffeeMachine (success); 59: find Mug (success); 60: find DishSponge (success); 61: pickup DishSponge (success); 62: find Mug (success); 63: clean Mug (failure).

FloorPlan3 new, final eight actions: 56: find DishSponge (success); 57: invalid_response (failure); 58: find SinkBasin (success); 59: find DishSponge (success); 60: invalid_response (failure); 61: find SinkBasin (success); 62: find DishSponge (success); 63: find DishSponge (success).
Final verified stages: {"Prepare coffee": true, "Drink coffee": true, "Wash mug after drinking": false, "Store clean mug": false}.

The original capacity wording is generated after a placement-pose error when filtered container contents are nonempty. It does not prove which particular item physically blocks placement. CounterTop containment noise is explicitly excluded by the original helper.

### Validation and limitations

All ten episodes passed their prompt/image/attribution/source/config checks, and all five new episodes passed the stronger memory chronology, navigation and ordered coffee-evidence checks. The validator-only PUT/internal-FIND correction and its first failure are documented above. Thirty offline tests passed after that correction. Actual consumption is independently audited; any flag/evidence discrepancy remains visible in drink_audit.json.

| Scene | Initial pose and observations match | Initial PNG bytes match | Maximum channel intensity difference (RGB /255) | Changed pixels |
| --- | --- | --- | --- | --- |
| FloorPlan12 | yes | yes | [0, 0, 0] | 0 |
| FloorPlan14 | yes | yes | [0, 0, 0] | 0 |
| FloorPlan13 | yes | no | [2, 2, 1] | 417061 |
| FloorPlan28 | yes | no | [1, 1, 1] | 21 |
| FloorPlan3 | yes | yes | [0, 0, 0] | 0 |

Five tasks, one episode per version and only the coffee family provide a diagnostic comparison. They cannot establish statistical reliability, isolate which added feature causes a change, or demonstrate general household performance. Identical seeds/settings do not guarantee bit-identical rendering or model output. No conclusions are based on replacing unfavorable tasks.

### Proposed next steps (not implemented)

1. Keep the preserved old version as a reference. Do not treat memory navigation reuse as a task-success improvement.
2. Replace the static memory shortlist with observed objects relevant to the current failure and destination contents. Preserve the difference between confirmed state and model guesses; filter known containment noise.
3. Make recovery respect the held object and the next unmet requirement. Repeating a failed action or a successful FIND without a state change should trigger a bounded replan, with every attempt still counted.
4. Test shorter, bounded responses that reliably emit one valid Action line, while retaining concise reasoning. Audit premature Action: None and repeated observation output separately from execution errors.
5. Evaluate one change at a time against the same frozen reference before combining changes or expanding to other task families.

### Artifacts

- Human-readable live/final comparison: `results/five_coffee_comparison_20261213T140601_901848Z/comparison.md`.
- CSV: `results/five_coffee_comparison_20261213T140601_901848Z/comparison.csv`; structured results: `comparison.json`.
- Independent consumption audit: `drink_audit.json`; initial input audit: `initial_image_audit.json`; obstacle evidence: `pair04_obstacle_memory_diagnostic.json`.
- Frozen variants, manifests, official screenshots, exact prompts/responses and validation: `jobs/pair_NN_old` and `jobs/pair_NN_new` under the same result root.
- Finalizer status/log: `finalization.json` and `finalizer.log`. No chat notification was scheduled because this session has automation lookup/editing tools but no creation tool.
