#!/usr/bin/env python3
"""Collect a fixed coffee pilot in background; no model inference or training."""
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

from export_coffee_sft import assemble, export_episode, read, validate_splits, write

PROJECT = Path(os.environ.get('HOUSEHOLD_AGENT_PROJECT', Path(__file__).resolve().parents[1]))
SPLITS = {'train': ['FloorPlan7', 'FloorPlan12', 'FloorPlan13', 'FloorPlan14'],
          'validation': ['FloorPlan19'], 'development_test': ['FloorPlan28']}
CONDITIONS = ('Mug(d)', 'empty', 'has_coffee')
BOOTSTRAP = PROJECT / 'results/coffee_teacher_repair_20261218T070949+0100/verification'


def now():
    return datetime.now(ZoneInfo('Europe/Berlin')).isoformat(timespec='seconds')


def failure_reason(verification):
    for phase in ('generate', 'repair', 'replay'):
        summary = verification.get('summary', {}).get(phase, {})
        if summary.get('replay_failed_actions'):
            return f"{phase}: rejected actions {summary['replay_failed_actions']}"
        if summary.get('status') != 'complete':
            return f"{phase}: {summary.get('status', 'not_run')}; inspect console.log/audit.json"
        if not summary.get('full_task_pass'):
            return f'{phase}: original task goals incomplete'
    return 'Independent replay, action budget, or source-integrity requirement failed'


def collection_plan():
    validate_splits(SPLITS)
    episodes = []
    for split, scenes in SPLITS.items():
        for scene in scenes:
            for condition in CONDITIONS:
                number = len(episodes) + 1
                episodes.append({'id': f'coffee_{number:02d}', 'scene': scene,
                    'condition': condition, 'split': split, 'seed': 2026121800 + number})
    return episodes


def report(root, status):
    plan = read(root / 'collection_plan.json')
    lines = ['# Coffee SFT data pilot — December 18, 2026', '',
        f"Status: **{status['state']}**. Updated {now()}.", '',
        f"Fixed plan: 18 new episodes across six kitchens and three mug conditions; "
        f"one previously verified training demonstration is also exported. "
        f"Accepted new: {sum(r['state'] == 'accepted' for r in status['results'])}; "
        f"rejected new: {sum(r['state'] == 'rejected' for r in status['results'])}.", '',
        'Scene partitions fixed before collection: train FloorPlan7/12/13/14; '
        'validation FloorPlan19; development test FloorPlan28. These scenes were '
        'previously explored; this is not an unseen-environment benchmark.', '',
        'Targets contain only `Action: ACTION ObjectType`. Exact saved frozen-v2 prompts '
        'and previous/current images are retained. Replay prompts contain empty model-written '
        'memory/plan fields; this dataset does not supervise reasoning or memory generation. '
        'No hidden teacher state or future outcome is appended to inputs. The teacher may '
        'use privileged state to choose labels; acceptance requires adapter-disabled replay, '
        'actual coffee drinking, all cleanup/storage goals, zero failed actions and the original budget.', '',
        'Qwen image/conversations JSON format: '
        '[official reference](https://github.com/QwenLM/Qwen3-VL/blob/main/qwen-vl-finetune/README.md). '
        'Set the future trainer data_path to the dataset directory. No trainer/model/tokenizer '
        'integration or training has been executed.', '',
        f'Artifacts: `{root}`. Live `status.json`, immutable `collection_plan.json`, '
        '`episodes/*/verification.json`, logs, and `dataset/{train,validation,development_test}.json` '
        'plus per-step provenance and content-addressed PNGs.', '',
        '| Episode | Split | Scene | Mug condition | Result | Decisions |',
        '| --- | --- | --- | --- | --- | --- |']
    for result in status['results']:
        episode = next(e for e in plan['episodes'] if e['id'] == result['id'])
        lines.append(f"| {result['id']} | {episode['split']} | {episode['scene']} | "
            f"{episode['condition']} | {result['state']} | {result.get('decisions', '—')} |")
    failures = [r for r in status['results'] if r['state'] == 'rejected']
    if failures:
        lines.extend(['', 'Rejected demonstrations:', ''])
        lines.extend(f"- {r['id']}: {r['reason']}" for r in failures)
    if status.get('error'):
        lines.extend(['', 'Supervisor error:', '```', status['error'], '```'])
    lines.extend(['', 'No model weights, original baseline files or previous results are modified. '
        'No retries or scene replacements are selected based on outcomes. Failures remain excluded '
        'from the supervised dataset and are preserved for diagnosis. One seed per scene/condition '
        'in this pilot; broader tasks, repeated seeds and recovery demonstrations remain future work.', ''])
    text = '\n'.join(lines)
    (root / 'report.md').write_text(text)
    (PROJECT / 'reports/coffee_sft_pilot_2026-12-18.md').write_text(text)


