#!/usr/bin/env python3
"""Collect six natural learner failures and independently replay teacher rescues.

This is a recording pilot only. Every action is dispatched and counted by the
unchanged official non-replay runner; neither this supervisor nor the teacher
implements an action loop. All attempts and unsuccessful coverage are retained.
"""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import time
import traceback
import urllib.request

from coffee_training_common import PROJECT, now, read, write, sha

PILOT = PROJECT / 'results/coffee_sft_pilot_20261218T114758+0100'
PARENT = PROJECT / 'results/coffee_balanced_recovery_20261221T133805+0100'
BASE = PROJECT / 'results/coffee_qlora_20261218T161457+0100'
LOCK = PROJECT / 'baselines/parser_feedback_v2/lock.json'
REPORT = PROJECT / 'reports/coffee_learner_takeover_2026-12-23.md'
PHASES = ('preparation', 'brewing', 'cleanup')
SOURCES = ('collect_coffee_takeovers.py', 'coffee_training_common.py',
           'coffee_takeover_runtime.py', 'coffee_takeover_teacher.py',
           'coffee_takeover_export.py', 'coffee_replay_state.py', 'coffee_functional_replay.py',
           'coffee_replay_timing.py',
           'evaluate_coffee_qlora.py',
           'verify_coffee_teacher.py', 'run_coffee_teacher_repair.py',
           'export_coffee_sft.py', 'coffee_recovery.py')
MUTABLE_RUNTIME_FILES = {'AsgardBench/Data/placement_cache.json',
                         'AsgardBench/Data/defective_containers.json'}
WORKER_TIMEOUT_SECONDS = 5400


def collection_plan(pilot=PILOT, include_brewing_retention=False):
    """Fix all six TRAIN starts before any new outcome is observed."""
    previous = {e['id']: e for e in read(pilot / 'collection_plan.json')['episodes']}
    chosen = [('coffee_01', 'preparation', 'FloorPlan7', 'Mug(d)'),
              ('coffee_04', 'preparation', 'FloorPlan12', 'Mug(d)'),
              ('coffee_08', 'brewing', 'FloorPlan13', 'empty'),
              ('coffee_11', 'brewing', 'FloorPlan14', 'empty'),
              ('coffee_03', 'cleanup', 'FloorPlan7', 'has_coffee'),
              ('coffee_06', 'cleanup', 'FloorPlan12', 'has_coffee')]
    if include_brewing_retention:
        # A new fixed protocol retains the original no-takeover case and adds a
        # training start up front, rather than replacing an observed outcome.
        chosen.append(('coffee_02', 'brewing', 'FloorPlan7', 'empty'))
    result = []
    for number, (identity, phase, scene, condition) in enumerate(chosen, 1):
        original = previous[identity]
        if (original['split'] != 'train' or original['scene'] != scene
                or original['condition'] != condition):
            raise ValueError('Fixed learner collection case differs from training partition')
        bundle = pilot / 'episodes' / identity
        verification = read(bundle / 'verification.json')
        if (not verification['summary'].get('ready_for_recording')
                or not verification.get('source_unchanged')
                or not verification.get('external_unchanged')
                or verification['scene'] != scene or verification['condition'] != condition
                or verification['parent_random_seed'] != original['seed']):
            raise ValueError('Original native source identity or verification failed')
        # Native generation also contains a packaging copy under new_plans.
        native_plans = list((bundle / 'generate/dataset').glob('*/plan.json'))
        if len(native_plans) != 1:
            raise ValueError('Expected exactly one original native generation plan')
        native = native_plans[0]
        entry = copy.deepcopy(original)
        entry.update(id=f'takeover_{number:02d}', source_episode_id=identity,
                     phase=phase, source_bundle=str(bundle), native_plan=str(native),
                     native_plan_sha256=sha(native))
        result.append(entry)
    return result


def stripped_reference(native):
    """Keep the ORIGINAL budget and pose rather than the length of a rescue."""
    steps = native.get('steps')
    if not isinstance(steps, list) or not steps or not steps[0].get('pose'):
        raise ValueError('Native reference requires nonempty steps and first-step pose')
    value = copy.deepcopy(native)
    value.pop('steps')
    value['step_count'] = len(steps)
    value['initial_pose'] = copy.deepcopy(steps[0]['pose'])
    return value, len(steps)


