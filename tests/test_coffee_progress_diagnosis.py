"""Saved-state analysis must preserve scope and identify misleading controls."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import diagnose_coffee_progress as diag


class ProgressDiagnosis(unittest.TestCase):
    def prompt(self,rows):
        return ('0. DRINK Mug  Success\n<<CACHE_BOUNDARY>>\nHISTORY OF ATTEMPTED ACTIONS:\n'
                + rows + '\nSUGGESTED PLAN SEQUENCE\n0. DRINK Mug  Success')

    def test_only_actual_history_counts(self):
        for row in ('0. DRINK Mug  Failure: Empty', '0. CLEAN Mug  Success',
                    '0. DRINK Cup  Success', ''):
            self.assertEqual(diag.drink_flag(diag.history(self.prompt(row))), 'no')
        history = diag.history(self.prompt('0. drink Mug  Failure: Empty\n1. DRINK Mug  Success'))
        self.assertEqual(diag.drink_flag(history),'yes')

    def test_missing_and_reordered_history_rejected(self):
        with self.assertRaises(ValueError):
            diag.history('DRINK Mug  Success')
        with self.assertRaises(ValueError):
            diag.history(self.prompt('1. PICKUP Mug  Success'))

    def test_intervention_preserves_prompt_and_changes_only_binary_value(self):
        base = self.prompt('0. CLEAN Mug  Success')
        self.assertEqual(base,diag.with_flag(base,'original'))
        self.assertEqual(diag.with_flag(base,'yes').removesuffix('yes'),
                         diag.with_flag(base,'no').removesuffix('no'))
        self.assertTrue(diag.with_flag(base,'yes').startswith(base))
        with self.assertRaises(ValueError):
            diag.with_flag(base,'adaptive')

    def test_placement_is_separate_from_search(self):
        self.assertEqual(diag.route('Action: PUT CoffeeMachine'),'put_machine')
        self.assertEqual(diag.route('Action: FIND CoffeeMachine'),'find_machine')
        self.assertEqual(diag.route('Action: OPEN Cabinet'),'storage')
        self.assertEqual(diag.route('Action: PICKUP Mug'),'other')

    def fixture(self):
        inputs = {'a':dict(truth='no'),'b':dict(truth='yes')}
        pairs = [dict(before='a',after='b',kitchen=2)]
        trials = diag.schedule(inputs,pairs)
        cases = [dict(key='a',arm=diag.ARMS[0],historical='Action: OPEN Cabinet')]
        plan = dict(inputs=inputs,pairs=pairs,trials=trials,cases=cases,prediction_count=len(trials))
        results = [dict(trial=t,answer='Action: FIND CoffeeMachine' if t[3]=='no'
                        else 'Action: OPEN Cabinet') for t in trials]
        return plan,results

    def test_fixed_crossovers_and_control_polarity(self):
        plan,results = self.fixture()
        result = diag.summarize(plan,results)
        self.assertEqual(len(plan['trials']),16)
        self.assertEqual(len(result['swaps']),2)
        for row in result['choices']:
            self.assertEqual(row['truthful']=='Action: OPEN Cabinet',row['drink']=='yes')
            self.assertNotEqual(row['truthful'],row['contrary'])
        self.assertFalse(result['task_success_measured'])

    def test_report_counts_full_actions_and_both_image_directions(self):
        plan, results = self.fixture()
        plan['cases'][0]['episode'] = 'example'
        result = diag.summarize(plan, results)
        result['choices'][0]['truthful'] = result['choices'][0]['contrary']
        result['swaps'][0]['after_text_before_images'] = 'Action: FIND Cabinet'
        report = '\n'.join(diag.result_lines(plan, result))
        self.assertIn('same exact action in 1/4 comparisons', report)
        self.assertIn('changed the action in 1/4 comparisons', report)

    def test_missing_or_unreproduced_predictions_never_accepted(self):
        plan,results = self.fixture()
        for bad in (results[:-1],results[::-1],results+results[:1]):
            with self.assertRaises(ValueError):
                diag.summarize(plan,bad)
        results[0]['answer']='Action: FIND Fridge'
        with self.assertRaises(ValueError):
            diag.summarize(plan,results)


if __name__=='__main__':
    unittest.main()
