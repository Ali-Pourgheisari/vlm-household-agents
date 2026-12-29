"""Compound TRAIN histories must match their declared errors and physical recovery."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from coffee_compound_recovery import cases, episode, verify_recovery
from coffee_recovery_curriculum import validate_declaration, check_prefix_step


def state(dirty=True, held=True, coffee=False, visible=False):
    return dict(inventory=[dict(objectType='Mug')] if held else [], objects=[
        dict(name='Mug_1', objectType='Mug', isPickedUp=held, isDirty=dirty,
             isFilledWithLiquid=coffee, fillLiquid='coffee' if coffee else None,
             parentReceptacles=[] if held else ['CoffeeMachine|1']),
        dict(name='CoffeeMachine_1', objectType='CoffeeMachine', visible=visible, isToggled=False)])


def step(i, action, before, after=None, error=None):
    verb, target = action.split()
    return dict(index=i, action=verb.lower(), object_type=target, success=error is None,
                error=error, before=before, after=before if after is None else after)


def fixture(phase):
    case = episode('FloorPlan12', phase)
    value = case['controlled_recovery']
    rows = []
    error = {'DRINK': 'Mug_1 is not filled with liquid.',
             'EMPTY': 'Mug_1 is not filled with liquid.',
             'TOGGLE_ON': 'Cannot toggle CoffeeMachine_1 as the mug is dirty.',
             'PUT': 'Cannot PUT in CoffeeMachine_1 as it is not visible.',
             'PICKUP': 'Pickup rejected: cannot pick up DishSponge; your hand is occupied by Mug.'}
    for i, action in enumerate(value['prefix'], 1):
        command = action.removeprefix('Action: ')
        name = command.split()[0]
        before = state(dirty=phase == 'preparation' or i != len(value['prefix']), held=name != 'TOGGLE_ON')
        after = state(False, False) if command == 'CLEAN Mug' else None
        rows.append(step(i, command, before, after, error[name] if i in value['failure_indices'] else None))
    if phase == 'preparation':
        rows.extend([step(12, 'FIND SinkBasin', state()), step(13, 'PUT SinkBasin', state()),
                     step(14, 'CLEAN Mug', state(True, False), state(False, False))])
    for command, before, after in [
            ('FIND CoffeeMachine', state(False), state(False, visible=True)),
            ('PUT CoffeeMachine', state(False, visible=True), state(False, False)),
            ('TOGGLE_ON CoffeeMachine', state(False, False), state(False, False, True)),
            ('PICKUP Mug', state(False, False, True), state(False, True, True)),
            ('DRINK Mug', state(False, True, True), state()),
            ('CLEAN Mug', state(True, False), state(False, False))]:
        rows.append(step(len(rows) + 1, command, before, after))
    return case, rows


class CompoundTests(unittest.TestCase):
    def test_exact_train_cases(self):
        plan = cases()
        self.assertEqual(len(plan), 4)
        self.assertEqual({e['scene'] for e in plan}, {'FloorPlan12', 'FloorPlan13'})
        for e in plan:
            value = e['controlled_recovery']
            validate_declaration(value, e)
            for key, wrong in [('scene', 'FloorPlan28'), ('seed', 0), ('split', 'validation'),
                               ('source_episode_id', 'coffee_01'), ('condition', 'empty')]:
                with self.assertRaises(ValueError):
                    validate_declaration(value, dict(e, **{key: wrong}))
            value['prefix'].pop()
            with self.assertRaises(ValueError):
                validate_declaration(value, e)

    def test_script_is_context_then_actual_drink_and_cleanup(self):
        for phase, n in [('preparation', 4), ('brewing', 5)]:
            case, rows = fixture(phase)
            value = case['controlled_recovery']
            for row in rows[:len(value['prefix'])]:
                check_prefix_step(value, row['index'], row)
            evidence = verify_recovery(case, rows)
            self.assertEqual(evidence['failures'], n)
            self.assertLess(evidence['washed'], evidence['find_machine'])
            self.assertLess(evidence['brewed'], evidence['drank'])

    def test_each_failure_is_required(self):
        for phase in ('preparation', 'brewing'):
            case, rows = fixture(phase)
            v = case['controlled_recovery']
            for i in v['failure_indices']:
                row = rows[i - 1]
                for bad in (dict(row, success=True), dict(row, error='other'), dict(row, object_type='Egg')):
                    with self.assertRaises(ValueError):
                        check_prefix_step(v, i, bad)
            with self.assertRaises(ValueError):
                check_prefix_step(v, 1, dict(rows[0], success=False, error='other'))

    def test_machine_visibility_inventory_and_wash_state(self):
        case, rows = fixture('brewing')
        v = case['controlled_recovery']
        i = len(v['prefix'])
        for bad in [state(False, visible=True), state(True), state(False, False), state(False, True, True)]:
            with self.assertRaises(ValueError):
                check_prefix_step(v, i, dict(rows[i-1], before=bad))

    def test_skip_brew_and_early_storage_fail(self):
        case, rows = fixture('brewing')
        for change in (-6, -5, -4, -2, -1):
            bad = deepcopy(rows)
            bad[change]['object_type'] = 'Cabinet'
            with self.assertRaises(ValueError):
                verify_recovery(case, bad)

    def test_hidden_machine_at_dirty_sink_and_after_wash(self):
        case, rows = fixture('preparation')
        for index in (12, -6):
            bad = deepcopy(rows)
            bad[index]['before']['objects'][1]['visible'] = True
            with self.assertRaises(ValueError):
                verify_recovery(case, bad)

    def test_wash_and_fill_require_physical_evidence(self):
        case, rows = fixture('preparation')
        for index, wrong in ((13, state(True, False)), (-4, state(False, False))):
            bad = deepcopy(rows)
            bad[index]['after'] = wrong
            with self.assertRaises(ValueError):
                verify_recovery(case, bad)


if __name__ == '__main__':
    unittest.main()