def file_inventory(root):
    return {str(p.relative_to(root)): sha(p) for p in root.rglob('*')
            if p.is_file() and not p.is_symlink() and '.venv' not in p.parts
            and '__pycache__' not in p.parts}


def verify_archive(lock):
    archive = Path(lock['artifact_root'])
    if sha(archive / 'manifest.json') != lock['manifest_sha256']:
        raise ValueError('Frozen baseline manifest changed')
    entries = read(archive / 'manifest.json')['payload']
    source = archive / 'payload/benchmark'
    inventory = file_inventory(source)
    for name, value in inventory.items():
        entry = entries.get('benchmark/' + name, entries.get('payload/benchmark/' + name))
        if not entry or entry['sha256'] != value:
            raise ValueError(f'Frozen benchmark differs from its manifest: {name}')
    return source, inventory


def prepare_phase(bundle, phase, source, reference):
    from verify_coffee_teacher import snapshot
    target = bundle / phase
    target.mkdir()
    snapshot(source, target / 'benchmark')
    # Code/prompts remain fixed; only copied runtime cache data may be written.
    for path in (target / 'benchmark').rglob('*'):
        if path.is_file() and (path.suffix in ('.py', '.prompt') or path.name in ('uv.lock', 'pyproject.toml')):
            path.chmod(0o444)
    plan_path = target / 'dataset/learner_takeover' / reference['name'] / 'plan.json'
    write(plan_path, reference)
    plan_path.chmod(0o444)
    (target / 'Test').mkdir()
    return dict(reference=str(plan_path), reference_sha256=sha(plan_path),
                initial_benchmark_sha256=file_inventory(target / 'benchmark'))


def coverage(results):
    counts = {phase: sum(r.get('state') == 'accepted' and r.get('phase') == phase
                         for r in results) for phase in PHASES}
    return dict(accepted_by_phase=counts,
                ready_for_training_data=all(counts[phase] >= 2 for phase in PHASES),
                training_started=False, new_optimizer_updates=0)


def proof_gate_failed(plan, results):
    return bool(plan.get('gate_first_case') and len(results) == 1 and results[0]['state'] != 'accepted')


def assemble(output):
    episodes = [read(path) for path in sorted((output / 'episodes').glob('*.json'))]
    samples = [sample for episode in episodes for sample in episode['samples']]
    provenance = [row for episode in episodes for row in episode['provenance']]
    if len(samples) != len(provenance):
        raise ValueError('Accepted target/provenance counts differ')
    write(output / 'train.json', samples)
    write(output / 'train_provenance.json', provenance)
    summary = dict(accepted_episodes=len(episodes), examples=len(samples), split='train',
                   failed_action_targets=0, training_started=False,
                   original_dataset_modified=False)
    write(output / 'summary.json', summary)
    return summary


def live_gate(bundle):
    """A natural takeover must rescue the original FULL task before tape replay."""
    from coffee_takeover_runtime import actual_drink
    from verify_coffee_teacher import goals_complete
    audit = read(bundle / 'live/audit.json')
    if audit.get('status') != 'complete':
        return 'rejected', 'Live recording worker did not complete; inspect live/audit.json'
    if audit.get('takeover') is None:
        return 'no_takeover', 'No executed student failure in the predeclared phase; no error forced'
    paths = list((bundle / 'live/Test').rglob('plan.json'))
    if len(paths) != 1:
        return 'rejected', 'Expected one final official live plan'
    plan = read(paths[0])
    reference = read(bundle / 'reference.json')['native_reference_steps']
    if (plan.get('task_failed', True) or not goals_complete(plan.get('goal', {}))
            or not any(actual_drink(row) for row in audit.get('steps', []))):
        return 'rejected', 'Teacher takeover did not verify actual coffee and all original final goals'
    if (len(plan.get('steps', [])) != len(audit.get('steps', []))
            or len(audit.get('steps', [])) != len(audit.get('decisions', []))
            or len(plan['steps']) > max(15, int(reference * 1.5))):
        return 'rejected', 'Live decision accounting or original native soft action budget failed'
    return 'ready_for_tape', 'Live natural-failure teacher rescue passed preliminary gates'


