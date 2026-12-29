#!/usr/bin/env python3
"""Strict action-only export of independently replayed coffee demonstrations."""
import hashlib
import json
from pathlib import Path
import shutil

from run_coffee_teacher_repair import validate_recording


def read(path):
    return json.loads(Path(path).read_text())


def write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(data, indent=2) + '\n')
    temporary.replace(path)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def checked_path(root, relative):
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError(f'Invalid evidence path: {relative}')
    return path


def validate_splits(splits):
    seen = set()
    for split in ('train', 'validation', 'development_test'):
        scenes = splits[split]
        if not scenes or len(set(scenes)) != len(scenes) or seen.intersection(scenes):
            raise ValueError('Scene partitions must be nonempty and disjoint')
        seen.update(scenes)


def accepted_episode(bundle):
    verification = read(bundle / 'verification.json')
    summary = verification['summary']
    if not (summary['ready_for_recording'] and verification['source_unchanged']
            and verification['external_unchanged']):
        raise ValueError('Episode did not pass independent replay and integrity checks')
    for phase in ('generate', 'repair', 'replay'):
        item = summary[phase]
        if not (item['status'] == 'complete' and item['full_task_pass']
                and item['verified_coffee_events']):
            raise ValueError(f'Incomplete teacher evidence: {phase}')
    replay = summary['replay']
    if not (replay['all_replay_actions_successful'] and replay['model_action_labels_valid']
            and not replay['missing_images']):
        raise ValueError('Failed action, invalid label, or missing replay image')
    native = list((bundle / 'generate/dataset').glob('*/plan.json'))
    if len(native) != 1:
        raise ValueError('Missing unique original teacher plan')
    original_count = len(read(native[0])['steps'])
    if (original_count <= 0 or verification['original_reference_steps'] != original_count
            or replay['steps'] > max(15, int(original_count * 1.5))):
        raise ValueError('Replay exceeds original native action budget')
    return verification


def export_episode(bundle, output, episode, splits):
    """Export only exact recorded inputs; privileged audit state stays in provenance."""
    validate_splits(splits)
    bundle, output = Path(bundle).resolve(), Path(output).resolve()
    verification = accepted_episode(bundle)
    if (verification['scene'] != episode['scene'] or verification['condition'] != episode['condition']
            or verification['parent_random_seed'] != episode['seed']
            or episode['scene'] not in splits[episode['split']]):
        raise ValueError('Episode does not match the fixed collection plan')
    evidence = validate_recording(bundle)
    rows = [json.loads(line) for line in (bundle / 'recording_index.jsonl').read_text().splitlines()]
    checks = read(bundle / 'replay/audit.json')['executed_label_checks']
    if not rows or len(rows) != len(checks) or evidence['decisions'] != len(rows):
        raise ValueError('Decision and executed-label counts differ')
    samples, provenance = [], []
    for index, (row, check) in enumerate(zip(rows, checks), 1):
        target = f"Action: {row['expert_action'].upper()} {row['expert_object']}"
        if (row['decision'] != index or row['action_success'] is not True
                or check['index'] != index or check['response'] != target
                or check['allowed'] is not True or check['parser_error'] is not None
                or check['parsed_action'] != row['expert_action'].upper()
                or check['parsed_target'] != row['expert_object']):
            raise ValueError(f'Unverified supervised target at decision {index}')
        prompt = checked_path(bundle, row['prompt'])
        if sha(prompt) != row['prompt_sha256']:
            raise ValueError('Prompt hash differs from recording')
        images = row['images_previous_then_current']
        hashes = row['image_sha256']
        if len(images) != (1 if index == 1 else 2) or len(hashes) != len(images):
            raise ValueError('Incorrect previous/current image sequence')
        paths = []
        for relative, expected in zip(images, hashes):
            source = checked_path(bundle, relative)
            if sha(source) != expected or source.read_bytes()[:8] != b'\x89PNG\r\n\x1a\n':
                raise ValueError('Invalid or modified recorded image')
            destination = output / 'images' / f'{expected}.png'
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists():
                if sha(destination) != expected:
                    raise ValueError('Corrupt exported image')
            else:
                shutil.copyfile(source, destination)
            paths.append(str(destination.relative_to(output)))
        text = prompt.read_text()
        if '<image>' in text or '<video>' in text:
            raise ValueError('Unexpected media token in original prompt')
        samples.append({'image': paths, 'conversations': [
            {'from': 'human', 'value': '<image>\n' * len(paths) + text},
            {'from': 'gpt', 'value': target}]})
        provenance.append({'episode_id': episode['id'], 'scene': episode['scene'],
            'condition': episode['condition'], 'split': episode['split'],
            'parent_seed': episode['seed'], 'decision': index, 'source_bundle': str(bundle),
            'prompt': row['prompt'], 'prompt_sha256': row['prompt_sha256'],
            'image_sha256': hashes, 'verification_sha256': sha(bundle / 'verification.json')})
    write(output / 'episodes' / (episode['id'] + '.json'),
          {'episode': episode, 'samples': samples, 'provenance': provenance})
    return {'decisions': len(samples), 'episode_id': episode['id']}


def assemble(output, splits):
    """Rebuild split files from complete, validated per-episode exports."""
    output = Path(output)
    validate_splits(splits)
    counts = {}
    for split, scenes in splits.items():
        samples, provenance, episodes = [], [], []
        for path in sorted((output / 'episodes').glob('*.json')):
            data = read(path)
            episode = data['episode']
            if episode['scene'] not in splits[episode['split']]:
                raise ValueError('Scene split leakage in exported episode')
            if episode['split'] == split:
                episodes.append(episode['id'])
                samples.extend(data['samples'])
                provenance.extend(data['provenance'])
        write(output / f'{split}.json', samples)
        write(output / f'{split}_provenance.json', provenance)
        counts[split] = {'episodes': len(episodes), 'decisions': len(samples), 'scene_partition': scenes}
    write(output / 'dataset_summary.json', counts)
    return counts
