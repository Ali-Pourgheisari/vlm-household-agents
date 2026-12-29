"""One counted, explicitly attributed FIND after an interaction visibility error.

Uses the failed official step, not model prose, to select the target. Navigation
remains the official FIND implementation. No interaction is retried here.
"""
import copy
import hashlib
import json


MARKER = '[VISIBILITY RECOVERY]'


def view_state(scenario, object_name):
    metadata = scenario.controller.last_event.metadata
    return {
        'agent': copy.deepcopy(metadata.get('agent')),
        'target_visible': bool(scenario.is_visible(object_name)),
        'image_pixels_sha256': hashlib.sha256(scenario.cur_image.tobytes()).hexdigest(),
    }


def choose_recovery(player, allowed_objects):
    """Recover only a real visibility rejection of a model-selected interaction.

    Each rejection can schedule one FIND. Failed FINDs never recursively
    schedule another FIND. The official repeat/failure/step limits still apply.
    Bind the precise failed instance so a different instance cannot masquerade
    as a recovery of this error.
    """
    if not player.plan.steps:
        return None
    step = player.plan.steps[-1]
    error = player.scenario.step_error
    action = getattr(step.action, 'value', step.action)
    if (step.action_success is not False or error is None
            or action in ('find', 'invalid_response', 'invalid_action', 'invalid_object')
            or step.object not in allowed_objects):
        return None
    name = error.object_name
    reason = error.error_msg
    if not isinstance(name, str) or not name:
        return None
    # Match the executor's explicit visibility errors, not incidental mentions
    # of visibility in parser feedback or another failure explanation.
    if not (isinstance(reason, str) and reason.startswith('Cannot ')
            and reason.endswith(f'{name} as it is not visible.')):
        return None
    obj = player.scenario.get_obj_by_name(name, must_exist=False)
    if obj is None or obj['objectType'] != step.object:
        return None
    return {
        'source_decision': len(player.plan.steps),
        'source_action': action,
        'source_error': reason,
        'action': 'FIND',
        'object_type': step.object,
        'object_name': name,
        'before': view_state(player.scenario, name),
    }


def recovery_feedback(player):
    """Only the immediately preceding controller action supplies this feedback."""
    outcome = getattr(player, 'visibility_recovery_outcome', None)
    if not outcome or outcome['decision'] != len(player.plan.steps):
        return ''
    visible = 'yes' if outcome['after']['target_visible'] else 'no'
    return (
        '\n\nSECTION: VISIBILITY RECOVERY RESULT\n'
        f'The controller executed FIND {outcome["object_type"]} as a counted action '
        f'after the recorded visibility rejection. Target visible now: {visible}.\n'
        'The failed interaction has not been retried. Recheck the current view '
        'and inventory before choosing your next action. If still invisible, '
        'choose a different view or position rather than assuming success.'
    )


def finish_recovery(player, choice, evidence_dir, decision):
    """Save actual navigation outcome separately from the simulator success flag."""
    after = view_state(player.scenario, choice['object_name'])
    error = player.scenario.step_error
    outcome = dict(choice, decision=decision, decision_source='controller_visibility_recovery',
                   model_request_sent=False,
                   official_action_success=player.plan.steps[-1].action_success,
                   after=after,
                   pose_changed=choice['before']['agent'] != after['agent'],
                   image_changed=choice['before']['image_pixels_sha256'] != after['image_pixels_sha256'],
                   error=None if error is None else error.error_msg)
    player.visibility_recovery_outcome = outcome
    path = evidence_dir / f'decision_{decision:04d}_recovery.json'
    path.write_text(json.dumps(outcome, indent=2) + '\n')
    return outcome
