"""Inspect saved curriculum decisions and labels offline. Never rescore a task."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
from zipfile import ZipFile, ZIP_DEFLATED

from coffee_brew_guard import BrewGuard, COFFEE_TASKS
from coffee_takeover_teacher import verified_progress
from coffee_training_common import now, read, sha, write
from diagnose_coffee_policy import history_text


ARMS = ('current_adapter', 'takeover_candidate')
REVIEW = {('original_16', ARMS[0]): (24, 26),
          ('original_16', ARMS[1]): (32, 45, 46),
          ('extra_dirty_19', ARMS[0]): (40,),
          ('extra_dirty_19', ARMS[1]): (26, 45, 46, 61)}


def require(condition, where):
    if not condition:
        raise ValueError(f'Inconsistent evidence at {where}')


def mug(state):
    (obj,) = [o for o in state['objects'] if o['objectType'] == 'Mug']
    return obj


def training(dataset):
    samples = read(dataset / 'train.json')
    origins = read(dataset / 'train_provenance.json')
    counts = defaultdict(Counter)
    ready, immediate, rejected = [], [], []
    audits = {}
    for i, (sample, origin) in enumerate(zip(samples, origins, strict=True)):
        source = Path(origin['source_bundle'])
        mode = Path(origin['prompt']).parts[0]
        require(mode in ('replay', 'live') and origin['split'] == 'train', i)
        path = source / mode / 'audit.json'
        if path not in audits:
            audit = read(path)
            audits[path] = audit['player_steps' if mode == 'replay' else 'steps']
        history = audits[path][:origin['decision']]
        step = history.pop()
        human, answer = sample['conversations']
        prompt = human['value'].removeprefix('<image>\n' * len(sample['image']))
        require(hashlib.sha256(prompt.encode()).hexdigest() == origin['prompt_sha256'], i)
        require(answer['value'] == f"Action: {step['action'].upper()} {step['object_type']}"
                and step['success'] is True and step['index'] == origin['decision'], i)
        task = prompt.rsplit('Your task is: ', 1)[-1].splitlines()[0]
        require(task in COFFEE_TASKS, i)
        actual = history_text(prompt.rsplit('SECTION: YOUR TASK', 1)[-1])
        failures = len(re.findall(r'^\s*\d+\.\s+\S+\s+\S+\s+Failure\b', actual, re.M | re.I))
        require(failures == sum(s['success'] is False for s in history), i)
        counts[origin['training_source']][failures] += 1
        before = step['before']
        obj = mug(before)
        drank = verified_progress(history).coffee_consumed
        washed = any(mug(s['before'])['isDirty'] is True and mug(s['after'])['isDirty'] is False
                     for s in history)
        row = dict(index=i, episode=origin['episode_id'], decision=origin['decision'],
                   target=answer['value'], previously_washed=washed, coffee_consumed=drank)
        if (obj['isPickedUp'] and obj['isDirty'] is False
                and obj['isFilledWithLiquid'] is False and not drank):
            ready.append(row)
        if (history and history[-1]['action'] == 'put' and history[-1]['object_type'] == 'CoffeeMachine'
                and history[-1]['success'] is False and 'not visible' in (history[-1].get('error') or '')):
            immediate.append(row)
        guard = BrewGuard()
        for s in history:
            guard.observe(s['action'], s['object_type'], s['success'], s.get('error'))
        held = [dict(object_type=h['objectType']) for h in before['inventory']]
        state = dict(inventory_known=True, hand_available=not held, held_objects=held)
        if (step['action'] == 'put' and not held) or guard.rejection(
                task, step['action'], step['object_type'], state):
            rejected.append(row)
    return dict(total=len(samples), failures_by_source=counts, ready_to_brew=ready,
                immediate_machine_visibility=immediate, blocked_labels=rejected,
                audit_sha256={str(path): sha(path) for path in audits})


def receipt(arm, prompt, images, response):
    return arm, prompt, tuple(images), response


def rollouts(evaluation, archive):
    comparison = read(evaluation / 'comparison.json')
    events = Counter(receipt(e['arm'], e['prompt_sha256'], e['images_previous_then_current_sha256'],
                             e['response']) for e in map(json.loads,
                    (evaluation / 'inference_events.jsonl').read_text().splitlines()))
    total = sum(events.values())
    summary, selected, conflicts = [], [], []
    for task in comparison['tasks']:
        episode = task['episode']
        signatures = []
        for arm in ARMS:
            path = Path(task[arm]['plan'])
            plan = read(path)
            require(plan['task_description'] in COFFEE_TASKS, path)
            steps = plan['steps']
            signatures.append([(s['action'], s['object'], s['action_success']) for s in steps])
            guard = BrewGuard()
            feedback = [path.parent / 'state_feedback' / f'decision_{i:04d}'
                        for i in range(1, len(steps) + 1)]
            states = [read(f.with_suffix('.json')) for f in feedback]
            hits = dict(empty_put=[], interrupted_brew=[])
            for i, (s, prefix, f) in enumerate(zip(steps, feedback, states, strict=True)):
                n = i + 1
                prompt = prefix.with_suffix('.txt')
                images = [path.parent / Path(f[k]).name for k in ('previous_image','current_image') if f[k]]
                key = receipt(arm, sha(prompt), map(sha, images), s['model_response'])
                require(key[1] == f['prompt_sha256'] and events[key] > 0, prefix)
                events[key] -= 1
                error = states[n]['last_failure'] if n < len(steps) else None
                row = f['state']
                if s['action'] == 'put' and row['inventory_known'] and row['hand_available'] is True:
                    hits['empty_put'].append(n)
                    if s['action_success']:
                        require(n < len(steps) and states[n]['state']['held_objects'] == [], prefix)
                        conflicts.append(dict(episode=episode, arm=arm, decision=n, target=s['object']))
                if guard.rejection(plan['task_description'], s['action'], s['object'], row):
                    hits['interrupted_brew'].append(n)
                guard.observe(s['action'], s['object'], s['action_success'], error)
                if n in REVIEW.get((episode, arm), ()):
                    folder = f'{episode}/{arm}/decision_{n:04d}/'
                    for file in [prompt, *images]:
                        archive.write(file, folder + file.name)
                    selected.append(dict(folder=folder, previous_failure=f['last_failure'],
                        failures_before=sum(t['action_success'] is False for t in steps[:i]),
                        prompt_sha256=key[1], image_sha256=key[2], response=key[3],
                        recorded_success=s['action_success'], held=row['held_objects']))
            summary.append(dict(episode=episode, arm=arm, plan=str(path), plan_sha256=sha(path),
                verified_full_success=task[arm]['verified_full_success'], **hits))
        divergence = next((i for i, (a, b) in enumerate(zip(*signatures), 1) if a != b), None)
        for record in summary[-2:]:
            record['first_action_or_result_difference'] = divergence
    require(not any(events.values()), 'remaining inference receipts')
    archive.writestr('index.json', json.dumps(selected, indent=2))
    return dict(verified_receipts=total, traces=summary, empty_successes=conflicts, selected=selected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('training_root', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    root = args.training_root.resolve()
    data = training(root / 'dataset')
    args.output.mkdir(parents=True, exist_ok=False)
    review = args.output / 'decisions.zip'
    with ZipFile(review, 'x', compression=ZIP_DEFLATED) as archive:
        runs = rollouts(root / 'evaluation', archive)
    with ZipFile(review) as archive:
        require(archive.testzip() is None, review)
    inputs = [root / name for name in ('dataset/train.json', 'dataset/train_provenance.json',
              'evaluation/inference_events.jsonl', 'evaluation/comparison.json')]
    inputs.extend([Path(__file__), Path(__file__).with_name('coffee_brew_guard.py'),
                   Path(__file__).with_name('coffee_action_patch.py')])
    write(args.output / 'audit.json', dict(created=now(), training=data, evaluation=runs,
        scope='Independent checks of historical decisions. Later decisions after a hit are observational only.',
        input_sha256={str(p): sha(p) for p in inputs}, review_sha256=sha(review)))
    print('Training', data['failures_by_source'], 'labels blocked', len(data['blocked_labels']))
    print('Clean empty', len(data['ready_to_brew']), 'washed', sum(r['previously_washed']
        for r in data['ready_to_brew']), 'visibility cases', len(data['immediate_machine_visibility']))
    print('Receipts', runs['verified_receipts'], 'empty successes', runs['empty_successes'])
    for row in runs['traces']:
        if row['empty_put'] or row['interrupted_brew']:
            print(row['episode'], row['arm'], row['empty_put'], row['interrupted_brew'])


if __name__ == '__main__':
    main()
