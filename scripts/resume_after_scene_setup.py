#!/usr/bin/env python3
"""One fixed, detached handoff from a completed scene proof to the gated trainer."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback

from coffee_training_common import PROJECT, now, read, write, sha


def persist(root,status):
    status['updated_berlin']=now();write(root/'status.json',status)


def run(root):
    intent,manifest=read(root/'intent.json'),read(root/'manifest.json')
    status=dict(state='running',phase='waiting_for_scene_proof',pid=os.getpid(),
        started_berlin=now(),training_started=False,new_optimizer_updates=0)
    try:
        deadline=time.monotonic()+14400
        while True:
            if (not all(sha(p)==d for p,d in manifest['source_sha256'].items())
                    or sha(root/'intent.json')!=manifest['intent_sha256']):
                raise ValueError('Frozen continuation source/intent changed')
            proof=read(Path(intent['proof'])/'status.json')
            status['proof']={k:proof.get(k) for k in ('state','phase','verification','exception')}
            persist(root,status)
            if proof['state']=='failed':raise ValueError('Scene proof failed; no training launch or retry')
            if proof['state']=='completed':
                from run_coffee_takeover_training import alive
                if not alive(proof.get('pid')):break
            if time.monotonic()>deadline:raise TimeoutError('Scene proof not completed within four hours; no retry')
            time.sleep(10)
        command=[sys.executable,'-B',str(root/'source/run_coffee_takeover_training.py'),
            '--job',intent['training_job'],'--collection',intent['collection'],
            '--report-file',intent['training_report'],'--source-dir',str(root/'source'),
            '--scene-cache-extension',intent['cache_extension'],'--resume-inputs-from',intent['reuse_prior'],
            '--scene-setup-proof',intent['proof']]
        status.update(phase='launching_gated_training');persist(root,status)
        with (root/'training_launch.log').open('w') as stream:
            done=subprocess.run(command,cwd=PROJECT,env=dict(os.environ,HOUSEHOLD_AGENT_PROJECT=str(PROJECT),
                PYTHONDONTWRITEBYTECODE='1'),stdout=stream,stderr=subprocess.STDOUT,timeout=300)
        status['training_launch_exit_code']=done.returncode
        if done.returncode:raise ValueError('Gated trainer preparation/launch failed; no retry')
        tracked=subprocess.run([sys.executable,'-B',str(PROJECT/'scripts/check_background_progress.py'),
            '--track',intent['training_job']],cwd=PROJECT,capture_output=True,text=True,timeout=30)
        status['tracking_exit_code']=tracked.returncode
        if tracked.returncode:raise ValueError('Trainer launched but registration failed; inspect real trainer before any retry')
        status.update(state='completed',phase='handed_off',training_job=intent['training_job'])
    except Exception:
        status.update(state='failed',exception=traceback.format_exc());traceback.print_exc()
    finally:
        status['finished_berlin']=now();persist(root,status)
        with (PROJECT/'progress.md').open('a') as log:
            log.write(f"\n- [{now()}] Fixed scene-proof handoff {status['state']}/{status['phase']}; "
                f"trainer{intent['training_job']}; artifacts{root}. Handoff completion is not training completion.\n")
    return 0 if status['state']=='completed' else 1


def launch(root,proof,training_job):
    from collect_coffee_takeovers import SOURCES
    from run_coffee_takeover_training import EXTRA_SOURCES
    root.mkdir(parents=True,exist_ok=False);(root/'source').mkdir()
    names=tuple(dict.fromkeys(SOURCES+EXTRA_SOURCES+('resume_after_scene_setup.py',)))
    for name in names:
        shutil.copyfile(PROJECT/'scripts'/name,root/'source'/name);(root/'source'/name).chmod(0o444)
    intent=dict(created_berlin=now(),proof=str(proof),training_job=str(training_job),
        collection=str(PROJECT/'results/coffee_brewing_extension_20261224T105403+0100'),
        cache_extension=str(PROJECT/'results/coffee_kitchen_cache_repair_20261224T131211+0100/extension.json'),
        reuse_prior=str(PROJECT/'results/coffee_takeover_training_20261224T105403+0100'),
        training_report=str(PROJECT/'reports/coffee_takeover_training_scene_repair_2026-12-24.md'),
        fixed_recipe=True,one_launch_only=True)
    write(root/'intent.json',intent)
    (root/'intent.json').chmod(0o444)
    write(root/'manifest.json',dict(source_sha256={str(p):sha(p) for p in (root/'source').iterdir()},
        intent_sha256=sha(root/'intent.json')))
    persist(root,dict(state='prepared',phase='awaiting_launch',training_started=False))
    with (root/'supervisor.log').open('w') as stream:
        child=subprocess.Popen([sys.executable,'-B',str(root/'source/resume_after_scene_setup.py'),
            '--job',str(root),'--run'],cwd=PROJECT,env=dict(os.environ,HOUSEHOLD_AGENT_PROJECT=str(PROJECT)),
            stdout=stream,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True)
    write(root/'launch.json',dict(pid=child.pid,job=str(root),started_berlin=now()))
    print(dict(pid=child.pid,job=str(root)))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--job',type=Path,required=True)
    parser.add_argument('--run',action='store_true');parser.add_argument('--proof',type=Path)
    parser.add_argument('--training-job',type=Path);args=parser.parse_args();root=args.job.resolve()
    if args.run:sys.exit(run(root))
    if not args.proof or not args.training_job:parser.error('Launch requires --proof and --training-job')
    launch(root,args.proof.resolve(),args.training_job.resolve())
