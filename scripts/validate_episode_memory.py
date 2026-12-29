#!/usr/bin/env python3
"""Validate saved memory pilot prompts, images, attribution and source integrity."""
import argparse
import hashlib
import json
from pathlib import Path
import re

from PIL import Image


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pixels(path):
    with Image.open(path) as image:
        return hashlib.sha256(image.tobytes()).hexdigest()


def navigation_scope(action, decision_source):
    # Official Scenario.do_candidates calls _do(FIND, ...) before retrying
    # another PUT candidate. This is inside the existing counted PUT macro,
    # not a new controller action introduced by episode memory.
    if action == 'put':
        return 'official_PUT_candidate_internal_FIND'
    assert action == 'find', f'Unexpected navigation parent action: {action}'
    return 'controller_FIND' if decision_source == 'controller_visibility_recovery' else 'model_FIND'


def validate(root):
    manifest = json.loads((root/'manifest.json').read_text())
    summary = json.loads((root/'summary.json').read_text())
    assert summary.get('complete') and summary['external_hash_changes'] == []
    plan_path, = root.glob('tasks/01/run/**/Plans/*/plan.json')
    plan = json.loads(plan_path.read_text())
    steps = plan['steps']
    assert len(steps) == summary['tasks'][0]['recorded_decisions']
    evidence = plan_path.parent/'state_feedback'
    mappings, decisions, recoveries, navigation = [], [], [], []
    previous_events = []
    previous_after = None
    for number, step in enumerate(steps, 1):
        stem = evidence/f'decision_{number:04d}'
        state = json.loads(stem.with_suffix('.json').read_text())
        text = stem.with_suffix('.txt').read_text()
        assert sha(stem.with_suffix('.txt')) == state['prompt_sha256'], number
        assert 'SECTION: OBSERVED OBJECT MEMORY' in text
        assert 'SECTION: VERIFIED TASK PROGRESS' in text
        before = state['episode_memory']
        after = json.loads((evidence/f'decision_{number:04d}_memory_after.json').read_text())
        assert before['step'] == number-1 and after['step'] == number
        assert before['scene'] == after['scene'] == plan['scene']
        assert before['task_name'] == after['task_name'] == plan['name']
        for memory in (before, after):
            for record in memory['objects'].values():
                assert record['source'] in ('visible_or_held_metadata', 'successful_put')
                assert record['last_seen_step'] <= memory['step']
                assert not record['held'] or not record['viewpoints']
            p = memory['progress']
            if p['stages'].get('Drink coffee'):
                drink = p['drink_evidence']
                n = drink['step']
                assert n <= memory['step']
                assert steps[n-1]['action'] == 'drink' and steps[n-1]['action_success'] is True
                drink_before = json.loads((evidence/f'decision_{n:04d}.json').read_text())['episode_memory']
                mug = drink_before['objects'][drink['object_id']]
                assert mug['held'] and mug['isFilledWithLiquid'] and mug['fillLiquid'] == 'coffee'
            if p['stages'].get('Wash mug after drinking'):
                assert p['stages']['Drink coffee']
                assert memory['objects'][p['drink_evidence']['object_id']]['isDirty'] is False
        if previous_after is not None:
            assert before['navigation_events'] == previous_after['navigation_events']
        events = after['navigation_events']
        assert events[:len(previous_events)] == previous_events
        for event in events[len(previous_events):]:
            scope = navigation_scope(step['action'], state['decision_source'])
            assert event['remembered_step'] <= number-1
            assert any(o['name'] == event['target'] and o['viewpoints'] and o['object_type'] == step['object']
                       for o in before['objects'].values())
            assert event['reused'] == (event['teleport_succeeded'] and event['target_visible'] and event['within_interaction_range'])
            navigation.append(dict(event, decision=number, parent_action=step['action'], navigation_scope=scope))
        previous_events = events
        previous_after = after

        images = {'decision': number}
        resolved = {}
        for key in ('current_image', 'previous_image'):
            recorded = state[key]
            if recorded is None:
                images[key] = None
                resolved[key] = None
                continue
            path = Path(recorded)
            if not path.exists():
                path = plan_path.parent/path.name
            assert path.is_file(), recorded
            resolved[key] = path
            images[key] = dict(recorded=recorded, resolved_relative_to_bundle=str(path.relative_to(root)), sha256=sha(path))
        assert sha(resolved['current_image']) == sha(plan_path.parent/step['image_filename'])
        if number > 1:
            assert sha(resolved['previous_image']) == sha(plan_path.parent/steps[number-2]['image_filename'])
        mappings.append(images)

        controller = state['decision_source'] == 'controller_visibility_recovery'
        assert state['model_request_sent'] is (not controller)
        assert (step['model_response'] is None) is controller
        if number > 1 and state['last_failure']:
            assert str(state['last_failure']) in text
        if controller:
            choice = state['visibility_recovery']
            outcome = json.loads((evidence/f'decision_{number:04d}_recovery.json').read_text())
            assert number > 1 and steps[number-2]['action_success'] is False
            assert choice['source_decision'] == number-1
            assert choice['source_error'] in steps[number-2]['log']
            assert outcome['object_name'] == choice['object_name']
            assert outcome['before'] == choice['before']
            assert pixels(resolved['current_image']) == outcome['before']['image_pixels_sha256']
            if number < len(steps):
                assert pixels(plan_path.parent/steps[number]['image_filename']) == outcome['after']['image_pixels_sha256']
                next_prompt = (evidence/f'decision_{number+1:04d}.txt').read_text()
                assert f'Target visible now: {"yes" if outcome["after"]["target_visible"] else "no"}' in next_prompt
            recoveries.append(dict(outcome, next_action=None if number == len(steps) else steps[number]['action_desc'],
                next_action_success=None if number == len(steps) else steps[number]['action_success']))
        decisions.append(dict(decision=number, action=step['action_desc'], success=step['action_success'],
            source=state['decision_source'], stages=after['progress']['stages'],
            next_requirement=after['progress']['next_requirement'],
            visibility_errors=re.findall(r'^\[STEP ERROR\] (Cannot .+ as it is not visible\.)$', step['log'], re.M)))

    allowed = summary['tasks'][0]['cache_files_changed']
    for rel, expected in manifest['frozen_sha256'].items():
        assert sha(root/'frozen_benchmark'/rel) == expected, rel
        if rel not in allowed:
            assert sha(root/'tasks/01/benchmark'/rel) == expected, rel
    for rel, expected in manifest['external_sha256'].items():
        assert sha(Path(manifest['benchmark'])/rel) == expected, rel
    assert all(json.loads(p.read_text()) == manifest['baseline_config'] for p in root.glob('tasks/01/run/**/config.json'))
    prior = json.loads((Path(manifest['paired_visibility_recovery'])/'manifest.json').read_text())
    assert prior['baseline_config'] == manifest['baseline_config']
    live = json.loads((root/'server_ps_live.json').read_text())
    assert any(m['name'] == manifest['baseline_config']['model'] and m['context_length'] == 16384 for m in live['models'])
    final = previous_after['progress']
    if summary['tasks'][0]['passed']:
        assert final['completion_ready']
        assert all(final['stages'].values())
    result = dict(validated=True, actions=len(steps), model_decisions=len(steps)-len(recoveries),
        controller_recovery_actions=len(recoveries), memory_navigation_attempts=len(navigation),
        memory_navigation_reuses=sum(e['reused'] for e in navigation),
        prompt_hashes_verified=len(steps), input_images_verified=True, action_attribution_verified=True,
        ordered_coffee_evidence_verified=True, source_and_config_integrity_verified=True,
        external_hash_changes=summary['external_hash_changes'], live_context_length=16384,
        final_progress=final, final_official_goals=plan['goal'], navigation=navigation, recoveries=recoveries)
    for name, data in [('validation.json', result), ('image_reference_resolution.json', mappings),
                       ('decision_analysis.json', decisions)]:
        (root/name).write_text(json.dumps(data, indent=2)+'\n')
    print(json.dumps({k: v for k, v in result.items() if k not in ('navigation', 'recoveries', 'final_official_goals')}, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bundle', type=Path)
    validate(parser.parse_args().bundle.resolve())
