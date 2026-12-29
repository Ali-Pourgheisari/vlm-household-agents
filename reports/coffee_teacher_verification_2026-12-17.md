# Coffee teacher verification — December 17, 2026

The scripted teacher completes the tested coffee task in generated mode, but its
exported action sequence fails under the frozen v2 agent's official execution
rules. **It is not yet a verified source of complete student-executable training
trajectories.** No accepted SFT examples or trained weights were produced.

## What was tested

- Official `PlanGenerator.plan_make_coffee`, dirty-mug condition, FloorPlan7.
- Parent Python random seed `20261217`; generated task randomization seed `1362`.
  This is a new development setup, not the original benchmark task's exact setup.
- Fresh writable copies of the locked parser-feedback v2 benchmark source and
  starting caches, with archived source hashes checked against the pinned
  manifest. The model weights were not loaded or changed.
- Expanded teacher steps checked against the actual prompt's allowed actions and
  the real action/object parser, then replayed through official
  `AsgardBench.Model.model_tester`, with its existing Player, preconditions,
  stopping rules and original-goal evaluator. No custom agent action loop.
- Metadata observer hooks capture initial/final state, liquid-emptying events and
  every replay action's before/after state. They choose no actions. Coffee
  consumption requires a successful non-admin DRINK of a held Mug whose contents
  change from coffee to empty, independently of the benchmark Drink Coffee flag.

This is one development task and one official replay, not an evaluation of
teacher reliability across scenes or a model benchmark.

## Results

| Check | Result |
| --- | --- |
| Scripted teacher full original goals | PASS |
| Teacher flat sequence | 39 actions, with all 39 screenshots present |
| Teacher independently verified coffee consumption | PASS |
| Teacher final mug | Clean, empty, stored in Cabinet |
| Teacher final original appliance/door goals | All satisfied |
| Expanded action/object labels accepted by real parser | 39/39 |
| Official replay full original goals | FAIL |
| Official replay action outcomes | 26 successful, 13 rejected |
| Official replay coffee consumed | No |
| Official replay final mug | Dirty, empty, stored in Cabinet |
| Official replay stop reason | Max_Steps after the 39 supplied actions were exhausted |
| Archived source and external AsgardBench package | Hashes unchanged |
| Accepted training trajectories / SFT examples | None |

### First attempt and packaging correction

The first generated-mode run completed all goals and saved a 39-step plan, then
raised a TypeError in `Scenario.complete()` while copying the demonstration to
`new_plans`: `constants.DATASET_DIR` is a `pathlib.Path`, but is used as the left
operand of string containment. That first failure is retained at
`results/coffee_teacher_20261217T164134+0100/`.

The second run used a recorded runtime cast of `constants.DATASET_DIR` to `str`
in the isolated generation harness. This affects output packaging, not action
semantics. It completed generation and the official replay process. The latter
exited normally while reporting task failure; a zero process exit code is not
accepted as a successful demonstration. The verifier exits nonzero when the
acceptance checks fail. No original benchmark or frozen baseline source was
patched.

### Why replay fails

The first 13 replay actions succeed. After PICKUP DishSponge, the replay agent is
still at the sponge's location. Both Mug and Faucet are invisible. The next
recorded action, action 14 TOGGLE_ON Faucet, is rejected; action 15 CLEAN Mug is
also rejected. The skipped cleaning then contributes to later failures. These
are legal labels with invalid preconditions in the actual replay state.

The generated teacher changes viewpoint between sponge pickup and faucet-on:
its recorded pre-action position changes from approximately
`(-0.400, 0.901, 0.819)` to `(-0.229, 0.901, -0.689)`. Replay remains at the first
position. The sink-wash helper calls `try_bring_into_view`, which can invoke
navigation directly without adding a separate FIND action to the flat plan.
Additional facing/approach behavior can also differ between generated helpers
and model actions. Consequently, a list of the generated leaf actions does not
fully specify the behavior that made the teacher succeed.

