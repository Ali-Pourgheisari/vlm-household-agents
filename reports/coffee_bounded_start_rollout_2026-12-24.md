# Natural coffee-recovery training

Status: **completed**; phase **finished**; updated 2026-12-25T03:59:45+01:00.

The collector must finish with at least two independently verified recoveries in each takeover phase, unchanged source/input integrity and no remaining GPU worker. A failed collection gate stops this pipeline before training.

Fixed training mix: all 450 original successful examples plus 30 targets per takeover phase (90 new targets, 540 total). Episode quotas are shared without replacement; first/last teacher labels and teacher coffee consumption are retained, then remaining positions are spread over full continuations. Original prompts and ordered images are unchanged. Validation96 and development90 remain byte-identical and excluded from optimizer updates.

Continue the saved balanced adapter with a fresh optimizer, learning rate1e-5, one pass/135 updates, seed20261223, microbatch1/accumulation4. Keep pinned Qwen3-VL-8B, NF4/BF16, frozen vision, LoRA8, full8192 context/image settings and existing memory strategy. Gates: exact recording/label/media audit; official loader; separate five-update smoke including longest/original/all phases; full continuation restarts from the parent; validation and exact save/reload; current-versus-new official full-task evaluation.

Nine evaluation tasks are fixed before training: six unchanged development/retention references plus newly generated native dirty2/empty9/prefilled16 coffee references. The latter kitchens are held out from coffee training and validation, not guaranteed unseen in legacy inference or base-model pretraining. Native generation uses the frozen official generator and one fixed seed each; no replacement/retry and no held-out labels enter training. Starts failing the approved full-state/RGB policy are retained and excluded; any unmatched task prevents candidate selection. Selection also requires all original three tasks passing, at least one gain and no lost current success across the nine tasks.

Infrastructure repair: the missing FloorPlan9 item-cache entry is derived from audited official simulator initialization metadata and pinned by hash. The same addition is applied to generation and both evaluation arms; every previously cached scene, benchmark code, task identity and seed remains unchanged. The failed earlier job is preserved; completed native references are reused.

Versioned scene correction: heldout_empty_9 uses the independently verified FloorPlan9 CoffeeMachine fixture lift. Generation and both evaluation arms apply the same pinned setup hook before any agent observation. This is a corrected evaluation setup, distinct from the original failed scene. Original failed geometry/traces are retained; all other task setups and the training data/recipe remain unchanged. No model improvement is inferred from repairing a scene.

Collection: `{'state': 'completed', 'phase': 'finished', 'coverage': {'accepted_by_phase': {'preparation': 2, 'brewing': 3, 'cleanup': 2}, 'ready_for_training_data': True, 'training_started': False, 'new_optimizer_updates': 0}, 'dataset': {'accepted_episodes': 7, 'examples': 180, 'split': 'train', 'failed_action_targets': 0, 'training_started': False, 'original_dataset_modified': False}}`.

Verified placement repair: native Floor16 reference is reused from a finished full-task/independent replay proof. Both inference arms receive the same hash-pinned live simulator receptacle-affordance checks. This changes runtime preconditions equally, without changing model weights, goals, tasks, seeds, training examples or action accounting.

loader: `{'state': 'passed'}`.

smoke: `{'state': 'passed', 'microsteps': 5, 'optimizer_steps': 5, 'planned_microsteps': 5, 'last_metric': {'updated_berlin': '2026-12-24T17:20:22+01:00', 'microsteps': 5, 'optimizer_step': 5, 'loss': 0.12181488424539566, 'gradient_norm': 10.768037796020508, 'gpu_peak_allocated_bytes': 9822720512, 'gpu_peak_reserved_bytes': 10083106816}}`.

pilot: `{'state': 'passed', 'microsteps': 540, 'optimizer_steps': 135, 'planned_microsteps': 540, 'validation_nll_before': 0.09211797653961631, 'validation_nll_after': 0.08745977486766736, 'last_metric': {'updated_berlin': '2026-12-24T21:29:05+01:00', 'microsteps': 540, 'optimizer_step': 135, 'loss': 0.054297072154440684, 'gradient_norm': 3.614633321762085, 'gpu_peak_allocated_bytes': 9885747200, 'gpu_peak_reserved_bytes': 11261706240}}`.

dataset: `{'counts': {'train': 540, 'validation': 96, 'development_test': 90}, 'original_train': 450, 'recovery_train': 90}`

outcome: `{'meets_predeclared_selection_rule': False, 'matched_totals': {'current_adapter': 4, 'takeover_candidate': 3}, 'observed_totals': {'current_adapter': 5, 'takeover_candidate': 4}, 'all_starts_matched': False, 'matched_task_count': 8, 'primary_three_all_pass': False, 'regressions': ['extra_dirty_19', 'heldout_empty_9'], 'gains': ['extra_prefilled_3'], 'heldout_matched_totals': {'current_adapter': 2, 'takeover_candidate': 1}, 'selected_arm': 'current_adapter', 'selection_scope': 'experiment-local checkpoint selection; no global model default change', 'interpretation': 'retain current checkpoint; candidate did not meet the fixed improvement rule', 'generalization': 'three held-out coffee kitchens are a small test, not broad reliability evidence'}`

integrity: `{'source_sha256': True, 'preserved_input_sha256': True, 'intent_unchanged': True, 'dataset_unchanged': True, 'experiment_plan_unchanged': True}`

User-approved startup policy: exact full reported physical state, excluding only clocks and unique contents-ID order; original RGB maximum2/255 and mean0.25/255. Images are unmodified; exact and bounded matches are counted separately. This is approximate visual comparison. Every start must pass before training and again during model evaluation. Failed stages or an unsuccessful candidate trigger the outer supervisor rollback; the current/default model remains retained.

Artifacts: `/data/5pourghe/vlm-household-agents/results/coffee_placement_resume_20261224T165715+0100/training`; immutable intent/source/input manifests, exact data provenance, stage logs/results, adapters and full evaluation traces. Earlier artifacts remain preserved. One final checkpoint only; no automatic retry or hyperparameter search.
