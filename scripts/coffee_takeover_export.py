"""Verify actual student-to-teacher traces before exporting correction targets.

This module never runs a simulator, repairs a trajectory, or selects an action.
Acceptance requires a separate fixed-response run of the official non-replay loop.
The legacy default requires exact cross-run images. The explicitly selected v2
protocol requires exact full physical snapshots. Explicit v3 permits only the
declared content-ID ordering and bounded derived-box variation. Cross-run image
hashes are reported separately; original recording bytes remain hash-checked.
"""
import hashlib
import json
from pathlib import Path
import re
import shutil

from export_coffee_sft import read, write, sha
from verify_coffee_teacher import goals_complete, native_action_limit
from coffee_replay_timing import (validate_response_timing_policy,
                                  verify_response_timing_evidence)


TRAIN_SCENES = frozenset({'FloorPlan7', 'FloorPlan12', 'FloorPlan13', 'FloorPlan14'})
PHASES = frozenset({'preparation', 'brewing', 'cleanup'})
COFFEE_ACTIONS = frozenset({'find', 'pickup', 'put', 'open', 'close', 'toggle_on',
                          'toggle_off', 'clean', 'empty', 'drink'})
PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'
STEP_FIELDS = ('index', 'action', 'object_type', 'success', 'error', 'before', 'after')
PROMPT_MARKERS = ('<<CACHE_BOUNDARY>>', 'SECTION: AVAILABLE ACTIONS',
                  'SECTION: YOUR TASK', 'SECTION: AVAILABLE OBJECTS',
                  'SECTION: VERIFIED CURRENT STATE')
FIRST_ACTION_MARKERS = ('NOTE: This is the FIRST ACTION in the sequence.',
                        'There is NO previous action history and NO prior memory.')


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _path(root, relative):
    _require(isinstance(relative, str) and relative and not Path(relative).is_absolute(),
             'Evidence path must be relative to its phase')
    path = (root / relative).resolve()
    _require(path.is_relative_to(root.resolve()) and path.is_file(),
             f'Invalid evidence path: {relative}')
    return path


def _json(path):
    try:
        result = read(path)
    except (OSError, ValueError) as error:
        raise ValueError(f'Cannot read evidence: {path}') from error
    _require(isinstance(result, dict), f'Expected evidence object: {path}')
    return result


def _state(value):
    _require(isinstance(value, dict) and isinstance(value.get('objects'), list)
             and isinstance(value.get('goals'), dict), 'Missing physical state or evaluated goals')
    _require(all(isinstance(obj, dict) for obj in value['objects']), 'Invalid physical object state')
    return value


def coffee_transition(step):
    """Return the held mug identity only for an executed coffee-to-empty drink."""
    if step.get('action') != 'drink' or step.get('object_type') != 'Mug' or step.get('success') is not True:
        return None
    before = step.get('before', {}).get('objects', [])
    after = step.get('after', {}).get('objects', [])
    held = [obj for obj in before if obj.get('objectType') == 'Mug' and obj.get('isPickedUp') is True]
    if len(held) != 1:
        return None
    mug = held[0]
    name = mug.get('name')
    matches = [obj for obj in after if name and obj.get('name') == name and obj.get('objectType') == 'Mug']
    if (mug.get('isFilledWithLiquid') is True and mug.get('fillLiquid') == 'coffee'
            and len(matches) == 1 and matches[0].get('isFilledWithLiquid') is False):
        return name
    return None


def takeover_phase(steps, after_decision):
    """Classify the *executed failure's* physical pre-state without future goals."""
    if any(coffee_transition(step) for step in steps[:after_decision - 1]):
        return 'cleanup'
    mugs = [obj for obj in steps[after_decision - 1]['before']['objects']
            if obj.get('objectType') == 'Mug']
    if len(mugs) == 1:
        if mugs[0].get('isDirty') is True:
            return 'preparation'
        if mugs[0].get('isDirty') is False:
            return 'brewing'
    return None


