"""Opt-in functional replay preserves input integrity and exact reported physics."""
import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import coffee_takeover_export as exporter
from coffee_takeover_runtime import check_tape_input
from coffee_replay_state import snapshot_metadata
import test_coffee_takeover_export as legacy


LEGACY_FIELDS = ('name', 'objectType', 'isDirty', 'isFilledWithLiquid', 'fillLiquid',
                 'isPickedUp', 'parentReceptacles', 'isToggled', 'isOpen', 'visible')


def upgrade_state(value):
    """Supply complete real-metadata shape without changing fixture outcomes."""
    source = copy.deepcopy(value)
    agent = dict(position=dict(x=source['agent']['position']['x'], y=0.9, z=0.0),
                 rotation=dict(x=0.0, y=90.0, z=0.0), cameraHorizon=20.0, isStanding=True)
    objects = []
    for index, obj in enumerate(source['objects']):
        full = {field: obj.get(field) for field in LEGACY_FIELDS}
        full.update(objectId=f'{obj["objectType"]}|{index}',
                    position=dict(x=float(index), y=0.9, z=1.0),
                    rotation=dict(x=0.0, y=90.0, z=0.0),
                    pickupable=obj['objectType'] == 'Mug', openable=obj['objectType'] == 'Cabinet',
                    receptacleObjectIds=[],
                    private_audit_marker='NEVER_EXPORT_PRIVILEGED_PHYSICAL_METADATA')
        objects.append(full)
    inventory = [{'objectId': obj['objectId'], 'objectType': obj['objectType']}
                 for obj in objects if obj.get('isPickedUp') is True]
    normalized = dict(agent=agent, inventory=inventory, goals=source['goals'],
                      objects=[{field: obj.get(field) for field in LEGACY_FIELDS} for obj in objects])
    metadata = dict(agent=agent, objects=objects, inventoryObjects=inventory,
                    sceneName='FloorPlan7', lastAction='Pass', lastActionSuccess=True,
                    errorMessage='', actionReturn=None, sequenceId=1, currentTime=11.44075)
    return normalized, snapshot_metadata(metadata, normalized)