def render(root, status):
    plan = read(root / 'collection_plan.json')
    counts = {name: sum(r['state'] == name for r in status['results'])
              for name in ('accepted', 'rejected', 'no_takeover')}
    protocol = plan.get('verification_protocol', 'exact_tape_v1')
    lines = ['# Coffee learner-takeover recording pilot — December 23, 2026', '',
             f"Status: **{status['state']}**; phase **{status.get('phase', 'pending')}**; updated {now()}.", '',
             f"Fixed {len(plan['episodes'])} training cases: {counts['accepted']} accepted, {counts['rejected']} rejected, "
             f"{counts['no_takeover']} without a qualifying natural failure.", '',
             f"Verification protocol: **{protocol}**. First-case gate: **{plan.get('gate_first_case', False)}**.", '',
             'The saved balanced adapter acts through the original frozen-v2 prompt and official '
             'non-replay action loop. The teacher takes over only AFTER an executed learner '
             'failure in the requested phase. No learner error is staged, no unseen state is '
             'added to model inputs, and no budget or final goal is relaxed. Cases that do '
             'not encounter a qualifying failure remain no_takeover; they are not replaced.', '',
             'Each successful rescue is checked by a separate fixed-response tape actor in '
             'the same official non-replay loop, using a fresh pristine source/cache copy and '
             'the original task count and pose. Exact full prompts, responses, executed failures '
             'and audited physical outcomes must match. Legacy exact_tape_v1 also requires '
             'cross-run PNG equality. Opt-in physical_tape_v2 instead requires full engine '
             'metadata/state equality at every input and action; cross-run image differences '
             'are reported separately. Opt-in functional_tape_v3 permits only unique '
             'receptacle-content ID permutations and derived per-object bounding-box '
             'coordinate differences <=1e-6 metre. All root poses, discrete states, '
             'actions, errors, prompts, goals and unknown metadata remain exact. '
             'Raw snapshots and every permitted difference remain recorded; this is '
             'functional training-data verification, not exact visual or physical replay. '
             'Original recording PNG/prompt hashes are always exact. Only successful teacher '
             'actions become targets; the full learner prefix remains input history.', '',
             'This verifies recordings, not model improvement. All scenes are previously '
             'exposed TRAIN kitchens (7/12/13/14). There is no model training in this job.', '',
             '| Case | Original episode | Requested phase | Scene | Result | Targets |',
             '| --- | --- | --- | --- | --- | --- |']
    if plan.get('reused_first_recording'):
        reuse = plan['reused_first_recording']
        insertion = lines.index('| Case | Original episode | Requested phase | Scene | Result | Targets |')
        lines[insertion:insertion] = [
            f"First recording `{reuse['episode_id']}` is copied unchanged from `{reuse['source_job']}` "
            'and reverified before export; its live/tape simulator runs are not repeated. The original '
            'status, source, API log, manifest and evidence hashes are preserved under `reused_first/`. '
            'Remaining fixed cases run normally.', '']
    for episode in plan['episodes']:
        result = next((r for r in status['results'] if r['id'] == episode['id']), {})
        lines.append(f"| {episode['id']} | {episode['source_episode_id']} | {episode['phase']} | "
                     f"{episode['scene']} | {result.get('state', 'pending')} | {result.get('examples', '—')} |")
        if result.get('reason'):
            lines.extend(['', f"{episode['id']}: {result['reason']}", ''])
    if status.get('coverage'):
        lines.extend(['', f"Coverage: `{status['coverage']}`.", ''])
    if status.get('exception'):
        lines.extend(['', 'Supervisor failure:', '```', status['exception'], '```', ''])
    if status.get('integrity'):
        lines.extend(['', f"Integrity: `{status['integrity']}`.", ''])
    lines.extend(['', f'Artifacts: `{root}`; immutable intent/source/inputs, `status.json`, '
                  'all live/tape traces, rejected attempts and accepted `dataset/train.json` '
                  'with provenance. At least six accepted rescues, two per phase, are required for '
                  '`ready_for_training_data`; training never starts automatically.', ''])
    text = '\n'.join(lines)
    (root / 'report.md').write_text(text)
    Path(plan['report_file']).write_text(text)


def persist(root, status):
    status['updated_berlin'] = now()
    status['coverage'] = coverage(status['results'])
    if status.get('state') == 'failed' or not all(status.get('integrity', {}).values()):
        status['coverage']['ready_for_training_data'] = False
    write(root / 'status.json', status)
    render(root, status)


