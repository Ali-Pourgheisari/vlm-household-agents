#!/usr/bin/env python3
"""Frozen, single-change four-task evaluation; no training or default adoption."""
import argparse
import copy
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
import traceback
from coffee_training_common import PROJECT, now, read, write, sha

PREVIOUS=PROJECT/'results/coffee_goal_recovery_20261225T142613+0100'
BASE=PROJECT/'results/coffee_qlora_20261218T161457+0100'
ARMS=('current_runtime','candidate_availability')
TASKS=('original_16','extra_dirty_19','heldout_empty_9','heldout_prefilled_16')
REPORT=PROJECT/'reports/coffee_candidate_availability_2026-12-26.md'
SHARED=('coffee_state_patch.py','coffee_training_common.py','verify_coffee_teacher.py',
        'coffee_scene_cache.py','coffee_scene_setup.py','coffee_placement_guard.py',
        'coffee_replay_state.py','evaluate_coffee_qlora.py','coffee_start_matching.py')


def alive(pid):
    p=Path('/proc')/str(pid)/'stat'
    return isinstance(pid,int) and p.exists() and p.read_text().split(') ',1)[1][0]!='Z'


def integrity(root):
    m=read(root/'manifest.json')
    return {k:all(Path(p).is_file() and sha(p)==h for p,h in m[k].items())
            for k in ('source_sha256','input_sha256')}


def persist(root,status):
    status['updated_berlin']=now();write(root/'status.json',status)
    lines=['# Coffee candidate availability — 2026-12-26','',
        f"Status: **{status['state']}**; phase **{status['phase']}**; updated {now()}.",'',
        'Single change on retained runtime/weights: remove a cached target type only after an exact '
        'plain-FIND no-candidate error; restore on fresh visible/held evidence. The offered types '
        'and current parser whitelist agree. Visibility/compatibility/occupied-hand failures do not '
        'exclude a type. No new goal/state paragraphs, automatic replacement action or hidden retry.', '',
        'All eight rollouts use the official action loop, original references/seeds, limits, same '
        'placement guard/scene setup and approved start matching. Four cases: dirty28, dirty19, '
        'corrected empty9 and prefilled16. These are exposed development cases.', '',
        'Acceptance remains all4starts matched, all3problem cases pass, at least1gain, '
        'zero lost current successes and source/input/request/action audit integrity. '
        'One declared comparison only; failed outcomes preserved. No default adoption or training.', '']
    p=root/'evaluation/comparison.json'
    if p.exists():
        lines+=['| Task | Current runtime | Candidate availability | Start matched |','| --- | --- | --- | --- |']
        for row in read(p).get('tasks',[]):
            lines.append('| '+row['episode']+' | '+' | '.join(str(row.get(a,{}).get('verified_full_success','pending')) for a in ARMS)+' | '+str(row.get('matched_start','pending'))+' |')
        lines.append('')
    for key in ('outcome','context_audit','integrity','exception'):
        if key in status:lines += [f'{key}: `{status[key]}`','']
    lines += [f'Artifacts: `{root}`. Offline findings: reports/coffee_failure_analysis_2026-12-26.md.','']
    text='\n'.join(lines);(root/'report.md').write_text(text);REPORT.write_text(text)


def outcome(c):
    if c['state']!='completed' or c['source_unchanged'] is not True or [r['episode'] for r in c['tasks']]!=list(TASKS):
        raise ValueError('Incomplete fixed comparison or failed baseline integrity')
    matched=[r for r in c['tasks'] if r['matched_start']]
    gains=[r['episode'] for r in matched if not r[ARMS[0]]['verified_full_success'] and r[ARMS[1]]['verified_full_success']]
    losses=[r['episode'] for r in matched if r[ARMS[0]]['verified_full_success'] and not r[ARMS[1]]['verified_full_success']]
    fixed=all(r[ARMS[1]]['verified_full_success'] for r in c['tasks'][:3])
    accepted=len(matched)==4 and fixed and bool(gains) and not losses
    return dict(meets_fixed_rule=accepted,matched_task_count=len(matched),
        matched_totals={a:sum(r[a]['verified_full_success'] for r in matched) for a in ARMS},
        gains=gains,regressions=losses,all_three_problem_cases_pass=fixed,
        recommended_runtime=ARMS[1] if accepted else ARMS[0],automatic_default_change=False,
        new_optimizer_updates=0,scope='four exposed development diagnostics, not generalization evidence')


