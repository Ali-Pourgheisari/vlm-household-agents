# Natural coffee-recovery training

Status: **failed**; phase **waiting_for_collection**; updated 2026-12-23T23:54:02+01:00.

The collector must finish with at least two independently verified recoveries in each takeover phase, unchanged source/input integrity and no remaining GPU worker. A failed collection gate stops this pipeline before training.

Fixed training mix: all 450 original successful examples plus 30 targets per takeover phase (90 new targets, 540 total). Episode quotas are shared without replacement; first/last teacher labels and teacher coffee consumption are retained, then remaining positions are spread over full continuations. Original prompts and ordered images are unchanged. Validation96 and development90 remain byte-identical and excluded from optimizer updates.

Continue the saved balanced adapter with a fresh optimizer, learning rate1e-5, one pass/135 updates, seed20261223, microbatch1/accumulation4. Keep pinned Qwen3-VL-8B, NF4/BF16, frozen vision, LoRA8, full8192 context/image settings and existing memory strategy. Gates: exact recording/label/media audit; official loader; separate five-update smoke including longest/original/all phases; full continuation restarts from the parent; validation and exact save/reload; current-versus-new official full-task evaluation.

Nine evaluation tasks are fixed before training: six unchanged development/retention references plus newly generated native dirty2/empty9/prefilled16 coffee references. The latter kitchens are held out from coffee training and validation, not guaranteed unseen in legacy inference or base-model pretraining. Native generation uses the frozen official generator and one fixed seed each; no replacement/retry and no held-out labels enter training. Initial PNG/pose mismatches are retained and excluded; any unmatched task prevents candidate selection. Selection also requires all original three tasks passing, at least one gain and no lost current success across the nine tasks.

Collection: `{'state': 'completed', 'phase': 'finished', 'coverage': {'accepted_by_phase': {'preparation': 2, 'brewing': 1, 'cleanup': 2}, 'ready_for_training_data': False, 'training_started': False, 'new_optimizer_updates': 0}, 'dataset': {'accepted_episodes': 5, 'examples': 129, 'split': 'train', 'failed_action_targets': 0, 'training_started': False, 'original_dataset_modified': False}}`.

integrity: `{'source_sha256': True, 'preserved_input_sha256': True, 'intent_unchanged': True}`

exception: `Traceback (most recent call last):
  File "/data/5pourghe/vlm-household-agents/results/coffee_takeover_training_20261223T231600+0100/source/run_coffee_takeover_training.py", line 312, in run
    wait_for_collection(root, status, intent)
  File "/data/5pourghe/vlm-household-agents/results/coffee_takeover_training_20261223T231600+0100/source/run_coffee_takeover_training.py", line 200, in wait_for_collection
    raise ValueError('Collection did not pass the fixed complete-coverage/integrity gate; no training')
ValueError: Collection did not pass the fixed complete-coverage/integrity gate; no training
`

Artifacts: `/data/5pourghe/vlm-household-agents/results/coffee_takeover_training_20261223T231600+0100`; immutable intent/source/input manifests, exact data provenance, stage logs/results, adapters and full evaluation traces. Earlier artifacts remain preserved. One final checkpoint only; no automatic retry or hyperparameter search.

Verified update 2026-12-24T10:22:27+01:00: both jobs are stopped; training never started. Collection retained5accepted recoveries/129teacher targets with preparation2, brewing1, cleanup2, below the fixed two-per-phase prerequisite. New08 completed the full task independently (32actions, actual coffee at7); its rejected action was after coffee consumption, so no brewing takeover. New09 failed during preparation/blocked-sink handling (79actions, no coffee), so it also supplied no brewing recovery. All source/input/frozen/runtime integrity hashes rechecked successfully; no model change or new evaluation result. A second qualifying independently replayed brewing recovery remains necessary before a fresh gated training launch. No automatic retry was started.