def run_worker(root, episode, phase, port, status, env):
    target = root / 'episodes' / episode['id'] / phase
    child_env = env.copy()
    child_env.update(ASGARDBENCH_DATA_DIR=str(target / 'dataset'),
                     ASGARDBENCH_TEST_DIR=str(target / 'Test'),
                     PYTHONPATH=str(target / 'benchmark'), ASGARDBENCH_QUIET='1',
                     OPENAI_BASE_URL=f'http://127.0.0.1:{port}/v1',
                     OPENAI_API_KEY='local-unused')
    command = ['xvfb-run', '-a', 'uv', 'run', '--project', str(target / 'benchmark'),
               '--no-sync', 'python', '-B', str(root / 'source/collect_coffee_takeovers.py'),
               '--job', str(root), '--worker', phase, '--episode-id', episode['id']]
    with (target / 'console.log').open('w') as stream:
        process = subprocess.Popen(command, cwd=target / 'benchmark', env=child_env,
                                   stdout=stream, stderr=subprocess.STDOUT,
                                   start_new_session=True)
        status.update(phase=phase, child_pid=process.pid, current=episode)
        persist(root, status)
        deadline = time.monotonic() + WORKER_TIMEOUT_SECONDS
        try:
            while process.poll() is None:
                persist(root, status)
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(f'{episode["id"]} {phase} exceeded 5400 seconds; no retry')
                time.sleep(min(10, remaining))
        except BaseException:
            stop_process_group(process)
            raise
        finally:
            status['child_pid'] = None
    return process.returncode


def stop_process_group(process):
    if process.poll() is not None:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait(timeout=15)


def integrity_checks(root, manifest):
    checks = {}
    for key in ('source_sha256', 'preserved_input_sha256', 'frozen_source_sha256'):
        checks[key] = all(Path(path).is_file() and sha(path) == value
                          for path, value in manifest[key].items())
    runtime = {}
    for phase_path, before in manifest['runtime_benchmark_sha256'].items():
        current = file_inventory(Path(phase_path))
        # Official placement and defective-container caches are expected writes.
        expected = {k: v for k, v in before.items() if k not in MUTABLE_RUNTIME_FILES}
        observed = {k: v for k, v in current.items() if k not in MUTABLE_RUNTIME_FILES}
        runtime[phase_path] = expected == observed
    checks['runtime_code_and_pristine_inputs'] = all(runtime.values())
    return checks


