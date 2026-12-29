#!/usr/bin/env python3
"""Same-weight official-runner ablation of explicit observed coffee state."""
import argparse
import copy
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback

from coffee_training_common import PROJECT,now,read,write,sha

PARENT=PROJECT/'results/coffee_balanced_recovery_20261221T133805+0100'
BASE=PROJECT/'results/coffee_qlora_20261218T161457+0100'
REPORT=PROJECT/'reports/coffee_observed_state_fix_2026-12-22.md'
ARMS=['observed_state','frozen_v2']


def alive(pid):
    try:return Path(f'/proc/{pid}/stat').read_text().split(') ',1)[1][0]!='Z'
    except (OSError,IndexError):return False


def render(root,status):
    lines=['# Coffee observed-state fix — December 22, 2026','',
        f"Status: **{status['state']}**, phase **{status['phase']}**, updated {now()}.",'',
        'The balanced model cleans a dirty mug but may store it before coffee is brewed/drunk. '
        'Raw traces contain a dirty-mug observation omitted from the actual model prompt. '
        'The existing live text also lacks explicit successful-coffee/after-drink-clean facts. '
        'Images and complete history still provide information, so this is a concrete omission '
        'and a testable hypothesis, not a proven sole cause.','',
        'Controlled intervention: the same saved balanced adapter in both arms. frozen_v2 uses '
        'the immutable reference interface; observed_state adds current visible/held object '
        'properties, stale last-observed facts clearly marked, and episode-local confirmed '
        'coffee-consumption/post-drink-clean facts. It reads no hidden locations or teacher goals, '
        'executes/selects no action, and changes no budgets or final success conditions. '
        'Visible/held simulator semantic properties extend the observation interface; this '
        'is an agent-context diagnostic, not new model training or a vision-only benchmark.','',
        'Primary test: three original FloorPlan28 conditions, same initial PNG/pose, alternating '
        'arm order, exact official runner, actual-coffee audit and original full cleanup/storage '
        'goals. If observed_state passes all3, automatically test the three predeclared additional '
        'setups19/26/3. Additional mismatched starts are recorded/excluded under the declared policy; '
        'primary starts remain strict. No outcome-selected retries or replacement tasks.','',
        'Model weights, processor/resize, greedy action-only decoding and source baseline are '
        'fixed. No optimizer update or new teacher demonstration is run.','']
    for label,job in [('Primary',root),('Additional',root/'expanded')]:
        p=job/'evaluation/comparison.json'
        if not p.exists():continue
        data=read(p)
        lines.extend([f'## {label} comparison','',
            '| Task | Observed state | Frozen v2 | Matched starts |',
            '| --- | --- | --- | --- |'])
        for task in data['tasks']:
            values=[str(task.get(a,{}).get('verified_full_success','pending')) for a in ARMS]
            lines.append('| '+task['episode']+' | '+' | '.join(values)+' | '+str(task.get('matched_start','pending'))+' |')
        lines.append('')
    if status.get('outcome'):lines.extend(['Outcome: `'+str(status['outcome'])+'`.',''])
    if status.get('exception'):lines.extend(['Failure:','```',status['exception'],'```',''])
    lines.extend([f'Artifacts: `{root}`; immutable primary/expanded plans, module/patch/source hashes, '
        'per-job runtime diffs, full prompt/state/action traces, comparison and outcome JSON. '
        'This fixed development experiment does not establish broad or unseen-task reliability.',''])
    text='\n'.join(lines);(root/'report.md').write_text(text);REPORT.write_text(text)


def evaluate_phase(root,job,phase,status,env):
    status.update(phase=phase,updated_berlin=now())
    write(root/'status.json',status);render(root,status)
    with (PROJECT/'progress.md').open('a') as log:
        log.write(f"\n- [{now()}] Observed-state fix entered {phase}; {root}/status.json. Same weights, no training.\n")
    command=[sys.executable,'-B',str(root/'source/evaluate_coffee_qlora.py'),'--job',str(job)]
    with (root/f'{phase}.log').open('w') as stream:
        process=subprocess.Popen(command,cwd=PROJECT,env=env,stdout=stream,stderr=subprocess.STDOUT)
        status['child_pid']=process.pid
        while process.poll() is None:
            status['updated_berlin']=now();write(root/'status.json',status);render(root,status);time.sleep(10)
    if process.returncode:raise RuntimeError(f'{phase} failed; preserve {phase}.log and raw episodes')
    comparison=read(job/'evaluation/comparison.json')
    if comparison['state']!='completed' or not comparison['source_unchanged'] or len(comparison['tasks'])!=3:
        raise RuntimeError('Evaluation did not complete all fixed tasks with source integrity')
    return comparison


