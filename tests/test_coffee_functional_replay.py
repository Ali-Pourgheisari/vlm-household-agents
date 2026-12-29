"""Functional replay has explicit geometry bounds and exact task/action states."""
import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from coffee_functional_replay import (compare_functional_snapshots,
                                      require_functional_snapshots,
                                      METERS_ABSOLUTE_TOLERANCE)
from coffee_replay_state import require_equal_snapshots
import test_coffee_replay_state as fixtures


def pair_with_change(change):
    meta = fixtures.metadata()
    left = fixtures.captured(meta)
    change(meta)
    return left, fixtures.captured(meta)


class CoffeeFunctionalReplayTests(unittest.TestCase):
    def test_exact_and_clock_only_states_still_match(self):
        left, right = pair_with_change(lambda meta: meta.update(sequenceId=99, currentTime=15.0))
        report = require_functional_snapshots(left, right)
        self.assertTrue(report['strict_physical_equal'])
        self.assertEqual(report['normalization_count'], 0)
        self.assertEqual(report['tolerated_difference_count'], 0)
        self.assertEqual(report['normalization_contract']['excluded_metadata_fields'],
                         ['sequenceId', 'currentTime'])

    def test_only_unique_receptacle_content_membership_is_unordered(self):
        meta = fixtures.metadata()
        meta['objects'][1]['receptacleObjectIds'] = ['Mug|1', 'Egg|1']
        left = fixtures.captured(meta)
        meta['objects'][1]['receptacleObjectIds'].reverse()
        right = fixtures.captured(meta)
        report = require_functional_snapshots(left, right)
        self.assertFalse(report['strict_physical_equal'])
        self.assertEqual(report['normalization_count'], 1)
        self.assertEqual(report['normalizations'][0]['canonical'], ['Egg|1', 'Mug|1'])
        self.assertEqual(report['left_sha256'], compare_functional_snapshots(left, left)['left_sha256'])
        with self.assertRaises(ValueError):
            require_equal_snapshots(left, right)
        for contents in (['Mug|1', 'Mug|1'], ['Mug|1', None], [''], 'Mug|1'):
            meta['objects'][1]['receptacleObjectIds'] = contents
            with self.subTest(contents=contents), self.assertRaisesRegex(ValueError, 'unique nonempty'):
                compare_functional_snapshots(left, fixtures.captured(meta))

    def test_contents_membership_change_is_never_normalized_away(self):
        left, right = pair_with_change(lambda meta: meta['objects'][1].update(
            receptacleObjectIds=['Egg|1']))
        report = compare_functional_snapshots(left, right)
        self.assertFalse(report['functional_equal'])
        self.assertEqual(report['normalization_count'], 0)
        with self.assertRaisesRegex(ValueError, 'functional state differs'):
            require_functional_snapshots(left, right)

    def test_only_derived_object_bounds_have_declared_micrometre_tolerance(self):
        paths = [
            (lambda meta: meta['objects'][0]['axisAlignedBoundingBox']['size'], 'x',
             METERS_ABSOLUTE_TOLERANCE, 'meters'),
            (lambda meta: meta['objects'][0]['axisAlignedBoundingBox']['center'], 'y',
             METERS_ABSOLUTE_TOLERANCE, 'meters'),
        ]
        for target, key, bound, unit in paths:
            with self.subTest(key=key, unit=unit):
                left, right = pair_with_change(lambda meta: target(meta).__setitem__(
                    key, target(meta)[key] + bound / 2))
                report = require_functional_snapshots(left, right)
                self.assertGreater(report['tolerated_difference_count'], 0)
                self.assertTrue(all(item['unit'] == unit for item in report['tolerated_differences']))
                left, right = pair_with_change(lambda meta: target(meta).__setitem__(
                    key, target(meta)[key] + bound * 2))
                self.assertFalse(compare_functional_snapshots(left, right)['functional_equal'])

    def test_bbox_corners_respect_bound_and_distance_stays_exact(self):
        meta = fixtures.metadata()
        meta['objects'][0]['distance'] = 1.0
        left = fixtures.captured(meta)
        meta['objects'][0]['objectOrientedBoundingBox']['cornerPoints'][0][1] += 2.4e-7
        report = require_functional_snapshots(left, fixtures.captured(meta))
        self.assertEqual(report['tolerated_difference_count'], 1)
        meta['objects'][0]['distance'] += 1e-12
        self.assertFalse(compare_functional_snapshots(left, fixtures.captured(meta))['functional_equal'])

    def test_root_poses_rotations_and_camera_view_remain_exact_below_bbox_tolerance(self):
        for target, key in ((lambda meta: meta['objects'][0]['position'], 'x'),
                            (lambda meta: meta['objects'][0]['rotation'], 'y'),
                            (lambda meta: meta['agent']['position'], 'z'),
                            (lambda meta: meta['agent']['rotation'], 'y'),
                            (lambda meta: meta['agent'], 'cameraHorizon'),
                            (lambda meta: meta['cameraPosition'], 'y')):
            with self.subTest(key=key):
                left, right = pair_with_change(lambda meta: target(meta).__setitem__(
                    key, target(meta)[key] + 1e-12))
                self.assertFalse(compare_functional_snapshots(left, right)['functional_equal'])

    def test_discrete_states_goals_engine_actions_and_unknown_fields_stay_exact(self):
        for field, value in (('isDirty', False), ('isFilledWithLiquid', True),
                             ('fillLiquid', 'coffee'), ('isToggled', True), ('isOpen', True),
                             ('isPickedUp', True), ('pickupable', False), ('mass', 0.300000000001),
                             ('temperature', 'Hot'), ('futureGeometry', {'position': 1e-12})):
            with self.subTest(field=field):
                left, right = pair_with_change(lambda meta: meta['objects'][0].__setitem__(field, value))
                self.assertFalse(compare_functional_snapshots(left, right)['functional_equal'])
        for field, value in (('lastAction', 'ToggleObjectOn'), ('lastActionSuccess', False),
                             ('errorMessage', 'blocked'), ('actionReturn', 1e-12),
                             ('unknownTime', 1e-12), ('unknownDistance', 1e-12)):
            with self.subTest(field=field):
                left, right = pair_with_change(lambda meta: meta.__setitem__(field, value))
                self.assertFalse(compare_functional_snapshots(left, right)['functional_equal'])
        left = fixtures.captured()
        right = fixtures.captured(goals={'action_goals': {'Drink Coffee': True}})
        self.assertFalse(compare_functional_snapshots(left, right)['functional_equal'])

    def test_global_object_inventory_and_parent_order_remain_exact(self):
        left, right = pair_with_change(lambda meta: meta['objects'].reverse())
        self.assertFalse(compare_functional_snapshots(left, right)['functional_equal'])
        meta = fixtures.metadata()
        meta['objects'][0]['parentReceptacles'] = ['SinkBasin|1', 'CounterTop|1']
        meta['inventoryObjects'] = [{'objectId': 'Mug|1'}, {'objectId': 'SinkBasin|1'}]
        left = fixtures.captured(meta)
        meta['objects'][0]['parentReceptacles'].reverse()
        self.assertFalse(compare_functional_snapshots(left, fixtures.captured(meta))['functional_equal'])
        meta['objects'][0]['parentReceptacles'].reverse()
        meta['inventoryObjects'].reverse()
        self.assertFalse(compare_functional_snapshots(left, fixtures.captured(meta))['functional_equal'])

    def test_missing_fields_and_numeric_type_changes_are_not_tolerated(self):
        meta = fixtures.metadata()
        left = fixtures.captured(meta)
        del meta['objects'][0]['mass']
        self.assertFalse(compare_functional_snapshots(left, fixtures.captured(meta))['functional_equal'])
        meta = fixtures.metadata()
        meta['objects'][0]['position']['x'] = 1
        self.assertFalse(compare_functional_snapshots(left, fixtures.captured(meta))['functional_equal'])
        with self.assertRaises(ValueError):
            compare_functional_snapshots(left, None)

    def test_bounded_reports_count_every_difference_without_mutating_sources(self):
        left, right = pair_with_change(lambda meta: meta['objects'][0]['axisAlignedBoundingBox']
                                      ['size'].update(x=0.1000001))
        original = copy.deepcopy((left, right))
        report = compare_functional_snapshots(left, right, max_differences=0)
        self.assertTrue(report['functional_equal'])
        self.assertEqual(report['tolerated_difference_count'], 1)
        self.assertEqual(report['tolerated_differences'], [])
        self.assertTrue(report['truncated'])
        self.assertEqual((left, right), original)
        report['normalization_contract']['meters_absolute_tolerance'] = 1.0
        self.assertEqual(compare_functional_snapshots(left, right)['normalization_contract']
                         ['meters_absolute_tolerance'], 1e-6)

    def test_synthetic_observed_pattern_has_two_permutations_and_ten_tiny_obb_deltas(self):
        meta = fixtures.metadata()
        for obj in meta['objects']:
            obj['receptacleObjectIds'] = ['Mug|1', 'Egg|1', 'Apple|1']
        meta['objects'][0]['objectOrientedBoundingBox']['cornerPoints'] = [[0.0, 0.5, 1.0] for _ in range(8)]
        left = fixtures.captured(meta)
        for obj in meta['objects']:
            obj['receptacleObjectIds'][1:] = reversed(obj['receptacleObjectIds'][1:])
        corners = meta['objects'][0]['objectOrientedBoundingBox']['cornerPoints']
        for index in range(8):
            corners[index][1] += 2e-7
        corners[2][0] += 2.4e-7
        corners[5][0] += 2.4e-7
        right = fixtures.captured(meta)
        report = require_functional_snapshots(left, right)
        self.assertEqual(report['strict_difference_count'], 14)
        self.assertEqual(report['normalization_count'], 2)
        self.assertEqual(report['tolerated_difference_count'], 10)
        self.assertEqual(report['difference_count'], 0)
        with self.assertRaises(ValueError):
            require_equal_snapshots(left, right)

    def test_preserved_real_initial_proof_supports_the_predeclared_contract(self):
        root = (Path(__file__).resolve().parents[1] /
                'results/coffee_learner_takeover_v2_20261223T163708+0100/episodes/takeover_01')
        if not (root / 'live/audit.json').is_file():
            self.skipTest('Optional preserved diagnostic proof is not available in this checkout')
        left = json.loads((root / 'live/audit.json').read_text())['initial_physical']
        right = json.loads((root / 'tape/audit.json').read_text())['initial_physical']
        report = require_functional_snapshots(left, right)
        self.assertEqual(report['strict_difference_count'], 14)
        self.assertEqual(report['normalization_count'], 2)
        self.assertEqual(report['tolerated_difference_count'], 10)
        with self.assertRaises(ValueError):
            require_equal_snapshots(left, right)


if __name__ == '__main__':
    unittest.main()
