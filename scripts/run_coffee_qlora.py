#!/usr/bin/env python3
"""Unattended gated smoke -> fresh pilot -> official paired evaluation."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback

from coffee_training_common import PROJECT,now,read,write,sha


def alive(pid):
    try:
        stat=Path(f'/proc/{pid}/stat').read_text()
        return stat.split(') ',1)[1][0]!='Z'
    except (OSError,IndexError):return False


def report(root,status):
    lines=['# Coffee QLoRA training pilot — December 18, 2026','',
        f"Status: **{status['state']}**, phase **{status['phase']}**, updated {now()}.", '',
        'Initial smoke attempt failed during its first forward pass with CUDA OOM; no optimizer '
        'update occurred. Failure is preserved in `smoke/result.json` and `smoke.log`. '
        'A separate declared attempt uses token-independent MLP chunks512 and saved-activation CPU '
        'offload, retaining every input token and both full-resolution source images before the '
        'same validated resize. Tiny-Qwen tests confirm loss/gradient equivalence.', '',
        'Fixed protocol: pinned Qwen3-VL-8B-Instruct HF revision '
        '`0c351dd01ed87e9c1b53cbc748cba10e6187ff3b`; NF4/double quantization, BF16 compute; '
        'vision frozen; language attention LoRA rank8/alpha16/dropout0.05; context8192, '
        'min12544/max451584 pixels; SDPA/non-reentrant gradient checkpointing; microbatch1. '
        'Smoke20 updates on training-only examples. Pilot starts from a fresh adapter and uses '
        'one epoch450 training examples, accumulation4 (113 optimizer steps), learning rate1e-4; '
        '96 validation examples before/after; three development-test coffee tasks excluded until final evaluation.', '',
        'The exact masked causal loss is calculated only at supervised action positions to avoid '
        'allocating vocabulary logits for prompt tokens. No input truncation or hidden teacher state is added.', '']
    for phase in ('smoke','smoke_memory_offload','smoke_generation_recovery','pilot'):
        file=root/phase/'result.json'
        if not file.exists():continue
        data=read(file)
        lines.extend([f'## {phase}', '',
            f"State: **{data['state']}**; optimizer steps {data['optimizer_steps']}; "
            f"microsteps {data.get('microsteps','not applicable; checkpoint check only')}.", ''])
        if phase=='smoke_generation_recovery':
            lines.append('Rechecks the existing20-update checkpoint with CUDA BF16 autocast during generation. '
                'No new training updates; earlier failure/result/source snapshots are preserved.\n')
        metric=data.get('last_metric',{})
        if metric:
            lines.append(f"Last training loss: {metric['loss']:.6f}; gradient norm: {metric['gradient_norm']:.6f}; "
                f"peak GPU allocated: {metric['gpu_peak_allocated_bytes']/1e9:.2f}GB.\n")
        if 'validation_nll_before' in data:
            lines.append(f"Validation action-token NLL before: {data['validation_nll_before']:.6f}; "
                f"after: {data.get('validation_nll_after','pending')}.\n")
        if data.get('exception'):lines.append('Failure tail:\n```\n'+data['exception'][-1800:]+'\n```\n')
    comparison=root/'evaluation/comparison.json'
    if comparison.exists():
        data=read(comparison)
        lines.extend(['## Controlled task comparison', '',
            '| Mug condition | Base full success | Adapter full success | Base/adapter actions |',
            '| --- | --- | --- | --- |'])
        for task in data['tasks']:
            a=task.get('hf_nf4_base',{});b=task.get('hf_nf4_coffee_adapter',{})
            lines.append(f"| {task['condition']} | {a.get('verified_full_success','pending')} | "
                f"{b.get('verified_full_success','pending')} | {a.get('steps','—')}/{b.get('steps','—')} |")
        lines.append('')
    lines.extend(['## Interpretation and controls', '',
        'Task evaluation uses fresh copies of the frozen official runner, three matched FloorPlan28 '
        'starting setups, alternating arm order, actual-coffee audit and original full cleanup/storage goals. '
        'The HF base and adapter share NF4 weights, processor/resize, complete prompt, action-prefill '
        '(`Action:`), greedy decoding and first-action-line output. The API cache split is reconstructed '
        'into the single-user prompt/image convention used in training; no generated memory/plan '
        'enters either arm. No scripted actions or teacher repairs run during model evaluation.', '',
        'This is a controlled HF base-versus-adapter pilot. It is not a direct reproduction of '
        'the frozen Ollama GGUF score. Lower loss alone is not task improvement. Three previously '
        'explored coffee setups do not establish broad or unseen-environment generalization. '
        'The frozen baseline, original benchmark package and shared environment remain preserved.', '',
        f'Job: `{root}`. Live `status.json`, fixed/updated experiment plans, source hashes, package '
        'versions, download verification, phase results/metrics, adapter checkpoints and evaluation '
        'prompt/image/action audit are retained.', ''])
    if status.get('exception'):lines.extend(['Supervisor failure:','```',status['exception'],'```',''])
    text='\n'.join(lines)
    (root/'report.md').write_text(text)
    (PROJECT/'reports/coffee_qlora_training_2026-12-18.md').write_text(text)


def supervise(root,source_dir=None,smoke_result=None,manifest_path=None):
    source_dir=source_dir or root/'source_memory_offload'
    status={'state':'running','phase':'smoke_memory_offload','pid':os.getpid(),
        'started_berlin':now(),'training_started':True,'stages':{}}
    initial=read(manifest_path or root/'pipeline_manifest.json')
    try:
        if smoke_result is None:
            smoke_pid=read(root/'smoke_memory_offload_launch.json')['pid']
            while alive(smoke_pid):
                if (root/'smoke_memory_offload/result.json').exists():
                    status['smoke']=read(root/'smoke_memory_offload/result.json')
                status['updated_berlin']=now();write(root/'status.json',status);report(root,status)
                time.sleep(10)
        smoke=read(smoke_result or root/'smoke_memory_offload/result.json')
        status['stages'][smoke_result.parent.name if smoke_result else 'smoke_memory_offload']=smoke
        if smoke['state']!='passed' or smoke['optimizer_steps']!=20:
            raise RuntimeError('Memory-offload smoke did not pass all20 updates/reload/generation checks')
        env=os.environ.copy();env.update(HOUSEHOLD_AGENT_PROJECT=str(PROJECT),PYTHONDONTWRITEBYTECODE='1',
            HF_HUB_OFFLINE='1',HF_HUB_DISABLE_IMPLICIT_TOKEN='1',PYTORCH_ALLOC_CONF='expandable_segments:True')
        for phase in ('pilot','evaluation'):
            status['phase']=phase;status['updated_berlin']=now();write(root/'status.json',status);report(root,status)
            if phase=='pilot':
                command=[sys.executable,'-B',str(source_dir/'train_coffee_qlora.py'),
                    '--job',str(root),'--phase','pilot']
            else:
                command=[sys.executable,'-B',str(source_dir/'evaluate_coffee_qlora.py'),'--job',str(root)]
            with (root/f'{phase}.log').open('w') as stream:
                process=subprocess.Popen(command,env=env,cwd=PROJECT,stdout=stream,stderr=subprocess.STDOUT)
                status['child_pid']=process.pid
                while process.poll() is None:
                    status['updated_berlin']=now()
                    if phase=='pilot' and (root/'pilot/result.json').exists():status['pilot']=read(root/'pilot/result.json')
                    if phase=='evaluation' and (root/'evaluation/comparison.json').exists():status['comparison']=read(root/'evaluation/comparison.json')
                    write(root/'status.json',status);report(root,status);time.sleep(10)
            status['stages'][phase]={'exit_code':process.returncode}
            if process.returncode:raise RuntimeError(f'{phase} failed; inspect {phase}.log and phase result')
            if phase=='pilot':
                pilot=read(root/'pilot/result.json')
                if pilot['state']!='passed' or pilot['microsteps']!=450 or pilot['optimizer_steps']!=113:
                    raise RuntimeError('Pilot did not finish its fixed schedule')
                status['pilot']=pilot
            else:
                comparison=read(root/'evaluation/comparison.json')
                if comparison['state']!='completed' or not comparison['source_unchanged']:
                    raise RuntimeError('Evaluation incomplete or source integrity failed')
                status['comparison']=comparison
        status['state']='completed';status['phase']='finished'
    except Exception:
        status['state']='failed';status['exception']=traceback.format_exc();traceback.print_exc()
    finally:
        status['source_unchanged']=all(sha(source_dir/name)==value
            for name,value in initial['source_sha256'].items())
        status['dataset_json_unchanged']=all(sha(Path(name))==value for name,value in initial['dataset_sha256'].items())
        if not status['source_unchanged'] or not status['dataset_json_unchanged']:status['state']='failed'
        status['finished_berlin']=now();write(root/'status.json',status);report(root,status)
        with (PROJECT/'progress.md').open('a') as log:
            log.write(f"\n- [{now()}] Background coffee QLoRA pipeline finalized: {status['state']}, phase {status['phase']}. "
                f"Smoke/pilot/official controlled-comparison evidence: {root}/status.json; report "
                'reports/coffee_qlora_training_2026-12-18.md. First OOM attempt retained. '
                'No task improvement assumed from loss; no frozen baseline changes, commit or push.\n')
    return 0 if status['state']=='completed' else 1


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--job',type=Path,required=True)
    parser.add_argument('--source-dir',type=Path);parser.add_argument('--smoke-result',type=Path)
    parser.add_argument('--manifest',type=Path)
    a=parser.parse_args();sys.exit(supervise(a.job.resolve(),a.source_dir,a.smoke_result,a.manifest))
