# Qwen coffee recovery fine-tuning

**completed** · finished · 2026-12-29T11:14:46+01:00

The retained Qwen3-VL-8B adapter is the starting checkpoint and comparison baseline. The 600-example dataset supplies 450 original actions, 90 natural corrections and 60 scripted corrections. The four independently replayed recoveries add 100 teacher actions across two training kitchens. Scripted failures appear only in the input history.

The loader checks all 700 training, 96 validation and 90 development examples with the original images and 8,192-token limit. The isolated smoke test uses eight updates. Full training restarts from the retained weights for one pass, 175 optimizer updates at learning rate 0.00001 with seed 20261223. Only the language adapter is trainable.

| Stage | Progress |
| --- | --- |
| merge | passed |
| loader | passed |
| smoke | passed · 8 updates |
| pilot | passed · 175 updates |
| evaluation | passed |

Both adapters run the same nine official tasks. Full success requires actual coffee consumption and all goals. Selection requires all starts matched, all three primary tasks passed, at least one gain and no lost success. The comparison makes no global default change.

Validation loss changed from 0.092118 to 0.075857.

| Matched tasks | Retained successes | Candidate successes | Selection rule met |
| ---: | ---: | ---: | --- |
| 9 | 5 | 5 | False |

Gains ['heldout_dirty_2']. Regressions ['extra_dirty_19'].

Artifacts are in `/data/5pourghe/vlm-household-agents/results/coffee_compound_training_20261228T224812+0100`.

## Final review on December 29

Both adapters completed 5 of 9 tasks. The candidate consumed coffee in 8 of 9, compared with 7 of 9 for the retained adapter. It gained Kitchen 2 but lost Kitchen 19, where it drank coffee and left the mug unstored. Both passed the final prefilled Kitchen 16 task. Both missed coffee on the main dirty-mug task in Kitchen 28. The candidate washed and stored the mug before brewing, then repeatedly searched for an unavailable salt shaker.

All nine starts matched, seven exactly and two within the approved tolerance. The audit confirmed all 18 rollouts and 903 model requests, plus training and file integrity. The retained adapter remains selected. See `followup_verification_2026-12-29.json` in the job directory.
