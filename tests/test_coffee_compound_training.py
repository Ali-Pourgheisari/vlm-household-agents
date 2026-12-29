"""Integrity checks for the fixed four-recovery training continuation."""
from copy import deepcopy
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import run_coffee_compound_training as train


def example(text):
    sample = dict(image=['images/prev.png', 'images/current.png'], conversations=[
        {'from': 'human', 'value': '<image>\n<image>\n' + text},
        {'from': 'gpt', 'value': 'Action: PUT SinkBasin'}])
    origin = dict(split='train', prompt_sha256=hashlib.sha256(text.encode()).hexdigest(),
                  image_sha256=['prev', 'current'])
    return sample, origin


class CompoundTrainingTests(unittest.TestCase):
    def setUp(self):
        a, b = example('first'), example('second')
        self.samples, self.origins = [a[0], b[0]], [a[1], b[1]]

    def check(self):
        with patch.dict(train.COUNTS, train=2):
            return train.check_rows(self.samples, self.origins, 'train')

    def test_exact_input_binding(self):
        self.assertEqual(len(self.check()), 2)
        self.samples[1]['image'].reverse()
        with self.assertRaises(ValueError):
            self.check()

    def test_reject_prompt_drift_and_wrong_split(self):
        self.origins[0]['split'] = 'validation'
        with self.assertRaises(ValueError):
            self.check()
        self.origins[0]['split'] = 'train'
        self.samples[0]['conversations'][0]['value'] += 'changed'
        with self.assertRaises(ValueError):
            self.check()

    def test_reject_conflicting_targets_for_same_input(self):
        self.samples[1], self.origins[1] = example('first')
        self.samples[1]['conversations'][1]['value'] = 'Action: PUT Cabinet'
        with self.assertRaises(ValueError):
            self.check()

    def test_only_scripted_context_and_successful_teacher_labels(self):
        rows = [dict(episode_id=key, scene='FloorPlan12' if '04' in key else 'FloorPlan13',
                     split='train', controlled_failure_context=True, real_learner_state=False,
                     decision=i+2, student_prefix_decisions=1,
                     supervision_origin='executed_teacher_after_controlled_failure')
                for key, n in [('compound_04_preparation',30), ('compound_04_brewing',19),
                               ('compound_07_preparation',31), ('compound_07_brewing',20)]
                for i in range(n)]
        train.check_compound([None]*100, rows)
        for key, value in [('scene','FloorPlan28'), ('real_learner_state',True),
                           ('decision',1), ('episode_id','replacement'), ('split','validation')]:
            bad = deepcopy(rows)
            bad[0][key] = value
            with self.assertRaises(ValueError):
                train.check_compound([None]*100, bad)

    def test_no_truncation_or_missing_loader_receipts(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            result = dict(state='passed', datasets_unchanged=True, upstream_unchanged=True,
                          context_checks={'8192': dict(truncated_examples=1)},
                          splits={k:dict(validated=n) for k,n in train.COUNTS.items()},
                          collated_examples=sum(train.COUNTS.values()))
            train.write(root / 'loader/result.json', result)
            with self.assertRaisesRegex(ValueError, 'context'):
                train.check_loader(root)
            result['context_checks']['8192']['truncated_examples'] = 0
            train.write(root / 'loader/result.json', result)
            (root / 'loader/examples.jsonl').write_text('')
            with self.assertRaisesRegex(ValueError, 'receipts'):
                train.check_loader(root)

    def test_full_pass_requires_parent_weights_and_exact_order(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            stage = root / 'pilot'
            (stage / 'adapter').mkdir(parents=True)
            weight = stage / 'adapter' / train.WEIGHTS
            weight.write_bytes(b'candidate')
            train.write(stage / 'result.json', dict(state='passed', starting_adapter_sha256=train.RETAINED,
                adapter_sha256=train.sha(weight), updated_adapter_tensors=1, microsteps=700,
                optimizer_steps=175, validation_nll_before=0.1, validation_nll_after=0.09))
            train.write(stage / 'reload_and_generation.json', dict(exact_tensor_roundtrip=True,
                probes=[dict(valid_action=True)] * 3))
            order = list(range(700))
            train.random.Random(20261223).shuffle(order)
            train.write(stage / 'sample_order.json', order)
            train.check_training(root, 'pilot', dict(seed=20261223))
            with self.assertRaisesRegex(ValueError, 'order'):
                train.check_training(root, 'pilot', dict(seed=1))
            result = train.read(stage / 'result.json')
            result['starting_adapter_sha256'] = 'unapproved'
            train.write(stage / 'result.json', result)
            with self.assertRaisesRegex(ValueError, 'parent'):
                train.check_training(root, 'pilot', dict(seed=20261223))


if __name__ == '__main__':
    unittest.main()
