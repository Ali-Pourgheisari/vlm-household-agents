#!/usr/bin/env python3
"""One fixed, same-weight official evaluation of coffee goal/recovery context."""
import argparse
import copy
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback

from coffee_training_common import PROJECT, now, read, write, sha

PRIOR = PROJECT / 'results/coffee_placement_resume_20261224T165715+0100/training'
BASE = PROJECT / 'results/coffee_qlora_20261218T161457+0100'
PARENT = PROJECT / 'results/coffee_balanced_recovery_20261221T133805+0100/pilot/adapter'
TASKS = ('original_16', 'extra_dirty_19', 'heldout_empty_9', 'heldout_prefilled_16')
ARMS = ('current_runtime', 'goal_recovery')
REPORT = PROJECT / 'reports/coffee_goal_recovery_2026-12-25.md'
SOURCES = ('run_coffee_goal_recovery.py', 'evaluate_coffee_goal_recovery.py',
           'coffee_goal_patch.py', 'coffee_state_patch.py', 'coffee_training_common.py',
           'verify_coffee_teacher.py', 'coffee_scene_cache.py', 'coffee_scene_setup.py',
           'coffee_placement_guard.py', 'coffee_replay_state.py')


def alive(pid):
    if type(pid) is not int:
        return False
    path = Path('/proc') / str(pid) / 'stat'
    return path.exists() and path.read_text().split(') ', 1)[1][0] != 'Z'


def integrity(root):
    manifest = read(root / 'manifest.json')
    return {key:all(Path(path).is_file() and sha(path)==digest for path,digest in manifest[key].items())
            for key in ('source_sha256', 'input_sha256')}


def persist(root, status):
    status['updated_berlin'] = now()
    write(root / 'status.json', status)
    text = ['# Coffee pending goals and truthful FIND — December25,2026', '',
        f"Status: **{status['state']}**; phase **{status['phase']}**; updated {now()}.", '',
        'Same retained balanced adapter in both arms. The intervention adds explicit unfinished '
        'coffee goals based on visible/held physical action evidence, remembers successful blocker '
        'relocations, and rejects a FIND result that leaves the executor-selected target invisible. '
        'The original runner swallows some navigation failures and returns success anyway. '
        'Candidate fallback, navigation, actions, limits and final goal evaluation remain official. '
        'No scripted action is added, no teacher goal/hidden location is exposed, and no training is performed.', '',
        'Fixed diagnostic cases, chosen before inference: dirty28, dirty19, corrected empty9, '
        'prefilled16 retention. All have already been exposed in development; this is not an unseen-test '
        'claim. Both arms share the same verified placement guard, scene setup and original task '
        'references/budgets. Model input differs by declared observation context; initial RGB/state '
        'must pass the unchanged approved policy. No outcome-selected retry or task replacement.', '',
        'Acceptance: all4starts matched; all3problem cases pass under intervention; at least1gain; '
        'no lost current success; source/input/prompt/action audit integrity. A failed gate retains '
        'the current/default runtime and preserves all results. This opt-in variant is isolated '
        'in copied source, so no default deployment needs to be undone.', '']
    path = root / 'evaluation/comparison.json'
    if path.exists():
        value = read(path)
        text.extend(['| Task | Current runtime | Goal recovery | Start matched |',
                     '| --- | --- | --- | --- |'])
        for row in value.get('tasks', []):
            text.append('| ' + row['episode'] + ' | ' + ' | '.join(
                str(row.get(arm, {}).get('verified_full_success', 'pending')) for arm in ARMS)
                + ' | ' + str(row.get('matched_start', 'pending')) + ' |')
        text.append('')
    for key in ('outcome', 'integrity', 'exception'):
        if key in status:
            text.extend([f'{key}: `{status[key]}`', ''])
    text.extend([f'Artifacts: `{root}`; original prior failed training preserved. '
                 'Source/bootstrap/plan manifests, full original prompts/images/action traces, '
                 'per-instance FIND/PICKUP attempts and honest-result receipts retained.', ''])
    (root / 'report.md').write_text('\n'.join(text))
    REPORT.write_text('\n'.join(text))


