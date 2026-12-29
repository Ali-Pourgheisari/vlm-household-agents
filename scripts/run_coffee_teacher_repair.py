#!/usr/bin/env python3
"""Run the coffee export repair, confirm it, and save its final result unattended."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import traceback
from zoneinfo import ZoneInfo

PROJECT = Path(__file__).resolve().parents[1]


def now():
    return datetime.now(ZoneInfo('Europe/Berlin')).isoformat(timespec='seconds')


def write(path, data):
    path.write_text(json.dumps(data, indent=2) + '\n')


def validate_recording(bundle):
    plans = list((bundle / 'replay/Test').rglob('plan.json'))
    assert len(plans) == 1
    p = plans[0]
    plan = json.loads(p.read_text())
    rows = []
    for i, step in enumerate(plan['steps'], 1):
        meta = p.parent / 'state_feedback' / f'decision_{i:04d}.json'
        data = json.loads(meta.read_text())
        prompt = meta.with_suffix('.txt')
        assert hashlib.sha256(prompt.read_bytes()).hexdigest() == data['prompt_sha256']
        current = p.parent / Path(data['current_image']).name
        assert current.read_bytes() == (p.parent / step['image_filename']).read_bytes()
        images = []
        if data['previous_image']:
            previous = p.parent / Path(data['previous_image']).name
            assert previous.read_bytes() == (p.parent / plan['steps'][i-2]['image_filename']).read_bytes()
            images.append(str(previous.relative_to(bundle)))
        images.append(str(current.relative_to(bundle)))
        rows.append({'decision': i, 'prompt': str(prompt.relative_to(bundle)),
            'prompt_sha256': data['prompt_sha256'], 'images_previous_then_current': images,
            'image_sha256': [hashlib.sha256((bundle / image).read_bytes()).hexdigest() for image in images],
            'expert_action': step['action'], 'expert_object': step['object'],
            'action_success': step['action_success']})
    (bundle / 'recording_index.jsonl').write_text(''.join(json.dumps(row) + '\n' for row in rows))
    return {'passed': True, 'decisions': len(rows), 'current_image_pairs': len(rows),
            'previous_image_pairs': sum(len(row['images_previous_then_current']) == 2 for row in rows),
            'scope': 'Verified raw demonstration index; full-response SFT export and training are not performed.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job-dir', type=Path, required=True)
    parser.add_argument('--reuse-generation', type=Path, required=True)
    args = parser.parse_args()
    root = args.job_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    bundle = root / 'verification'
    command = [sys.executable, str(PROJECT / 'scripts/verify_coffee_teacher.py'),
               '--output-dir', str(bundle), '--repair-navigation', '--reuse-generation',
               str(args.reuse_generation.resolve())]
    status = {'state': 'running', 'started_berlin': now(), 'command': command, 'bundle': str(bundle)}
    write(root / 'status.json', status)
    try:
        with (root / 'supervisor.log').open('w') as stream:
            result = subprocess.run(command, cwd=PROJECT, stdout=stream, stderr=subprocess.STDOUT)
        status['exit_code'] = result.returncode
        verification = json.loads((bundle / 'verification.json').read_text())
        status['summary'] = verification['summary']
        passed = result.returncode == 0 and verification['summary']['ready_for_recording']
        if passed:
            evidence = validate_recording(bundle)
            write(bundle / 'recording_evidence_validation.json', evidence)
            status['recording_validation'] = evidence
        status['state'] = 'passed' if passed else 'failed'
    except Exception:
        status['state'] = 'error'
        status['exception'] = traceback.format_exc()
    status['finished_berlin'] = now()
    write(root / 'status.json', status)
    report = PROJECT / 'reports/coffee_teacher_export_repair_2026-12-18.md'
    report_text = ('# Coffee demonstration export repair — December 18, 2026\n\n'
        f"Final status: **{status['state']}**. Finished {status['finished_berlin']}.\n\n"
        'The teacher adapter inserts an explicit FIND only when the next interaction target is invisible. '
        'Every insertion is executed and counted by the official runner. Redundant EMPTY instructions are omitted only when liquid is already absent, with provenance. Any rejected action stops repair. '
        'A separate plain official replay confirms the recorded sequence with the adapter disabled. '
        'The original baseline and model weights are not modified; no model inference or training is run.\n\n'
        f'Job status: `{root}/status.json`. Detailed verification: `{bundle}/verification.json`.\n\n'
        '```json\n' + json.dumps(status, indent=2) + '\n```\n\n'
        'A passing raw demonstration still needs an agreed full-response/memory convention and scene splits '
        'before a larger SFT corpus or training run. One setup does not establish reliability across scenes.\n')
    with report.open('a') as report_stream:
        report_stream.write('\n\n' + report_text)
    with (PROJECT / 'progress.md').open('a') as stream:
        stream.write(f"\n- [{now()}] Background coffee-export repair finalized: {status['state']}. "
            f"Full status/evidence: {root}/status.json and {bundle}/verification.json. "
            'Report: reports/coffee_teacher_export_repair_2026-12-18.md. '
            'Separate plain official replay required for acceptance; no model inference/training, original baseline edits, commit or push.\n')
    return 0 if status['state'] == 'passed' else 1


if __name__ == '__main__':
    sys.exit(main())
