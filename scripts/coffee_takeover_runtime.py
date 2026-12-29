"""Student/teacher response sources inside the unchanged official actor loop."""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time
import traceback

from coffee_training_common import read, write, sha
from coffee_takeover_export import coffee_transition
from coffee_replay_timing import (validate_response_timing_policy,
                                  apply_response_timing_policy)


PHYSICAL_PROTOCOLS = ('physical_tape_v2', 'functional_tape_v3')
VERIFICATION_PROTOCOLS = ('exact_tape_v1',) + PHYSICAL_PROTOCOLS


def actual_drink(row):
    return coffee_transition(row) is not None


def failure_phase(row, earlier):
    """Classify an executed failure; teacher disagreement never implies an error."""
    if row.get('success') is not False:
        return None
    if any(actual_drink(previous) for previous in earlier):
        return 'cleanup'
    mugs = [o for o in row.get('before', {}).get('objects', []) if o.get('objectType') == 'Mug']
    if len(mugs) != 1:
        return None
    if mugs[0].get('isDirty') is True:
        return 'preparation'
    if mugs[0].get('isDirty') is False:
        return 'brewing'
    return None


def capture_input(phase_dir, index, current, previous, prompt):
    folder = phase_dir / 'inputs' / f'decision_{index:04d}'
    folder.mkdir(parents=True, exist_ok=False)
    prompt_file = folder / 'prompt.txt'
    prompt_file.write_text(prompt)
    images = []
    for label, source in [('previous', previous), ('current', current)]:
        if source is not None:
            target = folder / f'{label}.png'
            shutil.copyfile(source, target)
            images.append(str(target.relative_to(phase_dir)))
    if current is None:
        raise ValueError('This pilot requires the original image interface')
    return dict(index=index, prompt=str(prompt_file.relative_to(phase_dir)),
                prompt_sha256=sha(prompt_file), images=images,
                image_sha256=[sha(phase_dir / p) for p in images])


def check_tape_input(recorded, current, protocol='exact_tape_v1'):
    if protocol not in VERIFICATION_PROTOCOLS:
        raise ValueError('Unknown takeover verification protocol')
    keys = ('index', 'prompt_sha256', 'image_sha256') if protocol == 'exact_tape_v1' else ('index', 'prompt_sha256')
    for key in keys:
        if recorded[key] != current[key]:
            raise RuntimeError(f'Faithful response replay differs at decision {current["index"]}: {key}')
    if protocol == 'physical_tape_v2':
        from coffee_replay_state import require_equal_snapshots
        require_equal_snapshots(recorded.get('physical'), current.get('physical'))
    report = {'ordered_image_hashes_equal': recorded['image_sha256'] == current['image_sha256']}
    if protocol == 'functional_tape_v3':
        from coffee_functional_replay import require_functional_snapshots
        report['functional_state_check'] = require_functional_snapshots(
            recorded.get('physical'), current.get('physical'))
    return report


