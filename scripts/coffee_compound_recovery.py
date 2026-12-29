"""Fixed TRAIN-only histories and evidence checks for interrupted coffee making."""
from coffee_takeover_teacher import verified_progress

MODE = 'controlled_compound_recovery_v1'
STARTS = {
    'FloorPlan12': ('coffee_04', 2026121804,
                    '4b7dd4845f746ffa362cac7bc028225b4dd974765c431023533f6037bc59ac55'),
    'FloorPlan13': ('coffee_07', 2026121807,
                    'c673788c04dbed362bf1fa6bd6d2e878d50616a9fd99c21cc56e16c62af7affc'),
}

# Original TRAIN replay up to the clean mug pickup. Check these against the
# native recordings before launch. Setup actions never become labels.
PICK = ['FIND Mug', 'PICKUP Mug']
EGG = ['PUT CounterTop', 'FIND Egg', 'PICKUP Egg', 'FIND Fridge',
       'OPEN Fridge', 'PUT Fridge', 'CLOSE Fridge']
WASH = ['TOGGLE_ON Faucet', 'CLEAN Mug', 'TOGGLE_OFF Faucet', 'PUT CounterTop'] + PICK
NATIVE = {
    'FloorPlan12': PICK + EGG + ['FIND SinkBasin', 'PICKUP Mug', 'PUT SinkBasin',
                                'PICKUP DishSponge'] + WASH,
    'FloorPlan13': PICK + ['FIND SinkBasin'] + EGG + [
        'FIND SoapBottle', 'PICKUP SoapBottle', 'OPEN Cabinet', 'PUT Cabinet',
        'CLOSE Cabinet', 'FIND Potato', 'PICKUP Potato', 'FIND Fridge',
        'OPEN Fridge', 'PUT Fridge', 'CLOSE Fridge', 'FIND SinkBasin'] + PICK + [
        'FIND SinkBasin', 'PUT SinkBasin', 'FIND DishSponge', 'PICKUP DishSponge',
        'FIND Faucet'] + WASH,
}


def require(test, message):
    if not test:
        raise ValueError(message)


def episode(scene, phase):
    source, seed, _ = STARTS[scene]
    route = NATIVE[scene]
    if phase == 'preparation':
        # Clear the three obstructions first in FloorPlan13. The dirty mug
        # must still need a wash after the rejected machine activation.
        prefix = route[:2 if scene == 'FloorPlan12' else 24]
        n = len(prefix)
        prefix += ['DRINK Mug', 'FIND CoffeeMachine', 'PUT CoffeeMachine',
                   'TOGGLE_ON CoffeeMachine', 'FIND Mug', 'PICKUP Mug',
                   'PICKUP DishSponge', 'FIND Fridge', 'PUT CoffeeMachine']
        errors = [n + 1, n + 4, n + 7, n + 9]
    elif phase == 'brewing':
        # Insert rejections into the original wash route. The last two
        # placements face an invisible machine on either side of the wash.
        split = route.index('PUT CounterTop')
        prefix = route[:2] + ['DRINK Mug', 'PICKUP DishSponge', 'EMPTY Mug']
        prefix += route[2:split] + ['PUT CoffeeMachine']
        errors = [3, 4, 5, len(prefix)]
        prefix += route[split:] + ['PUT CoffeeMachine']
        errors.append(len(prefix))
    else:
        raise ValueError('Unknown recovery phase')
    return dict(id=f'compound_{source[-2:]}_{phase}', source_episode_id=source, scene=scene,
                seed=seed, condition='Mug(d)', split='train', phase=phase,
                controlled_recovery=dict(schema=MODE, kind=phase, failure_indices=errors,
                                         prefix=['Action: ' + action for action in prefix]))


def cases():
    return [episode(scene, phase) for scene in STARTS for phase in ('preparation', 'brewing')]


def validate(value, case):
    require(case in cases() and case['controlled_recovery'] == value,
            'Expected the fixed TRAIN scene, seed, phase and complete scripted prefix')