def primary_gate(comparison):
    return (comparison['state']=='completed' and len(comparison['tasks'])==3
        and all(t['matched_start'] and t['observed_state']['verified_full_success'] for t in comparison['tasks']))


def run(root):
    status=dict(state='running',phase='waiting_for_gpu',pid=os.getpid(),started_berlin=now(),new_optimizer_updates=0)
    manifest=read(root/'manifest.json')
    env=os.environ.copy();env.update(HOUSEHOLD_AGENT_PROJECT=str(PROJECT),PYTHONDONTWRITEBYTECODE='1',
        HF_HUB_OFFLINE='1',HF_HUB_DISABLE_IMPLICIT_TOKEN='1',TOKENIZERS_PARALLELISM='false')
    try:
        while True:
            prior=read(PARENT/'status.json')
            if prior['state']!='running':break
            if not alive(prior['pid']):raise RuntimeError('Previous evaluation stopped without terminal status')
            status['updated_berlin']=now();write(root/'status.json',status);render(root,status);time.sleep(10)
        primary=evaluate_phase(root,root,'primary',status,env)
        outcome=dict(primary_totals=primary['totals'],primary_starts_matched=primary['all_starts_matched'],
            primary_fix_verified=primary_gate(primary),new_optimizer_updates=0)
        if outcome['primary_fix_verified']:
            extra=evaluate_phase(root,root/'expanded','additional',status,env)
            outcome.update(additional_matched_totals=extra['matched_totals'],additional_matched_tasks=extra['matched_task_count'],
                additional_unmatched_tasks=extra['unmatched_tasks'],
                additional_no_net_regression=extra['matched_totals']['observed_state']>=extra['matched_totals']['frozen_v2'])
            outcome['all_six_starts_matched']=extra['all_starts_matched']
            outcome['meets_fixed_development_rule']=extra['all_starts_matched'] and outcome['additional_no_net_regression']
        else:
            outcome.update(additional_skipped='Primary3/3 gate did not pass; no further model runs',
                meets_fixed_development_rule=False)
        outcome['interpretation']=('Observed-state agent passes the fixed development rule; broad reliability unproven'
            if outcome['meets_fixed_development_rule'] else 'No verified overall fix under the fixed rule; preserve diagnostic traces')
        write(root/'outcome.json',outcome);status.update(state='completed',phase='finished',outcome=outcome)
    except Exception:
        status.update(state='failed',exception=traceback.format_exc());traceback.print_exc()
    finally:
        checks={key:all(Path(path).is_file() and sha(path)==value for path,value in manifest[key].items())
            for key in ['source_sha256','preserved_input_sha256']}
        status['integrity']=checks
        if not all(checks.values()):status['state']='failed'
        status['finished_berlin']=now();write(root/'status.json',status);render(root,status)
        with (PROJECT/'progress.md').open('a') as log:
            log.write(f"\n- [{now()}] Observed-state fix experiment finalized{status['state']}; "
                f"outcome{status.get('outcome','unavailable')}; integrity{checks}. "
                f"{root}/status.json; report reports/coffee_observed_state_fix_2026-12-22.md. "
                'Same adapter in both arms, zero training updates, no scripted actions or relaxed goals.\n')
    return 0 if status['state']=='completed' else 1