def audit_context(root,c):
    events=[json.loads(line) for line in (root/'evaluation/inference_events.jsonl').read_text().splitlines()]
    positions={a:0 for a in ARMS};rows=[]
    for row in c['tasks']:
        for arm in ARMS:
            job=root/'evaluation'/(row['episode']+'_'+arm)
            patch=read(job/'runtime_variant.json')
            if arm==ARMS[0] and patch['changed_files']:raise ValueError('Control runtime changed')
            if arm==ARMS[1] and sorted(patch['changed_files'])!=['AsgardBench/Model/candidate_availability.py','AsgardBench/Model/model_tester.py']:
                raise ValueError('Unexpected intervention files')
            p=Path(row[arm]['plan']);plan=read(p);folder=p.parent/'state_feedback'
            files=sorted(folder.glob('decision_*.json'))
            if len(files)!=len(plan['steps']):raise ValueError('Missing actual model prompt records')
            ae=[e for e in events if e['arm']==arm]
            for i,f in enumerate(files):
                d=read(f);e=ae[positions[arm]];positions[arm]+=1;s=plan['steps'][i]
                if sha(f.with_suffix('.txt'))!=d['prompt_sha256'] or e['prompt_sha256']!=d['prompt_sha256']:
                    raise ValueError('Actual prompt hash mismatch')
                if sha(p.parent/s['image_filename'])!=e['images_previous_then_current_sha256'][-1] or s['model_response'].strip()!=e['response'].strip():
                    raise ValueError('Actual input/output receipt mismatch')
                if arm==ARMS[1]:
                    a=d['target_availability'];allowed=[n for n in a['master_vocabulary'] if n not in a['blocked']]
                    if allowed!=a['allowed_types']:raise ValueError('Availability whitelist mismatch')
                    region=f.with_suffix('.txt').read_text().rsplit('SECTION: AVAILABLE OBJECTS',1)[1].split('SECTION:',1)[0]
                    lines=[l.strip() for l in region.splitlines() if l.strip() and set(l.strip())!={'-'}]
                    if lines!=[', '.join(allowed)]:raise ValueError('Offered targets differ from audited parser whitelist')
            if arm==ARMS[1]:
                after=sorted(folder.glob('availability_after_*.json'))
                if len(after)!=len(plan['steps']):raise ValueError('Missing counted action receipts')
                last=read(after[-1]);exclusions=[e for e in last['events'] if e['event']=='excluded']
                for e in exclusions:
                    s=plan['steps'][e['decision']-1]
                    if s['action']!='find' or s.get('object')!=e['object_type'] or e['evidence'] not in s.get('log','') or s['action_success'] is True:
                        raise ValueError('Exclusion lacks matching explicit failed FIND evidence')
                rows.append(dict(task=row['episode'],decisions=len(files),exclusions=exclusions,
                                 restored=[e for e in last['events'] if e['event']=='restored']))
    if sum(positions.values())!=len(events):raise ValueError('Unexpected uncounted inference requests')
    return dict(verified_requests=positions,intervention_cases=rows)


