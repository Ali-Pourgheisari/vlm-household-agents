# Verified-state feedback intervention

This optional arm patches an isolated copy of the frozen official AsgardBench
runner. Normal `scripts/run_benchmark.py` usage remains unchanged. It does not
use the parked custom runner. Results must be labeled as a modified official
runner with privileged state feedback, rather than an unchanged benchmark.

The runtime adds a short block before each model request:

```text
SECTION: VERIFIED CURRENT STATE
Holding: SprayBottle
Hand available: no
Mirror sprayed (benchmark task flag, not per-instance): no
```

Inventory is read from the current AI2-THOR event; names are resolved using its
object metadata. The spray status comes from AsgardBench's `Spray Mirror` action
goal flag, not the model's description or a visual wetness estimate. Unavailable
state is `unknown`. The last actual failure is included on the next decision.
This deliberately adds state information to image input and should be reported
as an intervention, including its limitations for real-world deployment.

An early occupied-hand `PICKUP` guard runs before object resolution, camera
adjustments, or simulator dispatch. Rejections are saved as failed official
steps, consume the existing budgets, and return a specific reason. They do not
replace the action, reset inventory, choose a placement, or provide free retries.
Other action checks, parser, object resolution, executor, setup, goals, and
stopping rules remain in the official runner. The original runner already has
an occupied-hand check later in its execution path; the early guard prevents
its incidental camera movement on this invalid action.

The arm retains detailed feedback, full_steps, memory, model identity, context,
task data and seeds/poses, and each task's original frozen starting caches.
It saves a patch, source hashes and a manifest. Every model decision saves the
exact rendered prompt, input image references, state snapshot and prompt hash
under the episode's `state_feedback/` directory. Model responses and actions
remain in the usual official plan artifacts.

Prepare a new isolated mirror-task arm without inference:

```bash
python3 scripts/run_state_feedback.py
```

Run that prepared bundle once (replace the path with the printed bundle):

```bash
python3 scripts/run_state_feedback.py --run-bundle results/state_feedback_TIMESTAMP
```

Alternatively `--run` prepares and immediately runs a fresh arm. `--tasks 1 4 9`
selects original development-subset IDs; task 1 is the default focused pilot.
No automatic episode reruns are performed. Completed outcomes and guard counts
are compared with the saved simple and detailed runs in `comparison.json`.
A single pilot cannot establish improvement or distinguish the effect of the
state block, early guard, and highlighted last failure.

Offline verification uses fake model responses and a fake environment through
the actual patched official Player and decision loop:

```bash
uv run --project ../AsgardBench --no-sync python -B -m unittest discover -s tests -v
```

See [the investigation report](../reports/state_feedback_2026-12-10.md) and
[progress.md](../progress.md) for verified results and limitations.

## Optional parser-error feedback variant

`--parser-feedback` adds only error-feedback preservation to the verified-state
arm. After the unchanged official parser rejects a response, the runner updates
the existing failed-step error with that precise reason, attempted action/target,
and general guidance to use exact available names and the required action line.
The next regular decision receives this error in history and the state block.
The action remains invalid, and its normal failure/decision accounting remains.
No object names are substituted and no additional recovery inference is issued.
The default arm remains v1, reproduced byte-for-byte in an offline regression.

Prepare the feedback-only coffee comparison without inference:

```bash
python3 scripts/run_state_feedback.py --tasks 3 --parser-feedback
```

Run the printed bundle with `--run-bundle`, or add `--run` when preparing.
The new manifest identifies `verified-state-v1-parser-feedback-v2`; it verifies
that only the copied `Model/model_tester.py` and added `Model/parser_feedback.py`
differ from the preserved v1 source. Static prompt templates, original parser,
state fields, guards, settings, caches and stopping rules remain unchanged.
Comparison output includes the previous v1 coffee result. See the
[parser-feedback report](../reports/parser_feedback_2026-12-12.md).