def worker(root, episode_id, phase):
    episode = next(e for e in read(root / 'collection_plan.json')['episodes'] if e['id'] == episode_id)
    bundle = root / 'episodes' / episode_id
    phase_dir = bundle / phase
    sys.path.insert(0, str(phase_dir / 'benchmark'))
    from AsgardBench.player import Player
    from AsgardBench.Model.openai_actor import OpenAIActor
    from AsgardBench.Model.model_tester import run_tests, EvaluationConfig
    from verify_coffee_teacher import state
    from coffee_takeover_teacher import CoffeeTakeoverTeacher

    reference = read(bundle / 'reference.json')
    controlled = reference.get('controlled_recovery')
    if ('controlled_recovery' in episode) != (controlled is not None):
        raise ValueError('Controlled episode/reference declaration mismatch')
    if controlled is not None:
        from coffee_recovery_curriculum import validate_declaration
        validate_declaration(controlled, episode)
    native = reference['native_reference_steps']
    protocol = reference.get('verification_protocol', 'exact_tape_v1')
    if protocol not in VERIFICATION_PROTOCOLS:
        raise ValueError('Unknown takeover verification protocol')
    timing_policy = validate_response_timing_policy(reference.get('response_timing_policy'))
    if timing_policy is not None and protocol != 'functional_tape_v3':
        raise ValueError('Passive response timing experiment requires functional_tape_v3')
    if protocol in PHYSICAL_PROTOCOLS:
        from coffee_replay_state import physical_snapshot
    if protocol == 'functional_tape_v3':
        from coffee_functional_replay import NORMALIZATION_CONTRACT
        if reference.get('functional_normalization_contract') != NORMALIZATION_CONTRACT:
            raise ValueError('Functional replay normalization contract differs from fixed reference')
    audit = dict(status='running', phase=phase, decisions=[], steps=[], takeover=None,
                 official_non_replay_loop=True, forced_student_errors=False,
                 native_reference_steps=native, action_limit=max(15, int(native * 1.5)),
                 runtime_interface='frozen_v2', verification_protocol=protocol)
    if controlled is not None:
        audit.update(collection_mode=controlled['schema'],
                     controlled_recovery=copy.deepcopy(controlled),
                     forced_student_errors=False, scripted_curriculum_failure=True)
    if protocol == 'functional_tape_v3':
        audit['functional_normalization_contract'] = copy.deepcopy(NORMALIZATION_CONTRACT)
    if phase == 'tape' and timing_policy is not None:
        audit['response_timing_policy'] = copy.deepcopy(timing_policy)
    active = []
    teacher = CoffeeTakeoverTeacher()
    tape = read(bundle / 'live' / 'audit.json') if phase == 'tape' else None
    original_init = Player.__init__
    original_step = Player.step
    original_response = OpenAIActor.get_response

    def save():
        write(phase_dir / 'audit.json', audit)

    def sync_last(player):
        if not audit['steps']:
            return
        row = audit['steps'][-1]
        row['success'] = player.get_last_action_success()
        row['error'] = player.scenario.step_error.error_msg if player.scenario.step_error else None
        row['after'] = state(player.scenario)
        if protocol in PHYSICAL_PROTOCOLS:
            row['after_physical'] = physical_snapshot(player.scenario)

    def observe_init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        if active:
            raise RuntimeError('Expected exactly one official task per worker')
        active.append(self)
        audit['initial_state'] = state(self.scenario)
        if protocol in PHYSICAL_PROTOCOLS:
            audit['initial_physical'] = physical_snapshot(self.scenario)
        save()

    def observe_step(self, action, object_type):
        before = state(self.scenario)
        before_physical = physical_snapshot(self.scenario) if protocol in PHYSICAL_PROTOCOLS else None
        image = original_step(self, action, object_type)
        index = len(self.plan.steps)
        if len(audit['decisions']) != index:
            raise RuntimeError('Response and executed-step counts differ')
        row = dict(index=index, action=action.value, object_type=object_type,
                   success=self.get_last_action_success(), before=before, after=state(self.scenario),
                   error=self.scenario.step_error.error_msg if self.scenario.step_error else None)
        if protocol in PHYSICAL_PROTOCOLS:
            row.update(before_physical=before_physical, after_physical=physical_snapshot(self.scenario))
        audit['steps'].append(row)
        if controlled is not None and index <= len(controlled['prefix']):
            from coffee_recovery_curriculum import check_prefix_step
            check_prefix_step(controlled, index, row)
        save()
        if audit['decisions'][-1].get('origin') == 'teacher' and row['success'] is not True:
            raise RuntimeError('Teacher action rejected; preserve this attempt and export no targets')
        return image

    def select_response(self, current, previous, prompt):
        player = active[0]
        sync_last(player)
        index = len(audit['steps']) + 1
        decision = capture_input(phase_dir, index, current, previous, prompt)
        if protocol in PHYSICAL_PROTOCOLS:
            decision['physical'] = physical_snapshot(player.scenario)
        if phase == 'tape':
            if index > len(tape['decisions']):
                raise RuntimeError('Response tape exhausted before official task termination')
            source = tape['decisions'][index - 1]
            decision['replay_input_check'] = check_tape_input(source, decision, protocol)
            wait = apply_response_timing_policy(timing_policy, phase, index)
            if wait is not None:
                decision['passive_replay_wait'] = wait
            decision.update(origin='tape', source_origin=source['origin'], response=source['response'])
        else:
            if controlled is not None and index <= len(controlled['prefix']):
                decision.update(origin='curriculum_prefix', response=controlled['prefix'][index - 1])
                audit['decisions'].append(decision)
                save()
                return decision['response']
            if audit['takeover'] is None and audit['steps']:
                last = audit['steps'][-1]
                found = failure_phase(last, audit['steps'][:-1])
                if found == episode['phase']:
                    audit['takeover'] = dict(after_decision=last['index'], phase=found,
                                             reason=('executed_controlled_failure' if controlled is not None
                                                     else 'executed_student_failure'),
                                             failed_action=last['action'], failed_target=last['object_type'],
                                             recorded_error=last['error'])
            if controlled is not None and audit['takeover'] is None:
                raise RuntimeError('Declared curriculum failure did not trigger teacher takeover')
            if audit['takeover'] is not None:
                # The teacher may inspect metadata, but may not execute or inspect by moving.
                before = copy.deepcopy(player.scenario.controller.last_event.metadata)
                action = teacher.next_action(player.scenario, audit['steps'])
                if before != player.scenario.controller.last_event.metadata:
                    raise RuntimeError('Teacher selection mutated simulator metadata')
                if action is None:
                    raise RuntimeError('Teacher stopped before the official runner recognized completion')
                name, target = action
                decision.update(origin='teacher', response=f'Action: {name} {target}')
            else:
                decision.update(origin='student', response=original_response(self, current, previous, prompt))
                # Attest that the recorded student tuple really reached the model server.
                events = (root / 'evaluation' / 'inference_events.jsonl').read_text().splitlines()
                event = json.loads(events[-1])
                if (event['arm'] != 'hf_nf4_coffee_adapter'
                        or event['prompt_sha256'] != decision['prompt_sha256']
                        or event['images_previous_then_current_sha256'] != decision['image_sha256']
                        or event['response'] != decision['response']):
                    raise RuntimeError('Recorded student input/response differs from actual inference event')
                decision['student_api_event_index'] = len(events)
                decision['student_api_event_sha256'] = hashlib.sha256(events[-1].encode()).hexdigest()
        audit['decisions'].append(decision)
        save()
        return decision['response']

    def response_source(self, current, previous, prompt):
        response_started = time.monotonic()
        try:
            response = select_response(self, current, previous, prompt)
            audit['decisions'][-1]['actor_response_elapsed_seconds'] = (
                time.monotonic() - response_started)
            save()
            return response
        except Exception:
            # The official runner catches actor exceptions and reports API_FAILURE.
            # Preserve the specific cause and prohibit treating that return as complete.
            audit['actor_exception'] = traceback.format_exc()
            save()
            raise

    Player.__init__ = observe_init
    Player.step = observe_step
    OpenAIActor.get_response = response_source
    save()
    try:
        config, _ = EvaluationConfig.load_from_file(str(bundle / 'config.json'))
        # A model name containing "replay" would select a different official loop.
        run_tests(test_name='learner_takeover', model='hf_nf4_coffee_adapter', rep_number=1, config=config)
        if active:
            sync_last(active[0])
        if audit.get('actor_exception'):
            raise RuntimeError('Actor source failed; inspect recorded actor_exception')
        if not active or len(audit['steps']) != len(audit['decisions']):
            raise RuntimeError('Incomplete official task/decision recording')
        if phase == 'tape' and len(audit['decisions']) != len(tape['decisions']):
            raise RuntimeError('Official replay terminated with unused recorded responses')
        if phase == 'tape':
            audit['takeover'] = tape['takeover']
        audit['status'] = 'complete'
    except Exception:
        audit.update(status='error', exception=traceback.format_exc())
        traceback.print_exc()
    finally:
        for player in active:
            try:
                player.scenario.controller.stop()
            except Exception:
                pass
        save()
    return 0 if audit['status'] == 'complete' else 1
