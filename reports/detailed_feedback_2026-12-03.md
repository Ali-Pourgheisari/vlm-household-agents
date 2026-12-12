# Paired detailed-feedback evaluation — December 3, 2026

This experiment changes only `feedback_type=simple` to `feedback_type=detailed`
in the official AsgardBench configuration. The hypothesis is that including
specific action-error reasons in the model's history helps it recover. A benefit
has not been established by preparation or launch.

## Evidence

- [Baseline protocol](development_baseline_2026-12-03.md)
- [Completed simple-feedback summary](../results/development_baseline_20261203T075704Z/summary.json)
- [Detailed manifest](../results/development_detailed_20261203T113535Z/manifest.json)
- [Detailed live summary](../results/development_detailed_20261203T113535Z/summary.json)
- [Detailed task evidence](../results/development_detailed_20261203T113535Z/tasks/)
- [Supervision script](../scripts/run_detailed_feedback.py)
- [Progress log](../progress.md)

The baseline completed 14 tasks with 3 passes, 350 recorded decisions, 73 invalid
responses, and 88 adjacent identical failed action/object pairs. The task split,
order, source code, task JSON, seeds, initial poses, starting cache bytes, model
digest, server version, and remaining official settings are reused. Every task
gets a fresh isolated copy of the baseline's frozen benchmark. The launcher and
official action loop are unchanged; no custom action controller is used.

The supervisor appends each task start and outcome, infrastructure failure, and
final status to `progress.md`. It preserves baseline artifacts and stops on
infrastructure/configuration/integrity errors without automatically rerunning
episodes. Existing internal official-runner retry behavior is unchanged.

After the run, `comparison.json` and `comparison.md` in the detailed bundle record
paired task outcomes, pass-to-fail and fail-to-pass transitions, decisions,
invalid-response rates, and repeated failed-action pairs. An interrupted run
compares only completed pairs and explicitly remains incomplete. These files
are generated on exit and do not yet exist during initial preparation.

This is one comparison on a small, equally weighted development subset. It does
not estimate full-suite success or establish reliability. Review changed episode
traces before attributing improvements or regressions to any particular error.
No additional ablation or full-suite run is part of this experiment.
