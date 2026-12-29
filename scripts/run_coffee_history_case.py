#!/usr/bin/env python3
"""Paired, gated evaluation of action history capitalization. No training."""
import argparse
import copy
import difflib
import fcntl
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import traceback

from coffee_training_common import PROJECT, now, read, sha, write
from coffee_history_case import ARMS, CONTROL, LOWER, prepare_worker, history_prompt, evaluator_source
from run_coffee_brew_guard import (LOCK, TASKS, WEIGHT, code_hashes, idle, integrity, require)

PARENT = PROJECT / 'results/coffee_brew_guard_20261227T175856+0100'
PILOT = ('original_16', 'extra_dirty_19')
STAGES = {'pilot': PILOT, 'extension': tuple(t for t in TASKS if t not in PILOT)}
REPORT = PROJECT / 'reports/coffee_history_case_2026-12-28.md'


def score(rows):
    ids = tuple(row['episode'] for row in rows)
    require(ids in (PILOT, PILOT + STAGES['extension']), 'Incomplete or reordered stage')
    for row in rows:
        require(type(row['matched_start']) is bool, 'Missing start check')
        for arm in ARMS:
            outcome = row[arm]
            flags = [outcome[k] for k in ('full_goals','official_task_pass','actual_coffee_consumed')]
            require(all(type(v) is bool for v in flags) and
                    outcome['verified_full_success'] is all(flags), 'Invalid success evidence')
    matched = [r for r in rows if r['matched_start']]
    def totals(group):
        return {arm:sum(r[arm]['verified_full_success'] for r in group) for arm in ARMS}
    def gains(a, b):
        return [r['episode'] for r in matched if r[a]['verified_full_success']
                and not r[b]['verified_full_success']]
    passed = all(r['matched_start'] and r[LOWER]['verified_full_success'] for r in rows[:2])
    wins, losses = gains(LOWER,CONTROL), gains(CONTROL,LOWER)
    complete = len(ids)==len(TASKS)
    primary = all(r[LOWER]['verified_full_success'] for r in rows if r['episode'] in TASKS[:3])
    return dict(pilot_passed=passed, nine_task_evaluation=complete,
                observed_totals=totals(rows), matched_totals=totals(matched),
                matched_task_count=len(matched), gains=wins, regressions=losses,
                excluded=[r['episode'] for r in rows if not r['matched_start']],
                meets_selection_rule=bool(passed and complete and len(matched)==9
                                          and primary and wins and not losses),
                automatic_default_change=False)


def persist(root, status):
    rows = []
    for stage in STAGES:
        file = root/stage/'evaluation/comparison.json'
        if file.exists():
            rows.extend(read(file)['tasks'])
    status.update(updated_berlin=now(),rollouts_saved=sum(a in row for a in ARMS for row in rows))
    lines = ['# Coffee action history comparison', '',
             f"**{status['state']}** · {status['phase']} · {status['rollouts_saved']} rollouts saved · {now()}", '',
             'Both arms use the retained Qwen adapter and corrected placement feedback with the '
             'brewing guard off. The candidate lowercases only verbs in the current episode’s '
             'action history. Each run starts from its original task setup.', '',
             'The first four runs cover dirty mugs in kitchens 28 and 19. The remaining seven '
             'pairs run once only if both initial pairs have matching starts, both lowercase '
             'runs finish all goals and drink coffee, and the evidence checks pass. The full '
             'selection rule requires all nine starts matched, all three original tasks passed, '
             'at least one gain and no lost successes. No training or automatic deployment.', '',
             '| Task | Original history | Lowercase history | Matched start |',
             '|---|---|---|---|']
    for task in PILOT + STAGES['extension']:
        row = next((r for r in rows if r['episode']==task),{})
        cells = [('pass' if row[a]['verified_full_success'] else 'fail') if a in row else '—'
                 for a in ARMS]
        lines.append('| '+' | '.join([task,*cells,str(row.get('matched_start','—'))])+' |')
    if 'outcome' in status:
        o = status['outcome']
        lines.extend(['',f"Matched successes across {o['matched_task_count']} pairs were "
                      f"{o['matched_totals'][CONTROL]} with original history and "
                      f"{o['matched_totals'][LOWER]} with lowercase history.",
                      f"Full selection rule passed = {o['meets_selection_rule']}." if o['pilot_passed']
                      else 'The pilot prerequisite failed. The remaining seven pairs were not launched.'])
    if status['state']=='failed':
        lines += ['', 'Stopped for investigation. See status.json and supervisor.log.']
    lines += ['',f'Artifacts in `{root}`', '', '[Earlier saved-input diagnostic](coffee_policy_diagnosis_2026-12-26.md)', '']
    for path in (root/'report.md',REPORT):
        tmp = path.with_suffix('.md.tmp')
        tmp.write_text('\n'.join(lines))
        tmp.replace(path)
    write(root/'status.json',status)


