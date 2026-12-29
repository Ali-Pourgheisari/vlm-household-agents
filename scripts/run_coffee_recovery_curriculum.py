#!/usr/bin/env python3
"""One fixed controlled-recovery collection, gated training and official evaluation."""
import argparse
import copy
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import traceback

from coffee_training_common import PROJECT, now, read, write, sha
from coffee_recovery_curriculum import KINDS, declaration, ready, validate_declaration

TEMPLATE = PROJECT / 'results/coffee_placement_resume_20261224T165715+0100/training'
NATURAL = PROJECT / 'results/coffee_brewing_extension_20261224T105403+0100'
REPORT = PROJECT / 'reports/coffee_recovery_curriculum_2026-12-26.md'
WEIGHT = '9af20b5e1550d75964f6174f7e47fc1b70eddc0aa6b6333ff429dc9c88ef8813'


def persist(root, status):
    status['updated_berlin'] = now(); write(root / 'status.json', status)
    lines = ['# Coffee recovery curriculum — 2026-12-26', '',
             f"Status: **{status['state']}**; phase **{status['phase']}**; updated {now()}.", '',
             'Six declared controlled demonstrations: two original dirty-mug TRAIN starts '
             '(FloorPlan7/12), each with an occupied-hand, visibility and missing-candidate '
             'mistake. These are variants of two starts. The unchanged official non-replay '
             'runner counts all setup, rejected and teacher actions against the original '
             'native budget. No model calls are needed for collection. Prefix mistakes are '
             'context only and never supervised targets.', '',
             'Each successful teacher continuation must consume actual coffee and satisfy '
             'all original goals, followed by a fresh independent response tape under the '
             'existing functional_tape_v3 contract. Original recorded prompts/images are '
             'hash checked; cross-run images can differ. The existing contract permits '
             'only receptacle-ID ordering and <=1e-6 metre derived bounding-box differences; '
             'other physical metadata, actions, errors and full prompts remain exact.', '',
             'Training gate: all six controlled variants pass plus independently reverified '
             'existing natural recovery coverage (at least two per phase). Fixed mix: '
             '450 original +90 natural (30/phase) +60 controlled (20/failure type, '
             '10 per kitchen), 600 total. First correction, teacher drink and final '
             'teacher action retained; no duplicate sampling or replacement. Original '
             'validation96/development90 unchanged. No held-out kitchen enters training.', '',
             'One retained-adapter continuation: pinned Qwen3-VL-8B/NF4/BF16, frozen '
             'vision/LoRA8, original8192 context/image settings, learning rate1e-5, '
             'seed20261223, microbatch1/accumulation4, one pass/150 updates. Strict loader '
             'then eight-update smoke covering original, all natural phases, all controlled '
             'types and longest sample; full training restarts from retained parent. '
             'Exact save/reload and finite validation required. Same nine fixed official '
             'retention/development tasks and start/selection gates as previous training; '
             'no automatic global default change, outcome retries or tuning search.', '',
             '| Case | Result | Targets |', '| --- | --- | --- |']
    for row in status.get('results', []):
        lines.append(f"| {row['id']} | {row['state']} | {row.get('examples', '—')} |")
        if row.get('reason'): lines.extend(['', row['reason'], ''])
    for key in ('dataset', 'outcome', 'integrity', 'exception', 'blocker'):
        if key in status: lines.extend(['', f'{key}: `{status[key]}`'])
    lines.extend(['', f'Artifacts: `{root}`; original attempts and all failures preserved.', ''])
    text = '\n'.join(lines); (root / 'report.md').write_text(text); REPORT.write_text(text)


def integrity(root):
    m = read(root / 'manifest.json')
    from collect_coffee_takeovers import file_inventory, MUTABLE_RUNTIME_FILES
    result = {k: all(Path(p).is_file() and sha(p) == h for p, h in m[k].items())
              for k in ('source_sha256', 'preserved_input_sha256', 'frozen_source_sha256')}
    result['runtime_code_and_pristine_inputs'] = all(
        {k: v for k, v in file_inventory(Path(p)).items() if k not in MUTABLE_RUNTIME_FILES}
        == {k: v for k, v in before.items() if k not in MUTABLE_RUNTIME_FILES}
        for p, before in m['runtime_benchmark_sha256'].items())
    training = root / 'training/pipeline_manifest.json'
    if training.exists():
        frozen = read(training)
        result['training_inputs_unchanged'] = all(
            sha(p) == h for group in frozen.values() for p, h in group.items())
    return result