def prepare_verified_first_reuse(root, old_root, episodes, protocol, adapter_sha256):
    """Copy a reverified first recording without rerunning or changing its evidence."""
    from coffee_takeover_export import verify_bundle
    root, old_root = Path(root).resolve(), Path(old_root).resolve()
    if root == old_root or root.is_relative_to(old_root) or old_root.is_relative_to(root):
        raise ValueError('Reused recording must come from a separate preserved attempt')
    old_plan, manifest = read(old_root / 'collection_plan.json'), read(old_root / 'manifest.json')
    required = ('source_sha256', 'preserved_input_sha256', 'frozen_source_sha256',
                'runtime_benchmark_sha256')
    if not all(isinstance(manifest.get(key), dict) and manifest[key] for key in required):
        raise ValueError('Reused recording has incomplete source/input manifest')
    if not all(integrity_checks(old_root, manifest).values()):
        raise ValueError('Reused recording original source/input integrity failed')
    if (not episodes or old_plan.get('episodes') != episodes
            or old_plan.get('verification_protocol', 'exact_tape_v1') != protocol
            or old_plan.get('student_adapter_sha256') != adapter_sha256
            or old_plan.get('runtime_interface') != 'frozen_v2'
            or old_plan.get('forced_student_errors') is not False):
        raise ValueError('Reused recording differs from fixed episodes, protocol or student adapter')
    episode = episodes[0]
    source = old_root / 'episodes' / episode['id']
    target = root / 'episodes' / episode['id']
    reference = read(target / 'reference.json')
    if read(source / 'reference.json') != reference:
        raise ValueError('Reused first reference differs from new immutable reference')
    for name in ('reference.json', 'native_plan.json', 'config.json'):
        if sha(source / name) != sha(target / name):
            raise ValueError(f'Reused first {name} differs from pristine task')
    report = verify_bundle(source, episode, reference['native_reference_steps'])
    # Keep actual model-server provenance alongside the unchanged reused audits.
    event_path = old_root / 'evaluation/inference_events.jsonl'
    events = event_path.read_text().splitlines()
    for decision in read(source / 'live/audit.json')['decisions']:
        if decision.get('origin') != 'student':
            continue
        index = decision.get('student_api_event_index')
        if type(index) is not int or not 1 <= index <= len(events):
            raise ValueError('Reused student API event index is invalid')
        raw = events[index - 1]
        event = json.loads(raw)
        if (hashlib.sha256(raw.encode()).hexdigest() != decision['student_api_event_sha256']
                or event.get('arm') != 'hf_nf4_coffee_adapter'
                or event.get('prompt_sha256') != decision['prompt_sha256']
                or event.get('images_previous_then_current_sha256') != decision['image_sha256']
                or event.get('response') != decision['response']):
            raise ValueError('Reused student input/response differs from original API event')
    copies = {}
    for phase in ('live', 'tape'):
        for name in ('audit.json', 'console.log', 'Test'):
            artifact = source / phase / name
            if not artifact.exists() or artifact.is_symlink():
                raise ValueError(f'Missing reused recording artifact: {phase}/{name}')
            paths = [artifact] if artifact.is_file() else list(artifact.rglob('*'))
            for path in paths:
                if path.is_symlink():
                    raise ValueError('Reused evidence may not contain symbolic links')
                if path.is_file():
                    relative = path.relative_to(source)
                    destination = target / relative
                    if destination.exists():
                        raise ValueError(f'Reused recording would overwrite pristine file: {relative}')
                    copies[path] = destination
    for relative in report['input_sha256']:
        if relative == 'reference.json':
            continue
        parts = Path(relative).parts
        if (len(parts) < 2 or parts[0] not in ('live', 'tape')
                or parts[1] not in ('audit.json', 'inputs', 'prompts', 'Test')):
            raise ValueError(f'Reused evidence lies outside allowed recording artifacts: {relative}')
        path, destination = source / relative, target / relative
        if path.is_symlink() or not path.resolve().is_relative_to(source.resolve()):
            raise ValueError('Reused evidence may not contain symbolic links or escape its bundle')
        if destination.exists():
            raise ValueError(f'Reused recording would overwrite pristine file: {relative}')
        copies[path] = destination
    copied_relative = {str(destination.relative_to(target)): sha(path)
                       for path, destination in copies.items()}
    for relative, expected in report['input_sha256'].items():
        if relative == 'reference.json':
            continue
        if copied_relative.get(relative) != expected:
            raise ValueError(f'Reused verified evidence is missing from allowed artifacts: {relative}')
    archive = root / 'reused_first'
    if archive.exists():
        raise ValueError('Reused-source archive already exists')
    archived = [old_root / name for name in ('manifest.json', 'collection_plan.json', 'status.json')]
    archived.append(event_path)
    source_files = list((old_root / 'source').rglob('*'))
    if (not source_files or (old_root / 'source').is_symlink()
            or any(path.is_symlink() for path in source_files)):
        raise ValueError('Reused original source archive is missing or contains symbolic links')
    archived.extend(path for path in source_files if path.is_file())
    for path in archived:
        if not path.is_file() or path.is_symlink():
            raise ValueError(f'Missing reused original provenance: {path}')
    preserved = {}
    for original, destination in list(copies.items()) + [
            (path, archive / path.relative_to(old_root)) for path in archived]:
        destination.parent.mkdir(parents=True, exist_ok=True)
        expected = sha(original)
        shutil.copyfile(original, destination)
        if sha(destination) != expected:
            raise ValueError('Reused artifact copy hash differs')
        destination.chmod(0o444)
        preserved[str(original)] = expected
        preserved[str(destination)] = expected
    write(archive / 'verification.json', report)
    (archive / 'verification.json').chmod(0o444)
    preserved[str(archive / 'verification.json')] = sha(archive / 'verification.json')
    return dict(episode_id=episode['id'], source_job=str(old_root), source_bundle=str(source),
                verification_protocol=protocol, source_trace_sha256=report['source_trace_sha256'],
                evidence_sha256=copied_relative, source_manifest_sha256=sha(old_root / 'manifest.json'),
                original_status_preserved='reused_first/status.json',
                original_api_events='reused_first/evaluation/inference_events.jsonl',
                preserved_sha256=preserved)


def reused_first_for_episode(plan, episode):
    """A declared reuse applies exclusively to the unchanged first fixed case."""
    reuse = plan.get('reused_first_recording')
    if reuse is None:
        return None
    if (not isinstance(reuse, dict) or not plan.get('episodes')
            or reuse.get('episode_id') != plan['episodes'][0]['id']
            or reuse.get('verification_protocol') != plan.get('verification_protocol', 'exact_tape_v1')):
        raise ValueError('Invalid immutable first-recording reuse declaration')
    return reuse if episode == plan['episodes'][0] else None


