#!/usr/bin/env python3
"""One fixed, gated clean-empty correction experiment; preserve every outcome."""
import argparse
import copy
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback

from coffee_training_common import PROJECT,now,read,write,sha

LOADER=PROJECT/'results/coffee_loader_validation_20261218T160300+0100'
ORIGINAL=PROJECT/'results/coffee_qlora_20261218T161457+0100'
REPORT=PROJECT/'reports/coffee_balanced_recovery_2026-12-21.md'


def alive(pid):
    try:return Path(f'/proc/{pid}/stat').read_text().split(') ',1)[1][0]!='Z'
    except (OSError,IndexError):return False


def render(root,status):
    intent=read(root/'intent_plan.json')
    lines=['# Balanced coffee recovery correction — December 21, 2026','',
        f"Status: **{status['state']}**, phase **{status['phase']}**, updated {now()}.",'',
        'The prior recovery adapter passed dirty/prefilled coffee but regressed on clean-empty coffee. '
        'Offline audit confirmed identical inputs at the first differing decision and a missing live '
        'supervised clean-empty recovery branch. Dirty-recovery transfer is a hypothesis; cleanliness '
        'is not explicit in the frozen live text, and visual observability remains a limitation.','',
        'Fixed correction: four fresh clean-empty failed-DRINK teacher continuations in training kitchens '
        'FloorPlan7/12/13/14. Each must independently replay with actual coffee drinking, all cleanup/storage '
        'goals, the original action budget and only its declared rejection. No model evaluation states '
        'are relabeled or used to collect these demonstrations.','',
        'Training starts from the saved dirty-recovery adapter with a fresh optimizer, learning rate1e-5, '
        'seed20261221, one pass, microbatch1/accumulation4. Keep450 original examples; add first8 eligible '
        'post-error targets per clean episode through actual coffee DRINK, then the same number of dirty '
        'targets in fixed round-robin. This selects examples while retaining their full original prompts '
        'and ordered screenshots. Same pinned NF4/BF16 Qwen, frozen vision, LoRA8,8192 context and image '
        'settings, MLP512/CPU activation offload; no truncation or changed agent policy.','']
    p=root/'collection/status.json'
    if p.exists():
        data=read(p);results=data.get('results',[])
        lines.append(f"Collection: **{data['state']}**, {sum(x['state']=='accepted' for x in results)}/4 accepted; "
            f"{sum(x['state']=='rejected' for x in results)} rejected.\n")
    p=root/'dataset/summary.json'
    if p.exists():
        summary=read(p)
        lines.append('Dataset summary: `'+str({k:summary[k] for k in ['counts','clean_targets','dirty_targets']})+'`.\n')
    for phase in ['loader','smoke','pilot']:
        p=root/phase/'result.json'
        if not p.exists():continue
        data=read(p)
        if phase=='loader':lines.append(f"Loader: **{data['state']}**, "
            f"{sum(x['validated'] for x in data.get('splits',{}).values())} examples checked.\n")
        else:
            lines.append(f"{phase}: **{data['state']}**, {data['microsteps']}/"
                f"{data.get('planned_microsteps','pending')} examples, {data['optimizer_steps']} updates.\n")
            m=data.get('last_metric')
            if m:lines.append(f"Latest loss {m['loss']:.6f}; gradient {m['gradient_norm']:.6f}; "
                f"peak GPU allocated{m['gpu_peak_allocated_bytes']/1e9:.2f}GB.\n")
            if 'validation_nll_before' in data:lines.append(f"Validation NLL {data['validation_nll_before']:.6f} -> "
                f"{data.get('validation_nll_after','pending')}.\n")
        if data.get('exception'):lines.extend(['Failure:','```',data['exception'][-2000:],'```',''])
    p=root/'evaluation/comparison.json'
    if p.exists():
        data=read(p);arms=intent['arms']
        lines.extend(['| Task | Original adapter | Dirty-recovery adapter | Balanced candidate |',
            '| --- | --- | --- | --- |'])
        for task in data['tasks']:
            values=[str(task.get(arm,{}).get('verified_full_success','pending')) for arm in arms]
            lines.append('| '+task['episode']+' | '+' | '.join(values)+' |')
        lines.append('')
    p=root/'outcome.json'
    if p.exists():lines.extend(['Verified suite outcome: `'+str(read(p))+'`.',''])
    lines.extend(['Evaluation uses three saved adapters across six predeclared setups: the original '
        'FloorPlan28 trio, dirty19, empty26, prefilled3. Every arm receives matching initial PNG/pose, '
        'frozen official runner, action budgets and inference settings; full goals and actual coffee '
        'consumption are audited. FloorPlan19 supplied validation data and FloorPlan3 had prior inference '
        'exposure; this is an expanded development suite, not a clean unseen-environment benchmark.','',
        'One final checkpoint is evaluated; no outcome-selected retry, checkpoint search or automatic '
        'replacement of the saved adapters. Improvement requires all three original tasks and no aggregate '
        'additional-task decline relative to either anchor. Lower loss alone is not task improvement.','',
        f'Artifacts: `{root}`; immutable `intent_plan.json`, collection evidence, final '
        '`experiment_plan.json`, source/input manifests, phase results/logs, `pilot/adapter`, '
        '`evaluation/comparison.json` and `outcome.json`. Original adapters/datasets/base/frozen baseline '
        'remain preserved. The report and progress log finalize automatically.',''])
    if status.get('exception'):lines.extend(['Pipeline failure:','```',status['exception'],'```',''])
    text='\n'.join(lines);(root/'report.md').write_text(text);REPORT.write_text(text)


