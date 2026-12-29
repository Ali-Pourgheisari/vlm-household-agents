"""Freeze phase-balanced targets from independently verified learner recoveries."""
import copy
import hashlib
import json
from pathlib import Path
import shutil

from coffee_training_common import read, write, sha
from coffee_balanced_dataset import (Inputs, ORIGINAL, TRAIN_SCENES,
                                    _original_sample, _copy_images)
from coffee_takeover_export import verify_bundle
from collect_coffee_takeovers import (coverage, integrity_checks, file_inventory,
                                     MUTABLE_RUNTIME_FILES)


PHASES = ('preparation', 'brewing', 'cleanup')
TARGETS_PER_PHASE = 30


def collection_ready(status):
    results = status.get('results', [])
    counts = coverage(results)
    checks = status.get('integrity', {})
    identities = [row.get('id') for row in results]
    return bool(status.get('state') == 'completed'
            and status.get('phase') == 'finished'
            and identities and None not in identities and len(set(identities)) == len(identities)
            and counts['ready_for_training_data']
            and status.get('coverage', {}).get('ready_for_training_data') is True
            and status.get('training_started') is False
            and checks and all(value is True for value in checks.values()))


def balanced_quotas(lengths, budget):
    """Share a fixed budget across ordered episodes, without replacement."""
    if (type(budget) is not int or budget <= 0 or not lengths
            or any(type(n) is not int or n <= 0 for n in lengths)
            or sum(lengths) < budget):
        raise ValueError('Insufficient episode targets for the fixed phase budget')
    quotas = [0] * len(lengths)
    while sum(quotas) < budget:
        for index, length in enumerate(lengths):
            if quotas[index] < length and sum(quotas) < budget:
                quotas[index] += 1
    return quotas


def select_positions(length, count, mandatory=()):
    """Retain endpoints/coffee targets and spread remaining labels over the trace."""
    required = {0, length - 1, *mandatory}
    if (type(length) is not int or type(count) is not int or not 0 < count <= length
            or any(type(i) is not int or not 0 <= i < length for i in required)
            or len(required) > count):
        raise ValueError('Target quota cannot preserve endpoints and coffee decisions')
    selected = set(required)
    # Fill the largest unrepresented interval; ties use the earlier decision.
    while len(selected) < count:
        candidates = [i for i in range(length) if i not in selected]
        chosen = max(candidates, key=lambda i: (min(abs(i - j) for j in selected), -i))
        selected.add(chosen)
    return sorted(selected)


def attest_prefix(bundle, log_path, inputs):
    lines = inputs.capture(log_path).read_text().splitlines()
    audit = inputs.json(bundle / 'live/audit.json')
    for decision in audit['decisions']:
        if decision.get('origin') != 'student':
            continue
        index = decision.get('student_api_event_index')
        if type(index) is not int or not 1 <= index <= len(lines):
            raise ValueError('Student API event index is invalid')
        raw = lines[index - 1]
        event = json.loads(raw)
        if (hashlib.sha256(raw.encode()).hexdigest() != decision['student_api_event_sha256']
                or event.get('arm') != 'hf_nf4_coffee_adapter'
                or event.get('prompt_sha256') != decision['prompt_sha256']
                or event.get('images_previous_then_current_sha256') != decision['image_sha256']
                or event.get('response') != decision['response']):
            raise ValueError('Student prefix differs from its actual inference event')