def run(root):
    plan = read(root / 'collection_plan.json')
    manifest = read(root / 'manifest.json')
    status = dict(state='running', phase='server_startup', pid=os.getpid(),
                  started_berlin=now(), results=[], current=None, child_pid=None,
                  training_started=False, new_optimizer_updates=0)
    env = os.environ.copy()
    env.update(HOUSEHOLD_AGENT_PROJECT=str(PROJECT), PYTHONDONTWRITEBYTECODE='1',
               HF_HUB_OFFLINE='1', HF_HUB_DISABLE_IMPLICIT_TOKEN='1',
               TOKENIZERS_PARALLELISM='false')
    server = None
    try:
        if not all(integrity_checks(root, manifest).values()):
            raise RuntimeError('Immutable input/source integrity failed before startup')
        (root / 'evaluation').mkdir(exist_ok=False)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        with (root / 'evaluation/server.log').open('w') as stream:
            server = subprocess.Popen([str(root / '.venv/bin/python'), '-B',
                str(root / 'source/evaluate_coffee_qlora.py'), '--job', str(root),
                '--server', '--port', str(port)], cwd=PROJECT, env=env,
                stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
        status.update(server_pid=server.pid, server_port=port)
        deadline = time.monotonic() + 300
        while True:
            persist(root, status)
            if server.poll() is not None:
                raise RuntimeError('Inference server exited; inspect evaluation/server.log')
            try:
                with urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=2) as reply:
                    if reply.status == 200:
                        break
            except Exception:
                pass
            if time.monotonic() >= deadline:
                raise TimeoutError('Inference server did not become ready within 300 seconds')
            time.sleep(2)
        from coffee_takeover_export import export_bundle, verify_bundle
        for episode in plan['episodes']:
            result = dict(id=episode['id'], phase=episode['phase'], state='rejected')
            bundle = root / 'episodes' / episode['id']
            try:
                if server.poll() is not None:
                    raise RuntimeError('Inference server stopped before the next fixed case')
                reuse = reused_first_for_episode(plan, episode)
                if reuse is not None:
                    native_steps = read(bundle / 'reference.json')['native_reference_steps']
                    reverified = verify_bundle(bundle, episode, native_steps)
                    if reverified['source_trace_sha256'] != reuse.get('source_trace_sha256'):
                        raise ValueError('Reused verified recording differs from immutable reuse declaration')
                    result.update(export_bundle(bundle, root / 'dataset', episode, native_steps))
                    result.update(state='accepted', reused_verified_recording=True,
                                  reused_recording_origin=reuse['source_bundle'],
                                  reason='Unchanged prior live/tape recording independently reverified and exported; no rerun')
                else:
                    result['live_exit_code'] = run_worker(root, episode, 'live', port, status, env)
                    result['state'], result['reason'] = live_gate(bundle)
                    if result['live_exit_code'] != 0:
                        result.update(state='rejected', reason='Live worker failed; preserve audit and console.log')
                    if result['state'] == 'ready_for_tape':
                        result['tape_exit_code'] = run_worker(root, episode, 'tape', port, status, env)
                        if result['tape_exit_code'] != 0:
                            result.update(state='rejected', reason='Independent response tape failed; inspect tape artifacts')
                        else:
                            native_steps = read(bundle / 'reference.json')['native_reference_steps']
                            result.update(export_bundle(bundle, root / 'dataset', episode, native_steps))
                            result.update(state='accepted', reason='Faithful independent replay and original full-task gates passed')
            except Exception:
                result.update(state='rejected', reason=traceback.format_exc())
            result['finished_berlin'] = now()
            status['results'].append(result)
            status['dataset'] = assemble(root / 'dataset')
            status.update(current=None, phase='between_cases')
            persist(root, status)
            if proof_gate_failed(plan, status['results']):
                status.update(state='completed', phase='proof_gate_failed',
                              gated_cases_not_attempted=[e['id'] for e in plan['episodes'][1:]])
                break
            if server.poll() is not None:
                raise RuntimeError('Inference server stopped; remaining planned cases not attempted')
        if status.get('phase') != 'proof_gate_failed':
            status.update(state='completed', phase='finished')
    except Exception:
        status.update(state='failed', exception=traceback.format_exc())
        traceback.print_exc()
    finally:
        if server is not None and server.poll() is None:
            try:
                stop_process_group(server)
            except Exception:
                status.update(state='failed', server_shutdown_exception=traceback.format_exc())
        status['integrity'] = integrity_checks(root, manifest)
        if not all(status['integrity'].values()):
            status['state'] = 'failed'
        status.update(current=None, child_pid=None, finished_berlin=now())
        persist(root, status)
        with (PROJECT / 'progress.md').open('a') as log:
            counts = {name: sum(r['state'] == name for r in status['results'])
                      for name in ('accepted', 'rejected', 'no_takeover')}
            log.write(f"\n- [{now()}] Natural learner-takeover recording pilot finalized {status['state']}; "
                f"counts{counts}; coverage{status['coverage']}; integrity{status['integrity']}. "
                f"Fixed {len(plan['episodes'])} TRAIN-only starts, all attempted traces/failure reasons preserved at {root}/status.json; "
                f"report {plan['report_file']}. Only independently replayed full-task successful teacher "
                'targets exported with exact original v2 inputs and complete learner context. No forced '
                'mistakes, outcome-selected retries, automatic training, optimizer updates, baseline edits '
                'or model-improvement claim.\n')
    return 0 if status['state'] == 'completed' else 1


