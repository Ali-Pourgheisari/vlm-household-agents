# Balanced-adapter dirty-mug failure audit — 22 December 2026

The dirty-mug regression is confirmed on the matched FloorPlan28 setup. The dirty-recovery adapter completes the task in 39 decisions with 2 rejections; the balanced adapter fails after 37 decisions with 14 rejections and never consumes coffee. All 76 saved prompt/ordered-image/response tuples match the actual inference event log exactly once.

## First different action

The first nine actions are identical: find/pick up mug, rejected empty drink, find/place in machine, rejected dirty brewing, find/pick up mug, find sink. At decision 10 both receive the same complete prompt and ordered images. The successful adapter chooses `PUT SinkBasin`; the balanced adapter chooses `PUT CoffeeMachine`, which fails because the machine is invisible.

- Prompt SHA256: `0a77c0130339a7dd9c046915d6aa26f7e6af35232d14779e2117e247407cfb28`.
- Previous-image SHA256: `22f5dd03986109f2ae387a00aebc84bd61c7bec359dcf86236ba7c0b48faf68c`.
- Current-image SHA256: `5a475956fc2ad212cc1c41f536d26b1d59f110e2a8590a4a88b3674c6391b67f`.

The full inputs match at every decision through this first divergence. The screenshot visibly shows a dirty held mug over the sink. Saved `Step.observations` explicitly includes “Mug is dirty”; the actual live prompt does not include that observation line. It does contain the earlier dirty-brewing error and successful sink navigation. This is not a completely unobservable state or a saved-input mismatch.

## How the failure develops

| Decision | Balanced behavior | Evidence |
| --- | --- | --- |
| 10 | PUT CoffeeMachine | Rejected: target not visible after FIND SinkBasin. |
| 12 | PICKUP DishSponge | Rejected by the existing guard because Mug is still held. |
| 14–19 | Place mug in sink, get sponge, turn faucet on, CLEAN Mug | All succeed. The agent can recover from the initial placement error. |
| 20–23 | Faucet off, sponge onto counter, retrieve mug | All succeed; the current image shows a clean empty mug. |
| 24–27 | FIND/OPEN Fridge, PUT Fridge, CLOSE Fridge | All succeed before any successful coffee drinking. This does not meet the mug put-away goal. |
| 28–37 | SaltShaker finding/pickup failures | Ten consecutive failures end at `Max_Failures`. |

The recorded plan's state goals all pass, including mug cleanliness/emptiness and appliance/door states. Its `Drink Coffee` flag is false and Mug put-away outcome is failure. The coffee audit independently confirms no actual coffee consumption. The audit contains no separate final-state snapshots for these model episodes; final-goal claims here come from the saved plan outcomes, not an invented physical snapshot.

The successful adapter instead washes the initial dirty mug, brews and drinks coffee at decision 25, washes again at 32, then stores it in a cabinet at 39. The distinction between initial preparation and post-drink cleanup is essential.

## Concrete missing feedback and a bounded intervention

The live verified-state block currently reports held object type, hand availability, a mirror-spraying flag and the last failure. It does not expose the visible/held mug's current cleanliness, liquid presence/type, or an explicit coffee-consumption progress summary. After initial washing, the model must reconstruct the remaining coffee phase from the entire history and images. The balanced run stores the mug at precisely this branch.

A small additional verified state/progress note is a plausible next controlled experiment: current **visible or held** mug cleanliness/liquid, confirmed coffee consumption, and whether required post-drink washing has been verified. Use current simulator observations and observed successful actions, preserve unknowns, and keep hidden object locations excluded. State summaries should not substitute or execute actions. A rule or phase interpretation must clearly distinguish initial washing from completed post-drink washing; merely having a clean empty mug does not mean the task is ready for storage.

This audit does not establish an internal cause, guarantee that a prompt note will be followed, or show that more training cannot help. In particular, decision 10 already has useful visual and history evidence. The proposed change needs fresh official-runner evaluation against the identical adapter and task definitions; no such run occurred in this audit.

## Post-drink wash recognition must allow automatic washing

In existing successes, the mug is physically dirty immediately after drinking. The dirty-recovery original16 trace reports a dirty mug immediately before successful CLEAN32 and no dirty observation at the next decision; balanced original17 does the same around CLEAN17. Later faucet-off empty-event metadata records the mug as clean. These traces support successful washing, but do not save a dedicated before/after physical snapshot for CLEAN itself.

The frozen runtime explicitly allows automatic faucet washing: `agent_clean` at line 6207 returns success if the object is already clean; the CLEAN precondition at line 3861 also permits it. Consequently a new progress tracker must **not require a dirty-to-clean transition specifically during CLEAN**. It could otherwise reject an environment-supported successful cleanup. Require the correct post-drink order and mug identity, a successful washing action with verified clean after-state and appropriate washing preconditions, while accepting an already-clean before-state caused by water. This is a proposed tracker rule, not an implemented runtime change.

## Artifacts and scope

- [Structured audit and exact paths](../results/coffee_dirty_balanced_analysis_20261222/analysis.json).
- [Saved comparison](../results/coffee_balanced_recovery_20261221T133805+0100/evaluation/comparison.json).
- [Actual inference events](../results/coffee_balanced_recovery_20261221T133805+0100/evaluation/inference_events.jsonl).
- [Frozen evaluated runtime](../results/coffee_balanced_recovery_20261221T133805+0100/evaluation/original_17_balanced_adapter/benchmark/AsgardBench/scenario.py).

Only this new report and structured analysis were written. All hashed input plans, audits, inference events and runtime source remained unchanged. No model/simulator execution, dataset editing, training, runtime change, commit or publication occurred.
