"""Training-only functional tape retains exact recording and outcome evidence."""
import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import coffee_takeover_export as exporter
from coffee_functional_replay import NORMALIZATION_CONTRACT
import test_coffee_physical_tape_protocol as physical


def snapshots(audit):
    yield audit['initial_physical']
    for decision in audit['decisions']:
        yield decision['physical']
    for step in audit['steps']:
        yield step['before_physical']
        yield step['after_physical']


class CoffeeFunctionalTapeProtocolTests(unittest.TestCase):
    def setUp(self):
        # Compose existing valid fixtures without inheriting their test methods.
        self.physical_fixture = physical.CoffeePhysicalTapeProtocolTests(methodName='runTest')
        self.physical_fixture.setUp()
        self.addCleanup(self.physical_fixture.doCleanups)
        self.fixture = self.physical_fixture.fixture
        reference = self.fixture.load('reference.json')
        reference.update(verification_protocol='functional_tape_v3',
                         functional_normalization_contract=copy.deepcopy(NORMALIZATION_CONTRACT))
        self.fixture.write('reference.json', reference)
        for mode in ('live', 'tape'):
            audit = self.fixture.load(f'{mode}/audit.json')
            audit.update(verification_protocol='functional_tape_v3',
                         functional_normalization_contract=copy.deepcopy(NORMALIZATION_CONTRACT))
            for snapshot in snapshots(audit):
                obj = snapshot['metadata']['objects'][0]
                obj['receptacleObjectIds'] = ['CoffeeMachine|1', 'Cabinet|2']
                obj['objectOrientedBoundingBox'] = {'cornerPoints': [[0.0, 0.5, 1.0] for _ in range(8)]}
                if mode == 'tape':
                    obj['receptacleObjectIds'].reverse()
                    obj['objectOrientedBoundingBox']['cornerPoints'][0][1] += 2e-7
            self.fixture.write(f'{mode}/audit.json', audit)

    def test_v3_accepts_only_declared_functional_differences_and_exports_original_inputs(self):
        self.physical_fixture.change_tape_images()
        fixture = self.fixture
        original_files = {str(path.relative_to(fixture.bundle)): exporter.sha(path)
                          for path in fixture.bundle.rglob('*') if path.is_file()}
        report = fixture.verify()
        self.assertTrue(report['accepted'])
        self.assertEqual(report['verification_protocol'], 'functional_tape_v3')
        self.assertFalse(report['independent_exact_tape_verified'])
        self.assertFalse(report['independent_full_physical_replay_verified'])
        self.assertTrue(report['independent_functional_replay_verified'])
        self.assertEqual(report['functional_normalization_contract'], NORMALIZATION_CONTRACT)
        self.assertEqual(report['functional_comparison_count'], 22)
        boundaries = report['functional_nonexact_boundaries']
        self.assertEqual(len(boundaries), 22)
        self.assertEqual({row['boundary'] for row in boundaries},
                         {'initial'} | {f'{kind}/{index}' for kind in ('decision', 'before', 'after')
                                        for index in range(1, 8)})
        self.assertTrue(all(row['functional_equal'] and row['normalization_count'] == 1
                            and row['tolerated_difference_count'] == 1 for row in boundaries))
        self.assertEqual(report['cross_run_image_difference_decisions'], list(range(1, 8)))
        self.assertEqual(report['actual_coffee_decisions'], {'live': [5], 'tape': [5]})
        self.assertTrue(exporter.export_bundle(fixture.bundle, fixture.output,
                                              fixture.episode, fixture.native)['accepted'])
        episode = exporter.read(fixture.output / 'episodes/student_preparation_7.json')
        live = fixture.load('live/audit.json')
        for sample, provenance in zip(episode['samples'], episode['provenance']):
            source = live['decisions'][provenance['decision'] - 1]
            self.assertEqual(provenance['verification_protocol'], 'functional_tape_v3')
            self.assertEqual(sample['conversations'][0]['value'], '<image>\n' * len(source['images'])
                             + (fixture.bundle / 'live' / source['prompt']).read_text())
            self.assertEqual(sample['conversations'][1]['value'], source['response'])
            for destination, original in zip(sample['image'], source['images']):
                self.assertEqual((fixture.output / destination).read_bytes(),
                                 (fixture.bundle / 'live' / original).read_bytes())
                self.assertNotEqual((fixture.output / destination).read_bytes(),
                                    (fixture.bundle / 'tape' / original).read_bytes())
        self.assertNotIn('NEVER_EXPORT_PRIVILEGED_PHYSICAL_METADATA', json.dumps(episode))
        verification = exporter.read(fixture.output / 'verification/student_preparation_7.json')
        self.assertEqual(verification['functional_nonexact_boundaries'], boundaries)
        self.assertEqual(original_files, {str(path.relative_to(fixture.bundle)): exporter.sha(path)
                                         for path in fixture.bundle.rglob('*') if path.is_file()})

    def test_v3_rejects_geometry_above_bound_and_any_changed_root_position(self):
        fixture = self.fixture
        for boundary in ('initial', 'decision', 'before', 'after'):
            for kind in ('bounds', 'root_position'):
                with self.subTest(boundary=boundary, kind=kind):
                    original = fixture.load('tape/audit.json')
                    audit = copy.deepcopy(original)
                    snapshot = (audit['initial_physical'] if boundary == 'initial' else
                                audit['decisions'][3]['physical'] if boundary == 'decision' else
                                audit['steps'][3][f'{boundary}_physical'])
                    obj = snapshot['metadata']['objects'][0]
                    if kind == 'bounds':
                        obj['objectOrientedBoundingBox']['cornerPoints'][0][1] += 2e-6
                    else:
                        obj['position']['x'] += 1e-12
                    fixture.write('tape/audit.json', audit)
                    with self.assertRaisesRegex(ValueError, 'functional state differs'):
                        fixture.verify()
                    fixture.write('tape/audit.json', original)

    def test_contract_must_be_declared_in_reference_and_both_audits(self):
        fixture = self.fixture
        for relative in ('reference.json', 'live/audit.json', 'tape/audit.json'):
            with self.subTest(relative=relative):
                original = fixture.load(relative)
                changed = copy.deepcopy(original)
                changed.pop('functional_normalization_contract')
                fixture.write(relative, changed)
                with self.assertRaisesRegex(ValueError, 'contract'):
                    fixture.verify()
                fixture.write(relative, original)

    def test_v3_preserves_executed_success_error_and_discrete_goal_checks(self):
        fixture = self.fixture
        for kind in ('success', 'error', 'dirty', 'goals'):
            with self.subTest(kind=kind):
                original = fixture.load('tape/audit.json')
                audit = copy.deepcopy(original)
                original_plan = fixture.load('tape/Test/episode/plan.json')
                plan = copy.deepcopy(original_plan)
                if kind == 'success':
                    audit['steps'][1].update(success=True, error=None)
                    plan['steps'][1]['action_success'] = True
                elif kind == 'error':
                    audit['steps'][1]['error'] = 'Different actual rejection'
                elif kind == 'dirty':
                    step = audit['steps'][3]
                    step['after']['objects'][0]['isDirty'] = True
                    snapshot = step['after_physical']
                    snapshot['metadata']['objects'][0]['isDirty'] = True
                    snapshot['audit_state']['objects'][0]['isDirty'] = True
                else:
                    step = audit['steps'][-1]
                    step['after']['goals']['put_away_goals'][0]['outcome'] = 'not_satisfied'
                    step['after_physical']['audit_state']['goals']['put_away_goals'][0]['outcome'] = 'not_satisfied'
                fixture.write('tape/audit.json', audit)
                fixture.write('tape/Test/episode/plan.json', plan)
                with self.assertRaises(ValueError):
                    fixture.verify()
                fixture.write('tape/audit.json', original)
                fixture.write('tape/Test/episode/plan.json', original_plan)

    def test_v3_preserves_exact_prompt_and_original_media_hash_integrity(self):
        fixture = self.fixture
        fixture.rewrite_prompt('tape', 3, lambda value: value + '\nChanged replay prompt')
        with self.assertRaisesRegex(ValueError, 'response/prompt differs'):
            fixture.verify()
        source = fixture.bundle / 'live/Test/episode/frame_3.png'
        source.write_bytes(source.read_bytes() + b'modified original recording')
        with self.assertRaisesRegex(ValueError, 'image hash differs'):
            fixture.verify()

    def test_v2_remains_strict_for_the_same_reported_physical_differences(self):
        fixture = self.fixture
        for relative in ('reference.json', 'live/audit.json', 'tape/audit.json'):
            value = fixture.load(relative)
            value['verification_protocol'] = 'physical_tape_v2'
            value.pop('functional_normalization_contract')
            fixture.write(relative, value)
        with self.assertRaisesRegex(ValueError, 'physical state differs'):
            fixture.verify()


if __name__ == '__main__':
    unittest.main()