def launch(root, verification_protocol='exact_tape_v1', gate_first_case=False,
           include_brewing_retention=False, reuse_verified_first=None):
    # Validate all original identities BEFORE creating a new immutable attempt.
    if verification_protocol not in ('exact_tape_v1', 'physical_tape_v2', 'functional_tape_v3'):
        raise ValueError('Unknown verification protocol')
    episodes = collection_plan(include_brewing_retention=include_brewing_retention)
    training = read(PARENT / 'pilot/result.json')
    adapter = PARENT / 'pilot/adapter'
    if training.get('state') != 'passed' or sha(adapter / 'adapter_model.safetensors') != training['adapter_sha256']:
        raise ValueError('Saved balanced adapter integrity failed')
    lock = read(LOCK)
    frozen, frozen_hashes = verify_archive(lock)
    for name in SOURCES:
        if not (PROJECT / 'scripts' / name).is_file():
            raise ValueError(f'Required recording source missing: {name}')
    root.mkdir(parents=True, exist_ok=False)
    for name in ('checkpoint', '.venv'):
        (root / name).symlink_to(BASE / name, target_is_directory=True)
    source = root / 'source'
    source.mkdir()
    for name in SOURCES:
        shutil.copyfile(PROJECT / 'scripts' / name, source / name)
        (source / name).chmod(0o444)
    shutil.copytree(adapter, root / 'pilot/adapter')
    preserved = {str(path): sha(path) for path in adapter.rglob('*') if path.is_file()}
    preserved.update({str(path): sha(path) for path in (root / 'pilot/adapter').rglob('*') if path.is_file()})
    runtime_hashes = {}
    for episode in episodes:
        bundle = root / 'episodes' / episode['id']
        bundle.mkdir(parents=True)
        native_file = Path(episode['native_plan'])
        native = read(native_file)
        reference, count = stripped_reference(native)
        if native['scene'] != episode['scene']:
            raise ValueError('Native plan scene differs from fixed episode')
        shutil.copyfile(native_file, bundle / 'native_plan.json')
        write(bundle / 'reference.json', dict(episode=episode, native_reference_steps=count,
              source_snapshot_unchanged=True, native_plan_sha256=sha(native_file),
              initial_pose=reference['initial_pose'], verification_protocol=verification_protocol))
        if verification_protocol == 'functional_tape_v3':
            from coffee_functional_replay import NORMALIZATION_CONTRACT
            details = read(bundle / 'reference.json')
            details['functional_normalization_contract'] = copy.deepcopy(NORMALIZATION_CONTRACT)
            write(bundle / 'reference.json', details)
        write(bundle / 'config.json', lock['config'])
        for phase in ('live', 'tape'):
            details = prepare_phase(bundle, phase, frozen, reference)
            runtime_hashes[str(bundle / phase / 'benchmark')] = details['initial_benchmark_sha256']
            preserved[details['reference']] = details['reference_sha256']
        for path in (bundle / 'native_plan.json', bundle / 'reference.json', bundle / 'config.json'):
            path.chmod(0o444)
            preserved[str(path)] = sha(path)
        for path in (native_file, Path(episode['source_bundle']) / 'verification.json'):
            preserved[str(path)] = sha(path)
    reused_first = None
    if reuse_verified_first is not None:
        reused_first = prepare_verified_first_reuse(root, reuse_verified_first, episodes,
                                                   verification_protocol, training['adapter_sha256'])
        preserved.update(reused_first.pop('preserved_sha256'))
    inference = copy.deepcopy(read(PARENT / 'experiment_plan.json'))
    inference.pop('comparison_adapter', None)
    inference.pop('evaluation', None)
    inference['evaluation'] = dict(arms=['hf_nf4_base', 'hf_nf4_coffee_adapter'],
                                  official_runner=True, runtime_interface='frozen_v2')
    inference['collection_only'] = True
    write(root / 'experiment_plan.json', inference)
    report_file = (REPORT if verification_protocol == 'exact_tape_v1' else PROJECT / 'reports' /
        ('coffee_learner_takeover_v3_2026-12-23.md' if verification_protocol == 'functional_tape_v3'
         else 'coffee_learner_takeover_v2_2026-12-23.md'))
    plan = dict(created_berlin=now(), project=str(PROJECT), report_file=str(report_file),
                episodes=episodes, student_adapter_sha256=training['adapter_sha256'],
                runtime_interface='frozen_v2', forced_student_errors=False,
                takeover_trigger='first executed learner failure in requested phase; next decision teacher',
                replay='exact response tape through unchanged official non-replay loop',
                phase_coverage_required={phase: 2 for phase in PHASES},
                verification_protocol=verification_protocol, gate_first_case=gate_first_case,
                include_brewing_retention=include_brewing_retention,
                training_started=False, new_optimizer_updates=0,
                no_outcome_selected_retries=True)
    if reused_first is not None:
        plan['reused_first_recording'] = reused_first
    write(root / 'collection_plan.json', plan)
    for path in (root / 'collection_plan.json', root / 'experiment_plan.json'):
        path.chmod(0o444)
        preserved[str(path)] = sha(path)
    for path in (LOCK, Path(lock['artifact_root']) / 'manifest.json', PARENT / 'pilot/result.json',
                 PARENT / 'experiment_plan.json', PILOT / 'collection_plan.json'):
        preserved[str(path)] = sha(path)
    write(root / 'manifest.json', dict(created_berlin=now(),
          source_sha256={str(path): sha(path) for path in source.iterdir()},
          preserved_input_sha256=preserved,
          frozen_source_sha256={str(frozen / name): value for name, value in frozen_hashes.items()},
          runtime_benchmark_sha256=runtime_hashes))
    (root / 'manifest.json').chmod(0o444)
    status = dict(state='starting', phase='launch', results=[], training_started=False,
                  new_optimizer_updates=0)
    persist(root, status)
    env = os.environ.copy()
    env.update(HOUSEHOLD_AGENT_PROJECT=str(PROJECT), PYTHONDONTWRITEBYTECODE='1')
    with (root / 'supervisor.log').open('w') as stream:
        process = subprocess.Popen([str(root / '.venv/bin/python'), '-B',
            str(source / 'collect_coffee_takeovers.py'), '--job', str(root), '--run'],
            cwd=PROJECT, env=env, stdout=stream, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, start_new_session=True)
    write(root / 'launch.json', dict(pid=process.pid, started_berlin=now(), job=str(root)))
    print(dict(pid=process.pid, job=str(root)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job', type=Path, required=True)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--run', action='store_true')
    group.add_argument('--worker', choices=('live', 'tape'))
    parser.add_argument('--episode-id')
    parser.add_argument('--verification-protocol',
                        choices=('exact_tape_v1', 'physical_tape_v2', 'functional_tape_v3'),
                        default='exact_tape_v1')
    parser.add_argument('--gate-first-case', action='store_true')
    parser.add_argument('--include-brewing-retention', action='store_true')
    parser.add_argument('--reuse-verified-first', type=Path,
                        help='Reuse only the independently reverified first live/tape recording from this preserved job')
    args = parser.parse_args()
    root = args.job.resolve()
    if args.worker:
        if not args.episode_id:
            parser.error('--worker requires --episode-id')
        from coffee_takeover_runtime import worker
        return worker(root, args.episode_id, args.worker)
    if args.run:
        return run(root)
    launch(root, args.verification_protocol, args.gate_first_case, args.include_brewing_retention,
           args.reuse_verified_first)
    return 0


if __name__ == '__main__':
    sys.exit(main())