def _available_objects(prompt):
    """Read the original v2 single-line object vocabulary, not privileged metadata."""
    live = prompt.split('<<CACHE_BOUNDARY>>', 1)[-1]
    tail = live.split('SECTION: AVAILABLE OBJECTS', 1)[-1]
    for line in tail.splitlines():
        if line.strip() and set(line.strip()) != {'-'}:
            return {item.strip() for item in line.split(',')}
    return set()


def _phase(bundle, phase, episode, native_reference_steps, files, protocol):
    root = bundle / phase
    audit_path = root / 'audit.json'
    audit = _json(audit_path)
    files[str(audit_path.relative_to(bundle))] = sha(audit_path)
    _require(audit.get('status') == 'complete', f'{phase}: official run is incomplete')
    limit = native_action_limit(native_reference_steps)
    _require(audit.get('native_reference_steps') == native_reference_steps
             and audit.get('action_limit') == limit, f'{phase}: native action budget differs')
    _require(audit.get('runtime_interface') == 'frozen_v2', f'{phase}: original v2 interface required')
    _require(audit.get('verification_protocol', 'exact_tape_v1') == protocol,
             f'{phase}: verification protocol differs from declared reference')
    if protocol == 'functional_tape_v3':
        from coffee_functional_replay import NORMALIZATION_CONTRACT
        _require(audit.get('functional_normalization_contract') == NORMALIZATION_CONTRACT,
                 f'{phase}: functional normalization contract differs from declared reference')
    if protocol in ('physical_tape_v2', 'functional_tape_v3'):
        from coffee_replay_state import validate_snapshot
        validate_snapshot(audit.get('initial_physical'))
        _require(audit['initial_physical']['audit_state'] == audit.get('initial_state'),
                 f'{phase}: physical initial snapshot differs from original state audit')
    decisions, steps = audit.get('decisions'), audit.get('steps')
    _require(isinstance(decisions, list) and isinstance(steps, list)
             and 0 < len(decisions) == len(steps) <= limit,
             f'{phase}: decision count exceeds native action budget or differs from steps')
    _state(audit.get('initial_state'))
    plans = list((root / 'Test').rglob('plan.json'))
    _require(len(plans) == 1, f'{phase}: missing unique official final plan')
    plan_path = plans[0]
    _require(plan_path.resolve().is_relative_to(root.resolve()), f'{phase}: invalid plan path')
    plan = _json(plan_path)
    files[str(plan_path.relative_to(bundle))] = sha(plan_path)
    _require(plan.get('scene') == episode['scene'], f'{phase}: raw plan scene differs')
    raw_steps = plan.get('steps')
    _require(isinstance(raw_steps, list) and len(raw_steps) == len(steps),
             f'{phase}: official final plan action count differs')
    prompts = []
    for index, (decision, step, raw) in enumerate(zip(decisions, steps, raw_steps), 1):
        _require(isinstance(decision, dict) and isinstance(step, dict) and isinstance(raw, dict),
                 f'{phase}: invalid action record')
        _require(decision.get('index') == index and step.get('index') == index,
                 f'{phase}: nonsequential decisions')
        _require(all(field in step for field in STEP_FIELDS), f'{phase}: incomplete executed step')
        _require(isinstance(step['action'], str) and step['action'] == step['action'].lower()
                 and bool(re.fullmatch(r'[a-z_]+', step['action']))
                 and isinstance(step['object_type'], str)
                 and isinstance(step['success'], bool), f'{phase}: invalid executed action')
        _require((step['success'] and step['error'] is None)
                 or (not step['success'] and isinstance(step['error'], str) and bool(step['error'])),
                 f'{phase}: executed success/error evidence differs')
        _state(step['before']); _state(step['after'])
        if protocol in ('physical_tape_v2', 'functional_tape_v3'):
            for name, state_name in [('before_physical', 'before'), ('after_physical', 'after')]:
                validate_snapshot(step.get(name))
                _require(step[name]['audit_state'] == step[state_name],
                         f'{phase}: physical {name} differs from original state at {index}')
            validate_snapshot(decision.get('physical'))
            _require(decision['physical']['audit_state'] == step['before'],
                     f'{phase}: response input physical state differs from executed pre-state at {index}')
        _require(raw.get('action') == step['action'] and raw.get('object') == step['object_type']
                 and raw.get('action_success') is step['success']
                 and raw.get('model_response') == decision.get('response'),
                 f'{phase}: official executed action or response differs')
        _require(isinstance(decision.get('response'), str), f'{phase}: missing raw response')
        prompt_path = _path(root, decision.get('prompt'))
        _require(sha(prompt_path) == decision.get('prompt_sha256'), f'{phase}: prompt hash differs')
        prompt = prompt_path.read_text()
        _require(all(marker in prompt for marker in PROMPT_MARKERS)
                 and ('SECTION: AGENT NOTES' in prompt or
                      (index == 1 and all(marker in prompt for marker in FIRST_ACTION_MARKERS)))
                 and 'SECTION: OBSERVED COFFEE STATE' not in prompt
                 and '<image>' not in prompt and '<video>' not in prompt,
                 f'{phase}: complete original v2 prompt required')
        prompts.append(prompt)
        files[str(prompt_path.relative_to(bundle))] = sha(prompt_path)
        images, hashes = decision.get('images'), decision.get('image_sha256')
        _require(isinstance(images, list) and isinstance(hashes, list)
                 and len(images) == len(hashes) == (1 if index == 1 else 2),
                 f'{phase}: incorrect previous/current image sequence')
        for relative, expected in zip(images, hashes):
            image = _path(root, relative)
            _require(sha(image) == expected and image.read_bytes().startswith(PNG_SIGNATURE),
                     f'{phase}: image hash differs or image is not PNG')
            files[str(image.relative_to(bundle))] = expected
        current = _path(plan_path.parent, raw.get('image_filename'))
        _require(sha(current) == hashes[-1], f'{phase}: current image differs from official plan')
        files[str(current.relative_to(bundle))] = sha(current)
        if index > 1:
            _require(hashes[0] == decisions[index - 2]['image_sha256'][-1],
                     f'{phase}: previous image is not preceding decision current image')
    _require(audit['initial_state'] == steps[0]['before'], f'{phase}: initial state differs from first step')
    _require(plan.get('task_failed') is False and goals_complete(plan.get('goal', {}))
             and goals_complete(steps[-1]['after']['goals']),
             f'{phase}: original full task did not pass')
    coffee = [step['index'] for step in steps if coffee_transition(step)]
    _require(bool(coffee), f'{phase}: no independently confirmed actual coffee drink')
    return audit, prompts, coffee


