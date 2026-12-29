# Task 3: automatic cleaning and terminal visibility loop

Investigation of the saved parser-feedback episode
`results/parser_feedback_20261212T194050_973870Z`, original development task 03,
`coffee__Mug(d)_FloorPlan7_V1`. No new episode or implementation change.

## Cleaning

- Decision 39's before-action observations report a dirty Mug in SinkBasin,
  Faucet off, and DishSponge held. TOGGLE_ON Faucet succeeds.
- Decision 40's before-action observations report the same Mug visible in the
  sink, Faucet on, and Mug filled with water, but no dirty-Mug observation.
  The observer emits that observation when `isDirty` is true
  (`scenario.py:2490`). This supports the mug becoming clean during the faucet
  action, before CLEAN. The screenshots also show the dirty mug before water
  and the mug under running water afterward.
- The model does issue CLEAN Mug at 40 and receives success. However,
  `agent_clean` (`scenario.py:6207`) returns true immediately for an already-clean
  object, otherwise dispatching CleanObject. The code explicitly documents
  automatic cleaning of mugs under water. Thus CLEAN success does not establish
  that a CleanObject command was dispatched or caused the clean transition.
- CLEAN's manual preconditions (`scenario.py:3861`) require visibility, faucet
  on, target in SinkBasin, and a held sponge for this target. Those checks
  govern CLEAN; they do not prevent the simulator's water from cleaning first.
  The action is symbolic: no sponge contact or scrubbing animation is required.
- Raw per-action simulator metadata/command traces were not separately saved;
  transition timing is inferred from recorded observations plus the matching
  source, rather than a newly executed counterfactual without a sponge.

## Final loop

- FIND SinkBasin at 38 succeeds; the before-action view at 39 includes the sink.
  Later coffee actions change the agent pose. By 62, observations list
  CounterTop, the held Mug and CoffeeMachine, without SinkBasin.
- After successful DRINK at 62, decisions 63–70 all select PUT SinkBasin and
  receive exactly `Cannot PUT in SinkBasin_2dc16967 as it is not visible.`
  The error is present in every following state snapshot/prompt. This is not
  the parser-reason propagation problem fixed in the preceding experiment.
- All eight before-action poses are identical: position approximately
  (-0.60816, 0.90100, -0.89143), yaw 220.90994 degrees, horizon 60 degrees.
  All eight original current-image SHA-256 values are identical:
  `83e4c673e15d297f371727d38804aaedd3e8e169a8f3da9986c9c1c4bacbceee`.
  Visual inspection shows only the sink edge on the far left; the faucet and
  sponge are outside the view. Their claimed visibility in response 64 is
  unsupported by the image.
- Response 64 claims that the sink is now visible following a state mismatch,
  despite the unchanged image and pose, then repeats PUT. Later responses also
  continue PUT without FIND or navigation. The episode ends at Max_Repeats.
- `is_visible` (`scenario.py:2786`) uses current simulator visibility, also
  accepting a container with visible contents or the held target. It does not
  use historical sightings. A sink seen earlier can therefore be invisible
  from the later pose. A partial rim in RGB does not establish that this
  predicate passes.
- `_do_manual_action` (`scenario.py:3368`) tries crouch/vertical camera
  adjustment before checking PUT, restoring it if still invisible. The PUT
  visibility guard (`scenario.py:3589`) rejects before placement; it does not
  invoke the FIND route. FIND has its own facing/navigation path. This explains
  the absence of lasting progress from repeating PUT.

The verified failure is missing recovery after a visibility rejection,
accompanied by incorrect visual claims. Proposed next work is to test explicit
visibility feedback and a bounded recovery policy that makes the model choose
FIND/reorientation before another placement attempt, preserving action/error
accounting. Such a policy has not been implemented or evaluated. Whether FIND
alone would recover from this exact terminal pose remains untested.

## Verification and limits

Reviewed saved actions, logs, responses, observations, poses, prompts, state
snapshots, image mappings, and original-input JPEG previews. External, frozen,
and episode-local scenario.py hashes match exactly
(`052b7ec780bced6af1331e6ce28a2cb1c6394245cd0732d084072afd8c65cbc9`).
The run remains failed: coffee drunk, machine on, mug dirty and unstored.
No benchmark rules, source, cached state, archived evidence, or model settings
were changed. No live recovery/counterfactual test, inference, commit or
publication occurred.
