"""Full reported state, not small render differences, controls physical equality."""
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from coffee_replay_state import (SCHEMA, physical_snapshot, snapshot_metadata,
                                validate_snapshot, snapshot_hash, compare_snapshots,
                                require_equal_snapshots, compare_image_hashes,
                                NONPHYSICAL_METADATA_FIELDS)


LEGACY_FIELDS = ('name', 'objectType', 'isDirty', 'isFilledWithLiquid', 'fillLiquid',
                 'isPickedUp', 'parentReceptacles', 'isToggled', 'isOpen', 'visible')


def metadata():
    mug = dict(objectId='Mug|1', name='Mug_1', objectType='Mug',
               position=dict(x=1.0, y=0.9, z=2.0), rotation=dict(x=0.0, y=90.0, z=0.0),
               isDirty=True, isFilledWithLiquid=False, fillLiquid=None,
               isPickedUp=False, parentReceptacles=['SinkBasin|1'],
               isToggled=False, isOpen=False, visible=True, pickupable=True,
               openable=False, receptacle=False, receptacleObjectIds=[],
               axisAlignedBoundingBox=dict(center=dict(x=1.0, y=0.9, z=2.0),
                                           size=dict(x=0.1, y=0.2, z=0.1)),
               objectOrientedBoundingBox={'cornerPoints': [[1.0, 0.9, 2.0]]},
               temperature='RoomTemp', mass=0.3, salientMaterials=['Ceramic'],
               isMoving=False)
    sink = {**copy.deepcopy(mug), 'objectId': 'SinkBasin|1', 'name': 'SinkBasin_1',
            'objectType': 'SinkBasin', 'pickupable': False, 'receptacle': True,
            'receptacleObjectIds': ['Mug|1'], 'parentReceptacles': None}
    return dict(agent=dict(position=dict(x=0.0, y=0.9, z=0.0),
                           rotation=dict(x=0.0, y=90.0, z=0.0),
                           cameraHorizon=20.0, isStanding=True),
                inventoryObjects=[], objects=[mug, sink], sequenceId=17, currentTime=11.44075,
                sceneName='FloorPlan7', lastAction='Pass', lastActionSuccess=True,
                errorMessage='', actionReturn=None, screenWidth=1024, screenHeight=1024,
                cameraPosition=dict(x=0.0, y=1.6, z=0.0),
                unknownFuturePhysicsFlag={'enabled': True})


def audit(meta, goals=None):
    return dict(agent=copy.deepcopy(meta['agent']),
                inventory=copy.deepcopy(meta['inventoryObjects']),
                objects=[{field: obj.get(field) for field in LEGACY_FIELDS}
                         for obj in meta['objects']],
                goals=copy.deepcopy(goals if goals is not None else
                                    {'action_goals': {'Drink Coffee': False}}))


def captured(meta=None, goals=None):
    value = metadata() if meta is None else meta
    return snapshot_metadata(value, audit(value, goals))


