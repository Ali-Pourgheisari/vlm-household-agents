# Coffee recovery collection after the cabinet selection fix

**completed** · finished · 2026-12-28T18:44:00+01:00

The [original attempt](coffee_compound_recovery_2026-12-28.md) stopped after eight cabinet opens. FloorPlan12 uses the original live and replay recordings, reverified without rerunning the simulator. Only FloorPlan13 runs with the corrected scripted teacher. It checks the cabinet that actually opened before placing the clean mug.

Four scripted cases use two original TRAIN starts in FloorPlan12 and FloorPlan13. The first recovery in each kitchen must find the sink after four errors and wash the dirty mug. The second must find the machine immediately after a fifth error, an out-of-view placement with a clean mug. Both must brew and drink coffee, clean up and satisfy all original goals.

The official AsgardBench runner counts all actions against the original budget. Each successful recording requires a separate simulator replay with matching actions, failures, prompts and physical evidence under functional_tape_v3. Receptacle ID order and derived box differences up to one micrometre are allowed. Image hashes are checked within each run and cross-run differences are reported separately.

Only successful teacher continuations can be exported. Scripted actions are context only. No Qwen calls, weight updates, evaluation inputs or outcome retries.

| Case | Status | Mistakes | Wash step | Find machine | Drink step | Teacher labels |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| compound_04_preparation | accepted | 4 | 18 | 23 | 27 | 30 |
| compound_04_brewing | accepted | 5 | 19 | 25 | 29 | 19 |
| compound_07_preparation | accepted | 4 | 40 | 45 | 49 | 31 |
| compound_07_brewing | accepted | 5 | 35 | 41 | 45 | 20 |

Source, inputs and runtime integrity passed.

All four recoveries passed. 100 teacher labels are available for review. Training remains off.

Full evidence and per-case verification files are in `/data/5pourghe/vlm-household-agents/results/coffee_compound_recovery_cabinet_repair_20261228T175831+0100`.

## Terminal verification

The collection finished at 18:44 Berlin time. Both FloorPlan12 recording pairs matched their original verification receipts and samples. In FloorPlan13 preparation the fixed teacher opened a cabinet at 61, stored the mug at 62 and switched off the machine at 64. FloorPlan13 brewing also completed on its first attempt. All four recoveries included actual coffee consumption, cleanup and every final goal.

A fresh audit of the saved live and replay traces confirmed 100 distinct teacher decisions, 61 from preparation cases and 39 from brewing cases. Every combined sample and provenance row matched its episode. All 113 exported file hashes passed. Scripted errors were excluded from supervision.

Cross-run image hashes differed at 6, 6, 6 and 60 decisions respectively in table order. For FloorPlan13 brewing, the mean absolute difference across the 60 current frames was 0.136 per RGB channel on a 0–255 scale. This is a descriptive check. The original functional replay criteria were unchanged and all four pairs passed. Original images, prompts, actions and physical evidence remain available.

The job used two training kitchens. No Qwen training or evaluation was run, so model improvement remains untested. See `followup_verification_2026-12-28.json` and `followup_rgb_compound_07_brewing_2026-12-28.json` in the job directory.