def assemble_training(root, status):
    from coffee_takeover_dataset import prepare_dataset, select_positions
    from coffee_balanced_dataset import Inputs, _copy_images
    from coffee_takeover_export import verify_bundle, export_bundle
    plan = read(root / 'collection_plan.json')
    if not ready(status['results'], plan['episodes']):
        raise ValueError('All six controlled recoveries must pass before training')
    t = root / 'training'; destination = t / 'dataset'
    # This repeats original natural recording verification and its phase gate,
    # rather than accepting the earlier rejected model's dataset on trust.
    natural = prepare_dataset(t / 'natural_dataset', NATURAL)
    shutil.copytree(t / 'natural_dataset', destination)
    samples = read(destination / 'train.json'); origins = read(destination / 'train_provenance.json')
    if len(samples) != len(origins) or len(samples) != 540:
        raise ValueError('Original/natural mixture differs from fixed 540 examples')
    inputs = Inputs(); selection = []
    for kind in KINDS:
        for episode in plan['episodes']:
            if episode['controlled_recovery']['kind'] != kind: continue
            bundle = root / 'episodes' / episode['id']; reference = read(bundle / 'reference.json')
            report = verify_bundle(bundle, episode, reference['native_reference_steps'])
            if not report['controlled_recovery_verified'] or report['real_learner_state_verified']:
                raise ValueError('Controlled recording mislabeled as natural student recovery')
            export_bundle(bundle, root / 'dataset', episode, reference['native_reference_steps'])
            for name, digest in report['input_sha256'].items(): inputs.capture(bundle / name, digest)
            exported = read(root / 'dataset/episodes' / (episode['id'] + '.json'))
            teachers = report['teacher_decisions']; coffee = report['actual_coffee_decisions']['live']
            positions = select_positions(len(teachers), 10,
                [i for i, decision in enumerate(teachers) if decision in coffee])
            for i in positions:
                sample, origin = exported['samples'][i], exported['provenance'][i]
                if origin['real_learner_state'] or not origin['controlled_failure_context']:
                    raise ValueError('Controlled target lost provenance')
                _copy_images(sample, origin, root / 'dataset', destination, inputs)
                samples.append(sample)
                origins.append(dict(origin, training_source='controlled_teacher_recovery', failure_kind=kind))
                selection.append(dict(episode=episode['id'], kind=kind, decision=teachers[i]))
    if len(samples) != len(origins) or len(samples) != 600:
        raise ValueError('Fixed 600-example mixture not available')
    # Verify exact prompt/label/image bindings for every selected controlled row.
    for sample, origin in zip(samples[540:], origins[540:]):
        bundle = Path(origin['source_bundle']); audit = read(bundle / 'live/audit.json')
        decision = audit['decisions'][origin['decision'] - 1]
        text = inputs.capture(bundle / origin['prompt'], origin['prompt_sha256']).read_text()
        if sample['conversations'] != [{'from': 'human', 'value': '<image>\n' * len(sample['image']) + text},
                                      {'from': 'gpt', 'value': decision['response']}]:
            raise ValueError('Selected correction differs from executed teacher input/label')
    inputs.verify()
    write(destination / 'train.json', samples); write(destination / 'train_provenance.json', origins)
    summary = dict(counts=dict(train=600, validation=96, development_test=90), original_train=450,
                   natural_recovery_train=90, controlled_recovery_train=60, selection=selection)
    write(destination / 'summary.json', summary)
    for split in ('validation', 'development_test'):
        for suffix in ('', '_provenance'):
            name = split + suffix + '.json'
            if sha(destination / name) != sha(t / 'natural_dataset' / name):
                raise ValueError('Validation/development split changed')
    preserved = dict(natural['preserved_inputs']); preserved.update(inputs.hashes)
    write(t / 'pipeline_manifest.json', dict(
        dataset_sha256={str(p): sha(p) for p in destination.rglob('*') if p.is_file()},
        preserved_input_sha256=preserved,
        plan_sha256={str(t / 'experiment_plan.json'): sha(t / 'experiment_plan.json')}))
    status['dataset'] = summary; persist(root, status)
    return summary


