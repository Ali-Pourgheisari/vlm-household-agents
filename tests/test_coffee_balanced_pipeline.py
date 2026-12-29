"""Do not call a traded failure an improvement in the fixed comparison."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from run_coffee_balanced_recovery import suite_outcome


class OutcomeTests(unittest.TestCase):
    arms=['original_adapter','dirty_recovery_adapter','balanced_adapter']

    def comparison(self,candidate):
        rows=[]
        for i,identity in enumerate(['original_16','original_17','original_18','extra_dirty_19','extra_empty_26','extra_prefilled_3']):
            flags=[i%3!=0,i%3!=1,candidate[i]]
            rows.append(dict(episode=identity,**{a:dict(verified_full_success=f) for a,f in zip(self.arms,flags)}))
        return dict(state='completed',tasks=rows)

    def test_requires_retaining_all_original_tasks_even_with_more_extra_passes(self):
        value=suite_outcome(self.comparison([True,False,True,True,True,True]),self.arms)
        self.assertFalse(value['meets_predeclared_development_rule'])

    def test_requires_no_aggregate_extra_regression_against_either_anchor(self):
        value=suite_outcome(self.comparison([True,True,True,False,False,True]),self.arms)
        self.assertFalse(value['meets_predeclared_development_rule'])

    def test_reports_improvement_only_on_complete_fixed_suite(self):
        value=suite_outcome(self.comparison([True]*6),self.arms)
        self.assertTrue(value['meets_predeclared_development_rule'])
        partial=self.comparison([True]*6);partial['state']='running'
        with self.assertRaises(ValueError):suite_outcome(partial,self.arms)


if __name__=='__main__':unittest.main()
