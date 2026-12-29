"""Fixed additional natural starts preserve training sources and prior cases."""
import copy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from coffee_training_common import read, write, sha
from collect_coffee_takeovers import collection_plan, file_inventory, stripped_reference
from coffee_takeover_extension import EXTENSION_CASES, ORIGINAL_CASES, extension_plan


class ExtensionPlanTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.pilot = Path(temporary.name)
        cases = [(source, scene, condition, seed, 1)
                 for source, _, scene, condition, seed in ORIGINAL_CASES]
        cases += [(source, scene, condition, seed, count)
                  for _, source, scene, condition, seed, count in EXTENSION_CASES]
        self.episodes = []
        for source, scene, condition, seed, count in cases:
            self.episodes.append(dict(id=source, scene=scene, condition=condition,
                                      split='train', seed=seed))
            bundle = self.pilot / 'episodes' / source
            write(bundle / 'verification.json', dict(summary={'ready_for_recording': True},
                  source_unchanged=True, external_unchanged=True, scene=scene,
                  condition=condition, parent_random_seed=seed, original_reference_steps=count))
            write(bundle / 'generate/dataset/native/plan.json', dict(name=source, scene=scene,
                  goal={'original': True}, steps=[{'pose': {'original_pose': seed}}] * count))
            write(bundle / 'generate/dataset/new_plans/native/plan.json', {'packaged': True})
        write(self.pilot / 'collection_plan.json', {'episodes': self.episodes})

    def mutate_verification(self, source, field, value):
        path = self.pilot / 'episodes' / source / 'verification.json'
        data = read(path)
        if field == 'ready_for_recording':
            data['summary'][field] = value
        else:
            data[field] = value
        write(path, data)

    def test_exact_two_predeclared_cases_append_without_mutating_original_seven_or_sources(self):
        original = collection_plan(self.pilot, include_brewing_retention=True)
        files = file_inventory(self.pilot)
        result = extension_plan(self.pilot)
        self.assertEqual([(e['id'], e['source_episode_id'], e['phase'], e['seed']) for e in result],
                         [('takeover_08', 'coffee_05', 'brewing', 2026121805),
                          ('takeover_09', 'coffee_07', 'brewing', 2026121807)])
        self.assertTrue(all(e['split'] == 'train' for e in result))
        self.assertEqual(collection_plan(self.pilot, include_brewing_retention=True), original)
        self.assertEqual([e['id'] for e in original + result],
                         [f'takeover_{n:02d}' for n in range(1, 10)])
        self.assertEqual(file_inventory(self.pilot), files)

    def test_native_reference_hash_count_pose_and_goals_are_preserved(self):
        for entry, count in zip(extension_plan(self.pilot), (32, 52)):
            native = read(entry['native_plan'])
            reference, actual = stripped_reference(native)
            self.assertEqual(actual, count)
            self.assertEqual(entry['native_plan_sha256'], sha(entry['native_plan']))
            self.assertEqual(reference['initial_pose'], native['steps'][0]['pose'])
            self.assertEqual(reference['goal'], native['goal'])
            self.assertEqual(reference['step_count'], count)
            self.assertNotIn('steps', reference)

    def test_partition_scene_condition_and_seed_drift_are_rejected(self):
        original = copy.deepcopy(self.episodes)
        for field, value in [('split', 'validation'), ('scene', 'FloorPlan28'),
                             ('condition', 'has_coffee'), ('seed', 999)]:
            with self.subTest(field=field):
                episodes = copy.deepcopy(original)
                next(e for e in episodes if e['id'] == 'coffee_05')[field] = value
                write(self.pilot / 'collection_plan.json', {'episodes': episodes})
                with self.assertRaisesRegex(ValueError, 'TRAIN source identity'):
                    extension_plan(self.pilot)
        write(self.pilot / 'collection_plan.json', {'episodes': original})

    def test_failed_or_mismatched_original_verification_is_rejected(self):
        path = self.pilot / 'episodes/coffee_05/verification.json'
        original = read(path)
        for field, value in [('ready_for_recording', False), ('source_unchanged', False),
                             ('external_unchanged', False), ('scene', 'FloorPlan19'),
                             ('condition', 'Mug(d)'), ('parent_random_seed', 123)]:
            with self.subTest(field=field):
                write(path, original)
                self.mutate_verification('coffee_05', field, value)
                with self.assertRaisesRegex(ValueError, 'source verification failed'):
                    extension_plan(self.pilot)
        write(path, original)

    def test_native_count_scene_and_missing_pose_cannot_change(self):
        path = self.pilot / 'episodes/coffee_05/generate/dataset/native/plan.json'
        original = read(path)
        for change in ('scene', 'count', 'pose'):
            with self.subTest(change=change):
                native = copy.deepcopy(original)
                if change == 'scene':
                    native['scene'] = 'FloorPlan28'
                elif change == 'count':
                    native['steps'].pop()
                else:
                    native['steps'][0]['pose'] = None
                write(path, native)
                with self.assertRaises(ValueError):
                    extension_plan(self.pilot)
        write(path, original)
        self.mutate_verification('coffee_05', 'original_reference_steps', 31)
        with self.assertRaisesRegex(ValueError, 'reference count differs'):
            extension_plan(self.pilot)

    def test_missing_or_ambiguous_native_plan_fails_closed(self):
        path = self.pilot / 'episodes/coffee_05/generate/dataset/native/plan.json'
        original = read(path)
        path.unlink()
        with self.assertRaisesRegex(ValueError, 'exactly one'):
            extension_plan(self.pilot)
        write(path, original)
        write(path.parent.parent / 'other/plan.json', original)
        with self.assertRaisesRegex(ValueError, 'exactly one'):
            extension_plan(self.pilot)

    def test_prior_case_replacement_or_seed_drift_is_rejected(self):
        original = collection_plan(self.pilot, include_brewing_retention=True)
        changed = copy.deepcopy(original)
        changed[3] = copy.deepcopy(changed[-1])
        with mock.patch('coffee_takeover_extension.collection_plan', return_value=changed):
            with self.assertRaisesRegex(ValueError, 'seven fixed cases'):
                extension_plan(self.pilot)
        changed = copy.deepcopy(original)
        changed[0]['seed'] = 999
        with mock.patch('coffee_takeover_extension.collection_plan', return_value=changed):
            with self.assertRaisesRegex(ValueError, 'seven fixed cases'):
                extension_plan(self.pilot)

    def test_duplicate_source_identity_is_rejected(self):
        write(self.pilot / 'collection_plan.json', {'episodes': self.episodes + [self.episodes[-1]]})
        with self.assertRaisesRegex(ValueError, 'identities must be unique'):
            extension_plan(self.pilot)


if __name__ == '__main__':
    unittest.main()
