#!/usr/bin/env python3
"""Audit the fixed coffee comparison and test a drink-history cue on saved inputs only."""
import argparse
from collections import Counter
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import traceback

from coffee_training_common import PROJECT, now, read, sha, write
from verify_coffee_teacher import coffee_events

RESULTS = PROJECT / 'results'
RUN = RESULTS / 'coffee_compound_training_20261228T224812+0100'
REPORT = PROJECT / 'reports/coffee_progress_diagnosis_2026-12-29.md'
ARMS = ('current_adapter', 'takeover_candidate')
NAMES = dict(zip(ARMS, ('Retained', 'Fine-tuned')))
WEIGHTS = ('9af20b5e1550d75964f6174f7e47fc1b70eddc0aa6b6333ff429dc9c88ef8813',
           '0f87160e80242e28f89376ea20e8aed7391901afed0cb15bdd967894b9849995')
PINS = {
    'experiment_plan.json': '69ce67089b0dda2647aefbd05684eb862b6704f77d9526d24af3b3ef16cef5eb',
    'manifest.json': '2651f03d324a517fc6d73f3ed54e6220fc214cb06dda5109a07c4379bb7f3fc5',
    'outcome.json': 'ec69a965c2b4e8591be120ad2741498c9df10686e3e750e67aec3ffd74e44757',
    'evaluation/comparison.json': 'd89a905b2346399d77389608ff58e79e25c8a3fb5ab56969b1f58d6eb37b3cb7',
    'evaluation/inference_events.jsonl': 'b8811e7db7253fb7c05853ec926b0fa1dfcf42753da41daecd771b87a8f99325',
    'dataset/train.json': '122a7b6f5fd51f2bb275516e8b3425f2a84581b43cf0ae195687e2beb7c15829',
    'dataset/train_provenance.json': '59bb14801a0e7ab5da4dca68a3272e70ff6ae0b29d120d798701517eb4cd1b9c',
    'checkpoint_verified.json': 'e88aef182dd20322148289f99aabe3b8d7e1dcc91763b992d1eae443c33b32e1',
}
WASH = [('toggle_on', 'Faucet', True), ('clean', 'Mug', True), ('toggle_off', 'Faucet', True),
        ('put', 'CounterTop', True), ('find', 'Mug', True), ('pickup', 'Mug', True)]
VARIANTS = ('original', 'yes', 'no')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def file_digest(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b''):
            value.update(chunk)
    return value.hexdigest()


def history(prompt):
    # The static examples contain other DRINKs. Only count the current episode.
    require(prompt.count('<<CACHE_BOUNDARY>>') == 1, 'Expected one actual task boundary')
    dynamic = prompt.split('<<CACHE_BOUNDARY>>')[1]
    region = dynamic.partition('HISTORY OF ATTEMPTED ACTIONS:')[2].partition('SUGGESTED PLAN SEQUENCE')[0]
    matches = re.findall(r'(?m)^\s*(\d+)\.\s+([A-Za-z_]+)\s+(\w+)\s+(Success|Failure)\b', region)
    require([int(row[0]) for row in matches] == list(range(len(matches))), 'History order changed')
    return [(verb.lower(), target, result == 'Success') for _, verb, target, result in matches]


def drink_flag(actions):
    return 'yes' if ('drink', 'Mug', True) in actions else 'no'


def with_flag(prompt, variant):
    require(variant in VARIANTS, 'Unplanned cue')
    if variant == 'original':
        return prompt
    return prompt + '\nSuccessful DRINK Mug in this episode: ' + variant


def route(answer):
    match = re.fullmatch(r'Action: (\w+) (\w+)', answer)
    if not match:
        return 'other'
    action, target = match.groups()
    if action == 'FIND' and target == 'CoffeeMachine':
        return 'find_machine'
    if action == 'PUT' and target == 'CoffeeMachine':
        return 'put_machine'
    if action in ('FIND', 'OPEN', 'PUT') and target in ('Cabinet', 'Fridge'):
        return 'storage'
    return 'other'