def run(root):
    plan = read(root / 'collection_plan.json')
    status = {'state': 'running', 'pid': os.getpid(), 'started_berlin': now(),
              'results': [], 'current': None, 'training_started': False}
    env = os.environ.copy()
    env.update(HOUSEHOLD_AGENT_PROJECT=str(PROJECT), PYTHONDONTWRITEBYTECODE='1')
    output = root / 'dataset'
    try:
        for episode in plan['episodes']:
            status['current'] = episode
            status['updated_berlin'] = now()
            write(root / 'status.json', status)
            report(root, status)
            bundle = root / 'episodes' / episode['id']
            command = [sys.executable, '-B', str(root / 'source/verify_coffee_teacher.py'),
                '--output-dir', str(bundle), '--scene', episode['scene'], '--condition',
                episode['condition'], '--seed', str(episode['seed']), '--path-compat', '--repair-navigation']
            with (root / f"{episode['id']}.log").open('w') as stream:
                process = subprocess.Popen(command, cwd=PROJECT, env=env,
                    stdout=stream, stderr=subprocess.STDOUT)
                status['episode_pid'] = process.pid
                while process.poll() is None:
                    status['updated_berlin'] = now()
                    write(root / 'status.json', status)
                    time.sleep(10)
            result = {'id': episode['id'], 'exit_code': process.returncode,
                      'state': 'rejected', 'finished_berlin': now()}
            verification = read(bundle / 'verification.json')
            result['summary'] = verification.get('summary', {})
            if process.returncode == 0:
                result.update(export_episode(bundle, output, episode, plan['splits']))
                result['state'] = 'accepted'
            else:
                result['reason'] = failure_reason(verification)
            status['results'].append(result)
            status['dataset'] = assemble(output, plan['splits'])
            write(root / 'status.json', status)
            report(root, status)
        status['state'] = 'completed'
    except Exception:
        status['state'] = 'error'
        status['error'] = traceback.format_exc()
    finally:
        status['current'] = None
        status['finished_berlin'] = now()
        write(root / 'status.json', status)
        report(root, status)
        with (PROJECT / 'progress.md').open('a') as stream:
            stream.write(f"\n- [{now()}] Background coffee data pilot finalized: {status['state']}; "
                f"accepted {sum(r['state'] == 'accepted' for r in status['results'])}/18 new episodes. "
                f"Exact failures and split counts: {root}/status.json; report reports/coffee_sft_pilot_2026-12-18.md. "
                'Only independently verified full demonstrations exported. No training or model inference.\n')
    return 0 if status['state'] == 'completed' else 1


def launch(root):
    root.mkdir(parents=True, exist_ok=False)
    (root / 'source').mkdir()
    names = ('collect_coffee_pilot.py', 'export_coffee_sft.py',
             'verify_coffee_teacher.py', 'run_coffee_teacher_repair.py')
    hashes = {}
    for name in names:
        source = PROJECT / 'scripts' / name
        shutil.copyfile(source, root / 'source' / name)
        hashes[name] = hashlib.sha256(source.read_bytes()).hexdigest()
    plan = {'created_berlin': now(), 'project': str(PROJECT), 'splits': SPLITS,
        'episodes': collection_plan(), 'source_sha256': hashes,
        'target_convention': 'action-only; empty generated memory/plan in recorded inputs',
        'bootstrap': {'id': 'bootstrap_floorplan7', 'scene': 'FloorPlan7', 'condition': 'Mug(d)',
                      'seed': 20261217, 'split': 'train', 'bundle': str(BOOTSTRAP)},
        'prior_exposure': 'All selected scenes previously explored; development partitions only'}
    write(root / 'collection_plan.json', plan)
    plan['bootstrap_export'] = export_episode(BOOTSTRAP, root / 'dataset', plan['bootstrap'], SPLITS)
    plan['initial_dataset'] = assemble(root / 'dataset', SPLITS)
    write(root / 'collection_plan.json', plan)
    (root / 'collection_plan.json').chmod(0o444)
    write(root / 'status.json', {'state': 'starting', 'bootstrap': plan['bootstrap_export']})
    env = os.environ.copy()
    env.update(HOUSEHOLD_AGENT_PROJECT=str(PROJECT), PYTHONDONTWRITEBYTECODE='1')
    with (root / 'supervisor.log').open('w') as stream:
        process = subprocess.Popen([sys.executable, '-B', str(root / 'source/collect_coffee_pilot.py'),
            '--run', str(root)], env=env, cwd=PROJECT, stdout=stream, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, start_new_session=True)
    write(root / 'launch.json', {'pid': process.pid, 'started_berlin': now()})
    print(json.dumps({'pid': process.pid, 'job': str(root), 'bootstrap': plan['bootstrap_export']}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--launch', type=Path)
    group.add_argument('--run', type=Path)
    args = parser.parse_args()
    if args.run:
        sys.exit(run(args.run.resolve()))
    launch(args.launch.resolve())
