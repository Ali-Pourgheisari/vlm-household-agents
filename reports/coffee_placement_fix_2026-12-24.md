# Placement repair implementation and verified results

Updated 2026-12-24T17:00:39+01:00.

The observed blocker is fixed on the original failed task: FloorPlan16 prefilled coffee, parent seed2026122403, same audited starting task state. Before repair the teacher attempted Put WineBottle in Sink_4c546307 and stopped because the object is not a receptacle. With the guard, the official planner chooses a usable cabinet, then washes/stores the mug. Native generation, recorded teacher and independent fresh official replay all passed. Native and replay each contain22 actions, within the original33-action soft limit. Every replay action, parser label, actual coffee-consumption and original cleaning/storage goal passed. Recording checks verified22 current-image/prompt pairs and21 previous-image pairs. Replay receipts show no rejected or modified placement candidates, so the guard did not repair the tape during independent replay. The failed original run remains untouched.

Implementation:

- scripts/coffee_placement_guard.py checks live per-object receptacle affordances before official PUT candidate execution. It rejects held or missing receptacles, preserves original destination ordering/secondary fallbacks and type compatibility, and gives concrete errors for explicit invalid PUT targets without changing their target. It makes no simulator calls or forced placements.
- scripts/verify_coffee_teacher.py exposes the opt-in flag and records raw initialization metadata.
- scripts/verify_coffee_placement.py freezes source/inputs, verifies the fixed original task plus dirty FloorPlan7 seed20261217, checks native/recorded/independent replay/media/budgets, preserves all outcomes and restores the guard entry point on failed verification.
- scripts/coffee_placement_proof.py re-attests finished fixed-case evidence, hashes, unchanged benchmark runtime code, actual coffee/full goals, helper identity and unchanged replay candidates before accepting any reusable reference.
- Training continuation reuses the successful Floor16 reference and applies the exact same hash-pinned guard to both inference arms. A dedicated pending-proof gate waits for both tasks to pass and the verification process to exit before launching the trainer. The approved bounded startup policy remains unchanged; every fixed task start must match before the loader/smoke/full optimization, and again during paired evaluation.

Validation:59 focused checks passed across the new guard, teacher, pipeline gate, training/evaluation, scene/cache, bounded-start and handoff checks. Draft modules were tested from the draft tree; the isolated frozen package import preflight passed. The first bounded test command used system Python without NumPy; it passed in the pinned project venv.

Still pending: dirty FloorPlan7 native/recorded/replay retention check and all nine startup checks. No model improvement or broader reliability claim is established by this teacher repair. No new optimizer updates at this update. The fixed540-example mix, split exclusion, parent adapter, nine task IDs/seeds, action budgets, optimizer recipe and candidate selection rule are unchanged. No global model-default change is made.

Background proof: `/data/5pourghe/vlm-household-agents/results/coffee_placement_guard_20261224T164800+0100`.

Background continuation: `/data/5pourghe/vlm-household-agents/results/coffee_placement_resume_20261224T165715+0100`; PID410816; frozen bootstrap passed; actual server-local fifteen-minute cron registration verified for both jobs. The coordinator advances authorized stages directly after the prerequisite completes, so progression does not depend on a model notification. Failed continuation restores eight exact pre-activation source/test files, preserves later user edits as conflicts and retains the current model; its rollback baseline preserves the separately validated placement fix. No commits/pushes.

Live reports: reports/coffee_placement_guard_2026-12-24.md and reports/coffee_bounded_start_supervisor_2026-12-24.md.


## Follow-up 2026-12-24T18:30:15+01:00

Both fixed verification tasks completed at17:08:18 Berlin. FloorPlan16 prefilled:22/22 native/replay actions; dirty FloorPlan7:39/39 native/replay actions. Both consumed actual coffee and completed original cleaning/storage goals; all replay actions succeeded, labels/media passed, budgets retained, and replay guard receipts show no candidate modifications. Re-attested complete source/input/benchmark/output evidence against the placement specification pinned in the trainer intent.

All9pre-training startup checks passed (6byte-identical PNG pairs;3within the unchanged approved RGB bound; exact reported physical state on all9). Official loader validated540train,96validation,90development examples (726total) without truncation at8192context. Separate smoke passed5optimizer updates and save/reload checks. Full continuation restarted from the unchanged parent adapter, not the smoke output.

At this check the full run is active with92/540microsteps and23/135optimizer updates (17.0%); last metric2026-12-24T18:29:58+01:00. GPU is active and both supervisor/trainer processes are alive. Frozen trainer source SHA checks passed; current parent/default weights unchanged. Optimization affects the experiment candidate only. No final task-success/model-improvement result exists yet. The supervisor will advance to post-training validation, save/reload and9-task paired current/candidate evaluation automatically; a failed prerequisite or unsuccessful candidate selection triggers rollback and retains the current model. All3jobs remain in the actual local cron store, whose fifteen-minute entry is present.