def training_coverage(folder):
    samples = read(folder / 'train.json')
    origins = read(folder / 'train_provenance.json')
    require(len(samples) == len(origins), 'Mismatched training provenance')
    counts, egg, detail, rejected = Counter(), Counter(), [], []
    for sample, origin in zip(samples, origins):
        prompt, response = (m['value'] for m in sample['conversations'])
        h = history(prompt)
        if h[-1:] == [('pickup', 'Egg', True)] and '\nHolding: Egg\n' in prompt:
            egg[response] += 1
        if h[-2:] == [('find','SinkBasin',True), ('put','CoffeeMachine',False)] and drink_flag(h)=='no':
            rejected.append(dict(episode=origin['episode_id'],decision=origin['decision'],
                                 dirty_rejections=h.count(('toggle_on','CoffeeMachine',False)),
                                 response=response))
        if h[-6:] != WASH:
            continue
        require('\nHolding: Mug\n' in prompt, 'Expected held mug')
        flag = drink_flag(h)
        counts[flag + '/' + route(response)] += 1
        detail.append(dict(episode=origin['episode_id'], scene=origin['scene'], decision=origin['decision'],
                           drink=flag, failed_drinks=h.count(('drink','Mug',False)),
                           failed_machine_starts=h.count(('toggle_on','CoffeeMachine',False)),
                           response=response))
    return dict(total=len(samples),wash_rows=detail,sink_then_rejected_machine=rejected,distribution=dict(counts),egg_pickup_targets=dict(egg))


def rgb_hash(path):
    from PIL import Image
    with Image.open(path) as image:
        require(image.size == (1024, 1024), 'Unexpected frame resolution')
        return hashlib.sha256(image.convert('RGB').tobytes()).hexdigest()


