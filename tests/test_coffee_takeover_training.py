"""An improved aggregate cannot hide a retained-task regression or failed gate."""
import copy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import run_coffee_takeover_training as pipeline
from coffee_training_common import write


class TakeoverTrainingTests(unittest.TestCase):
    def comparison(self):
        current = [False, True, True, True, False, True, False, False, True]
        candidate = [True, True, True, True, False, True, True, False, True]
        rows = [dict(episode=identity, matched_start=True,
                    current_adapter=dict(verified_full_success=old),
                    takeover_candidate=dict(verified_full_success=new))
                for identity, old, new in zip(pipeline.TASK_IDS, current, candidate)]
        return dict(state='completed', source_unchanged=True, tasks=rows)

    def evaluate(self, value):
        return pipeline.outcome(value, [dict(id=identity) for identity in pipeline.TASK_IDS])

    def test_complete_matched_retention_and_gain_can_select_candidate(self):
        value = self.evaluate(self.comparison())
        self.assertTrue(value['meets_predeclared_selection_rule'])
        self.assertEqual(value['selected_arm'], 'takeover_candidate')
        self.assertEqual(value['matched_totals'], dict(current_adapter=5, takeover_candidate=7))
        self.assertEqual(value['heldout_matched_totals'], dict(current_adapter=1, takeover_candidate=2))
        self.assertEqual(value['regressions'], [])

    def test_a_single_lost_task_blocks_selection_even_with_a_higher_total(self):
        comparison = self.comparison()
        comparison['tasks'][3]['takeover_candidate']['verified_full_success'] = False
        value = self.evaluate(comparison)
        self.assertEqual(value['matched_totals'], dict(current_adapter=5, takeover_candidate=6))
        self.assertFalse(value['meets_predeclared_selection_rule'])
        self.assertEqual(value['selected_arm'], 'current_adapter')
        self.assertEqual(value['regressions'], ['extra_dirty_19'])

    def test_primary_failure_cannot_be_offset_by_heldout_gains(self):
        comparison = self.comparison()
        comparison['tasks'][0]['takeover_candidate']['verified_full_success'] = False
        self.assertFalse(self.evaluate(comparison)['meets_predeclared_selection_rule'])

    def test_every_pair_must_have_exact_initial_image_and_pose_match(self):
        comparison = self.comparison()
        comparison['tasks'][4]['matched_start'] = False
        value = self.evaluate(comparison)
        self.assertFalse(value['all_starts_matched'])
        self.assertEqual(value['matched_task_count'], 8)
        self.assertFalse(value['meets_predeclared_selection_rule'])

    def test_complete_but_identical_performance_does_not_replace_current(self):
        comparison = self.comparison()
        for row in comparison['tasks']:
            row['current_adapter'] = copy.deepcopy(row['takeover_candidate'])
        self.assertEqual(self.evaluate(comparison)['selected_arm'], 'current_adapter')

    def test_missing_reordered_or_unaudited_results_are_rejected(self):
        good = self.comparison()
        changes = [dict(state='running'), dict(source_unchanged=False),
                   dict(tasks=good['tasks'][:-1]), dict(tasks=list(reversed(good['tasks'])))]
        for change in changes:
            with self.subTest(change=list(change)), self.assertRaises(ValueError):
                self.evaluate(dict(good, **change))
        changed = copy.deepcopy(good)
        changed['tasks'][0]['takeover_candidate']['verified_full_success'] = 1
        with self.assertRaises(ValueError):
            self.evaluate(changed)
        with self.assertRaises(ValueError):
            pipeline.outcome(dict(good, tasks=good['tasks'][:-1]),
                             [dict(id=row['episode']) for row in good['tasks'][:-1]])

    def test_failed_collection_gate_stops_before_dataset_loader_or_optimizer(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write(root / 'intent_plan.json', dict(report_file=str(root / 'report.md')))
            saved = []
            with mock.patch.object(pipeline, 'PROJECT', root), \
                    mock.patch.object(pipeline, 'persist', side_effect=lambda r,s: saved.append(copy.deepcopy(s))), \
                    mock.patch.object(pipeline, 'immutable_checks', return_value={'source': True}), \
                    mock.patch.object(pipeline, 'wait_for_collection', side_effect=ValueError('coverage failed')), \
                    mock.patch.object(pipeline, 'build_inputs') as build, \
                    mock.patch.object(pipeline, 'run_command') as command:
                self.assertEqual(pipeline.run(root), 1)
            build.assert_not_called()
            command.assert_not_called()
            self.assertEqual(saved[-1]['state'], 'failed')
            self.assertFalse(saved[-1]['training_started'])
            self.assertFalse((root / 'selected_adapter.json').exists())

    def test_final_integrity_failure_never_writes_a_candidate_selection(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write(root / 'intent_plan.json', dict(report_file=str(root / 'report.md'), parent_adapter_sha256='parent'))
            write(root / 'loader/result.json', dict(state='passed', datasets_unchanged=True,
                upstream_unchanged=True, splits={key:dict(validated=n) for key,n in
                    dict(train=540, validation=96, development_test=90).items()}))
            for phase, steps, updates in [('smoke', 5, 5), ('pilot', 540, 135)]:
                write(root / phase / 'result.json', dict(state='passed', microsteps=steps,
                    optimizer_steps=updates, starting_adapter_sha256='parent'))
            write(root / 'evaluation/comparison.json', self.comparison())
            plan = dict(evaluation=dict(tasks=[dict(id=i) for i in pipeline.TASK_IDS]))
            saved = []
            with mock.patch.object(pipeline, 'PROJECT', root), \
                    mock.patch.object(pipeline, 'persist', side_effect=lambda r,s: saved.append(copy.deepcopy(s))), \
                    mock.patch.object(pipeline, 'immutable_checks', side_effect=[{'source': True}, {'source': True}, {'source': False}]), \
                    mock.patch.object(pipeline, 'wait_for_collection'), \
                    mock.patch.object(pipeline, 'build_inputs', return_value=(dict(counts=dict(train=540, validation=96, development_test=90)), plan)), \
                    mock.patch.object(pipeline, 'run_command'):
                self.assertEqual(pipeline.run(root), 1)
            self.assertEqual(saved[-1]['state'], 'failed')
            self.assertFalse((root / 'selected_adapter.json').exists())


if __name__ == '__main__':
    unittest.main()
