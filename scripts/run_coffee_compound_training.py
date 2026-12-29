#!/usr/bin/env python3
"""One supervised continuation from the retained coffee adapter, then nine paired tasks."""
import argparse
from collections import Counter
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import traceback

from coffee_training_common import PROJECT, now, read, sha, write
from coffee_compound_recovery import cases, require
from coffee_balanced_dataset import Inputs, TRAIN_SCENES, _copy_images
from coffee_takeover_export import verify_bundle
from collect_coffee_compound import check_export
from collect_coffee_takeovers import LOCK, PARENT, file_inventory, integrity_checks, verify_archive
import run_coffee_takeover_training as pipeline
import evaluate_coffee_qlora as evaluator

RESULTS = PROJECT / 'results'
PREVIOUS = RESULTS / 'coffee_recovery_curriculum_20261226T135250+0100'
BASE = PREVIOUS / 'training'
EXTRA = RESULTS / 'coffee_compound_recovery_cabinet_repair_20261228T175831+0100'
REPORT = PROJECT / 'reports/coffee_compound_training_2026-12-28.md'
RETAINED = '9af20b5e1550d75964f6174f7e47fc1b70eddc0aa6b6333ff429dc9c88ef8813'
PINS = {
    PREVIOUS / 'manifest.json': 'ad1bd2d9b25bbfca4f5b02c5fbb08f025b2f32f46f036a66e4ffa8537fb2c3ee',
    BASE / 'pipeline_manifest.json': '42c226533bb8cf81eb2e4099c28a905f6acdae203702608f8f67c542d29e3264',
    BASE / 'experiment_plan.json': '853c323d5fc642a02329ca9a055431969a411e3aa0de05b305c6f58de8301943',
    EXTRA / 'manifest.json': 'fbcf4e16e6a7d7a20329333377be2f7520e58d345cc19b88e3d485c33fde8a3d',
    EXTRA / 'export_sha256.json': 'b60e9f1a6c3a3cfc10c3ca8765ba517e997dea51b387b7dfcdfa7f71fa7ade7c',
    EXTRA / 'status.json': '879407a245900b4fc2d4e5ba4426ec0dee90f0cd3f7ee4801c1308777d4e64e0',
}
COUNTS = dict(train=700, validation=96, development_test=90)
MIX = dict(original_success=450, natural_teacher_takeover=90, controlled_teacher_recovery=60,
           compound_teacher_recovery=100)
WEIGHTS = 'adapter_model.safetensors'


def verify_files(files):
    for name, expected in files.items():
        digest = hashlib.sha256()
        with Path(name).open('rb') as stream:
            for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b''):
                digest.update(chunk)
        require(digest.hexdigest() == expected, f'Input changed: {name}')


def idle_gpu():
    require(not subprocess.check_output(['nvidia-smi', '--query-compute-apps=pid',
            '--format=csv,noheader']).strip(), 'Another GPU process is active')