def collect(root):
    files = {}

    def capture(p, expected=None):
        value = sha(p)
        require(expected is None or value == expected, f'Input changed at {p}')
        files[str(p)] = value
        return value

    for name, value in PINS.items():
        capture(RUN / name, value)
    # The workspace evaluator has a different summary schema. Use the same
    # frozen evaluator as the original run for both verification and prediction.
    path = RUN / 'source/evaluate_coffee_qlora.py'
    capture(path, read(RUN/'manifest.json')['sources'][str(path)])
    spec = importlib.util.spec_from_file_location('archived_coffee_evaluator',path)
    core = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(core)
    exp = read(RUN / 'experiment_plan.json')
    for arm, expected in zip(ARMS, WEIGHTS):
        path = Path(exp['evaluation']['adapter_paths'][arm])
        capture(path / 'adapter_model.safetensors', expected)
        capture(path / 'adapter_config.json')
    checkpoint = read(RUN / 'checkpoint_verified.json')
    require(checkpoint['revision'] == exp['model_revision'], 'Checkpoint revision mismatch')
    for name, item in checkpoint['files'].items():
        files[str(RUN / 'checkpoint' / name)] = item['sha256']
    for p in (RUN / 'checkpoint').iterdir():
        if p.is_file() and p.suffix in ('.json', '.txt'):
            capture(p)
    ev = RUN / 'evaluation'
    events = [json.loads(line) for line in (ev/'inference_events.jsonl').read_text().splitlines()]
    pos = 0
    cases, traces, inputs = [], {}, {}
    blank = 0
    comparison = read(ev / 'comparison.json')
    require(comparison['state']=='completed' and len(comparison['tasks']) == 9, 'Incomplete comparison')
    for n, row in enumerate(comparison['tasks']):
        episode = row['episode']
        for arm in core.evaluation_order(ARMS, n):
            name = episode + '_' + arm
            job = ev / name
            require(core.summarize(job, row['task_name']) == row[arm], 'Recorded goals or coffee differ')
            audit = read(job / 'audit.json')
            capture(job / 'audit.json')
            path = Path(row[arm]['plan'])
            capture(path)
            steps = read(path)['steps']
            executed = []
            traces[name] = []
            for index, step in enumerate(steps, 1):
                f = path.parent / f'state_feedback/decision_{index:04d}.json'
                capture(f)
                info = read(f)
                prompt_path = f.with_suffix('.txt')
                prompt = prompt_path.read_text()
                prompt_hash = capture(prompt_path, info['prompt_sha256'])
                images = [path.parent / Path(info[k]).name for k in ('previous_image','current_image') if info[k]]
                hashes = [capture(p) for p in images]
                event = events[pos]
                pos += 1
                require(event['arm'] == arm and event['prompt_sha256'] == prompt_hash == digest(prompt)
                        and event['images_previous_then_current_sha256'] == hashes
                        and event['response'] == step['model_response']
                        and hashes[-1] == capture(path.parent / step['image_filename']), 'Ordered request mismatch')
                h = history(prompt)
                require(h == executed, f'History or outcome differs at {name} decision {index}')
                dynamic = prompt.split('<<CACHE_BOUNDARY>>')[1]
                if index > 1:
                    plan_marker = 'SUGGESTED PLAN SEQUENCE (from your previous response):'
                    memory_marker = 'MEMORY FROM PREVIOUS STEP:'
                    require(plan_marker in dynamic and memory_marker in dynamic, 'Missing memory fields')
                    blank += int(not dynamic.split(plan_marker)[1].split('NOTE: This was YOUR proposed plan')[0].strip()
                                 and not dynamic.split(memory_marker)[1].split('SECTION: VERIFIED CURRENT STATE')[0].strip())
                held = [item['object_type'] for item in info['state']['held_objects']]
                traces[name].append(dict(step=index, prompt=prompt_hash, images=hashes, held=held,
                                         failure_from_previous=info['last_failure'], response=event['response'],
                                         success=step['action_success']))
                if h[-6:] == WASH:
                    require(held == ['Mug'] and len(images) == 2 and '\nHolding: Mug\n' in dynamic,
                            'Post-wash pickup evidence missing')
                    pixels = [rgb_hash(p) for p in images]
                    # Two PNGs can encode the same pixels. Keep occurrence-level provenance.
                    key = digest(json.dumps([prompt_hash, pixels]))
                    inputs.setdefault(key, dict(prompt=str(prompt_path), images=list(map(str, images)),
                                                prompt_sha256=prompt_hash, rgb_sha256=pixels,
                                                truth=drink_flag(h)))
                    outside = prompt.rsplit('HISTORY OF ATTEMPTED ACTIONS:',1)[0] + prompt.rsplit(plan_marker,1)[1]
                    cases.append(dict(episode=episode, arm=arm, decision=index, key=key, pixels=pixels,
                                      nonhistory_sha256=digest(outside), truth=drink_flag(h),
                                      historical=event['response'], successful_action=step['action_success'],
                                      failed_drinks=h.count(('drink','Mug',False)),
                                      failed_machine_starts=h.count(('toggle_on','CoffeeMachine',False))))
                executed.append((step['action'],step['object'],step['action_success']))
            require(executed.count(('drink','Mug',True)) == len(coffee_events(audit)),
                    'Successful drink count differs from audited coffee consumption')
    require(pos == len(events) == 903 and len(cases) == 20, 'Unexpected scope')
    pairs = prepare_pairs(cases, inputs)
    trials = schedule(inputs, pairs)
    divergences = {}
    for task in ('original_16', 'extra_dirty_19', 'heldout_dirty_2'):
        a,b = [traces[task+'_'+arm] for arm in ARMS]
        i = next(i for i,(l,r) in enumerate(zip(a,b)) if l['response'] != r['response'])
        divergences[task] = dict(index=i+1, inputs_identical_through_split=all(
            l['prompt']==r['prompt'] and l['images']==r['images'] for l,r in zip(a[:i+1],b[:i+1])),
            retained=a[i]['response'], candidate=b[i]['response'])
    retained = Path(exp['parent_experiment']) / 'dataset'
    for name in ('train.json','train_provenance.json'):
        capture(retained / name)
    evidence = dict(verified_requests=pos, empty_plan_and_memory=blank, followup_prompts=pos-18,
                    training=training_coverage(RUN/'dataset'), retained_training=training_coverage(retained),
                    image_control_pairs=pairs, first_divergence=divergences)
    write(root / 'traces.json', traces)
    write(root / 'evidence.json', evidence)
    write(root / 'plan.json', dict(cases=cases, inputs=inputs, pairs=pairs, variants=VARIANTS, arms=ARMS,
          trials=trials, prediction_count=len(trials), source=str(RUN), no_simulation=True,
          scope='Only saved-input choices. The opposite cue is a counterfactual diagnostic control.'))
    for p in (root/'plan.json',root/'evidence.json',root/'traces.json'):
        capture(p)
        p.chmod(0o444)
    return files