def launch(root):
    training=read(PARENT/'pilot/result.json')
    if training['state']!='passed' or sha(PARENT/'pilot/adapter/adapter_model.safetensors')!=training['adapter_sha256']:
        raise ValueError('Saved balanced adapter integrity failed')
    root.mkdir(exist_ok=False,parents=True)
    for target,source in [('checkpoint',BASE/'checkpoint'),('.venv',BASE/'.venv')]:
        (root/target).symlink_to(source,target_is_directory=True)
    preserved={}
    for arm in ARMS:
        shutil.copytree(PARENT/'pilot/adapter',root/'adapters'/arm)
        for p in (root/'adapters'/arm).iterdir():
            if p.is_file():preserved[str(p)]=sha(p)
    source=root/'source';source.mkdir()
    for name in ['run_coffee_state_fix.py','coffee_training_common.py','evaluate_coffee_qlora.py',
        'verify_coffee_teacher.py','coffee_state_patch.py']:
        shutil.copyfile(PROJECT/'scripts'/name,source/name)
    shutil.copyfile(PROJECT/'interventions/coffee_task_state.py',source/'coffee_task_state.py')
    for p in source.iterdir():p.chmod(0o444)
    plan=copy.deepcopy(read(PARENT/'experiment_plan.json'))
    plan.pop('comparison_adapter',None)
    plan.update(created_berlin=now(),scope='inference-only observation-interface ablation',
        weights_sha256=training['adapter_sha256'],weights_source=str(PARENT/'pilot/adapter'))
    tasks=[]
    for task in plan['evaluation']['tasks']:
        src=Path(task['reference_plan']);data=read(src)
        dst=root/'task_refs'/task['id']/data['name']/'plan.json';dst.parent.mkdir(parents=True)
        shutil.copyfile(src,dst);dst.chmod(0o444)
        tasks.append(dict(task,reference_plan=str(dst),reference_sha256=sha(dst)))
        preserved[str(src)]=sha(src);preserved[str(dst)]=sha(dst)
    plan['evaluation'].update(arms=ARMS,adapter_paths={a:str(root/'adapters'/a) for a in ARMS},
        runtime_variants={'observed_state':'coffee_observed_state','frozen_v2':'frozen_v2'},
        tasks=[t for t in tasks if t['id'].startswith('original_')],paired_tasks=3,start_mismatch_policy='strict',
        comparison_scope='same balanced adapter, observed visible/held state plus verified phase vs frozen v2 prompt;3 development tasks')
    write(root/'experiment_plan.json',plan);(root/'experiment_plan.json').chmod(0o444)
    expanded=root/'expanded';expanded.mkdir();(expanded/'checkpoint').symlink_to(BASE/'checkpoint',target_is_directory=True)
    extra=copy.deepcopy(plan);extra['evaluation'].update(tasks=[t for t in tasks if t['id'].startswith('extra_')],
        start_mismatch_policy='record_and_exclude',comparison_scope='predeclared conditional3 additional development tasks; mismatched starts excluded')
    write(expanded/'experiment_plan.json',extra);(expanded/'experiment_plan.json').chmod(0o444)
    for p in [PARENT/'pilot/adapter/adapter_model.safetensors',root/'experiment_plan.json',expanded/'experiment_plan.json',
        PROJECT/'baselines/parser_feedback_v2/lock.json']:
        preserved[str(p)]=sha(p)
    write(root/'manifest.json',dict(created_berlin=now(),source_sha256={str(p):sha(p) for p in source.iterdir()},
        preserved_input_sha256=preserved))
    (root/'manifest.json').chmod(0o444)
    status=dict(state='starting',phase='waiting_for_gpu',new_optimizer_updates=0)
    write(root/'status.json',status);render(root,status)
    env=os.environ.copy();env.update(HOUSEHOLD_AGENT_PROJECT=str(PROJECT),PYTHONDONTWRITEBYTECODE='1')
    with (root/'supervisor.log').open('w') as stream:
        process=subprocess.Popen([str(root/'.venv/bin/python'),'-B',str(source/'run_coffee_state_fix.py'),
            '--job',str(root),'--run'],cwd=PROJECT,env=env,stdout=stream,stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,start_new_session=True)
    write(root/'launch.json',dict(pid=process.pid,started_berlin=now()))
    print({'pid':process.pid,'job':str(root)})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--job',type=Path,required=True)
    parser.add_argument('--run',action='store_true');args=parser.parse_args()
    if args.run:sys.exit(run(args.job.resolve()))
    launch(args.job.resolve())
