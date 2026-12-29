"""Reject wrong failures/provenance and preserve fixed TRAIN-only coverage."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from coffee_recovery_curriculum import declaration, validate_declaration, check_prefix_step, ready, KINDS


class CurriculumTests(unittest.TestCase):
    def episode(self, scene='FloorPlan7', kind='occupied_hand'):
        value = declaration(kind, 'SoapBottle' if scene == 'FloorPlan7' else 'Pot')
        return dict(id=scene + '_' + kind, scene=scene, split='train', condition='Mug(d)',
                    phase='preparation', controlled_recovery=value)

    def row(self, kind):
        value = declaration(kind, 'SoapBottle'); index = len(value['prefix'])
        errors = {'occupied_hand': 'Pickup rejected: cannot pick up DishSponge; your hand is occupied by Mug.',
                  'visibility': 'Cannot pick up DishSponge_123 as it is not visible.',
                  'missing_candidate': 'No candidate objects for action find with specifier Types: SoapBottle'}
        objects = [{'objectType': 'Mug', 'isPickedUp': kind == 'occupied_hand', 'visible': True},
                   {'objectType': 'DishSponge', 'isPickedUp': False, 'visible': False}]
        return value, dict(index=index, action='find' if kind == 'missing_candidate' else 'pickup',
            object_type=value['target'], success=False, error=errors[kind],
            before=dict(objects=objects, inventory=[{'objectType': 'Mug'}] if kind == 'occupied_hand' else []))

    def test_six_predeclared_train_cases(self):
        episodes = [self.episode(scene, k) for scene in ('FloorPlan7', 'FloorPlan12') for k in KINDS]
        for e in episodes: validate_declaration(e['controlled_recovery'], e)
        results = [dict(id=e['id'], state='accepted', controlled_recovery_verified=True,
                        real_learner_state_verified=False, full_task_verified=True,
                        independent_replay_verified=True) for e in episodes]
        self.assertTrue(ready(results, episodes))
        for key in ('controlled_recovery_verified', 'full_task_verified', 'independent_replay_verified'):
            bad = copy.deepcopy(results); bad[0][key] = False
            self.assertFalse(ready(bad, episodes))
        bad = copy.deepcopy(results); bad[0]['real_learner_state_verified'] = True
        self.assertFalse(ready(bad, episodes)); self.assertFalse(ready(results[:-1], episodes))
        self.assertFalse(ready(results, episodes[::-1]))

    def test_heldout_and_modified_prefix_rejected(self):
        for scene in ('FloorPlan2', 'FloorPlan28'):
            e = self.episode(); e['scene'] = scene
            with self.assertRaises(ValueError): validate_declaration(e['controlled_recovery'], e)
        e = self.episode(); e['controlled_recovery']['prefix'][-1] = 'Action: PICKUP SaltShaker'
        with self.assertRaises(ValueError): validate_declaration(e['controlled_recovery'], e)

    def test_actual_declared_errors_match(self):
        for kind in KINDS:
            value, row = self.row(kind); check_prefix_step(value, row['index'], row)

    def test_unrelated_error_or_success_never_qualifies(self):
        for kind in KINDS:
            value, row = self.row(kind)
            with self.assertRaises(ValueError): check_prefix_step(value, row['index'], dict(row, success=True))
            with self.assertRaises(ValueError): check_prefix_step(value, row['index'], dict(row, error='parser failure'))

    def test_wrong_physical_preconditions_rejected(self):
        value, row = self.row('occupied_hand'); row['before']['inventory'] = []
        with self.assertRaises(ValueError): check_prefix_step(value, row['index'], row)
        value, row = self.row('visibility'); row['before']['objects'][1]['visible'] = True
        with self.assertRaises(ValueError): check_prefix_step(value, row['index'], row)
        value, row = self.row('missing_candidate'); row['before']['objects'].append({'objectType': 'SoapBottle'})
        with self.assertRaises(ValueError): check_prefix_step(value, row['index'], row)

    def test_setup_failure_and_wrong_command_rejected(self):
        value, row = self.row('occupied_hand')
        with self.assertRaises(ValueError): check_prefix_step(value, 1, dict(row, index=1, action='find', object_type='Mug'))
        with self.assertRaises(ValueError): check_prefix_step(value, row['index'], dict(row, object_type='Mug'))

    def test_insufficient_unique_correction_targets_blocks(self):
        from coffee_takeover_dataset import select_positions
        with self.assertRaises(ValueError): select_positions(9, 10, [2])
        positions = select_positions(28, 10, [16])
        self.assertTrue({0, 16, 27}.issubset(positions)); self.assertEqual(len(set(positions)), 10)


if __name__ == '__main__': unittest.main()