def prepare_pairs(cases, inputs):
    from PIL import Image
    import numpy as np
    pairs = []
    # Within-run contrasts plus a contrast between dirty/empty starts of the
    # primary kitchen. No image, observation or history enters a simulator.
    for scene, arm, left, right in [
            (19, ARMS[0], ('extra_dirty_19',39), ('extra_dirty_19',57)),
            (2, ARMS[1], ('heldout_dirty_2',29), ('heldout_dirty_2',46)),
            (28, ARMS[1], ('original_16',27), ('original_17',31))]:
        a,b = [next(c for c in cases if (c['episode'],c['decision']) == key and c['arm']==arm)
               for key in (left,right)]
        require((a['truth'],b['truth'])==('no','yes') and a['nonhistory_sha256']==b['nonhistory_sha256'],
                'Image controls require matched text outside the actual history')
        frames = []
        for x,y in zip(inputs[a['key']]['images'],inputs[b['key']]['images']):
            with Image.open(x) as first, Image.open(y) as second:
                diff = np.abs(np.asarray(first.convert('RGB'),dtype=np.int16) -
                              np.asarray(second.convert('RGB'),dtype=np.int16))
            frames.append(dict(changed_pixels=int(np.any(diff!=0,axis=2).sum()),
                               mean_absolute_rgb=float(diff.mean()), max_change=int(diff.max())))
        pairs.append(dict(kitchen=scene, arm=arm, before=a['key'], after=b['key'], differences=frames))
    return pairs


def schedule(inputs, pairs):
    # First reproduce the archived actions. Compare both values of the
    # same binary cue on identical inputs, including a contrary control.
    trials = [(key,key,arm,variant) for variant in VARIANTS for arm in ARMS for key in inputs]
    for pair in pairs:
        for arm in ARMS:
            trials.extend([(pair['before'],pair['after'],arm,'original'),
                           (pair['after'],pair['before'],arm,'original')])
    return list(dict.fromkeys(trials))


def summarize(plan, results):
    expected = [tuple(row) for row in plan['trials']]
    require([tuple(r['trial']) for r in results]==expected
            and len(expected)==len(set(expected))==plan['prediction_count'], 'Incomplete diagnostic')
    answers = {tuple(r['trial']): r['answer'] for r in results}
    reproduced = sum(answers[c['key'],c['key'],c['arm'],'original']==c['historical']
                     for c in plan['cases'])
    require(reproduced == len(plan['cases']), 'Original model choices did not reproduce')
    rows = []
    for key, item in plan['inputs'].items():
        for arm in ARMS:
            flag = item['truth']
            rows.append(dict(key=key, arm=arm, drink=flag, original=answers[key,key,arm,'original'],
                             truthful=answers[key,key,arm,flag],
                             contrary=answers[key,key,arm,'no' if flag=='yes' else 'yes']))
    swaps = []
    for pair in plan['pairs']:
        x,y = pair['before'],pair['after']
        for arm in ARMS:
            swaps.append(dict(kitchen=pair['kitchen'],arm=arm,
                before_text_before_images=answers[x,x,arm,'original'],
                before_text_after_images=answers[x,y,arm,'original'],
                after_text_before_images=answers[y,x,arm,'original'],
                after_text_after_images=answers[y,y,arm,'original']))
    return dict(reproduced=reproduced, unique_inputs=len(plan['inputs']), predictions=len(results),
                task_success_measured=False, choices=rows, swaps=swaps)


