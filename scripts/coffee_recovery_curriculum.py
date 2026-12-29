"""Declared training mistakes and verification; never executes simulator actions."""
import re

KINDS = ('occupied_hand', 'visibility', 'missing_candidate')
MODE = 'controlled_failure_curriculum_v1'


def declaration(kind, missing_target):
    prefixes = {
        'occupied_hand': ['Action: FIND Mug', 'Action: PICKUP Mug', 'Action: PICKUP DishSponge'],
        'visibility': ['Action: PICKUP DishSponge'],
        'missing_candidate': [f'Action: FIND {missing_target}'],
    }
    return dict(schema=MODE, kind=kind, prefix=prefixes[kind],
                target=missing_target if kind == 'missing_candidate' else 'DishSponge')


def validate_declaration(value, episode):
    if isinstance(value, dict) and value.get('schema') == 'controlled_compound_recovery_v1':
        from coffee_compound_recovery import validate
        return validate(value, episode)
    if (not isinstance(value, dict) or value.get('schema') != MODE
            or value.get('kind') not in KINDS or episode.get('split') != 'train'
            or episode.get('scene') not in ('FloorPlan7', 'FloorPlan12')
            or episode.get('phase') != 'preparation' or episode.get('condition') != 'Mug(d)'
            or episode.get('controlled_recovery') != value):
        raise ValueError('Invalid controlled TRAIN-only curriculum declaration')
    target = {'FloorPlan7': 'SoapBottle', 'FloorPlan12': 'Pot'}[episode['scene']]
    if value != declaration(value['kind'], target):
        raise ValueError('Controlled failure/prefix differs from fixed protocol')


def check_prefix_step(value, index, step):
    prefix = value['prefix']
    if not 1 <= index <= len(prefix):
        raise ValueError('Controlled prefix index outside declaration')
    command = re.fullmatch(r'Action: ([A-Z_]+) ([A-Za-z]+)', prefix[index - 1])
    if (step.get('index') != index or command[1].lower() != step.get('action')
            or command[2] != step.get('object_type')):
        raise ValueError('Executed controlled action differs from declaration')
    if value.get('schema') == 'controlled_compound_recovery_v1':
        from coffee_compound_recovery import check_result
        return check_result(value, index, step)
    if index < len(prefix):
        if step.get('success') is not True or step.get('error') is not None:
            raise ValueError('Curriculum setup action failed')
        return
    error = step.get('error') or ''
    if step.get('success') is not False:
        raise ValueError('Declared failure did not occur')
    before = step['before']; objects = before['objects']; inventory = before.get('inventory')
    target = value['target']; kind = value['kind']
    if not isinstance(inventory, list):
        raise ValueError('Missing actual inventory evidence')
    if kind == 'occupied_hand':
        valid = (len(inventory) == 1 and any(o['objectType'] == 'Mug' and o['isPickedUp']
                 for o in objects) and error.startswith('Pickup rejected:')
                 and 'your hand is occupied by Mug' in error)
    elif kind == 'visibility':
        choices = [o for o in objects if o['objectType'] == target]
        valid = (not inventory and bool(choices) and all(o['visible'] is False for o in choices)
                 and error.startswith('Cannot pick up ') and 'as it is not visible.' in error)
    else:
        valid = (not inventory and not any(o['objectType'] == target for o in objects)
                 and error == f'No candidate objects for action find with specifier Types: {target}')
    if not valid:
        raise ValueError('Controlled failure reason or physical preconditions do not match')


def ready(results, episodes):
    """Six accepted variants of two starts; never six independent starts."""
    expected = {(scene, kind) for scene in ('FloorPlan7', 'FloorPlan12') for kind in KINDS}
    return (len(results) == len(episodes) == 6
            and {(e['scene'], e['controlled_recovery']['kind']) for e in episodes} == expected
            and [r.get('id') for r in results] == [e['id'] for e in episodes]
            and all(r.get('state') == 'accepted' and r.get('controlled_recovery_verified') is True
                    and r.get('real_learner_state_verified') is False
                    and r.get('full_task_verified') is True
                    and r.get('independent_replay_verified') is True for r in results))