def prepare(root):
    parent = read(PARENT/'manifest.json')
    require(sha(PARENT/'manifest.json')=='8f310d39aaaba3cc4cd2ef6abab0ce4305b5c897f2e09d6fffea56b8dbd6816d',
            'Comparison template changed')
    src = root/'source'
    src.mkdir()
    inputs = {**parent['input_sha256'], **parent['source_sha256'],
              str(PARENT/'manifest.json'):sha(PARENT/'manifest.json')}
    for path, digest in parent['source_sha256'].items():
        require(sha(path)==digest,'Template helper drift')
        dest = src/Path(path).name
        if dest.name=='evaluate_coffee_qlora.py':
            before = Path(path).read_text()
            after = evaluator_source(before)
            dest.write_text(after)
            (root/'evaluator.patch').write_text(''.join(difflib.unified_diff(
                before.splitlines(True),after.splitlines(True),fromfile='previous',tofile='current')))
        else:
            shutil.copyfile(path,dest)
    for name in ('diagnose_coffee_policy.py','coffee_history_case.py',Path(__file__).name):
        shutil.copyfile(PROJECT/'scripts'/name,src/name)
    for p in src.iterdir():
        compile(p.read_text(),str(p),'exec')
        p.chmod(0o444)
    (root/'.venv').symlink_to((PARENT/'.venv').resolve(),target_is_directory=True)
    for arm in ARMS:
        old = PARENT/'adapters/placement_feedback'
        folder = root/'adapters'/arm
        shutil.copytree(old,folder)
        for p in folder.iterdir():
            inputs[str(p)] = inputs[str(old/p.name)]
            p.chmod(0o444)
        require(sha(folder/'adapter_model.safetensors')==WEIGHT,'Wrong retained weights')
    original = read(PARENT/'experiment_plan.json')
    tasks = {t['id']:t for t in original['evaluation']['tasks']}
    require(tuple(tasks)==TASKS,'Template tasks changed')
    for stage, ids in STAGES.items():
        folder = root/stage
        folder.mkdir()
        (folder/'checkpoint').symlink_to((PARENT/'checkpoint').resolve(),target_is_directory=True)
        plan = copy.deepcopy(original)
        ev = plan['evaluation']
        ev.update(tasks=[tasks[t] for t in ids],arms=list(ARMS),
                  runtime_variants={arm:'placement_feedback' for arm in ARMS},
                  adapter_paths={arm:str(root/'adapters'/arm) for arm in ARMS},
                  comparison_scope='Retained weights, only actual action history verb case differs')
        scenes = {t['scene'] for t in ev['tasks']}
        for key in ('scene_setup_repairs','scene_cache_extensions'):
            ev[key] = {k:v for k,v in ev[key].items() if k in scenes}
        plan.update(created_berlin=now(),scope='inference only',history_stage=stage,
                    acceptance='Both pilot starts matched and both lowercase successes to expand. '
                               'All nine matched, all three originals pass, gain and zero losses for selection.')
        path = folder/'experiment_plan.json'
        write(path,plan)
        path.chmod(0o444)
        inputs[str(path)] = sha(path)
    write(root/'manifest.json',dict(created_berlin=now(),input_sha256=inputs,
          source_sha256={str(p):sha(p) for p in src.iterdir()}))
    (root/'manifest.json').chmod(0o444)