def description(root, status, plan, evidence):
    lines = ['# Why does Qwen sometimes store the mug before drinking?', '',
             f"**{status['state']}** · {status['phase']} · {status['updated_berlin']}", '',
             '## Findings from the 18 recorded runs', '',
             'The original task asks the agent to drink coffee, then wash and store the mug. '
             'After a dirty-mug rejection the agent also has to wash **before** brewing. '
             'The last six actions can look the same in both situations.', '',
             'The prompts and ordered images matched all 903 recorded inference requests. '
             'The first decision in each of the 18 runs used one image. Later decisions used two. '
             'All 885 prompts after the first step carried the correct action and outcome sequence. '
             'Their memory and proposed plan fields were empty. The interface generates a single action. '
             'The verified state shows the held object and hand availability but no coffee completion field. '
             'The history retains the failed drink. This rules out missing history in the recorded requests.', '',
             '| Kitchen | Evidence from the official runs |',
             '| --- | --- |',
             '| 28, dirty mug | Same inputs through decision 11. After the failed drink and dirty machine rejection, '
             'the fine-tuned model returned to the machine before washing and was rejected again. '
             'It washed, picked up the mug and chose OPEN Cabinet at 27. It stored the mug at 28 '
             'and again at 50 without drinking. The retained model took the mug to the fridge. '
             'Both eventually looped on an unavailable salt shaker. |',
             '| 19, dirty mug | Same inputs through decision 7, with Egg in hand. The retained model chose '
             'FIND Fridge. The new one chose FIND SinkBasin and put the egg there. A soap bottle blocked '
             'the faucet at 12 and the egg blocked it at 26. Two egg placements into a cabinet failed. '
             'It drank at 66 versus 45 for the retained model. The step limit stopped it at 75 with the mug unstored. |',
             '| 2, dirty mug | The fine-tuned model returned to the machine at 29 and stored the mug after drinking. '
             'Frames already differed before the first action divergence, so this gain cannot be attributed solely to the weights. |',
             '| 16, prefilled | Both versions drank at 3 and again at 29, then passed. This is the opposite '
             'error, repeating an already completed goal. |', '',
             '## Coverage of the decision after washing', '',
             'Counted every decision immediately following six successful actions in order, turning on the faucet, '
             'cleaning the mug, turning off the faucet, putting down the sponge, finding the mug and picking it up. '
             'Each occurrence is a decision, not an independent trial. The actual history determines whether a '
             'drink succeeded. We checked successful drink counts against the simulator coffee events.', '',
             '| Training set | Before drinking, machine targets | After drinking, storage targets |',
             '| --- | ---: | ---: |']
    for label, key in [('Retained, 496 examples','retained_training'),('Latest, 700 examples','training')]:
        counts = evidence[key]['distribution']
        lines.append(f"| {label} | {counts.get('no/find_machine',0)+counts.get('no/put_machine',0)} "
                     f"| {counts.get('yes/storage',0)} |")
    lines.extend(['', 'In the latest set only two pre-drink examples included a failed DRINK. Both had one '
                  'failed machine activation. None included the two failed activations at Kitchen 28 decision 27. '
                  'There were no premature storage labels among these examples. The earlier fork is also sparse. '
                  'All three examples after FIND SinkBasin and a rejected PUT CoffeeMachine with coffee outstanding '
                  'target FIND CoffeeMachine. None had a previous rejected machine activation. '
                  'This is evidence of limited coverage. It does not prove which feature the network used.', '',
                  'In the 20 matching simulator decisions, four of seven before drinking went toward storage. '
                  'Of the other three, one found the machine and two attempted placement while it was out of view. '
                  'After drinking, 11 of 13 went toward storage and two returned to the machine. '
                  'All eight training examples immediately after picking up an egg led to the fridge or counter.', '',
                  '## Fixed saved-input test', '',
                  f"Completed {status['done']} of {plan['prediction_count']} predictions. "
                  'All 20 decisions are included. One identical input occurs twice. Each adapter receives '
                  'each distinct input with its original prompt and with a final line giving the successful '
                  'DRINK Mug status. Both yes and no are tested. One agrees with the recorded history and the '
                  'other is a deliberately false control used only offline. No next action is supplied.', '',
                  'The image control exchanges the entire ordered pair of frames between pre- and post-drink '
                  'histories in the same kitchen. Text outside the history is identical within each pair. '
                  'Pixel differences below count pixels with any changed RGB channel out of 1,048,576.', '',
                  '| Kitchen | Previous frame | Current frame |', '| --- | ---: | ---: |'])
    for pair in plan['pairs']:
        x,y = pair['differences']
        lines.append(f"| {pair['kitchen']} | {x['changed_pixels']:,} | {y['changed_pixels']:,} |")
    if 'exception' in status:
        lines.extend(['', '**Diagnostic stopped**', '', status['exception'].strip().splitlines()[-1]])
    if status['state']=='completed':
        lines.extend(result_lines(plan, status['outcome']))
    lines.extend(['', 'This test measures the next proposed action only. It cannot establish full-task success. '
                  'No simulator reruns, training, default changes or automatic deployment.', '',
                  f"Evidence and the fixed input manifest are in `{root}`.", ''])
    return '\n'.join(lines)


