"""A runtime change needs matched task gains without losing current successes."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import run_coffee_goal_recovery as pipeline


class RuntimeAcceptanceTests(unittest.TestCase):
    def comparison(self):
        rows=[]
        for i,identity in enumerate(pipeline.TASKS):
            rows.append(dict(episode=identity,matched_start=True,
                current_runtime=dict(verified_full_success=i in (2,3)),
                goal_recovery=dict(verified_full_success=True)))
        return dict(state='completed',source_unchanged=True,tasks=rows)

    def test_complete_recovery_and_retention_only_recommends_opt_in_variant(self):
        value=pipeline.outcome(self.comparison())
        self.assertTrue(value['meets_fixed_rule'])
        self.assertFalse(value['automatic_default_change'])
        self.assertEqual(value['new_optimizer_updates'],0)
        self.assertEqual(value['gains'],['original_16','extra_dirty_19'])

    def test_mismatch_or_a_single_lost_success_blocks_acceptance(self):
        for change in ('mismatch','loss','problem'):
            value=self.comparison()
            if change=='mismatch':value['tasks'][0]['matched_start']=False
            elif change=='loss':value['tasks'][3]['goal_recovery']['verified_full_success']=False
            else:value['tasks'][1]['goal_recovery']['verified_full_success']=False
            self.assertFalse(pipeline.outcome(value)['meets_fixed_rule'])

    def test_incomplete_or_reordered_or_modified_source_is_rejected(self):
        for value in (dict(self.comparison(),state='running'),
                      dict(self.comparison(),source_unchanged=False),
                      dict(self.comparison(),tasks=list(reversed(self.comparison()['tasks'])))):
            with self.assertRaises(ValueError):pipeline.outcome(value)


if __name__=='__main__':unittest.main()
