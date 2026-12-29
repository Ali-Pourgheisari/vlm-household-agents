#!/usr/bin/env python3
"""Verify one declared scene correction using native teacher, replay and paired starts."""
import argparse
import copy
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback
from types import SimpleNamespace

from coffee_training_common import PROJECT, now, read, write, sha

CASE = dict(scene='FloorPlan9',condition='empty',seed=2026122402)
PRIOR = PROJECT/'results/coffee_takeover_training_cachefix_20261224T131418+0100'
DIAGNOSTIC = PROJECT/'results/coffee_floorplan9_placement_diagnosis_20261224T134600+0100/before_put.json'
REPORT = PROJECT/'reports/coffee_floorplan9_setup_repair_2026-12-24.md'
PHASES = ('generate','repair','replay','start_current','start_candidate')
MUTABLE = {'AsgardBench/Data/placement_cache.json','AsgardBench/Data/defective_containers.json'}


def worker(args):
    from coffee_scene_setup import install, raw
    bundle,phase = args.bundle.resolve(),args.worker
    sys.path.insert(0,str(bundle/phase/'benchmark'))
    from AsgardBench.scenario import Scenario
    spec = dict(path=str(args.scene_setup_spec.resolve()),sha256=args.scene_setup_sha256)
    install(Scenario,spec,bundle/phase)
    if not phase.startswith('start_'):
        from verify_coffee_teacher import worker as native_worker
        return native_worker(SimpleNamespace(bundle=bundle,worker=phase,scene=args.scene,
            condition=args.condition,seed=args.seed,path_compat=True,recovery_case=None))
    from AsgardBench.player import Player
    from AsgardBench.plan import Plan,PlanType
    from AsgardBench.Utils.config_utils import EvaluationConfig
    from verify_coffee_teacher import state
    plan = Plan.from_dict(read(bundle/'native_reference.json'))
    config,_ = EvaluationConfig.load_from_file(str(bundle/'reference_config.json'))
    pose = copy.deepcopy(plan.initial_pose)
    if pose:pose['standing']=pose.get('isStanding',True)
    player=None
    try:
        player=Player(plan,PlanType.REPLAY,config,save_directory=str(bundle/phase/'Test/Plans'),initial_pose=pose)
        image=player.start();image.save(bundle/phase/'initial.png')
        write(bundle/phase/'metadata.json',raw(player.scenario.controller))
        write(bundle/phase/'state.json',state(player.scenario))
        write(bundle/phase/'result.json',dict(state='passed',png_sha256=sha(bundle/phase/'initial.png'),
            agent=raw(player.scenario.controller)['agent'],player_steps=player.step_number,model_requests=0))
    finally:
        if player is not None:player.scenario.controller.stop()
    return 0


def persist(root,status):
    status['updated_berlin']=now();write(root/'status.json',status)
    text=('# FloorPlan9 scene setup repair\n\n'
        f"Status: **{status['state']}**; phase **{status['phase']}**; updated {now()}.\n\n"
        'Explicit corrected setup, distinct from the original failed FloorPlan9. One fixed '
        'metadata-derived vertical lift of the CoffeeMachine using collision-checked '
        'TeleportObject (forceAction=False), then a metadata refresh. Machine rotation and '
        'horizontal position remain the declared diagnostic values. Only this fixture is '
        'made kinematic. No other object is directly moved or removed. Normal agent '
        'PutObject remains forceAction=False. Setup operations occur before agent observation '
        'and are declared separately from task actions. Original scene/seed/goals and all '
        'failed attempts are preserved. No new coffee training labels or model updates.\n\n'
        'Gates: successful full native coffee task; repaired action tape and separate '
        'official replay within the original native soft budget; two fresh official Player '
        'initializations with identical initial PNG/agent pose and repaired fixture pose.\n\n'
        f"Stages: `{status.get('stages')}`\n\nResult: `{status.get('verification')}`\n\n"
        f"Integrity: `{status.get('integrity')}`\n\nFailure: `{status.get('exception')}`\n\nArtifacts: `{root}`.\n")
    (root/'report.md').write_text(text);REPORT.write_text(text)


