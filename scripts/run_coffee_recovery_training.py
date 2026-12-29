#!/usr/bin/env python3
"""Fixed mixed-data adapter continuation and old/new official task comparison."""
import argparse
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback

from coffee_training_common import PROJECT,now,read,write,sha

PREVIOUS=PROJECT/'results/coffee_qlora_20261218T161457+0100'
ORIGINAL=PROJECT/'results/coffee_sft_pilot_20261218T114758+0100/dataset'
RECOVERY=PROJECT/'results/coffee_recovery_20261220T134500+0100/dataset'
LOADER=PROJECT/'results/coffee_loader_validation_20261218T160300+0100'
REPORT=PROJECT/'reports/coffee_recovery_training_2026-12-20.md'
ARMS=['hf_nf4_previous_adapter','hf_nf4_recovery_adapter']


def report(root,status):
    lines=['# Coffee recovery training — December 20, 2026','',
        f"Status: **{status['state']}**, phase **{status['phase']}**, updated {now()}.",'',
        'Continue the existing 450-example coffee adapter using one fixed pass over 703 '
        'training examples: the original450 plus253 independently verified recovery targets. '
        'The six recovery variants derive from two training starts; validation96 and '
        'development-test90 examples remain unchanged and excluded from optimizer updates.','',
        'Protocol declared before execution: pinned Qwen3-VL-8B-Instruct '
        '`0c351dd01ed87e9c1b53cbc748cba10e6187ff3b`; same NF4/BF16 runtime, rank8/alpha16 '
        'language-attention LoRA, frozen vision, full8192-token context, two-image convention, '
        'max451584 pixels, MLP chunks512 and CPU activation offload. Fresh optimizer, '
        'learning rate5e-5, microbatch1/accumulation4, seed20261220, one epoch703 examples '
        '(176 optimizer updates). No truncation, automatic budget changes or outcome-selected retries.','',
        'Gates: strict official Qwen loader validation; separate three-update training-only '
        'smoke including the longest input and recovery data; exact adapter reload and valid-action '
        'probes; full continuation starting AGAIN from the unchanged parent adapter, not the smoke '
        'checkpoint; original validation NLL before/after; then fresh old-versus-new adapter '
        'rollouts on the same three FloorPlan28 development tasks.','',
        'Recovery mistakes and their setup actions appear only in history. They never receive '
        'target loss. All supervised targets are successful recorded actions. Teacher audit state '
        'and future outcomes are not appended to inputs.','']
    for phase in ['loader','smoke','pilot']:
        p=root/phase/'result.json'
        if not p.exists():continue
        data=read(p)
        if phase=='loader':
            lines.append(f"Loader: **{data['state']}**, "
                f"{sum(s['validated'] for s in data.get('splits',{}).values())}/889 examples checked.\n")
        else:
            planned=3 if phase=='smoke' else 176
            lines.append(f"{phase}: **{data['state']}**, {data['microsteps']}/"
                f"{3 if phase=='smoke' else 703} examples, {data['optimizer_steps']}/{planned} optimizer updates.\n")
            m=data.get('last_metric')
            if m:lines.append(f"Last loss {m['loss']:.6f}; gradient norm {m['gradient_norm']:.6f}; "
                f"peak GPU allocated {m['gpu_peak_allocated_bytes']/1e9:.2f}GB.\n")
            if 'validation_nll_before' in data:
                lines.append(f"Validation action-token NLL: {data['validation_nll_before']:.6f} -> "
                    f"{data.get('validation_nll_after','pending')}.\n")
        if data.get('exception'):lines.extend(['Failure:','```',data['exception'][-2000:],'```',''])
    p=root/'evaluation/comparison.json'
    if p.exists():
        data=read(p)
        lines.extend(['| Condition | Previous adapter full success | Recovery adapter full success | Actions old/new |',
            '| --- | --- | --- | --- |'])
        for task in data['tasks']:
            old,new=[task.get(a,{}) for a in ARMS]
            lines.append(f"| {task['condition']} | {old.get('verified_full_success','pending')} | "
                f"{new.get('verified_full_success','pending')} | {old.get('steps','—')}/{new.get('steps','—')} |")
        lines.append('')
        if data.get('totals'):lines.append(f"Completed full-task totals: {data['totals']}.\n")
    lines.extend(['Full-task success, independently audited actual coffee consumption, matched '
        'initial images/poses and the original cleanup/storage goals determine task results. '
        'Both adapters use identical frozen official agent code, HF NF4 base, image processing, '
        'greedy action-only inference and task budgets. Teacher repair is disabled during model '
        'evaluation. Lower loss alone does not establish improved task performance. Three '
        'previously exposed development tasks do not establish unseen-environment generalization.','',
        f'Artifacts: `{root}`; live `status.json`, fixed `experiment_plan.json`, `pipeline_manifest.json`, '
        'dataset provenance, phase logs/results, `pilot/adapter`, and `evaluation/comparison.json`. '
        'Previous adapter, original datasets, pinned base and frozen baseline are preserved.',''])
    if status.get('exception'):lines.extend(['Supervisor error:','```',status['exception'],'```',''])
    text='\n'.join(lines)
    (root/'report.md').write_text(text);REPORT.write_text(text)


