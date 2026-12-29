#!/usr/bin/env python3
"""Frozen, balanced five-task comparison of preserved parser-v2 and memory-v4.

No feature patches or automatic episode retries: each job runs an archived
official-runner variant on a fresh copy of the same starting caches/dataset.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.request

import run_development_baseline as baseline
from run_detailed_feedback import verify_hashes, verify_server

PROJECT = Path(__file__).resolve().parents[1]
BASE = PROJECT/'results/development_baseline_20261203T075704Z'
SOURCES = {'old': PROJECT/'results/parser_feedback_20261212T194050_973870Z',
           'new': PROJECT/'results/episode_memory_20261213T132715_545757Z'}
SALT = 'old-new-five-coffee-v1:'
LABEL = 'Five-task old/new comparison'


def select_tasks(manifest):
    tasks = [t for t in manifest['development_tasks']+manifest['reserved_tasks']
        if t['family'] == 'coffee' and t['task_name'] != 'coffee__Mug(d)_FloorPlan7_V1']
    rank = lambda t: hashlib.sha256((SALT+t['task_name']).encode()).hexdigest()
    selected = sorted([t for t in tasks if '__Mug(d)_' in t['task_name']], key=rank)[:2]
    scenes = {t['scene'] for t in selected}
    for task in sorted([t for t in tasks if '__has_coffee_' in t['task_name']], key=rank):
        if task['scene'] not in scenes:
            selected.append(task)
            scenes.add(task['scene'])
        if len(selected) == 4:
            break
    selected += sorted([t for t in tasks if '__empty_' in t['task_name'] and t['scene'] not in scenes], key=rank)[:1]
    assert len(selected) == 5 and len({t['scene'] for t in selected}) == 5
    return sorted(selected, key=lambda t: t['task_name'])


def prepare():
    original = json.loads((BASE/'manifest.json').read_text())
    tasks = select_tasks(original)
    manifests = {arm: json.loads((source/'manifest.json').read_text()) for arm, source in SOURCES.items()}
    for arm, source in SOURCES.items():
        verify_hashes(source/'frozen_benchmark', manifests[arm]['frozen_sha256'])
        verify_hashes(Path(manifests[arm]['benchmark']), manifests[arm]['external_sha256'])
        assert manifests[arm]['baseline_config'] == manifests['old']['baseline_config']
    for name in manifests['old']['frozen_sha256']:
        if name.startswith('AsgardBench/Data/'):
            assert manifests['old']['frozen_sha256'][name] == manifests['new']['frozen_sha256'][name], name
    for task in tasks:
        assert baseline.digest(Path(original['benchmark'])/task['source']) == task['sha256']
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
    root = PROJECT/'results'/f'five_coffee_comparison_{stamp}'
    root.mkdir()
    verify_server(root, BASE)
    schedule = []
    for number, task in enumerate(tasks, 1):
        order = ['old', 'new'] if number % 2 else ['new', 'old']
        for arm in order:
            schedule.append(dict(pair=number, arm=arm, job=f'pair_{number:02d}_{arm}', task_name=task['task_name']))
    parent = dict(project=str(PROJECT),source_baseline=str(BASE),created_berlin=baseline.now(), selection_salt=SALT,
        selection_rule='Exclude prior task-03; two dirty-mug, two prefilled, one empty; ascending salted SHA-256 within strata, unique scenes; final task-name sort',
        source_variants={arm: str(p) for arm, p in SOURCES.items()},
        source_hashes={arm: m['frozen_sha256'] for arm, m in manifests.items()},
        model_config=manifests['old']['baseline_config'], tasks=tasks, schedule=schedule,
        scope='Five diagnostic coffee tasks; previously evaluated full-suite data, not unseen holdout. One fresh episode per variant per task; no ablation or reliability claim.',
        success_policy='Primary: reported official-runner task pass for each preserved variant; also report original final-goal conditions separately because v4 adds an ordered-evidence completion gate',
        controls='Identical task bytes/seeds/initial poses/config/model and starting caches; fresh process/cache copy each job; sequential single GPU; alternating first arm; no feature changes or episode retries')
    baseline.save(root/'manifest.json', parent)
    shutil.copy2(__file__, root/'compare_five_coffee.py')
    shutil.copy2(baseline.__file__, root/'run_development_baseline.py')
    shutil.copy2(PROJECT/'scripts/run_detailed_feedback.py', root/'run_detailed_feedback.py')
    shutil.copy2(PROJECT/'scripts/run_benchmark.py', root/'launcher_snapshot.py')
    for item in schedule:
        arm, number = item['arm'], item['pair']
        job = root/'jobs'/item['job']
        job.mkdir(parents=True)
        shutil.copytree(SOURCES[arm]/'frozen_benchmark', job/'frozen_benchmark', symlinks=True)
        source_manifest = manifests[arm]
        m = dict(source_manifest, project=str(PROJECT), created_berlin=baseline.now(),
            progress_label=f'{LABEL} pair {number:02d} {arm}',
            development_tasks=[tasks[number-1]], comparison_arm=arm, comparison_pair=number,
            preserved_variant_source=str(SOURCES[arm]), comparison_root=str(root))
        # The archived pilot selected development task 03; that ID describes
        # the source experiment, not these newly selected task datasets.
        m['source_variant_pilot_original_ids']=m.pop('selected_original_task_ids',None)
        baseline.save(job/'manifest.json', m)
        baseline.save(job/'summary.json', dict(state='prepared', planned=1, completed=0, updated_berlin=baseline.now(), tasks=[]))
        shutil.copy2(root/'launcher_snapshot.py', job/'launcher_snapshot.py')
    baseline.save(root/'summary.json', dict(state='prepared', completed_jobs=0, planned_jobs=10, completed_pairs=0, updated_berlin=baseline.now()))
    baseline.progress(PROJECT, f'Prepared five fixed fresh task pairs (10 episodes), preserved old parser-v2 versus new memory-v4; balanced order and identical config/starting cache/task hashes verified. Manifest: {root.relative_to(PROJECT)}/manifest.json. No inference yet.', LABEL)
    print(root, flush=True)
    return root


def goal_summary(goal):
    states = {(g['object_type'], g['state']): g['outcome'] == 'success' for g in goal['state_goals']}
    action = goal.get('action_goals', {})
    flags = [g.get('outcome') == 'success' for kind in ('state_goals','location_goals','put_away_goals','contents_goals') for g in goal.get(kind, [])]
    flags += [v is True for v in action.values()]
    return dict(benchmark_drink_coffee=action.get('Drink Coffee'),
        mug_clean=states.get(('Mug','isDirty')), mug_empty=states.get(('Mug','isFilledWithLiquid')),
        mug_stored=all(g['outcome']=='success' for g in goal.get('put_away_goals', []) if g['object_type']=='Mug'),
        faucet_off=states.get(('Faucet','isToggled')), coffee_machine_off=states.get(('CoffeeMachine','isToggled')),
        original_goal_conditions_met=bool(flags) and all(flags), goal_conditions_met=sum(flags), total_goal_conditions=len(flags))


def validate_job(job):
    m = json.loads((job/'manifest.json').read_text())
    s = json.loads((job/'summary.json').read_text())
    assert s.get('complete') and s['external_hash_changes']==[]
    p, = (job/'tasks/01/run').glob('**/Plans/*/plan.json')
    plan = json.loads(p.read_text()); steps = plan['steps']; result, = s['tasks']
    assert len(steps) == result['recorded_decisions']
    controller = 0
    navigation = []
    previous_events = []
    images = []
    for n, step in enumerate(steps, 1):
        prefix = p.parent/'state_feedback'/f'decision_{n:04d}'
        state = json.loads(prefix.with_suffix('.json').read_text())
        assert baseline.digest(prefix.with_suffix('.txt')) == state['prompt_sha256'], n
        is_controller = state.get('decision_source')=='controller_visibility_recovery'
        assert (step['model_response'] is None) is is_controller, n
        assert state.get('model_request_sent',True) is (not is_controller)
        controller += is_controller
        record = {'decision':n}
        for key in ('current_image','previous_image'):
            original = state[key]
            if original is None:
                record[key] = None
                continue
            path = Path(original)
            if not path.exists():path = p.parent/path.name
            assert path.is_file(),original
            before = p.parent/(step['image_filename'] if key=='current_image' else steps[n-2]['image_filename'])
            assert baseline.digest(path) == baseline.digest(before), (n,key)
            record[key] = dict(recorded=original,resolved_relative_to_bundle=str(path.relative_to(job)),sha256=baseline.digest(path))
        images.append(record)
        if m['comparison_arm']=='new':
            after = json.loads((p.parent/'state_feedback'/f'decision_{n:04d}_memory_after.json').read_text())
            assert after['step']==n and state['episode_memory']['step']==n-1
            events=after['navigation_events']
            assert events[:len(previous_events)]==previous_events
            navigation.extend(dict(e,decision=n) for e in events[len(previous_events):])
            previous_events=events
            if result['passed'] and n==len(steps):assert after['progress']['completion_ready']
    for rel, expected in m['frozen_sha256'].items():
        assert baseline.digest(job/'frozen_benchmark'/rel)==expected,rel
        if rel not in result['cache_files_changed']:
            assert baseline.digest(job/'tasks/01/benchmark'/rel)==expected,rel
    assert all(json.loads(c.read_text())==m['baseline_config'] for c in (job/'tasks/01/run').rglob('config.json'))
    live=json.loads((job/'server_ps_live.json').read_text())
    assert any(model['name']==m['baseline_config']['model'] and model.get('context_length')==16384 for model in live['models'])
    augmented = dict(result, **goal_summary(plan['goal']), controller_actions=controller,
        model_decisions=len(steps)-controller, memory_navigation_attempts=len(navigation),
        memory_navigation_reuses=sum(e['reused'] for e in navigation), final_goal=plan['goal'],
        initial_image_sha256=images[0]['current_image']['sha256'], initial_pose=steps[0]['pose'])
    baseline.save(job/'validation.json',dict(validated=True,prompt_hashes_verified=len(steps),
        all_input_image_bytes_verified=True,source_config_integrity_verified=True,
        model_controller_attribution_verified=True,live_context_length=16384,navigation=navigation))
    baseline.save(job/'image_reference_resolution.json',images)
    baseline.save(job/'comparison_result.json',augmented)
    return augmented


def comparison(root):
    manifest=json.loads((root/'manifest.json').read_text())
    pairs=[]
    for number,task in enumerate(manifest['tasks'],1):
        row=dict(pair=number,task_name=task['task_name'],scene=task['scene'])
        for arm in ('old','new'):
            path=root/'jobs'/f'pair_{number:02d}_{arm}'/'comparison_result.json'
            row[arm]=json.loads(path.read_text()) if path.exists() else None
        pairs.append(row)
        if row['old'] and row['new'] and 'initial_image_sha256' in row['old']:
            row['initial_image_identical']=row['old']['initial_image_sha256']==row['new']['initial_image_sha256']
            row['initial_pose_identical']=row['old']['initial_pose']==row['new']['initial_pose']
    complete=[r for r in pairs if r['old'] and r['new']]
    totals={}
    for arm in ('old','new'):
        rows=[r[arm] for r in complete]
        totals[arm]=dict(evaluated=len(rows),passed=sum(r['passed'] for r in rows),
            original_goal_conditions_met=sum(r['original_goal_conditions_met'] for r in rows),
            actions=sum(r['steps'] for r in rows),invalid_responses=sum(r['invalid_responses'] for r in rows),
            repeated_failed_pairs=sum(r['consecutive_identical_failed_actions'] for r in rows),
            drink_coffee=sum(r['benchmark_drink_coffee'] is True for r in rows),
            mug_clean=sum(r['mug_clean'] is True for r in rows),mug_stored=sum(r['mug_stored'] is True for r in rows))
    transitions={key:0 for key in ('both_pass','old_only','new_only','both_fail')}
    for row in complete:
        transitions['both_pass' if row['old']['passed'] and row['new']['passed'] else
            'old_only' if row['old']['passed'] else 'new_only' if row['new']['passed'] else 'both_fail']+=1
    data=dict(updated_berlin=baseline.now(),complete=len(complete)==5,completed_pairs=len(complete),
              totals_on_completed_pairs=totals,transitions=transitions,tasks=pairs,caveat=manifest['scope'])
    baseline.save(root/'comparison.json',data)
    lines=['# Frozen old/new five-coffee-task comparison','',
        'Old: preserved parser-feedback v2. New: preserved memory v4 including visibility recovery and ordered-evidence gate.',
        '',f'Completed pairs: {len(complete)}/5. Only completed pairs enter aggregate totals.','',
        '| Task | Old result | New result | Actions old/new | Invalid old/new | Coffee drunk old/new | Mug clean old/new | Stored old/new |',
        '| --- | --- | --- | --- | --- | --- | --- | --- |']
    flag=lambda v:'yes' if v is True else 'no' if v is False else 'unknown'
    for row in pairs:
        a,b=row['old'],row['new']
        result=lambda r:'pending' if r is None else 'PASS' if r['passed'] else 'FAIL ('+str(r['fail_reason'])+')'
        pair_value=lambda key:' / '.join('pending' if r is None else str(r[key]) for r in (a,b))
        pair_flag=lambda key:' / '.join('pending' if r is None else flag(r[key]) for r in (a,b))
        lines.append(f'| {row["task_name"]} | {result(a)} | {result(b)} | {pair_value("steps")} | {pair_value("invalid_responses")} | {pair_flag("benchmark_drink_coffee")} | {pair_flag("mug_clean")} | {pair_flag("mug_stored")} |')
    lines+=['','Totals on complete pairs:','', '```json',json.dumps(totals,indent=2),'```','',manifest['scope'],
        '', 'Coffee drunk is the official Drink Coffee goal flag; it is not independently audited liquid-consumption evidence. The new variant adds a stricter ordered-evidence completion gate; original final-goal satisfaction is also recorded separately.']
    (root/'comparison.md').write_text('\n'.join(lines)+'\n')
    return data


def run(root):
    global PROJECT,BASE
    manifest=json.loads((root/'manifest.json').read_text())
    PROJECT=Path(manifest['project'])
    BASE=Path(manifest['source_baseline'])
    summary=json.loads((root/'summary.json').read_text())
    assert summary['state']=='prepared','No automatic rerun or resume'
    summary.update(state='running',started_berlin=baseline.now())
    baseline.save(root/'summary.json',summary)
    try:
        for item in manifest['schedule']:
            job=root/'jobs'/item['job']
            verify_server(job,BASE)
            summary.update(current_job=item,updated_berlin=baseline.now())
            baseline.save(root/'summary.json',summary)
            command=[sys.executable,'-B',str(root/'run_development_baseline.py'),'--run-bundle',str(job)]
            with (job/'supervisor.log').open('w') as stream:
                child=subprocess.Popen(command,cwd=PROJECT,stdout=stream,stderr=subprocess.STDOUT)
                summary['supervisor_child_pid']=child.pid
                baseline.save(root/'summary.json',summary)
                while child.poll() is None:
                    try:
                        with urllib.request.urlopen('http://127.0.0.1:11435/api/ps',timeout=10) as response:
                            ps=json.load(response)
                        if any(m['name']==manifest['model_config']['model'] and m.get('context_length')==16384 for m in ps['models']):
                            baseline.save(job/'server_ps_live.json',ps)
                    except (OSError,ValueError) as error:
                        # Monitoring failures must not orphan or rerun an active
                        # benchmark process. Validate required live evidence at end.
                        summary['last_monitor_error']=f'{type(error).__name__}: {error}'
                    summary['updated_berlin']=baseline.now()
                    baseline.save(root/'summary.json',summary)
                    time.sleep(10)
            assert child.returncode==0,f'Job process failed: {item["job"]}; inspect supervisor/console log'
            result=validate_job(job)
            summary['completed_jobs']+=1
            comp=comparison(root)
            summary.update(completed_pairs=comp['completed_pairs'],updated_berlin=baseline.now())
            baseline.save(root/'summary.json',summary)
            baseline.progress(PROJECT,f'{item["job"]}: {"PASS" if result["passed"] else "FAIL"}, {result["steps"]} actions, {result["invalid_responses"]} invalid. Completed {summary["completed_jobs"]}/10 jobs, {comp["completed_pairs"]}/5 pairs. '+str((root/'comparison.md').relative_to(PROJECT)),LABEL)
        summary.update(state='complete',finished_berlin=baseline.now())
    except Exception as error:
        summary.update(state='stopped',error=f'{type(error).__name__}: {error}',finished_berlin=baseline.now())
        baseline.progress(PROJECT,f'Stopped without automatic rerun: {summary["error"]}; {summary["completed_jobs"]}/10 jobs completed.',LABEL)
    baseline.save(root/'summary.json',summary)
    comparison(root)
    return 0 if summary['state']=='complete' else 1


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-bundle',type=Path)
    args=parser.parse_args()
    if args.run_bundle:
        sys.exit(run(args.run_bundle.resolve()))
    prepare()
