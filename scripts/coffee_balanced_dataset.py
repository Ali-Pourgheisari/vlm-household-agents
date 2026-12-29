"""Build a fixed balanced recovery curriculum from exact verified recordings."""
import copy
import json
from pathlib import Path
import shutil

from coffee_training_common import PROJECT
from coffee_recovery import check_expected_failure, check_recovery_condition, phase_recovery_ok
from export_coffee_sft import checked_path, read, sha, write
from verify_coffee_teacher import coffee_events, goals_complete, native_action_limit

ORIGINAL = PROJECT / 'results/coffee_sft_pilot_20261218T114758+0100/dataset'
DIRTY = PROJECT / 'results/coffee_recovery_20261220T134500+0100/dataset'
TRAIN_SCENES = {'FloorPlan7', 'FloorPlan12', 'FloorPlan13', 'FloorPlan14'}
WINDOW = 8


class Inputs:
    """Remember every source byte read, and detect changes before final acceptance."""
    def __init__(self):
        self.hashes = {}

    def capture(self, path, expected=None):
        path = Path(path).resolve()
        digest = sha(path)
        if ((expected is not None and digest != expected)
                or (str(path) in self.hashes and self.hashes[str(path)] != digest)):
            raise ValueError(f'Source integrity failed: {path}')
        self.hashes[str(path)] = digest
        return path

    def json(self, path):
        return read(self.capture(path))

    def verify(self):
        for path, digest in self.hashes.items():
            if not Path(path).is_file() or sha(path) != digest:
                raise ValueError(f'Source changed during preparation: {path}')


def physical_coffee_drink(step):
    """Require a successful manual drink of the held coffee-filled mug to empty."""
    if (str(step.get('action', '')).lower() != 'drink'
            or step.get('object_type') != 'Mug' or step.get('success') is not True):
        return False
    after = {obj.get('name'): obj for obj in step.get('after', {}).get('objects', [])}
    return any(obj.get('objectType') == 'Mug' and obj.get('isPickedUp') is True
        and obj.get('isFilledWithLiquid') is True and obj.get('fillLiquid') == 'coffee'
        and obj.get('name') is not None and obj.get('name') in after
        and after[obj['name']].get('objectType') == 'Mug'
        and after[obj['name']].get('isFilledWithLiquid') is False
        for obj in step.get('before', {}).get('objects', []))


def select_recovery_window(records, first_error, limit=WINDOW):
    """Select actions, never shorten their inputs; errors/setup remain context only."""
    if limit <= 0:
        raise ValueError('Window must be positive')
    ordered = sorted(records, key=lambda row: row['step']['index'])
    decisions = [row['step']['index'] for row in ordered]
    if len(set(decisions)) != len(decisions):
        raise ValueError('Duplicate recovery decision')
    coffee = [row['step']['index'] for row in ordered if physical_coffee_drink(row['step'])]
    if not coffee or min(coffee) <= first_error:
        raise ValueError('No verified post-error coffee consumption')
    cutoff = min(coffee)
    eligible = [row for row in ordered if first_error < row['step']['index'] <= cutoff
        and row['step'].get('success') is True
        and not row['step'].get('exclude_training_target')
        and not row['step'].get('expected_failure')
        and not row['step'].get('expected_failure_matched')]
    if not eligible:
        raise ValueError('Empty eligible recovery window')
    return eligible[:limit]


def round_robin(pools, count):
    """Take one action per already ordered episode per round without replacement."""
    if count < 0 or sum(map(len, pools)) < count:
        raise ValueError('Insufficient dirty recovery targets for fixed balance')
    result = []
    if count == 0:
        return result
    for position in range(max(map(len, pools), default=0)):
        for pool in pools:
            if position < len(pool):
                result.append(pool[position])
                if len(result) == count:
                    return result
    return result