def monitor(root,status,phase,command,env):
    status.update(phase=phase,updated_berlin=now())
    write(root/'status.json',status);render(root,status)
    with (PROJECT/'progress.md').open('a') as log:
        log.write(f"\n- [{now()}] Balanced recovery pipeline entered {phase}; {root}/status.json.\n")
    with (root/f'{phase}.log').open('w') as stream:
        process=subprocess.Popen(command,cwd=PROJECT,env=env,stdout=stream,stderr=subprocess.STDOUT)
        status['child_pid']=process.pid
        while process.poll() is None:
            status['updated_berlin']=now()
            p=root/phase/('comparison.json' if phase=='evaluation' else 'result.json')
            if p.exists():
                child=read(p)
                status[phase]={k:child[k] for k in ['state','microsteps','optimizer_steps',
                    'planned_microsteps','last_metric','splits','training_started','totals'] if k in child}
                status['training_started']|=child.get('training_started',False)
            write(root/'status.json',status);render(root,status);time.sleep(10)
    status['stages'][phase]={'exit_code':process.returncode}
    if process.returncode:raise RuntimeError(f'{phase} failed; evidence retained in {phase}.log')


def build_training_inputs(root,intent):
    from coffee_balanced_dataset import prepare_dataset
    result=prepare_dataset(root/'dataset',root/'collection')
    if (result['selection']['window_limit']!=intent['max_recovery_targets_per_episode']
        or result['clean_targets']!=result['dirty_targets']):raise ValueError('Fixed target balance changed')
    parent=Path(intent['parent_experiment']);initial=root/'starting_adapter'
    plan=copy.deepcopy(read(parent/'experiment_plan.json'))
    plan.update(created_berlin=now(),dataset=str(root/'dataset'),loader_validation=str(root/'loader'),
        initial_adapter=str(initial),initial_adapter_sha256=sha(initial/'adapter_model.safetensors'),
        parent_experiment=str(parent))
    plan.pop('comparison_adapter',None)
    count=result['counts']['train']
    plan['protocol'].update(learning_rate=intent['learning_rate'],seed=intent['seed'],
        smoke_optimizer_steps=3,smoke_train_indices=[450,0],planned_train_examples=count,
        planned_optimizer_steps=math.ceil(count/4),gradient_accumulation=4,pilot_epochs=1,
        mixing=intent['training_rule'],selection=intent['selection'])
    paths={'original_adapter':str(root/'anchors/original_adapter'),
        'dirty_recovery_adapter':str(root/'anchors/dirty_recovery_adapter'),
        'balanced_adapter':str(root/'pilot/adapter')}
    plan['evaluation'].update(arms=intent['arms'],adapter_paths=paths,tasks=intent['evaluation_tasks'],
        paired_tasks=6,comparison_scope='six predeclared previously exposed development setups, three '
            'adapters, same frozen official HF NF4 runtime; no broad/unseen generalization claim')
    write(root/'experiment_plan.json',plan);(root/'experiment_plan.json').chmod(0o444)
    manifest=read(root/'preparation_manifest.json')
    manifest['preserved_input_sha256'].update(result['preserved_inputs'])
    manifest.update(dataset_sha256={str(p):sha(p) for p in (root/'dataset').rglob('*') if p.is_file()},
        experiment_plan_sha256=sha(root/'experiment_plan.json'))
    write(root/'pipeline_manifest.json',manifest);(root/'pipeline_manifest.json').chmod(0o444)
    return result,plan


