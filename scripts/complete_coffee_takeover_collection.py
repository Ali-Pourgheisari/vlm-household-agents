#!/usr/bin/env python3
"""Preserve verified recoveries, test one pacing fix, then collect two fixed cases.

This supervisor launches only the unchanged official runner through the existing
recording worker. It never dispatches simulator actions or starts training.
"""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import traceback
import urllib.request

import collect_coffee_takeovers as collector
from coffee_training_common import PROJECT, now, read, write, sha

OLD = PROJECT / 'results/coffee_learner_takeover_v3_continuation_20261223T172020+0100'
ACCEPTED = ('takeover_01', 'takeover_02', 'takeover_03')
HISTORICAL = ('takeover_04', 'takeover_07')
CLEANUP = ('takeover_05', 'takeover_06')
ADDITIONAL = ('takeover_08', 'takeover_09')
PROTOCOL = 'functional_tape_v3'
EXTRA_SOURCES = ('complete_coffee_takeover_collection.py', 'coffee_takeover_extension.py',
                 'coffee_replay_timing.py')


def copy_preserved(original, destination, preserved):
    original, destination = Path(original), Path(destination)
    if (not original.is_file() or original.is_symlink() or destination.exists()
            or destination.is_symlink()):
        raise ValueError(f'Cannot preserve missing, linked or existing artifact: {original}')
    destination.parent.mkdir(parents=True, exist_ok=True)
    expected = sha(original)
    shutil.copyfile(original, destination)
    if sha(destination) != expected:
        raise ValueError('Preserved artifact copy differs')
    destination.chmod(0o444)
    preserved.update({str(original): expected, str(destination): expected})


def copy_phase_evidence(source, target, phase, preserved):
    """Copy recording artifacts, excluding old mutable benchmark/cache copies."""
    source, target = Path(source), Path(target)
    for required in ('audit.json', 'console.log', 'Test'):
        if not (source / phase / required).exists():
            raise ValueError(f'Missing original {phase} artifact: {required}')
    for name in ('audit.json', 'console.log', 'Test', 'inputs', 'prompts'):
        entry = source / phase / name
        if not entry.exists():
            continue
        paths = [entry] if entry.is_file() else sorted(entry.rglob('*'))
        if entry.is_symlink() or any(path.is_symlink() for path in paths):
            raise ValueError('Recording evidence may not contain symbolic links')
        for path in paths:
            if path.is_file():
                copy_preserved(path, target / path.relative_to(source), preserved)


def attest_student_events(bundle, event_path):
    """Verify one-based actual API attestations against the correct original log."""
    lines = Path(event_path).read_text().splitlines()
    count = 0
    for decision in read(Path(bundle) / 'live/audit.json')['decisions']:
        if decision.get('origin') != 'student':
            continue
        index = decision.get('student_api_event_index')
        if type(index) is not int or not 1 <= index <= len(lines):
            raise ValueError('Preserved student API event index is invalid')
        raw = lines[index - 1]
        event = json.loads(raw)
        if (hashlib.sha256(raw.encode()).hexdigest() != decision.get('student_api_event_sha256')
                or event.get('arm') != 'hf_nf4_coffee_adapter'
                or event.get('prompt_sha256') != decision.get('prompt_sha256')
                or event.get('images_previous_then_current_sha256') != decision.get('image_sha256')
                or event.get('response') != decision.get('response')):
            raise ValueError('Preserved student tuple differs from original API event')
        count += 1
    if count == 0:
        raise ValueError('Preserved live recording has no attested student prefix')
    return count


def event_log_for_episode(old, old_plan, episode):
    if episode['id'] == 'takeover_01':
        reuse = old_plan.get('reused_first_recording', {})
        if reuse.get('episode_id') != episode['id']:
            raise ValueError('Original first-case API provenance is missing')
        path = old / 'reused_first/evaluation/inference_events.jsonl'
    else:
        path = old / 'evaluation/inference_events.jsonl'
    attest_student_events(old / 'episodes' / episode['id'], path)
    return path