def _phase(bundle, phase, verification, inputs):
    declared = verification['summary'][phase]
    if not phase_recovery_ok(declared):
        raise ValueError('Recovery phase was not accepted')
    audit = inputs.json(bundle / phase / 'audit.json')
    plans = list((bundle / phase / 'Test').rglob('plan.json'))
    if len(plans) != 1:
        raise ValueError('Expected exactly one completed recovery task')
    plan = inputs.json(plans[0])
    steps = audit['player_steps']
    checks = audit['executed_label_checks']
    if (audit['status'] != 'complete' or plan.get('task_failed', True)
            or not goals_complete(plan['goal']) or not audit.get('final_states')
            or not goals_complete(audit['final_states'][-1]['goals'])
            or not coffee_events(audit) or not any(map(physical_coffee_drink, steps))
            or len(steps) != len(plan['steps']) or len(checks) != len(steps)
            or len(steps) != declared['steps']
            or len(steps) > native_action_limit(verification['original_reference_steps'])):
        raise ValueError('Raw recovery task, coffee, or original-budget evidence failed')
    matched = []
    for index, (step, check, recorded) in enumerate(zip(steps, checks, plan['steps']), 1):
        target = f"Action: {step['action'].upper()} {step['object_type']}"
        if (step['index'] != index or check['index'] != index
                or check['response'] != target or check['allowed'] is not True
                or check['parser_error'] is not None
                or check['parsed_action'].lower() != step['action'].lower()
                or check['parsed_target'] != step['object_type']
                or recorded['action'].lower() != step['action'].lower()
                or recorded.get('action_success') is not step['success']):
            raise ValueError('Recovery action/parser evidence differs')
        expected = step.get('expected_failure')
        actual_match = check_expected_failure(expected, step['action'], step['object_type'],
            step['before'], step['success'], step.get('error'))
        if bool(step.get('expected_failure_matched')) != actual_match:
            raise ValueError('Declared failure did not match actual evidence')
        if actual_match:
            if not step.get('exclude_training_target'):
                raise ValueError('Scheduled failure is not excluded as a target')
            matched.append(index)
        elif step['success'] is not True:
            raise ValueError('Unexpected recovery rejection')
    if (not matched or len(matched) != audit['expected_failures_declared']
            or len(matched) != declared['expected_failures_declared']
            or len(matched) != declared['expected_failures_matched']):
        raise ValueError('Recovery failure counts differ')
    check_recovery_condition(verification['condition'], steps[matched[0] - 1])
    return audit, matched[0]


def _recovery_export(path, dataset, condition, inputs):
    data = inputs.json(path)
    episode = data['episode']
    origins = data['provenance']
    if (episode['split'] != 'train' or episode['scene'] not in TRAIN_SCENES
            or episode.get('condition', 'Mug(d)') != condition
            or not origins or len(origins) != len(data['samples'])):
        raise ValueError('Recovery export identity or training partition failed')
    bundles = {origin['source_bundle'] for origin in origins}
    if len(bundles) != 1:
        raise ValueError('Recovery export has multiple source bundles')
    bundle = Path(bundles.pop()).resolve()
    v = inputs.json(bundle / 'verification.json')
    verification_sha = sha(bundle / 'verification.json')
    if (v['condition'] != condition or v['scene'] != episode['scene']
            or v['parent_random_seed'] != episode['seed'] or v['recovery_case'] != episode['case']
            or not v['summary'].get('ready_for_recovery_recording')
            or not v['source_unchanged'] or not v['external_unchanged']):
        raise ValueError('Recovery verification identity or integrity failed')
    _phase(bundle, 'repair', v, inputs)
    audit, first_error = _phase(bundle, 'replay', v, inputs)
    index_path = inputs.capture(bundle / 'recording_index.jsonl')
    rows = [json.loads(line) for line in index_path.read_text().splitlines()]
    if len(rows) != len(audit['player_steps']):
        raise ValueError('Recording index length differs')
    row_by_decision = {}
    for index, (row, step) in enumerate(zip(rows, audit['player_steps']), 1):
        if (row['decision'] != index or row['action_success'] is not step['success']
                or row['expert_action'].lower() != step['action'].lower()
                or row['expert_object'] != step['object_type']):
            raise ValueError('Recording index differs from actual action')
        row_by_decision[index] = row
    entries = []
    for sample, origin in zip(data['samples'], origins):
        decision = origin['decision']
        step = audit['player_steps'][decision - 1]
        row = row_by_decision[decision]
        if (origin['episode_id'] != episode['id'] or origin['scene'] != episode['scene']
                or origin['split'] != 'train' or origin['case'] != episode['case']
                or origin['verification_sha256'] != verification_sha
                or origin.get('successful_target_after_observed_failure') is not True
                or decision <= first_error or step['success'] is not True
                or step.get('exclude_training_target') or step.get('expected_failure')):
            raise ValueError('Ineligible recovery target in source export')
        prompt = inputs.capture(checked_path(bundle, row['prompt']), row['prompt_sha256'])
        text = prompt.read_text()
        if (origin['prompt_sha256'] != row['prompt_sha256']
                or 'Failure' not in text.split('<<CACHE_BOUNDARY>>')[-1]
                or sample['conversations'] != [
                    {'from': 'human', 'value': '<image>\n' * len(sample['image']) + text},
                    {'from': 'gpt', 'value': f"Action: {row['expert_action'].upper()} {row['expert_object']}"}]
                or not len(sample['image']) == len(row['image_sha256']) == len(row['images_previous_then_current'])
                or origin['image_sha256'] != row['image_sha256']):
            raise ValueError('Recovery prompt, label, or image sequence was altered')
        for relative, recorded, digest in zip(sample['image'], row['images_previous_then_current'], row['image_sha256']):
            _image(inputs, checked_path(dataset, relative), digest)
            _image(inputs, checked_path(bundle, recorded), digest)
        entries.append(dict(sample=sample, provenance=origin, step=step, dataset=dataset))
    expected = [step['index'] for step in audit['player_steps'] if step['index'] > first_error
        and step['success'] is True and not step.get('exclude_training_target')]
    if [entry['step']['index'] for entry in entries] != expected:
        raise ValueError('Recovery export omitted or reordered eligible targets')
    return episode, select_recovery_window(entries, first_error)


