# Duplicate terminal-follow-up acknowledgement repair

Verified 2026-12-25T04:06:34+01:00.

The terminal child training job notification repeated an outcome already reviewed during its coordinator follow-up. The checker reads status.json once, then waits for a resumed session. That session acknowledged both parent and child on disk. The checker still used its older in-memory attempted map, dispatched the child as well, and could overwrite those acknowledgements at the end. Saved scheduler dispatches show the parent finishing04:04:22 and the child starting at that same time despite acknowledgement during the parent review.

The repair writes a separate atomic acknowledgement record per canonical job path and terminal fingerprint. The checker consults that record immediately before deciding whether each job requires dispatch. Its old aggregate status write cannot erase the independent record. A changed terminal fingerprint still triggers a fresh check; running jobs, thread-busy deferral and non-busy failure deduplication retain their previous behavior. The cron command and timing remain unchanged.

All11scheduler tests pass, including3new regressions: acknowledging a child during the parent continuation prevents its dispatch; an old checker status overwrite cannot erase a reviewed event; and acknowledging one outcome does not suppress a different terminal outcome. Both real coordinator/child terminal events now have verified durable records. The already-running old checker cannot be retroactively changed, but subsequent checks use the corrected code. Before-edit source/test backups and verification receipt: `/data/5pourghe/vlm-household-agents/results/background_followup/acknowledgement_race_repair_20261225T040541+0100`.

The experiment result remains unchanged: current4/8matched tasks versus candidate3/8, candidate rejected, current adapter retained. The earlier complete18-rollout/9-start integrity re-attestation is preserved. This follow-up additionally checked the unchanged outcome/current selection, all8rollback source hashes/absence, unchanged parent-adapter SHA and exited supervisor/trainer/server PIDs. No simulator, inference, training, task/seed/recipe/gate change or new experiment was launched.

Final model comparison: reports/coffee_takeover_final_comparison_2026-12-25.md.
