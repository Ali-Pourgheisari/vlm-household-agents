"""Verified state and an early inventory guard for an isolated AsgardBench arm.

No model-generated memory, hidden object locations, or inferred successful actions
are used as state. This module never executes or substitutes an action.
"""


def capture_state(scenario):
    metadata = scenario.controller.last_event.metadata
    inventory = metadata.get('inventoryObjects')
    known = isinstance(inventory, list)
    objects = {o.get('objectId'): o for o in metadata.get('objects', [])}
    held = []
    if known:
        for item in inventory:
            obj = objects.get(item.get('objectId'), {})
            held.append({'object_id': item.get('objectId'),
                         'object_type': item.get('objectType') or obj.get('objectType') or 'UnknownObject'})
    goals = scenario.raw_plan.goal.action_goals
    sprayed = next((v for k, v in goals.items()
                    if getattr(k, 'value', k) == 'Spray Mirror'), None)
    return {'inventory_known': known, 'held_objects': held,
            'hand_available': not inventory if known else None,
            'mirror_sprayed_task_flag': sprayed if isinstance(sprayed, bool) else None,
            'sources': {'inventory': 'controller.last_event.metadata.inventoryObjects',
                        'mirror_sprayed_task_flag': 'raw_plan.goal.action_goals[Spray Mirror]'}}


def state_block(state, last_failure=None):
    def yes_no(value):
        return 'unknown' if value is None else 'yes' if value else 'no'
    holding = (', '.join(o['object_type'] for o in state['held_objects']) or 'nothing'
               ) if state['inventory_known'] else 'unknown'
    lines = ['SECTION: VERIFIED CURRENT STATE',
             f'Holding: {holding}',
             f'Hand available: {yes_no(state["hand_available"])}',
             'Mirror sprayed (benchmark task flag, not per-instance): '
             + yes_no(state['mirror_sprayed_task_flag'])]
    if last_failure:
        lines.append('Last action failure: ' + str(last_failure))
    lines.append('Use this recorded state to check your next action. Proposed plans and descriptions do not change state.')
    return '\n'.join(lines)


def pickup_precondition_error(action, object_type, state):
    if (getattr(action, 'value', action) != 'pickup'
            or not state['inventory_known'] or state['hand_available']):
        return None
    holding = ', '.join(o['object_type'] for o in state['held_objects'])
    return (f'Pickup rejected: cannot pick up {object_type}; your hand is occupied by {holding}. '
            'No action was executed. Choose another action consistent with the current state.')
