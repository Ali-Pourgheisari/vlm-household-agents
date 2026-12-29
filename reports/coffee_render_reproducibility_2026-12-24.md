# Coffee startup rendering investigation — 2026-12-24

The scene repair still has verified native and independent replay full-task success. The existing proof remains **failed** solely on exact initial PNG equality. Training has not started; no model weights or dataset labels changed.

Completed 9 model-free diagnostics / 20 fresh simulator starts. These are startup investigations, not student task evaluations or training demonstrations. Every diagnostic retained original inputs, source snapshots, full metadata, PNGs and results. All worker/source/input/benchmark integrity checks pass.

| Diagnostic | Fresh starts | All starting PNGs identical | Maximum channel delta | Largest mean channel delta | Exact reported state after declared clock/content-order normalization |
| --- | ---: | --- | ---: | ---: | --- |
| `coffee_render_confirmation_20261224T151342+0100` | 2 | False | 2 | 0.122135 | True |
| `coffee_render_diagnostic_20261224T150807+0100` | 2 | False | 2 | 0.115447 | True |
| `coffee_render_direct_20261224T151815+0100` | 2 | True | 0 | 0.000000 | True |
| `coffee_render_direct_confirmation_20261224T152135+0100` | 4 | False | 2 | 0.190891 | True |
| `coffee_render_gl33_diagnostic_20261224T152806+0100` | 2 | False | 2 | 0.170150 | True |
| `coffee_render_hashseed_20261224T151711+0100` | 2 | False | 2 | 0.132725 | True |
| `coffee_render_low_quality_diagnostic_20261224T152555+0100` | 2 | False | 2 | 0.177075 | True |
| `coffee_render_pose_refresh_20261224T152942+0100` | 2 | False | 2 | 0.166442 | True |
| `coffee_render_singlethread_20261224T151017+0100` | 2 | True | 0 | 0.000000 | True |

Single-thread llvmpipe and combined Unity direct/job controls each appeared successful in a first pair, but independent confirmation rejected them. Neither is an accepted repair. Fixed Python hashing made all recorded initialization commands identical but did not make images identical. Low quality also failed and changed most pixels relative to High, so it was rejected. The requested clamped OpenGL path still logged OpenGL4.5; it is not evidence of a verified3.3 backend. Same-pose collision-checked TeleportFull retained reported agent/camera positions but did not resolve RGB mismatch.

The exact engine-internal cause remains unproven. Equality of reported metadata does not prove equal engine internals. No tested configuration can currently be claimed to produce reproducible byte-identical starts.

## Production state

All provisional rendering integration was archived, then the four production scripts were restored byte-for-byte from the pre-investigation frozen handoff source. The original strict verifier, evaluator, training gates and fixture repair remain unchanged. No new full-task proof or trainer was launched. The final draft source/tests are preserved under `results/coffee_render_repair_unaccepted_draft_20261224T153104+0100`.

The collection remains7 verified recoveries /180 teacher targets, with the fixed540-example training mixture prepared. No student improvement is claimed.

## Concrete disabled proposal requiring approval

The independent offline checker at `experimental/render_start_review/compare_starts.py` would replace byte-identical PNG matching only with a predeclared visual bound, combined with **exact full reported simulator metadata**. It allows only request/elapsed clocks and unique receptacle-content ID ordering to differ; all object/agent transforms, view, temperatures, derived bounding boxes and unknown fields remain exact. No geometry tolerance is inherited from training functional replay.

The visual bound is maximum2/255 in any RGB channel, plus mean absolute channel difference at most0.25/255 across the full original1024x1024RGB image. No image is resized, filtered, quantized, recolored or replaced. Larger discrepancies fail. These limits would be frozen before any new model/full-task evaluation, with no adaptive widening or outcome-selected retries.

This would be an **approximate visual comparison**, not identical model inputs. A future report must distinguish exact and bounded matches; the original failed proof remains failed. Full-task, replay, actual-coffee, original action-budget and retention/no-regression requirements would remain. This checker is disabled, imports no production verifier/evaluator, cannot approve training or references and has not launched anything.

Offline result on the unchanged original proof: exact reported state after declared normalization=True; maximum channel difference=2/255; mean absolute channel difference=0.167199/255; proposal_would_match=True; exact PNG=False. This is a proposed alternative's result, not a retrospective pass.

Validation:7 proposal regression tests pass. They reject a large local visual change, whole-image brightness shift, any tested object/camera/agent/derived-box delta as small as1e-10, task-state/unknown-field changes, contents membership changes/duplicates and wrong image shape.51 existing focused checks pass after production source restoration. Mocked failure tracebacks are expected test evidence.

Approval boundary: AGENTS.md says to report failed prerequisites without "weakening gates". Enabling a bounded image comparison would change the existing byte-exact gate; explicit approval is required before integration or training. No such approval is inferred.

Offline evidence: `/data/5pourghe/vlm-household-agents/results/coffee_render_start_proposal_20261224T153355+0100`.

Primary technical references consulted: [AI2-THOR exact installed engine source](https://github.com/allenai/ai2thor/tree/f0825767cd50d69f666c7f282e54abfe58f1e917/unity/Assets/Scripts), [Mesa environment controls](https://docs.mesa3d.org/envvars.html), [Unity launch controls](https://docs.unity3d.com/ru/2021.1/Manual/CommandLineArguments.html). The source documents controls; it does not establish the cause of these observed images.


## User-approved activation (2026-12-24T16:18:50+01:00)

The user explicitly approved the bounded comparison with rollback on breakage/worse results. It is now opt-in under bounded-render-start-v1; the experimental proposal itself remains offline. Fresh kitchen verification passes with exact reported state and bounded original RGB inputs. The running gated pipeline, actual rollback evidence and implementation details are recorded in [activation report](coffee_bounded_start_activation_2026-12-24.md). This does not reclassify the original byte-exact failure or establish student improvement.
