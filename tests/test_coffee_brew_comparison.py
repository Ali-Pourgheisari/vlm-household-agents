"""Fixed nine-case paired gates, without GPU or simulator calls."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from run_coffee_brew_guard import ARMS, TASKS, fixed_outcome, evaluator_source, PREVIOUS


class BrewComparisonTests(unittest.TestCase):
    def example(self):
        return dict(state='completed',source_unchanged=True,tasks=[
            {'episode':task,'matched_start':True,ARMS[0]:dict(verified_full_success=i!=0),
             ARMS[1]:dict(verified_full_success=True)} for i,task in enumerate(TASKS)])

    def test_require_matched_primary_gain_and_retention(self):
        self.assertTrue(fixed_outcome(self.example())['meets_predeclared_selection_rule'])
        for case in ('unmatched','primary','loss','tie'):
            c=self.example()
            if case=='unmatched': c['tasks'][7]['matched_start']=False
            if case=='primary': c['tasks'][1][ARMS[1]]['verified_full_success']=False
            if case=='loss': c['tasks'][8][ARMS[1]]['verified_full_success']=False
            if case=='tie': c['tasks'][0][ARMS[0]]['verified_full_success']=True
            self.assertFalse(fixed_outcome(c)['meets_predeclared_selection_rule'])

    def test_incomplete_or_reordered_cannot_be_scored(self):
        c=self.example()
        c['tasks'].reverse()
        with self.assertRaises(ValueError):fixed_outcome(c)
        c=self.example()
        c['tasks'].pop()
        with self.assertRaises(ValueError):fixed_outcome(c)

    def test_only_dispatch_is_extended_in_frozen_evaluator(self):
        src=(PREVIOUS/'source/evaluate_coffee_qlora.py').read_text()
        updated=evaluator_source(src)
        compile(updated,'evaluator','exec')
        self.assertEqual(updated.split('def adapter_name')[1].split('def main(')[0],
                         src.split('def adapter_name')[1].split('def main(')[0])
        self.assertIn('apply(job/\'benchmark\',variant)',updated)
        with self.assertRaises(ValueError):evaluator_source(updated)
