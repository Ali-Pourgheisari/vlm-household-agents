# Coffee failure analysis — 2026-12-26

Completed offline analysis at 2026-12-26T00:48:33+01:00. Retained runtime remains the reference:3/4 full successes versus0/4 for the rejected bundled intervention. No simulator, model inference, training or optimizer action was used for this analysis.

## Findings and scope

All442 actual requests were cross-checked against the saved decision files:216 current-runtime and226 intervention decisions. Prompt SHA, model response, current image SHA, and previous image ordering/identity match the inference-server receipts. Earlier errors remain in detailed action history after a successful FIND; only the separate last-action-failure line changes. Repeating the inventory guard or merely retaining that last-error line would duplicate information already supplied.

Twelve key screenshots were visually inspected across all four kitchens. Thirteen exact image/prompt evidence cases are included in the review bundle (the additional case is the preceding first SaltShaker failure). Images and prompts were copied unchanged. Decisions below are numbered from1; original plan arrays/filenames use0.

| Task | First intervention failure | More consequential later decision | Evidence |
| --- | --- | --- | --- |
| Dirty28 | D1: PICKUP an invisible Mug; later recovers | D23 retrieves the clean empty mug immediately after PUT CoffeeMachine, without brewing; D24 attempts DRINK empty mug. Later loops on pickups while Mug already held. | Correct empty/clean/machine-off and inventory facts were present. |
| Dirty19 | D1: PICKUP invisible Mug; later recovers | D19 FIND DishSponge succeeds, D20 instead tries invisible Mug. Later D40 tries PUT CoffeeMachine while holding DishSponge. | Target switching and incorrect held-object/destination pairing. |
| Empty9 | D2: PUT CoffeeMachine outside visibility; later recovers and drinks | D26 fails TOGGLE_ON Faucet; D27 FIND Faucet succeeds with DishSponge held; D28 abandons that recovery and requests PICKUP Mug. D30–37 repeatedly pick up invisible Mug. | Explicit failures, accurate holding state and current images agree. |
| Prefilled16 | D7: PICKUP invisible Mug after successful FIND DishSponge | First divergence is D6: FIND DishSponge instead of the control's FIND WineBottle (basin blocker). D11 FIND SinkBasin succeeds, D12 chooses PUT CoffeeMachine. Later incompatible sponge placement/occupied-hand pickups. | First five actions and D6 current image/pose are identical between arms. |

A first failed action is not automatically the cause of the final failure: both versions can recover from ordinary initial mistakes. The report distinguishes first failure, first divergence, and later task detours. Alternative next actions inferred from rules are **not independently replay-verified teacher labels**.

Intervention failures:43 visibility errors,15 occupied-hand pickups,3 incompatible placements,1 dirty-mug brewing attempt,1 empty-mug drink=63. Control failures total25, including10 missing-candidate requests on dirty28. This is a fixed exposed development comparison, not a population reliability estimate. One Floor9 starting image pair was only bounded-matched, as disclosed in the previous final report.

## Retained-runtime failure: vocabulary is mistaken for current availability

Dirty28's control washes the mug, retrieves it atD23, then places it in Fridge atD26 rather than returning to brewing. D28 FIND SaltShaker fails with `No candidate objects for action find with specifier Types: SaltShaker`. Nevertheless SaltShaker remains in the next prompt's AVAILABLE OBJECTS. D28–37 comprise9failed FINDs and1failed PICKUP on that type; the9requests after the first no-candidate result never acquire new evidence. Seven adjacent repeated-failure transitions retain exactly the same image, pose and inventory.

The source of the mismatch is verified: frozen `AsgardBench/Model/model_tester.py:691` obtains object types from `ItemCache.get_scene_types(test_plan.scene)`, and builds the string once atline701 before the action loop. SaltShaker is an accepted cached vocabulary type but the original dirty28 episode's initialization metadata contains zero SaltShaker instances. Dirty19/empty9/prefilled16 each contain one. A vocabulary entry is therefore not a guarantee of an instantiated candidate. This is different from an unrecognized object name/parser alias error.

`scenario.py:2993` obtains actual specifier candidates; the no-candidate error is raised atline3070. Goal-conflict-only failures have a distinct earlier error. Future sliced/cracked object types may legitimately be in cached vocabulary before creation, so globally pruning the cache against full hidden scene metadata is not the proposed fix.

## One narrowly scoped correction selected for testing

Use the **retained runtime**, with unchanged weights and ordinary compact inventory feedback. After its executor explicitly reports no candidates for a plain FIND of a canonical cached type, remove that known-unavailable type from the offered target choices and corresponding current parser whitelist. Preserve the cached master vocabulary. Restore the type only when subsequent visible or held-object evidence proves a candidate exists. Do not clear the exclusion just because an unrelated action succeeds.

Only learn from that exact no-candidate FIND result. Visibility failures, occupied-hand rejection, a dirty mug, incompatible PUT, and goal-conflict errors must not imply that a type is absent. Multiple-instance and newly created-object behavior require negative/restore tests. No unseen object locations or full hidden inventory should be fed into decisions. Ordinary navigation, candidate fallback, failed-action counting, limits and official final goals remain unchanged; no implicit retry or scripted replacement action.

This targets the retained version's demonstrated missing-candidate loop. It does not claim to solve premature storage/brewing omissions, visibility management or the rejected intervention's other failures. Filtering is a testable hypothesis; it does not guarantee the model will select a useful next action.

User authorized carrying out the proposed analysis/correction/comparison independently. Preparing this single opt-in correction and a separately documented four-task evaluation, preserving original references/seeds, same retained weights, approved start policy and fixed improvement/retention gates. No default adoption or further training search is authorized by this result. The failed bundled intervention remains archived and disabled.

Artifacts: `/data/5pourghe/vlm-household-agents/results/coffee_failure_analysis_20261226T004626+0100/analysis.json` (all442decisions), `input_sha256.json`, and `analysis.py`. [Compact image/prompt review ZIP](/data/5pourghe/vlm-household-agents/results/coffee_failure_analysis_20261226T004626+0100/coffee_failure_review.zip) is12.1MiB; open `coffee_failure_review/index.html` after extraction. [Local review](/data/5pourghe/vlm-household-agents/results/coffee_failure_analysis_20261226T004626+0100/review/index.html).

## Implementation and verification handoff — 2026-12-26T00:55:27+01:00

The selected correction is now implemented as an isolated runtime module and a two-file private benchmark patch. Fifteen focused checks pass. The actual external worker environment successfully imports the patched official tester and verifies that the excluded SaltShaker is rejected by the original parser, without aliasing it to a different object. No default runner or model weights were changed.

The single fixed same-weight four-task comparison is running detached at `/data/5pourghe/vlm-household-agents/results/coffee_candidate_availability_20261226T005358+0100` with verified server-local follow-up. [Live comparison report](/data/5pourghe/vlm-household-agents/reports/coffee_candidate_availability_2026-12-26.md). Full task outcomes are pending; passing functional checks does not demonstrate task improvement.
