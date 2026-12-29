#!/usr/bin/env python3
"""Single paired coffee comparison with identical retained weights, no training."""
import argparse
import difflib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
import traceback

from coffee_training_common import PROJECT, now, read, sha, write

PREVIOUS = PROJECT / 'results/coffee_recovery_curriculum_20261226T135250+0100'
TRAIN = PREVIOUS / 'training'
WEIGHT = '9af20b5e1550d75964f6174f7e47fc1b70eddc0aa6b6333ff429dc9c88ef8813'
ARMS = ('placement_feedback', 'coffee_brew_guard')
TASKS = ('original_16', 'original_17', 'original_18', 'extra_dirty_19', 'extra_empty_26',
         'extra_prefilled_3', 'heldout_dirty_2', 'heldout_empty_9', 'heldout_prefilled_16')
REPORT = PROJECT / 'reports/coffee_brew_guard_2026-12-27.md'
LOCK = PROJECT / 'baselines/parser_feedback_v2/lock.json'
SHARED = ('coffee_training_common.py', 'coffee_placement_guard.py', 'coffee_scene_setup.py',
          'coffee_scene_cache.py', 'coffee_replay_state.py', 'coffee_start_matching.py',
          'verify_coffee_teacher.py')
NEW = ('coffee_state_patch.py', 'coffee_action_patch.py', 'coffee_brew_guard.py',
       'run_coffee_brew_guard.py')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(4 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def idle():
    pids = subprocess.check_output(['nvidia-smi','--query-compute-apps=pid',
                                    '--format=csv,noheader,nounits'], text=True)
    require(not pids.strip(), 'GPU busy, refusing overlap')


def render(root, status):
    status['updated_berlin'] = now()
    comparison = root / 'evaluation/comparison.json'
    rows = read(comparison)['tasks'] if comparison.exists() else []
    status['rollouts_saved'] = sum(a in r for r in rows for a in ARMS)
    lines = ['# Coffee brewing safeguard comparison', '',
             f"**{status['state']}** · {status['phase']} · {status['rollouts_saved']}/18 rollouts saved · {now()}", '',
             'Both arms use the retained Qwen adapter and corrected placement feedback. Only the second '
             'checks for interrupted brewing before mug storage. The official simulator counts each '
             'rejection as one failed decision. No automatic substitute, training or default change.', '',
             'The same nine previously evaluated cases run once per arm, alternating order. A pass requires '
             'official success, all goals and independent coffee consumption evidence. The comparison '
             'requires all starts matched under the existing physical and image rules, all three original '
             'cases passed by the guard, at least one gain, no losses and intact evidence. Unmatched pairs '
             'remain excluded. The earlier unpatched result is historical context only.', '',
             '| Task | Placement fix | Fix plus guard | Matched start |',
             '|---|---|---|---|']
    for task in TASKS:
        row = next((r for r in rows if r['episode'] == task), {})
        cells = [('pass' if row[a]['verified_full_success'] else 'fail') if a in row else 'pending'
                 for a in ARMS]
        lines.append('| ' + ' | '.join([task, *cells, str(row.get('matched_start','pending'))]) + ' |')
    if 'outcome' in status:
        o = status['outcome']
        lines += ['', f"Matched successes per arm were {o['matched_totals']}.",
                  f"Recorded gains were {o['gains']} and losses were {o['regressions']}.",
                  f"Selection rule passed = {o['meets_predeclared_selection_rule']}.",
                  f"The guard fired {o['storage_rejections']} times across the nine guard rollouts.",
                  f"Both arms together had {o['empty_hand_rejections']} empty-hand rejections.",
                  f"Verified {o['verified_requests']} model requests against prompts, images and responses."]
    if status['state'] == 'failed':
        lines += ['', 'Stopped. Preserve the attempt and inspect status.json and supervisor.log before any continuation.']
    lines += ['', f'Artifacts at `{root}`', '', '[Original diagnosis](coffee_action_feedback_2026-12-27.md)', '']
    for path in [root / 'report.md', REPORT]:
        tmp = path.with_suffix('.md.tmp')
        tmp.write_text('\n'.join(lines))
        tmp.replace(path)
    write(root / 'status.json', status)


def fixed_outcome(comparison):
    rows = comparison['tasks']
    require(comparison['state'] == 'completed' and comparison['source_unchanged'] is True
            and tuple(r['episode'] for r in rows) == TASKS, 'Missing task or benchmark drift')
    for row in rows:
        require(type(row['matched_start']) is bool and all(
            type(row[a]['verified_full_success']) is bool for a in ARMS), 'Incomplete result')
    matched = [r for r in rows if r['matched_start']]
    def totals(group):
        return {a: sum(r[a]['verified_full_success'] for r in group) for a in ARMS}
    def wins(a, b):
        return [r['episode'] for r in matched if r[a]['verified_full_success']
                and not r[b]['verified_full_success']]
    gains, losses = wins(ARMS[1], ARMS[0]), wins(*ARMS)
    primary = all(r[ARMS[1]]['verified_full_success'] for r in rows[:3])
    return dict(matched_task_count=len(matched), matched_totals=totals(matched),
                observed_totals=totals(rows), gains=gains, regressions=losses,
                primary_three_all_pass=primary, all_starts_matched=len(matched)==len(TASKS),
                meets_predeclared_selection_rule=bool(len(matched)==len(TASKS) and primary and gains and not losses),
                automatic_default_change=False, new_optimizer_updates=0)


def audit(root, plan):
    import evaluate_coffee_qlora as core
    from coffee_brew_guard import BrewGuard
    from coffee_start_matching import compare_capture_directories
    out = root / 'evaluation'
    c = read(out/'comparison.json')
    result = fixed_outcome(c)
    policy = plan['evaluation']['start_matching_policy']
    require(c['start_matching_policy'] == policy and c['matched_totals'] == result['matched_totals'],
            'Comparison totals or policy differ')
    events = [json.loads(line) for line in (out/'inference_events.jsonl').read_text().splitlines()]
    pos, receipts = 0, []
    for num, row in enumerate(c['tasks']):
        paths = [out / (row['episode']+'_'+a) for a in ARMS]
        match = compare_capture_directories(*paths, policy)
        require(match == row['start_match_report'] and row['matched_start'] == (match['matched']
                and row[ARMS[0]]['initial_pose'] == row[ARMS[1]]['initial_pose']), 'Start audit failed')
        for arm in core.evaluation_order(ARMS, num):
            job = out / (row['episode']+'_'+arm)
            require(read(job/'audit.json')['status'] == 'complete' and
                    core.summarize(job,row['task_name']) == row[arm], 'Result summary drift')
            require(read(job/'runtime_variant.json') == read(root/'bootstrap'/arm/'patch.json'),
                    'Unexpected runtime diff')
            expected = read(root/'bootstrap'/arm/'code.json')
            require(code_hashes(job/'benchmark') == expected, 'Worker source drift')
            p = Path(row[arm]['plan'])
            steps = read(p)['steps']
            files = sorted((p.parent/'state_feedback').glob('decision_*.json'))
            require(len(steps) == len(files) > 0, 'Missing decisions')
            guard = BrewGuard()
            storage, empty = [], []
            feedback = [read(f) for f in files]
            for i, (step, f, info) in enumerate(zip(steps, files, feedback)):
                n = i + 1
                event = events[pos]
                pos += 1
                images = [sha(p.parent/Path(info[k]).name) for k in ('previous_image','current_image') if info[k]]
                require(event['arm']==arm and event['prompt_sha256']==info['prompt_sha256']==sha(f.with_suffix('.txt'))
                        and event['response'].strip()==step['model_response'].strip()
                        and images==event['images_previous_then_current_sha256']
                        and images[-1]==sha(p.parent/step['image_filename']), f'Invalid request at {f}')
                state = info['state']
                error = feedback[n]['last_failure'] if n < len(steps) else None
                reason = None
                if step['action']=='put' and state['inventory_known'] and state['hand_available'] is True:
                    empty.append(n)
                    reason = 'No object held. PUT rejected. No action was executed.'
                elif arm == ARMS[1]:
                    reason = guard.rejection(step['task_description'],step['action'],step['object'],state)
                    if reason:
                        storage.append(n)
                if reason:
                    require(step['action_success'] is False and (n==len(steps) or error==reason)
                            and (n<len(steps) or reason in (step.get('log') or '')), f'Rejection mismatch at {f}')
                if error and error.startswith('Mug storage rejected.'):
                    require(reason == error, 'Unexpected storage intervention')
                guard.observe(step['action'],step['object'],step['action_success'],error)
            receipts.append(dict(task=row['episode'],arm=arm,plan_sha256=sha(p),requests=len(files),
                                 storage=storage,empty_hand=empty))
    require(pos==len(events),'Unexpected requests')
    write(root/'decision_audit.json', receipts)
    result.update(verified_requests=pos,storage_rejections=sum(len(r['storage']) for r in receipts),
                  empty_hand_rejections=sum(len(r['empty_hand']) for r in receipts))
    return result


def code_hashes(folder):
    base = folder/'AsgardBench'
    return {str(p.relative_to(base)):sha(p) for p in base.rglob('*')
            if p.is_file() and p.suffix in ('.py','.txt')}


def integrity(root):
    m = read(root/'manifest.json')
    return {key: all(digest(path)==expected for path, expected in m[key].items())
            for key in ('source_sha256','input_sha256')}


def bootstrap(root):
    import evaluate_coffee_qlora as core
    from coffee_action_patch import apply
    from verify_coffee_teacher import snapshot
    from coffee_start_matching import validate_policy
    from coffee_scene_setup import load_spec
    from coffee_scene_cache import preflight
    plan = read(root/'experiment_plan.json')
    e = plan['evaluation']
    require(core.evaluation_arms(plan)==list(ARMS), 'Expected two arms')
    tasks = core.evaluation_tasks(plan)
    require(tuple(t['id'] for t in tasks)==TASKS, 'Unexpected task order')
    validate_policy(e['start_matching_policy'])
    for item in e['scene_setup_repairs'].values():
        load_spec(item['spec'])
    source = Path(read(LOCK)['artifact_root'])/'payload/benchmark'
    preflight(source,[t['scene'] for t in tasks],e['scene_cache_extensions'])
    require(sha(root/'source/coffee_placement_guard.py')==e['placement_guard']['helper_sha256'],
            'Existing placement guard changed')
    for a in ARMS:
        require(core.evaluation_runtime_variant(plan,a)==a, 'Arm mapping error')
        folder = root/'bootstrap'/a
        snapshot(source, folder/'benchmark')
        write(folder/'patch.json',apply(folder/'benchmark',a))
        write(folder/'code.json',code_hashes(folder/'benchmark'))
        code = ('from AsgardBench.Model import model_tester; from AsgardBench.player import Player; '
                'from AsgardBench.scenario import Scenario; from coffee_placement_guard import install; '
                'from pathlib import Path; install(Scenario,Path.cwd().parent)')
        subprocess.run([str(folder/'benchmark/.venv/bin/python'),'-B','-c',code],
                       cwd=folder/'benchmark',check=True,timeout=60)
    write(root/'bootstrap_result.json',dict(passed=True,arms=ARMS,tasks=TASKS,checked=now()))
    return plan


def run(root):
    status = dict(state='running',phase='preflight',pid=os.getpid(),child_pid=None,
                  started_berlin=now(),training_started=False,new_optimizer_updates=0)
    child = None
    try:
        render(root,status)
        require(all(integrity(root).values()),'Preflight input/source mismatch')
        plan = bootstrap(root)
        idle()
        status['phase'] = 'official_evaluation'
        with (root/'evaluation.log').open('x') as log:
            child = subprocess.Popen([sys.executable,'-B',str(root/'source/evaluate_coffee_qlora.py'),
                '--job',str(root)],stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                start_new_session=True)
            status['child_pid'] = child.pid
            render(root,status)
            while child.poll() is None:
                try:
                    child.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    render(root,status)
        require(child.returncode==0,'Evaluator failed, see evaluation.log')
        status.update(phase='auditing',child_pid=None)
        render(root,status)
        outcome = audit(root,plan)
        status['integrity'] = integrity(root)
        require(all(status['integrity'].values()),'Final input/source mismatch')
        write(root/'outcome.json',outcome)
        status.update(phase='finished',state='completed',outcome=outcome)
    except Exception:
        status.update(state='failed',exception=traceback.format_exc())
        traceback.print_exc()
    finally:
        if child is not None and child.poll() is None:
            os.killpg(child.pid,signal.SIGTERM)
            child.wait(timeout=30)
        ready = root/'evaluation/server_ready.json'
        if ready.exists():
            pid = read(ready)['pid']
            cmd = Path('/proc')/str(pid)/'cmdline'
            if cmd.exists() and str(root).encode() in cmd.read_bytes() and b'--server' in cmd.read_bytes():
                os.kill(pid,signal.SIGTERM)
        status.update(child_pid=None,finished_berlin=now())
        render(root,status)
        with (PROJECT/'progress.md').open('a') as f:
            f.write(f"\n- [{now()}] Coffee brewing safeguard comparison {status['state']} in "
                    f"{status['phase']}. Saved {status['rollouts_saved']}/18 rollouts. "
                    f"Outcome {status.get('outcome','pending failure diagnosis')}. "
                    f"See reports/{REPORT.name} and {root}. No training or default change.\n")
    return int(status['state']!='completed')


def evaluator_source(old):
    # Keep the frozen bounded-start evaluator and its existing placement checks.
    # Only add the two explicit dispatch cases from the project evaluator.
    from coffee_state_patch import _replace_once
    old = _replace_once(old,"('frozen_v2','coffee_observed_state')",
                         "('frozen_v2','coffee_observed_state','placement_feedback','coffee_brew_guard')")
    anchor = "                else:write(job/'runtime_variant.json',{'variant':'frozen_v2','changed_files':[]})"
    return _replace_once(old,anchor,
        "                elif variant in ('placement_feedback','coffee_brew_guard'):\n"
        "                    from coffee_action_patch import apply\n"
        "                    write(job/'runtime_variant.json',apply(job/'benchmark',variant))\n"+anchor)


def prepare(root):
    src = root/'source'
    src.mkdir()
    m = PREVIOUS/'manifest.json'
    pm = TRAIN/'pipeline_manifest.json'
    require(sha(m)=='ad1bd2d9b25bbfca4f5b02c5fbb08f025b2f32f46f036a66e4ffa8537fb2c3ee'
            and sha(pm)=='42c226533bb8cf81eb2e4099c28a905f6acdae203702608f8f67c542d29e3264',
            'Original experiment manifest changed')
    parent = read(m)
    inputs = {**parent['frozen_source_sha256'], **read(pm)['plan_sha256'],
              str(m):sha(m), str(pm):sha(pm), str(LOCK):sha(LOCK)}
    for name in (*SHARED,'evaluate_coffee_qlora.py'):
        origin = PREVIOUS/'source'/name
        expected = parent['source_sha256'][str(origin)]
        require(sha(origin)==expected, f'Frozen evaluator source drift in {name}')
        inputs[str(origin)] = expected
        if name == 'evaluate_coffee_qlora.py':
            before = origin.read_text()
            after = evaluator_source(before)
            (src/name).write_text(after)
            (root/'evaluator.patch').write_text(''.join(difflib.unified_diff(
                before.splitlines(True),after.splitlines(True),fromfile='previous/'+name,tofile='current/'+name)))
        else:
            shutil.copyfile(origin,src/name)
    for name in NEW:
        shutil.copyfile(PROJECT/'scripts'/name,src/name)
    for file in src.iterdir():
        compile(file.read_text(),str(file),'exec')
        file.chmod(0o444)
    for name in ('.venv','checkpoint'):
        (root/name).symlink_to((TRAIN/name).resolve(),target_is_directory=True)
    preserved = parent['preserved_input_sha256']
    for p in (TRAIN/'checkpoint').iterdir():
        if p.is_file():
            inputs[str(root/'checkpoint'/p.name)] = (preserved[str(p)] if p.suffix=='.safetensors' else sha(p))
    plan = read(TRAIN/'experiment_plan.json')
    e = plan['evaluation']
    require(plan['initial_adapter_sha256']==WEIGHT and
            Path(e['adapter_paths']['current_adapter']) == TRAIN/'starting_adapter','Wrong adapter')
    for arm in ARMS:
        dest = root/'adapters'/arm
        shutil.copytree(TRAIN/'starting_adapter',dest)
        for file in dest.iterdir():
            file.chmod(0o444)
            inputs[str(file)] = preserved[str(TRAIN/'starting_adapter'/file.name)]
        require(sha(dest/'adapter_model.safetensors')==WEIGHT,'Retained weights mismatch')
    for task in e['tasks']:
        p = Path(task['reference_plan'])
        dest = root/'task_refs'/task['id']/p.parent.name/'plan.json'
        dest.parent.mkdir(parents=True)
        shutil.copyfile(p,dest)
        dest.chmod(0o444)
        inputs[str(dest)] = task['reference_sha256']
        task['reference_plan'] = str(dest)
    for spec in [*e['scene_cache_extensions'].values(),
                 *(v['spec'] for v in e['scene_setup_repairs'].values())]:
        inputs[spec['path']] = spec['sha256']
    e.update(arms=list(ARMS),adapter_paths={a:str(root/'adapters'/a) for a in ARMS},
             runtime_variants={a:a for a in ARMS},
             comparison_scope='Retained adapter with placement feedback versus same plus interrupted brew guard')
    plan.update(created_berlin=now(),scope='evaluation only, zero training',
                acceptance='all nine matched, all three original tasks pass, gains >=1, no losses, audits pass')
    write(root/'experiment_plan.json',plan)
    (root/'experiment_plan.json').chmod(0o444)
    inputs[str(root/'experiment_plan.json')] = sha(root/'experiment_plan.json')
    write(root/'manifest.json',dict(created_berlin=now(),input_sha256=inputs,
          source_sha256={str(file):sha(file) for file in src.iterdir()}))
    (root/'manifest.json').chmod(0o444)


def launch(root):
    require(root.parent==PROJECT/'results' and root.name.startswith('coffee_brew_guard_'),
            'Use a fresh coffee_brew_guard_ project job')
    with (PROJECT/'results/coffee_brew_guard.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
        idle()
        root.mkdir(exist_ok=False)
        try:
            prepare(root)
            render(root,dict(state='prepared',phase='frozen',training_started=False,new_optimizer_updates=0))
            subprocess.run(['python3','-B',str(PROJECT/'scripts/check_background_progress.py'),
                            '--track',str(root)],check=True,stdout=subprocess.DEVNULL)
            config = read(PROJECT/'results/background_followup/config.json')
            require(config['enabled'] and str(root) in config['jobs'] and os.access(config['codex'],os.X_OK),
                    'Local follow-up registration failed')
            env = dict(os.environ,HOUSEHOLD_AGENT_PROJECT=str(PROJECT),PYTHONPATH=str(root/'source'),
                       PYTHONDONTWRITEBYTECODE='1',HF_HUB_OFFLINE='1',HF_HUB_DISABLE_IMPLICIT_TOKEN='1',
                       TOKENIZERS_PARALLELISM='false',PYTORCH_ALLOC_CONF='expandable_segments:True')
            with (root/'supervisor.log').open('x') as log:
                child = subprocess.Popen([str(root/'.venv/bin/python'),'-B',str(root/'source'/Path(__file__).name),
                    '--job',str(root),'--run'],cwd=PROJECT,env=env,stdin=subprocess.DEVNULL,stdout=log,
                    stderr=subprocess.STDOUT,start_new_session=True,pass_fds=(lock.fileno(),))
        except Exception:
            render(root,dict(state='failed',phase='preparation',exception=traceback.format_exc(),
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
