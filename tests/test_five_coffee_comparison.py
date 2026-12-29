"""Cohort selection and paired scoring contracts for the frozen comparison."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

PROJECT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PROJECT/'scripts'))
from compare_five_coffee import select_tasks, goal_summary, comparison
from validate_episode_memory import navigation_scope


class ComparisonTests(unittest.TestCase):
    def test_internal_find_under_official_put_is_not_an_extra_controller_action(self):
        self.assertEqual(navigation_scope('put','model'),'official_PUT_candidate_internal_FIND')
        self.assertEqual(navigation_scope('find','model'),'model_FIND')
        self.assertEqual(navigation_scope('find','controller_visibility_recovery'),'controller_FIND')
        with self.assertRaisesRegex(AssertionError,'Unexpected navigation parent'):
            navigation_scope('clean','model')

    def test_cohort_is_deterministic_balanced_and_excludes_previous_pilot(self):
        manifest=json.loads((PROJECT/'results/development_baseline_20261203T075704Z/manifest.json').read_text())
        first=select_tasks(manifest)
        reversed_manifest=copy.deepcopy(manifest)
        reversed_manifest['development_tasks'].reverse()
        reversed_manifest['reserved_tasks'].reverse()
        self.assertEqual(first,select_tasks(reversed_manifest))
        self.assertEqual(len(first),5)
        self.assertEqual(len({t['scene'] for t in first}),5)
        names=[t['task_name'] for t in first]
        self.assertNotIn('coffee__Mug(d)_FloorPlan7_V1',names)
        self.assertEqual(sum('__Mug(d)_' in n for n in names),2)
        self.assertEqual(sum('__has_coffee_' in n for n in names),2)
        self.assertEqual(sum('__empty_' in n for n in names),1)

    def test_original_goal_conditions_are_reported_separately_from_variant_pass(self):
        goal=dict(state_goals=[dict(object_type='Mug',state='isDirty',outcome='failure'),
            dict(object_type='Faucet',state='isToggled',outcome='success')],
            put_away_goals=[dict(object_type='Mug',outcome='success')],action_goals={'Drink Coffee':True})
        result=goal_summary(goal)
        self.assertTrue(result['benchmark_drink_coffee'])
        self.assertTrue(result['mug_stored'])
        self.assertFalse(result['mug_clean'])
        self.assertFalse(result['original_goal_conditions_met'])
        self.assertEqual(result['goal_conditions_met'],3)
        self.assertEqual(result['total_goal_conditions'],4)

    def test_pending_one_arm_is_excluded_from_all_aggregate_comparisons(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            manifest=dict(tasks=[dict(task_name=f'coffee_{i}',scene=f'FloorPlan{i}') for i in range(1,6)],scope='test')
            (root/'manifest.json').write_text(json.dumps(manifest))
            for n,a,b in [(1,True,True),(2,True,False),(3,False,True),(4,True,None)]:
                for arm,passed in [('old',a),('new',b)]:
                    if passed is None:continue
                    job=root/'jobs'/f'pair_{n:02d}_{arm}';job.mkdir(parents=True)
                    row=dict(passed=passed,original_goal_conditions_met=passed,steps=10,
                        invalid_responses=1,consecutive_identical_failed_actions=0,
                        benchmark_drink_coffee=passed,mug_clean=passed,mug_stored=passed,
                        fail_reason=None if passed else 'Max_Steps')
                    (job/'comparison_result.json').write_text(json.dumps(row))
            result=comparison(root)
            self.assertFalse(result['complete'])
            self.assertEqual(result['completed_pairs'],3)
            self.assertEqual(result['totals_on_completed_pairs']['old']['passed'],2)
            self.assertEqual(result['totals_on_completed_pairs']['new']['passed'],2)
            self.assertEqual(result['totals_on_completed_pairs']['old']['actions'],30)
            self.assertEqual(result['transitions'],dict(both_pass=1,old_only=1,new_only=1,both_fail=0))


if __name__=='__main__':
    unittest.main()
