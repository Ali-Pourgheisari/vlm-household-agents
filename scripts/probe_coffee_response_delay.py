#!/usr/bin/env python3
"""One official FIND after a fixed passive response wait; diagnostic only."""
import argparse
import copy
from datetime import datetime
import os
from pathlib import Path
import shutil
import subprocess
import sys
import traceback

from coffee_training_common import PROJECT, now, read, write, sha
from collect_coffee_takeovers import (LOCK, SOURCES, file_inventory, verify_archive,
                                    prepare_phase, stripped_reference, stop_process_group,
                                    MUTABLE_RUNTIME_FILES)
from coffee_replay_timing import PASSIVE_RESPONSE_DELAY_POLICY, apply_response_timing_policy

OLD = PROJECT / 'results/coffee_learner_takeover_v3_continuation_20261223T172020+0100'


class DiagnosticStop(RuntimeError):
    pass


def temperatures(snapshot):
    return {obj['objectId']: obj.get('temperature')
            for obj in snapshot['metadata']['objects'] if obj['objectType'] == 'Mug'}


def worker(root):
    from AsgardBench.player import Player
    from AsgardBench.Model.openai_actor import OpenAIActor
    from AsgardBench.Model.model_tester import run_tests, EvaluationConfig
    from coffee_replay_state import physical_snapshot
    from coffee_functional_replay import compare_functional_snapshots
    from coffee_takeover_runtime import capture_input, check_tape_input
    target, original = root / 'probe', read(root / 'inputs/live_audit.json')
    audit = dict(state='running', diagnostic_only=True, decisions=[], model_requests=0,
                 training_examples_exported=0, policy=copy.deepcopy(PASSIVE_RESPONSE_DELAY_POLICY))
    active = []
    original_init = Player.__init__

    def observe_init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        active.append(self)
        audit['initial_physical'] = physical_snapshot(self.scenario)
        write(target / 'audit.json', audit)

    def response(self, current, previous, prompt):
        player = active[0]
        index = len(audit['decisions']) + 1
        row = capture_input(target, index, current, previous, prompt)
        row['physical'] = physical_snapshot(player.scenario)
        audit['decisions'].append(row)
        if index == 1:
            row['input_check'] = check_tape_input(original['decisions'][0], row, 'functional_tape_v3')
            row['passive_replay_wait'] = apply_response_timing_policy(
                PASSIVE_RESPONSE_DELAY_POLICY, 'tape', 1)
            row['response'] = original['decisions'][0]['response']
            write(target / 'audit.json', audit)
            return row['response']
        if index != 2 or len(player.plan.steps) != 1:
            raise RuntimeError('Diagnostic exceeded its single official action')
        source = original['decisions'][1]
        audit['comparison'] = compare_functional_snapshots(source['physical'], row['physical'])
        audit['prompt_equal'] = source['prompt_sha256'] == row['prompt_sha256']
        audit['temperatures'] = dict(original=temperatures(source['physical']),
                                     delayed=temperatures(row['physical']))
        audit['after_first_physical'] = row['physical']
        audit['delayed_boundary_verified'] = bool(audit['comparison']['functional_equal']
                                                  and audit['prompt_equal'])
        audit['explicit_diagnostic_stop'] = True
        write(target / 'audit.json', audit)
        raise DiagnosticStop('Diagnostic complete after one FIND; no further action or task score')

    Player.__init__, OpenAIActor.get_response = observe_init, response
    try:
        config, _ = EvaluationConfig.load_from_file(str(root / 'inputs/config.json'))
        run_tests(test_name='learner_takeover', model='hf_nf4_coffee_adapter',
                  rep_number=1, config=config)
        if not audit.get('explicit_diagnostic_stop'):
            raise RuntimeError('Official runner ended before diagnostic boundary')
        audit.update(state='completed', counted_actions=len(active[0].plan.steps),
                     task_success_claimed=False)
    except Exception:
        audit.update(state='failed', exception=traceback.format_exc())
    finally:
        for player in active:
            player.scenario.controller.stop()
        write(target / 'audit.json', audit)
    return 0 if audit['state'] == 'completed' else 1


