#!/usr/bin/env python3
"""Run the official detailed-feedback arm paired with a frozen baseline."""
import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
import sys

import run_development_baseline as baseline

PROJECT = Path(__file__).resolve().parents[1]
LABEL = 'Detailed-feedback comparison'


def verify_hashes(root, expected):
    changed = [rel for rel, value in expected.items()
               if not (root / rel).is_file() or baseline.digest(root / rel) != value]
    if changed:
        raise RuntimeError(f'Input integrity failure under {root}: {changed}')


def verify_server(bundle, original):
    baseline.capture_server(bundle, 'before')
    version = json.loads((bundle / 'server_version_before.json').read_text())
    expected_version = json.loads((original / 'server_version_before.json').read_text())
    assert version == expected_version, 'Model server version changed'
    name = json.loads((original / 'manifest.json').read_text())['baseline_config']['model']
    def model_at(root):
        models = json.loads((root / 'server_tags_before.json').read_text())['models']
        return next(m for m in models if m['name'] == name)
    assert model_at(bundle)['digest'] == model_at(original)['digest'], 'Model digest changed'


def prepare(original):
    manifest = json.loads((original / 'manifest.json').read_text())
    summary = json.loads((original / 'summary.json').read_text())
    assert summary['complete'] and summary['state'] == 'complete'
    assert summary['completed'] == 14 and not summary['external_hash_changes']
    tasks = manifest['development_tasks']
    assert [r['task_name'] for r in summary['tasks']] == [t['task_name'] for t in tasks]
    assert manifest['baseline_config']['feedback_type'] == 'simple'
    verify_hashes(original / 'frozen_benchmark', manifest['frozen_sha256'])
    verify_hashes(Path(manifest['benchmark']), manifest['external_sha256'])
    for number, task in enumerate(tasks, 1):
        dataset = original / 'tasks' / f'{number:02d}' / 'dataset'
        plans = list(dataset.rglob('plan.json'))
        assert len(plans) == 1 and baseline.digest(plans[0]) == task['sha256']
    stamp = baseline.datetime.now(baseline.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    bundle = PROJECT / 'results' / f'development_detailed_{stamp}'
    bundle.mkdir()
    verify_server(bundle, original)
    shutil.copytree(original / 'frozen_benchmark', bundle / 'frozen_benchmark', symlinks=True)
    shutil.copy2(original / 'launcher_snapshot.py', bundle / 'launcher_snapshot.py')
    shutil.copy2(__file__, bundle / 'supervise.py')
    shutil.copy2(baseline.__file__, bundle / 'run_development_baseline.py')
    config = dict(manifest['baseline_config'], feedback_type='detailed')
    differences = {k: {'simple': manifest['baseline_config'][k], 'detailed': v}
                   for k, v in config.items() if v != manifest['baseline_config'][k]}
    assert set(differences) == {'feedback_type'}
    paired_manifest = dict(manifest, baseline_config=config,
                           source_baseline_config=manifest['baseline_config'],
                           paired_baseline=str(original), progress_label=LABEL,
                           configuration_differences=differences,
                           created_berlin=baseline.now())
    baseline.save(bundle / 'manifest.json', paired_manifest)
    baseline.save(bundle / 'summary.json', {'state': 'prepared', 'planned': 14,
                  'completed': 0, 'updated_berlin': baseline.now(), 'tasks': []})
    baseline.progress(PROJECT, f'prepared paired arm from {original.relative_to(PROJECT)}; '
                      f'only config difference: feedback_type simple -> detailed. '
                      f'All frozen source/cache hashes, 108 external task hashes, '
                      f'14 baseline dataset hashes, server version, and model digest verified. '
                      f'Artifacts: {bundle.relative_to(PROJECT)}. No inference yet.', LABEL)
    print(bundle)
    return bundle


def comparison(bundle):
    manifest = json.loads((bundle / 'manifest.json').read_text())
    original = Path(manifest['paired_baseline'])
    simple = json.loads((original / 'summary.json').read_text())
    detailed = json.loads((bundle / 'summary.json').read_text())
    simple_tasks = {r['task_name']: r for r in simple['tasks']}
    paired = []
    metrics = ('recorded_decisions', 'invalid_responses',
               'consecutive_identical_failed_actions')
    for row in detailed['tasks']:
        before = simple_tasks[row['task_name']]
        transition = ('pass' if before['passed'] else 'fail') + '_to_' + (
            'pass' if row['passed'] else 'fail')
        paired.append({'task_name': row['task_name'], 'family': row['family'],
                       'transition': transition, 'simple': before, 'detailed': row,
                       'detailed_minus_simple': {m: row[m] - before[m] for m in metrics}})
    def totals(rows):
        result = {m: sum(r[m] for r in rows) for m in metrics}
        result.update(evaluated=len(rows), passed=sum(r['passed'] for r in rows))
        result['success_rate'] = result['passed'] / len(rows) if rows else None
        result['invalid_response_rate'] = (result['invalid_responses'] /
            result['recorded_decisions'] if result['recorded_decisions'] else None)
        return result
    result = {'updated_berlin': baseline.now(), 'complete': detailed.get('complete', False),
              'baseline_bundle': str(original), 'detailed_bundle': str(bundle),
              'paired_completed': len(paired), 'planned': 14,
              'transitions': dict(Counter(r['transition'] for r in paired)),
              'simple_on_completed_pairs': totals([r['simple'] for r in paired]),
              'detailed_on_completed_pairs': totals([r['detailed'] for r in paired]),
              'tasks': paired,
              'interpretation': 'One paired pass on a diagnostic development subset; '
              'not a full-suite success estimate or evidence of statistical reliability.'}
    baseline.save(bundle / 'comparison.json', result)
    lines = ['# Simple versus detailed feedback', '',
             f'Completed pairs: {len(paired)}/14. Detailed arm complete: {result["complete"]}.', '',
             '| Task | Simple | Detailed | Decisions (simple/detailed) | Invalid (simple/detailed) | Repeated failed pairs (simple/detailed) |',
             '| --- | --- | --- | --- | --- | --- |']
    for pair in paired:
        a, b = pair['simple'], pair['detailed']
        lines.append(f'| {pair["task_name"]} | {"PASS" if a["passed"] else "FAIL"} | '
                     f'{"PASS" if b["passed"] else "FAIL"} | '
                     + ' | '.join(f'{a[m]}/{b[m]}' for m in metrics) + ' |')
    lines.extend(['', result['interpretation'], '',
                  'Aggregate metrics and per-task raw-evidence locations are in comparison.json and tasks/.'])
    (bundle / 'comparison.md').write_text('\n'.join(lines) + '\n')
    baseline.progress(Path(manifest['project']),
                      f'paired comparison saved: {bundle.relative_to(Path(manifest["project"]))}/comparison.json; '
                      f'{len(paired)}/14 paired outcomes; transitions={result["transitions"]}. '
                      'Inspect changed episodes before attributing a cause.', LABEL)


def run(bundle):
    manifest = json.loads((bundle / 'manifest.json').read_text())
    verify_hashes(bundle / 'frozen_benchmark', manifest['frozen_sha256'])
    verify_hashes(Path(manifest['benchmark']), manifest['external_sha256'])
    verify_server(bundle, Path(manifest['paired_baseline']))
    try:
        return baseline.run(bundle)
    finally:
        comparison(bundle)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument('--prepare-from', type=Path)
    operation.add_argument('--run-bundle', type=Path)
    args = parser.parse_args()
    if args.prepare_from:
        prepare(args.prepare_from.resolve())
    else:
        sys.exit(run(args.run_bundle.resolve()))