def persist(root, status):
    status['updated_berlin'] = now()
    steps = {k: status.get(k, {}).get('optimizer_steps', 0) for k in ('smoke', 'pilot')}
    status['new_optimizer_updates'] = sum(steps.values())
    write(root / 'status.json', status)
    lines = ['# Qwen coffee recovery fine-tuning', '',
             f"**{status['state']}** · {status['phase']} · {status['updated_berlin']}", '',
             'The retained Qwen3-VL-8B adapter is the starting checkpoint and comparison baseline. '
             'The 600-example dataset supplies 450 original actions, 90 natural corrections and '
             '60 scripted corrections. The four independently replayed recoveries add 100 teacher '
             'actions across two training kitchens. Scripted failures appear only in the input history.', '',
             'The loader checks all 700 training, 96 validation and 90 development examples with '
             'the original images and 8,192-token limit. The isolated smoke test uses eight updates. '
             'Full training restarts from the retained weights for one pass, 175 optimizer updates '
             'at learning rate 0.00001 with seed 20261223. Only the language adapter is trainable.', '',
             '| Stage | Progress |', '| --- | --- |']
    for key in ('merge', 'loader', 'smoke', 'pilot', 'evaluation'):
        value = status.get(key, {}).get('state', 'pending')
        if key == status['phase'] and value == 'pending':
            value = 'active'
        if key in steps and key in status:
            value += f' · {steps[key]} updates'
        lines.append(f'| {key} | {value} |')
    lines.extend(['', 'Both adapters run the same nine official tasks. Full success requires '
                  'actual coffee consumption and all goals. Selection requires all starts matched, '
                  'all three primary tasks passed, at least one gain and no lost success. '
                  'The comparison makes no global default change.'])
    if 'validation' in status:
        v = status['validation']
        lines.extend(['', f"Validation loss changed from {v['before']:.6f} to {v['after']:.6f}."])
    if 'outcome' in status:
        result = status['outcome']
        lines.extend(['', '| Matched tasks | Retained successes | Candidate successes | Selection rule met |',
                      '| ---: | ---: | ---: | --- |',
                      f"| {result['matched_task_count']} | {result['matched_totals']['current_adapter']} "
                      f"| {result['matched_totals']['takeover_candidate']} | "
                      f"{result['meets_predeclared_selection_rule']} |",
                      '', f"Gains {result['gains']}. Regressions {result['regressions']}."])
    if 'exception' in status:
        lines.extend(['', '**Stopped**', '', status['exception'].strip().splitlines()[-1]])
    lines.extend(['', f'Artifacts are in `{root}`.', ''])
    for path in (root / 'report.md', REPORT):
        tmp = path.with_suffix('.md.tmp')
        tmp.write_text('\n'.join(lines))
        tmp.replace(path)


def check_rows(samples, provenance, split):
    require(len(samples) == len(provenance) == COUNTS[split], f'Incorrect {split} size')
    seen = set()
    for sample, origin in zip(samples, provenance):
        require(origin['split'] == split, 'Split mismatch')
        text, action = sample['conversations']
        images = sample['image']
        prefix = '<image>\n' * len(images)
        require(text['from'] == 'human' and text['value'].startswith(prefix)
                and hashlib.sha256(text['value'][len(prefix):].encode()).hexdigest() == origin['prompt_sha256']
                and action['from'] == 'gpt' and action['value'].startswith('Action: ')
                and images == [f'images/{h}.png' for h in origin['image_sha256']]
                and len(images) in (1, 2), 'Prompt, role, action or image identity mismatch')
        key = (origin['prompt_sha256'], tuple(images))
        require(key not in seen, 'Duplicate or conflicting multimodal training input')
        seen.add(key)
    return seen


def check_compound(samples, provenance):
    require(len(samples) == len(provenance) == 100, 'Incomplete compound export')
    require(Counter(p['episode_id'] for p in provenance) ==
            dict(compound_04_preparation=30, compound_04_brewing=19,
                 compound_07_preparation=31, compound_07_brewing=20), 'Incorrect recovery composition')
    for origin in provenance:
        require(origin['split'] == 'train' and origin['scene'] in ('FloorPlan12', 'FloorPlan13')
                and origin['controlled_failure_context'] is True and origin['real_learner_state'] is False
                and origin['decision'] > origin['student_prefix_decisions']
                and origin['supervision_origin'] == 'executed_teacher_after_controlled_failure',
                'Unverified teacher provenance or a scripted prefix label')


