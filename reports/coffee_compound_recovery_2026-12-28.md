# Coffee recovery after several mistakes

**failed** · live · 2026-12-28T16:38:25+01:00

Four scripted cases use two original TRAIN starts in FloorPlan12 and FloorPlan13. The first recovery in each kitchen must find the sink after four errors and wash the dirty mug. The second must find the machine immediately after a fifth error, an out-of-view placement with a clean mug. Both must brew and drink coffee, clean up and satisfy all original goals.

The official AsgardBench runner counts all actions against the original budget. Each successful recording requires a separate simulator replay with matching actions, failures, prompts and physical evidence under functional_tape_v3. Receptacle ID order and derived box differences up to one micrometre are allowed. Image hashes are checked within each run and cross-run differences are reported separately.

Only successful teacher continuations can be exported. Scripted actions are context only. No Qwen calls, weight updates, evaluation inputs or outcome retries.

| Case | Status | Mistakes | Wash step | Find machine | Drink step | Teacher labels |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| compound_04_preparation | accepted | 4 | 18 | 23 | 27 | 30 |
| compound_04_brewing | accepted | 5 | 19 | 25 | 29 | 19 |
| compound_07_preparation | rejected | — | — | — | — | — |

**Stopped**

ValueError: Teacher takeover did not verify actual coffee and all original final goals

Source, inputs and runtime integrity passed.

Full evidence and per-case verification files are in `/data/5pourghe/vlm-household-agents/results/coffee_compound_recovery_20261228T160601+0100`.

## Verified outcome of the first attempt

Both FloorPlan12 cases passed full replay. The 30 preparation and 19 brewing examples were individually checked against the recorded teacher responses, prompts and ordered images. Six decisions per case differed in rendered images across runs, allowed by the fixed functional replay contract.

FloorPlan13 preparation did reach the sink, wash the mug, brew, drink at step 49 and wash again at step 56. The supervisor's generic rejection message covers any incomplete goal. The mug stayed in hand and the machine remained on. At steps 61–68 the scripted teacher successfully opened eight distinct cabinets until the official repeat limit stopped the task. At step 62 the newly opened cabinet was visible, but the teacher checked a different, closed cabinet first. The runner resolves type-only OPEN actions to a particular instance independently of metadata order.

No failed-case targets were accepted. FloorPlan13 brewing never launched. No combined dataset or model update was produced. The original job and logs are preserved. See `followup_verification_2026-12-28.json` in the job directory.