def audit_context(root, comparison):
    rows = []
    for row in comparison['tasks']:
        for arm in ARMS:
            job = root / 'evaluation' / (row['episode'] + '_' + arm)
            patch = read(job / 'runtime_variant.json')
            if arm == ARMS[0]:
                if patch['changed_files']:
                    raise ValueError('Control runtime was changed')
                continue
            data = read(job / 'goal_recovery.json')
            plan = read(row[arm]['plan'])
            if len(data['decisions']) != len(plan['steps']):
                raise ValueError('Goal recovery missed an official counted decision')
            if any(a['action']=='find' and a['returned_success'] and not a['visible_after']
                   for a in data['manual_attempts']):
                raise ValueError('FIND still reported a nonvisible target as found')
            folder = Path(row[arm]['plan']).parent / 'state_feedback'
            decisions = sorted(folder.glob('decision_*.json'))
            if len(decisions) != len(plan['steps']):
                raise ValueError('Missing actual model prompt evidence')
            for path in decisions:
                record = read(path)
                prompt = path.with_suffix('.txt')
                if (sha(prompt) != record['prompt_sha256']
                        or 'SECTION: UNFINISHED COFFEE GOALS' not in prompt.read_text()
                        or 'coffee_goal_recovery' not in record):
                    raise ValueError('Pending-goal context was not present in the actual model input')
            rows.append(dict(task=row['episode'], decisions=len(decisions),
                truthful_find_rejections=sum(a.get('truthful_find_rejection', False) for a in data['manual_attempts'])))
    return rows


def outcome(comparison):
    if (comparison['state']!='completed' or comparison['source_unchanged'] is not True
            or [row['episode'] for row in comparison['tasks']]!=list(TASKS)):
        raise ValueError('Incomplete fixed comparison or failed baseline integrity')
    matched = [row for row in comparison['tasks'] if row['matched_start']]
    losses = [row['episode'] for row in matched
              if row[ARMS[0]]['verified_full_success'] and not row[ARMS[1]]['verified_full_success']]
    gains = [row['episode'] for row in matched
             if not row[ARMS[0]]['verified_full_success'] and row[ARMS[1]]['verified_full_success']]
    fixed = all(row[ARMS[1]]['verified_full_success'] for row in comparison['tasks'][:3])
    accepted = len(matched)==4 and fixed and bool(gains) and not losses
    return dict(meets_fixed_rule=accepted, matched_task_count=len(matched),
        matched_totals={arm:sum(row[arm]['verified_full_success'] for row in matched) for arm in ARMS},
        gains=gains, regressions=losses, all_three_problem_cases_pass=fixed,
        recommended_runtime=ARMS[1] if accepted else ARMS[0],
        automatic_default_change=False, new_optimizer_updates=0,
        scope='four exposed development diagnostics, not generalization evidence')