def assemble(root):
    original = read(BASE / 'pipeline_manifest.json')
    for files in original.values():
        verify_files(files)
    require(file_inventory(BASE / 'dataset') == {
        str(Path(p).relative_to(BASE / 'dataset')): h for p, h in original['dataset_sha256'].items()},
        'Unexpected prior dataset content')
    manifest = read(EXTRA / 'manifest.json')
    require(all(integrity_checks(EXTRA, manifest).values()), 'Recovery recording integrity failed')
    require(read(EXTRA / 'collection_plan.json')['episodes'] == cases()
            and read(EXTRA / 'status.json')['state'] == 'completed'
            and file_inventory(EXTRA / 'dataset') == read(EXTRA / 'export_sha256.json'),
            'The four approved recordings or export changed')
    inputs = Inputs()
    parts = {}
    evidence = {}
    for case in cases():
        key = case['id']
        bundle = EXTRA / 'episodes' / key
        proof = verify_bundle(bundle, case, read(bundle / 'reference.json')['native_reference_steps'])
        receipt = EXTRA / 'dataset/verification' / (key + '.json')
        require(proof == inputs.json(receipt), f'Independent recording evidence changed for {key}')
        evidence[key] = check_export(EXTRA, case)
        for relative, digest in proof['input_sha256'].items():
            inputs.capture(bundle / relative, digest)
        parts[key] = inputs.json(EXTRA / 'dataset/episodes' / (key + '.json'))
    data = root / 'dataset'
    shutil.copytree(BASE / 'dataset', data)
    samples, origins = read(data / 'train.json'), read(data / 'train_provenance.json')
    new = inputs.json(EXTRA / 'dataset/train.json')
    records = inputs.json(EXTRA / 'dataset/train_provenance.json')
    check_compound(new, records)
    require(new == [row for key in sorted(parts) for row in parts[key]['samples']]
            and records == [row for key in sorted(parts) for row in parts[key]['provenance']],
            'Merged corrections differ from the four verified exports')
    for sample, origin in zip(new, records):
        _copy_images(sample, origin, EXTRA / 'dataset', data, inputs)
        samples.append(sample)
        origins.append(dict(origin, training_source='compound_teacher_recovery'))
    require(Counter(p['training_source'] for p in origins) == MIX, 'Training mix changed')
    require({p['scene'] for p in origins} == TRAIN_SCENES, 'Unknown training kitchen')
    used = check_rows(samples, origins, 'train')
    write(data / 'train.json', samples)
    write(data / 'train_provenance.json', origins)
    for split, expected in [('validation', 'FloorPlan19'), ('development_test', 'FloorPlan28')]:
        names = [split + suffix + '.json' for suffix in ('', '_provenance')]
        require(all(sha(data / n) == sha(BASE / 'dataset' / n) for n in names), 'Evaluation data changed')
        examples, provenance = [read(data / n) for n in names]
        keys = check_rows(examples, provenance, split)
        require(used.isdisjoint(keys) and {p['scene'] for p in provenance} == {expected},
                'Split leakage detected')
        used.update(keys)
    inputs.verify()
    write(data / 'summary.json', dict(counts=COUNTS, training_sources=MIX, verified_recoveries=evidence,
                                     source_collections=[str(BASE / 'dataset'), str(EXTRA / 'dataset')]))
    write(root / 'pipeline_manifest.json', dict(
        dataset_sha256={str(data / name): h for name, h in file_inventory(data).items()},
        preserved_input_sha256={**original['preserved_input_sha256'], **original['dataset_sha256'],
                                **inputs.hashes},
        plan_sha256={str(root / 'experiment_plan.json'): sha(root / 'experiment_plan.json')}))
    return dict(state='passed', counts=COUNTS, mix=MIX, verified_recoveries=evidence)


def check_loader(root):
    result = read(root / 'loader/result.json')
    require(result['state'] == 'passed' and result['datasets_unchanged'] and result['upstream_unchanged']
            and not any(result['context_checks']['8192'].values())
            and result['collated_examples'] == sum(COUNTS.values())
            and {k: v['validated'] for k, v in result['splits'].items()} == COUNTS,
            'Loader, split, or context gate failed')
    entries = [json.loads(x) for x in (root / 'loader/examples.jsonl').read_text().splitlines()]
    require(len(entries) == sum(COUNTS.values()), 'Loader receipts missing')
    for split in COUNTS:
        samples = read(root / 'dataset' / (split + '.json'))
        prov = read(root / 'dataset' / (split + '_provenance.json'))
        rows = [e for e in entries if e['split'] == split]
        require(len(rows) == len(samples), 'Loader changed split size')
        for i, (row, sample, p) in enumerate(zip(rows, samples, prov)):
            require(row['passed'] and row['index'] == i and row['episode'] == p['episode_id']
                    and row['decision'] == p['decision'] and row['tokens'] <= 8192
                    and row['target'] == sample['conversations'][1]['value']
                    and row['images'] == len(sample['image']), 'Loader example changed')


