# Coffee replay timing diagnosis — December 23, 2026

Checked 2026-12-23T22:37:54+01:00. The previous collection has three accepted recordings and 99
teacher targets. Its two cleanup rescues completed full tasks live, but independent
tape replay rejected a discrete mug-temperature mismatch. Those failures remain
excluded; no temperature tolerance or reset is being introduced.

## Observed evidence

| Case | Initial live/tape temperature | Live after FIND1 | Tape after FIND1 |
| --- | --- | --- | --- |
| cleanup05, FloorPlan7 | Hot / Hot | RoomTemp, engine time28.061 | Hot,18.851 |
| cleanup06, FloorPlan12 | Hot / Hot | RoomTemp,25.746 | Hot,17.601 |

The official non-replay runner requests an actor response synchronously before
its ordinary counted action (`model_tester.py`, actor call near859, step near925).
The student takes time to infer; fixed responses return immediately. The frozen
scenario does not pause simulation during that wait. This supports an elapsed-time
cooling explanation but does not yet prove it. Historical actor monotonic latency
was not recorded, so an exact reconstruction of its response duration is unavailable.

## Declared controlled experiment

Use one fresh task/cache copy and the exact existing cleanup05 response tape.
After checking its first prompt/image-source/state, wait30 seconds passively before
returning the first recorded response. Add no controller calls, action, temperature
reset, task modification or adaptive wait. Record requested and actual monotonic
wait duration. Keep all discrete physical fields—including temperature—exact under
the existing functional v3 contract. All original input hashes, student API events,
actual coffee, final cleanup/storage goals and action budget must still pass.

This is a fixed pacing experiment, not a claim that30 seconds reproduces the
historical inference latency. Exact boundaries remain the acceptance gate. The
old rejected tape and original live recording remain unchanged and attributable.
If the experiment fails, stop the pipeline and preserve its diagnosis.

If it passes, replay cleanup06 with the same predeclared policy, then collect two
fixed natural brewing candidates: coffee05 clean-empty FloorPlan12 and coffee07
initially dirty FloorPlan13. Both are previously verified TRAIN starts not yet
attempted in this natural-failure collection. A brewing takeover requires an
executed failure with a clean mug before coffee consumption; no mistake is forced.
The original seven cases, including no-takeovers, remain in the aggregate record.

The three accepted recordings are copied/reverified, not rerun. Readiness still
requires two accepted cases each for preparation, brewing and cleanup. Training
will not start automatically. All sources, inputs, policies and previous evidence
are fixed before the new background attempt.

Current outcome: **implementation and checks pending; no fresh replay result yet**.

## Controlled diagnostic result

The single-action probe finished successfully at22:44:29 Berlin. A fresh copy of
cleanup05 waited30.02996 seconds before returning its original first response.
The official counted FIND then produced a RoomTemp mug at engine time25.08057.
Its full reported physical/audit snapshot at decision2 matched the original live
recording exactly: zero differing fields, with the same prompt. Source/input,
frozen-baseline and runtime-code integrity checks passed.

Only one counted action ran. The next actor call deliberately stopped the official
runner for diagnosis; this is not a full-task success or training demonstration.
No model/server request or target export occurred. Full independent cleanup
replay remains pending. This establishes that the declared wait is sufficient
for this first boundary; the original actor latency and engine cooling rule are
not reconstructed.

[Diagnostic status](../results/coffee_response_delay_probe_20261223T224333+0100/status.json)

## Background full-task verification

All164 focused CPU checks, syntax and whitespace checks passed before launch.
The immutable completion job started at22:47:48 Berlin, PID378341:
`coffee_collection_completion_20261223T224704+0100`. It first re-verifies the original accepted data, then runs full
independent cleanup tapes05/06. Either cleanup failure stops the remaining work.
Only both full proofs passing permits fresh natural brewing cases08/09.
The three accepted recordings/99targets and both no-takeover outcomes are
preserved; no model training starts in this job.

[Background status](../results/coffee_collection_completion_20261223T224704+0100/status.json) ·
[Automatic full-task report](coffee_collection_completion_2026-12-23.md)

## First complete cleanup proof accepted

At22:53:08 Berlin, cleanup05 passed the complete independent replay:25 actions
within its original25-action limit, actual coffee consumption at3, all original
final washing/storage/appliance goals, and the original student failure retained
in context. The timing policy and actual30-second wait were verified. All13
successful teacher corrections were exported; no student/error action is a target.
The full physical contract, including exact discrete temperature, was unchanged.

The aggregate now has **4 accepted recoveries and112 targets**. Preparation2,
brewing1 andcleanup1 is still below the fixed readiness requirement. The second
cleanup tape is running in the background. Two additional brewing cases remain
queued and begin only if that proof passes. Source/input/frozen/runtime integrity
checks currently all pass. No training has begun.

[Current status](../results/coffee_collection_completion_20261223T224704+0100/status.json)