def run(root):
    status=dict(state='running',phase='preflight',pid=os.getpid(),child_pid=None,
                started_berlin=now(),training_started=False,new_optimizer_updates=0)
    child=None
    try:
        if not all(integrity(root).values()):raise ValueError('Frozen preflight integrity failed')
        gpu=subprocess.run(['nvidia-smi','--query-compute-apps=pid','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True)
        if gpu.stdout.strip():raise ValueError('GPU became busy during preparation; no overlapping evaluation')
        status['phase']='official_evaluation';persist(root,status)
        env=dict(os.environ,HOUSEHOLD_AGENT_PROJECT=str(PROJECT),PYTHONDONTWRITEBYTECODE='1',HF_HUB_OFFLINE='1',HF_HUB_DISABLE_IMPLICIT_TOKEN='1',TOKENIZERS_PARALLELISM='false')
        with (root/'evaluation.log').open('w') as stream:
            child=subprocess.Popen([str(BASE/'.venv/bin/python'),'-B',str(root/'source/evaluate_coffee_availability.py'),'--job',str(root)],cwd=PROJECT,env=env,stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
            status['child_pid']=child.pid;deadline=time.monotonic()+12*3600
            while child.poll() is None:
                persist(root,status)
                if time.monotonic()>deadline:raise TimeoutError('Fixed comparison exceeded12hours; no retry')
                time.sleep(10)
        if child.returncode:raise ValueError('Official evaluator failed; preserve evaluation.log')
        c=read(root/'evaluation/comparison.json');status['context_audit']=audit_context(root,c)
        status['outcome']=outcome(c);write(root/'outcome.json',status['outcome'])
        status.update(state='completed',phase='finished')
    except Exception:
        status.update(state='failed',exception=traceback.format_exc());traceback.print_exc()
    finally:
        if child is not None and child.poll() is None:
            os.killpg(child.pid,signal.SIGTERM)
            try:child.wait(timeout=30)
            except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait(timeout=10)
        ready=root/'evaluation/server_ready.json'
        if ready.exists() and alive(read(ready)['pid']):os.killpg(read(ready)['pid'],signal.SIGTERM)
        status['integrity']=integrity(root)
        if not all(status['integrity'].values()):status['state']='failed'
        status.update(child_pid=None,finished_berlin=now());persist(root,status)
        with (PROJECT/'progress.md').open('a') as f:f.write(f"\n- [{now()}] Candidate-availability diagnostic finalized{status['state']}; outcome{status.get('outcome')}; integrity{status['integrity']}. Evidence{root}; report reports/{REPORT.name}. Zero training/default changes.\n")
    return 0 if status['state']=='completed' else 1


def launch(root):
    result=subprocess.run(['nvidia-smi','--query-compute-apps=pid','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True)
    if result.stdout.strip():raise ValueError('GPU worker active; refuse overlapping model jobs')
    root.mkdir(parents=True,exist_ok=False);(root/'source').mkdir()
    old=read(PREVIOUS/'manifest.json')
    for k in ('source_sha256','input_sha256'):
        if not all(sha(p)==h for p,h in old[k].items()):raise ValueError('Preserved diagnostic input/source changed')
    for name in SHARED:
        shutil.copyfile(PREVIOUS/'source'/name,root/'source'/name)
    for name in ('run_coffee_availability.py','evaluate_coffee_availability.py','candidate_availability_patch.py'):
        shutil.copyfile(PROJECT/'scripts'/name,root/'source'/name)
    shutil.copyfile(PROJECT/'interventions/candidate_availability.py',root/'source/candidate_availability.py')
    for p in (root/'source').iterdir():p.chmod(0o444)
    for name in ('checkpoint','.venv'):(root/name).symlink_to(BASE/name,target_is_directory=True)
    plan=copy.deepcopy(read(PREVIOUS/'experiment_plan.json'));preserved=dict(old['input_sha256'])
    weight='9af20b5e1550d75964f6174f7e47fc1b70eddc0aa6b6333ff429dc9c88ef8813'
    for arm in ARMS:
        shutil.copytree(PREVIOUS/'adapters/current_runtime',root/'adapters'/arm)
        for p in (root/'adapters'/arm).iterdir():
            if p.is_file():p.chmod(0o444);preserved[str(p)]=sha(p)
        if sha(root/'adapters'/arm/'adapter_model.safetensors')!=weight:raise ValueError('Retained weight mismatch')
    for t in plan['evaluation']['tasks']:
        source=Path(t['reference_plan']);target=root/'task_refs'/t['id']/source.parent.name/'plan.json'
        if sha(source)!=t['reference_sha256']:raise ValueError('Fixed reference changed')
        target.parent.mkdir(parents=True);shutil.copyfile(source,target);target.chmod(0o444)
        t['reference_plan']=str(target);preserved[str(target)]=sha(target)
    plan.update(created_berlin=now(),scope='one explicit-feedback availability correction; zero training')
    plan['evaluation'].update(arms=list(ARMS),adapter_paths={a:str(root/'adapters'/a) for a in ARMS},
        runtime_variants={ARMS[0]:'frozen_v2',ARMS[1]:'candidate_availability'},
        comparison_scope='four fixed exposed development cases; identical retained weights, explicit FIND availability only')
    assert tuple(t['id'] for t in plan['evaluation']['tasks'])==TASKS
    write(root/'experiment_plan.json',plan);(root/'experiment_plan.json').chmod(0o444);preserved[str(root/'experiment_plan.json')]=sha(root/'experiment_plan.json')
    write(root/'manifest.json',dict(created_berlin=now(),source_sha256={str(p):sha(p) for p in (root/'source').iterdir()},input_sha256=preserved))
    code=('from pathlib import Path; import evaluate_coffee_availability; '
          'from verify_coffee_teacher import snapshot; from candidate_availability_patch import apply; '
          'from coffee_training_common import read; '
          f'r=Path({str(root)!r}); lock=read({str(PROJECT/"baselines/parser_feedback_v2/lock.json")!r}); '
          'snapshot(Path(lock["artifact_root"])/"payload/benchmark",r/"bootstrap/benchmark"); '
          'apply(r/"bootstrap/benchmark",r/"source/candidate_availability.py"); '
          'import sys; sys.path.insert(0,str(r/"bootstrap/benchmark")); '
          'from AsgardBench.Model import model_tester; '
          'from AsgardBench.Model.candidate_availability import CandidateAvailability; '
          'from AsgardBench.Model.prompt_templates import extract_action_object; '
          'a=CandidateAvailability(["Mug","SaltShaker"]); '
          'a.after_action("find","SaltShaker","No candidate objects for action find with specifier Types: SaltShaker",1); '
          'assert a.allowed_types()==["Mug"]; '
          'assert extract_action_object("Action: FIND SaltShaker",a.allowed_types())[2] is not None')
    env=dict(os.environ,HOUSEHOLD_AGENT_PROJECT=str(PROJECT),PYTHONDONTWRITEBYTECODE='1',PYTHONPATH=str(root/'source'))
    with (root/'bootstrap.log').open('w') as stream:
        boot=subprocess.run([str(PROJECT.parent/'AsgardBench/.venv/bin/python'),'-B','-c',code],cwd=root/'source',env=env,stdout=stream,stderr=subprocess.STDOUT,timeout=60)
    write(root/'bootstrap_result.json',dict(passed=boot.returncode==0,exit_code=boot.returncode))
    if boot.returncode:raise ValueError('Actual frozen worker bootstrap failed; no model launched')
    persist(root,dict(state='prepared',phase='awaiting_launch',training_started=False,new_optimizer_updates=0))
    with (root/'supervisor.log').open('w') as stream:
        child=subprocess.Popen([str(BASE/'.venv/bin/python'),'-B',str(root/'source/run_coffee_availability.py'),'--job',str(root),'--run'],cwd=PROJECT,env=env,stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
    write(root/'launch.json',dict(pid=child.pid,started_berlin=now()))
    subprocess.run([sys.executable,'-B',str(PROJECT/'scripts/check_background_progress.py'),'--track',str(root)],check=True,stdout=subprocess.DEVNULL)
    print(dict(job=str(root),pid=child.pid))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',type=Path,required=True);p.add_argument('--run',action='store_true');args=p.parse_args();root=args.job.resolve()
    if args.run:sys.exit(run(root))
    try:launch(root)
    except Exception:
        if root.exists():persist(root,dict(state='failed',phase='launch_or_bootstrap',exception=traceback.format_exc(),finished_berlin=now(),training_started=False,new_optimizer_updates=0))
        raise