def check_training(root, phase, protocol):
    stage = root / phase
    result = read(stage / 'result.json')
    reload = read(stage / 'reload_and_generation.json')
    expected = (8, 8) if phase == 'smoke' else (700, 175)
    require(result['state'] == 'passed' and result['starting_adapter_sha256'] == RETAINED
            and (result['microsteps'], result['optimizer_steps']) == expected
            and result['updated_adapter_tensors'] > 0 and reload['exact_tensor_roundtrip']
            and len(reload['probes']) == 3 and all(p['valid_action'] for p in reload['probes'])
            and sha(stage / 'adapter' / WEIGHTS) == result['adapter_sha256'] != RETAINED,
            'Training, parent identity or reload verification failed')
    if phase == 'pilot':
        order = list(range(COUNTS['train']))
        random.Random(protocol['seed']).shuffle(order)
        require(read(stage / 'sample_order.json') == order
                and all(math.isfinite(result['validation_nll_' + k]) for k in ('before','after')),
                'Training order or validation drift')
    return result


def audit_evaluation(root, plan):
    out = root / 'evaluation'
    comparison = read(out / 'comparison.json')
    result = pipeline.outcome(comparison, plan['evaluation']['tasks'])
    arms = pipeline.ARMS
    policy = plan['evaluation']['start_matching_policy']
    require(comparison['start_matching_policy'] == policy
            and comparison['matched_totals'] == result['matched_totals'], 'Comparison drift')
    events = [json.loads(x) for x in (out / 'inference_events.jsonl').read_text().splitlines()]
    pos = 0
    receipts = []
    for n, (row, task) in enumerate(zip(comparison['tasks'], evaluator.evaluation_tasks(plan))):
        check = dict(row)
        evaluator.record_initial_match(check, arms, True, policy)
        require(check['start_match_report'] == row['start_match_report']
                and check['matched_start'] == row['matched_start'], 'Paired start evidence differs')
        for arm in evaluator.evaluation_order(arms, n):
            job = out / (row['episode'] + '_' + arm)
            require(read(job / 'audit.json')['status'] == 'complete'
                    and evaluator.summarize(job, task['task_name']) == row[arm]
                    and sha(job / 'dataset/coffee_development_test' / task['task_name'] / 'plan.json')
                    == task['reference_sha256'], 'Task, goal or consumption evidence differs')
            path = Path(row[arm]['plan'])
            steps = read(path)['steps']
            files = sorted((path.parent / 'state_feedback').glob('decision_*.json'))
            require(len(steps) == len(files) > 0, 'Decision accounting failed')
            for step, file in zip(steps, files):
                event = events[pos]
                info = read(file)
                images = [sha(path.parent / Path(info[k]).name)
                          for k in ('previous_image','current_image') if info[k]]
                require(event['arm'] == arm and event['prompt_sha256'] == info['prompt_sha256']
                        == sha(file.with_suffix('.txt')) and images == event['images_previous_then_current_sha256']
                        and images[-1] == sha(path.parent / step['image_filename'])
                        and event['response'].strip() == step['model_response'].strip(),
                        f'Inference receipt differs at {file}')
                pos += 1
            receipts.append(dict(episode=row['episode'], arm=arm, steps=len(steps), plan_sha256=sha(path)))
    require(len(events) == pos and len(receipts) == 18, 'Incomplete paired inference audit')
    result.update(verified_requests=pos, rollouts=receipts)
    return result


def frozen_checks(root, full=False):
    manifest = read(root / 'manifest.json')
    verify_files(PINS)
    verify_files(manifest['sources'])
    verify_files(manifest['inputs'])
    if full:
        verify_files(manifest['large_inputs'])
    dataset = root / 'pipeline_manifest.json'
    if dataset.exists():
        data = read(dataset)
        verify_files(data['plan_sha256'])
        verify_files(data['dataset_sha256'])
        if full:
            verify_files(data['preserved_input_sha256'])


