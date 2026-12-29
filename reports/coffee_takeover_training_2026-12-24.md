# Natural coffee-recovery training

Status: **failed**; phase **reference_heldout_empty_9**; updated 2026-12-24T12:25:14+01:00.

The collector must finish with at least two independently verified recoveries in each takeover phase, unchanged source/input integrity and no remaining GPU worker. A failed collection gate stops this pipeline before training.

Fixed training mix: all 450 original successful examples plus 30 targets per takeover phase (90 new targets, 540 total). Episode quotas are shared without replacement; first/last teacher labels and teacher coffee consumption are retained, then remaining positions are spread over full continuations. Original prompts and ordered images are unchanged. Validation96 and development90 remain byte-identical and excluded from optimizer updates.

Continue the saved balanced adapter with a fresh optimizer, learning rate1e-5, one pass/135 updates, seed20261223, microbatch1/accumulation4. Keep pinned Qwen3-VL-8B, NF4/BF16, frozen vision, LoRA8, full8192 context/image settings and existing memory strategy. Gates: exact recording/label/media audit; official loader; separate five-update smoke including longest/original/all phases; full continuation restarts from the parent; validation and exact save/reload; current-versus-new official full-task evaluation.

Nine evaluation tasks are fixed before training: six unchanged development/retention references plus newly generated native dirty2/empty9/prefilled16 coffee references. The latter kitchens are held out from coffee training and validation, not guaranteed unseen in legacy inference or base-model pretraining. Native generation uses the frozen official generator and one fixed seed each; no replacement/retry and no held-out labels enter training. Initial PNG/pose mismatches are retained and excluded; any unmatched task prevents candidate selection. Selection also requires all original three tasks passing, at least one gain and no lost current success across the nine tasks.

Collection: `{'state': 'completed', 'phase': 'finished', 'coverage': {'accepted_by_phase': {'preparation': 2, 'brewing': 3, 'cleanup': 2}, 'ready_for_training_data': True, 'training_started': False, 'new_optimizer_updates': 0}, 'dataset': {'accepted_episodes': 7, 'examples': 180, 'split': 'train', 'failed_action_targets': 0, 'training_started': False, 'original_dataset_modified': False}}`.

dataset: `{'counts': {'train': 540, 'validation': 96, 'development_test': 90}, 'original_train': 450, 'recovery_train': 90}`

integrity: `{'source_sha256': True, 'preserved_input_sha256': True, 'intent_unchanged': True}`

exception: `Traceback (most recent call last):
  File "/data/5pourghe/vlm-household-agents/results/coffee_takeover_training_20261224T105403+0100/source/run_coffee_takeover_training.py", line 315, in run
    summary, plan = build_inputs(root, status, intent, env)
  File "/data/5pourghe/vlm-household-agents/results/coffee_takeover_training_20261224T105403+0100/source/run_coffee_takeover_training.py", line 274, in build_inputs
    tasks = heldout_references(root, status, intent, env, preserved)
  File "/data/5pourghe/vlm-household-agents/results/coffee_takeover_training_20261224T105403+0100/source/run_coffee_takeover_training.py", line 230, in heldout_references
    run_command(root, status, 'reference_' + case['id'], command, child_env, 900)
  File "/data/5pourghe/vlm-household-agents/results/coffee_takeover_training_20261224T105403+0100/source/run_coffee_takeover_training.py", line 176, in run_command
    raise RuntimeError(f'{phase} failed; preserve {phase}.log and all outputs')
RuntimeError: reference_heldout_empty_9 failed; preserve reference_heldout_empty_9.log and all outputs
`

Artifacts: `/data/5pourghe/vlm-household-agents/results/coffee_takeover_training_20261224T105403+0100`; immutable intent/source/input manifests, exact data provenance, stage logs/results, adapters and full evaluation traces. Earlier artifacts remain preserved. One final checkpoint only; no automatic retry or hyperparameter search.

Diagnostic update 2026-12-24T13:04:34+01:00: collection requirement passed (7 verified recoveries/180 targets; preparation2, brewing3, cleanup2). Cases11/12 added19/32 targets; cases10/13 supplied no qualifying brewing correction. Training input selection produced540 examples, but no loader/smoke/optimizer stage ran. The heldout_empty_9 generator failed before any task action because the frozen item cache has no FloorPlan9 entry in either names or types, raising KeyError in ItemCache.get_scene_names. This is a setup failure in preparing the fixed evaluation, not a model result. Collection/training supervisors are absent and GPU idle; all recomputed collection and preparation integrity checks pass. No automatic retry or replacement was launched. Proposed next step is explicit cache provisioning for the same fixed scene, preserving the failed job and all evaluation identities/seeds, before resuming the fixed pipeline.
