#!/usr/bin/env python3
"""One fixed-seed observation run; stop at the first failed CoffeeMachine PUT.

No result is eligible for training, reference selection or model comparison.
The original failed evaluation stays failed. No simulator action is altered.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
import traceback
from types import SimpleNamespace

from coffee_training_common import PROJECT, now, read, write, sha

PRIOR = PROJECT / 'results/coffee_takeover_training_cachefix_20261224T131418+0100'
REPORT = PROJECT / 'reports/coffee_floorplan9_placement_diagnosis_2026-12-24.md'
MUTABLE = {'AsgardBench/Data/placement_cache.json', 'AsgardBench/Data/defective_containers.json'}


class Captured(BaseException):
    pass


def worker(root):
    sys.path.insert(0, str(root / 'generate/benchmark'))
    from ai2thor.controller import Controller
    from PIL import Image
    from verify_coffee_teacher import worker as native_worker
    original = Controller.step

    def observe(controller, *args, **kwargs):
        action = kwargs.get('action')
        target = kwargs.get('objectId')
        event = getattr(controller, 'last_event', None)
        objects = event.metadata.get('objects', []) if event is not None else []
        machine = next((o for o in objects if o['objectId'] == target
                        and o['objectType'] == 'CoffeeMachine'), None)
        watched = action == 'PutObject' and machine is not None
        if watched:
            before = json.loads(json.dumps(dict(event.metadata), allow_nan=False))
            before_image = Image.fromarray(event.frame.copy())
        answer = original(controller, *args, **kwargs)
        if watched and not answer.metadata.get('lastActionSuccess'):
            after = json.loads(json.dumps(dict(answer.metadata), allow_nan=False))
            write(root / 'before_put.json', before);write(root / 'after_put.json', after)
            before_image.save(root / 'before_put.png')
            Image.fromarray(answer.frame).save(root / 'after_put.png')
            write(root / 'failure.json', dict(action=action, object_id=target,
                error=after.get('errorMessage'), error_code=after.get('errorCode'),
                command=kwargs, captured_berlin=now(),
                inventory=after.get('inventoryObjects'),
                machine_before=machine,
                machine_after=next(o for o in after['objects'] if o['objectId'] == target)))
            # Stop before further navigation, cleanup, new labels or task selection.
            raise Captured()
        return answer

    Controller.step = observe
    case = read(root / 'intent.json')['case']
    try:
        code = native_worker(SimpleNamespace(bundle=root, worker='generate', scene=case['scene'],
            condition=case['condition'], seed=case['seed'], path_compat=True))
        write(root / 'diagnostic_result.json', dict(state='not_reproduced', native_worker_exit_code=code,
            eligible_for_training=False, eligible_as_reference=False))
    except Captured:
        write(root / 'diagnostic_result.json', dict(state='captured_first_put_failure',
            eligible_for_training=False, eligible_as_reference=False))
    return 0


def persist(root, status):
    status['updated_berlin'] = now();write(root / 'status.json', status)
    description = ('# FloorPlan9 coffee placement diagnostic\n\n'
        f"Status: **{status['state']}**; phase **{status['phase']}**; updated {now()}.\n\n"
        'One observational run with the original scene/seed and unchanged official teacher. '
        'Stop immediately after the first failed CoffeeMachine PutObject. Capture full raw '
        'metadata and screenshots before/after; change no simulator action. No generated '
        'output may be used for training, reference replacement or model comparison. '
        'The original failed evaluation remains failed.\n\n'
        f"Result: `{status.get('diagnostic')}`\n\nIntegrity: `{status.get('integrity')}`\n\n"
        f"Failure: `{status.get('exception')}`\n\nArtifacts: `{root}`.\n")
    (root / 'report.md').write_text(description);REPORT.write_text(description)


def supervise(root):
    from verify_coffee_teacher import inventory
    intent, manifest = read(root / 'intent.json'), read(root / 'manifest.json')
    status = dict(state='running', phase='capturing_put', pid=os.getpid(), child_pid=None,
        started_berlin=now(), training_started=False, new_optimizer_updates=0)
    child = None
    try:
        env = dict(os.environ, HOUSEHOLD_AGENT_PROJECT=str(PROJECT), PYTHONDONTWRITEBYTECODE='1',
            ASGARDBENCH_DATA_DIR=str(root / 'generate/dataset'), ASGARDBENCH_TEST_DIR=str(root / 'generate/Test'),
            PYTHONPATH=str(root / 'generate/benchmark'), ASGARDBENCH_QUIET='1', PYTHONUNBUFFERED='1',
            OPENAI_BASE_URL='http://127.0.0.1:1/v1', OPENAI_API_KEY='unused')
        command = ['xvfb-run','-a','uv','run','--project',str(root / 'generate/benchmark'),'--no-sync',
            'python','-B',str(root / 'source/diagnose_coffee_put.py'),'--job',str(root),'--worker']
        with (root / 'console.log').open('w') as stream:
            child = subprocess.Popen(command, cwd=root / 'generate/benchmark', env=env,
                stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
            status['child_pid'] = child.pid;deadline = time.monotonic() + 600
            while child.poll() is None:
                persist(root, status)
                if time.monotonic() > deadline:raise TimeoutError('One diagnostic exceeded ten minutes; no retry')
                time.sleep(2)
        status['worker_exit_code'] = child.returncode
        if child.returncode:raise ValueError('Diagnostic worker failed; preserve console.log')
        status['diagnostic'] = read(root / 'diagnostic_result.json')
        if (root / 'failure.json').exists():
            failure = read(root / 'failure.json')
            status['diagnostic'].update(error=failure['error'], object_id=failure['object_id'])
        status.update(state='completed', phase='finished')
    except Exception:
        status.update(state='failed', exception=traceback.format_exc());traceback.print_exc()
    finally:
        if child is not None and child.poll() is None:
            os.killpg(child.pid, signal.SIGTERM)
            try:child.wait(timeout=10)
            except subprocess.TimeoutExpired:os.killpg(child.pid, signal.SIGKILL);child.wait()
        after = inventory(root / 'generate/benchmark')
        status['integrity'] = dict(
            benchmark_unchanged={k:v for k,v in after.items() if k not in MUTABLE}
                == {k:v for k,v in manifest['benchmark_sha256'].items() if k not in MUTABLE},
            source_unchanged=all(sha(p)==digest for p,digest in manifest['source_sha256'].items()),
            inputs_unchanged=all(sha(p)==digest for p,digest in manifest['input_sha256'].items()))
        if not all(status['integrity'].values()):status['state']='failed'
        status.update(child_pid=None, finished_berlin=now());persist(root,status)
        with (PROJECT / 'progress.md').open('a') as log:
            log.write(f"\n- [{now()}] Floor9 observational placement diagnostic finalized {status['state']}; "
                f"result{status.get('diagnostic')}; integrity{status['integrity']}. "
                f"Artifacts {root}; no training/reference selection or original failure reclassification.\n")
    return 0 if status['state']=='completed' else 1


def launch(root):
    from collect_coffee_takeovers import verify_archive, LOCK
    from verify_coffee_teacher import snapshot, inventory
    from coffee_scene_cache import apply_extension
    prior = read(PRIOR / 'intent_plan.json')
    case = next(c for c in prior['heldout_tasks'] if c['id']=='heldout_empty_9')
    if case != dict(id='heldout_empty_9', scene='FloorPlan9', condition='empty', seed=2026122402):
        raise ValueError('Fixed original diagnostic scene/seed changed')
    frozen, _ = verify_archive(read(LOCK));root.mkdir(parents=True,exist_ok=False)
    snapshot(frozen,root / 'generate/benchmark')
    for name in ('dataset','Test'):(root / 'generate' / name).mkdir()
    (root / 'source').mkdir()
    for name in ('diagnose_coffee_put.py','coffee_training_common.py','verify_coffee_teacher.py'):
        shutil.copyfile(PROJECT / 'scripts' / name,root / 'source' / name)
        (root / 'source' / name).chmod(0o444)
    spec = prior['scene_cache_extensions']['FloorPlan9']
    cache = apply_extension(root / 'generate/benchmark',spec,'FloorPlan9')
    write(root / 'intent.json',dict(created_berlin=now(), prior_job=str(PRIOR), case=case,
        cache=cache, diagnostic_only=True, eligible_for_training=False, eligible_as_reference=False,
        stop_at_first_failed_coffee_machine_put=True, no_direct_state_edits=True))
    inputs = [PRIOR / 'intent_plan.json',PRIOR / 'status.json',Path(spec['path']),root / 'intent.json']
    write(root / 'manifest.json',dict(benchmark_sha256=inventory(root / 'generate/benchmark'),
        source_sha256={str(p):sha(p) for p in (root / 'source').iterdir()},
        input_sha256={str(p):sha(p) for p in inputs}))
    persist(root,dict(state='prepared',phase='awaiting_launch',training_started=False,new_optimizer_updates=0))
    with (root / 'supervisor.log').open('w') as stream:
        child = subprocess.Popen([sys.executable,'-B',str(root / 'source/diagnose_coffee_put.py'),
            '--job',str(root),'--supervise'],cwd=PROJECT,env=dict(os.environ,HOUSEHOLD_AGENT_PROJECT=str(PROJECT)),
            stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
    write(root / 'launch.json',dict(pid=child.pid,started_berlin=now(),job=str(root)))
    print(dict(pid=child.pid,job=str(root)))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--job',type=Path,required=True)
    parser.add_argument('--worker',action='store_true');parser.add_argument('--supervise',action='store_true')
    args=parser.parse_args();root=args.job.resolve()
    if args.worker:sys.exit(worker(root))
    if args.supervise:sys.exit(supervise(root))
    launch(root)
