# Coffee dataset — Qwen training-loader validation

Status: **passed**. Updated 2026-12-18T16:07:21+01:00.

This is preprocessing and collator validation only. No model weights loaded, no forward/backward pass, no optimizer, no GPU use, and no training or inference.

Pinned official Qwen3-VL loader commit: `96588727e44c78b25ba03ea03b8e12f7e64fd0da`. Qwen/Qwen3-VL-8B-Instruct processor revision: `0c351dd01ed87e9c1b53cbc748cba10e6187ff3b`.

| Split | Examples validated | Minimum tokens | Maximum tokens |
| --- | ---: | ---: | ---: |
| train | 450 | 5534 | 6672 |
| validation | 96 | 5534 | 6491 |
| development_test | 90 | 5542 | 6535 |

Checked: actual official LazySupervisedDataset item preprocessing (strict direct item_fn, without its next-sample fallback); Qwen image decoding/resizing and chat template; previous/current image order; image token/grid correspondence; exact action token labels; all prompt/image tokens masked; finite pixel tensors; Qwen3-VL multimodal position IDs; and official padded batch collation.

Validation settings: data_flatten=false, data_packing=false, context=8192, official DataArguments pixel limits (min12544/max451584), CPU threads=4. Pixel limits come from the training loader, replacing the processor download defaults. These are declared candidate training settings, not a reproduction of Ollama vision preprocessing.

## Sequence truncation checks

- 512 tokens: 636 examples truncated; 636 lose all action labels; 0 retain only part of the target.
- 4096 tokens: 636 examples truncated; 636 lose all action labels; 0 retain only part of the target.
- 8192 tokens: 0 examples truncated; 0 lose all action labels; 0 retain only part of the target.
- 16384 tokens: 0 examples truncated; 0 lose all action labels; 0 retain only part of the target.

Official padded batches checked: 318. Examples actually collated: 636.

The exported targets are action-only; recorded model-written memory/plan are empty. This does not validate learned reasoning or memory generation. The dataset contains one coffee task family and previously explored scene partitions, so no unseen-environment generalization or Qwen task-success claim follows from a loader pass.

Remaining before training: choose/download a trainable checkpoint, verify training-time memory/resource requirements and preserve this declared input/output convention. No training command has been launched.

Artifacts: `/data/5pourghe/vlm-household-agents/results/coffee_loader_validation_20261218T160300+0100/result.json`, `examples.jsonl`, `source_manifest.json`, `environment.json`, `training_data_config.json`, and `console.log`.

[Official loader source](https://github.com/QwenLM/Qwen3-VL/blob/96588727e44c78b25ba03ea03b8e12f7e64fd0da/qwen-vl-finetune/qwenvl/data/data_processor.py).

Post-run checks: all636 per-example records present; input JSON and pinned dependency hashes unchanged. Five validator tests passed, including rejection of prompt/image supervision, masked action labels, and truncated/misaligned targets. `git diff --check` passed. The saved training-data configuration explicitly records the validated pixel limits and patch/merge sizes.
