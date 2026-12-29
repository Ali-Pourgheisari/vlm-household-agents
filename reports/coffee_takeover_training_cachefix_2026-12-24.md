# Natural coffee-recovery training

Status: **failed**; phase **reference_heldout_empty_9**; updated 2026-12-24T13:18:04+01:00.

The collector must finish with at least two independently verified recoveries in each takeover phase, unchanged source/input integrity and no remaining GPU worker. A failed collection gate stops this pipeline before training.

Fixed training mix: all 450 original successful examples plus 30 targets per takeover phase (90 new targets, 540 total). Episode quotas are shared without replacement; first/last teacher labels and teacher coffee consumption are retained, then remaining positions are spread over full continuations. Original prompts and ordered images are unchanged. Validation96 and development90 remain byte-identical and excluded from optimizer updates.

Continue the saved balanced adapter with a fresh optimizer, learning rate1e-5, one pass/135 updates, seed20261223, microbatch1/accumulation4. Keep pinned Qwen3-VL-8B, NF4/BF16, frozen vision, LoRA8, full8192 context/image settings and existing memory strategy. Gates: exact recording/label/media audit; official loader; separate five-update smoke including longest/original/all phases; full continuation restarts from the parent; validation and exact save/reload; current-versus-new official full-task evaluation.

Nine evaluation tasks are fixed before training: six unchanged development/retention references plus newly generated native dirty2/empty9/prefilled16 coffee references. The latter kitchens are held out from coffee training and validation, not guaranteed unseen in legacy inference or base-model pretraining. Native generation uses the frozen official generator and one fixed seed each; no replacement/retry and no held-out labels enter training. Initial PNG/pose mismatches are retained and excluded; any unmatched task prevents candidate selection. Selection also requires all original three tasks passing, at least one gain and no lost current success across the nine tasks.

Infrastructure repair: the missing FloorPlan9 item-cache entry is derived from audited official simulator initialization metadata and pinned by hash. The same addition is applied to generation and both evaluation arms; every previously cached scene, benchmark code, task identity and seed remains unchanged. The failed earlier job is preserved; completed native references are reused.

Collection: `{'state': 'completed', 'phase': 'finished', 'coverage': {'accepted_by_phase': {'preparation': 2, 'brewing': 3, 'cleanup': 2}, 'ready_for_training_data': True, 'training_started': False, 'new_optimizer_updates': 0}, 'dataset': {'accepted_episodes': 7, 'examples': 180, 'split': 'train', 'failed_action_targets': 0, 'training_started': False, 'original_dataset_modified': False}}`.

dataset: `{'counts': {'train': 540, 'validation': 96, 'development_test': 90}, 'original_train': 450, 'recovery_train': 90}`

integrity: `{'source_sha256': True, 'preserved_input_sha256': True, 'intent_unchanged': True}`

exception: `Traceback (most recent call last):
  File "/data/5pourghe/vlm-household-agents/results/coffee_takeover_training_cachefix_20261224T131418+0100/source/run_coffee_takeover_training.py", line 355, in run
    summary, plan = build_inputs(root, status, intent, env)
  File "/data/5pourghe/vlm-household-agents/results/coffee_takeover_training_cachefix_20261224T131418+0100/source/run_coffee_takeover_training.py", line 313, in build_inputs
    tasks = heldout_references(root, status, intent, env, preserved)
  File "/data/5pourghe/vlm-household-agents/results/coffee_takeover_training_cachefix_20261224T131418+0100/source/run_coffee_takeover_training.py", line 273, in heldout_references
    raise ValueError('Held-out native generation did not produce exactly one reference')
ValueError: Held-out native generation did not produce exactly one reference
`

Artifacts: `/data/5pourghe/vlm-household-agents/results/coffee_takeover_training_cachefix_20261224T131418+0100`; immutable intent/source/input manifests, exact data provenance, stage logs/results, adapters and full evaluation traces. Earlier artifacts remain preserved. One final checkpoint only; no automatic retry or hyperparameter search.

Diagnostic 2026-12-24T13:28:49+01:00: the cache fix worked. The generator initialized FloorPlan9 and ran, but could not PUT the Mug into CoffeeMachine_16550f4d: the simulator repeatedly reported the machine full. It never recorded actual coffee consumption or a successful full task, and the official generator deleted its failed plan. This is a genuine failed native prerequisite, not another cache lookup failure. No model training began; no outcome-selected rerun/replacement or gate relaxation was launched. The earlier completed dirtyFloor2 reference was retained. Server-local follow-up checks are installed every15minutes; background running/unchanged checks require no model call. The cloud automation was paused after an actual scheduled run proved it lacked this server filesystem.
