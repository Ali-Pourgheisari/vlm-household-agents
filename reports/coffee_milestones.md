# Coffee experiments and results

**The retained Qwen adapter remains selected.** In the [latest nine-task comparison](coffee_compound_training_2026-12-28.md), both adapters completed five tasks. The candidate drank coffee in eight tasks and the retained adapter in seven. The candidate gained Kitchen 2, lost Kitchen 19 and still skipped coffee on the primary dirty-mug task in Kitchen 28.

Full success requires physical evidence that the agent drank coffee and satisfied all remaining goals, including cleanup and storage. To replace the retained adapter, a candidate must match every starting scene, pass all three primary tasks, gain at least one success and preserve all previous successes.

## How to read the comparisons

| Comparison | Reference successes | Candidate successes | Decision |
| --- | ---: | ---: | --- |
| [Episode memory and visibility recovery](five_coffee_comparison_2026-12-13.md) | 0/5 | 0/5 | Keep parser-feedback v2 as the frozen inference reference. |
| [Training on teacher takeovers](coffee_takeover_final_comparison_2026-12-25.md) | 4/8 | 3/8 | One of nine starts was unmatched. Two matched tasks regressed. |
| [Recovery curriculum](coffee_recovery_curriculum_2026-12-26.md) | 5/9 | 6/9 | The candidate lost Kitchen 19 and failed the primary dirty-mug task. |
| [Brewing safeguard](coffee_brew_guard_2026-12-27.md) | 4/8 | 5/8 | One start was unmatched. Keep the existing default. |
| [Training after multiple mistakes](coffee_compound_training_2026-12-28.md) | 5/9 | 5/9 | One gain and one regression. Retain the previous adapter. |

Each row compares versions within one study. The five-task study used an earlier model setup and a different task set. The brewing safeguard changed the controller. Both nine-pair training comparisons used seven exact starts and two within the approved rendering tolerance. These small, repeatedly examined suites cannot establish broader reliability.

## Where the training examples came from

1. The [frozen inference catalog](../baselines/parser_feedback_v2/README.md) identifies the original Qwen3-VL 8B reference. The [QLoRA pilot](coffee_qlora_training_2026-12-18.md) trained a language adapter with the vision weights frozen.
2. The [scripted teacher](coffee_teacher_export_repair_2026-12-18.md) supplied action labels. [Learner takeovers](coffee_learner_takeover_v3_2026-12-23.md) added examples of how to recover from student mistakes. Independent replays checked the recordings.
3. The [latest collection](coffee_compound_cabinet_repair_2026-12-28.md) added 100 verified teacher actions from four recoveries. The final training set contained 700 examples. Scripted mistakes appeared only in the input history.

The [saved-input diagnosis](coffee_progress_diagnosis_2026-12-29.md) tested whether stating the drink status or exchanging the images changed the next action. Both adapters still chose storage on the critical Kitchen 28 input.

For failure analysis, see the [policy diagnosis](coffee_policy_diagnosis_2026-12-26.md), [action feedback audit](coffee_action_feedback_2026-12-27.md) and [history comparison](coffee_history_case_2026-12-28.md). The [progress log](../progress.md) records failed attempts and subsequent repairs.

## What a checkout contains

Git contains source, tests, baseline metadata and reports. The model weights, training records, screenshots, frozen benchmark copies and replay files remain on the experiment server. Absolute paths in the reports refer to that server. Some supervisors verify and reuse code frozen with earlier jobs. Reproducing those runs requires the corresponding archives.

On the configured server, run the checks from the repository root in the project Python environment.

```bash
python3 -B -m unittest discover -s tests
python3 -B -m unittest discover -s experimental/render_start_review
python3 -B scripts/freeze_reference_baseline.py verify
```

The project suite includes integration checks that read the baseline catalog and archived evidence under `results/`. A source-only checkout lacks those fixtures. The rendering review is an offline check. Normal benchmark runs use [the official launcher](../README.md).
