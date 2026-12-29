# Clean-empty coffee recovery collection — December 21, 2026

Status: **completed**, updated 2026-12-21T14:07:06+01:00. Accepted 4/4; rejected 0.

Four fixed clean-empty recovery variants in the four existing training kitchens. Each observes a deliberately rejected empty DRINK, then must brew/drink and finish cleanup/storage under the original task budget, with independent repair-disabled replay. No held-out scene is used for recording.

Teacher continuations run through copied official AsgardBench replay/player code, followed by independent replay with navigation repair disabled. Acceptance requires each declared rejection to occur for the expected reason, no unexpected rejected actions, actual coffee consumption, all original cleanup/storage goals, legal action labels, images and the original native teacher action budget.

Declared mistakes and setup actions are retained as live history but excluded as supervised targets. Only successful actions after the first observed error are exported, with exact frozen-v2 prompts and previous/current screenshots. Teacher audit state and future outcomes are not appended to model inputs. No model inference or training is run.

| Variant | Scene | Case | Result | Recovery targets |
| --- | --- | --- | --- | --- |
| clean_empty_01 | FloorPlan7 | empty_drink | accepted | 26 |
| clean_empty_02 | FloorPlan12 | empty_drink | accepted | 30 |
| clean_empty_03 | FloorPlan13 | empty_drink | accepted | 41 |
| clean_empty_04 | FloorPlan14 | empty_drink | accepted | 37 |

Artifacts: `/data/5pourghe/vlm-household-agents/results/coffee_balanced_recovery_20261221T133805+0100/collection`; `status.json`, immutable `collection_plan.json`, `episodes/*/verification.json`, raw audits and `dataset/train.json` with provenance.

A completed collection verifies teacher recovery/data recording only. Whether these examples improve the trained agent remains untested. Original weights, frozen baseline, original 450-example training set and prior results are unchanged. No outcome-selected retries, scene replacements or extra training are performed.
