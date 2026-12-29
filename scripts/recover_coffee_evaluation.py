#!/usr/bin/env python3
"""Resume only the fixed task comparison; preserve training and completed episodes."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback

from coffee_training_common import PROJECT,now,read,write,sha
from run_coffee_qlora import report


def main(root,source):
    previous=read(root/'before_evaluation_recovery_status.json')
    status=dict(previous)
    status.update(state='running',phase='evaluation_recovery',pid=os.getpid(),
                  updated_berlin=now(),recovery_started_berlin=now(),new_optimizer_updates=0)
    status.pop('exception',None);status.pop('finished_berlin',None)
    adapter=root/'pilot/adapter/adapter_model.safetensors'
    expected=previous['pilot']['adapter_sha256']
    sources={p.name:sha(p) for p in source.glob('*.py')}
    try:
        assert previous['pilot']['state']=='passed' and sha(adapter)==expected
        write(root/'status.json',status);report(root,status)
        env=os.environ.copy();env.update(HOUSEHOLD_AGENT_PROJECT=str(PROJECT),
            PYTHONDONTWRITEBYTECODE='1',HF_HUB_OFFLINE='1',HF_HUB_DISABLE_IMPLICIT_TOKEN='1',
            PYTORCH_ALLOC_CONF='expandable_segments:True')
        command=[sys.executable,'-B',str(source/'evaluate_coffee_qlora.py'),'--job',str(root),'--resume']
        with (root/'evaluation_recovery.log').open('w') as stream:
            process=subprocess.Popen(command,cwd=PROJECT,env=env,stdout=stream,stderr=subprocess.STDOUT)
            status['child_pid']=process.pid
            while process.poll() is None:
                status['updated_berlin']=now()
                if (root/'evaluation/comparison.json').exists():status['comparison']=read(root/'evaluation/comparison.json')
                write(root/'status.json',status);report(root,status);time.sleep(10)
        status['stages']['evaluation_recovery']={'exit_code':process.returncode}
        if process.returncode:raise RuntimeError('Evaluation recovery failed; inspect evaluation_recovery.log')
        comparison=read(root/'evaluation/comparison.json')
        assert comparison['state']=='completed' and comparison['source_unchanged']
        status.update(state='completed',phase='finished',comparison=comparison)
    except Exception:
        status.update(state='failed',exception=traceback.format_exc())
    finally:
        status['adapter_unchanged']=sha(adapter)==expected
        status['evaluation_source_unchanged']=all(sha(source/name)==value for name,value in sources.items())
        if not status['adapter_unchanged'] or not status['evaluation_source_unchanged']:status['state']='failed'
        status['finished_berlin']=now();write(root/'status.json',status);report(root,status)
        with (PROJECT/'progress.md').open('a') as log:
            log.write(f"\n- [{now()}] Evaluation-only coffee QLoRA recovery finalized: {status['state']}. "
                f"Training adapter unchanged={status['adapter_unchanged']}; zero new optimizer updates. "
                f"Evidence: {root}/status.json and evaluation/comparison.json; earlier failed episode retained/reused. "
                'No task improvement assumed before complete pairs; frozen baseline untouched.\n')
    return 0 if status['state']=='completed' else 1


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job',type=Path,required=True);parser.add_argument('--source-dir',type=Path,required=True)
    args=parser.parse_args();sys.exit(main(args.job.resolve(),args.source_dir.resolve()))