def recovery_episodes(collection, inputs):
    plan = inputs.json(collection / 'collection_plan.json')
    status = inputs.json(collection / 'status.json')
    if not collection_ready(status):
        raise ValueError('Completed collection must satisfy the unchanged coverage/integrity gate')
    manifest = inputs.json(collection / 'manifest.json')
    if not all(integrity_checks(collection, manifest).values()):
        raise ValueError('Collection source/input integrity failed')
    for key in ('source_sha256', 'preserved_input_sha256', 'frozen_source_sha256'):
        for path, digest in manifest[key].items():
            inputs.capture(path, digest)
    for directory in manifest['runtime_benchmark_sha256']:
        for relative, digest in file_inventory(Path(directory)).items():
            if relative not in MUTABLE_RUNTIME_FILES:
                inputs.capture(Path(directory) / relative, digest)
    results = {row['id']: row for row in status['results']}
    pools = {phase: [] for phase in PHASES}
    identities = []
    for episode in plan['episodes']:
        result = results[episode['id']]
        if result['state'] != 'accepted':
            continue
        if episode['split'] != 'train' or episode['scene'] not in TRAIN_SCENES:
            raise ValueError('Recovery labels must come only from the fixed TRAIN kitchens')
        bundle = collection / 'episodes' / episode['id']
        reference = inputs.json(bundle / 'reference.json')
        report = verify_bundle(bundle, episode, reference['native_reference_steps'])
        for relative, digest in report['input_sha256'].items():
            inputs.capture(bundle / relative, digest)
        verification_path = collection / 'dataset/verification' / (episode['id'] + '.json')
        inputs.capture(verification_path, result['verification_sha256'])
        saved = inputs.json(verification_path)
        if (saved.get('accepted') is not True
                or saved.get('source_trace_sha256') != report['source_trace_sha256']
                or saved.get('teacher_decisions') != report['teacher_decisions']):
            raise ValueError('Saved verification differs from the independently rechecked trace')
        exported = inputs.json(collection / 'dataset/episodes' / (episode['id'] + '.json'))
        rows, origins = exported['samples'], exported['provenance']
        if (exported['episode'] != episode or len(rows) != len(origins)
                or len(rows) != len(report['teacher_decisions']) or len(rows) != result['examples']):
            raise ValueError('Recovery target counts or identity differ')
        log = plan.get('reused_recordings', {}).get(episode['id'], {}).get('student_api_log')
        attest_prefix(bundle, Path(log) if log else collection / 'evaluation/inference_events.jsonl', inputs)
        live = inputs.json(bundle / 'live/audit.json')
        pool = []
        for sample, origin, decision_index in zip(rows, origins, report['teacher_decisions']):
            decision = live['decisions'][decision_index - 1]
            prompt = inputs.capture(bundle / 'live' / decision['prompt'], decision['prompt_sha256'])
            expected = [{'from': 'human', 'value': '<image>\n' * len(decision['images']) + prompt.read_text()},
                        {'from': 'gpt', 'value': decision['response']}]
            if (sample['conversations'] != expected
                    or origin.get('decision') != decision_index
                    or origin.get('episode_id') != episode['id'] or origin.get('phase') != episode['phase']
                    or origin.get('split') != 'train' or origin.get('real_learner_state') is not True
                    or origin.get('verification_sha256') != sha(verification_path)
                    or origin.get('source_trace_sha256') != report['source_trace_sha256']
                    or origin.get('prompt_sha256') != decision['prompt_sha256']
                    or origin.get('image_sha256') != decision['image_sha256']
                    or sample['image'] != [f'images/{h}.png' for h in decision['image_sha256']]):
                raise ValueError('Exported recovery input, target or provenance was altered')
            for relative, digest in zip(sample['image'], decision['image_sha256']):
                inputs.capture(collection / 'dataset' / relative, digest)
            pool.append(dict(sample=sample, provenance=origin, dataset=collection / 'dataset',
                             decision=decision_index))
        coffee = set(report['actual_coffee_decisions']['live'])
        pools[episode['phase']].append((episode['id'], pool, coffee))
        identities.append(episode['id'])
    if any(len(pools[phase]) < 2 for phase in PHASES):
        raise ValueError('Verified phase coverage is incomplete')
    return pools, identities


def prepare_dataset(destination, collection, original=ORIGINAL):
    destination, collection, original = map(lambda p: Path(p).resolve(), (destination, collection, original))
    if destination.exists():
        raise ValueError('Refusing to overwrite an existing training dataset')
    inputs = Inputs()
    pools, accepted = recovery_episodes(collection, inputs)
    selected, selection = [], {}
    for phase in PHASES:
        episodes = sorted(pools[phase], key=lambda row: row[0])
        quotas = balanced_quotas([len(pool) for _, pool, _ in episodes], TARGETS_PER_PHASE)
        phase_rows = []
        for (identity, pool, coffee), count in zip(episodes, quotas):
            mandatory = [i for i, row in enumerate(pool) if row['decision'] in coffee]
            positions = select_positions(len(pool), count, mandatory)
            for position in positions:
                row = pool[position]
                selected.append(row)
                phase_rows.append(dict(episode_id=identity, decision=row['decision']))
        selection[phase] = phase_rows
    destination.mkdir(parents=True)
    cache, counts = {}, {}
    for split, expected_count in [('train', 450), ('validation', 96), ('development_test', 90)]:
        files = [original / f'{split}{suffix}.json' for suffix in ('', '_provenance')]
        samples, origins = [inputs.json(path) for path in files]
        if len(samples) != expected_count or len(origins) != expected_count:
            raise ValueError('Original split counts differ')
        for sample, origin in zip(samples, origins):
            if origin['split'] != split or (split == 'train' and origin['scene'] not in TRAIN_SCENES):
                raise ValueError('Original train/validation partition differs')
            _original_sample(sample, origin, inputs, cache)
            _copy_images(sample, origin, original, destination, inputs)
        if split == 'train':
            samples, origins = copy.deepcopy(samples), copy.deepcopy(origins)
            for origin in origins:
                origin['training_source'] = 'original_success'
            for row in selected:
                _copy_images(row['sample'], row['provenance'], row['dataset'], destination, inputs)
                samples.append(copy.deepcopy(row['sample']))
                origins.append(dict(row['provenance'], training_source='natural_teacher_takeover'))
            write(destination / 'train.json', samples)
            write(destination / 'train_provenance.json', origins)
        else:
            for path in files:
                shutil.copyfile(path, destination / path.name)
        counts[split] = len(samples)
    inputs.verify()
    summary = dict(counts=counts, original_train=450, recovery_train=90,
        targets_per_takeover_phase=TARGETS_PER_PHASE, selection=selection,
        accepted_source_episodes=accepted, full_prompts_images_unchanged=True,
        endpoints_and_teacher_coffee_labels_retained=True,
        rule='30 per takeover phase; equal episode quotas with capacity limits; '
             'first/last/teacher-coffee labels mandatory; farthest-position fill, earlier ties',
        preserved_inputs=inputs.hashes)
    write(destination / 'summary.json', summary)
    return summary
