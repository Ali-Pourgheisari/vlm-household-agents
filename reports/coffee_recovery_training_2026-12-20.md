# Coffee recovery training — December 20, 2026

Status: **completed**, phase **finished**, updated 2026-12-21T03:10:01+01:00.

**Verified final outcome (December 21):** Training completed703/703 examples and176/176 optimizer updates; pipeline finished03:10 Berlin time. Both adapters passed2/3 matched development tasks. The recovery adapter passed the formerly failing dirty-mug task (79 failed-episode actions ->39 successful-episode actions), regressed on the formerly passing empty-mug task (24 successful-episode actions ->45 failed-episode actions), and retained the prefilled-coffee pass (16 actions each). All successful results include actual coffee consumption and original cleaning/storage goals. Overall task success did not improve, despite slightly lower validation NLL (0.102908 ->0.099433). These three previously exposed setups do not establish generalization.

The new empty-mug trace attempts DRINK at decision3 while empty, then repeatedly handles SaltShaker/Fridge without brewing/drinking; mug storage and Drink Coffee goals fail. This describes the observed regression; its training-level cause has not been established. Keep both adapters; do not treat the recovery adapter as a verified overall improvement. Review the empty-mug regression before choosing another training change.

Continue the existing 450-example coffee adapter using one fixed pass over 703 training examples: the original450 plus253 independently verified recovery targets. The six recovery variants derive from two training starts; validation96 and development-test90 examples remain unchanged and excluded from optimizer updates.

Protocol declared before execution: pinned Qwen3-VL-8B-Instruct `0c351dd01ed87e9c1b53cbc748cba10e6187ff3b`; same NF4/BF16 runtime, rank8/alpha16 language-attention LoRA, frozen vision, full8192-token context, two-image convention, max451584 pixels, MLP chunks512 and CPU activation offload. Fresh optimizer, learning rate5e-5, microbatch1/accumulation4, seed20261220, one epoch703 examples (176 optimizer updates). No truncation, automatic budget changes or outcome-selected retries.

Gates: strict official Qwen loader validation; separate three-update training-only smoke including the longest input and recovery data; exact adapter reload and valid-action probes; full continuation starting AGAIN from the unchanged parent adapter, not the smoke checkpoint; original validation NLL before/after; then fresh old-versus-new adapter rollouts on the same three FloorPlan28 development tasks.

Recovery mistakes and their setup actions appear only in history. They never receive target loss. All supervised targets are successful recorded actions. Teacher audit state and future outcomes are not appended to inputs.

Loader: **passed**, 889/889 examples checked.

smoke: **passed**, 3/3 examples, 3/3 optimizer updates.

Last loss 0.023410; gradient norm 0.920595; peak GPU allocated 9.83GB.

pilot: **passed**, 703/703 examples, 176/176 optimizer updates.

Last loss 0.022908; gradient norm 1.498763; peak GPU allocated 9.90GB.

Validation action-token NLL: 0.102908 -> 0.0994331984451245.

| Condition | Previous adapter full success | Recovery adapter full success | Actions old/new |
| --- | --- | --- | --- |
| Mug(d) | False | True | 79/39 |
| empty | True | False | 24/45 |
| has_coffee | True | True | 16/16 |

Completed full-task totals: {'hf_nf4_previous_adapter': 2, 'hf_nf4_recovery_adapter': 2}.

Full-task success, independently audited actual coffee consumption, matched initial images/poses and the original cleanup/storage goals determine task results. Both adapters use identical frozen official agent code, HF NF4 base, image processing, greedy action-only inference and task budgets. Teacher repair is disabled during model evaluation. Lower loss alone does not establish improved task performance. Three previously exposed development tasks do not establish unseen-environment generalization.

Artifacts: `/data/5pourghe/vlm-household-agents/results/coffee_recovery_training_20261220T195716+0100`; live `status.json`, fixed `experiment_plan.json`, `pipeline_manifest.json`, dataset provenance, phase logs/results, `pilot/adapter`, and `evaluation/comparison.json`. Previous adapter, original datasets, pinned base and frozen baseline are preserved.
