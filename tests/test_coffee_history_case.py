"""Offline gate tests and a saved-prefix check through the official tester."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from coffee_history_case import ARMS, CONTROL, LOWER, prepare_worker, history_prompt
from coffee_training_common import PROJECT, read
from run_coffee_history_case import LOCK, PARENT, PILOT, STAGES, score
from verify_coffee_teacher import snapshot


class HistoryTests(unittest.TestCase):
    def test_examples_errors_plans_and_no_history_unchanged(self):
        static='HISTORY OF ATTEMPTED ACTIONS:\n0. FIND Spoon  Success\n\nSECTION: YOUR TASK\n'
        self.assertEqual(history_prompt(static),static)
        start=static+'HISTORY OF ATTEMPTED ACTIONS:\n'
        end=' Mug  Failure: Cannot PUT in Cabinet.\n\nPlan: FIND Mug'
        self.assertEqual(history_prompt(start+'0. PICKUP'+end),start+'0. pickup'+end)

    def test_match_saved_counterfactual(self):
        d=PROJECT/'results/coffee_policy_diagnosis_20261226T121129+0100/cases/phase_after_wash'
        self.assertEqual(history_prompt((d/'original.txt').read_text()),(d/'training_case.txt').read_text())

    def test_actual_official_rendering_on_saved_primary_prefix(self):
        from test_coffee_action_feedback import isolated_benchmark_modules
        with tempfile.TemporaryDirectory() as temp, isolated_benchmark_modules(), \
                patch.object(sys,'path',list(sys.path)),redirect_stdout(io.StringIO()):
            root=Path(temp)
            snapshot(Path(read(LOCK)['artifact_root'])/'payload/benchmark',root/'benchmark')
            prepare_worker(root/'benchmark','placement_feedback',LOWER)
            sys.path.insert(0,str(root/'benchmark'))
            from AsgardBench.Model import model_tester as mt
            from PIL import Image
            saved=Path(read(PARENT/'evaluation/comparison.json')['tasks'][0]['placement_feedback']['plan'])
            steps=read(saved)['steps'][:24]
            plan=mt.Plan.from_dict(read(saved))
            plan.steps=[]
            prefix=saved.parent/'state_feedback'
            records=[read(prefix/f'decision_{n:04d}.json') for n in range(1,26)]
            img=Image.new('RGB',(16,16))
            scene=SimpleNamespace(save_dir=str(root/plan.name),plan_errors=[],raw_plan=SimpleNamespace(goal=SimpleNamespace(
                evaluate_goals=Mock(side_effect=[False]*23+[True]))))
            def step(action, target):
                i=len(plan.steps)
                error=records[i+1]['last_failure']
                scene.step_error=SimpleNamespace(error_msg=error) if error else None
                plan.steps.append(SimpleNamespace(image_filename=steps[i]['image_filename'],log=''))
                img.save(root/plan.name/steps[i]['image_filename'])
                return img
            player=SimpleNamespace(plan=plan,scenario=scene,start=lambda:img,step=step,complete=Mock())
            tester=mt.ModelTester.__new__(mt.ModelTester)
            tester.config,_=mt.EvaluationConfig.load_from_file(str(PARENT/'evaluation/original_16_placement_feedback/config.json'))
            tester.model=Mock()
            tester.model.get_response.side_effect=[s['model_response'] for s in steps]
            tester.plan_folder=str(root)
            tester.test_plan_dir=tester.model_id='offline'
            tester.replay=False
            tester.check_step_limit=Mock(return_value=False)
            with patch.object(mt,'Player',return_value=player),patch.object(
                    mt,'capture_state',side_effect=[r['state'] for r in records]):
                tester.test_plan(plan,0,1,time.time(),0)
            calls=tester.model.get_response.call_args_list
            self.assertEqual(len(calls),24)
            for i,call in enumerate(calls,1):
                name=f'decision_{i:04d}'
                raw=(prefix/(name+'.txt')).read_text()
                self.assertEqual((root/plan.name/'state_feedback'/(name+'.original')).read_text(),raw)
                self.assertEqual(call.args[2],history_prompt(raw))
            self.assertEqual(tester.check_step_limit.call_args.args[2][0],'FIND Mug')

    def test_no_brew_guard_or_unknown_arm(self):
        for arm,variant in [(CONTROL,'coffee_brew_guard'),('unknown','placement_feedback')]:
            with self.assertRaises(ValueError):prepare_worker(None,variant,arm)

    @staticmethod
    def result(ok):
        return dict(official_task_pass=ok,full_goals=ok,actual_coffee_consumed=ok,verified_full_success=ok)

    def rows(self):
        return [dict(episode=t,matched_start=True,**{CONTROL:self.result(i!=0),LOWER:self.result(True)})
                for i,t in enumerate(PILOT+STAGES['extension'])]

    def test_only_two_verified_matched_successes_expand(self):
        rows=self.rows()[:2]
        self.assertTrue(score(rows)['pilot_passed'])
        self.assertFalse(score(rows)['meets_selection_rule'])
        for i in (0,1):
            rows=self.rows()[:2]
            rows[i]['matched_start']=False
            self.assertFalse(score(rows)['pilot_passed'])
            rows=self.rows()[:2]
            rows[i][LOWER]=self.result(False)
            self.assertFalse(score(rows)['pilot_passed'])

    def test_unchanged_full_selection_conditions(self):
        self.assertTrue(score(self.rows())['meets_selection_rule'])
        for i in (2,8):
            rows=self.rows()
            rows[i][LOWER]=self.result(False)
            self.assertFalse(score(rows)['meets_selection_rule'])
        rows=self.rows()
        rows[0][CONTROL]=self.result(True)
        self.assertFalse(score(rows)['meets_selection_rule'])

    def test_missing_drink_or_repeated_cases_cannot_pass(self):
        rows=self.rows()[:2]
        rows[0][LOWER]['actual_coffee_consumed']=False
        with self.assertRaises(ValueError):score(rows)
        with self.assertRaises(ValueError):score([rows[1],rows[1]])


if __name__=='__main__':
    unittest.main()