def train_stages(root, status, env):
    from run_coffee_takeover_training import outcome
    from run_coffee_takeover_training import run_command
    import run_coffee_takeover_training as pipeline
    pipeline.persist = lambda unused, value: persist(root, value)
    t = root / 'training'; plan = read(t / 'experiment_plan.json')
    summary = assemble_training(root, status)
    if not all(integrity(root).values()): raise ValueError('Training preflight integrity failed')
    source = root / 'source'; python = str(root / '.venv/bin/python')
    status['stages'] = {}
    run_command(t, status, 'loader', [python, '-B', str(source / 'validate_coffee_training_loader.py'),
        '--run-dir', str(t / 'loader'), '--dataset-dir', str(t / 'dataset'),
        '--report-file', str(t / 'loader_report.md')], env, 3600)
    loaded = read(t / 'loader/result.json')
    if (loaded['state'] != 'passed' or not loaded['datasets_unchanged'] or not loaded['upstream_unchanged']
            or {k: v['validated'] for k, v in loaded['splits'].items()} != summary['counts']):
        raise ValueError('Official loader/context/label gate failed')
    for phase, expected in [('smoke', (8, 8)), ('pilot', (600, 150))]:
        if subprocess.check_output(['nvidia-smi', '--query-compute-apps=pid', '--format=csv,noheader']).strip():
            raise RuntimeError('GPU busy; refuse overlapping training')
        run_command(t, status, phase, [python, '-B', str(source / 'train_coffee_qlora.py'),
            '--job', str(t), '--phase', phase], env, 3600 if phase == 'smoke' else 28800)
        result = read(t / phase / 'result.json')
        status['new_optimizer_updates'] = sum(read(t / p / 'result.json').get('optimizer_steps', 0)
            for p in ('smoke', 'pilot') if (t / p / 'result.json').exists())
        if (result['state'] != 'passed' or (result['microsteps'], result['optimizer_steps']) != expected
                or result.get('starting_adapter_sha256') != WEIGHT):
            raise ValueError('Training/reload/parent gate failed')
    run_command(t, status, 'evaluation', [python, '-B', str(source / 'evaluate_coffee_qlora.py'),
        '--job', str(t)], env, 86400)
    value = outcome(read(t / 'evaluation/comparison.json'), plan['evaluation']['tasks'])
    write(root / 'outcome.json', value); status['outcome'] = value
    write(t / 'selected_adapter.json', dict(arm=value['selected_arm'],
        path=plan['evaluation']['adapter_paths'][value['selected_arm']], automatic_global_default_change=False))