def run(root):
    status = dict(state='running', phase='preflight', pid=os.getpid(), child_pid=None,
                  started_berlin=now(), training_started=False, new_optimizer_updates=0)
    child = None
    try:
        if not all(integrity(root).values()):
            raise ValueError('Frozen source/input preflight failed')
        status['phase'] = 'official_evaluation'
        persist(root, status)
        env = dict(os.environ, HOUSEHOLD_AGENT_PROJECT=str(PROJECT), PYTHONDONTWRITEBYTECODE='1',
                   HF_HUB_OFFLINE='1', HF_HUB_DISABLE_IMPLICIT_TOKEN='1', TOKENIZERS_PARALLELISM='false')
        with (root / 'evaluation.log').open('w') as stream:
            child = subprocess.Popen([str(BASE / '.venv/bin/python'), '-B',
                str(root / 'source/evaluate_coffee_goal_recovery.py'), '--job', str(root)],
                cwd=PROJECT, env=env, stdin=subprocess.DEVNULL, stdout=stream,
                stderr=subprocess.STDOUT, start_new_session=True)
            status['child_pid'] = child.pid
            deadline = time.monotonic() + 12*3600
            while child.poll() is None:
                persist(root, status)
                if time.monotonic() > deadline:
                    raise TimeoutError('Fixed comparison exceeded12hours; no retry')
                time.sleep(10)
        if child.returncode:
            raise ValueError('Official evaluator failed; preserve evaluation.log and all attempts')
        comparison = read(root / 'evaluation/comparison.json')
        status['context_audit'] = audit_context(root, comparison)
        status['outcome'] = outcome(comparison)
        write(root / 'outcome.json', status['outcome'])
        status.update(state='completed', phase='finished')
    except Exception:
        status.update(state='failed', exception=traceback.format_exc())
        traceback.print_exc()
    finally:
        if child is not None and child.poll() is None:
            import signal
            os.killpg(child.pid, signal.SIGTERM)
            try:child.wait(timeout=30)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL);child.wait(timeout=10)
            ready = root / 'evaluation/server_ready.json'
            if ready.exists():
                pid = read(ready)['pid']
                if alive(pid):os.killpg(pid, signal.SIGTERM)
        status['integrity'] = integrity(root)
        if not all(status['integrity'].values()):status['state']='failed'
        status.update(child_pid=None, finished_berlin=now())
        persist(root, status)
        with (PROJECT / 'progress.md').open('a') as log:
            log.write(f"\n- [{now()}] Coffee pending-goal/truthful-FIND diagnostic finalized{status['state']}; "
                f"outcome{status.get('outcome')}; integrity{status['integrity']}. Evidence{root}; "
                f"report reports/{REPORT.name}. Same retained weights, zero optimizer updates/default changes.\n")
    return 0 if status['state']=='completed' else 1