def run(root):
    from verify_coffee_teacher import inventory,summarize,native_action_limit
    from collect_coffee_takeovers import stripped_reference
    from run_coffee_takeover_training import stop_group
    intent,manifest=read(root/'intent.json'),read(root/'manifest.json')
    status=dict(state='running',phase='preflight',pid=os.getpid(),child_pid=None,stages={},
        started_berlin=now(),training_started=False,new_optimizer_updates=0)
    child=None
    try:
        for phase in PHASES:
            work=root/phase
            if phase in ('repair','replay'):
                candidates=list((root/('generate/dataset' if phase=='repair' else 'repair/Test')).rglob('plan.json'))
                candidates=[p for p in candidates if 'new_plans' not in p.parts]
                if len(candidates)!=1 or read(candidates[0]).get('task_failed'):
                    raise ValueError('Previous full task did not yield one valid native/repaired reference')
                if phase=='replay':
                    summary=summarize(root)['repair']
                    if not(summary['full_task_pass'] and summary['all_replay_actions_successful']
                            and summary['verified_coffee_events'] and summary['steps']<=status['native_soft_budget']):
                        raise ValueError('Repaired tape failed original goals/actions/coffee/budget')
                target=work/'dataset/teacher'/candidates[0].parent.name
                target.mkdir(parents=True);shutil.copyfile(candidates[0],target/'plan.json')
            env=dict(os.environ,HOUSEHOLD_AGENT_PROJECT=str(PROJECT),PYTHONDONTWRITEBYTECODE='1',
                ASGARDBENCH_DATA_DIR=str(work/'dataset'),ASGARDBENCH_TEST_DIR=str(work/'Test'),
                PYTHONPATH=str(work/'benchmark'),ASGARDBENCH_QUIET='1',PYTHONUNBUFFERED='1',
                OPENAI_BASE_URL='http://127.0.0.1:1/v1',OPENAI_API_KEY='unused')
            command=['xvfb-run','-a','uv','run','--project',str(work/'benchmark'),'--no-sync','python','-B',
                str(root/'source/verify_coffee_scene_setup.py'),'--worker',phase,'--bundle',str(root),
                '--scene',CASE['scene'],'--condition',CASE['condition'],'--seed',str(CASE['seed']),
                '--scene-setup-spec',intent['scene_setup']['path'],'--scene-setup-sha256',intent['scene_setup']['sha256']]
            status.update(phase=phase,phase_started_berlin=now());persist(root,status)
            with (work/'console.log').open('w') as stream:
                child=subprocess.Popen(command,cwd=work/'benchmark',env=env,stdout=stream,
                    stderr=subprocess.STDOUT,start_new_session=True)
                status['child_pid']=child.pid;deadline=time.monotonic()+900
                while child.poll() is None:
                    persist(root,status)
                    if time.monotonic()>deadline:raise TimeoutError('One setup verification phase timed out; no retry')
                    time.sleep(2)
            status['child_pid']=None;status['stages'][phase]=dict(exit_code=child.returncode)
            if child.returncode:raise ValueError('Setup verification worker failed: '+phase)
            if phase=='generate':
                summary=summarize(root)['generate']
                if not(summary['full_task_pass'] and summary['verified_coffee_events']):
                    raise ValueError('Corrected native task failed original goals/actual coffee')
                paths=list((work/'dataset').glob('*/plan.json'))
                if len(paths)!=1:raise ValueError('Expected exactly one native reference')
                reference,count=stripped_reference(read(paths[0]));write(root/'native_reference.json',reference)
                status.update(native_reference_steps=count,native_soft_budget=native_action_limit(count))
        summary=summarize(root);replay=summary['replay']
        a,b=(read(root/p/'result.json') for p in ('start_current','start_candidate'))
        setups=[read(root/p/'scene_setup_repair.json') for p in PHASES]
        checks=dict(native_full_task=summary['generate']['full_task_pass'],
            replay_full_task=replay['full_task_pass'],replay_all_actions=replay['all_replay_actions_successful'],
            replay_actual_coffee=bool(replay['verified_coffee_events']),
            replay_labels_valid=replay['model_action_labels_valid'],
            replay_within_native_budget=replay['steps']<=status['native_soft_budget'],
            paired_initial_png=a['png_sha256']==b['png_sha256'],paired_initial_agent=a['agent']==b['agent'],
            paired_zero_model_actions=a['player_steps']==b['player_steps']==0,
            same_fixture_pose=all(all(s['machine_after'][key]==setups[0]['machine_after'][key]
                for key in ('name','position','rotation')) for s in setups),
            all_semantic_states_preserved=all(s['task_states_unchanged'] for s in setups))
        verification=dict(passed=all(checks.values()),checks=checks,summary=summary,
            scene_setup=intent['scene_setup'],native_reference_sha256=sha(root/'native_reference.json'),
            native_reference_steps=status['native_reference_steps'],native_soft_budget=status['native_soft_budget'],
            scope='corrected Floor9 setup only; no new training labels or student performance claim')
        write(root/'verification.json',verification);status['verification']=dict(passed=verification['passed'],checks=checks)
        if not verification['passed']:raise ValueError('Scene correction failed one or more unchanged proof gates')
        status.update(state='completed',phase='finished')
    except Exception:
        status.update(state='failed',exception=traceback.format_exc());traceback.print_exc()
    finally:
        if child is not None and child.poll() is None:stop_group(child)
        checks=dict(source_unchanged=all(sha(p)==d for p,d in manifest['source_sha256'].items()),
            inputs_unchanged=all(sha(p)==d for p,d in manifest['input_sha256'].items()))
        checks['benchmark_unchanged']=all({k:v for k,v in inventory(Path(p)).items() if k not in MUTABLE}
            == {k:v for k,v in original.items() if k not in MUTABLE}
            for p,original in manifest['benchmark_sha256'].items())
        status['integrity']=checks
        if not all(checks.values()):status['state']='failed'
        status.update(child_pid=None,finished_berlin=now());persist(root,status)
        with (PROJECT/'progress.md').open('a') as log:
            log.write(f"\n- [{now()}] Floor9 versioned setup proof finalized {status['state']}; "
                f"verification{status.get('verification')}; integrity{checks}; artifacts {root}. "
                'Original failed scene preserved; no training updates or added labels.\n')
    return 0 if status['state']=='completed' else 1