def run(root, fd):
    require(os.path.samestat(os.fstat(fd), (RESULTS / 'coffee_recovery_curriculum.lock').stat()),
            'Missing inherited job lock')
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    status = read(root / 'status.json')
    require(status['state'] == 'prepared', 'Job has already been attempted')
    status.update(state='running', phase='verifying_inputs', started_berlin=now(), pid=os.getpid())
    env = dict(os.environ, HF_HUB_OFFLINE='1', HF_HUB_DISABLE_IMPLICIT_TOKEN='1',
               TOKENIZERS_PARALLELISM='false', PYTORCH_ALLOC_CONF='expandable_segments:True')
    pipeline.persist = persist
    command = [str(root / '.venv/bin/python'), '-B']
    src = root / 'source'
    try:
        persist(root, status)
        frozen_checks(root, full=True)
        status.update(phase='merge', source_integrity=True)
        persist(root, status)
        status['merge'] = assemble(root)
        frozen_checks(root)
        plan = read(root / 'experiment_plan.json')
        pipeline.run_command(root, status, 'loader', command + [str(src / 'validate_coffee_training_loader.py'),
            '--run-dir', str(root / 'loader'), '--dataset-dir', str(root / 'dataset'),
            '--report-file', str(root / 'loader_report.md')], env, 3600)
        check_loader(root)
        for phase in ('smoke', 'pilot'):
            frozen_checks(root)
            idle_gpu()
            pipeline.run_command(root, status, phase, command + [str(src / 'train_coffee_qlora.py'),
                '--job', str(root), '--phase', phase], env, 3600 if phase == 'smoke' else 28800)
            result = check_training(root, phase, plan['protocol'])
        status['validation'] = {k: result['validation_nll_' + k] for k in ('before', 'after')}
        frozen_checks(root)
        idle_gpu()
        pipeline.run_command(root, status, 'evaluation', command + [str(src / 'evaluate_coffee_qlora.py'),
                             '--job', str(root)], env, 86400)
        status.update(phase='final_audit')
        persist(root, status)
        outcome = audit_evaluation(root, plan)
        check_training(root, 'pilot', plan['protocol'])
        frozen_checks(root, full=True)
        write(root / 'outcome.json', outcome)
        arm = outcome['selected_arm']
        write(root / 'selected_adapter.json', dict(arm=arm, path=plan['evaluation']['adapter_paths'][arm],
                                                    automatic_global_default_change=False))
        status.update(state='completed', phase='finished', outcome=outcome, final_integrity=True,
                      evaluation=dict(state='passed'))
    except Exception:
        status.update(state='failed', exception=traceback.format_exc())
        traceback.print_exc()
    finally:
        status.update(finished_berlin=now(), child_pid=None)
        persist(root, status)
        with (PROJECT / 'progress.md').open('a') as log:
            log.write(f"\n- [{now()}] Compound coffee continuation {status['state']} at {status['phase']}. "
                      f"Smoke updates {status.get('smoke', {}).get('optimizer_steps', 0)}, "
                      f"full updates {status.get('pilot', {}).get('optimizer_steps', 0)}. "
                      f"Terminal verification pending. No default change. See {REPORT} and {root}.\n")
    return int(status['state'] != 'completed')


