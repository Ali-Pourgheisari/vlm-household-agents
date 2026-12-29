# Coffee QLoRA training pilot — December 18, 2026

Status: **completed**, phase **finished**, updated 2026-12-18T23:38:14+01:00.

Initial smoke attempt failed during its first forward pass with CUDA OOM; no optimizer update occurred. Failure is preserved in `smoke/result.json` and `smoke.log`. A separate declared attempt uses token-independent MLP chunks512 and saved-activation CPU offload, retaining every input token and both full-resolution source images before the same validated resize. Tiny-Qwen tests confirm loss/gradient equivalence.

Fixed protocol: pinned Qwen3-VL-8B-Instruct HF revision `0c351dd01ed87e9c1b53cbc748cba10e6187ff3b`; NF4/double quantization, BF16 compute; vision frozen; language attention LoRA rank8/alpha16/dropout0.05; context8192, min12544/max451584 pixels; SDPA/non-reentrant gradient checkpointing; microbatch1. Smoke20 updates on training-only examples. Pilot starts from a fresh adapter and uses one epoch450 training examples, accumulation4 (113 optimizer steps), learning rate1e-4; 96 validation examples before/after; three development-test coffee tasks excluded until final evaluation.

The exact masked causal loss is calculated only at supervised action positions to avoid allocating vocabulary logits for prompt tokens. No input truncation or hidden teacher state is added.

## smoke

State: **failed**; optimizer steps 0; microsteps 0.

Failure tail:
```
ench/.venv/lib/python3.10/site-packages/torch/nn/modules/module.py", line 1775, in _wrapped_call_impl
    return self._call_impl(*args, **kwargs)
  File "/data/5pourghe/AsgardBench/.venv/lib/python3.10/site-packages/torch/nn/modules/module.py", line 1786, in _call_impl
    return forward_call(*args, **kwargs)
  File "/data/5pourghe/AsgardBench/.venv/lib/python3.10/site-packages/transformers/utils/deprecation.py", line 172, in wrapped_func
    return func(*args, **kwargs)
  File "/data/5pourghe/AsgardBench/.venv/lib/python3.10/site-packages/transformers/models/qwen3_vl/modeling_qwen3_vl.py", line 517, in forward
    hidden_states = self.mlp(hidden_states)
  File "/data/5pourghe/AsgardBench/.venv/lib/python3.10/site-packages/torch/nn/modules/module.py", line 1775, in _wrapped_call_impl
    return self._call_impl(*args, **kwargs)
  File "/data/5pourghe/AsgardBench/.venv/lib/python3.10/site-packages/torch/nn/modules/module.py", line 1786, in _call_impl
    return forward_call(*args, **kwargs)
  File "/data/5pourghe/AsgardBench/.venv/lib/python3.10/site-packages/transformers/models/qwen3_vl/modeling_qwen3_vl.py", line 472, in forward
    down_proj = self.down_proj(self.act_fn(self.gate_proj(x)) * self.up_proj(x))
torch.OutOfMemoryError: CUDA out of memory. Tried to allocate 314.00 MiB. GPU 0 has a total capacity of 11.63 GiB of which 264.06 MiB is free. Including non-PyTorch memory, this process has 11.33 GiB memory in use. Of the allocated memory 10.90 GiB is allocated by PyTorch, and 128.33 MiB is reserved by PyTorch but unallocated. If reserved but unallocated memory is large try setting PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True to avoid fragmentation.  See documentation for Memory Management  (https://pytorch.org/docs/stable/notes/cuda.html#environment-variables)

```

## smoke_memory_offload

State: **failed**; optimizer steps 20; microsteps 20.

Last training loss: 0.002994; gradient norm: 0.189762; peak GPU allocated: 9.88GB.

Failure tail:
```
", line 1775, in _wrapped_call_impl
    return self._call_impl(*args, **kwargs)
  File "/data/5pourghe/AsgardBench/.venv/lib/python3.10/site-packages/torch/nn/modules/module.py", line 1786, in _call_impl
    return forward_call(*args, **kwargs)
  File "/data/5pourghe/AsgardBench/.venv/lib/python3.10/site-packages/transformers/models/qwen3_vl/modeling_qwen3_vl.py", line 739, in forward
    hidden_states = blk(
  File "/data/5pourghe/AsgardBench/.venv/lib/python3.10/site-packages/transformers/modeling_layers.py", line 94, in __call__
    return super().__call__(*args, **kwargs)
  File "/data/5pourghe/AsgardBench/.venv/lib/python3.10/site-packages/torch/nn/modules/module.py", line 1775, in _wrapped_call_impl
    return self._call_impl(*args, **kwargs)
  File "/data/5pourghe/AsgardBench/.venv/lib/python3.10/site-packages/torch/nn/modules/module.py", line 1786, in _call_impl
    return forward_call(*args, **kwargs)
  File "/data/5pourghe/AsgardBench/.venv/lib/python3.10/site-packages/transformers/models/qwen3_vl/modeling_qwen3_vl.py", line 268, in forward
    self.norm1(hidden_states),
  File "/data/5pourghe/AsgardBench/.venv/lib/python3.10/site-packages/torch/nn/modules/module.py", line 1775, in _wrapped_call_impl
    return self._call_impl(*args, **kwargs)
  File "/data/5pourghe/AsgardBench/.venv/lib/python3.10/site-packages/torch/nn/modules/module.py", line 1786, in _call_impl
    return forward_call(*args, **kwargs)
  File "/data/5pourghe/AsgardBench/.venv/lib/python3.10/site-packages/torch/nn/modules/normalization.py", line 229, in forward
    return F.layer_norm(
  File "/data/5pourghe/AsgardBench/.venv/lib/python3.10/site-packages/torch/nn/functional.py", line 2901, in layer_norm
    return torch.layer_norm(
RuntimeError: expected scalar type BFloat16 but found Float

```

## smoke_generation_recovery

State: **passed**; optimizer steps 20; microsteps not applicable; checkpoint check only.

Rechecks the existing20-update checkpoint with CUDA BF16 autocast during generation. No new training updates; earlier failure/result/source snapshots are preserved.

## pilot

State: **passed**; optimizer steps 113; microsteps 450.

Last training loss: 0.015444; gradient norm: 0.884996; peak GPU allocated: 9.89GB.

Validation action-token NLL before: 4.085247; after: 0.10290813718658423.

## Controlled task comparison

| Mug condition | Base full success | Adapter full success | Base/adapter actions |
| --- | --- | --- | --- |
| Mug(d) | False | False | 12/79 |
| empty | False | True | 23/24 |
| has_coffee | False | True | 33/16 |

## Interpretation and controls

Task evaluation uses fresh copies of the frozen official runner, three matched FloorPlan28 starting setups, alternating arm order, actual-coffee audit and original full cleanup/storage goals. The HF base and adapter share NF4 weights, processor/resize, complete prompt, action-prefill (`Action:`), greedy decoding and first-action-line output. The API cache split is reconstructed into the single-user prompt/image convention used in training; no generated memory/plan enters either arm. No scripted actions or teacher repairs run during model evaluation.

This is a controlled HF base-versus-adapter pilot. It is not a direct reproduction of the frozen Ollama GGUF score. Lower loss alone is not task improvement. Three previously explored coffee setups do not establish broad or unseen-environment generalization. The frozen baseline, original benchmark package and shared environment remain preserved.

Job: `/data/5pourghe/vlm-household-agents/results/coffee_qlora_20261218T161457+0100`. Live `status.json`, fixed/updated experiment plans, source hashes, package versions, download verification, phase results/metrics, adapter checkpoints and evaluation prompt/image/action audit are retained.
