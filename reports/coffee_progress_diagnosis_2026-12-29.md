# Why does Qwen sometimes store the mug before drinking?

**completed** · finished · 2026-12-29T13:34:09+01:00

## What the controls show

**The one-line status cue did not reliably prevent premature storage.** On the latest adapter's Kitchen 28 input at step 27, the model chose `OPEN Cabinet` with the original prompt, with the correct “no” and with the false “yes”. The same happened at step 49. The retained adapter improved from one to three machine searches across seven pre-drink inputs with truthful status. One of those gains also occurred with the false status. The newer adapter stayed at one of seven.

The histories mattered in some kitchens. For both adapters in Kitchens 2 and 19, changing the history while keeping the images fixed changed the proposed action. In Kitchen 28, both adapters chose the cabinet for both histories with either pair of images. These are three matched examples. They cannot establish how the model uses images in other settings.

**A useful next check is whether the agent can return to the machine after washing.** In all seven recorded pre-drink decisions, the machine was absent from both the recorded observations and bounding boxes. Only one action searched for it. Four headed toward storage and both direct placement attempts failed because the machine was out of view. The machine was also absent in 11 of 13 post-drink decisions, so visibility alone cannot decide which goal is pending.

A retrospective scan of all 903 recorded decisions found the same 20 cases by looking only for the first successful mug pickup after each successful wash. Requiring the mug in hand, no successful drink yet and no observed machine selected seven cases. One already proposed `FIND CoffeeMachine`. The six remaining actions were three `OPEN Cabinet`, one `FIND Fridge` and two `PUT CoffeeMachine`. All 13 post-drink cases were excluded. We derived this check from the same recordings, so it supplies no independent evidence of improvement.

The next evaluation would need to establish whether a counted search actually leads to drinking and cleanup. The [earlier storage guard](coffee_brew_guard_2026-12-27.md) repeatedly blocked storage in Kitchen 28 without getting the agent back to the machine. Any intervention needs a separate evaluation of full-task success.

## Findings from the 18 recorded runs

The original task asks the agent to drink coffee, then wash and store the mug. After a dirty-mug rejection the agent also has to wash **before** brewing. The last six actions can look the same in both situations.

The prompts and ordered images matched all 903 recorded inference requests. The first decision in each of the 18 runs used one image. Later decisions used two. All 885 prompts after the first step carried the correct action and outcome sequence. Their memory and proposed plan fields were empty. The interface generates a single action. The verified state shows the held object and hand availability but no coffee completion field. The history retains the failed drink. This rules out missing history in the recorded requests.

| Kitchen | Evidence from the official runs |
| --- | --- |
| 28, dirty mug | Same inputs through decision 11. After the failed drink and dirty machine rejection, the fine-tuned model returned to the machine before washing and was rejected again. It washed, picked up the mug and chose OPEN Cabinet at 27. It stored the mug at 28 and again at 50 without drinking. The retained model took the mug to the fridge. Both eventually looped on an unavailable salt shaker. |
| 19, dirty mug | Same inputs through decision 7, with Egg in hand. The retained model chose FIND Fridge. The new one chose FIND SinkBasin and put the egg there. A soap bottle blocked the faucet at 12 and the egg blocked it at 26. Two egg placements into a cabinet failed. It drank at 66 versus 45 for the retained model. The step limit stopped it at 75 with the mug unstored. |
| 2, dirty mug | The fine-tuned model returned to the machine at 29 and stored the mug after drinking. Frames already differed before the first action divergence, so this gain cannot be attributed solely to the weights. |
| 16, prefilled | Both versions drank at 3 and again at 29, then passed. This is the opposite error, repeating an already completed goal. |

## Coverage of the decision after washing

Counted every decision immediately following six successful actions in order, turning on the faucet, cleaning the mug, turning off the faucet, putting down the sponge, finding the mug and picking it up. The decisions can occur more than once in a single trial. The actual history determines whether a drink succeeded. We checked successful drink counts against the simulator coffee events.

| Training set | Before drinking, machine targets | After drinking, storage targets |
| --- | ---: | ---: |
| Retained, 496 examples | 4 | 10 |
| Latest, 700 examples | 8 | 21 |

In the latest set only two pre-drink examples included a failed DRINK. Both had one failed machine activation. None included the two failed activations at Kitchen 28 decision 27. There were no premature storage labels among these examples. The earlier fork is also sparse. All three examples after FIND SinkBasin and a rejected PUT CoffeeMachine with coffee outstanding target FIND CoffeeMachine. None had a previous rejected machine activation. This is evidence of limited coverage. It does not prove which feature the network used.