def run(root):
    root.mkdir(parents=True, exist_ok=False)
    bundle = OLD / 'episodes/takeover_05'
    frozen, frozen_hashes = verify_archive(read(LOCK))
    (root / 'source').mkdir()
    for name in (*SOURCES, Path(__file__).name):
        shutil.copy2(PROJECT / 'scripts' / name, root / 'source' / name)
    inputs = {'live_audit.json': bundle / 'live/audit.json', 'native_plan.json': bundle / 'native_plan.json',
              'config.json': bundle / 'config.json', 'reference.json': bundle / 'reference.json',
              'old_manifest.json': OLD / 'manifest.json'}
    for name, path in inputs.items():
        (root / 'inputs').mkdir(exist_ok=True)
        shutil.copy2(path, root / 'inputs' / name)
    reference, native = stripped_reference(read(bundle / 'native_plan.json'))
    setup = prepare_phase(root, 'probe', frozen, reference)
    manifest = dict(started_berlin=now(), purpose='single-action timing diagnostic; not data or task score',
                    timeout_seconds=180, policy=PASSIVE_RESPONSE_DELAY_POLICY,
                    source_sha256=file_inventory(root / 'source'), frozen_source_sha256=frozen_hashes,
                    preserved_input_sha256={str(path): sha(path) for path in inputs.values()},
                    copied_input_sha256=file_inventory(root / 'inputs'), setup=setup,
                    native_reference_steps=native, original_job=str(OLD), retries=0)
    write(root / 'manifest.json', manifest)
    write(root / 'status.json', dict(state='running', started_berlin=now(), child_pid=None))
    target = root / 'probe'
    env = os.environ.copy()
    env.update(ASGARDBENCH_DATA_DIR=str(target / 'dataset'), ASGARDBENCH_TEST_DIR=str(target / 'Test'),
               PYTHONPATH=str(target / 'benchmark'), ASGARDBENCH_QUIET='1', OPENAI_API_KEY='local-unused',
               OPENAI_BASE_URL='http://127.0.0.1:1/v1')
    command = ['xvfb-run', '-a', 'uv', 'run', '--project', str(target / 'benchmark'), '--no-sync',
               'python', '-B', str(root / 'source' / Path(__file__).name), '--worker', '--job', str(root)]
    with (target / 'console.log').open('w') as stream:
        process = subprocess.Popen(command, cwd=target / 'benchmark', env=env,
                                   stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
        write(root / 'status.json', dict(state='running', child_pid=process.pid, started_berlin=now()))
        try:
            code = process.wait(timeout=180)
        except subprocess.TimeoutExpired:
            stop_process_group(process)
            code = None
    result = read(target / 'audit.json') if (target / 'audit.json').exists() else {'state': 'failed'}
    actual = file_inventory(target / 'benchmark')
    clean = lambda data: {k: v for k, v in data.items() if k not in MUTABLE_RUNTIME_FILES}
    result.update(process_exit_code=code, finished_berlin=now(), artifact=str(root), integrity={
        'preserved_inputs': all(sha(path) == digest for path, digest in manifest['preserved_input_sha256'].items()),
        'source': file_inventory(root / 'source') == manifest['source_sha256'],
        'frozen_source': file_inventory(frozen) == frozen_hashes,
        'runtime_source': clean(actual) == clean(setup['initial_benchmark_sha256'])})
    if code != 0 or not all(result['integrity'].values()):
        result['state'] = 'failed'
    write(root / 'status.json', result)
    print(str(root), result['state'], result.get('delayed_boundary_verified'), flush=True)
    return 0 if result['state'] == 'completed' else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker', action='store_true')
    parser.add_argument('--job', type=Path)
    args = parser.parse_args()
    root = args.job or PROJECT / ('results/coffee_response_delay_probe_' +
                                 datetime.fromisoformat(now()).strftime('%Y%m%dT%H%M%S%z'))
    raise SystemExit(worker(root.resolve()) if args.worker else run(root.resolve()))
