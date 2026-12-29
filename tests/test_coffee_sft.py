"""Protect training labels, evidence integrity and scene separation."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import export_coffee_sft as exporter
from collect_coffee_pilot import collection_plan, SPLITS
from verify_coffee_teacher import native_action_limit


class CoffeeExportTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.bundle, self.output = self.root / 'bundle', self.root / 'dataset'
        self.bundle.mkdir()
        self.episode = {'id': 'case1', 'scene': 'FloorPlan7', 'condition': 'empty',
                        'seed': 123, 'split': 'train'}
        phase = {'status': 'complete', 'full_task_pass': True, 'verified_coffee_events': [0],
                 'all_replay_actions_successful': True, 'model_action_labels_valid': True,
                 'missing_images': [], 'steps': 1}
        self.verification = {'scene': 'FloorPlan7', 'condition': 'empty', 'parent_random_seed': 123,
            'source_unchanged': True, 'external_unchanged': True, 'original_reference_steps': 1,
            'summary': {'ready_for_recording': True, 'generate': copy.deepcopy(phase),
                        'repair': copy.deepcopy(phase), 'replay': copy.deepcopy(phase)}}
        exporter.write(self.bundle / 'verification.json', self.verification)
        exporter.write(self.bundle / 'generate/dataset/native/plan.json', {'steps': [{}]})
        self.prompt = self.bundle / 'prompt.txt'
        self.prompt.write_text('Task: drink coffee.\nHolding: Mug\n')
        self.image = self.bundle / 'current.png'
        self.image.write_bytes(b'\x89PNG\r\n\x1a\nfixture')
        self.row = {'decision': 1, 'expert_action': 'drink', 'expert_object': 'Mug',
            'action_success': True, 'prompt': 'prompt.txt',
            'prompt_sha256': exporter.sha(self.prompt),
            'images_previous_then_current': ['current.png'], 'image_sha256': [exporter.sha(self.image)]}
        (self.bundle / 'recording_index.jsonl').write_text(json.dumps(self.row) + '\n')
        self.check = {'index': 1, 'response': 'Action: DRINK Mug', 'allowed': True,
                      'parser_error': None, 'parsed_action': 'DRINK', 'parsed_target': 'Mug'}
        exporter.write(self.bundle / 'replay/audit.json', {'executed_label_checks': [self.check],
                                                         'privileged_future_goal': 'DO NOT EXPORT'})
        mocked = patch.object(exporter, 'validate_recording', return_value={'decisions': 1})
        mocked.start()
        self.addCleanup(mocked.stop)

    def export(self):
        return exporter.export_episode(self.bundle, self.output, self.episode, SPLITS)

    def test_exact_input_and_action_only_target_no_audit_leakage(self):
        self.assertEqual(self.export()['decisions'], 1)
        counts = exporter.assemble(self.output, SPLITS)
        sample = exporter.read(self.output / 'train.json')[0]
        self.assertEqual(sample['conversations'][0]['value'], '<image>\n' + self.prompt.read_text())
        self.assertEqual(sample['conversations'][1]['value'], 'Action: DRINK Mug')
        self.assertEqual(counts['validation']['decisions'], 0)
        self.assertNotIn('DO NOT EXPORT', (self.output / 'train.json').read_text())
        self.assertEqual(exporter.sha(self.output / sample['image'][0]), exporter.sha(self.image))

    def test_rejects_failed_episode_even_if_action_looks_correct(self):
        self.verification['summary']['ready_for_recording'] = False
        exporter.write(self.bundle / 'verification.json', self.verification)
        with self.assertRaisesRegex(ValueError, 'independent replay'):
            self.export()

    def test_rejects_invalid_parser_target(self):
        self.check['parsed_target'] = 'Bottle'
        exporter.write(self.bundle / 'replay/audit.json', {'executed_label_checks': [self.check]})
        with self.assertRaisesRegex(ValueError, 'supervised target'):
            self.export()

    def test_rejects_changed_prompt_and_image(self):
        self.prompt.write_text('modified')
        with self.assertRaisesRegex(ValueError, 'Prompt hash'):
            self.export()
        self.prompt.write_text('Task: drink coffee.\nHolding: Mug\n')
        self.image.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'modified recorded image'):
            self.export()

    def test_rejects_scene_leakage(self):
        self.episode['split'] = 'validation'
        with self.assertRaisesRegex(ValueError, 'fixed collection plan'):
            self.export()
        splits = copy.deepcopy(SPLITS)
        splits['validation'].append('FloorPlan7')
        with self.assertRaisesRegex(ValueError, 'disjoint'):
            exporter.validate_splits(splits)

    def test_rejects_inflated_action_budget(self):
        self.verification['summary']['replay']['steps'] = 16
        exporter.write(self.bundle / 'verification.json', self.verification)
        with self.assertRaisesRegex(ValueError, 'original native action budget'):
            self.export()

    def test_rejects_paths_outside_evidence(self):
        outside = self.root / 'outside.txt'
        outside.write_text('private')
        with self.assertRaisesRegex(ValueError, 'evidence path'):
            exporter.checked_path(self.bundle, '../outside.txt')

    def test_schedule_has_three_conditions_each_scene_and_fixed_seeds(self):
        plan = collection_plan()
        self.assertEqual(len(plan), 18)
        self.assertEqual(len({e['seed'] for e in plan}), 18)
        for scenes in SPLITS.values():
            for scene in scenes:
                self.assertEqual({e['condition'] for e in plan if e['scene'] == scene},
                                 {'Mug(d)', 'empty', 'has_coffee'})
        self.assertEqual(native_action_limit(39), 58)
        with self.assertRaises(ValueError):
            native_action_limit(0)


if __name__ == '__main__':
    unittest.main()
