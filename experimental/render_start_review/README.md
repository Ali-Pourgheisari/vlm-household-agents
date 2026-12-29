# Disabled rendering-comparison proposal

This is an offline review tool. No production verifier, trainer or evaluator imports it.
It cannot accept a task, recording, reference or model, and it never edits images.

The proposed replacement for byte-identical initial PNGs requires all of:

- Exact full reported simulator metadata, including object/agent transforms, camera,
  temperatures, derived bounding boxes and every unknown field. No numeric tolerance.
- Only elapsed/request clocks and unique receptacle-content ID ordering may differ.
- Original 1024x1024 RGB PNGs, with no resizing, conversion, filtering or quantization.
- At most 2/255 difference in any RGB channel and at most 0.25/255 mean absolute
  channel difference over the whole image. Both limits are fixed before any new
  full-task/model evaluation; a larger discrepancy fails.

This permits slightly different model inputs. It is an **approximate visual**
comparison, not byte-identical observations or proof of equal engine internals.
Any future evaluation would have to report exact and approximate matches separately.
All original task, native-budget, replay, retention and model-selection requirements
would remain. The original failed proof must remain failed.

Enabling this changes an existing evaluation gate and requires explicit approval
under [AGENTS.md](/data/5pourghe/vlm-household-agents/AGENTS.md).
No production integration or training is authorized by this file.
