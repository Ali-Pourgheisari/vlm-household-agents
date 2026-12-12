#!/usr/bin/env python3
"""Freeze a diagnostic task split and supervise unchanged official baseline runs."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.request
from zoneinfo import ZoneInfo

PROJECT = Path(__file__).resolve().parents[1]
BENCHMARK = PROJECT.parent / 'AsgardBench'
SALT = 'feedback-ablation-v1:'


def now():
    return datetime.now(ZoneInfo('Europe/Berlin')).isoformat()


def save(path, data):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(data, indent=2) + '\n')
    temporary.replace(path)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def progress(project, message, label='Development baseline'):
    with (project / 'progress.md').open('a') as stream:
        stream.write(f'\n- [{now()}] {label}: {message}\n')


def capture_server(bundle, label):
    for endpoint in ('version', 'tags', 'ps'):
        with urllib.request.urlopen('http://127.0.0.1:11435/api/' + endpoint,
                                    timeout=10) as response:
            data = json.loads(response.read())
        save(bundle / f'server_{endpoint}_{label}.json', data)


def prepare():
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    bundle = PROJECT / 'results' / f'development_baseline_{stamp}'
    bundle.mkdir()
    groups = defaultdict(list)
    for source in (BENCHMARK / 'Generated/magt_benchmark').glob('*/plan.json'):
        data = json.loads(source.read_text())
        groups[data['name'].split('__')[0]].append((source, data))
    selected, reserved = [], []
    for family, members in sorted(groups.items()):
        ordered = sorted(members, key=lambda pair: hashlib.sha256(
            (SALT + pair[1]['name']).encode()).hexdigest())
        for index, (source, data) in enumerate(ordered):
            record = {'task_name': data['name'], 'family': family,
                      'source': str(source.relative_to(BENCHMARK)),
                      'sha256': digest(source), 'scene': data['scene'],
                      'randomization': data['randomization'],
                      'initial_pose': data.get('initial_pose'),
                      'reference_steps': data['step_count']}
            (selected if index < 2 else reserved).append(record)
    assert len(selected) == 14 and len(reserved) == 94
    original = next((PROJECT / 'results/full_qwen_20261125T085220Z/run').rglob('config.json'))
    config = json.loads(original.read_text())
    snapshot = bundle / 'frozen_benchmark'
    snapshot.mkdir()
    shutil.copytree(BENCHMARK / 'AsgardBench', snapshot / 'AsgardBench',
                    ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    for name in ('pyproject.toml', 'uv.lock', '.python-version'):
        shutil.copy2(BENCHMARK / name, snapshot / name)
    # Reuse installed dependencies; Python imports the copied package from cwd.
    (snapshot / '.venv').symlink_to(BENCHMARK / '.venv', target_is_directory=True)
    # git rev-parse is used only for the official config's source-version field.
    (snapshot / '.git').write_text(f'gitdir: {BENCHMARK / ".git"}\n')
    frozen_hashes = {str(p.relative_to(snapshot)): digest(p)
                     for p in snapshot.rglob('*')
                     if p.is_file() and '.venv' not in p.parts}
    external_hashes = {str(p.relative_to(BENCHMARK)): digest(p)
                       for p in (BENCHMARK / 'AsgardBench').rglob('*')
                       if p.is_file() and '__pycache__' not in p.parts}
    external_hashes.update({r['source']: r['sha256'] for r in selected + reserved})
    manifest = {'created_berlin': now(), 'project': str(PROJECT),
                'benchmark': str(BENCHMARK), 'baseline_config': config,
                'selection_rule': 'two per family, ascending SHA-256(salt + task_name)',
                'selection_salt': SALT, 'development_tasks': selected,
                'reserved_tasks': reserved, 'frozen_sha256': frozen_hashes,
                'external_sha256': external_hashes,
                'cache_policy': 'fresh frozen current cache bytes for every task and arm',
                'scope': 'diagnostic subset; reserved tasks were evaluated previously'}
    save(bundle / 'manifest.json', manifest)
    capture_server(bundle, 'before')
    shutil.copy2(__file__, bundle / 'supervise.py')
    shutil.copy2(PROJECT / 'scripts/run_benchmark.py', bundle / 'launcher_snapshot.py')
    save(bundle / 'summary.json', {'state': 'prepared', 'planned': 14, 'completed': 0,
                                  'updated_berlin': now(), 'tasks': []})
    progress(PROJECT, f'prepared 14 fixed tasks (two per family); 94 reserved. '
             f'Frozen task/source/cache hashes and original config: '
             f'{bundle.relative_to(PROJECT)}/manifest.json. No inference yet.')
    print(bundle)
    return bundle


def read_episode(run):
    paths = list(run.rglob('test_results.json'))
    rows = []
    for path in paths:
        rows.extend(json.loads(path.read_text()).get('test_results', []))
    return rows


def metrics(run, record):
    plans = [p for p in run.rglob('plan.json')
             if p.parent.parent.name == 'Plans']
    assert len(plans) == 1, f'Expected one episode plan, found {len(plans)}'
    data = json.loads(plans[0].read_text())
    assert data['name'] == record['task_name']
    steps = data.get('steps') or []
    invalid = sum(str(s.get('action', '')).lower() == 'invalid_response' for s in steps)
    repeated = sum(a.get('action_success') is False and b.get('action_success') is False
                   and (a.get('action'), a.get('object')) == (b.get('action'), b.get('object'))
                   for a, b in zip(steps, steps[1:]))
    return {'recorded_decisions': len(steps), 'invalid_responses': invalid,
            'consecutive_identical_failed_actions': repeated,
            'recorded_error_counts': dict(Counter(
                e.get('error_msg', 'unknown') for e in record.get('step_errors') or []))}


def run(bundle):
    manifest = json.loads((bundle / 'manifest.json').read_text())
    project = Path(manifest['project'])
    label = manifest.get('progress_label', 'Development baseline')
    def report(message):
        progress(project, message, label)
    snapshot = bundle / 'frozen_benchmark'
    summary = json.loads((bundle / 'summary.json').read_text())
    assert summary['state'] == 'prepared', 'No automatic restarts or reruns'
    env = os.environ.copy()
    env.update(OPENAI_BASE_URL='http://127.0.0.1:11435/v1', OPENAI_API_KEY='ollama',
               OPENAI_CACHE_CONTROL='automatic', PYTHONUNBUFFERED='1',
               PYTHONDONTWRITEBYTECODE='1', UV_OFFLINE='1')
    config = manifest['baseline_config']
    flags = []
    for key, value in config.items():
        if key in ('model', 'test_name', 'git_commit'):
            continue
        flags.extend([('--' if value else '--no-') + key] if isinstance(value, bool)
                     else ['--' + key, str(value)])
    summary.update(state='running', supervisor_pid=os.getpid(), started_berlin=now())
    save(bundle / 'summary.json', summary)
    report(f'started official evaluation, feedback_type={config["feedback_type"]}, '
           f'full_steps={config["full_steps"]}; {bundle.relative_to(project)}/summary.json.')
    try:
        for number, task in enumerate(manifest['development_tasks'], 1):
            task_root = bundle / 'tasks' / f'{number:02d}'
            task_root.mkdir(parents=True)
            workspace = task_root / 'benchmark'
            shutil.copytree(snapshot, workspace, symlinks=True)
            source = Path(manifest['benchmark']) / task['source']
            assert digest(source) == task['sha256'], f'Source task changed: {source}'
            destination = task_root / 'dataset' / 'magt_benchmark' / source.parent.name
            destination.mkdir(parents=True)
            shutil.copy2(source, destination / 'plan.json')
            env['ASGARDBENCH_DATA_DIR'] = str(task_root / 'dataset')
            command = [sys.executable, '-B', str(bundle / 'launcher_snapshot.py'),
                       '--benchmark-dir', str(workspace), '--test', config['test_name'],
                       '--model', config['model'], '--output-dir', str(task_root / 'run'),
                       *flags]
            summary.update(current_task=task['task_name'], current_index=number,
                           updated_berlin=now())
            save(bundle / 'summary.json', summary)
            save(task_root / 'invocation.json', {'command': command,
                 'started_berlin': now(), 'source_task_sha256': task['sha256']})
            report(f'task {number}/{len(manifest["development_tasks"])} started: {task["task_name"]}.')
            with (task_root / 'console.log').open('w') as log:
                child = subprocess.Popen(command, cwd=project, env=env,
                                         stdout=log, stderr=subprocess.STDOUT)
                summary['child_pid'] = child.pid
                save(bundle / 'summary.json', summary)
                while child.poll() is None:
                    summary['updated_berlin'] = now()
                    save(bundle / 'summary.json', summary)
                    time.sleep(10)
            if child.returncode != 0:
                raise RuntimeError(f'Task {number} official process exit {child.returncode}; see console.log')
            rows = read_episode(task_root / 'run')
            assert len(rows) == 1 and rows[0]['task_name'] == task['task_name']
            for path in (task_root / 'run').rglob('config.json'):
                actual = json.loads(path.read_text())
                assert actual == config, f'Official configuration drift: {actual}'
            row = rows[0]
            assert row.get('task_failed') in (True, False)
            result = {'task_name': task['task_name'], 'family': task['family'],
                      'passed': row['task_failed'] is False, 'fail_reason': row.get('fail_reason'),
                      'steps': row.get('test_step_count'), 'finished_berlin': now(),
                      **metrics(task_root / 'run', row)}
            changed = [rel for rel, expected in manifest['frozen_sha256'].items()
                       if not (workspace / rel).is_file() or digest(workspace / rel) != expected]
            allowed = {'AsgardBench/Data/placement_cache.json',
                       'AsgardBench/Data/defective_containers.json'}
            assert set(changed) <= allowed, f'Unexpected source changes: {changed}'
            result['cache_files_changed'] = changed
            save(task_root / 'result.json', result)
            summary['tasks'].append(result)
            summary.update(completed=len(summary['tasks']),
                           passed=sum(r['passed'] for r in summary['tasks']),
                           failed=sum(not r['passed'] for r in summary['tasks']),
                           updated_berlin=now())
            save(bundle / 'summary.json', summary)
            report(f'{number}/{len(manifest["development_tasks"])} recorded: {"PASS" if result["passed"] else "FAIL"} '
                     f'{task["task_name"]}; steps={result["steps"]}; '
                     f'reason={result["fail_reason"]}; invalid responses='
                     f'{result["invalid_responses"]}/{result["recorded_decisions"]}.')
        summary.update(state='complete', finished_berlin=now(), complete=True)
    except Exception as error:
        summary.update(state='stopped', finished_berlin=now(), complete=False,
                       error=f'{type(error).__name__}: {error}')
        report(f'stopped without automatic rerun: {summary["error"]}. '
                 f'{summary["completed"]}/{len(manifest["development_tasks"])} recorded; remaining tasks unevaluated.')
    summary['external_hash_changes'] = [rel for rel, expected in manifest['external_sha256'].items()
        if not (Path(manifest['benchmark']) / rel).is_file()
        or digest(Path(manifest['benchmark']) / rel) != expected]
    summary['recorded_decisions'] = sum(r['recorded_decisions'] for r in summary['tasks'])
    summary['invalid_responses'] = sum(r['invalid_responses'] for r in summary['tasks'])
    summary['consecutive_identical_failed_actions'] = sum(
        r['consecutive_identical_failed_actions'] for r in summary['tasks'])
    summary['failure_reasons'] = dict(Counter(r['fail_reason'] for r in summary['tasks'] if not r['passed']))
    if summary['external_hash_changes']:
        summary.update(state='stopped', complete=False,
                       error='External benchmark files changed during experiment; inspect hashes')
    save(bundle / 'summary.json', summary)
    capture_server(bundle, 'after')
    report(f'final state={summary["state"]}; {summary["completed"]}/{len(manifest["development_tasks"])} tasks, '
             f'{summary.get("passed", 0)} passed; external file hash changes='
             f'{summary["external_hash_changes"]}. Results: {bundle.relative_to(project)}/summary.json. '
             f'No training, commit, or publication.')
    return 0 if summary.get('complete') else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-bundle', type=Path)
    args = parser.parse_args()
    if args.run_bundle:
        sys.exit(run(args.run_bundle.resolve()))
    prepare()