def run(root):
    import collect_coffee_takeovers as collector
    from coffee_takeover_export import export_bundle
    lock = (PROJECT / 'results/coffee_recovery_curriculum.lock').open('a')
    try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError: raise RuntimeError('Another recovery curriculum supervisor owns the lock')
    collector.persist = lambda unused, value: persist(root, value)
    plan = read(root / 'collection_plan.json')
    status = dict(state='running', phase='collection', pid=os.getpid(), started_berlin=now(),
                  results=[], training_started=False, new_optimizer_updates=0, child_pid=None)
    env = dict(os.environ, HOUSEHOLD_AGENT_PROJECT=str(PROJECT), PYTHONDONTWRITEBYTECODE='1',
               HF_HUB_OFFLINE='1', HF_HUB_DISABLE_IMPLICIT_TOKEN='1', TOKENIZERS_PARALLELISM='false',
               PYTORCH_ALLOC_CONF='expandable_segments:True')
    try:
        if not all(integrity(root).values()): raise ValueError('Frozen collection preflight failed')
        persist(root, status)
        for episode in plan['episodes']:
            bundle = root / 'episodes' / episode['id']
            row = dict(id=episode['id'], state='rejected'); status['results'].append(row)
            code = collector.run_worker(root, episode, 'live', 1, status, env)
            gate, reason = collector.live_gate(bundle)
            row.update(live_exit_code=code, reason=reason)
            if code or gate != 'ready_for_tape':
                raise ValueError('Controlled teacher recording failed; no replacement/retry')
            code = collector.run_worker(root, episode, 'tape', 1, status, env)
            row['tape_exit_code'] = code
            if code: raise ValueError('Independent controlled response tape failed')
            ref = read(bundle / 'reference.json')
            row.update(export_bundle(bundle, root / 'dataset', episode, ref['native_reference_steps']))
            row.update(state='accepted', reason='Declared failure and independently replayed full recovery verified')
            persist(root, status)
        if not ready(status['results'], plan['episodes']): raise ValueError('Controlled coverage gate failed')
        status.update(phase='preparing_training', current=None); persist(root, status)
        train_stages(root, status, env)
        status.update(state='completed', phase='finished')
    except Exception:
        status.update(state='failed', exception=traceback.format_exc())
        traceback.print_exc()
    finally:
        status['new_optimizer_updates'] = sum(read(root / 'training' / p / 'result.json').get('optimizer_steps', 0)
            for p in ('smoke', 'pilot') if (root / 'training' / p / 'result.json').exists())
        status['integrity'] = integrity(root)
        if not all(status['integrity'].values()): status['state'] = 'failed'
        status.update(current=None, child_pid=None, finished_berlin=now()); persist(root, status)
        with (PROJECT / 'progress.md').open('a') as f:
            f.write(f"\n- [{now()}] Controlled recovery pipeline finalized {status['state']}; phase {status['phase']}; "
                    f"accepted {sum(r['state']=='accepted' for r in status['results'])}/6; "
                    f"training_started={status['training_started']}; outcome={status.get('outcome')}; "
                    f"integrity={status['integrity']}. Evidence {root}; report {REPORT}. "
                    'Controlled variants are not natural learner failures; failures preserved, no automatic retry/default change.\n')
    return 0 if status['state'] == 'completed' else 1