def result_lines(plan, result):
    lines = ['', '## Results', '',
             f"All {result['reproduced']} recorded choices reproduced. The table counts distinct inputs per adapter. "
             'Before drinking, the measured choice is FIND CoffeeMachine. After drinking, the measured choice '
             'is a cabinet or fridge action. Neither measure certifies executability.', '',
             '| Adapter | Target | Original | True status | Opposite status |',
             '| --- | --- | ---: | ---: | ---: |']
    for arm in ARMS:
        for flag, target, label in [('no','find_machine','Find the machine'),('yes','storage','Storage')]:
            rows = [r for r in result['choices'] if r['arm']==arm and r['drink']==flag]
            scores = [sum(route(r[k])==target for r in rows) for k in ('original','truthful','contrary')]
            lines.append(f"| {NAMES[arm]} | {label} | " + ' | '.join(f'{v}/{len(rows)}' for v in scores) + ' |')
    lines.extend(['', '### Kitchen 28 before drinking', '',
                  '| Recorded history | Adapter tested | Original | True status | Opposite status |',
                  '| --- | --- | --- | --- | --- |'])
    for c in plan['cases']:
        if c['episode']!='original_16':
            continue
        for row in result['choices']:
            if row['key']==c['key']:
                text = ' | '.join(row[k].removeprefix('Action: ') for k in ('original','truthful','contrary'))
                lines.append(f"| {NAMES[c['arm']]} step {c['decision']} | {NAMES[row['arm']]} | {text} |")
    lines.extend(['', '### Separating earlier history from the images', '',
                  'The first two action columns keep the pre-drink history fixed. The last two keep the '
                  'post-drink history fixed. Each switches from the earlier to the later frame pair.', '',
                  '| Kitchen | Adapter | Before, early | Before, late | After, early | After, late |',
                  '| --- | --- | --- | --- | --- | --- |'])
    for row in result['swaps']:
        text = ' | '.join(row[k].removeprefix('Action: ') for k in (
            'before_text_before_images','before_text_after_images','after_text_before_images','after_text_after_images'))
        lines.append(f"| {row['kitchen']} | {NAMES[row['arm']]} | {text} |")
    same_cue = sum(row['truthful'] == row['contrary'] for row in result['choices'])
    changed_images = sum(
        row[f'{phase}_text_before_images'] != row[f'{phase}_text_after_images']
        for row in result['swaps'] for phase in ('before', 'after')
    )
    lines.extend(['', '### Sensitivity to the controls', '',
                  f"Opposite drink-status values produced the same exact action in "
                  f"{same_cue}/{len(result['choices'])} comparisons. Exchanging the frames "
                  f"while keeping the text fixed changed the action in "
                  f"{changed_images}/{2 * len(result['swaps'])} comparisons."])
    return lines