def run(root):
    plan=read(root/'experiment_plan.json');manifest=read(root/'pipeline_manifest.json')
    status=dict(state='running',phase='loader',pid=os.getpid(),started_berlin=now(),
        training_started=False,stages={})
    env=os.environ.copy();env.update(HOUSEHOLD_AGENT_PROJECT=str(PROJECT),
        PYTHONDONTWRITEBYTECODE='1',HF_HUB_OFFLINE='1',HF_HUB_DISABLE_IMPLICIT_TOKEN='1',
        TOKENIZERS_PARALLELISM='false',PYTORCH_ALLOC_CONF='expandable_segments:True')
    source=root/'source'
    commands={
        'loader':[sys.executable,'-B',str(source/'validate_coffee_training_loader.py'),
            '--run-dir',str(root/'loader'),'--dataset-dir',str(root/'dataset'),
            '--report-file',str(PROJECT/'reports/coffee_recovery_loader_validation_2026-12-20.md')],
        'smoke':[sys.executable,'-B',str(source/'train_coffee_qlora.py'),'--job',str(root),'--phase','smoke'],
        'pilot':[sys.executable,'-B',str(source/'train_coffee_qlora.py'),'--job',str(root),'--phase','pilot'],
        'evaluation':[sys.executable,'-B',str(source/'evaluate_coffee_qlora.py'),'--job',str(root)]}
    try:
        for phase,command in commands.items():
            status.update(phase=phase,updated_berlin=now(),phase_started_berlin=now())
            write(root/'status.json',status);report(root,status)
            with (PROJECT/'progress.md').open('a') as log:
                log.write(f"\n- [{now()}] Recovery training background pipeline entered {phase}; "
                    f"fixed703-example continuation/previous-vs-recovery comparison. Live {root}/status.json.\n")
            with (root/f'{phase}.log').open('w') as stream:
                process=subprocess.Popen(command,env=env,cwd=PROJECT,stdout=stream,stderr=subprocess.STDOUT)
                status['child_pid']=process.pid
                while process.poll() is None:
                    status['updated_berlin']=now()
                    p=root/phase/('comparison.json' if phase=='evaluation' else 'result.json')
                    if p.exists():
                        child=read(p)
                        if phase=='evaluation':status['comparison']=child
                        else:
                            status[phase]={k:child[k] for k in ['state','microsteps','optimizer_steps',
                                'planned_microsteps','last_metric','training_started','splits'] if k in child}
                            status['training_started']|=child.get('training_started',False)
                    write(root/'status.json',status);report(root,status);time.sleep(10)
            status['stages'][phase]={'exit_code':process.returncode}
            if process.returncode:raise RuntimeError(f'{phase} failed; preserved {phase}.log and result')
            if phase=='loader':
                result=read(root/'loader/result.json')
                if (result['state']!='passed' or result['splits']['train']['validated']!=703
                        or not result['datasets_unchanged'] or not result['upstream_unchanged']):
                    raise RuntimeError('Loader or data-integrity gate failed')
            elif phase in ['smoke','pilot']:
                result=read(root/phase/'result.json')
                expected=(3,3) if phase=='smoke' else (703,176)
                if (result['state']!='passed' or (result['microsteps'],result['optimizer_steps'])!=expected
                        or result['starting_adapter_sha256']!=plan['initial_adapter_sha256']):
                    raise RuntimeError('Fixed training/reload schedule did not pass')
            else:
                result=read(root/'evaluation/comparison.json')
                if (result['state']!='completed' or not result['source_unchanged'] or len(result['tasks'])!=3
                        or not all(t['matched_start'] for t in result['tasks'])):
                    raise RuntimeError('Controlled comparison incomplete or initial states differ')
                status['comparison']=result
        status.update(state='completed',phase='finished')
    except Exception:
        status.update(state='failed',exception=traceback.format_exc());traceback.print_exc()
    finally:
        checks={key:all(Path(path).is_file() and sha(path)==value for path,value in manifest[key].items())
            for key in ['source_sha256','dataset_sha256','preserved_input_sha256']}
        checks['experiment_plan_unchanged']=sha(root/'experiment_plan.json')==manifest['experiment_plan_sha256']
        status['integrity']=checks
        if not all(checks.values()):status['state']='failed'
        status['finished_berlin']=now();write(root/'status.json',status);report(root,status)
        totals=status.get('comparison',{}).get('totals','not available')
        with (PROJECT/'progress.md').open('a') as log:
            log.write(f"\n- [{now()}] Recovery adapter training pipeline finalized: {status['state']}, "
                f"phase {status['phase']}; fresh matched previous/recovery adapter task totals {totals}. "
                f"Integrity {checks}. Evidence {root}/status.json and reports/coffee_recovery_training_2026-12-20.md. "
                'Prior adapter/datasets/base/frozen baseline preserved. Fixed final checkpoint, no '
                'outcome-selected retry; task improvement assessed only from complete task comparisons.\n')
    return 0 if status['state']=='completed' else 1


