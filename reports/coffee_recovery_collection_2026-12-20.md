# Coffee recovery collection — December 20, 2026

Status: **completed**, updated 2026-12-20T14:08:45+01:00. Accepted 6/6; rejected 0.

Six fixed recovery variants of two previously verified training starts in FloorPlan7 and FloorPlan12. Three cases per start: an empty-mug drink rejection, a dirty-mug brewing rejection, and both errors. These are training demonstrations, not six independent new benchmark tasks. Existing validation/development scenes are excluded.

Teacher continuations run through copied official AsgardBench replay/player code, followed by independent replay with navigation repair disabled. Acceptance requires each declared rejection to occur for the expected reason, no unexpected rejected actions, actual coffee consumption, all original cleanup/storage goals, legal action labels, images and the original native teacher action budget.

Declared mistakes and setup actions are retained as live history but excluded as supervised targets. Only successful actions after the first observed error are exported, with exact frozen-v2 prompts and previous/current screenshots. Teacher audit state and future outcomes are not appended to model inputs. No model inference or training is run.

| Variant | Scene | Case | Result | Recovery targets |
| --- | --- | --- | --- | --- |
| recovery_01 | FloorPlan7 | empty_drink | accepted | 47 |
| recovery_02 | FloorPlan7 | dirty_brew | accepted | 49 |
| recovery_03 | FloorPlan7 | combined | accepted | 49 |
| recovery_04 | FloorPlan12 | empty_drink | accepted | 34 |
| recovery_05 | FloorPlan12 | dirty_brew | accepted | 37 |
| recovery_06 | FloorPlan12 | combined | accepted | 37 |

Artifacts: `/data/5pourghe/vlm-household-agents/results/coffee_recovery_20261220T134500+0100`; `status.json`, immutable `collection_plan.json`, `episodes/*/verification.json`, raw audits and `dataset/train.json` with provenance.

A completed collection verifies teacher recovery/data recording only. Whether these examples improve the trained agent remains untested. Original weights, frozen baseline, original 450-example training set and prior results are unchanged. No outcome-selected retries, scene replacements or extra training are performed.