def prepare(root):
    verify_files(PINS)
    src = root / 'source'
    src.mkdir()
    inputs = {}
    large = {}
    # Use the exact trainer and evaluator of the prior paired comparison.
    # Only the recording verifiers come from the later cabinet repair.
    for job in (PREVIOUS, EXTRA):
        manifest = read(job / 'manifest.json')
        verify_files(manifest['source_sha256'])
        for name in manifest['source_sha256']:
            path = Path(name)
            require(path.parent == job / 'source', 'Unexpected source location')
            shutil.copyfile(path, src / path.name)
    shutil.copyfile(Path(__file__), src / Path(__file__).name)
    for p in src.iterdir():
        p.chmod(0o444)
    old = read(PREVIOUS / 'manifest.json')
    for key in ('preserved_input_sha256', 'frozen_source_sha256'):
        for name, digest in old[key].items():
            (large if Path(name).stat().st_size > 32*1024*1024 else inputs)[name] = digest
    verify_archive(read(LOCK))
    for name in ('checkpoint', '.venv'):
        (root / name).symlink_to((BASE / name).resolve(), target_is_directory=True)
    (root / 'loader').mkdir()
    for name in ('processor', 'upstream'):
        (root / 'loader' / name).symlink_to((BASE / 'loader' / name).resolve(), target_is_directory=True)
    for name in ('loader/download_manifest.json', 'checkpoint_verified.json'):
        require(sha(BASE / name) == old['preserved_input_sha256'][str(BASE / name)], 'Dependency manifest drift')
        shutil.copyfile(BASE / name, root / name)
        inputs[str(root / name)] = sha(root / name)
    for name, item in read(root / 'loader/download_manifest.json')['files'].items():
        inputs[str(root / 'loader' / name)] = item['sha256']
    for name, item in read(root / 'checkpoint_verified.json')['files'].items():
        large[str((root / 'checkpoint' / name).resolve())] = item['sha256']
    retained = PARENT / 'pilot/adapter'
    require(sha(retained / WEIGHTS) == sha(BASE / 'starting_adapter' / WEIGHTS) == RETAINED,
            'Retained starting adapter changed')
    shutil.copytree(retained, root / 'starting_adapter')
    for p in (root / 'starting_adapter').iterdir():
        if p.is_file():
            require(sha(p) == sha(BASE / 'starting_adapter' / p.name), 'Retained adapter configuration differs')
            inputs[str(p)] = inputs[str(retained / p.name)] = sha(p)
    plan = read(BASE / 'experiment_plan.json')
    plan.update(created_berlin=now(), dataset=str(root / 'dataset'), loader_validation=str(root / 'loader'),
                initial_adapter=str(root / 'starting_adapter'), initial_adapter_sha256=RETAINED,
                training_sources=[str(BASE / 'dataset'), str(EXTRA / 'dataset')])
    plan['protocol'].update(planned_train_examples=700, planned_optimizer_steps=175,
                            mixing='600 previous examples plus all 100 compound teacher corrections')
    ev = plan['evaluation']
    require(ev['arms'] == pipeline.ARMS and [t['id'] for t in ev['tasks']] == list(pipeline.TASK_IDS)
            and all(ev['runtime_variants'][arm] == 'frozen_v2' for arm in ev['arms']),
            'Fixed comparison arms or tasks changed')
    ev['adapter_paths'] = dict(current_adapter=plan['initial_adapter'],
                               takeover_candidate=str(root / 'pilot/adapter'))
    for task in ev['tasks']:
        source = Path(task['reference_plan'])
        dest = root / 'evaluation_tasks' / task['id'] / source.parent.name / 'plan.json'
        require(sha(source) == task['reference_sha256'], 'Evaluation task changed')
        dest.parent.mkdir(parents=True)
        shutil.copyfile(source, dest)
        inputs[str(dest)] = inputs[str(source)] = task['reference_sha256']
        task['reference_plan'] = str(dest)
    evaluator.evaluation_tasks(plan)
    write(root / 'experiment_plan.json', plan)
    inputs[str(root / 'experiment_plan.json')] = sha(root / 'experiment_plan.json')
    for path in root.rglob('*.json'):
        if not path.is_symlink() and path.resolve().is_relative_to(root):
            path.chmod(0o444)
    write(root / 'manifest.json', dict(sources={str(p): sha(p) for p in src.iterdir()},
                                      inputs=inputs, large_inputs=large))
    (root / 'manifest.json').chmod(0o444)


def launch(root):
    require(root.parent == RESULTS and root.name.startswith('coffee_compound_training_'),
            'Expected a separate training directory under results')
    with (RESULTS / 'coffee_recovery_curriculum.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for job in read(RESULTS / 'background_followup/config.json')['jobs']:
            require(read(Path(job) / 'status.json')['state'] not in ('running', 'prepared', 'starting'),
                    f'Another tracked job is active: {job}')
        idle_gpu()
        root.mkdir()
        prepare(root)
        persist(root, dict(state='prepared', phase='launch', training_started=False, stages={}, child_pid=None))
        env = dict(os.environ, HOUSEHOLD_AGENT_PROJECT=str(PROJECT), PYTHONDONTWRITEBYTECODE='1')
        with (root / 'supervisor.log').open('w') as stream:
            process = subprocess.Popen([str(root / '.venv/bin/python'), '-B',
                str(root / 'source' / Path(__file__).name), '--job', str(root), '--lock-fd', str(lock.fileno())],
                cwd=PROJECT, env=env, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
                start_new_session=True, pass_fds=(lock.fileno(),))
        write(root / 'launch.json', dict(job=str(root), pid=process.pid, started_berlin=now()))
        print(dict(job=str(root), pid=process.pid), flush=True)
        subprocess.run(['python3', '-B', str(PROJECT / 'scripts/check_background_progress.py'),
                        '--track', str(root)], check=True, stdout=subprocess.DEVNULL)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job', type=Path, required=True)
    parser.add_argument('--lock-fd', type=int)
    args = parser.parse_args()
    job = args.job.resolve()
    if args.lock_fd is None:
        launch(job)
    else:
        sys.exit(run(job, args.lock_fd))