def validate_original(old, episodes, adapter_sha256):
    old_plan, old_status, manifest = (read(old / name) for name in
        ('collection_plan.json', 'status.json', 'manifest.json'))
    required = ('source_sha256', 'preserved_input_sha256', 'frozen_source_sha256',
                'runtime_benchmark_sha256')
    if not all(isinstance(manifest.get(key), dict) and manifest[key] for key in required):
        raise ValueError('Original collection has incomplete integrity manifest')
    if not all(collector.integrity_checks(old, manifest).values()):
        raise ValueError('Original collection source/input integrity failed')
    if (old_plan.get('episodes') != episodes[:7]
            or old_plan.get('verification_protocol') != PROTOCOL
            or old_plan.get('student_adapter_sha256') != adapter_sha256
            or old_plan.get('runtime_interface') != 'frozen_v2'
            or old_plan.get('forced_student_errors') is not False
            or old_status.get('state') != 'completed'):
        raise ValueError('Original collection differs from fixed episodes, interface or adapter')
    results = {row['id']: row for row in old_status['results']}
    expected = {**{key: 'accepted' for key in ACCEPTED},
                **{key: 'no_takeover' for key in HISTORICAL},
                **{key: 'rejected' for key in CLEANUP}}
    if set(results) != set(expected) or any(results[key]['state'] != value for key, value in expected.items()):
        raise ValueError('Original seven outcomes differ from declared preserved collection')
    return old_plan, old_status, results


def preserve_accepted_dataset(old, root, episode, preserved):
    """Retain the original accepted export bytes and original source provenance."""
    from coffee_takeover_export import verify_bundle
    bundle = root / 'episodes' / episode['id']
    report = verify_bundle(bundle, episode, read(bundle / 'reference.json')['native_reference_steps'])
    verification_file = old / 'dataset/verification' / (episode['id'] + '.json')
    original_report = read(verification_file)
    old_result = next(row for row in read(old / 'status.json')['results'] if row['id'] == episode['id'])
    if (old_result.get('state') != 'accepted'
            or old_result.get('verification_sha256') != sha(verification_file)):
        raise ValueError('Accepted original verification differs from preserved supervisor outcome')
    if report['source_trace_sha256'] != original_report.get('source_trace_sha256'):
        raise ValueError('Accepted original source trace differs from verification')
    original_episode = old / 'dataset/episodes' / (episode['id'] + '.json')
    exported = read(original_episode)
    if (exported.get('episode') != episode
            or len(exported['samples']) != len(report['teacher_decisions'])
            or len(exported['provenance']) != len(exported['samples'])):
        raise ValueError('Accepted original export identity or target count differs')
    for name in ('episodes', 'verification'):
        copy_preserved(old / 'dataset' / name / (episode['id'] + '.json'),
                       root / 'dataset' / name / (episode['id'] + '.json'), preserved)
    live = read(bundle / 'live/audit.json')
    for sample, provenance, index in zip(exported['samples'], exported['provenance'], report['teacher_decisions']):
        decision = live['decisions'][index - 1]
        expected_conversations = [
            {'from': 'human', 'value': '<image>\n' * len(decision['images'])
                + (bundle / 'live' / decision['prompt']).read_text()},
            {'from': 'gpt', 'value': decision['response']}]
        if sample['conversations'] != expected_conversations:
            raise ValueError('Accepted export differs from unchanged actual teacher input/response')
        if (provenance.get('decision') != index
                or provenance.get('source_trace_sha256') != report['source_trace_sha256']
                or provenance.get('verification_sha256') != sha(verification_file)
                or provenance.get('image_sha256') != decision['image_sha256']
                or provenance.get('prompt_sha256') != decision['prompt_sha256']
                or provenance.get('source_bundle') != str(old / 'episodes' / episode['id'])
                or len(sample['image']) != len(decision['image_sha256'])):
            raise ValueError('Accepted export provenance differs from original recording')
        for relative, expected in zip(sample['image'], decision['image_sha256']):
            if not (old / 'dataset' / relative).resolve().is_relative_to((old / 'dataset').resolve()):
                raise ValueError('Accepted exported image escapes original dataset')
            if sha(old / 'dataset' / relative) != expected:
                raise ValueError('Accepted exported image differs from original input')
            destination = root / 'dataset' / relative
            if destination.exists():
                if sha(destination) != expected:
                    raise ValueError('Shared accepted image differs')
            else:
                copy_preserved(old / 'dataset' / relative, destination, preserved)
    return report