def suite_outcome(comparison,arms):
    if comparison['state']!='completed' or len(comparison['tasks'])!=6:
        raise ValueError('All six matched tasks must finish')
    original=[t for t in comparison['tasks'] if t['episode'].startswith('original_')]
    extra=[t for t in comparison['tasks'] if t['episode'].startswith('extra_')]
    if len(original)!=3 or len(extra)!=3:raise ValueError('Wrong suite partition')
    totals=lambda tasks:{arm:sum(t[arm]['verified_full_success'] for t in tasks) for arm in arms}
    base,dirty,candidate=arms;old=totals(original);new=totals(extra)
    passed=old[candidate]==3 and all(new[candidate]>=new[a] for a in [base,dirty])
    return dict(original_three=old,additional_three=new,all_six=totals(comparison['tasks']),
        meets_predeclared_development_rule=passed,
        recommendation='candidate improved this fixed development suite; keep broad reliability unproven' if passed
            else 'keep saved adapters; candidate does not meet the predeclared improvement rule',
        scope='six development setups; no automatic adapter promotion or outcome-selected retry')


def run(root):
    intent=read(root/'intent_plan.json')
    status=dict(state='running',phase='collection',pid=os.getpid(),started_berlin=now(),
        training_started=False,stages={})
    env=os.environ.copy();env.update(HOUSEHOLD_AGENT_PROJECT=str(PROJECT),PYTHONDONTWRITEBYTECODE='1',
        HF_HUB_OFFLINE='1',HF_HUB_DISABLE_IMPLICIT_TOKEN='1',TOKENIZERS_PARALLELISM='false',
        PYTORCH_ALLOC_CONF='expandable_segments:True')
    source=root/'source'
    try:
        while True:
            collected=read(root/'collection/status.json')
            status.update(collection_state=collected['state'],updated_berlin=now())
            write(root/'status.json',status);render(root,status)
            if collected['state'] in ['completed','error']:break
            if not alive(read(root/'collection/launch.json')['pid']):raise RuntimeError('Collector stopped without terminal status')
            time.sleep(10)
        if collected['state']!='completed' or len(collected['results'])!=4 or not all(x['state']=='accepted' for x in collected['results']):
            raise RuntimeError('All four fixed clean-empty recordings must verify; no replacements/retries')
        data,plan=build_training_inputs(root,intent)
        for path,entry in read(ORIGINAL/'checkpoint_verified.json')['files'].items():
            p=ORIGINAL/'checkpoint'/path
            if p.stat().st_size!=entry['bytes'] or sha(p)!=entry['sha256']:
                raise RuntimeError('Pinned checkpoint shard integrity failed')
        monitor(root,status,'loader',[sys.executable,'-B',str(source/'validate_coffee_training_loader.py'),
            '--run-dir',str(root/'loader'),'--dataset-dir',str(root/'dataset'),
            '--report-file',str(PROJECT/'reports/coffee_balanced_loader_validation_2026-12-21.md')],env)
        loaded=read(root/'loader/result.json')
        if (loaded['state']!='passed' or not loaded['datasets_unchanged'] or not loaded['upstream_unchanged']
            or {k:v['validated'] for k,v in loaded['splits'].items()}!=data['counts']):raise RuntimeError('Strict loader gate failed')
        for phase in ['smoke','pilot']:
            monitor(root,status,phase,[sys.executable,'-B',str(source/'train_coffee_qlora.py'),
                '--job',str(root),'--phase',phase],env)
            trained=read(root/phase/'result.json')
            expected=(3,3) if phase=='smoke' else (data['counts']['train'],plan['protocol']['planned_optimizer_steps'])
            if (trained['state']!='passed' or (trained['microsteps'],trained['optimizer_steps'])!=expected
                or trained['starting_adapter_sha256']!=plan['initial_adapter_sha256']):raise RuntimeError('Training/reload gate failed')
        monitor(root,status,'evaluation',[sys.executable,'-B',str(source/'evaluate_coffee_qlora.py'),'--job',str(root)],env)
        comparison=read(root/'evaluation/comparison.json')
        if not comparison['source_unchanged'] or not all(t['matched_start'] for t in comparison['tasks']):
            raise RuntimeError('Evaluation source/initial-state integrity failed')
        outcome=suite_outcome(comparison,intent['arms']);write(root/'outcome.json',outcome)
        status.update(state='completed',phase='finished',outcome=outcome)
    except Exception:
        status.update(state='failed',exception=traceback.format_exc());traceback.print_exc()
    finally:
        manifest=read(root/('pipeline_manifest.json' if (root/'pipeline_manifest.json').exists() else 'preparation_manifest.json'))
        checks={key:all(Path(path).is_file() and sha(path)==value for path,value in manifest[key].items())
            for key in ['source_sha256','preserved_input_sha256']}
        checks['intent_unchanged']=sha(root/'intent_plan.json')==manifest['intent_plan_sha256']
        if 'dataset_sha256' in manifest:
            checks['dataset_unchanged']=all(sha(path)==value for path,value in manifest['dataset_sha256'].items())
            checks['experiment_plan_unchanged']=sha(root/'experiment_plan.json')==manifest['experiment_plan_sha256']
        status['integrity']=checks
        if not all(checks.values()):status['state']='failed'
        status['finished_berlin']=now();write(root/'status.json',status);render(root,status)
        with (PROJECT/'progress.md').open('a') as log:
            log.write(f"\n- [{now()}] Balanced recovery pipeline finalized {status['state']}, phase{status['phase']}; "
                f"outcome {status.get('outcome','not available')}; integrity{checks}. "
                f"Report reports/coffee_balanced_recovery_2026-12-21.md; {root}/status.json. "
                'All attempts preserved; no automatic replacement/retry or broad improvement claim.\n')
    return 0 if status['state']=='completed' else 1