Saved screenshots were visually checked: the teacher's DRINK input shows a held
mug containing coffee; its last CLOSE input shows the empty mug in the cabinet.
The replay's first failed faucet input shows the held sponge at the opposite
counter, with no faucet or mug in view.

## Recording process once the teacher bridge is corrected

1. **Make the teacher express all required navigation as legal, counted agent
   actions.** For example, emit a suitable FIND before interacting with a target
   that is no longer visible. Do not copy privileged teacher poses into the
   student action vocabulary. Reexecute the corrected sequence from the start;
   later screenshots from the failed replay cannot be reused after changing an
   earlier action. Replay acceptance remains unproven until this is tested.
2. **Record through the same Player execution path as the student.** Before each
   action, save the exact current and previous color PNGs, full rendered prompt,
   task, allowed object vocabulary, action/error history and the baseline's
   permitted verified state. Save the teacher's chosen next action separately.
   After execution, record success/failure, error text and resulting state.
   Privileged simulator state used for audits stays separate from student inputs.
3. **Accept a complete demonstration only after independent verification.** Check
   actual coffee consumption, post-drink cleaning, empty mug storage and all
   original appliance/door goals. Check every action target, prompt hash and
   pre-action image pairing. Failed attempts may later supply corrected recovery
   examples; their rejected choices are not automatically correct targets.
4. **Build one supervised record per decision.** Input is the exact allowed
   observation/context; target is the verified teacher response in the agreed
   runtime format. Replay already captures prompts/images, but bypasses model
   response generation and uses empty model-written memory/suggested-plan fields.
   A full-steps/memory-compatible response convention and feedback into later
   prompts must be specified before claiming a finished SFT exporter. A single
   `Action: ...` label alone is an action annotation, not proof of that complete
   response contract.
5. **Expand only after the pilot passes.** Separate collection/evaluation setups
   before collecting a larger corpus, then vary mug conditions, clutter, starting
   poses and scenes. Existing 108 evaluated tasks remain development evidence;
   assigning them to a new split does not make them unseen.

The raw recording mechanism was exercised here: the official replay produced 39
executed-action records, 39 correctly paired current screenshots, 38 correctly
paired previous screenshots, and matching full prompt hashes. It also saved a
40th prompt when checking for another source action; that prompt has no executed
action and must not become a training example. These are valid diagnostic
records of a failed trajectory, not accepted successful demonstrations.

## Reproduce the verification

From the project directory:

```bash
python3 scripts/verify_coffee_teacher.py --path-compat
```

This creates a fresh result directory and runs generation followed by official
replay, without model inference or training. The default condition, scene and
parent seed reproduce this pilot. Optional flags are `--scene`, `--condition`,
`--seed` and `--output-dir`; each output directory must be new. Omitting
`--path-compat` reproduces the uncorrected packaging failure. A successful export
alone is not sufficient: inspect `verification.json` and its
`summary.ready_for_recording` value. The current tested value is **false**.

## Evidence and validation

- Final run: `results/coffee_teacher_20261217T164552+0100/verification.json`.
- Exact worker source: `verifier_source.py` in that run.
- Teacher: `generate/audit.json`, `generate/console.log`,
  `generate/dataset/coffee__Mug(d)_FloorPlan7_V1 [39]/`.
- Replay: `replay/audit.json`, `replay/console.log`, and official config/results,
  screenshots, full prompts and verified-state snapshots under `replay/Test/`.
- Prompt/image audit: `recording_evidence_validation.json` in that run. All 39
  executed-action prompt hashes and current-image pairs, plus all 38 previous
  image pairs, passed. Failed-directory renaming was resolved by basename inside
  the recorded episode directory; original references were not rewritten.
- Two focused evidence tests passed: actual coffee versus water/empty/admin
  operations, and incomplete cleanup/storage versus a Drink Coffee flag.
- Syntax check and `git diff --check` passed. No training, model calls, dataset
  publication, commit or push.
