#!/usr/bin/env python3
"""Collect a fixed training-only recovery set, preserving every attempt."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback
from zoneinfo import ZoneInfo

from coffee_recovery import CASES,export_recovery
from export_coffee_sft import read,write

PROJECT=Path(os.environ.get('HOUSEHOLD_AGENT_PROJECT',Path(__file__).resolve().parents[1]))
REPORT=PROJECT/'reports/coffee_recovery_collection_2026-12-20.md'
PILOT=PROJECT/'results/coffee_sft_pilot_20261218T114758+0100/episodes'


def now():
    return datetime.now(ZoneInfo('Europe/Berlin')).isoformat(timespec='seconds')


def collection_plan():
    episodes=[]
    for source,scene,seed in [('coffee_01','FloorPlan7',2026121801),
                             ('coffee_04','FloorPlan12',2026121804)]:
        for case in CASES:
            episodes.append(dict(id=f'recovery_{len(episodes)+1:02d}',scene=scene,
                seed=seed,case=case,split='train',condition='Mug(d)',
                reuse_generation=str(PILOT/source)))
    return episodes


def assemble(output):
    episodes=[read(p) for p in sorted((output/'episodes').glob('*.json'))]
    samples=[s for episode in episodes for s in episode['samples']]
    provenance=[p for episode in episodes for p in episode['provenance']]
    assert len(samples)==len(provenance)
    write(output/'train.json',samples)
    write(output/'train_provenance.json',provenance)
    summary=dict(accepted_recovery_variants=len(episodes),examples=len(samples),
        scenes=sorted({e['episode']['scene'] for e in episodes}),
        split='train',independent_source_starts=len({e['episode']['seed'] for e in episodes}),
        failed_action_targets=0,original_dataset_modified=False)
    write(output/'summary.json',summary)
    return summary


def report(root,status):
    accepted=sum(r['state']=='accepted' for r in status['results'])
    rejected=sum(r['state']=='rejected' for r in status['results'])
    plan=read(root/'collection_plan.json')
    lines=[plan.get('title','# Coffee recovery collection — December 20, 2026'),'',
        f"Status: **{status['state']}**, updated {now()}. Accepted {accepted}/{len(plan['episodes'])}; rejected {rejected}.",'',
        plan.get('description','Six fixed recovery variants of two previously verified training starts in FloorPlan7 '
        'and FloorPlan12. Three cases per start: an empty-mug drink rejection, a dirty-mug '
        'brewing rejection, and both errors. These are training demonstrations, not six '
        'independent new benchmark tasks. Existing validation/development scenes are excluded.'),'',
        'Teacher continuations run through copied official AsgardBench replay/player code, '
        'followed by independent replay with navigation repair disabled. Acceptance requires '
        'each declared rejection to occur for the expected reason, no unexpected rejected '
        'actions, actual coffee consumption, all original cleanup/storage goals, legal '
        'action labels, images and the original native teacher action budget.','',
        'Declared mistakes and setup actions are retained as live history but excluded as '
        'supervised targets. Only successful actions after the first observed error are exported, '
        'with exact frozen-v2 prompts and previous/current screenshots. Teacher audit state and '
        'future outcomes are not appended to model inputs. No model inference or training is run.','',
        '| Variant | Scene | Case | Result | Recovery targets |',
        '| --- | --- | --- | --- | --- |']
    for item in status['results']:
        episode=next(e for e in plan['episodes'] if e['id']==item['id'])
        lines.append(f"| {item['id']} | {episode['scene']} | {episode['case']} | {item['state']} | {item.get('examples','—')} |")
        if item.get('reason'):lines.extend(['',f"Failure {item['id']}: `{item['reason']}`",''])
    if status.get('current'):
        lines.extend(['',f"Currently processing: `{status['current']['id']}`."])
    lines.extend(['',f"Artifacts: `{root}`; `status.json`, immutable `collection_plan.json`, "
        '`episodes/*/verification.json`, raw audits and `dataset/train.json` with provenance.','',
        'A completed collection verifies teacher recovery/data recording only. Whether these '
        'examples improve the trained agent remains untested. Original weights, frozen baseline, '
        'original 450-example training set and prior results are unchanged. No outcome-selected '
        'retries, scene replacements or extra training are performed.',''])
    if status.get('error'):lines.extend(['Supervisor error:','```',status['error'],'```',''])
    text='\n'.join(lines)
    (root/'report.md').write_text(text)
    Path(plan.get('report_file',str(REPORT))).write_text(text)


def run(root):
    plan=read(root/'collection_plan.json')
    status=dict(state='running',pid=os.getpid(),started_berlin=now(),results=[],
        current=None,training_started=False,model_inference_started=False)
    env=os.environ.copy()
    env.update(HOUSEHOLD_AGENT_PROJECT=str(PROJECT),PYTHONDONTWRITEBYTECODE='1')
    try:
        for episode in plan['episodes']:
            status.update(current=episode,updated_berlin=now())
            write(root/'status.json',status);report(root,status)
            bundle=root/'episodes'/episode['id']
            command=[sys.executable,'-B',str(root/'source/verify_coffee_teacher.py'),
                '--output-dir',str(bundle),'--scene',episode['scene'],'--condition',episode['condition'],
                '--seed',str(episode['seed']),'--path-compat','--repair-navigation',
                '--reuse-generation',episode['reuse_generation'],'--recovery-case',episode['case']]
            with (root/f"{episode['id']}.log").open('w') as stream:
                process=subprocess.Popen(command,cwd=PROJECT,env=env,stdout=stream,stderr=subprocess.STDOUT)
                status['episode_pid']=process.pid
                while process.poll() is None:
                    status['updated_berlin']=now()
                    write(root/'status.json',status)
                    time.sleep(10)
            result=dict(id=episode['id'],exit_code=process.returncode,state='rejected',finished_berlin=now())
            try:
                verification=read(bundle/'verification.json')
                result['summary']=verification.get('summary',{})
                if process.returncode==0:
                    result.update(export_recovery(bundle,root/'dataset',episode))
                    result['state']='accepted'
                else:
                    result['reason']='Verifier rejected variant; see saved phase audit/console logs'
            except Exception:
                result['reason']=traceback.format_exc()
            status['results'].append(result)
            status['dataset']=assemble(root/'dataset')
            status['updated_berlin']=now()
            write(root/'status.json',status);report(root,status)
        status['state']='completed'
    except Exception:
        status.update(state='error',error=traceback.format_exc())
    finally:
        status.update(current=None,finished_berlin=now())
        write(root/'status.json',status);report(root,status)
        with (PROJECT/'progress.md').open('a') as stream:
            stream.write(f"\n- [{now()}] Background recovery collection finalized: {status['state']}; "
                f"accepted {sum(r['state']=='accepted' for r in status['results'])}/{len(plan['episodes'])} fixed variants "
                f"of {len({e['seed'] for e in plan['episodes']})} training starts; exported {status.get('dataset',{}).get('examples',0)} "
                f"successful post-error actions. Failures preserved, no outcome-selected retries. "
                f"Evidence {root}/status.json; report {plan.get('report_file',str(REPORT))}. "
                'This verifies teacher data collection, not trained-agent improvement. No model '
                'inference, training, original dataset or frozen baseline changes.\n')
    return 0 if status['state']=='completed' else 1


def launch(root,plan_file=None):
    custom=read(plan_file) if plan_file else {}
    episodes=custom.get('episodes',collection_plan())
    if not episodes or len({e['id'] for e in episodes})!=len(episodes):raise ValueError('Invalid fixed recovery episode IDs')
    for episode in episodes:
        if episode['scene'] not in ['FloorPlan7','FloorPlan12','FloorPlan13','FloorPlan14'] or episode['split']!='train':
            raise ValueError('Recovery collection restricted to existing training scenes')
        prior=read(Path(episode['reuse_generation'])/'verification.json')
        assert prior['summary']['ready_for_recording'] and prior['source_unchanged'] and prior['external_unchanged']
        assert prior['scene']==episode['scene'] and prior['parent_random_seed']==episode['seed'] and prior['condition']==episode['condition']
    root.mkdir(parents=True,exist_ok=False)
    (root/'source').mkdir()
    names=['collect_coffee_recovery.py','coffee_recovery.py','verify_coffee_teacher.py',
           'run_coffee_teacher_repair.py','export_coffee_sft.py']
    hashes={}
    for name in names:
        source=PROJECT/'scripts'/name
        shutil.copyfile(source,root/'source'/name)
        hashes[name]=hashlib.sha256(source.read_bytes()).hexdigest()
    custom.update(dict(created_berlin=now(),episodes=episodes,
        source_sha256=hashes,scope='training-only recovery data; no model training',
        retries=0,source_starts=len({e['seed'] for e in episodes}),variant_count=len(episodes)))
    write(root/'collection_plan.json',custom)
    (root/'collection_plan.json').chmod(0o444)
    write(root/'status.json',dict(state='starting',results=[]))
    env=os.environ.copy()
    env.update(HOUSEHOLD_AGENT_PROJECT=str(PROJECT),PYTHONDONTWRITEBYTECODE='1')
    with (root/'supervisor.log').open('w') as stream:
        process=subprocess.Popen([sys.executable,'-B',str(root/'source/collect_coffee_recovery.py'),
            '--run',str(root)],cwd=PROJECT,env=env,stdout=stream,stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,start_new_session=True)
    write(root/'launch.json',dict(pid=process.pid,started_berlin=now()))
    print(json.dumps(dict(pid=process.pid,job=str(root))))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--launch',type=Path);mode.add_argument('--run',type=Path)
    parser.add_argument('--plan',type=Path)
    args=parser.parse_args()
    if args.run:sys.exit(run(args.run.resolve()))
    launch(args.launch.resolve(),args.plan)