class CoffeePhysicalTapeProtocolTests(unittest.TestCase):
    def setUp(self):
        # Compose the legacy fixture; do not inherit and duplicate its test suite.
        self.fixture = legacy.TakeoverExportTests(methodName='runTest')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.upgrade()

    def upgrade(self):
        fixture = self.fixture
        reference = fixture.load('reference.json')
        reference['verification_protocol'] = 'physical_tape_v2'
        fixture.write('reference.json', reference)
        for mode in ('live', 'tape'):
            audit = fixture.load(f'{mode}/audit.json')
            audit['verification_protocol'] = 'physical_tape_v2'
            audit['initial_state'], audit['initial_physical'] = upgrade_state(audit['initial_state'])
            for step, decision in zip(audit['steps'], audit['decisions']):
                step['before'], step['before_physical'] = upgrade_state(step['before'])
                step['after'], step['after_physical'] = upgrade_state(step['after'])
                decision['physical'] = copy.deepcopy(step['before_physical'])
            fixture.write(f'{mode}/audit.json', audit)

    def change_tape_images(self):
        fixture = self.fixture
        audit = fixture.load('tape/audit.json')
        paths = {relative for decision in audit['decisions'] for relative in decision['images']}
        for relative in paths:
            path = fixture.bundle / 'tape' / relative
            path.write_bytes(path.read_bytes() + b'independent-render')
        for decision in audit['decisions']:
            decision['image_sha256'] = [exporter.sha(fixture.bundle / 'tape' / relative)
                                        for relative in decision['images']]
        fixture.write('tape/audit.json', audit)

    def test_v2_accepts_image_difference_only_after_exact_full_replay_and_exports_live_inputs(self):
        self.change_tape_images()
        fixture = self.fixture
        before = {str(path.relative_to(fixture.bundle)): exporter.sha(path)
                  for path in fixture.bundle.rglob('*') if path.is_file()}
        report = fixture.verify()
        self.assertTrue(report['accepted'])
        self.assertEqual(report['verification_protocol'], 'physical_tape_v2')
        self.assertFalse(report['independent_exact_tape_verified'])
        self.assertTrue(report['independent_full_physical_replay_verified'])
        self.assertFalse(report['cross_run_image_equality_required'])
        self.assertEqual(report['cross_run_image_difference_decisions'], list(range(1, 8)))
        self.assertEqual(report['actual_coffee_decisions'], {'live': [5], 'tape': [5]})
        self.assertTrue(exporter.export_bundle(fixture.bundle, fixture.output,
                                              fixture.episode, fixture.native)['accepted'])
        exported = exporter.read(fixture.output / 'episodes/student_preparation_7.json')
        live = fixture.load('live/audit.json')
        for sample, provenance in zip(exported['samples'], exported['provenance']):
            decision = live['decisions'][provenance['decision'] - 1]
            prompt = (fixture.bundle / 'live' / decision['prompt']).read_text()
            self.assertEqual(sample['conversations'][0]['value'],
                             '<image>\n' * len(decision['images']) + prompt)
            self.assertEqual(sample['conversations'][1]['value'], decision['response'])
            self.assertEqual(provenance['verification_protocol'], 'physical_tape_v2')
            for relative, original in zip(sample['image'], decision['images']):
                self.assertEqual((fixture.output / relative).read_bytes(),
                                 (fixture.bundle / 'live' / original).read_bytes())
                self.assertNotEqual((fixture.output / relative).read_bytes(),
                                    (fixture.bundle / 'tape' / original).read_bytes())
        self.assertNotIn('NEVER_EXPORT_PRIVILEGED_PHYSICAL_METADATA', json.dumps(exported))
        self.assertNotIn('position', exported['samples'][0]['conversations'][0]['value'])
        after = {str(path.relative_to(fixture.bundle)): exporter.sha(path)
                 for path in fixture.bundle.rglob('*') if path.is_file()}
        self.assertEqual(before, after)

    def test_default_v1_still_rejects_cross_run_image_difference(self):
        self.change_tape_images()
        fixture = self.fixture
        reference = fixture.load('reference.json')
        reference.pop('verification_protocol')
        fixture.write('reference.json', reference)
        for mode in ('live', 'tape'):
            audit = fixture.load(f'{mode}/audit.json')
            audit.pop('verification_protocol')
            fixture.write(f'{mode}/audit.json', audit)
        with self.assertRaisesRegex(ValueError, 'ordered images differ'):
            fixture.verify()

    def test_v2_rejects_tiny_transform_difference_at_each_evidence_boundary(self):
        fixture = self.fixture
        for boundary in ('initial_physical', 'decision', 'before_physical', 'after_physical'):
            with self.subTest(boundary=boundary):
                original = fixture.load('tape/audit.json')
                audit = copy.deepcopy(original)
                snapshot = (audit['initial_physical'] if boundary == 'initial_physical' else
                            audit['decisions'][3]['physical'] if boundary == 'decision' else
                            audit['steps'][3][boundary])
                snapshot['metadata']['objects'][0]['position']['x'] += 1e-12
                fixture.write('tape/audit.json', audit)
                with self.assertRaisesRegex(ValueError, 'physical state differs'):
                    fixture.verify()
                fixture.write('tape/audit.json', original)

    def test_v2_requires_every_full_snapshot(self):
        fixture = self.fixture
        for boundary in ('initial_physical', 'decision', 'before_physical', 'after_physical'):
            with self.subTest(boundary=boundary):
                original = fixture.load('live/audit.json')
                audit = copy.deepcopy(original)
                if boundary == 'initial_physical':
                    audit.pop(boundary)
                elif boundary == 'decision':
                    audit['decisions'][3].pop('physical')
                else:
                    audit['steps'][3].pop(boundary)
                fixture.write('live/audit.json', audit)
                with self.assertRaisesRegex(ValueError, 'physical-state evidence'):
                    fixture.verify()
                fixture.write('live/audit.json', original)

    def test_v2_preserves_exact_live_recording_integrity(self):
        self.change_tape_images()
        fixture = self.fixture
        for relative in ('live/Test/episode/frame_3.png', 'live/prompts/decision_0003.txt'):
            with self.subTest(relative=relative):
                path = fixture.bundle / relative
                original = path.read_bytes()
                path.write_bytes(original + b'altered-recording')
                with self.assertRaisesRegex(ValueError, 'hash differs'):
                    fixture.verify()
                path.write_bytes(original)
        self.assertFalse(fixture.output.exists())

    def test_v2_keeps_response_prompt_executed_failure_and_goals_exact(self):
        fixture = self.fixture
        for field in ('response', 'error', 'goal'):
            with self.subTest(field=field):
                original = fixture.load('tape/audit.json')
                audit = copy.deepcopy(original)
                original_plan = fixture.load('tape/Test/episode/plan.json')
                plan = copy.deepcopy(original_plan)
                if field == 'response':
                    audit['decisions'][0]['response'] += ' '
                    plan['steps'][0]['model_response'] += ' '
                elif field == 'error':
                    audit['steps'][1]['error'] = 'Different actual rejection'
                else:
                    audit['steps'][-1]['after']['goals']['put_away_goals'][0]['outcome'] = 'not_satisfied'
                    audit['steps'][-1]['after_physical']['audit_state']['goals']['put_away_goals'][0]['outcome'] = 'not_satisfied'
                fixture.write('tape/audit.json', audit)
                fixture.write('tape/Test/episode/plan.json', plan)
                with self.assertRaises(ValueError):
                    fixture.verify()
                fixture.write('tape/audit.json', original)
                fixture.write('tape/Test/episode/plan.json', original_plan)
        fixture.rewrite_prompt('tape', 3, lambda value: value + '\nChanged prompt text')
        with self.assertRaisesRegex(ValueError, 'response/prompt differs'):
            fixture.verify()

    def test_runtime_v2_allows_only_image_difference_with_complete_exact_physical_evidence(self):
        source = self.fixture.load('live/audit.json')['decisions'][0]
        current = copy.deepcopy(source)
        current['image_sha256'] = ['c' * 64]
        result = check_tape_input(source, current, 'physical_tape_v2')
        self.assertFalse(result['ordered_image_hashes_equal'])
        with self.assertRaisesRegex(RuntimeError, 'image_sha256'):
            check_tape_input(source, current)
        current['prompt_sha256'] = 'd' * 64
        with self.assertRaisesRegex(RuntimeError, 'prompt_sha256'):
            check_tape_input(source, current, 'physical_tape_v2')
        current = copy.deepcopy(source)
        current['physical']['metadata']['objects'][0]['rotation']['z'] += 1e-12
        with self.assertRaisesRegex(ValueError, 'physical state differs'):
            check_tape_input(source, current, 'physical_tape_v2')
        current.pop('physical')
        with self.assertRaisesRegex(ValueError, 'physical-state evidence'):
            check_tape_input(source, current, 'physical_tape_v2')


if __name__ == '__main__':
    unittest.main()