def persist(root, status, plan, evidence):
    status['updated_berlin'] = now()
    write(root / 'status.json', status)
    text = description(root, status, plan, evidence)
    for path in (root / 'report.md', REPORT):
        tmp = path.with_suffix('.md.tmp')
        tmp.write_text(text)
        tmp.replace(path)


def verify(root):
    for group in read(root / 'manifest.json').values():
        for path, expected in group.items():
            require(file_digest(path)==expected, f'Frozen diagnostic input changed at {path}')


def gpu_idle():
    require(not subprocess.check_output(['nvidia-smi','--query-compute-apps=pid',
            '--format=csv,noheader']).strip(), 'Another GPU job is active')


def run(root, fd):
    lock = RESULTS / 'coffee_recovery_curriculum.lock'
    require(os.path.samestat(os.fstat(fd),lock.stat()), 'Missing inherited job lock')
    fcntl.flock(fd,fcntl.LOCK_EX | fcntl.LOCK_NB)
    status = read(root/'status.json')
    require(status['state']=='prepared', 'Refusing to restart an attempted diagnostic')
    plan = read(root/'plan.json')
    evidence = read(root/'evidence.json')
    status.update(state='running',phase='checking inputs',pid=os.getpid(),started_berlin=now())
    try:
        persist(root,status,plan,evidence)
        verify(root)
        require(plan['trials']==[list(t) for t in schedule(plan['inputs'],plan['pairs'])],
                'Diagnostic schedule drift')
        gpu_idle()
        status.update(phase='loading adapters',preflight_passed=True)
        persist(root,status,plan,evidence)
        import torch
        from PIL import Image
        from coffee_training_common import generate_messages, load_processor
        from evaluate_coffee_qlora import activate_inference_arm, load_inference_adapters
        torch.set_num_threads(4)
        exp = read(RUN/'experiment_plan.json')
        model = load_inference_adapters(RUN,exp)
        processor = load_processor(RUN)
        originals = {(c['key'],c['arm']): c['historical'] for c in plan['cases']}
        output = root/'predictions.jsonl'
        with output.open('x') as stream:
            for trial in plan['trials']:
                key, frame_key, arm, variant = trial
                status['phase'] = ('image controls' if key!=frame_key else
                                   'original inputs' if variant=='original' else 'drink status controls')
                prompt = with_flag(Path(plan['inputs'][key]['prompt']).read_text(), variant)
                frames = plan['inputs'][frame_key]
                images = []
                for path in frames['images']:
                    with Image.open(path) as im:
                        images.append(im.convert('RGB'))
                require([hashlib.sha256(im.tobytes()).hexdigest() for im in images] == frames['rgb_sha256'],
                        'Frame order or pixels changed')
                message = dict(role='user',content=[dict(type='image',image=im) for im in images]+
                               [dict(type='text',text=prompt)])
                require(activate_inference_arm(model,arm,exp) is False, 'Unexpected adapter selection')
                answer = generate_messages(model,processor,[message])
                record = dict(trial=trial, prompt_sha256=digest(prompt), rgb_sha256=frames['rgb_sha256'],
                              answer=answer, recorded_berlin=now())
                stream.write(json.dumps(record)+'\n')
                stream.flush()
                status['done'] += 1
                if variant=='original' and key==frame_key and (key,arm) in originals:
                    require(answer==originals[key,arm], 'Archived action did not reproduce, stop before controls')
                persist(root,status,plan,evidence)
        status.update(phase='checking results')
        persist(root,status,plan,evidence)
        rows = [json.loads(line) for line in output.read_text().splitlines()]
        outcome = summarize(plan,rows)
        for row in rows:
            key,frame_key,arm,variant = row['trial']
            prompt = with_flag(Path(plan['inputs'][key]['prompt']).read_text(),variant)
            require(digest(prompt)==row['prompt_sha256']
                    and row['rgb_sha256']==plan['inputs'][frame_key]['rgb_sha256'], 'Receipt mismatch')
        verify(root)
        write(root/'outcome.json',outcome)
        status.update(state='completed',phase='finished',outcome=outcome,integrity_passed=True)
    except Exception:
        status.update(state='failed',exception=traceback.format_exc())
        traceback.print_exc()
    finally:
        status.update(finished_berlin=now())
        persist(root,status,plan,evidence)
        with (PROJECT/'progress.md').open('a') as log:
            log.write(f"\n- [{now()}] Saved coffee decision diagnosis {status['state']}, "
                      f"{status['done']}/{plan['prediction_count']} predictions. "
                      f"Terminal review pending. No simulator, training or deployment. See {REPORT} and {root}.\n")
    return int(status['state']!='completed')


