# Bounded coffee-start rollout

Status: **failed**; phase **training_and_evaluation**; updated 2026-12-25T03:59:49+01:00.

User approved the fixed RGB bound (maximum2/255, mean0.25/255) with exact reported physical state, excluding only request/elapsed clocks and unique contents-ID order. Original images remain unmodified. Exact and bounded matches are reported separately.

Sequence: reuse unchanged successful native/replay traces in a separate proof; two fresh starts; generate the remaining fixed reference; all9startup checks; official loader; fixed smoke/full continuation;9task current/candidate comparison. No outcome-selected retry. A failed stage or unsuccessful candidate selection restores previous source bytes and retains the current/default model. Later user edits are preserved and reported as rollback conflicts.

Child: `/data/5pourghe/vlm-household-agents/results/coffee_placement_resume_20261224T165715+0100/training` / `finished`.

Rollback: `{'reason': 'ValueError: Candidate failed improvement/retention rule; restore previous integration', 'restored': ['scripts/verify_coffee_scene_setup.py', 'scripts/run_coffee_takeover_training.py', 'scripts/evaluate_coffee_qlora.py', 'scripts/verify_coffee_starts.py', 'scripts/coffee_start_matching.py', 'scripts/run_bounded_coffee_rollout.py', 'tests/test_bounded_start_rollout.py', 'tests/test_placement_pipeline.py'], 'conflicts': [], 'finished_berlin': '2026-12-25T03:59:49+01:00', 'state': 'restored', 'model_default_changed': False}`.

Failure: `Traceback (most recent call last):
  File "/data/5pourghe/vlm-household-agents/results/coffee_placement_resume_20261224T165715+0100/source/run_bounded_coffee_rollout.py", line 126, in run
    raise ValueError('Candidate failed improvement/retention rule; restore previous integration')
ValueError: Candidate failed improvement/retention rule; restore previous integration
`.

Artifacts: `/data/5pourghe/vlm-household-agents/results/coffee_placement_resume_20261224T165715+0100`; original failed proof remains unchanged.
