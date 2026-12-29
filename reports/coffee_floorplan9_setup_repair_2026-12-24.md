# FloorPlan9 scene setup repair

Status: **completed**; phase **finished**; updated 2026-12-24T16:14:33+01:00.

Explicit corrected setup, distinct from the original failed FloorPlan9. One fixed metadata-derived vertical lift of the CoffeeMachine using collision-checked TeleportObject (forceAction=False), then a metadata refresh. Machine rotation and horizontal position remain the declared diagnostic values. Only this fixture is made kinematic. No other object is directly moved or removed. Normal agent PutObject remains forceAction=False. Setup operations occur before agent observation and are declared separately from task actions. Original scene/seed/goals and all failed attempts are preserved. No new coffee training labels or model updates.

Gates: successful full native coffee task; repaired action tape and separate official replay within the original native soft budget; two fresh official Player initializations with exact reported physical state/agent pose, the user-approved RGB bound, and identical repaired fixture pose.

Stages: `{'generate': {'state': 'reused_completed', 'source': '/data/5pourghe/vlm-household-agents/results/coffee_floorplan9_setup_repair_20261224T143226+0100/generate'}, 'repair': {'state': 'reused_completed', 'source': '/data/5pourghe/vlm-household-agents/results/coffee_floorplan9_setup_repair_20261224T143226+0100/repair'}, 'replay': {'state': 'reused_completed', 'source': '/data/5pourghe/vlm-household-agents/results/coffee_floorplan9_setup_repair_20261224T143226+0100/replay'}, 'start_current': {'exit_code': 0}, 'start_candidate': {'exit_code': 0}}`

Result: `{'passed': True, 'checks': {'native_full_task': True, 'replay_full_task': True, 'replay_all_actions': True, 'replay_actual_coffee': True, 'replay_labels_valid': True, 'replay_within_native_budget': True, 'paired_initial_agent': True, 'paired_zero_model_actions': True, 'same_fixture_pose': True, 'all_semantic_states_preserved': True, 'paired_approved_start': True, 'paired_initial_goals_and_task_state': True}}`

Integrity: `{'source_unchanged': True, 'inputs_unchanged': True, 'benchmark_unchanged': True}`

Failure: `None`

Artifacts: `/data/5pourghe/vlm-household-agents/results/coffee_bounded_start_rollout_20261224T161312+0100/proof`.

Approved comparison policy: `{'schema': 'bounded-render-start-v1', 'enabled': True, 'image_size': [1024, 1024], 'image_mode': 'RGB', 'maximum_channel_delta': 2, 'maximum_mean_absolute_channel_delta': 0.25, 'metadata': 'Exact full reported metadata; no numeric or bounding-box tolerance', 'bookkeeping': ['sequenceId', 'currentTime'], 'unordered_membership': 'Unique receptacleObjectIds membership only', 'scope': 'Approximate visual match; exact reported state; model images may differ within the stated bound'}`. This is approximate visual matching, not byte-identical model input. Original strict failure is preserved.