def launch(root):
    from collect_coffee_takeovers import verify_archive,LOCK,SOURCES
    from run_coffee_takeover_training import EXTRA_SOURCES
    from verify_coffee_teacher import snapshot,inventory
    from coffee_scene_cache import apply_extension
    from coffee_scene_setup import build_spec
    frozen,_=verify_archive(read(LOCK));root.mkdir(parents=True,exist_ok=False)
    (root/'source').mkdir()
    names=tuple(dict.fromkeys(SOURCES+EXTRA_SOURCES+('coffee_scene_setup.py','verify_coffee_scene_setup.py')))
    for name in names:
        shutil.copyfile(PROJECT/'scripts'/name,root/'source'/name);(root/'source'/name).chmod(0o444)
    path=root/'fixture_repair.json';write(path,build_spec(DIAGNOSTIC));path.chmod(0o444)
    spec=dict(path=str(path),sha256=sha(path));cache=read(PRIOR/'intent_plan.json')['scene_cache_extensions']['FloorPlan9']
    write(root/'intent.json',dict(created_berlin=now(),case=CASE,scene_setup=spec,
        original_failed_job=str(PRIOR),all_phases=PHASES,no_outcome_selected_retries=True))
    write(root/'reference_config.json',read(LOCK)['config'])
    benchmarks={}
    for phase in PHASES:
        snapshot(frozen,root/phase/'benchmark')
        apply_extension(root/phase/'benchmark',cache,'FloorPlan9')
        benchmarks[str(root/phase/'benchmark')]=inventory(root/phase/'benchmark')
        for name in ('dataset','Test'):(root/phase/name).mkdir()
    inputs=[path,root/'intent.json',root/'reference_config.json',DIAGNOSTIC,PRIOR/'status.json',Path(cache['path'])]
    write(root/'manifest.json',dict(source_sha256={str(p):sha(p) for p in (root/'source').iterdir()},
        benchmark_sha256=benchmarks,input_sha256={str(p):sha(p) for p in inputs}))
    persist(root,dict(state='prepared',phase='awaiting_launch',stages={},training_started=False))
    with (root/'supervisor.log').open('w') as stream:
        child=subprocess.Popen([sys.executable,'-B',str(root/'source/verify_coffee_scene_setup.py'),
            '--job',str(root),'--run'],cwd=PROJECT,env=dict(os.environ,HOUSEHOLD_AGENT_PROJECT=str(PROJECT)),
            stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
    write(root/'launch.json',dict(pid=child.pid,started_berlin=now(),job=str(root)))
    print(dict(pid=child.pid,job=str(root)))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job',type=Path);parser.add_argument('--run',action='store_true')
    parser.add_argument('--worker',choices=PHASES);parser.add_argument('--bundle',type=Path)
    parser.add_argument('--scene',default=CASE['scene']);parser.add_argument('--condition',default=CASE['condition'])
    parser.add_argument('--seed',type=int,default=CASE['seed'])
    parser.add_argument('--scene-setup-spec',type=Path);parser.add_argument('--scene-setup-sha256')
    args=parser.parse_args()
    if args.worker:sys.exit(worker(args))
    if not args.job:parser.error('--job is required for launch/run')
    if args.run:sys.exit(run(args.job.resolve()))
    launch(args.job.resolve())