def launch(root):
    root = root.resolve()
    # Refuse overlap instead of starting another GPU model server.
    check = subprocess.run(['nvidia-smi','--query-compute-apps=pid','--format=csv,noheader,nounits'],
                           capture_output=True,text=True,check=True)
    if check.stdout.strip():raise ValueError('GPU worker already active; refuse overlapping model jobs')
    root.mkdir(parents=True, exist_ok=False)
    (root / 'source').mkdir()
    for name in SOURCES:
        shutil.copyfile(PROJECT / 'scripts' / name, root / 'source' / name)
    old = read(PRIOR / 'preparation_manifest.json')['source_sha256']
    for name in ('evaluate_coffee_qlora.py','coffee_start_matching.py'):
        source = PRIOR / 'source' / name
        if sha(source) != old[str(source)]:raise ValueError('Verified archived evaluator source changed')
        shutil.copyfile(source, root / 'source' / name)
    for name in ('coffee_task_state.py','coffee_goal_recovery.py'):
        shutil.copyfile(PROJECT / 'interventions' / name, root / 'source' / name)
    for path in (root / 'source').iterdir():path.chmod(0o444)
    (root / 'checkpoint').symlink_to(BASE / 'checkpoint', target_is_directory=True)
    (root / '.venv').symlink_to(BASE / '.venv', target_is_directory=True)
    plan = copy.deepcopy(read(PRIOR / 'experiment_plan.json'))
    weight_sha = sha(PARENT / 'adapter_model.safetensors')
    if weight_sha != plan['initial_adapter_sha256']:
        raise ValueError('Retained parent adapter changed')
    preserved = {}
    for arm in ARMS:
        shutil.copytree(PARENT, root / 'adapters' / arm)
        for path in (root / 'adapters' / arm).iterdir():
            if path.is_file():path.chmod(0o444);preserved[str(path)]=sha(path)
    tasks = []
    old_tasks = {task['id']:task for task in plan['evaluation']['tasks']}
    for identity in TASKS:
        task = copy.deepcopy(old_tasks[identity])
        source = Path(task['reference_plan'])
        if sha(source) != task['reference_sha256']:raise ValueError('Fixed reference changed')
        target = root / 'task_refs' / identity / source.parent.name / 'plan.json'
        target.parent.mkdir(parents=True)
        shutil.copyfile(source,target);target.chmod(0o444)
        task['reference_plan']=str(target)
        tasks.append(task)
        preserved.update({str(source):sha(source),str(target):sha(target)})
    plan.update(created_berlin=now(),scope='same-weight runtime diagnosis; zero training',
                weights_sha256=weight_sha,weights_source=str(PARENT))
    plan['evaluation'].update(arms=list(ARMS), tasks=tasks, paired_tasks=4,
        adapter_paths={arm:str(root / 'adapters' / arm) for arm in ARMS},
        runtime_variants={ARMS[0]:'frozen_v2',ARMS[1]:'coffee_goal_recovery'},
        start_mismatch_policy='record_and_exclude',
        comparison_scope='four fixed exposed development cases; same weights, pending-goal context plus truthful FIND vs current runtime')
    write(root / 'experiment_plan.json',plan);(root / 'experiment_plan.json').chmod(0o444)
    for path in (PARENT / 'adapter_model.safetensors',PRIOR / 'experiment_plan.json',
                 root / 'experiment_plan.json',PROJECT / 'baselines/parser_feedback_v2/lock.json'):
        preserved[str(path)]=sha(path)
    # Pin every externally referenced setup/cache/placement proof input already
    # validated by the preceding immutable training preparation.
    for path,digest in read(PRIOR / 'pipeline_manifest.json')['preserved_input_sha256'].items():
        if sha(path)!=digest:raise ValueError('Preserved prior setup/input changed: '+path)
        preserved[path]=digest
    write(root / 'manifest.json',dict(created_berlin=now(),
        source_sha256={str(p):sha(p) for p in (root / 'source').iterdir()},input_sha256=preserved))
    code = ('from pathlib import Path; import evaluate_coffee_goal_recovery; '
        'from verify_coffee_teacher import snapshot; from coffee_goal_patch import apply; '
        'from coffee_training_common import read; '
        f'r=Path({str(root)!r}); '
        'lock=read("'+str(PROJECT/'baselines/parser_feedback_v2/lock.json')+'"); '
        'snapshot(Path(lock["artifact_root"])/"payload/benchmark",r/"bootstrap/benchmark"); '
        'apply(r/"bootstrap/benchmark",r/"source/coffee_task_state.py",r/"source/coffee_goal_recovery.py"); '
        'import sys; sys.path.insert(0,str(r/"bootstrap/benchmark")); '
        'from AsgardBench.scenario import Scenario; from AsgardBench.player import Player; '
        'from AsgardBench.Model.coffee_goal_recovery import install; install(Scenario,Player,r/"bootstrap")')
    env = dict(os.environ,HOUSEHOLD_AGENT_PROJECT=str(PROJECT),PYTHONDONTWRITEBYTECODE='1',
               PYTHONPATH=str(root/'source'))
    with (root / 'bootstrap.log').open('w') as stream:
        boot = subprocess.run([str(PROJECT.parent/'AsgardBench/.venv/bin/python'),'-B','-c',code],
            cwd=root/'source',env=env,stdout=stream,stderr=subprocess.STDOUT,timeout=60)
    write(root/'bootstrap_result.json',dict(passed=boot.returncode==0,exit_code=boot.returncode))
    if boot.returncode:raise ValueError('Real frozen worker bootstrap failed; no inference launched')
    persist(root,dict(state='prepared',phase='awaiting_launch',training_started=False))
    with (root/'supervisor.log').open('w') as stream:
        child = subprocess.Popen([str(BASE/'.venv/bin/python'),'-B',str(root/'source/run_coffee_goal_recovery.py'),
            '--job',str(root),'--run'],cwd=PROJECT,env=env,stdin=subprocess.DEVNULL,
            stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
    write(root/'launch.json',dict(pid=child.pid,started_berlin=now()))
    subprocess.run([sys.executable,'-B',str(PROJECT/'scripts/check_background_progress.py'),
                    '--track',str(root)],check=True,stdout=subprocess.DEVNULL)
    print(dict(job=str(root),pid=child.pid))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job',type=Path,required=True)
    parser.add_argument('--run',action='store_true')
    args=parser.parse_args()
    if args.run:sys.exit(run(args.job.resolve()))
    launch(args.job)
