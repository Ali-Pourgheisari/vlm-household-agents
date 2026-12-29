"""Selection stays deterministic and supervises only verified recovery actions."""
import copy
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from coffee_balanced_dataset import Inputs, physical_coffee_drink, round_robin, select_recovery_window


def record(index, action='find', success=True, excluded=False, coffee=False):
    before = dict(name='Mug_1', objectType='Mug', isPickedUp=True,
                  isFilledWithLiquid=coffee, fillLiquid='coffee' if coffee else None)
    after = dict(before, isFilledWithLiquid=False)
    return {'step': dict(index=index, action=action, object_type='Mug', success=success,
        exclude_training_target=excluded, before={'objects': [before]}, after={'objects': [after]}),
        'sample': {'full_prompt': 'unmodified history'}}


class BalancedDatasetTests(unittest.TestCase):
    def test_round_robin_is_stable_without_replacement(self):
        pools = [['a1', 'a2'], ['b1'], ['c1', 'c2', 'c3']]
        original = copy.deepcopy(pools)
        self.assertEqual(round_robin(pools, 5), ['a1', 'b1', 'c1', 'a2', 'c2'])
        self.assertEqual(pools, original)
        with self.assertRaises(ValueError):
            round_robin(pools, 7)
        self.assertEqual(round_robin([], 0), [])
        self.assertEqual(round_robin(pools, 0), [])

    def test_coffee_cutoff_is_inclusive_and_keeps_full_inputs(self):
        rows = [record(1), record(2, 'drink', False, True), record(3),
                record(4, 'drink', coffee=True), record(5)]
        result = select_recovery_window(rows, first_error=2)
        self.assertEqual([row['step']['index'] for row in result], [3, 4])
        self.assertIs(result[0], rows[2])
        self.assertEqual(result[0]['sample'], {'full_prompt': 'unmodified history'})

    def test_failed_setup_and_scheduled_error_targets_are_excluded(self):
        rows = [record(1), record(2, 'drink', False, True),
                record(3, 'put', True, True), record(4, 'find', False),
                record(5), record(6, 'drink', coffee=True)]
        rows[4]['step']['expected_failure'] = 'scheduled error'
        self.assertEqual([row['step']['index'] for row in select_recovery_window(rows, 2)], [6])

    def test_limit_selects_targets_without_truncating_histories(self):
        rows = [record(i) for i in range(1, 13)] + [record(13, 'drink', coffee=True)]
        result = select_recovery_window(rows, first_error=1, limit=8)
        self.assertEqual([row['step']['index'] for row in result], list(range(2, 10)))
        self.assertIs(result[-1]['sample'], rows[8]['sample'])
        with self.assertRaises(ValueError):
            select_recovery_window(rows[:-1], 1)

    def test_drink_requires_physical_held_coffee_to_empty_transition(self):
        good = record(3, 'drink', coffee=True)['step']
        self.assertTrue(physical_coffee_drink(good))
        changes = [('success', False), ('action', 'empty'), ('object_type', 'Cup')]
        for field, value in changes:
            changed = copy.deepcopy(good); changed[field] = value
            self.assertFalse(physical_coffee_drink(changed))
        for field, value in [('isPickedUp', False), ('fillLiquid', 'water'), ('isFilledWithLiquid', False)]:
            changed = copy.deepcopy(good); changed['before']['objects'][0][field] = value
            self.assertFalse(physical_coffee_drink(changed))
        changed = copy.deepcopy(good); changed['after']['objects'][0]['isFilledWithLiquid'] = True
        self.assertFalse(physical_coffee_drink(changed))

    def test_source_change_after_capture_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'source.json'; path.write_text('{}')
            inputs = Inputs(); inputs.capture(path); inputs.verify()
            path.write_text('{"changed":true}')
            with self.assertRaises(ValueError):
                inputs.verify()


if __name__ == '__main__':
    unittest.main()