def render(root, status):
    plan = read(root / 'collection_plan.json')
    rows = {row['id']: row for row in status['results']}
    lines = ['# Coffee recovery collection completion', '',
        f"Status: **{status['state']}**; phase **{status.get('phase')}**; updated {now()}.", '',
        'The original seven cases and their outcomes remain preserved. Three accepted recordings '
        'and all 99 original examples are reused byte for byte; the two no-takeover cases are historical '
        'context and have no new model calls. The two successful cleanup live traces remain unchanged. '
        'Each receives one new independent official response-tape run with a predeclared passive '
        '30-second wait before returning response 1. This wait adds no simulator action and changes '
        'no state directly. Temperature and every existing discrete/full-goal check remain exact. '
        'The first failed cleanup proof stops all remaining work, including GPU/model startup. '
        'Only if both pass are the two additional fixed TRAIN brewing cases attempted once.', '',
        'Functional replay retains the existing <=1e-6 metre derived bounding-box allowance and '
        'unique receptacle-content permutations; no other normalization is added. No training '
        'or optimizer updates run in this job. Successful collection does not show model improvement.', '',
        '| Case | Source | Phase | Result | Targets |', '| --- | --- | --- | --- | --- |']
    for episode in plan['episodes']:
        row = rows.get(episode['id'], {})
        lines.append(f"| {episode['id']} | {episode['source_episode_id']} | {episode['phase']} | "
                     f"{row.get('state', 'pending')} | {row.get('examples', '—')} |")
        if row.get('reason'):
            lines.extend(['', f"{episode['id']}: {row['reason']}", ''])
    for key in ('coverage', 'integrity', 'exception', 'gated_cases_not_attempted'):
        if key in status:
            lines.extend(['', f'{key}: `{status[key]}`', ''])
    lines.extend(['', f'Artifacts: `{root}`. Original provenance and rejected tapes: `prior_collection/`.', ''])
    text = '\n'.join(lines)
    (root / 'report.md').write_text(text)
    Path(plan['report_file']).write_text(text)


def persist(root, status):
    status['updated_berlin'] = now()
    status['coverage'] = collector.coverage(status['results'])
    if status['state'] == 'failed' or not all(status.get('integrity', {}).values()):
        status['coverage']['ready_for_training_data'] = False
    write(root / 'status.json', status)
    render(root, status)


