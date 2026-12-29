#!/usr/bin/env python3
"""Fixed, model-free rendering diagnostic; never a task/reference acceptance run."""
import argparse
import copy
import os
from pathlib import Path
import shutil
import subprocess
import sys
import traceback

from coffee_training_common import PROJECT, now, read, write, sha

PRIOR = PROJECT/'results/coffee_floorplan9_setup_repair_20261224T143226+0100'
ARMS = ('start_current', 'start_candidate')
CONFIRMATION_ARMS = ARMS+('start_repeat_3', 'start_repeat_4')


def worker(root, arm):
    sys.path.insert(0, str(root/arm/'benchmark'))
    from ai2thor.controller import Controller
    intent = read(root/'intent.json')
    original_command = Controller.unity_command
    def unity_command(self, *args, **kwargs):
        return (original_command(self, *args, **kwargs)+intent.get('unity_arguments', [])
                +['-logFile',str(root/arm/'unity.log')])
    Controller.unity_command = unity_command
    commands = []
    original_step = Controller.step
    def trace_step(self, *args, **kwargs):
        commands.append(dict(args=list(args), kwargs=kwargs))
        answer = original_step(self, *args, **kwargs)
        write(root/arm/'commands.json', commands)
        return answer
    Controller.step = trace_step
    from AsgardBench.scenario import Scenario
    from AsgardBench.player import Player
    from AsgardBench.plan import Plan, PlanType
    from AsgardBench.Utils.config_utils import EvaluationConfig
    from coffee_scene_setup import install, raw
    from verify_coffee_teacher import state
    intent = read(root/'intent.json')
    install(Scenario, intent['scene_setup'], root/arm)
    config, _ = EvaluationConfig.load_from_file(str(root/'reference_config.json'))
    plan = Plan.from_dict(read(root/'native_reference.json'))
    pose = copy.deepcopy(plan.initial_pose)
    if pose: pose['standing'] = pose.get('isStanding', True)
    player = None
    try:
        player = Player(plan, PlanType.REPLAY, config,
                        save_directory=str(root/arm/'Test/Plans'), initial_pose=pose)
        if intent.get('probe_quality'):
            player.start().save(root/arm/'original_high.png')
            write(root/arm/'original_high_metadata.json',raw(player.scenario.controller))
            for command in (dict(action='ChangeQuality',quality=intent['probe_quality']),dict(action='Pass')):
                event=player.scenario.controller.step(**command)
                if not event.metadata['lastActionSuccess']:raise ValueError('Quality diagnostic command failed')
        if intent.get('canonical_pose'):
            player.start().save(root/arm/'before_pose_refresh.png')
            before=raw(player.scenario.controller);write(root/arm/'before_pose_refresh.json',before)
            agent=before['agent']
            event=player.scenario.controller.step(action='TeleportFull',position=agent['position'],
                rotation=agent['rotation'],horizon=agent['cameraHorizon'],standing=agent['isStanding'],forceAction=False)
            if not event.metadata['lastActionSuccess']:raise ValueError('Same-pose camera refresh failed')
        images = {}
        for label in ('baseline', 'seeded_1', 'seeded_2', 'seeded_3'):
            if label != 'baseline':
                for command in (dict(action='SetRandomSeed', seed=2026122402), dict(action='Pass')):
                    event = player.scenario.controller.step(**command)
                    if not event.metadata['lastActionSuccess']:
                        raise ValueError('Rendering diagnostic command failed: '+str(command))
            image = player.start()
            path = root/arm/(label+'.png'); image.save(path)
            write(root/arm/(label+'_metadata.json'), raw(player.scenario.controller))
            write(root/arm/(label+'_state.json'), state(player.scenario))
            images[label] = sha(path)
        write(root/arm/'result.json', dict(images=images, player_steps=player.step_number,
              model_requests=0, eligible_for_training=False, eligible_as_reference=False))
    finally:
        if player is not None: player.scenario.controller.stop()


