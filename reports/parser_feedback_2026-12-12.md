# Preserve parser-error feedback — December 12, 2026

The requested first fix preserves AsgardBench's precise parser rejection in
the feedback seen by the model on the next decision. It does not change the
parser's decisions or silently translate `Bottle` into `WineBottle`.

## Implementation

- [Feedback helper](../interventions/parser_feedback.py)
- [Opt-in preparation and launcher](../scripts/run_state_feedback.py)
- [Offline tests](../tests/test_state_feedback.py)
- [Usage](../interventions/README.md)

The copied official model loop saves the error returned by
`Prompts.extract_action_object`. The normal Player path still records the
invalid decision. Immediately afterward, the new helper replaces only that
existing error object's `error_msg` with the parser reason, attempted action
and target, and general recovery guidance. Error identity, type, count, action,
object, original model response and official stopping limits are preserved.
The regular `step_error_msgs` path then places the specific error into detailed
history and the verified-state block on the next decision.

An invalid-name feedback message is, for example:

```text
Parser rejected your response: - FAIL: Invalid object extracted: [Bottle].
Attempted action: PICKUP; object: Bottle.
Use an allowed action and an exact object name from AVAILABLE OBJECTS.
Return the required Action: ACTION OBJECT line.
The attempted action was not executed.
```

The live error's exact whitespace/FAIL prefix comes from the unchanged parser.
The helper handles returned errors for invalid objects/actions and missing or
incomplete action lines. Transport/API failures and ordinary simulator errors
retain their existing handling. No schema constraint, new static prompt rule,
coffee-state field, visibility/PUT guard, model upgrade or new retry was added.
The prior occupied-hand guard remains unchanged.

The change is opt-in via `--parser-feedback`. Default v1 preparation continues
to produce exactly the preserved v1 source hashes. The v2 arm modifies only the
copied `AsgardBench/Model/model_tester.py` and adds
`AsgardBench/Model/parser_feedback.py`. The external benchmark and historical
artifacts are untouched. Results remain labeled as a modified official-runner
intervention with privileged state.

## Offline validation

All 10 tests passed after one test-expectation correction. The first run
expected an incomplete `Action: PICKUP` to produce `Invalid format`; the existing
parser actually reports `Action content not found`. The test was corrected;
the parser implementation was not changed.

Five invalid-output cases run through the actual copied official Player and
model decision loop with fake model/environment inputs. They verify exact
next-prompt and snapshot feedback, unchanged original responses and action
classification, one failed decision/error per rejected attempt, no substituted
object choice, and no free inference retry. Other checks cover ordinary actions,
inventory feedback, state handling, error identity/count preservation, and
byte-identical reproduction of the v1 source when the new option is absent.
These checks validate plumbing, not live model reliability.

## Task-03 live comparison

One rerun of `coffee__Mug(d)_FloorPlan7_V1` uses the original frozen task, seeds,
initial pose, per-task starting caches, model digest/server version, 16K context
and all official settings from v1. The initial text prompt was verified
byte-identical to the previous v1 coffee run. Subsequent parser-error feedback
is the intended change; other action outcomes remain model-selected.

- [Manifest](../results/parser_feedback_20261212T194050_973870Z/manifest.json)
- [Official summary](../results/parser_feedback_20261212T194050_973870Z/summary.json)
- [Exact source patch](../results/parser_feedback_20261212T194050_973870Z/intervention.patch)
- [First offline test log](../results/parser_feedback_20261212T194050_973870Z/offline_tests_first_attempt.log)
- [Passed offline test log](../results/parser_feedback_20261212T194050_973870Z/offline_tests_passed.log)

The rerun completed on its first episode attempt after approximately 15m40s.
It **failed after 70 decisions**, stopped by `Max_Repeats` following eight
consecutive failed PUT SinkBasin attempts at decisions 63–70. Every one reported
that the sink was not visible. No tuning or automatic episode rerun occurred.

| Arm | Outcome | Decisions | Invalid responses | Recorded repeated failed pairs |
| --- | --- | --- | --- | --- |
| Prior verified-state v1 | FAIL — Max_Failures | 52 | 15 | 14 |
| Verified-state + exact parser feedback | FAIL — Max_Repeats | 70 | 3 | 11 |

All three parser rejections were propagated exactly to the next prompt:

| Rejected output | New feedback / subsequent model choice |
| --- | --- |
| 10: PICKUP GreenSponge | Exact invalid-name reason at 11; FIND DishSponge at 11, successful PICKUP DishSponge at 12 |
| 15: PICKUP Bottle | Exact invalid-name reason at 16; successful PICKUP WineBottle at 16, PUT CounterTop at 17 |
| 18: No Action line | Exact missing-action reason at 19; valid FIND CoffeeMachine at 19 |

The original invalid actions remained recorded as invalid; the next choices
were new model responses. No name was automatically substituted and no extra
uncounted retry was issued. Two unchanged inventory-guard rejections also
occurred, for Potato while holding DishSponge at 28 and Mug while holding
DishSponge at 44.

The model removed the wine bottle and potato from the sink, turned on the
faucet at 39, cleaned Mug at 40 and turned the faucet off at 41. It turned the
coffee machine on at 60 and drank from the mug at 62. The final official goals
confirm Drink Coffee=true, but CoffeeMachine was still on, the mug was dirty
again after drinking, and it was not stored. Thus the full task remains failed.
There was no successful post-drink washing/storage sequence.

The tested feedback handoff works. The local recoveries are encouraging, but a
single rerun does not establish a general effect size or causal improvement in
task success. Some actions already differed before the first parser error,
so model/runtime variability is present. The terminal failure now concerns
visibility and action sequencing, which this narrow change does not address.
Future visibility/state changes would be separate experiments; they were not
implemented here.

## Final evidence checks

All 70 exact rendered prompt hashes, original model responses and state blocks
were verified, as were specific parser-error and ordinary simulator-error
propagation into the next prompt. All current/previous input screenshots were
resolved after the official failed-directory rename and matched byte-for-byte
to the corresponding official step screenshots. Original evidence was preserved;
a separate image-reference map records the final paths.

External benchmark/source/task/cache hashes did not change. The isolated task's
placement and defective-container caches changed as permitted by the original
runner; the arm started with the same frozen bytes as v1. The source-difference
check confirms only model_tester.py and the added parser_feedback.py differ from
v1. Syntax, documentation links and git diff --check passed. No broader test,
training, commit or publication was performed.

- [Final comparison](../results/parser_feedback_20261212T194050_973870Z/comparison.json)
- [Evidence validation](../results/parser_feedback_20261212T194050_973870Z/validation.json)
- [Exact parser feedback and following actions](../results/parser_feedback_20261212T194050_973870Z/parser_feedback_events.json)
- [Per-decision analysis](../results/parser_feedback_20261212T194050_973870Z/decision_analysis.json)
- [Resolved input image references](../results/parser_feedback_20261212T194050_973870Z/image_reference_resolution.json)
- [Validation script snapshot](../results/parser_feedback_20261212T194050_973870Z/validate_evidence.py)