def bootstrap(root):
    import evaluate_coffee_qlora as core
    from coffee_scene_cache import preflight
    from coffee_scene_setup import load_spec
    from coffee_start_matching import validate_policy
    from verify_coffee_teacher import snapshot
    source = Path(read(LOCK)['artifact_root'])/'payload/benchmark'
    for stage, ids in STAGES.items():
        plan = read(root/stage/'experiment_plan.json')
        ev = plan['evaluation']
        validate_policy(ev['start_matching_policy'])
        tasks = core.evaluation_tasks(plan)
        require(tuple(t['id'] for t in tasks)==ids and core.evaluation_arms(plan)==list(ARMS),
                'Unexpected task or arm')
        require(all(core.evaluation_runtime_variant(plan,a)=='placement_feedback' for a in ARMS),
                'Different execution policy')
        preflight(source,[t['scene'] for t in tasks],ev['scene_cache_extensions'])
        for item in ev['scene_setup_repairs'].values():
            load_spec(item['spec'])
        require(sha(root/'source/coffee_placement_guard.py')==ev['placement_guard']['helper_sha256'],
                'Placement guard drift')
    for arm in ARMS:
        folder = root/'bootstrap'/arm
        snapshot(source,folder/'benchmark')
        write(folder/'patch.json',prepare_worker(folder/'benchmark','placement_feedback',arm))
        write(folder/'code.json',code_hashes(folder/'benchmark'))
        code = ('from AsgardBench.Model import model_tester; from AsgardBench.player import Player; '
                'from AsgardBench.scenario import Scenario; from coffee_placement_guard import install; '
                'from pathlib import Path; install(Scenario,Path.cwd().parent)')
        subprocess.run([str(folder/'benchmark/.venv/bin/python'),'-B','-c',code],
                       cwd=folder/'benchmark',check=True,timeout=60)
    a,b = [read(root/'bootstrap'/arm/'code.json') for arm in ARMS]
    require([k for k in a if a[k]!=b.get(k)]==['Model/model_tester.py'] and a.keys()==b.keys(),
            'Unexpected runner difference')
    write(root/'bootstrap_result.json',dict(checked=now(),passed=True,arms=ARMS,stages=STAGES))


def audit(root,stage):
    import evaluate_coffee_qlora as core
    from coffee_start_matching import compare_capture_directories
    folder = root/stage
    out = folder/'evaluation'
    c = read(out/'comparison.json')
    policy = read(folder/'experiment_plan.json')['evaluation']['start_matching_policy']
    require(c['state']=='completed' and c['source_unchanged'] is True and
            c['start_matching_policy']==policy and
            tuple(row['episode'] for row in c['tasks'])==STAGES[stage], 'Incomplete stage')
    events = [json.loads(line) for line in (out/'inference_events.jsonl').read_text().splitlines()]
    pos, receipts = 0, []
    for num,row in enumerate(c['tasks']):
        paths = [out/(row['episode']+'_'+a) for a in ARMS]
        match = compare_capture_directories(*paths,policy)
        require(match==row['start_match_report'] and row['matched_start']==(
            match['matched'] and row[CONTROL]['initial_pose']==row[LOWER]['initial_pose']), 'Start drift')
        for arm in core.evaluation_order(ARMS,num):
            job = out/(row['episode']+'_'+arm)
            require(read(job/'audit.json')['status']=='complete' and
                    core.summarize(job,row['task_name'])==row[arm], 'Task summary drift')
            require(read(job/'runtime_variant.json')==read(root/'bootstrap'/arm/'patch.json') and
                    code_hashes(job/'benchmark')==read(root/'bootstrap'/arm/'code.json'), 'Code drift')
            p = Path(row[arm]['plan'])
            steps = read(p)['steps']
            files = sorted((p.parent/'state_feedback').glob('decision_*.json'))
            require(len(steps)==len(files)>0, 'Missing decisions')
            changed = 0
            for i,(step,f) in enumerate(zip(steps,files)):
                event = events[pos]
                pos += 1
                info = read(f)
                prompt = f.with_suffix('.txt')
                images = [sha(p.parent/Path(info[k]).name) for k in ('previous_image','current_image') if info[k]]
                require(event['arm']==arm and event['prompt_sha256']==info['prompt_sha256']==sha(prompt)
                        and event['response'].strip()==step['model_response'].strip()
                        and images==event['images_previous_then_current_sha256']
                        and images[-1]==sha(p.parent/step['image_filename']),f'Request mismatch at {f}')
                if arm==LOWER:
                    original = f.with_suffix('.original').read_text()
                    sent = prompt.read_text()
                    require(sent==history_prompt(original) and (i>0 or sent==original),
                            f'Unexpected prompt change at {f}')
                    changed += sent!=original
            require(arm!=LOWER or changed>0,'No history transformation exercised')
            receipts.append(dict(task=row['episode'],arm=arm,requests=len(steps),
                                 changed_prompts=changed,plan_sha256=sha(p)))
    require(pos==len(events),'Unexpected requests')
    write(folder/'decision_audit.json',receipts)
    return c['tasks'],pos