def prepare_dataset(root):
    destination=root/'dataset';destination.mkdir()
    counts={};inputs={}
    for split in ['train','validation','development_test']:
        sources=[ORIGINAL]+([RECOVERY] if split=='train' else [])
        rows=[];provenance=[]
        for source in sources:
            samples=read(source/f'{split}.json');origins=read(source/f'{split}_provenance.json')
            assert len(samples)==len(origins)
            for sample,origin in zip(samples,origins):
                if source==RECOVERY:
                    assert origin['split']=='train' and origin['successful_target_after_observed_failure']
                for image in sample['image']:
                    src=source/image;digest=sha(src)
                    if src.stem!=digest:raise ValueError('Image differs from content-addressed name')
                    inputs[str(src)]=digest
                    target=destination/image;target.parent.mkdir(exist_ok=True,parents=True)
                    if not target.exists():shutil.copyfile(src,target)
                    if sha(target)!=digest:raise ValueError('Copied image integrity failed')
                rows.append(sample);provenance.append(dict(origin,training_source='recovery' if source==RECOVERY else 'original'))
            for p in [source/f'{split}.json',source/f'{split}_provenance.json']:inputs[str(p)]=sha(p)
        write(destination/f'{split}.json',rows);write(destination/f'{split}_provenance.json',provenance)
        counts[split]=len(rows)
    if counts!={'train':703,'validation':96,'development_test':90}:raise ValueError('Unexpected fixed split counts')
    write(destination/'summary.json',dict(counts=counts,original_train=450,recovery_train=253))
    return inputs