def one(state, kind):
    matches = [o for o in state['objects'] if o['objectType'] == kind]
    require(len(matches) == 1, f'Expected one {kind}')
    return matches[0]


def held_empty(state, dirty):
    mug = one(state, 'Mug')
    require([o['objectType'] for o in state['inventory']] == ['Mug']
            and mug['isPickedUp'] is True and mug['isDirty'] is dirty
            and mug['isFilledWithLiquid'] is False, 'Expected held empty mug in declared wash state')


def check_result(value, index, step):
    if index not in value['failure_indices']:
        require(step['success'] is True and step['error'] is None, 'Unexpected setup failure')
        return
    require(step['success'] is False, 'Declared error did not occur')
    state = step['before']
    mug, machine = one(state, 'Mug'), one(state, 'CoffeeMachine')
    error = step['error'] or ''
    action = step['action']
    if action == 'toggle_on':
        require(state['inventory'] == [] and mug['isPickedUp'] is False and mug['isDirty'] is True
                and any('CoffeeMachine' in p for p in mug['parentReceptacles'] or [])
                and machine['isToggled'] is False
                and error == f"Cannot toggle {machine['name']} as the mug is dirty.",
                'Expected dirty mug rejection at the coffee machine')
        return
    dirty = not (value['kind'] == 'brewing' and index == len(value['prefix']))
    held_empty(state, dirty)
    held_empty(step['after'], dirty)
    if action == 'put':
        require(machine['visible'] is False
                and error == f"Cannot PUT in {machine['name']} as it is not visible.",
                'Expected placement rejection for the unseen coffee machine')
    elif action == 'pickup':
        require(error.startswith('Pickup rejected: cannot pick up DishSponge; your hand is occupied by Mug.'),
                'Expected occupied-hand rejection')
    else:
        require(action in ('drink', 'empty') and error == f"{mug['name']} is not filled with liquid.",
                'Expected empty mug rejection')


def verify_recovery(case, steps):
    """Additional positive evidence required in both live and independent runs."""
    value = case['controlled_recovery']
    validate(value, case)
    start = len(value['prefix'])
    require([s['index'] for s in steps if s['success'] is False] == value['failure_indices'],
            'Unexpected number or timing of failures')
    actions = [(s['action'], s['object_type']) for s in steps]
    placement = actions.index(('put', 'SinkBasin'))
    if case['phase'] == 'preparation':
        require(placement == start + 1 and actions[start] == ('find', 'SinkBasin'),
                'Expected teacher to find the sink and put down the dirty mug')
        held_empty(steps[placement]['before'], True)
        require(one(steps[placement]['before'], 'CoffeeMachine')['visible'] is False,
                'Machine must be out of view at the sink')
    brew = actions.index(('find', 'CoffeeMachine'), start)
    if case['phase'] == 'brewing':
        require(brew == start, 'Teacher did not immediately find the unseen machine')
    require(actions[brew + 1:brew + 3] == [('put', 'CoffeeMachine'), ('toggle_on', 'CoffeeMachine')],
            'Missing successful placement and brew after navigation')
    held_empty(steps[brew]['before'], False)
    require(one(steps[brew]['before'], 'CoffeeMachine')['visible'] is False,
            'Missing post-wash machine visibility contrast')
    washes = [s['index'] for s in steps[placement:brew]
              if one(s['before'], 'Mug')['isDirty'] is True
              and one(s['after'], 'Mug')['isDirty'] is False]
    filled = one(steps[brew + 2]['after'], 'Mug')
    progress = verified_progress(steps)
    require(washes and filled['isFilledWithLiquid'] is True and filled['fillLiquid'] == 'coffee'
            and progress.consumed_mug == filled['name'] and progress.drink_index > brew + 2
            and progress.post_drink_clean_verified, 'Missing wash, actual brew, drink or cleanup')
    return dict(failures=len(value['failure_indices']), sink_placement=placement + 1,
                washed=washes[0], find_machine=brew + 1, brewed=brew + 3,
                drank=progress.drink_index + 1, cleaned=progress.post_clean_index + 1)
