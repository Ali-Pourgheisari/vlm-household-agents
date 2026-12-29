#!/usr/bin/env python3
"""Verify the placement fix on the failed fixed task and one retention task."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback

from coffee_training_common import PROJECT, now, read, write, sha

PRIOR = PROJECT / 'results/coffee_bounded_start_rollout_20261224T161543+0100'
CASES = (
    dict(id='heldout_prefilled_16', scene='FloorPlan16', condition='has_coffee', seed=2026122403),
    dict(id='retention_dirty_7', scene='FloorPlan7', condition='Mug(d)', seed=20261217),
)
SOURCES = ('verify_coffee_placement.py', 'verify_coffee_teacher.py',
           'coffee_placement_guard.py', 'coffee_training_common.py', 'run_coffee_teacher_repair.py')
REPORT = PROJECT / 'reports/coffee_placement_guard_2026-12-24.md'


def persist(root, status):
    status['updated_berlin'] = now()
    write(root / 'status.json', status)
    text = ('# Coffee placement affordance repair\n\n'
        f"Status: **{status['state']}**; phase **{status['phase']}**; updated {now()}.\n\n"
        'The opt-in guard checks the current simulator receptacle flag before official '
        'placement candidate execution, preserving the original ordering and fallback '
        'selection. Explicit actions to invalid targets receive a concrete rejection, '
        'without a substituted target. No force placement, object relocation, custom '
        'action loop or task/seed replacement. Frozen baseline and current model stay fixed.\n\n'
        'Fixed verification: the original failed FloorPlan16 prefilled-coffee task, '
        'seed2026122403; FloorPlan7 dirty-mug retention task, seed20261217. Each requires '
        'full native generation, navigation-complete recording, independent official '
        'replay, actual coffee consumption, all cleaning/storage goals and the original '
        'native action budget. No inference or optimization is performed. Failed attempts '
        'are preserved. The bounded-start changes remain reverted during this proof.\n\n'
        f"Cases: `{status.get('cases', {})}`\n\n"
        f"Integrity: `{status.get('integrity')}`\n\n"
        f"Failure: `{status.get('exception')}`\n\n"
        f"Rollback: `{status.get('rollback')}`\n\nArtifacts: `{root}`.\n")
    (root / 'report.md').write_text(text)
    REPORT.write_text(text)


def rollback(root):
    manifest = read(root / 'manifest.json')
    restored, conflicts = [], []
    # Restore the entry point; archived source retains the fix for investigation.
    for name, entry in manifest['live_changes'].items():
        path = PROJECT / name
        if not path.exists() or sha(path) != entry['enabled_sha256']:
            conflicts.append(name)
            continue
        if entry['before']:
            shutil.copyfile(entry['before'], path)
        else:
            path.unlink()
        restored.append(name)
    result = dict(restored=restored, conflicts=conflicts, model_default_changed=False)
    write(root / 'rollback_result.json', result)
    return result


def run(root):
    from run_coffee_teacher_repair import validate_recording
    manifest = read(root / 'manifest.json')
    status = dict(state='running', phase='preflight', started_berlin=now(), pid=os.getpid(),
                  child_pid=None, training_started=False, new_optimizer_updates=0, cases={})
    child = None
    try:
        for case in CASES:
            status.update(phase=case['id'])
            persist(root, status)
            bundle = root / 'cases' / case['id']
            command = [sys.executable, '-B', str(root / 'source/verify_coffee_teacher.py'),
                '--output-dir', str(bundle), '--scene', case['scene'], '--condition',
                case['condition'], '--seed', str(case['seed']), '--path-compat',
                '--repair-navigation', '--placement-guard']
            with (root / f"{case['id']}.log").open('w') as stream:
                child = subprocess.Popen(command, cwd=PROJECT,
                    env=dict(os.environ, HOUSEHOLD_AGENT_PROJECT=str(PROJECT), PYTHONDONTWRITEBYTECODE='1'),
                    stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
                status['child_pid'] = child.pid
                deadline = time.monotonic() + 2700
                while child.poll() is None:
                    persist(root, status)
                    if time.monotonic() > deadline:
                        raise TimeoutError('Fixed teacher verification exceeded its timeout')
                    time.sleep(2)
            status['child_pid'] = None
            verification = read(bundle / 'verification.json')
            summary = verification['summary']
            if child.returncode != 0 or summary.get('ready_for_recording') is not True:
                raise ValueError(f"Full native/recording/replay verification failed: {case['id']}")
            recording = validate_recording(bundle)
            write(bundle / 'recording_evidence_validation.json', recording)
            guard = read(bundle / 'generate/placement_guard.json')
            rejected = [item for batch in guard['candidate_batches'] for item in batch['rejected']]
            if case['id'] == 'heldout_prefilled_16':
                if not any(item['name'] == 'Sink_4c546307' and item['receptacle'] is False for item in rejected):
                    raise ValueError('Fixed failed scene did not exercise the invalid Sink guard')
                prior = PRIOR / 'training/heldout_references/heldout_prefilled_16/generate'
                old = read(prior / 'audit.json')['initial_states'][0]
                new = read(bundle / 'generate/audit.json')['initial_states'][0]
                if old != new:
                    raise ValueError('Corrected native generation changed the original fixed initial task state')
                write(bundle / 'initial_state_comparison.json', dict(
                    exact_audited_initial_state=True, previous=str(prior),
                    scope='agent, inventory, task goals and audited semantic object fields; not PNG/full physical metadata'))
            status['cases'][case['id']] = dict(state='passed', summary=summary,
                native_reference_steps=verification['original_reference_steps'],
                native_soft_budget=verification['original_soft_action_limit'],
                recording=recording, rejected_invalid_receptacles=rejected)
            persist(root, status)
        status.update(state='completed', phase='finished')
    except Exception:
        status.update(state='failed', exception=traceback.format_exc())
        traceback.print_exc()
    finally:
        if child is not None and child.poll() is None:
            # Terminate its whole group, including any official simulator worker.
            import signal
            os.killpg(child.pid, signal.SIGTERM)
            try: child.wait(timeout=30)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait(timeout=10)
        integrity = dict(source_unchanged=all(sha(p) == digest for p, digest in manifest['source_sha256'].items()),
                         inputs_unchanged=all(sha(p) == digest for p, digest in manifest['input_sha256'].items()))
        status['integrity'] = integrity
        if not all(integrity.values()):
            status['state'] = 'failed'
        if status['state'] != 'completed':
            status['rollback'] = rollback(root)
        status.update(child_pid=None, finished_berlin=now())
        persist(root, status)
        with (PROJECT / 'progress.md').open('a') as log:
            log.write(f"\n- [{now()}] Placement guard proof finalized {status['state']}; "
                f"cases {list(status['cases'])}; integrity {integrity}; rollback {status.get('rollback')}. "
                f"Evidence {root}; report reports/{REPORT.name}. No inference/optimizer updates.\n")
    return 0 if status['state'] == 'completed' else 1


def launch(root):
    root.mkdir(parents=True, exist_ok=False)
    (root / 'source').mkdir()
    for name in SOURCES:
        shutil.copyfile(PROJECT / 'scripts' / name, root / 'source' / name)
        (root / 'source' / name).chmod(0o444)
    before = PRIOR / 'source/verify_coffee_teacher.py'
    changes = {f'scripts/{name}': dict(enabled_sha256=sha(PROJECT / 'scripts' / name),
        before=str(before) if name == 'verify_coffee_teacher.py' else None)
        for name in ('verify_coffee_teacher.py', 'coffee_placement_guard.py')}
    inputs = [PRIOR / 'status.json', before,
              PRIOR / 'training/heldout_references/heldout_prefilled_16/generate/audit.json']
    write(root / 'intent.json', dict(created_berlin=now(), cases=CASES,
        original_failure=str(PRIOR), no_outcome_selected_retries=True,
        protocol='same fixed native generation with affordance bug fix; independently replay every action'))
    inputs.append(root / 'intent.json')
    write(root / 'manifest.json', dict(source_sha256={str(p):sha(p) for p in (root / 'source').iterdir()},
        input_sha256={str(p):sha(p) for p in inputs}, live_changes=changes))
    persist(root, dict(state='prepared', phase='awaiting_launch', training_started=False))
    with (root / 'supervisor.log').open('w') as stream:
        child = subprocess.Popen([sys.executable, '-B', str(root / 'source/verify_coffee_placement.py'),
            '--run', '--job', str(root)], cwd=PROJECT,
            env=dict(os.environ, HOUSEHOLD_AGENT_PROJECT=str(PROJECT)),
            stdout=stream, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
    write(root / 'launch.json', dict(pid=child.pid, started_berlin=now()))
    subprocess.run([sys.executable, '-B', str(PROJECT / 'scripts/check_background_progress.py'),
                    '--track', str(root)], check=True, stdout=subprocess.DEVNULL)
    print(dict(job=str(root), pid=child.pid))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job', type=Path, required=True)
    parser.add_argument('--run', action='store_true')
    args = parser.parse_args()
    if args.run:
        sys.exit(run(args.job.resolve()))
    launch(args.job.resolve())
