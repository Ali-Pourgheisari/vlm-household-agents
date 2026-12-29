#!/usr/bin/env python3
"""Two bounded, fresh official Player.start diagnostics; never training data.

No episode loop, teacher action, model request, label export, retry or acceptance
tolerance is implemented here. Simulator setup actions inside Player.__init__
remain the unmodified official initialization procedure.
"""
import argparse
import copy
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import traceback
from zoneinfo import ZoneInfo

PROJECT = Path(__file__).resolve().parents[1]
DEFAULT_BUNDLE = PROJECT / 'results/coffee_learner_takeover_20261223T112732+0100/episodes/takeover_05'
BOOKKEEPING = {'lastAction', 'lastActionSuccess', 'errorMessage', 'errorCode', 'actionReturn',
               'actionFloatReturn', 'actionFloatsReturn', 'actionIntReturn', 'actionStringsReturn',
               'actionVector3sReturn', 'currentTime'}
TRANSFORM_KEYS = ('objectId', 'name', 'position', 'rotation', 'isMoving',
                  'axisAlignedBoundingBox', 'objectOrientedBoundingBox')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, default=str) + '\n')


def inventory(root):
    return {str(p.relative_to(root)): sha(p) for p in sorted(Path(root).rglob('*'))
            if p.is_file() and not p.is_symlink() and '.venv' not in p.parts
            and '__pycache__' not in p.parts}


def differences(left, right, path='$', rows=None):
    """Record exact differing JSON leaves without numeric tolerance."""
    if rows is None:
        rows = []
    if type(left) is not type(right):
        rows.append({'path': path, 'left': left, 'right': right})
    elif isinstance(left, dict):
        for key in sorted(left.keys() | right.keys()):
            if key not in left or key not in right:
                rows.append({'path': path + '.' + key, 'left': left.get(key),
                             'right': right.get(key), 'missing_key': True})
            else:
                differences(left[key], right[key], path + '.' + key, rows)
    elif isinstance(left, list):
        if len(left) != len(right):
            rows.append({'path': path + '.length', 'left': len(left), 'right': len(right)})
        for index, (a, b) in enumerate(zip(left, right)):
            differences(a, b, f'{path}[{index}]', rows)
    elif left != right:
        rows.append({'path': path, 'left': left, 'right': right})
    return rows


def physical(metadata):
    result = {key: copy.deepcopy(value) for key, value in metadata.items()
              if key not in BOOKKEEPING}
    result['objects'] = sorted(result.get('objects', []),
                               key=lambda obj: obj.get('objectId', obj.get('name', '')))
    result['inventoryObjects'] = sorted(result.get('inventoryObjects', []),
                                        key=lambda obj: obj.get('objectId', ''))
    return result


def image_comparison(first, second):
    from PIL import Image, ImageChops
    with Image.open(first) as image:
        left = image.convert('RGB')
    with Image.open(second) as image:
        right = image.convert('RGB')
    result = {'left_png_sha256': sha(first), 'right_png_sha256': sha(second),
              'png_bytes_equal': first.read_bytes() == second.read_bytes(),
              'left_dimensions': list(left.size), 'right_dimensions': list(right.size)}
    if left.size != right.size:
        result['decoded_rgb_equal'] = False
        return result
    a, b = left.tobytes(), right.tobytes()
    histogram = ImageChops.difference(left, right).histogram()
    result.update(decoded_rgb_equal=a == b,
                  differing_channel_values=sum(x != y for x, y in zip(a, b)),
                  total_channel_values=len(a),
                  differing_pixels=sum(a[index:index + 3] != b[index:index + 3]
                                       for index in range(0, len(a), 3)),
                  total_pixels=left.width * left.height,
                  maximum_channel_difference=max((index % 256 for index, count
                                                  in enumerate(histogram) if count), default=0),
                  absolute_channel_difference_sum=sum((index % 256) * count
                                                       for index, count in enumerate(histogram)))
    return result