def run_worker(root, episode, phase, port, status, env, persist_fn=None):
    """Use the established official worker, with this supervisor's status writer."""
    target = root / 'episodes' / episode['id'] / phase
    child_env = dict(env, ASGARDBENCH_DATA_DIR=str(target / 'dataset'),
        ASGARDBENCH_TEST_DIR=str(target / 'Test'), PYTHONPATH=str(target / 'benchmark'),
        ASGARDBENCH_QUIET='1', OPENAI_BASE_URL=f'http://127.0.0.1:{port}/v1', OPENAI_API_KEY='local-unused')
    command = ['xvfb-run', '-a', 'uv', 'run', '--project', str(target / 'benchmark'), '--no-sync',
               'python', '-B', str(root / 'source/collect_coffee_takeovers.py'), '--job', str(root),
               '--worker', phase, '--episode-id', episode['id']]
    with (target / 'console.log').open('w') as stream:
        process = subprocess.Popen(command, cwd=target / 'benchmark', env=child_env,
            stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
        status.update(phase=phase, current=episode, child_pid=process.pid)
        deadline = time.monotonic() + collector.WORKER_TIMEOUT_SECONDS
        try:
            while process.poll() is None:
                (persist_fn or persist)(root, status)
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError('Official recording worker timed out; no retry')
                time.sleep(min(10, remaining))
        except BaseException:
            collector.stop_process_group(process)
            raise
        finally:
            status['child_pid'] = None
    return process.returncode


def start_server(root, port, status, env, persist_fn=None):
    with (root / 'evaluation/server.log').open('w') as stream:
        server = subprocess.Popen([str(root / '.venv/bin/python'), '-B',
            str(root / 'source/evaluate_coffee_qlora.py'), '--job', str(root), '--server', '--port', str(port)],
            cwd=PROJECT, env=env, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
    status.update(server_pid=server.pid, server_port=port, phase='server_startup')
    deadline = time.monotonic() + 300
    try:
        while True:
            (persist_fn or persist)(root, status)
            if server.poll() is not None:
                raise RuntimeError('Inference server exited; inspect server.log')
            try:
                with urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=2) as reply:
                    if reply.status == 200:
                        return server
            except Exception:
                pass
            if time.monotonic() >= deadline:
                raise TimeoutError('Inference server startup timed out')
            time.sleep(2)
    except BaseException:
        collector.stop_process_group(server)
        raise


def run(root):
    from coffee_takeover_export import export_bundle, verify_bundle
    plan, manifest = read(root / 'collection_plan.json'), read(root / 'manifest.json')
    status = dict(state='running', phase='reverify_preserved', pid=os.getpid(), started_berlin=now(),
        results=[], current=None, child_pid=None, training_started=False, new_optimizer_updates=0)
    env = dict(os.environ, HOUSEHOLD_AGENT_PROJECT=str(PROJECT), PYTHONDONTWRITEBYTECODE='1',
        HF_HUB_OFFLINE='1', HF_HUB_DISABLE_IMPLICIT_TOKEN='1', TOKENIZERS_PARALLELISM='false')
    server = None
    try:
        status['integrity'] = collector.integrity_checks(root, manifest)
        if not all(status['integrity'].values()):
            raise ValueError('Immutable source/input integrity failed before startup')
        by_id = {episode['id']: episode for episode in plan['episodes']}
        for identity in ACCEPTED + HISTORICAL:
            episode = by_id[identity]
            bundle = root / 'episodes' / identity
            result = copy.deepcopy(plan['preserved_results'][identity])
            if identity in ACCEPTED:
                report = verify_bundle(bundle, episode, read(bundle / 'reference.json')['native_reference_steps'])
                if report['source_trace_sha256'] != plan['reused_recordings'][identity]['source_trace_sha256']:
                    raise ValueError('Reused accepted recording trace changed')
                result.update(reused_verified_recording=True, reason='Original accepted recording/export retained unchanged; no rerun')
            else:
                if collector.live_gate(bundle)[0] != 'no_takeover':
                    raise ValueError('Historical no-takeover recording changed')
                result.update(historical_context=True, reason='Original no-takeover outcome retained; no new model or simulator calls')
            status['results'].append(result)
        status['dataset'] = collector.assemble(root / 'dataset')
        persist(root, status)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        for identity in CLEANUP + ADDITIONAL:
            episode, bundle = by_id[identity], root / 'episodes' / identity
            result = dict(id=identity, phase=episode['phase'], state='rejected')
            try:
                if identity in CLEANUP:
                    if collector.live_gate(bundle)[0] != 'ready_for_tape':
                        raise ValueError('Unchanged cleanup live rescue no longer passes preliminary gates')
                    result.update(reused_live_recording=True, original_live_source=plan['reused_recordings'][identity]['source_bundle'])
                else:
                    if server is None:
                        server = start_server(root, port, status, env)
                    if server.poll() is not None:
                        raise RuntimeError('Inference server stopped before fixed brewing case')
                    result['live_exit_code'] = run_worker(root, episode, 'live', port, status, env)
                    result['state'], result['reason'] = collector.live_gate(bundle)
                    if result['live_exit_code'] != 0:
                        result.update(state='rejected', reason='Official live worker failed; no retry')
                if identity in CLEANUP or result['state'] == 'ready_for_tape':
                    result['tape_exit_code'] = run_worker(root, episode, 'tape', port, status, env)
                    if result['tape_exit_code'] != 0:
                        raise ValueError('Independent official tape failed; inspect unchanged strict state/temperature checks')
                    result.update(export_bundle(bundle, root / 'dataset', episode,
                        read(bundle / 'reference.json')['native_reference_steps']))
                    result.update(state='accepted', reason='Independent functional replay and original full-task gates passed')
            except Exception:
                result.update(state='rejected', reason=traceback.format_exc())
            result['finished_berlin'] = now()
            status['results'].append(result)
            status['dataset'] = collector.assemble(root / 'dataset')
            status.update(current=None, phase='between_cases')
            persist(root, status)
            if identity in CLEANUP and result['state'] != 'accepted':
                remaining = list(CLEANUP + ADDITIONAL)
                status.update(state='completed', phase='cleanup_proof_gate_failed',
                    gated_cases_not_attempted=remaining[remaining.index(identity) + 1:])
                break
        else:
            status.update(state='completed', phase='finished')
    except Exception:
        status.update(state='failed', exception=traceback.format_exc())
        traceback.print_exc()
    finally:
        if server is not None:
            try:
                collector.stop_process_group(server)
            except Exception:
                status.update(state='failed', server_shutdown_exception=traceback.format_exc())
        status['integrity'] = collector.integrity_checks(root, manifest)
        if not all(status['integrity'].values()):
            status['state'] = 'failed'
        status.update(current=None, child_pid=None, finished_berlin=now())
        persist(root, status)
        with (PROJECT / 'progress.md').open('a') as log:
            log.write(f"\n- [{now()}] Coffee collection completion finalized {status['state']}, phase {status['phase']}; "
                f"coverage{status['coverage']}; dataset{status.get('dataset')}; integrity{status['integrity']}. "
                f"Original three accepted recordings/99 targets and two no-takeover outcomes preserved; "
                f"cleanup pacing proofs and two fixed additional TRAIN cases retain all attempts at {root}/status.json. "
                f"Report {plan['report_file']}. Strict temperature and original full-goal/native-budget checks remain required. "
                'No model training, optimizer updates, outcome-selected retries or model-improvement claim.\n')
    return 0 if status['state'] == 'completed' else 1


def prepare(root, old=OLD, report_file=None):
    """Validate and snapshot all nine cases before any new simulator action."""
    from coffee_takeover_extension import extension_plan
    from coffee_replay_timing import PASSIVE_RESPONSE_DELAY_POLICY
    from coffee_functional_replay import NORMALIZATION_CONTRACT
    root, old = Path(root).resolve(), Path(old).resolve()
    if root == old or root.is_relative_to(old) or old.is_relative_to(root):
        raise ValueError('Completion must be a separate preserved attempt')
    episodes = collector.collection_plan(include_brewing_retention=True) + extension_plan()
    if tuple(episode['id'] for episode in episodes) != tuple(f'takeover_{i:02d}' for i in range(1, 10)):
        raise ValueError('Completion requires all original seven plus two fixed additional cases')
    training = read(collector.PARENT / 'pilot/result.json')
    adapter = collector.PARENT / 'pilot/adapter'
    if training.get('state') != 'passed' or sha(adapter / 'adapter_model.safetensors') != training['adapter_sha256']:
        raise ValueError('Saved balanced adapter integrity failed')
    old_plan, old_status, original_results = validate_original(old, episodes, training['adapter_sha256'])
    lock = read(collector.LOCK)
    frozen, frozen_hashes = collector.verify_archive(lock)
    event_logs = {episode['id']: event_log_for_episode(old, old_plan, episode) for episode in episodes[:7]}
    names = tuple(dict.fromkeys(collector.SOURCES + EXTRA_SOURCES))
    if any(not (PROJECT / 'scripts' / name).is_file() for name in names):
        raise ValueError('Missing required completion source')
    root.mkdir(parents=True, exist_ok=False)
    for name in ('checkpoint', '.venv'):
        (root / name).symlink_to(collector.BASE / name, target_is_directory=True)
    preserved = {}
    (root / 'source').mkdir()
    for name in names:
        shutil.copyfile(PROJECT / 'scripts' / name, root / 'source' / name)
        (root / 'source' / name).chmod(0o444)
    shutil.copytree(adapter, root / 'pilot/adapter')
    for directory in (adapter, root / 'pilot/adapter'):
        preserved.update({str(path): sha(path) for path in directory.rglob('*') if path.is_file()})
    for relative in ('manifest.json', 'collection_plan.json', 'status.json', 'experiment_plan.json',
                     'evaluation/inference_events.jsonl', 'reused_first/evaluation/inference_events.jsonl'):
        copy_preserved(old / relative, root / 'prior_collection' / relative, preserved)
    for path in sorted((old / 'source').rglob('*')):
        if path.is_symlink():
            raise ValueError('Original source archive contains symbolic links')
        if path.is_file():
            copy_preserved(path, root / 'prior_collection' / path.relative_to(old), preserved)
    runtime, reused = {}, {}
    for episode in episodes:
        identity = episode['id']
        bundle = root / 'episodes' / identity
        bundle.mkdir(parents=True)
        native_file = Path(episode['native_plan'])
        native = read(native_file)
        reference, count = collector.stripped_reference(native)
        if native['scene'] != episode['scene'] or sha(native_file) != episode['native_plan_sha256']:
            raise ValueError('Native fixed task identity changed')
        if identity not in ADDITIONAL:
            source = old / 'episodes' / identity
            original_reference = read(source / 'reference.json')
            if (original_reference.get('episode') != episode
                    or original_reference.get('native_reference_steps') != count
                    or original_reference.get('functional_normalization_contract') != NORMALIZATION_CONTRACT
                    or original_reference.get('verification_protocol') != PROTOCOL
                    or sha(source / 'native_plan.json') != sha(native_file)
                    or read(source / 'config.json') != lock['config']):
                raise ValueError('Original task reference/config differs from immutable native source')
            for name in ('native_plan.json', 'config.json'):
                copy_preserved(source / name, bundle / name, preserved)
            if identity in CLEANUP:
                copy_preserved(source / 'reference.json', root / 'prior_collection/episodes' / identity / 'reference.json', preserved)
                copy_phase_evidence(source, root / 'prior_collection/episodes' / identity, 'tape', preserved)
                details = copy.deepcopy(original_reference)
                details['response_timing_policy'] = copy.deepcopy(PASSIVE_RESPONSE_DELAY_POLICY)
                write(bundle / 'reference.json', details)
            else:
                copy_preserved(source / 'reference.json', bundle / 'reference.json', preserved)
            copy_phase_evidence(source, bundle, 'live', preserved)
            if identity in ACCEPTED:
                copy_phase_evidence(source, bundle, 'tape', preserved)
                report = preserve_accepted_dataset(old, root, episode, preserved)
                trace_hash = report['source_trace_sha256']
            else:
                gate = collector.live_gate(bundle)[0]
                if gate != ('ready_for_tape' if identity in CLEANUP else 'no_takeover'):
                    raise ValueError('Preserved live recording differs from declared outcome')
                trace_hash = sha(bundle / 'live/audit.json')
            reused[identity] = dict(source_bundle=str(source), live_audit_sha256=sha(source / 'live/audit.json'),
                source_trace_sha256=trace_hash, student_api_log=str(event_logs[identity]),
                student_api_log_sha256=sha(event_logs[identity]), original_result=original_results[identity])
        else:
            shutil.copyfile(native_file, bundle / 'native_plan.json')
            write(bundle / 'config.json', lock['config'])
            write(bundle / 'reference.json', dict(episode=episode, native_reference_steps=count,
                source_snapshot_unchanged=True, native_plan_sha256=sha(native_file),
                initial_pose=reference['initial_pose'], verification_protocol=PROTOCOL,
                functional_normalization_contract=copy.deepcopy(NORMALIZATION_CONTRACT)))
        for phase in (('tape',) if identity in CLEANUP else ('live', 'tape') if identity in ADDITIONAL else ()):
            details = collector.prepare_phase(bundle, phase, frozen, reference)
            runtime[str(bundle / phase / 'benchmark')] = details['initial_benchmark_sha256']
            preserved[details['reference']] = details['reference_sha256']
        for path in (bundle / 'native_plan.json', bundle / 'reference.json', bundle / 'config.json'):
            path.chmod(0o444)
            preserved[str(path)] = sha(path)
        for path in (native_file, Path(episode['source_bundle']) / 'verification.json'):
            preserved[str(path)] = sha(path)
    # Keep old event indices valid. New model events append only after cleanup proofs.
    (root / 'evaluation').mkdir()
    shutil.copyfile(old / 'evaluation/inference_events.jsonl', root / 'evaluation/inference_events.jsonl')
    inference = copy.deepcopy(read(old / 'experiment_plan.json'))
    write(root / 'experiment_plan.json', inference)
    report_file = Path(report_file) if report_file else PROJECT / 'reports/coffee_collection_completion_2026-12-23.md'
    plan = dict(created_berlin=now(), project=str(PROJECT), report_file=str(report_file),
        episodes=episodes, student_adapter_sha256=training['adapter_sha256'], runtime_interface='frozen_v2',
        forced_student_errors=False, verification_protocol=PROTOCOL, source_collection=str(old),
        preserved_results=original_results, reused_recordings=reused,
        cleanup_order=list(CLEANUP), additional_order=list(ADDITIONAL),
        cleanup_response_timing_policy=copy.deepcopy(PASSIVE_RESPONSE_DELAY_POLICY),
        cleanup_failure_stops_remaining_cases=True, server_starts_only_after_both_cleanup_proofs=True,
        phase_coverage_required={phase: 2 for phase in collector.PHASES},
        no_outcome_selected_retries=True, training_started=False, new_optimizer_updates=0)
    write(root / 'collection_plan.json', plan)
    for path in (root / 'collection_plan.json', root / 'experiment_plan.json'):
        path.chmod(0o444)
        preserved[str(path)] = sha(path)
    for path in (collector.LOCK, Path(lock['artifact_root']) / 'manifest.json',
                 collector.PARENT / 'pilot/result.json', collector.PARENT / 'experiment_plan.json',
                 collector.PILOT / 'collection_plan.json'):
        preserved[str(path)] = sha(path)
    manifest = dict(created_berlin=now(), source_sha256={str(path): sha(path) for path in (root / 'source').iterdir()},
        preserved_input_sha256=preserved,
        frozen_source_sha256={str(frozen / name): value for name, value in frozen_hashes.items()},
        runtime_benchmark_sha256=runtime)
    write(root / 'manifest.json', manifest)
    (root / 'manifest.json').chmod(0o444)
    status = dict(state='prepared', phase='awaiting_launch', results=[], training_started=False,
        new_optimizer_updates=0, integrity=collector.integrity_checks(root, manifest))
    persist(root, status)
    return plan


def launch(root, old=OLD):
    prepare(root, old)
    env = dict(os.environ, HOUSEHOLD_AGENT_PROJECT=str(PROJECT), PYTHONDONTWRITEBYTECODE='1')
    with (root / 'supervisor.log').open('w') as stream:
        process = subprocess.Popen([str(root / '.venv/bin/python'), '-B',
            str(root / 'source/complete_coffee_takeover_collection.py'), '--job', str(root), '--run'],
            cwd=PROJECT, env=env, stdout=stream, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, start_new_session=True)
    result = dict(pid=process.pid, started_berlin=now(), job=str(root))
    write(root / 'launch.json', result)
    print(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job', type=Path, required=True)
    parser.add_argument('--source-job', type=Path, default=OLD)
    parser.add_argument('--run', action='store_true')
    args = parser.parse_args()
    if args.run:
        return run(args.job.resolve())
    launch(args.job.resolve(), args.source_job.resolve())
    return 0


if __name__ == '__main__':
    sys.exit(main())
