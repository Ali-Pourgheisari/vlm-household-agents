# Dirty-mug failure analysis — December 20, 2026

The trained agent can execute washing and storage, but in this episode it fails
to resume the pending coffee preparation/consumption after its initial errors.
It first tries to drink from an empty mug, eventually cleans it, then stores it
before brewing coffee. It spends the rest of the episode revisiting washing and
storage. This is an observed task-sequencing/recovery failure; the exact internal
model cause is not established.

## Evidence and timeline

Existing trained-adapter evaluation: `coffee_16`, FloorPlan28, dirty starting mug.
All decision numbers below are one-based; filenames/history use zero-based indices.

| Decision | Recorded behavior | Implication |
| --- | --- | --- |
| 1–2 | FIND Mug, PICKUP Mug succeed | Navigation and pickup initially work. |
| 3 | DRINK Mug rejected: mug not filled with liquid | First invalid action; no coffee consumed. |
| 4–5 | PUT CoffeeMachine succeeds; machine ON rejected because mug is dirty | Mug requires cleaning before brewing. |
| 6–18 | Attempts cleaning too early, then recovers through visibility errors to put mug in sink and hold sponge | Several precondition failures, followed by real recovery. |
| 19–21 | Faucet ON, CLEAN Mug, Faucet OFF all succeed | Initial cleaning succeeds. |
| 22–25 | Puts sponge down, finds and picks up clean mug | A usable state from which coffee preparation could resume. |
| 26–27 | PUT Cabinet, CLOSE Cabinet succeed | Mug stored while drinking remains unfulfilled. This is the key phase-selection error. |
| 28–79 | Repeated retrieval, washing and storage; successful CLEAN again at 44 and 64 | No later coffee-machine ON attempt and no second DRINK attempt. |
| End | Max_Steps; clean empty stored mug, original appliance/door goals satisfied, Drink Coffee false | The remaining unsatisfied original goal is coffee consumption. |

Totals: **79 decisions, 64 successful actions, 15 rejected actions**. Twelve
rejections concern visibility; the others are empty-mug drinking, dirty-mug
brewing and cleaning with the faucet off. There are no recorded invalid-response
actions. Successful low-level actions alone therefore overstate task progress.
After the first storage decision, 53 more decisions fail to return to brewing.

The first mistake does not make success impossible: the agent genuinely reaches
a clean, empty, held mug at decision25. The untested appropriate continuation
would resume coffee preparation, navigating to the machine as needed, and only
perform final washing/storage after actual drinking. This is a proposed recovery,
not an executed or accepted training trajectory.

## What the model actually received

All **79** saved prompt hashes, current-image/pre-action-image pairs and
previous-image pairs were checked against the actual inference API events; the
recorded responses match the returned responses. No mismatched input/action
record was found.

The original task remains in the live prompt. At decision26, the action history
still explicitly says the DRINK failed because the mug was empty; it contains no
successful DRINK. That failed-DRINK evidence also remains present at decision79.
The model-written memory and proposed-plan fields are empty by the fixed
one-action response convention. The verified-state block supplies inventory and
hand availability plus an irrelevant mirror flag; it supplies no explicit
coffee-consumed/stage flag. The needed history was present, but not summarized
as a dedicated verified stage. This does not prove that adding a stage flag
would fix the policy.

Saved simulator observations at decision3 mark the held mug dirty. These are
audit records, not an extra text observation secretly added to the image-mode
prompt. The actual input screenshot was visually inspected: the held mug is
dirty and has no visible liquid. The decision26 screenshot shows a clean empty
held mug, with the sink/cabinet in view. No new model call was made to interpret
or change either decision.

## Training coverage

The 450 training decisions cover13 episodes: **five dirty-mug, four empty-mug and
four prefilled-coffee** demonstrations. Every dirty-mug demonstration contains
the correct initial CLEAN -> coffee preparation -> DRINK continuation. Thus the
problem is not a complete absence of dirty-mug instructions in the dataset.

However, **0/450 training decisions have a failed action in their live episode
history**. The static few-shot prompt examples do contain generic failures; that
is different from supervised recovery targets for states the trained model
actually visits after making mistakes. The trained rollout has 15 rejected
actions and enters histories absent from those clean demonstrations.

A plausible explanation is that the policy follows a local wash->store pattern
without preserving the distinction between initial cleaning and post-drink
cleanup, especially after errors. That explanation is a hypothesis supported by
behavior and the coverage gap, not a proven causal account of the network.

## Recommended next experiment — not executed

Keep adapter v1, its dataset and these completed evaluation results as the
reference. Collect a small, separately versioned set of verified **recovery
continuations** in training kitchens: empty-mug DRINK rejection, dirty-mug
machine rejection, and resuming brewing after the initial wash. Include
contrasting post-drink cleanup examples so clean-mug appearance alone is not
treated as evidence that drinking happened. Keep the existing inference
interface fixed initially to isolate the data change.

Execute each corrected continuation through the normal agent action path and
independently verify complete goals before exporting targets. Changing an action
requires recording fresh downstream images/history; do not relabel this failed
79-step trace as a successful demonstration. The current FloorPlan28 cases have
already been inspected as development evidence. Use separately fixed evaluation
setups excluded from training when judging the next adapter.

An explicit verified coffee-progress input is a separate possible wrapper
experiment; if tried, compare it independently rather than mixing it with the
training-data intervention. This review establishes neither that new training
will fix the failure nor that the action executor needs to be changed.

## Artifacts and scope

Structured analysis and all79 input integrity records:
`/data/5pourghe/vlm-household-agents/results/coffee_dirty_mug_analysis_20261220T130107+0100/analysis.json`.

Source trained-agent plan: `/data/5pourghe/vlm-household-agents/results/coffee_qlora_20261218T161457+0100/evaluation/coffee_16_hf_nf4_coffee_adapter/Test/coffee_development_test/hf_nf4_coffee_adapter--T0_Fd_H60_C0_P2_I1_R1_S1_E0_M8192--rep1/Plans/_coffee__Mug(d)_FloorPlan28_V1/plan.json`.

Prior controlled comparison:
`/data/5pourghe/vlm-household-agents/results/coffee_qlora_20261218T161457+0100/evaluation/comparison.json`.

No simulator episode, inference, training, weight change or benchmark rerun was
performed. Only this report, structured analysis and progress log were written.
