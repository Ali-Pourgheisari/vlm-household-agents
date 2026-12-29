"""Takeovers require real failures and successful physical coffee evidence."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from coffee_takeover_runtime import actual_drink, failure_phase, check_tape_input


def mug(dirty=False, filled=False, liquid=None, held=False):
    return {'name': 'Mug_a', 'objectType': 'Mug', 'isDirty': dirty,
            'isFilledWithLiquid': filled, 'fillLiquid': liquid, 'isPickedUp': held}


class TakeoverRuntimeTests(unittest.TestCase):
    def test_only_executed_failure_is_eligible(self):
        row = dict(action='put', success=True, before={'objects': [mug(dirty=True)]})
        self.assertIsNone(failure_phase(row, []))
        row['success'] = False
        self.assertEqual(failure_phase(row, []), 'preparation')
        row['before']['objects'][0]['isDirty'] = False
        self.assertEqual(failure_phase(row, []), 'brewing')

    def test_cleanup_requires_actual_successful_held_coffee_consumption(self):
        drink = dict(action='drink', object_type='Mug', success=True,
                     before={'objects': [mug(filled=True, liquid='coffee', held=True)]},
                     after={'objects': [mug(dirty=True)]})
        self.assertTrue(actual_drink(drink))
        failure = dict(success=False, before={'objects': [mug(dirty=True)]})
        self.assertEqual(failure_phase(failure, [drink]), 'cleanup')
        drink['success'] = False
        self.assertEqual(failure_phase(failure, [drink]), 'preparation')
        drink['success'] = True
        drink['before']['objects'][0]['fillLiquid'] = 'water'
        self.assertFalse(actual_drink(drink))
        drink['before']['objects'][0]['fillLiquid'] = 'coffee'
        drink['before']['objects'][0]['isPickedUp'] = False
        self.assertFalse(actual_drink(drink))

    def test_unknown_or_ambiguous_mug_does_not_invent_phase(self):
        for objects in ([], [mug(), mug()], [{'objectType': 'Mug'}]):
            self.assertIsNone(failure_phase(dict(success=False, before={'objects': objects}), []))

    def test_response_tape_requires_exact_prompt_and_ordered_images(self):
        recorded = dict(index=2, prompt_sha256='prompt', image_sha256=['previous', 'current'])
        check_tape_input(recorded, recorded.copy())
        for key, value in [('index', 3), ('prompt_sha256', 'changed'),
                           ('image_sha256', ['current', 'previous'])]:
            with self.assertRaises(RuntimeError):
                check_tape_input(recorded, {**recorded, key: value})

    def test_functional_tape_names_its_narrow_state_normalization_and_image_difference(self):
        from test_coffee_replay_state import captured
        source = dict(index=2, prompt_sha256='prompt', image_sha256=['original'],
                      physical=captured())
        source['physical']['metadata']['objects'][1]['receptacleObjectIds'] = ['Mug|1', 'SinkBasin|1']
        current = copy.deepcopy(source)
        current['image_sha256'] = ['rendered-again']
        current['physical']['metadata']['objects'][1]['receptacleObjectIds'].reverse()
        current['physical']['metadata']['objects'][0]['objectOrientedBoundingBox']['cornerPoints'][0][0] += 2e-7
        result = check_tape_input(source, current, 'functional_tape_v3')
        self.assertFalse(result['ordered_image_hashes_equal'])
        self.assertTrue(result['functional_state_check']['functional_equal'])
        self.assertFalse(result['functional_state_check']['strict_physical_equal'])
        self.assertGreater(result['functional_state_check']['tolerated_difference_count'], 0)
        with self.assertRaisesRegex(ValueError, 'physical state differs'):
            check_tape_input(source, current, 'physical_tape_v2')

    def test_functional_tape_preserves_exact_prompt_index_and_object_transform_gates(self):
        from test_coffee_replay_state import captured
        source = dict(index=2, prompt_sha256='prompt', image_sha256=['original'],
                      physical=captured())
        for key, changed in [('index', 3), ('prompt_sha256', 'changed')]:
            with self.subTest(field=key), self.assertRaisesRegex(RuntimeError, key):
                check_tape_input(source, {**source, key: changed}, 'functional_tape_v3')
        current = copy.deepcopy(source)
        current['physical']['metadata']['objects'][0]['position']['x'] += 1e-12
        with self.assertRaisesRegex(ValueError, 'functional state differs'):
            check_tape_input(source, current, 'functional_tape_v3')
        current.pop('physical')
        with self.assertRaisesRegex(ValueError, 'physical-state evidence'):
            check_tape_input(source, current, 'functional_tape_v3')


if __name__ == '__main__':
    unittest.main()
