# Coffee SFT data pilot — December 18, 2026

Status: **completed**. Updated 2026-12-18T14:41:48+01:00.

Fixed plan: 18 new episodes across six kitchens and three mug conditions; one previously verified training demonstration is also exported. Accepted new: 18; rejected new: 0.

Scene partitions fixed before collection: train FloorPlan7/12/13/14; validation FloorPlan19; development test FloorPlan28. These scenes were previously explored; this is not an unseen-environment benchmark.

Targets contain only `Action: ACTION ObjectType`. Exact saved frozen-v2 prompts and previous/current images are retained. Replay prompts contain empty model-written memory/plan fields; this dataset does not supervise reasoning or memory generation. No hidden teacher state or future outcome is appended to inputs. The teacher may use privileged state to choose labels; acceptance requires adapter-disabled replay, actual coffee drinking, all cleanup/storage goals, zero failed actions and the original budget.

Qwen image/conversations JSON format: [official reference](https://github.com/QwenLM/Qwen3-VL/blob/main/qwen-vl-finetune/README.md). Set the future trainer data_path to the dataset directory. No trainer/model/tokenizer integration or training has been executed.

Artifacts: `/data/5pourghe/vlm-household-agents/results/coffee_sft_pilot_20261218T114758+0100`. Live `status.json`, immutable `collection_plan.json`, `episodes/*/verification.json`, logs, and `dataset/{train,validation,development_test}.json` plus per-step provenance and content-addressed PNGs.

| Episode | Split | Scene | Mug condition | Result | Decisions |
| --- | --- | --- | --- | --- | --- |
| coffee_01 | train | FloorPlan7 | Mug(d) | accepted | 49 |
| coffee_02 | train | FloorPlan7 | empty | accepted | 28 |
| coffee_03 | train | FloorPlan7 | has_coffee | accepted | 16 |
| coffee_04 | train | FloorPlan12 | Mug(d) | accepted | 36 |
| coffee_05 | train | FloorPlan12 | empty | accepted | 32 |
| coffee_06 | train | FloorPlan12 | has_coffee | accepted | 29 |
| coffee_07 | train | FloorPlan13 | Mug(d) | accepted | 54 |
| coffee_08 | train | FloorPlan13 | empty | accepted | 42 |
| coffee_09 | train | FloorPlan13 | has_coffee | accepted | 37 |
| coffee_10 | train | FloorPlan14 | Mug(d) | accepted | 24 |
| coffee_11 | train | FloorPlan14 | empty | accepted | 39 |
| coffee_12 | train | FloorPlan14 | has_coffee | accepted | 25 |
| coffee_13 | validation | FloorPlan19 | Mug(d) | accepted | 35 |
| coffee_14 | validation | FloorPlan19 | empty | accepted | 32 |
| coffee_15 | validation | FloorPlan19 | has_coffee | accepted | 29 |
| coffee_16 | development_test | FloorPlan28 | Mug(d) | accepted | 39 |
| coffee_17 | development_test | FloorPlan28 | empty | accepted | 30 |
| coffee_18 | development_test | FloorPlan28 | has_coffee | accepted | 21 |

No model weights, original baseline files or previous results are modified. No retries or scene replacements are selected based on outcomes. Failures remain excluded from the supervised dataset and are preserved for diagnosis. One seed per scene/condition in this pilot; broader tasks, repeated seeds and recovery demonstrations remain future work.