def adopt(root):
    intent=read(root/'intent_plan.json')
    if (root/'source').exists():raise ValueError('Refusing to overwrite an existing pipeline snapshot')
    source=root/'source';source.mkdir()
    for name in ['run_coffee_balanced_recovery.py','coffee_balanced_dataset.py','coffee_training_common.py',
        'train_coffee_qlora.py','evaluate_coffee_qlora.py','verify_coffee_teacher.py','validate_coffee_training_loader.py',
        'coffee_recovery.py','export_coffee_sft.py','run_coffee_teacher_repair.py']:
        shutil.copyfile(PROJECT/'scripts'/name,source/name);(source/name).chmod(0o444)
    for target,src in [('checkpoint',ORIGINAL/'checkpoint'),('.venv',ORIGINAL/'.venv')]:
        (root/target).symlink_to(src,target_is_directory=True)
    preserved=dict(intent['preserved_task_sources'])
    for target,src in [('anchors/original_adapter',ORIGINAL/'pilot/adapter'),
        ('anchors/dirty_recovery_adapter',Path(intent['parent_experiment'])/'pilot/adapter'),
        ('starting_adapter',Path(intent['parent_experiment'])/'pilot/adapter')]:
        shutil.copytree(src,root/target)
        for p in src.iterdir():
            if p.is_file():preserved[str(p)]=sha(p)
        for p in (root/target).iterdir():
            if p.is_file():preserved[str(p)]=sha(p)
    loader=root/'loader';loader.mkdir()
    for name in ['upstream','processor']:(loader/name).symlink_to(LOADER/name,target_is_directory=True)
    shutil.copyfile(LOADER/'download_manifest.json',loader/'download_manifest.json')
    for p in (root/'evaluation_tasks').rglob('plan.json'):preserved[str(p)]=sha(p)
    for name,entry in read(ORIGINAL/'checkpoint_verified.json')['files'].items():
        preserved[str(ORIGINAL/'checkpoint'/name)]=entry['sha256']
    preserved[str(PROJECT/'baselines/parser_feedback_v2/lock.json')]=sha(PROJECT/'baselines/parser_feedback_v2/lock.json')
    preserved[str(root/'collection/collection_plan.json')]=sha(root/'collection/collection_plan.json')
    write(root/'preparation_manifest.json',dict(created_berlin=now(),
        source_sha256={str(p):sha(p) for p in source.iterdir()},preserved_input_sha256=preserved,
        intent_plan_sha256=sha(root/'intent_plan.json')))
    (root/'preparation_manifest.json').chmod(0o444)
    env=os.environ.copy();env.update(HOUSEHOLD_AGENT_PROJECT=str(PROJECT),PYTHONDONTWRITEBYTECODE='1')
    with (root/'supervisor.log').open('w') as stream:
        process=subprocess.Popen([str(root/'.venv/bin/python'),'-B',str(source/'run_coffee_balanced_recovery.py'),
            '--run',str(root)],cwd=PROJECT,env=env,stdout=stream,stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,start_new_session=True)
    write(root/'launch.json',dict(pid=process.pid,started_berlin=now()))
    print({'pid':process.pid,'job':str(root)})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--adopt',type=Path);mode.add_argument('--run',type=Path)
    args=parser.parse_args()
    if args.run:sys.exit(run(args.run.resolve()))
    adopt(args.adopt.resolve())
