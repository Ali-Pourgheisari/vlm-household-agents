# Frozen reference: parser-feedback v2

This is the fixed reference agent for the planned supervised fine-tuning pilot.
The model is Qwen3-VL 8B Instruct, GGUF Q4_K_M. The agent is the preserved
verified-state + parser-feedback v2 from December 12, 2026. Its source bytes match
all five old-version episodes from the December 13 comparison.

[lock.json](lock.json) identifies the separate, read-only archive and pins its
manifest SHA-256. That manifest checks every archived file, including the model
weights, vision projector, model parameters/template, Ollama executable/libraries,
agent source, prompts, starting caches, task definitions and supporting evidence.
The large archive is local and Git-ignored; this catalog and verification tool
are small source files. Keep the archive when moving or cleaning this workspace.

## Fixed configuration

| Setting | Reference |
| --- | --- |
| Model alias | `qwen3-vl:8b-instruct-sanity-ctx16k` |
| Ollama | `0.40.15` |
| Context | 16,384 tokens |
| Request temperature | 0; overrides the alias's default of 1 |
| Maximum completion | 8,192 tokens |
| Images | Current and previous color image |
| Feedback | Detailed failure reasons plus verified inventory/current state |
| Agent memory | Original model-written notes enabled |
| Response mode | Original `full_steps=True` |
| Occupied-hand pickup guard / exact parser feedback | Enabled |
| Controller visibility recovery / observed spatial memory / ordered gate | Disabled |
| Action budgets and goal checks | Preserved v2 official-runner rules |

The archived five-task result is **0/5 full completions; actual coffee consumed
in 4/5**. This baseline is a reference for measuring change, not a proven reliable
policy. It includes privileged state feedback and is not an unchanged official
AsgardBench baseline.

## Verify and reuse

From the project directory:

```bash
python3 scripts/freeze_reference_baseline.py verify --check-live
```

This checks all archive hashes and the existing server's model digest/version;
it does not load a model or run a task. Omit `--check-live` for offline archive
verification. The command reads the full model/runtime package.

For a future evaluation, copy the archived benchmark, selected task definitions
and starting caches into a **fresh writable workspace**, recreate/check the
recorded Python environment, and invoke the official runner with `config.json`.
Never execute an episode or train inside the archive. Keep the original and
fine-tuned weight comparisons on the same agent code and input/output contract.

To serve the independently copied weights and Ollama runtime on port **11436**:

```bash
python3 scripts/serve_frozen_reference.py --work-dir results/reference_service_01
```

Choose a new work directory each time. This verifies the archive, creates fresh
writable server metadata, and links it to read-only archived blobs. Stop the
foreground server with Ctrl-C. It leaves the existing 11435 service alone.
Do not launch the archived `payload/serve_reference.sh` directly: a restore test
confirmed Ollama attempts to create metadata directories and cannot do so in the
read-only archive. The maintained command above supplies that writable workspace.

Python package versions, `uv.lock` and the Python requirement are recorded. The
shared Python environment, host GPU driver and AI2-THOR engine/assets are external
runtime dependencies; they were not copied into this archive. The archived
`benchmark/.git` file is the original version-label pointer; source files are
preserved independently of Git. Recorded seeds do not guarantee identical
rendered pixels or generated responses.

No new dataset split, demonstration, benchmark run or training is created by
freezing this reference. All 108 preserved task definitions have been evaluated
before. The GGUF inference package is preserved; a trainable source checkpoint
and compatible fine-tuning/export setup remain a later step.