def launch(root):
    if read(PREVIOUS/'pilot/result.json')['state']!='passed':raise ValueError('Previous adapter training incomplete')
    if read(RECOVERY/'summary.json')['examples']!=253:raise ValueError('Recovery dataset incomplete')
    root.mkdir(exist_ok=False,parents=True)
    for target,source in [('checkpoint',PREVIOUS/'checkpoint'),('.venv',PREVIOUS/'.venv')]:
        (root/target).symlink_to(source,target_is_directory=True)
    verified=read(PREVIOUS/'checkpoint_verified.json')
    checkpoint_hashes={}
    for name,entry in verified['files'].items():
        path=PREVIOUS/'checkpoint'/name
        if path.stat().st_size!=entry['bytes'] or sha(path)!=entry['sha256']:
            raise ValueError('Pinned checkpoint shard differs from verified hash')
        checkpoint_hashes[str(path)]=entry['sha256']
    write(root/'checkpoint_verified.json',verified)
    shutil.copytree(PREVIOUS/'pilot/adapter',root/'starting_adapter')
    preserved=prepare_dataset(root)
    preserved.update(checkpoint_hashes)
    loader=root/'loader';loader.mkdir()
    for name in ['upstream','processor']:(loader/name).symlink_to(LOADER/name,target_is_directory=True)
    shutil.copyfile(LOADER/'download_manifest.json',loader/'download_manifest.json')
    source=root/'source';source.mkdir()
    for name in ['run_coffee_recovery_training.py','coffee_training_common.py','train_coffee_qlora.py',
            'evaluate_coffee_qlora.py','verify_coffee_teacher.py','validate_coffee_training_loader.py']:
        shutil.copyfile(PROJECT/'scripts'/name,source/name)
        (source/name).chmod(0o444)
    plan=copy.deepcopy(read(PREVIOUS/'experiment_plan.json'))
    for key in ['memory_retry','precision_recovery']:plan.pop(key,None)
    plan.update(created_berlin=now(),dataset=str(root/'dataset'),loader_validation=str(loader),
        initial_adapter=str(root/'starting_adapter'),comparison_adapter=str(root/'starting_adapter'),
        initial_adapter_sha256=sha(root/'starting_adapter/adapter_model.safetensors'),
        parent_experiment=str(PREVIOUS))
    plan['protocol'].update(learning_rate=5e-5,seed=20261220,smoke_optimizer_steps=3,
        smoke_train_indices=[450,0],pilot_epochs=1,planned_train_examples=703,
        planned_optimizer_steps=176,mixing='original450 + recovery253, one pass, no oversampling',
        selection='fixed final adapter; validation before/after, no checkpoint or hyperparameter selection')
    plan['evaluation'].update(arms=ARMS,comparison_scope='three previously exposed development tasks; '
        'same frozen official runner/HF NF4 runtime; previous450-example adapter versus continued mixed703-example adapter')
    plan['failure_policy']='preserve attempts and stop on failed loader/smoke/training/reload/evaluation; no automatic reduction or retry'
    write(root/'experiment_plan.json',plan);(root/'experiment_plan.json').chmod(0o444)
    for directory in [PREVIOUS/'pilot/adapter',root/'starting_adapter']:
        for p in directory.iterdir():
            if p.is_file():preserved[str(p)]=sha(p)
    preserved[str(PROJECT/'baselines/parser_feedback_v2/lock.json')]=sha(PROJECT/'baselines/parser_feedback_v2/lock.json')
    write(root/'pipeline_manifest.json',dict(created_berlin=now(),
        source_sha256={str(p):sha(p) for p in source.iterdir()},
        dataset_sha256={str(p):sha(p) for p in (root/'dataset').rglob('*') if p.is_file()},
        preserved_input_sha256=preserved,experiment_plan_sha256=sha(root/'experiment_plan.json')))
    (root/'pipeline_manifest.json').chmod(0o444)
    status=dict(state='starting',phase='loader',training_started=False)
    write(root/'status.json',status);report(root,status)
    env=os.environ.copy();env.update(HOUSEHOLD_AGENT_PROJECT=str(PROJECT),PYTHONDONTWRITEBYTECODE='1')
    with (root/'supervisor.log').open('w') as stream:
        process=subprocess.Popen([str(root/'.venv/bin/python'),'-B',str(source/'run_coffee_recovery_training.py'),
            '--run',str(root)],cwd=PROJECT,env=env,stdout=stream,stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,start_new_session=True)
    write(root/'launch.json',dict(pid=process.pid,started_berlin=now()))
    print(json.dumps(dict(pid=process.pid,job=str(root))))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--launch',type=Path);mode.add_argument('--run',type=Path)
    args=parser.parse_args()
    if args.run:sys.exit(run(args.run.resolve()))
    launch(args.launch.resolve())