def evaluate(root,stage,status):
    idle()
    folder = root/stage
    status.update(phase=stage)
    persist(root,status)
    with (folder/'evaluation.log').open('x') as stream:
        child = subprocess.Popen([sys.executable,'-B',str(root/'source/evaluate_coffee_qlora.py'),
            '--job',str(folder)],stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.STDOUT,
            start_new_session=True)
        try:
            status['child_pid'] = child.pid
            persist(root,status)
            while child.poll() is None:
                try:
                    child.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    persist(root,status)
            require(child.returncode==0,f'Evaluator failed in {stage}. See evaluation.log')
        finally:
            if child.poll() is None:
                os.killpg(child.pid,signal.SIGTERM)
                child.wait(timeout=30)
            ready = folder/'evaluation/server_ready.json'
            if ready.exists():
                pid = read(ready)['pid']
                try:
                    cmd = (Path('/proc')/str(pid)/'cmdline').read_bytes().split(b'\0')
                    if str(folder).encode() in cmd and b'--server' in cmd:
                        os.kill(pid,signal.SIGTERM)
                except (FileNotFoundError,ProcessLookupError):
                    pass
            status['child_pid'] = None
    status['phase'] = stage+'_audit'
    persist(root,status)
    rows, requests = audit(root,stage)
    status['integrity'] = integrity(root)
    require(all(status['integrity'].values()),'Source or input integrity failure')
    status['verified_requests'][stage] = requests
    return rows


def run(root):
    status = dict(state='running',phase='preflight',pid=os.getpid(),child_pid=None,
                  started_berlin=now(),training_started=False,new_optimizer_updates=0,verified_requests={})
    try:
        persist(root,status)
        require(all(integrity(root).values()),'Preflight hashes failed')
        bootstrap(root)
        rows = evaluate(root,'pilot',status)
        status['pilot'] = score(rows)
        write(root/'pilot/outcome.json',status['pilot'])
        if status['pilot']['pilot_passed']:
            rows += evaluate(root,'extension',status)
        result = score(rows)
        write(root/'outcome.json',result)
        status.update(state='completed',phase='finished' if result['pilot_passed'] else 'pilot_gate_failed',
                      outcome=result)
    except Exception:
        status.update(state='failed',exception=traceback.format_exc())
        traceback.print_exc()
    finally:
        status.update(finished_berlin=now())
        persist(root,status)
        with (PROJECT/'progress.md').open('a') as f:
            f.write(f"\n- [{now()}] Coffee history comparison {status['state']} in {status['phase']}. "
                    f"Saved {status['rollouts_saved']} rollouts. Outcome {status.get('outcome','pending failure diagnosis')}. "
                    f"See reports/{REPORT.name} and {root}. No training or deployment.\n")
    return int(status['state']!='completed')


def launch(root):
    require(root.parent==PROJECT/'results' and root.name.startswith('coffee_history_case_'),
            'Use a fresh coffee_history_case_ project job')
    with (PROJECT/'results/coffee_history_case.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
        idle()
        root.mkdir(exist_ok=False)
        try:
            prepare(root)
            persist(root,dict(state='prepared',phase='frozen',training_started=False,new_optimizer_updates=0))
            subprocess.run(['python3','-B',str(PROJECT/'scripts/check_background_progress.py'),
                            '--track',str(root)],check=True,stdout=subprocess.DEVNULL)
            config = read(PROJECT/'results/background_followup/config.json')
            require(config['enabled'] and config['jobs'].count(str(root))==1 and os.access(config['codex'],os.X_OK),
                    'Follow-up registration failed')
            env = dict(os.environ,HOUSEHOLD_AGENT_PROJECT=str(PROJECT),PYTHONPATH=str(root/'source'),
                       PYTHONDONTWRITEBYTECODE='1',HF_HUB_OFFLINE='1',HF_HUB_DISABLE_IMPLICIT_TOKEN='1',
                       TOKENIZERS_PARALLELISM='false',PYTORCH_ALLOC_CONF='expandable_segments:True')
            with (root/'supervisor.log').open('x') as log:
                child = subprocess.Popen([str(root/'.venv/bin/python'),'-B',str(root/'source'/Path(__file__).name),
                    '--job',str(root),'--run'],cwd=PROJECT,env=env,stdin=subprocess.DEVNULL,stdout=log,
                    stderr=subprocess.STDOUT,start_new_session=True,pass_fds=(lock.fileno(),))
        except Exception:
            persist(root,dict(state='failed',phase='preparation',exception=traceback.format_exc(),
                             finished_berlin=now(),training_started=False,new_optimizer_updates=0))
            raise
        write(root/'launch.json',dict(pid=child.pid,started_berlin=now()))
        print(dict(job=str(root),pid=child.pid))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job',type=Path,required=True)
    parser.add_argument('--run',action='store_true')
    args = parser.parse_args()
    root = args.job.resolve()
    if args.run:
        require(Path(__file__).resolve().parent==root/'source' and read(root/'status.json')['state']=='prepared',
                'Only a fresh, frozen supervisor can start')
        sys.exit(run(root))
    launch(root)