def launch(root):
    from collect_coffee_takeovers import (PILOT, PARENT, BASE, LOCK, SOURCES, verify_archive,
        stripped_reference, prepare_phase)
    from coffee_functional_replay import NORMALIZATION_CONTRACT
    config = PROJECT / 'results/background_followup/config.json'
    if config.exists():
        for job in read(config).get('jobs', []):
            path = Path(job) / 'status.json'
            if path.exists() and read(path).get('state') in ('running', 'starting', 'prepared'):
                raise RuntimeError('Another tracked job is active; refuse overlapping workers: ' + job)
    if subprocess.check_output(['nvidia-smi', '--query-compute-apps=pid', '--format=csv,noheader']).strip():
        raise RuntimeError('GPU busy; do not overlap an existing job')
    if sha(PARENT / 'pilot/adapter/adapter_model.safetensors') != WEIGHT:
        raise ValueError('Retained parent adapter changed')
    preflight = read(Path('/tmp/coffee_curriculum_natural_preflight.json'))
    if preflight['source_collection'] != str(NATURAL): raise ValueError('Wrong natural collection preflight')
    if any(len(preflight['pools'][p]) < 2 for p in ('preparation', 'brewing', 'cleanup')):
        raise ValueError('Existing natural phase coverage failed')
    for p, h in preflight['preserved_input_sha256'].items():
        if sha(p) != h: raise ValueError('Natural preflight changed: ' + p)
    frozen, frozen_hashes = verify_archive(read(LOCK)); cache = read(frozen / 'AsgardBench/Data/item_cache.json')
    root.mkdir(parents=True, exist_ok=False); source = root / 'source'; source.mkdir()
    names = set(SOURCES) | {p.name for p in (TEMPLATE / 'source').glob('*.py')}
    names.update(('coffee_recovery_curriculum.py', 'run_coffee_recovery_curriculum.py'))
    override = {'coffee_takeover_export.py', 'coffee_takeover_runtime.py',
                'coffee_recovery_curriculum.py', 'run_coffee_recovery_curriculum.py'}
    for name in sorted(names):
        origin = PROJECT / 'scripts' / name if name in override or not (TEMPLATE / 'source' / name).exists() else TEMPLATE / 'source' / name
        shutil.copyfile(origin, source / name); (source / name).chmod(0o444)
    for name in ('checkpoint', '.venv'): (root / name).symlink_to(BASE / name, target_is_directory=True)
    episodes = []; preserved = dict(preflight['preserved_input_sha256']); runtime = {}
    for identity, scene, seed, missing in [('coffee_01', 'FloorPlan7', 2026121801, 'SoapBottle'),
                                           ('coffee_04', 'FloorPlan12', 2026121804, 'Pot')]:
        old = PILOT / 'episodes' / identity; verification = read(old / 'verification.json')
        if not (verification['summary']['ready_for_recording'] and verification['source_unchanged']
                and verification['external_unchanged'] and verification['scene'] == scene
                and verification['parent_random_seed'] == seed and verification['condition'] == 'Mug(d)'):
            raise ValueError('Original native TRAIN reference failed verification')
        native_path = next((old / 'generate/dataset').glob('*/plan.json')); native = read(native_path)
        observed = read(old / 'replay/audit.json')['initial_states'][0]
        if missing not in cache['types'][scene] or any(o['objectType'] == missing for o in observed['objects']):
            raise ValueError('Predeclared missing target is not offered-and-absent')
        for kind in KINDS:
            episode = dict(id=f'curriculum_{len(episodes)+1:02d}', source_episode_id=identity,
                scene=scene, seed=seed, condition='Mug(d)', split='train', phase='preparation',
                source_bundle=str(old), controlled_recovery=declaration(kind, missing))
            validate_declaration(episode['controlled_recovery'], episode); episodes.append(episode)
            bundle = root / 'episodes' / episode['id']; bundle.mkdir(parents=True)
            reference, count = stripped_reference(native)
            write(bundle / 'native_plan.json', native)
            write(bundle / 'reference.json', dict(episode=episode, native_reference_steps=count,
                source_snapshot_unchanged=True, native_plan_sha256=sha(native_path),
                initial_pose=reference['initial_pose'], verification_protocol='functional_tape_v3',
                functional_normalization_contract=copy.deepcopy(NORMALIZATION_CONTRACT),
                controlled_recovery=episode['controlled_recovery']))
            write(bundle / 'config.json', read(LOCK)['config'])
            for phase in ('live', 'tape'):
                info = prepare_phase(bundle, phase, frozen, reference)
                runtime[str(bundle / phase / 'benchmark')] = info['initial_benchmark_sha256']
                preserved[info['reference']] = info['reference_sha256']
            for p in (bundle / 'native_plan.json', bundle / 'reference.json', bundle / 'config.json',
                      native_path, old / 'verification.json', old / 'replay/audit.json'):
                preserved[str(p)] = sha(p)
    write(root / 'collection_plan.json', dict(created_berlin=now(), episodes=episodes,
        mode='controlled_failure_curriculum_v1', report_file=str(REPORT),
        verification_protocol='functional_tape_v3', no_outcome_selected_retries=True,
        forced_student_errors=False, scripted_curriculum_failure=True,
        source_starts=2, all_six_required=True, training_authorized_after_gates=True))
    shutil.copyfile('/tmp/coffee_curriculum_natural_preflight.json', root / 'natural_preflight.json')
    t = root / 'training'; t.mkdir(); (t / 'source').symlink_to(source, target_is_directory=True)
    for name in ('checkpoint', '.venv'): (t / name).symlink_to(BASE / name, target_is_directory=True)
    shutil.copytree(PARENT / 'pilot/adapter', t / 'starting_adapter')
    loader = t / 'loader'; loader.mkdir()
    for name in ('upstream', 'processor'): (loader / name).symlink_to(TEMPLATE / 'loader' / name, target_is_directory=True)
    for src, dst in [(TEMPLATE / 'loader/download_manifest.json', loader / 'download_manifest.json'),
                     (BASE / 'checkpoint_verified.json', t / 'checkpoint_verified.json')]: shutil.copyfile(src, dst)
    training = copy.deepcopy(read(TEMPLATE / 'experiment_plan.json'))
    training.update(created_berlin=now(), dataset=str(t / 'dataset'), loader_validation=str(loader),
                    initial_adapter=str(t / 'starting_adapter'), initial_adapter_sha256=WEIGHT)
    training['protocol'].update(planned_train_examples=600, planned_optimizer_steps=150,
        smoke_optimizer_steps=8, smoke_train_indices=[0, 450, 480, 510, 540, 560, 580],
        mixing='450 original +90 verified natural +60 controlled recovery; exact runtime inputs')
    for task in training['evaluation']['tasks']:
        original = Path(task['reference_plan']); target = t / 'evaluation_tasks' / task['id'] / original.parent.name / 'plan.json'
        if sha(original) != task['reference_sha256']: raise ValueError('Fixed evaluation task changed')
        target.parent.mkdir(parents=True); shutil.copyfile(original, target)
        preserved[str(original)] = sha(original); preserved[str(target)] = sha(target)
        task['reference_plan'] = str(target)
    training['evaluation']['adapter_paths'] = {'current_adapter': str(t / 'starting_adapter'),
                                               'takeover_candidate': str(t / 'pilot/adapter')}
    write(t / 'experiment_plan.json', training)
    for p in (root / 'collection_plan.json', root / 'natural_preflight.json', t / 'experiment_plan.json',
              loader / 'download_manifest.json', t / 'checkpoint_verified.json', LOCK,
              Path(read(LOCK)['artifact_root']) / 'manifest.json', TEMPLATE / 'experiment_plan.json'):
        preserved[str(p)] = sha(p)
    for p in (t / 'starting_adapter').iterdir():
        if p.is_file(): preserved[str(p)] = sha(p)
    for p, entry in read(t / 'checkpoint_verified.json')['files'].items():
        path = t / 'checkpoint' / p
        if sha(path) != entry['sha256']: raise ValueError('Pinned checkpoint changed')
        preserved[str(path)] = entry['sha256']
    for p in root.rglob('*.json'):
        if 'benchmark' not in p.parts: p.chmod(0o444)
    write(root / 'manifest.json', dict(created_berlin=now(), source_sha256={str(p): sha(p) for p in source.iterdir()},
        preserved_input_sha256=preserved, frozen_source_sha256={str(frozen / k): v for k, v in frozen_hashes.items()},
        runtime_benchmark_sha256=runtime))
    persist(root, dict(state='prepared', phase='awaiting_launch', results=[], training_started=False))
    env = dict(os.environ, HOUSEHOLD_AGENT_PROJECT=str(PROJECT), PYTHONDONTWRITEBYTECODE='1')
    # Exercise imports under the actual simulator environment before any episode.
    work = root / 'episodes/curriculum_01/live'
    boot = subprocess.run(['uv', 'run', '--project', str(work / 'benchmark'), '--no-sync', 'python', '-B', '-c',
        'import sys; sys.path.insert(0,' + repr(str(source)) + '); import coffee_takeover_runtime,coffee_recovery_curriculum; from AsgardBench.Model.model_tester import run_tests'],
        cwd=work / 'benchmark', env=env, capture_output=True, text=True, timeout=60)
    (root / 'bootstrap.log').write_text(boot.stdout + boot.stderr)
    if boot.returncode: raise RuntimeError('Actual simulator-worker import bootstrap failed')
    with (root / 'supervisor.log').open('w') as stream:
        process = subprocess.Popen([str(root / '.venv/bin/python'), '-B', str(source / Path(__file__).name),
            '--job', str(root), '--run'], cwd=PROJECT, env=env, stdin=subprocess.DEVNULL,
            stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
    write(root / 'launch.json', dict(pid=process.pid, started_berlin=now()))
    subprocess.run([sys.executable, '-B', str(PROJECT / 'scripts/check_background_progress.py'),
                    '--track', str(root)], check=True)
    print(dict(job=str(root), pid=process.pid))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--job', type=Path, required=True)
    parser.add_argument('--run', action='store_true'); args = parser.parse_args()
    if args.run: sys.exit(run(args.job.resolve()))
    try:
        launch(args.job.resolve())
    except Exception:
        root = args.job.resolve()
        if root.exists():
            persist(root, dict(state='failed', phase='preparation', results=[], training_started=False,
                exception=traceback.format_exc(), finished_berlin=now()))
        raise