def _image(inputs, path, digest):
    path = inputs.capture(path, digest)
    if path.stem != digest or path.suffix != '.png':
        # Raw simulator image filenames are not content addressed.
        if path.parent.name == 'images':
            raise ValueError('Exported image is not content addressed')
    if path.read_bytes()[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('Recorded image is not PNG')
    return path


def _copy_images(sample, origin, source, destination, inputs):
    if not 1 <= len(sample['image']) <= 2 or len(sample['image']) != len(origin['image_sha256']):
        raise ValueError('Invalid multimodal image count')
    for relative, digest in zip(sample['image'], origin['image_sha256']):
        path = _image(inputs, checked_path(source, relative), digest)
        if relative != f'images/{digest}.png':
            raise ValueError('Dataset image path is not content addressed')
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            shutil.copyfile(path, target)
        if sha(target) != digest:
            raise ValueError('Copied image integrity failed')



def _original_sample(sample, origin, inputs, cache):
    """Check retained examples against their original exact successful recording."""
    bundle = Path(origin['source_bundle']).resolve()
    if bundle not in cache:
        verification = inputs.json(bundle / 'verification.json')
        summary = verification['summary']
        if (not summary.get('ready_for_recording') or not verification['source_unchanged']
                or not verification['external_unchanged']
                or not summary['replay']['all_replay_actions_successful']
                or not summary['replay']['model_action_labels_valid']
                or summary['replay']['missing_images']):
            raise ValueError('Retained original episode is not verified')
        audit = inputs.json(bundle / 'replay/audit.json')
        plans = list((bundle / 'replay/Test').rglob('plan.json'))
        if len(plans) != 1:
            raise ValueError('Retained original episode lacks a unique plan')
        plan = inputs.json(plans[0])
        if (audit['status'] != 'complete' or plan.get('task_failed', True)
                or not goals_complete(plan['goal']) or not coffee_events(audit)
                or not audit.get('final_states')
                or not goals_complete(audit['final_states'][-1]['goals'])
                or not all(step['success'] is True for step in audit['player_steps'])):
            raise ValueError('Retained original raw task or coffee evidence failed')
        index_path = inputs.capture(bundle / 'recording_index.jsonl')
        rows = [json.loads(line) for line in index_path.read_text().splitlines()]
        if len(rows) != len(audit['player_steps']):
            raise ValueError('Original index length differs')
        cache[bundle] = (rows, audit, sha(bundle / 'verification.json'))
    rows, audit, verification_sha = cache[bundle]
    decision = origin['decision']
    row, step, check = rows[decision - 1], audit['player_steps'][decision - 1], audit['executed_label_checks'][decision - 1]
    target = f"Action: {row['expert_action'].upper()} {row['expert_object']}"
    prompt = inputs.capture(checked_path(bundle, row['prompt']), row['prompt_sha256'])
    if (origin['verification_sha256'] != verification_sha
            or origin['prompt_sha256'] != row['prompt_sha256']
            or origin['image_sha256'] != row['image_sha256']
            or len(sample['image']) != len(row['image_sha256'])
            or row['decision'] != decision or step['index'] != decision or check['index'] != decision
            or row['action_success'] is not True or step['success'] is not True
            or check['response'] != target or check['allowed'] is not True or check['parser_error'] is not None
            or row['expert_action'].lower() != step['action'].lower()
            or row['expert_object'] != step['object_type']
            or sample['conversations'] != [
                {'from': 'human', 'value': '<image>\n' * len(sample['image']) + prompt.read_text()},
                {'from': 'gpt', 'value': target}]):
        raise ValueError('Retained original prompt/action evidence differs')
    for relative, digest in zip(row['images_previous_then_current'], row['image_sha256']):
        _image(inputs, checked_path(bundle, relative), digest)


def prepare_dataset(destination: Path, clean_collection: Path,
                    original_dataset: Path = ORIGINAL, dirty_dataset: Path = DIRTY):
    destination, clean_collection = Path(destination).resolve(), Path(clean_collection).resolve()
    original_dataset, dirty_dataset = Path(original_dataset).resolve(), Path(dirty_dataset).resolve()
    if destination.exists() and any(destination.iterdir()):
        raise ValueError('Refusing to overwrite an existing dataset')
    destination.mkdir(parents=True, exist_ok=True)
    inputs = Inputs()
    clean_dataset = clean_collection / 'dataset'
    clean_files = sorted((clean_dataset / 'episodes').glob('*.json'))
    dirty_files = sorted((dirty_dataset / 'episodes').glob('*.json'))
    if len(clean_files) != 4 or len(dirty_files) != 6:
        raise ValueError('Expected exactly four clean and six dirty recovery exports')
    for optional in ['collection_plan.json', 'status.json', 'dataset/summary.json']:
        path = clean_collection / optional
        if path.exists():
            value = inputs.json(path)
            if optional == 'status.json' and value.get('state') != 'completed':
                raise ValueError('Clean recovery collection is not complete')
    clean = [_recovery_export(path, clean_dataset, 'empty', inputs) for path in clean_files]
    dirty = [_recovery_export(path, dirty_dataset, 'Mug(d)', inputs) for path in dirty_files]
    key = lambda item: (item[0]['scene'], item[0]['case'], item[0]['id'])
    clean.sort(key=key); dirty.sort(key=key)
    if ({episode['scene'] for episode, _ in clean} != TRAIN_SCENES
            or any(episode['case'] != 'empty_drink' for episode, _ in clean)):
        raise ValueError('Clean recovery starts differ from the fixed four-scene plan')
    clean_selected = [row for _, window in clean for row in window]
    dirty_selected = round_robin([window for _, window in dirty], len(clean_selected))
    counts = {}; original_cache = {}
    for split, expected in [('train', 450), ('validation', 96), ('development_test', 90)]:
        sample_path, origin_path = [original_dataset / f'{split}{suffix}.json' for suffix in ['', '_provenance']]
        samples, origins = inputs.json(sample_path), inputs.json(origin_path)
        if len(samples) != expected or len(origins) != expected:
            raise ValueError('Original dataset split counts differ')
        for sample, origin in zip(samples, origins):
            if origin['split'] != split or (split == 'train' and origin['scene'] not in TRAIN_SCENES):
                raise ValueError('Original split provenance differs')
            _original_sample(sample, origin, inputs, original_cache)
            _copy_images(sample, origin, original_dataset, destination, inputs)
        if split == 'train':
            samples, origins = copy.deepcopy(samples), copy.deepcopy(origins)
            for origin in origins:
                origin['training_source'] = 'original'
            for group, rows in [('clean_recovery_window', clean_selected), ('dirty_recovery_window', dirty_selected)]:
                for row in rows:
                    _copy_images(row['sample'], row['provenance'], row['dataset'], destination, inputs)
                    samples.append(copy.deepcopy(row['sample']))
                    origins.append(dict(row['provenance'], training_source=group))
            write(destination / 'train.json', samples)
            write(destination / 'train_provenance.json', origins)
        else:
            # Preserve validation/development records and provenance byte for byte.
            shutil.copyfile(sample_path, destination / sample_path.name)
            shutil.copyfile(origin_path, destination / origin_path.name)
        counts[split] = len(samples)
    describe = lambda rows: [dict(episode_id=row['provenance']['episode_id'],
        scene=row['provenance']['scene'], case=row['provenance']['case'],
        decision=row['step']['index']) for row in rows]
    selection = dict(window_limit=WINDOW, cutoff='first physically verified coffee DRINK inclusive',
        full_histories_and_images_preserved=True, relabeled_actions=0,
        rule='all clean windows; equally many dirty targets, round-robin sorted(scene,case,id)',
        clean=describe(clean_selected), dirty=describe(dirty_selected),
        dirty_pool=sum(len(window) for _, window in dirty))
    inputs.verify()
    result = dict(counts=counts, clean_targets=len(clean_selected), dirty_targets=len(dirty_selected),
        preserved_inputs=inputs.hashes, selection=selection)
    write(destination / 'summary.json', result)
    return result