class CoffeeReplayStateTests(unittest.TestCase):
    def test_str_enum_goal_keys_use_json_value_without_enum_repr(self):
        from enum import Enum
        class ActionGoal(str, Enum):
            DRINK_COFFEE = 'Drink Coffee'
        meta = metadata()
        enum_audit = audit(meta, {'action_goals': {ActionGoal.DRINK_COFFEE: False}})
        result = snapshot_metadata(meta, enum_audit)
        self.assertEqual(result['audit_state']['goals'], {'action_goals': {'Drink Coffee': False}})
        self.assertEqual(result, snapshot_metadata(meta, json.loads(json.dumps(enum_audit))))

    def test_simulator_dictionary_subclasses_are_unwrapped_without_value_changes(self):
        class MetadataWrapper(dict):
            pass
        meta = metadata()
        wrapped = MetadataWrapper(meta)
        wrapped['agent'] = MetadataWrapper(meta['agent'])
        wrapped['objects'] = [MetadataWrapper(obj) for obj in meta['objects']]
        result = snapshot_metadata(wrapped, audit(wrapped))
        expected = snapshot_metadata(meta, audit(meta))
        self.assertEqual(result, expected)
        self.assertIs(type(result['metadata']), dict)
        self.assertIs(type(result['metadata']['agent']), dict)
        self.assertIs(type(result['metadata']['objects'][0]), dict)

    def test_roundtrip_full_metadata_and_original_summary_are_retained(self):
        meta = metadata()
        result = captured(meta)
        self.assertEqual(result['schema'], SCHEMA)
        self.assertEqual(result['metadata'], {k: v for k, v in meta.items()
                                             if k not in NONPHYSICAL_METADATA_FIELDS})
        self.assertEqual(result['audit_state'], audit(meta))
        self.assertEqual(result['event_bookkeeping'], {'sequenceId': 17, 'currentTime': 11.44075})
        self.assertEqual(result['excluded_metadata_fields'], ['sequenceId', 'currentTime'])
        self.assertEqual(validate_snapshot(json.loads(json.dumps(result))), result)

    def test_capture_is_independent_and_never_mutates_or_calls_engine(self):
        meta = metadata()
        original = copy.deepcopy(meta)
        scenario = SimpleNamespace(controller=SimpleNamespace(last_event=SimpleNamespace(metadata=meta)),
                                   raw_plan=SimpleNamespace(goal=SimpleNamespace(
                                       to_dict=lambda: {'action_goals': {'Drink Coffee': False}})))
        result = physical_snapshot(scenario)
        self.assertEqual(meta, original)
        meta['objects'][0]['isDirty'] = False
        self.assertTrue(result['metadata']['objects'][0]['isDirty'])
        result['audit_state']['objects'][0]['visible'] = False
        self.assertTrue(meta['objects'][0]['visible'])

    def test_identical_snapshots_and_dictionary_key_order_match(self):
        left = captured()
        right = json.loads(json.dumps(left, sort_keys=True))
        result = compare_snapshots(left, right)
        self.assertTrue(result['physical_equal'])
        self.assertEqual(result['difference_count'], 0)
        self.assertEqual(result['left_sha256'], result['right_sha256'])
        require_equal_snapshots(left, right)

    def test_subpixel_object_transform_changes_fail_without_tolerance(self):
        for field in ('position', 'rotation'):
            meta = metadata()
            meta['objects'][0][field]['x'] += 1e-12
            result = compare_snapshots(captured(), captured(meta))
            self.assertFalse(result['physical_equal'])
            self.assertEqual(result['difference_count'], 1)
            self.assertEqual(result['differences'][0]['category'], 'object_transform_or_bounds')
            with self.assertRaisesRegex(ValueError, 'physical state differs'):
                require_equal_snapshots(captured(), captured(meta))

    def test_all_action_state_capability_and_future_fields_are_compared(self):
        for field, value in (('isDirty', False), ('isFilledWithLiquid', True),
                             ('fillLiquid', 'coffee'), ('isToggled', True),
                             ('isOpen', True), ('isPickedUp', True),
                             ('parentReceptacles', None), ('pickupable', False),
                             ('openable', True), ('receptacleObjectIds', ['Egg|1']),
                             ('temperature', 'Hot'), ('mass', 0.31),
                             ('isMoving', True), ('newPhysicsAttribute', True)):
            with self.subTest(field=field):
                meta = metadata()
                meta['objects'][0][field] = value
                self.assertFalse(compare_snapshots(captured(), captured(meta))['physical_equal'])
        meta = metadata()
        meta['unknownFuturePhysicsFlag']['enabled'] = False
        self.assertFalse(compare_snapshots(captured(), captured(meta))['physical_equal'])

    def test_agent_pose_view_inventory_and_object_identity_are_compared(self):
        for field, value in (('cameraHorizon', 20.000001), ('isStanding', False)):
            meta = metadata()
            meta['agent'][field] = value
            self.assertFalse(compare_snapshots(captured(), captured(meta))['physical_equal'])
        meta = metadata()
        meta['agent']['position']['z'] += 0.01
        self.assertEqual(compare_snapshots(captured(), captured(meta))['differences'][0]['category'],
                         'agent_pose_or_view')
        meta = metadata()
        meta['inventoryObjects'] = [{'objectId': 'Mug|1', 'objectType': 'Mug'}]
        self.assertFalse(compare_snapshots(captured(), captured(meta))['physical_equal'])
        meta = metadata()
        meta['objects'][0]['objectId'] = 'Mug|2'
        self.assertFalse(compare_snapshots(captured(), captured(meta))['physical_equal'])

    def test_goals_and_last_engine_action_outcome_are_compared(self):
        result = compare_snapshots(captured(), captured(goals={'action_goals': {'Drink Coffee': True}}))
        self.assertEqual(result['differences'][0]['category'], 'evaluated_goals')
        for field, value in (('lastAction', 'ToggleObjectOn'), ('lastActionSuccess', False),
                             ('errorMessage', 'blocked'), ('actionReturn', ['pose'])):
            meta = metadata()
            meta[field] = value
            result = compare_snapshots(captured(), captured(meta))
            self.assertFalse(result['physical_equal'])
            self.assertEqual(result['differences'][0]['category'], 'engine_action_state')

    def test_object_order_and_bounds_not_silently_discarded(self):
        meta = metadata()
        meta['objects'].reverse()
        self.assertFalse(compare_snapshots(captured(), captured(meta))['physical_equal'])
        meta = metadata()
        meta['objects'][0]['axisAlignedBoundingBox']['size']['x'] += 1e-12
        result = compare_snapshots(captured(), captured(meta))
        self.assertEqual(result['differences'][0]['category'], 'object_transform_or_bounds')

    def test_only_declared_request_and_elapsed_clocks_are_separated_and_recorded(self):
        meta = metadata()
        meta['sequenceId'] += 1
        meta['currentTime'] = 14.30766
        left, right = captured(), captured(meta)
        self.assertNotEqual(left['event_bookkeeping'], right['event_bookkeeping'])
        self.assertTrue(compare_snapshots(left, right)['physical_equal'])
        self.assertEqual(snapshot_hash(left), snapshot_hash(right))
        right['event_bookkeeping']['isDirty'] = False
        with self.assertRaises(ValueError):
            validate_snapshot(right)
        right = captured()
        right['excluded_metadata_fields'].append('unknownFuturePhysicsFlag')
        with self.assertRaises(ValueError):
            validate_snapshot(right)

    def test_image_difference_is_diagnostic_and_does_not_change_physical_hash(self):
        left, right = captured(), captured()
        before = (snapshot_hash(left), snapshot_hash(right))
        result = compare_image_hashes(['a' * 64, 'b' * 64], ['a' * 64, 'c' * 64])
        self.assertFalse(result['image_hashes_equal'])
        self.assertEqual(result['differing_indices'], [1])
        self.assertEqual(result['acceptance_effect'], 'diagnostic_only')
        self.assertEqual(before, (snapshot_hash(left), snapshot_hash(right)))
        self.assertTrue(compare_snapshots(left, right)['physical_equal'])
        with self.assertRaises(ValueError):
            compare_image_hashes(['not-a-hash'], [])

    def test_typed_numeric_equality_and_missing_keys_do_not_hide_differences(self):
        meta = metadata()
        meta['objects'][0]['mass'] = 1
        left = captured(meta)
        meta['objects'][0]['mass'] = 1.0
        self.assertFalse(compare_snapshots(left, captured(meta))['physical_equal'])
        del meta['objects'][0]['salientMaterials']
        result = compare_snapshots(captured(), captured(meta))
        removed = next(d for d in result['differences'] if d['path'].endswith('/salientMaterials'))
        self.assertTrue(removed['left_present'])
        self.assertFalse(removed['right_present'])

    def test_bounded_differences_still_count_all_changes(self):
        meta = metadata()
        meta['objects'][0]['mass'] = 0.31
        meta['objects'][0]['temperature'] = 'Hot'
        result = compare_snapshots(captured(), captured(meta), max_differences=1)
        self.assertEqual(result['difference_count'], 2)
        self.assertEqual(len(result['differences']), 1)
        self.assertTrue(result['truncated'])
        self.assertFalse(compare_snapshots(captured(), captured(meta), 0)['physical_equal'])

    def test_incomplete_legacy_snapshot_is_not_full_physical_evidence(self):
        with self.assertRaises(ValueError):
            validate_snapshot(audit(metadata()))
        for kind in ('objects', 'inventoryObjects', 'agent'):
            meta = metadata()
            del meta[kind]
            with self.assertRaises(ValueError):
                snapshot_metadata(meta, audit(metadata()))
        for field in ('objectId', 'position', 'rotation'):
            meta = metadata()
            del meta['objects'][0][field]
            with self.assertRaises(ValueError):
                snapshot_metadata(meta, audit(meta))

    def test_invalid_floats_duplicate_identity_and_inconsistent_summaries_fail(self):
        for value in (float('nan'), float('inf'), float('-inf')):
            meta = metadata()
            meta['objects'][0]['position']['x'] = value
            with self.assertRaises(ValueError):
                captured(meta)
        meta = metadata()
        meta['objects'][1]['objectId'] = meta['objects'][0]['objectId']
        with self.assertRaises(ValueError):
            captured(meta)
        meta = metadata()
        summary = audit(meta)
        summary['objects'][0]['isDirty'] = False
        with self.assertRaises(ValueError):
            snapshot_metadata(meta, summary)


if __name__ == '__main__':
    unittest.main()