def run(root):
    from verify_coffee_teacher import inventory
    status = dict(state='running', phase='render_diagnostic', pid=os.getpid(),
                  started_berlin=now(), training_started=False, new_optimizer_updates=0)
    manifest = read(root/'manifest.json')
    try:
        arms=read(root/'intent.json')['arms']
        for arm in arms:
            status['phase'] = arm; write(root/'status.json', status)
            work = root/arm
            env = dict(os.environ, HOUSEHOLD_AGENT_PROJECT=str(PROJECT), PYTHONDONTWRITEBYTECODE='1',
                ASGARDBENCH_DATA_DIR=str(work/'dataset'), ASGARDBENCH_TEST_DIR=str(work/'Test'),
                PYTHONPATH=str(work/'benchmark'), ASGARDBENCH_QUIET='1', PYTHONUNBUFFERED='1',
                OPENAI_BASE_URL='http://127.0.0.1:1/v1', OPENAI_API_KEY='unused')
            env.update(read(root/'intent.json')['render_environment'])
            command = ['xvfb-run','-a','uv','run','--project',str(work/'benchmark'),'--no-sync',
                'python','-B',str(root/'source/diagnose_coffee_render.py'), '--job',str(root),'--worker',arm]
            with (work/'console.log').open('w') as stream:
                done = subprocess.run(command, cwd=work/'benchmark', env=env, stdout=stream,
                                      stderr=subprocess.STDOUT, timeout=300)
            if done.returncode: raise ValueError('Rendering worker failed: '+arm)
        results=[read(root/p/'result.json') for p in arms]
        a,b=results[:2]
        status['comparison'] = dict(
            baseline_equal=a['images']['baseline']==b['images']['baseline'],
            all_seeded_equal=len({v for r in (a,b) for k,v in r['images'].items() if k!='baseline'})==1,
            paired_images={k:a['images'][k]==b['images'][k] for k in a['images']},
            zero_model_and_player_actions=all(r['player_steps']==r['model_requests']==0 for r in results),
            all_initial_equal=len({r['images']['baseline'] for r in results})==1,
            all_captures_equal=len({v for r in results for v in r['images'].values()})==1,
            fresh_processes=len(results))
        status.update(state='completed', phase='finished')
    except Exception:
        status.update(state='failed', exception=traceback.format_exc()); traceback.print_exc()
    finally:
        status['integrity'] = dict(
            source_unchanged=all(sha(p)==d for p,d in manifest['source_sha256'].items()),
            inputs_unchanged=all(sha(p)==d for p,d in manifest['input_sha256'].items()),
            benchmark_unchanged=all(inventory(Path(p))==d for p,d in manifest['benchmark_sha256'].items()))
        if not all(status['integrity'].values()): status['state']='failed'
        status['finished_berlin']=now(); write(root/'status.json',status)
        with (PROJECT/'progress.md').open('a') as log:
            log.write(f"\n- [{now()}] Model-free rendering diagnostic {status['state']}; "
                f"comparison{status.get('comparison')}; integrity{status['integrity']}; artifacts{root}. "
                'No task acceptance, training/reference selection, model requests or optimizer updates.\n')
    return 0 if status['state']=='completed' else 1


def launch(root, single_thread=False, fixed_hash=False, unity_direct=False, confirmation=False,
           probe_quality=None,clamped_gl=False,canonical_pose=False):
    from verify_coffee_teacher import snapshot, inventory
    from collect_coffee_takeovers import verify_archive, LOCK, SOURCES
    from run_coffee_takeover_training import EXTRA_SOURCES
    from coffee_scene_cache import apply_extension
    frozen, _ = verify_archive(read(LOCK))
    root.mkdir(parents=True, exist_ok=False); (root/'source').mkdir()
    names = tuple(dict.fromkeys(SOURCES+EXTRA_SOURCES+('diagnose_coffee_render.py',)))
    for name in names:
        shutil.copyfile(PROJECT/'scripts'/name,root/'source'/name); (root/'source'/name).chmod(0o444)
    cache = read(PROJECT/'results/coffee_takeover_training_cachefix_20261224T131418+0100/intent_plan.json')['scene_cache_extensions']['FloorPlan9']
    arms=CONFIRMATION_ARMS if confirmation else ARMS
    for arm in arms:
        snapshot(frozen,root/arm/'benchmark'); apply_extension(root/arm/'benchmark',cache,'FloorPlan9')
        for name in ('dataset','Test'): (root/arm/name).mkdir()
    for name in ('reference_config.json','native_reference.json'):
        shutil.copyfile(PRIOR/name,root/name)
    write(root/'intent.json',dict(created_berlin=now(), source_proof=str(PRIOR),
        scene_setup=read(PRIOR/'intent.json')['scene_setup'], eligible_for_training=False,arms=arms,
        probe_quality=probe_quality,
        canonical_pose=canonical_pose,
        eligible_as_reference=False, diagnostic_only=True, fixed_protocol=
        'Fixed fresh official Player starts; baseline, then three SetRandomSeed(2026122402)+Pass captures; no task actions',
        render_environment={**({'LP_NUM_THREADS':'1'} if single_thread else {}),
                            **({'PYTHONHASHSEED':'0'} if fixed_hash else {})},
        unity_arguments=(['-force-gfx-direct','-job-worker-count','1'] if unity_direct else [])
            +(['-force-glcore33','-force-clamped'] if clamped_gl else [])))
    inputs=[root/'intent.json',root/'reference_config.json',root/'native_reference.json',
            Path(read(root/'intent.json')['scene_setup']['path'])]
    write(root/'manifest.json',dict(source_sha256={str(p):sha(p) for p in (root/'source').iterdir()},
        input_sha256={str(p):sha(p) for p in inputs},
        benchmark_sha256={str(root/p/'benchmark'):inventory(root/p/'benchmark') for p in arms}))
    write(root/'status.json',dict(state='prepared',phase='awaiting_launch',training_started=False))
    with (root/'supervisor.log').open('w') as stream:
        child=subprocess.Popen([sys.executable,'-B',str(root/'source/diagnose_coffee_render.py'),
            '--job',str(root),'--run'],cwd=PROJECT,env=dict(os.environ,HOUSEHOLD_AGENT_PROJECT=str(PROJECT)),
            stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
    write(root/'launch.json',dict(pid=child.pid,job=str(root),started_berlin=now()))
    print(dict(pid=child.pid,job=str(root)))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job',type=Path,required=True);parser.add_argument('--run',action='store_true')
    parser.add_argument('--worker',choices=CONFIRMATION_ARMS);args=parser.parse_args();root=args.job.resolve()
    if args.worker: worker(root,args.worker)
    elif args.run: sys.exit(run(root))
    else: launch(root)
