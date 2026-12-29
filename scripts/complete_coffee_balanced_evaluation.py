#!/usr/bin/env python3
"""Preserve 15 completed rollouts and finish only the remaining declared task."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback

from coffee_training_common import PROJECT,now,read,write,sha

REPORT=PROJECT/'reports/coffee_balanced_recovery_2026-12-21.md'
ARMS=['original_adapter','dirty_recovery_adapter','balanced_adapter']


def report(root,status):
    training=read(root/'pilot/result.json')
    comparison=read(root/'evaluation/comparison.json')
    lines=['# Balanced coffee recovery — evaluation completion','',
        f"Status: **{status['state']}**, phase **{status['phase']}**, updated {now()}.",'',
        'Training passed496/496 examples and124/124 optimizer updates, with exact adapter save/reload '
        'and valid-action probes. Validation NLL0.099433 ->0.092118. The four clean-empty teacher '
        'demonstrations passed full independent replay; the fixed training mix retained450 original '
        'examples plus23 clean and23 dirty early recovery targets.','',
        'The original evaluation stopped after15 completed rollouts because extra_empty_26 had different '
        'initial pixels in the balanced arm. All recorded initial agent/object metadata matched; '
        '247239 of3145728 RGB channel values differed by at most1. This actual image difference remains '
        'excluded under the strict matching requirement. No pixel tolerance or score acceptance was relaxed.','',
        'Completion reuses every completed episode, including failures, and runs only the three '
        'remaining prefilled-FloorPlan3 episodes. No optimizer updates, outcome-selected retries or '
        'replacement task are introduced. Original failure/status/logs are preserved under '
        '`before_evaluation_completion`.','',
        '| Setup | Original adapter | Dirty-recovery adapter | Balanced adapter | Initial starts matched |',
        '| --- | --- | --- | --- | --- |']
    for row in comparison['tasks']:
        values=[str(row.get(a,{}).get('verified_full_success','pending')) for a in ARMS]
        lines.append('| '+row['episode']+' | '+' | '.join(values)+' | '+str(row.get('matched_start','pending'))+' |')
    lines.extend(['','The original three-task result is2/3 for every adapter: balanced restores the empty '
        'task but fails dirty28; prefilled28 remains successful. Balanced also passes dirty19, where '
        'both anchors fail the full task. The complete strict six-task comparison is invalid while '
        'any setup is unmatched. Full-task passes require actual coffee and all cleanup/storage goals.',''])
    if status.get('outcome'):lines.extend(['Completion outcome: `'+str(status['outcome'])+'`.',''])
    if status.get('exception'):lines.extend(['Completion error:','```',status['exception'],'```',''])
    lines.extend([f'Artifacts: `{root}`; `evaluation/comparison.json`, `evaluation_completion_manifest.json`, '
        '`evaluation_completion.log`, `status.json`, `outcome.json`, and preserved earlier evidence. '
        'The suite contains previously exposed development setups; no broad/unseen reliability claim follows.',''])
    text='\n'.join(lines);(root/'report.md').write_text(text);REPORT.write_text(text)


def run(root):
    manifest=read(root/'evaluation_completion_manifest.json')
    status=dict(state='running',phase='evaluation_completion',pid=os.getpid(),started_berlin=now(),
        previous_pipeline_failed=True,new_optimizer_updates=0)
    source=root/'source_evaluation_completion'
    env=os.environ.copy();env.update(HOUSEHOLD_AGENT_PROJECT=str(PROJECT),PYTHONDONTWRITEBYTECODE='1',
        HF_HUB_OFFLINE='1',HF_HUB_DISABLE_IMPLICIT_TOKEN='1',TOKENIZERS_PARALLELISM='false')
    try:
        with (root/'evaluation_completion.log').open('w') as stream:
            process=subprocess.Popen([sys.executable,'-B',str(source/'evaluate_coffee_qlora.py'),
                '--job',str(root),'--resume','--record-start-mismatches'],cwd=PROJECT,env=env,
                stdout=stream,stderr=subprocess.STDOUT)
            status['child_pid']=process.pid
            while process.poll() is None:
                status['updated_berlin']=now();write(root/'status.json',status);report(root,status);time.sleep(10)
        if process.returncode:raise RuntimeError('Evaluation completion failed; preserved log and episodes')
        comparison=read(root/'evaluation/comparison.json')
        if comparison['state']!='completed' or len(comparison['tasks'])!=6 or not comparison['source_unchanged']:
            raise RuntimeError('Not all declared evaluation tasks completed with source integrity')
        total_rollouts=sum(len(row.get('reused_completed_arms',[])) for row in comparison['tasks'])
        if total_rollouts!=15:raise RuntimeError('Expected exactly15 previously completed arms to be reused')
        original=[row for row in comparison['tasks'] if row['episode'].startswith('original_')]
        outcome=dict(original_three={a:sum(t[a]['verified_full_success'] for t in original) for a in ARMS},
            matched_task_count=comparison['matched_task_count'],matched_totals=comparison['matched_totals'],
            unmatched_tasks=comparison['unmatched_tasks'],strict_six_task_comparison_valid=comparison['all_starts_matched'],
            meets_predeclared_development_rule=False,reused_completed_rollouts=15,new_rollouts=3,
            new_optimizer_updates=0,
            recommendation='Keep saved adapters; candidate still fails original dirty task and does not meet the improvement rule')
        write(root/'outcome.json',outcome)
        status.update(state='completed_with_unmatched_starts' if outcome['unmatched_tasks'] else 'completed',
            phase='finished',outcome=outcome)
    except Exception:
        status.update(state='failed',exception=traceback.format_exc());traceback.print_exc()
    finally:
        checks={key:all(Path(path).is_file() and sha(path)==value for path,value in manifest[key].items())
            for key in ['source_sha256','preserved_episode_sha256','preserved_adapter_and_plan_sha256']}
        status['completion_integrity']=checks
        if not all(checks.values()):status['state']='failed'
        status['finished_berlin']=now();write(root/'status.json',status);report(root,status)
        with (PROJECT/'progress.md').open('a') as log:
            log.write(f"\n- [{now()}] Balanced evaluation completion finalized {status['state']}. "
                f"Outcome{status.get('outcome','unavailable')}; completion integrity{checks}. "
                f"{root}/status.json; report reports/coffee_balanced_recovery_2026-12-21.md. "
                'Original initial-image mismatch remains disclosed/excluded; no tolerance relaxation, '
                'retraining or completed-episode rerun.\n')
    return 0 if status['state'].startswith('completed') else 1


def launch(root):
    prior=read(root/'status.json')
    if prior['state']!='failed' or prior['phase']!='evaluation':raise ValueError('Expected the preserved evaluation-stage stop')
    backup=root/'before_evaluation_completion';backup.mkdir(exist_ok=False)
    for relative in ['status.json','report.md','supervisor.log','evaluation.log','evaluation/comparison.json',
        'evaluation/server.log','evaluation/server_ready.json']:
        p=root/relative
        if p.exists():
            dest=backup/relative;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
    shutil.copyfile(REPORT,backup/'project_report.md')
    source=root/'source_evaluation_completion';source.mkdir(exist_ok=False)
    for name in ['complete_coffee_balanced_evaluation.py','evaluate_coffee_qlora.py']:
        shutil.copyfile(PROJECT/'scripts'/name,source/name)
    for name in ['coffee_training_common.py','verify_coffee_teacher.py']:
        shutil.copyfile(root/'source'/name,source/name)
    for p in source.iterdir():p.chmod(0o444)
    episodes={};preserved={}
    comparison=read(root/'evaluation/comparison.json')
    for task in comparison['tasks']:
        for arm in ARMS:
            job=root/'evaluation'/f"{task['episode']}_{arm}"
            if read(job/'audit.json')['status']!='complete':raise ValueError('Refusing to overwrite an incomplete rollout')
            for p in [job/'audit.json',job/'config.json',*(job/'Test').rglob('*')]:
                if p.is_file():episodes[str(p)]=sha(p)
    if len(comparison['tasks'])!=5:raise ValueError('Expected five fully executed task triplets')
    for p in [root/'experiment_plan.json',root/'intent_plan.json',root/'pilot/result.json',
        *(root/'pilot/adapter').iterdir(),*(root/'anchors').rglob('*')]:
        if p.is_file():preserved[str(p)]=sha(p)
    write(root/'evaluation_completion_manifest.json',dict(created_berlin=now(),
        source_sha256={str(p):sha(p) for p in source.iterdir()},preserved_episode_sha256=episodes,
        preserved_adapter_and_plan_sha256=preserved))
    (root/'evaluation_completion_manifest.json').chmod(0o444)
    env=os.environ.copy();env.update(HOUSEHOLD_AGENT_PROJECT=str(PROJECT),PYTHONDONTWRITEBYTECODE='1')
    with (root/'evaluation_completion_supervisor.log').open('w') as stream:
        process=subprocess.Popen([str(root/'.venv/bin/python'),'-B',str(source/'complete_coffee_balanced_evaluation.py'),
            '--job',str(root),'--run'],cwd=PROJECT,env=env,stdout=stream,stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,start_new_session=True)
    write(root/'evaluation_completion_launch.json',dict(pid=process.pid,started_berlin=now()))
    print({'pid':process.pid,'job':str(root),'new_rollouts':3,'reused_rollouts':15})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--job',type=Path,required=True)
    parser.add_argument('--run',action='store_true');args=parser.parse_args()
    if args.run:sys.exit(run(args.job.resolve()))
    launch(args.job.resolve())