def launch(root):
    require(root.parent==RESULTS and root.name.startswith('coffee_progress_diagnosis_'),
            'Use a separate results directory')
    with (RESULTS/'coffee_recovery_curriculum.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
        for old in read(RESULTS/'background_followup/config.json')['jobs']:
            require(read(Path(old)/'status.json')['state'] not in ('running','prepared','starting'),
                    'An active worker is already registered')
        gpu_idle()
        root.mkdir()
        src = root/'source'
        src.mkdir()
        files = collect(root)
        source = read(RUN/'manifest.json')['sources']
        for name in ('evaluate_coffee_qlora.py','coffee_training_common.py','verify_coffee_teacher.py'):
            path = RUN/'source'/name
            require(sha(path)==source[str(path)], 'Historical inference code drift')
            shutil.copyfile(path,src/name)
        shutil.copyfile(Path(__file__),src/Path(__file__).name)
        for p in src.iterdir():
            p.chmod(0o444)
        write(root/'manifest.json',dict(inputs=files,source={str(p):sha(p) for p in src.iterdir()}))
        (root/'manifest.json').chmod(0o444)
        plan = read(root/'plan.json')
        evidence = read(root/'evidence.json')
        persist(root,dict(state='prepared',phase='launch',done=0,total=plan['prediction_count'],
                          training_started=False,new_optimizer_updates=0),plan,evidence)
        env = dict(os.environ,HOUSEHOLD_AGENT_PROJECT=str(PROJECT),PYTHONDONTWRITEBYTECODE='1',
                   HF_HUB_OFFLINE='1',HF_HUB_DISABLE_IMPLICIT_TOKEN='1',TOKENIZERS_PARALLELISM='false',
                   PYTORCH_ALLOC_CONF='expandable_segments:True')
        command = [str(RUN/'.venv/bin/python'),'-B',str(src/Path(__file__).name),
                   '--job',str(root),'--lock-fd',str(lock.fileno())]
        with (root/'supervisor.log').open('w') as stream:
            proc = subprocess.Popen(command,cwd=PROJECT,env=env,stdin=subprocess.DEVNULL,
                stdout=stream,stderr=subprocess.STDOUT,start_new_session=True,pass_fds=(lock.fileno(),))
        write(root/'launch.json',dict(pid=proc.pid,job=str(root),started_berlin=now()))
        print(dict(job=str(root),pid=proc.pid,total=plan['prediction_count']),flush=True)
        subprocess.run(['python3','-B',str(PROJECT/'scripts/check_background_progress.py'),
                        '--track',str(root)],check=True,stdout=subprocess.DEVNULL)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job',type=Path,required=True)
    parser.add_argument('--lock-fd',type=int)
    args = parser.parse_args()
    if args.lock_fd is None:
        launch(args.job.resolve())
    else:
        sys.exit(run(args.job.resolve(),args.lock_fd))
