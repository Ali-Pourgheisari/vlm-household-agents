"""Freeze only complete collection coverage and unchanged actual inference inputs."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import coffee_takeover_dataset as dataset
from coffee_balanced_dataset import Inputs
from coffee_training_common import write


class TakeoverDatasetTests(unittest.TestCase):
    def ready(self):
        return dict(state='completed', phase='finished', training_started=False,
            integrity={'source': True, 'inputs': True}, coverage={'ready_for_training_data': True},
            results=[dict(id=f'{phase}_{index}', phase=phase, state='accepted')
                     for phase in dataset.PHASES for index in range(2)])

    def test_collection_requires_real_coverage_not_a_declared_ready_flag(self):
        value = self.ready()
        self.assertIs(dataset.collection_ready(value), True)
        value['results'].pop()
        self.assertIs(dataset.collection_ready(value), False)
        value['results'].append(copy.deepcopy(value['results'][-1]))
        self.assertFalse(dataset.collection_ready(value))

    def test_collection_requires_terminal_integrity_and_no_training(self):
        for key, changed in [('state', 'running'), ('phase', 'cleanup_proof_gate_failed'),
                ('integrity', {}), ('integrity', {'source': False}),
                ('integrity', {'source': 'true'}), ('training_started', True)]:
            with self.subTest(key=key, changed=changed):
                value = self.ready()
                value[key] = changed
                self.assertFalse(dataset.collection_ready(value))

    def test_fixed_phase_quotas_spread_across_episodes_without_oversampling(self):
        self.assertEqual(dataset.balanced_quotas([36, 30], 30), [15, 15])
        self.assertEqual(dataset.balanced_quotas([13, 17], 30), [13, 17])
        self.assertEqual(dataset.balanced_quotas([33, 20, 3], 30), [14, 13, 3])
        self.assertEqual(dataset.balanced_quotas([3, 33, 20], 30), [3, 14, 13])
        for lengths, budget in [([], 30), ([13, 16], 30), ([0, 40], 30), ([30], -1), ([True, 30], 30)]:
            with self.subTest(lengths=lengths, budget=budget), self.assertRaises(ValueError):
                dataset.balanced_quotas(lengths, budget)

    def test_selection_retains_full_continuation_endpoints_and_coffee_target(self):
        result = dataset.select_positions(33, 15, mandatory=[9])
        self.assertEqual(len(result), 15)
        self.assertEqual(result, sorted(set(result)))
        self.assertTrue({0, 9, 32}.issubset(result))
        self.assertEqual(result, dataset.select_positions(33, 15, mandatory=[9]))
        self.assertEqual(dataset.select_positions(13, 13), list(range(13)))
        self.assertEqual(dataset.select_positions(1, 1), [0])
        # A tiny quota cannot silently drop endpoint/coffee requirements.
        for args in [(10, 2, [4]), (0, 1, []), (10, 3, [10]), (10, True, [])]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                dataset.select_positions(*args)

    def test_actual_student_prefix_is_attested_to_the_original_event_log(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            event = dict(arm='hf_nf4_coffee_adapter', prompt_sha256='prompt',
                images_previous_then_current_sha256=['previous', 'current'], response='Action: FIND Mug')
            raw = json.dumps(event)
            log = root / 'inference.jsonl'
            log.write_text(raw + '\n')
            decision = dict(origin='student', student_api_event_index=1,
                student_api_event_sha256=hashlib.sha256(raw.encode()).hexdigest(),
                prompt_sha256='prompt', image_sha256=['previous', 'current'], response=event['response'])
            write(root / 'live/audit.json', dict(decisions=[decision]))
            inputs = Inputs()
            dataset.attest_prefix(root, log, inputs)
            inputs.verify()
            for key, changed in [('student_api_event_index', 0), ('response', 'Action: PICKUP Mug'),
                    ('image_sha256', ['current', 'previous']), ('prompt_sha256', 'other')]:
                altered = dict(decision, **{key: changed})
                write(root / 'live/audit.json', dict(decisions=[altered]))
                with self.subTest(key=key), self.assertRaises(ValueError):
                    dataset.attest_prefix(root, log, Inputs())
            write(root / 'live/audit.json', dict(decisions=[decision]))
            log.write_text(raw.replace('FIND Mug', 'FIND Cabinet') + '\n')
            with self.assertRaises(ValueError):
                dataset.attest_prefix(root, log, Inputs())


if __name__ == '__main__':
    unittest.main()