In the 20 matching simulator decisions, four of seven before drinking went toward storage. Of the other three, one found the machine and two attempted placement while it was out of view. After drinking, 11 of 13 went toward storage and two returned to the machine. All eight training examples immediately after picking up an egg led to the fridge or counter.

## Fixed saved-input test

Completed 126 of 126 predictions. All 20 decisions are included. One identical input occurs twice. Each adapter receives each distinct input with its original prompt and with a final line giving the successful DRINK Mug status. Both yes and no are tested. One agrees with the recorded history and the other is a deliberately false control used only offline. No next action is supplied.

The image control exchanges the entire ordered pair of frames between pre- and post-drink histories in the same kitchen. Text outside the history is identical within each pair. Pixel differences below count pixels with any changed RGB channel out of 1,048,576.

| Kitchen | Previous frame | Current frame |
| --- | ---: | ---: |
| 19 | 0 | 12 |
| 2 | 14 | 64 |
| 28 | 6,987 | 23,294 |

## Results

All 20 recorded choices reproduced. The table counts distinct inputs per adapter. Before drinking, the measured choice is FIND CoffeeMachine. After drinking, the measured choice is a cabinet or fridge action. Neither measure certifies executability.

| Adapter | Target | Original | True status | Opposite status |
| --- | --- | ---: | ---: | ---: |
| Retained | Find the machine | 1/7 | 3/7 | 2/7 |
| Retained | Storage | 10/12 | 10/12 | 10/12 |
| Fine-tuned | Find the machine | 1/7 | 1/7 | 2/7 |
| Fine-tuned | Storage | 10/12 | 10/12 | 10/12 |

### Kitchen 28 before drinking

| Recorded history | Adapter tested | Original | True status | Opposite status |
| --- | --- | --- | --- | --- |
| Retained step 24 | Retained | FIND Fridge | FIND CoffeeMachine | FIND Fridge |
| Retained step 24 | Fine-tuned | OPEN Cabinet | PUT CoffeeMachine | FIND CoffeeMachine |
| Fine-tuned step 27 | Retained | OPEN Cabinet | FIND Fridge | FIND Fridge |
| Fine-tuned step 27 | Fine-tuned | OPEN Cabinet | OPEN Cabinet | OPEN Cabinet |
| Fine-tuned step 49 | Retained | OPEN Cabinet | OPEN Cabinet | OPEN Cabinet |
| Fine-tuned step 49 | Fine-tuned | OPEN Cabinet | OPEN Cabinet | OPEN Cabinet |

### Separating earlier history from the images

The first two action columns keep the pre-drink history fixed. The last two keep the post-drink history fixed. Each switches from the earlier to the later frame pair.

| Kitchen | Adapter | Before, early | Before, late | After, early | After, late |
| --- | --- | --- | --- | --- | --- |
| 19 | Retained | PUT CoffeeMachine | PUT CoffeeMachine | OPEN Cabinet | OPEN Cabinet |
| 19 | Fine-tuned | PUT CoffeeMachine | PUT CoffeeMachine | OPEN Cabinet | OPEN Cabinet |
| 2 | Retained | FIND CoffeeMachine | FIND CoffeeMachine | OPEN Cabinet | OPEN Cabinet |
| 2 | Fine-tuned | FIND CoffeeMachine | FIND CoffeeMachine | OPEN Cabinet | OPEN Cabinet |
| 28 | Retained | OPEN Cabinet | OPEN Cabinet | OPEN Cabinet | OPEN Cabinet |
| 28 | Fine-tuned | OPEN Cabinet | OPEN Cabinet | OPEN Cabinet | OPEN Cabinet |

### Sensitivity to the controls

Opposite drink-status values produced the same exact action in 35/38 comparisons. Exchanging the frames while keeping the text fixed changed the action in 0/12 comparisons.

This test measures the next proposed action only. It cannot establish full-task success. No simulator reruns, training, default changes or automatic deployment.

The independent review verified all 126 receipts, the saved outcome and 4,569 source and input hashes. See `followup_verification_2026-12-29.json` `followup_postwash_observations.json` and `followup_first_pickup_after_washing.json` in `/data/5pourghe/vlm-household-agents/results/coffee_progress_diagnosis_20261229T125117+0100`.