def worker(root, number):
    from AsgardBench.plan import Plan, PlanType
    from AsgardBench.player import Player
    from AsgardBench.Utils.config_utils import EvaluationConfig
    from verify_coffee_teacher import state

    target = root / f'probe{number}'
    reference = next((target / 'dataset/learner_takeover').glob('*/plan.json'))
    player = None
    try:
        plan = Plan.from_dict(read(reference))
        config, _ = EvaluationConfig.load_from_file(str(root / 'inputs/config.json'))
        initial_pose = copy.deepcopy(plan.initial_pose)
        if initial_pose:
            initial_pose['standing'] = initial_pose.get('isStanding', True)
        player = Player(plan, PlanType.REPLAY, config,
                        save_directory=str(target / 'Test/Plans'), initial_pose=initial_pose)
        image = player.start()
        image.save(target / 'current.png')
        # Deep copy immediately: metadata remains the exact event of this image.
        metadata = copy.deepcopy(player.scenario.controller.last_event.metadata)
        write(target / 'metadata.json', metadata)
        write(target / 'official_state.json', state(player.scenario))
        write(target / 'result.json', {'state': 'completed', 'player_steps': player.step_number,
              'setup_only': True, 'model_requests': 0, 'training_updates': 0,
              'initial_pose_used': initial_pose, 'metadata_object_count': len(metadata.get('objects', [])),
              'png_sha256': sha(target / 'current.png')})
    except BaseException:
        write(target / 'result.json', {'state': 'failed', 'exception': traceback.format_exc()})
        raise
    finally:
        if player is not None:
            player.scenario.controller.stop()


def stop_group(process):
    if process.poll() is not None:
        return
    os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=10)