def verify_bundle(bundle: Path, episode: dict, native_reference_steps: int) -> dict:
    """Return a reproducible evidence report; raise instead of accepting any gap."""
    bundle = Path(bundle).resolve()
    _require(isinstance(episode, dict) and episode.get('split') == 'train'
             and episode.get('scene') in TRAIN_SCENES and episode.get('phase') in PHASES
             and isinstance(episode.get('id'), str)
             and bool(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', episode['id'])),
             'Episode identity, phase, or training scene is invalid')
    _require(type(native_reference_steps) is int and native_reference_steps > 0,
             'Original native reference must contain actions')
    reference_path = bundle / 'reference.json'
    reference = _json(reference_path)
    controlled = reference.get('controlled_recovery')
    _require(('controlled_recovery' in episode) == (controlled is not None),
             'Controlled episode/reference declaration mismatch')
    if controlled is not None:
        from coffee_recovery_curriculum import validate_declaration
        validate_declaration(controlled, episode)
    protocol = reference.get('verification_protocol', 'exact_tape_v1')
    _require(protocol in ('exact_tape_v1', 'physical_tape_v2', 'functional_tape_v3'),
             'Unknown verification protocol')
    timing_policy = validate_response_timing_policy(reference.get('response_timing_policy'))
    _require(timing_policy is None or protocol == 'functional_tape_v3',
             'Passive response timing experiment requires functional_tape_v3')
    functional_comparisons = []
    functional_comparison_count = 0
    if protocol == 'functional_tape_v3':
        from coffee_functional_replay import NORMALIZATION_CONTRACT, require_functional_snapshots
        _require(reference.get('functional_normalization_contract') == NORMALIZATION_CONTRACT,
                 'Functional replay normalization contract differs from declared reference')

        def compare_functional(left, right, boundary):
            nonlocal functional_comparison_count
            report = require_functional_snapshots(left, right)
            functional_comparison_count += 1
            if not report['strict_physical_equal']:
                report.pop('normalization_contract')
                functional_comparisons.append(dict(boundary=boundary, **report))
    _require(reference.get('episode') == episode
             and reference.get('native_reference_steps') == native_reference_steps
             and reference.get('source_snapshot_unchanged') is True,
             'Reference identity, native budget, or source preservation failed')
    files = {'reference.json': sha(reference_path)}
    live, prompts, live_coffee = _phase(bundle, 'live', episode, native_reference_steps, files, protocol)
    tape, tape_prompts, tape_coffee = _phase(bundle, 'tape', episode, native_reference_steps, files, protocol)
    passive_wait_verified = verify_response_timing_evidence(timing_policy, live, tape)
    _require(live['initial_state'] == tape['initial_state'], 'Independent initial states differ')
    if protocol == 'physical_tape_v2':
        from coffee_replay_state import require_equal_snapshots
        require_equal_snapshots(live['initial_physical'], tape['initial_physical'])
    elif protocol == 'functional_tape_v3':
        compare_functional(live['initial_physical'], tape['initial_physical'], 'initial')
    _require(len(live['steps']) == len(tape['steps']), 'Independent trace lengths differ')
    image_differences = []
    for index, (left, right, ld, td, lp, tp) in enumerate(zip(
            live['steps'], tape['steps'], live['decisions'], tape['decisions'], prompts, tape_prompts), 1):
        _require(all(left[field] == right[field] for field in STEP_FIELDS),
                 f'Independent executed step/state differs at {index}')
        _require(ld['response'] == td['response'] and ld['prompt_sha256'] == td['prompt_sha256'] and lp == tp,
                 f'Independent response/prompt differs at {index}')
        if ld['image_sha256'] != td['image_sha256']:
            image_differences.append(index)
            _require(protocol in ('physical_tape_v2', 'functional_tape_v3'),
                     f'Independent ordered images differ at {index}')
        if protocol == 'physical_tape_v2':
            require_equal_snapshots(ld['physical'], td['physical'])
            require_equal_snapshots(left['before_physical'], right['before_physical'])
            require_equal_snapshots(left['after_physical'], right['after_physical'])
        elif protocol == 'functional_tape_v3':
            compare_functional(ld['physical'], td['physical'], f'decision/{index}')
            compare_functional(left['before_physical'], right['before_physical'], f'before/{index}')
            compare_functional(left['after_physical'], right['after_physical'], f'after/{index}')
        _require(td.get('origin') == 'tape', f'Independent run used a non-tape actor at {index}')
        if 'source_origin' in td:
            _require(td['source_origin'] == ld.get('origin'), f'Independent source origin differs at {index}')
    takeover = live.get('takeover')
    _require(isinstance(takeover, dict), 'No actual executed student-failure takeover')
    after = takeover.get('after_decision')
    _require(type(after) is int and 1 <= after < len(live['steps'])
             and takeover.get('reason') == ('executed_controlled_failure' if controlled is not None
                                            else 'executed_student_failure'),
             'No actual executed student-failure takeover')
    failed = live['steps'][after - 1]
    _require(failed['success'] is False, 'Takeover did not follow an executed student failure')
    _require(takeover.get('phase') == episode['phase'] == takeover_phase(live['steps'], after),
             'Takeover phase differs from failure physical pre-state/history')
    teachers, student_inference = [], []
    recovery_evidence = {}
    if controlled is not None:
        from coffee_recovery_curriculum import check_prefix_step
        _require(after == len(controlled['prefix']), 'Controlled prefix length differs')
        for phase_name, audit in (('live', live), ('tape', tape)):
            _require(audit.get('collection_mode') == controlled['schema']
                     and audit.get('controlled_recovery') == controlled
                     and audit.get('scripted_curriculum_failure') is True,
                     'Missing explicit controlled-curriculum provenance')
            if controlled['schema'] == 'controlled_compound_recovery_v1':
                from coffee_compound_recovery import verify_recovery
                _require(protocol == 'functional_tape_v3', 'Compound recovery requires functional tape v3')
                recovery_evidence[phase_name] = verify_recovery(episode, audit['steps'])
            for index in range(1, after + 1):
                check_prefix_step(controlled, index, audit['steps'][index - 1])
                _require(audit['decisions'][index - 1]['response'] == controlled['prefix'][index - 1],
                         'Controlled prefix response differs from declaration')
                prefix_prompt = _path(bundle / phase_name,
                                      audit['decisions'][index - 1]['prompt']).read_text()
                _require(controlled['prefix'][index - 1].split()[-1] in _available_objects(prefix_prompt),
                         'Controlled prefix target was not offered by original prompt')
    for index, (decision, step, prompt) in enumerate(zip(live['decisions'], live['steps'], prompts), 1):
        expected_origin = ('curriculum_prefix' if controlled is not None else 'student') if index <= after else 'teacher'
        _require(decision.get('origin') == expected_origin, f'Invalid student/teacher origin at {index}')
        if index <= after:
            if controlled is not None:
                _require('student_api_event_index' not in decision and 'student_api_event_sha256' not in decision,
                         'Controlled prefix must not claim student inference')
                continue
            event_index, event_hash = decision.get('student_api_event_index'), decision.get('student_api_event_sha256')
            _require(type(event_index) is int and event_index >= 0
                     and isinstance(event_hash, str) and bool(re.fullmatch(r'[0-9a-f]{64}', event_hash))
                     and (not student_inference or event_index > student_inference[-1]['api_event_index']),
                     f'Missing or inconsistent actual student inference provenance at {index}')
            student_inference.append({'decision': index, 'api_event_index': event_index,
                                      'api_event_sha256': event_hash})
            continue
        _require(step['success'] is True, f'Unsuccessful teacher action at {index}')
        target = f"Action: {step['action'].upper()} {step['object_type']}"
        _require(step['action'] in COFFEE_ACTIONS and bool(re.fullmatch(r'[A-Za-z]+', step['object_type']))
                 and decision['response'] == target and step['object_type'] in _available_objects(prompt),
                 f'Invalid executed teacher action label at {index}')
        history = prompt.split('<<CACHE_BOUNDARY>>', 1)[-1]
        for previous in live['steps'][:after]:
            if previous['success'] is False:
                pattern = (rf"(?m)^\s*{previous['index'] - 1}\.\s+"
                           rf"{re.escape(previous['action'].upper())}\s+"
                           rf"{re.escape(previous['object_type'])}\s+Failure(?::|\s*$)")
                _require(re.search(pattern, history) is not None,
                         f'Teacher prompt omits executed student failure at {previous["index"]}')
        teachers.append(index)
    _require(bool(teachers), 'No successful teacher corrections to export')
    trace_hash = hashlib.sha256(json.dumps(files, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return {'passed': True, 'accepted': True, 'episode': episode,
            **({'compound_evidence': recovery_evidence} if recovery_evidence else {}),
            'native_reference_steps': native_reference_steps,
            'action_limit': native_action_limit(native_reference_steps),
            'decisions': len(live['steps']), 'teacher_decisions': teachers,
            'excluded_student_context_decisions': after, 'takeover': takeover,
            'actual_coffee_decisions': {'live': live_coffee, 'tape': tape_coffee},
            'full_task_verified': True, 'verification_protocol': protocol,
            'response_timing_policy': timing_policy,
            'passive_replay_wait_verified': passive_wait_verified,
            'independent_exact_tape_verified': not image_differences and not functional_comparisons,
            'independent_response_tape_verified': True,
            'independent_full_physical_replay_verified': protocol == 'physical_tape_v2',
            'independent_functional_replay_verified': protocol == 'functional_tape_v3',
            'functional_comparison_count': functional_comparison_count,
            'functional_normalization_contract': (NORMALIZATION_CONTRACT
                if protocol == 'functional_tape_v3' else None),
            'functional_nonexact_boundaries': functional_comparisons,
            'cross_run_image_equality_required': protocol == 'exact_tape_v1',
            'cross_run_image_difference_decisions': image_differences,
            'real_learner_state_verified': controlled is None,
            'controlled_recovery_verified': controlled is not None,
            'source_snapshot_unchanged': True,
            'student_inference_provenance': student_inference,
            'input_sha256': files, 'source_trace_sha256': trace_hash}


def export_bundle(bundle: Path, output: Path, episode: dict, native_reference_steps: int) -> dict:
    """Export only the executed successful teacher continuation, with full inputs."""
    bundle, output = Path(bundle).resolve(), Path(output).resolve()
    report = verify_bundle(bundle, episode, native_reference_steps)
    _require(not output.is_relative_to(bundle), 'Export destination must preserve the evidence bundle')
    verification_path = output / 'verification' / f"{episode['id']}.json"
    write(verification_path, report)
    verification_hash = sha(verification_path)
    live = _json(bundle / 'live/audit.json')
    samples, provenance = [], []
    for index in report['teacher_decisions']:
        decision = live['decisions'][index - 1]
        prompt_path = _path(bundle / 'live', decision['prompt'])
        images = []
        for relative, expected in zip(decision['images'], decision['image_sha256']):
            source = _path(bundle / 'live', relative)
            destination = output / 'images' / f'{expected}.png'
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists():
                _require(sha(destination) == expected, 'Existing exported image hash differs')
            else:
                shutil.copyfile(source, destination)
            images.append(str(destination.relative_to(output)))
        samples.append({'image': images, 'conversations': [
            {'from': 'human', 'value': '<image>\n' * len(images) + prompt_path.read_text()},
            {'from': 'gpt', 'value': decision['response']}]})
        provenance.append({'episode_id': episode['id'], 'scene': episode['scene'], 'split': 'train',
            'condition': episode['condition'], 'phase': episode['phase'], 'decision': index,
            'source_bundle': str(bundle), 'prompt': 'live/' + decision['prompt'],
            'prompt_sha256': decision['prompt_sha256'], 'image_sha256': decision['image_sha256'],
            'supervision_origin': ('executed_teacher_after_controlled_failure' if report['controlled_recovery_verified']
                                   else 'executed_teacher_takeover_after_real_student_failure'),
            'real_learner_state': report['real_learner_state_verified'],
            'controlled_failure_context': report['controlled_recovery_verified'],
            'student_prefix_decisions': report['excluded_student_context_decisions'],
            'verification_sha256': verification_hash, 'source_trace_sha256': report['source_trace_sha256']})
        provenance[-1]['verification_protocol'] = report['verification_protocol']
    write(output / 'episodes' / f"{episode['id']}.json", {
        'episode': episode, 'samples': samples, 'provenance': provenance,
        'excluded': [{'decision': index, 'reason': ('scripted context only' if report['controlled_recovery_verified']
                                                          else 'executed student context; never a supervised target')}
                     for index in range(1, report['excluded_student_context_decisions'] + 1)]})
    return {'passed': True, 'accepted': True, 'episode_id': episode['id'], 'examples': len(samples),
            'excluded_context_decisions': report['excluded_student_context_decisions'],
            'full_task_verified': True, 'independent_replay_verified': True,
            'real_learner_state_verified': report['real_learner_state_verified'],
            'controlled_recovery_verified': report['controlled_recovery_verified'],
            'verification_sha256': verification_hash}