def run(root, bundle, timeout):
    from verify_coffee_teacher import snapshot

    root.mkdir(parents=True, exist_ok=False)
    lock_path = PROJECT / 'baselines/parser_feedback_v2/lock.json'
    lock = read(lock_path)
    archive = Path(lock['artifact_root'])
    if sha(archive / 'manifest.json') != lock['manifest_sha256']:
        raise ValueError('Frozen archive manifest differs from lock')
    frozen = archive / 'payload/benchmark'
    frozen_before = inventory(frozen)
    manifest = read(archive / 'manifest.json')['payload']
    for name, value in frozen_before.items():
        entry = manifest.get('benchmark/' + name, manifest.get('payload/benchmark/' + name))
        if not entry or value != entry['sha256']:
            raise ValueError('Frozen source differs from manifest: ' + name)
    reference = next((bundle / 'live/dataset/learner_takeover').glob('*/plan.json'))
    config = bundle / 'config.json'
    inputs = {'reference.json': reference, 'config.json': config,
              'old_live_audit.json': bundle / 'live/audit.json',
              'old_tape_audit.json': bundle / 'tape/audit.json'}
    for name, original in inputs.items():
        (root / 'inputs').mkdir(exist_ok=True)
        shutil.copy2(original, root / 'inputs' / name)
    (root / 'source').mkdir()
    for name in ('probe_coffee_replay_start.py', 'verify_coffee_teacher.py'):
        shutil.copy2(Path(__file__).with_name(name), root / 'source' / name)
    original_hashes = {str(path): sha(path) for path in inputs.values()}
    source_hashes = inventory(root / 'source')
    before = {'purpose': 'setup/renderer diagnostic only; not benchmark or training data',
              'fresh_initializations': 2, 'retries': 0, 'actions_after_player_start': 0,
              'timeout_seconds_per_probe': timeout,
              'source_sha256': source_hashes, 'preserved_inputs_sha256': original_hashes,
              'frozen_source_sha256': frozen_before, 'excluded_bookkeeping_keys': sorted(BOOKKEEPING)}
    write(root / 'manifest.json', before)
    results = []
    for number in (1, 2):
        target = root / f'probe{number}'
        target.mkdir()
        snapshot(frozen, target / 'benchmark')
        write(target / 'dataset/learner_takeover' / read(reference)['name'] / 'plan.json', read(reference))
        (target / 'Test').mkdir()
        initial_inventory = inventory(target / 'benchmark')
        if initial_inventory != frozen_before:
            raise ValueError('Fresh copied source/cache differs before probe')
        write(target / 'initial_benchmark_sha256.json', initial_inventory)
        env = os.environ.copy()
        env.update(ASGARDBENCH_DATA_DIR=str(target / 'dataset'),
                   ASGARDBENCH_TEST_DIR=str(target / 'Test'),
                   PYTHONPATH=str(target / 'benchmark'), ASGARDBENCH_QUIET='1')
        command = ['xvfb-run', '-a', 'uv', 'run', '--project', str(target / 'benchmark'),
                   '--no-sync', 'python', '-B', str(root / 'source/probe_coffee_replay_start.py'),
                   '--worker', str(number), '--output', str(root)]
        write(target / 'command.json', command)
        with (target / 'stdout.log').open('w') as stdout, (target / 'stderr.log').open('w') as stderr:
            process = subprocess.Popen(command, cwd=target / 'benchmark', env=env,
                                       stdout=stdout, stderr=stderr, start_new_session=True)
            try:
                code = process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                stop_group(process)
                code = None
                write(target / 'result.json', {'state': 'timeout', 'timeout_seconds': timeout})
            except BaseException:
                stop_group(process)
                raise
        result = read(target / 'result.json') if (target / 'result.json').exists() else {'state': 'failed_before_result'}
        result['process_exit_code'] = code
        results.append(result)
        write(root / 'status.json', {'state': 'running' if number == 1 else 'probe_runs_finished',
                                     'results': results, 'training_started': False})
    summary = {'results': results, 'purpose': before['purpose'], 'acceptance_tolerance': None,
               'training_started': False, 'training_examples_exported': 0}
    if all(row.get('state') == 'completed' and row.get('process_exit_code') == 0 for row in results):
        a, b = (read(root / f'probe{number}/metadata.json') for number in (1, 2))
        exact = differences(physical(a), physical(b))
        write(root / 'physical_metadata_differences.json', exact)
        transforms_a = [{key: obj.get(key) for key in TRANSFORM_KEYS} for obj in physical(a)['objects']]
        transforms_b = [{key: obj.get(key) for key in TRANSFORM_KEYS} for obj in physical(b)['objects']]
        transforms = differences(transforms_a, transforms_b)
        write(root / 'object_transform_differences.json', transforms)
        summary.update(physical_metadata_equal=not exact, physical_metadata_difference_count=len(exact),
                       object_transforms_equal=not transforms, object_transform_difference_count=len(transforms),
                       agent_equal=a.get('agent') == b.get('agent'),
                       inventory_equal=a.get('inventoryObjects') == b.get('inventoryObjects'))
        images = {'probe1': root / 'probe1/current.png', 'probe2': root / 'probe2/current.png',
                  'old_live': bundle / 'live/inputs/decision_0001/current.png',
                  'old_tape': bundle / 'tape/inputs/decision_0001/current.png'}
        summary['images'] = {}
        names = list(images)
        for index, left in enumerate(names):
            for right in names[index + 1:]:
                summary['images'][left + '_vs_' + right] = image_comparison(images[left], images[right])
        old_states = {phase: read(root / f'inputs/old_{phase}_audit.json')['initial_state']
                      for phase in ('live', 'tape')}
        summary['reduced_original_state_comparisons'] = {}
        for number in (1, 2):
            new_state = read(root / f'probe{number}/official_state.json')
            for phase, old_state in old_states.items():
                rows = differences(new_state, old_state)
                key = f'probe{number}_vs_old_{phase}'
                write(root / (key + '_state_differences.json'), rows)
                # Direct Plan.from_dict deliberately preserves saved goal outcomes;
                # the regular model runner resets them before starting an episode.
                # They are not engine physical state and no acceptance is inferred.
                physical_rows = differences({k: v for k, v in new_state.items() if k != 'goals'},
                                            {k: v for k, v in old_state.items() if k != 'goals'})
                summary['reduced_original_state_comparisons'][key] = {'equal': not rows,
                                                                     'differing_leaves': len(rows),
                                                                     'physical_fields_equal': not physical_rows,
                                                                     'physical_differing_leaves': len(physical_rows)}
    summary['integrity'] = {'preserved_inputs': all(sha(path) == digest for path, digest in original_hashes.items()),
                            'immutable_source': inventory(root / 'source') == source_hashes,
                            'frozen_source': inventory(frozen) == frozen_before}
    summary['state'] = 'completed' if all(row.get('state') == 'completed' for row in results) else 'failed'
    write(root / 'summary.json', summary)
    write(root / 'status.json', summary)
    print(json.dumps({'artifact': str(root), 'summary': summary}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, default=DEFAULT_BUNDLE)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--worker', type=int, choices=(1, 2))
    parser.add_argument('--timeout-seconds', type=int, default=300)
    args = parser.parse_args()
    if args.worker:
        if args.output is None:
            parser.error('--worker requires --output')
        return worker(args.output.resolve(), args.worker)
    output = args.output or PROJECT / ('results/coffee_replay_start_probe_' +
                  datetime.now(ZoneInfo('Europe/Berlin')).strftime('%Y%m%dT%H%M%S%z'))
    if not 30 <= args.timeout_seconds <= 600:
        parser.error('Probe timeout must be between 30 and 600 seconds')
    run(output.resolve(), args.bundle.resolve(), args.timeout_seconds)


if __name__ == '__main__':
    main()
