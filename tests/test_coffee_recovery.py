"""Recovery errors must be observed context, never accepted expert targets."""
import copy
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from coffee_recovery import (make_recovery_plan,bind_recovery_steps,
    check_expected_failure,phase_recovery_ok,recorded_metadata)
from coffee_recovery import export_recovery,check_recovery_condition
from export_coffee_sft import write,sha
from verify_coffee_teacher import adapt_teacher_queue,native_action_limit


class RecoveryTests(unittest.TestCase):
    def test_clean_empty_condition_requires_actual_held_clean_empty_mug(self):
        first={'before':{'objects':[dict(objectType='Mug',isPickedUp=True,isDirty=False,isFilledWithLiquid=False)]}}
        check_recovery_condition('empty',first)
        for field in ['isDirty','isFilledWithLiquid']:
            changed=copy.deepcopy(first);changed['before']['objects'][0][field]=True
            with self.assertRaises(ValueError):check_recovery_condition('empty',changed)
        first['before']['objects'][0]['isPickedUp']=False
        with self.assertRaises(ValueError):check_recovery_condition('empty',first)

    def native(self):
        return {'steps':[{'action':a,'object':o} for a,o in
            [('find','Mug_1'),('pickup','Mug_1'),('put','SinkBasin_1'),
             ('toggle_on','CoffeeMachine_1')]]}

    def test_fixed_prefixes_preserve_native_plan_and_budget(self):
        native=self.native();before=copy.deepcopy(native)
        counts={'empty_drink':1,'dirty_brew':1,'combined':2}
        for case,count in counts.items():
            plan=make_recovery_plan(native,case)
            self.assertEqual(len(plan['recovery_expected_failures']),count)
            self.assertEqual(plan['steps'][1]['action'],'pickup')
            self.assertEqual(plan['steps'][-2:],native['steps'][-2:])
            objects=SimpleNamespace(steps=[SimpleNamespace(**s) for s in plan['steps']])
            bind_recovery_steps(objects,plan)
            self.assertEqual(objects._step_count,len(native['steps']))
            self.assertEqual(native_action_limit(objects._step_count),15)
            for i,step in enumerate(objects.steps,1):
                if step._recovery_expected_error:
                    self.assertIn(i,plan['recovery_excluded_decisions'])
        self.assertEqual(native,before)

    def test_only_declared_actual_failures_with_physical_evidence_match(self):
        before={'objects':[dict(objectType='Mug',isPickedUp=True,
            isFilledWithLiquid=False,isDirty=True)]}
        self.assertTrue(check_expected_failure('not filled with liquid','drink','Mug',
            before,False,'Mug is not filled with liquid'))
        self.assertTrue(check_expected_failure('mug is dirty','toggle_on','CoffeeMachine',
            before,False,'The mug is dirty'))
        for success,error in [(True,'not filled with liquid'),(False,'not visible')]:
            with self.assertRaises(ValueError):
                check_expected_failure('not filled with liquid','drink','Mug',before,success,error)
        before['objects'][0]['isFilledWithLiquid']=True
        with self.assertRaises(ValueError):
            check_expected_failure('not filled with liquid','drink','Mug',before,False,'not filled with liquid')

    def test_added_navigation_is_not_mislabeled_as_expected_rejection(self):
        from enum import Enum
        class Action(str,Enum):
            FIND='find'
            TOGGLE_ON='toggle_on'
        step=SimpleNamespace(action=Action.TOGGLE_ON,object='CoffeeMachine_1',
            _recovery_expected_error='mug is dirty',_recovery_exclude_target=True)
        pending=[step]
        adapt_teacher_queue(pending,0,lambda _:False,lambda _:True,
            Action.FIND,lambda x:x.split('_')[0],None,None)
        self.assertIsNone(pending[0]._recovery_expected_error)
        self.assertTrue(pending[0]._recovery_exclude_target)
        self.assertEqual(pending[1]._recovery_expected_error,'mug is dirty')

    def test_acceptance_needs_full_goals_coffee_exact_failures_and_no_extra_errors(self):
        ok=dict(status='complete',full_task_pass=True,verified_coffee_events=[0],
            model_action_labels_valid=True,missing_images=[],expected_failures_declared=2,
            expected_failures_matched=2,unexpected_failed_actions=[])
        self.assertTrue(phase_recovery_ok(ok))
        for key,value in [('full_task_pass',False),('verified_coffee_events',[]),
                ('expected_failures_matched',1),('unexpected_failed_actions',[6]),
                ('model_action_labels_valid',False),('missing_images',['frame.png'])]:
            self.assertFalse(phase_recovery_ok(dict(ok,**{key:value})))

    def test_independent_replay_uses_actual_recorded_error_indices(self):
        audit={'player_steps':[dict(index=5,expected_failure='mug is dirty',
            exclude_training_target=True),dict(index=6)]}
        plan=recorded_metadata({},audit,'dirty_brew',30)
        self.assertEqual(plan['recovery_expected_failures'],{'5':'mug is dirty'})
        self.assertEqual(plan['recovery_excluded_decisions'],[5])
        self.assertEqual(plan['recovery_reference_steps'],30)

    def test_export_never_supervises_rejected_or_error_inducing_actions(self):
        with tempfile.TemporaryDirectory() as folder:
            bundle=Path(folder)/'bundle';bundle.mkdir()
            output=Path(folder)/'dataset'
            phase=dict(status='complete',full_task_pass=True,verified_coffee_events=[0],
                model_action_labels_valid=True,missing_images=[],expected_failures_declared=1,
                expected_failures_matched=1,unexpected_failed_actions=[])
            write(bundle/'verification.json',dict(scene='FloorPlan7',condition='Mug(d)',
                parent_random_seed=123,recovery_case='dirty_brew',source_unchanged=True,
                external_unchanged=True,summary=dict(ready_for_recovery_recording=True,
                    repair=phase,replay=phase)))
            (bundle/'prompt.txt').write_text('<<CACHE_BOUNDARY>>\nHistory: Failure: mug is dirty\n')
            (bundle/'current.png').write_bytes(b'PNG-fixture')
            rows=[];steps=[];checks=[]
            actions=[('pickup','Mug',True,False),('toggle_on','CoffeeMachine',False,True),
                     ('put','CoffeeMachine',True,True),('find','SinkBasin',True,False)]
            for i,(action,target,success,excluded) in enumerate(actions,1):
                rows.append(dict(decision=i,expert_action=action,expert_object=target,
                    action_success=success,prompt='prompt.txt',prompt_sha256=sha(bundle/'prompt.txt'),
                    images_previous_then_current=['current.png'],image_sha256=[sha(bundle/'current.png')]))
                steps.append(dict(index=i,expected_failure_matched=i==2,exclude_training_target=excluded))
                checks.append(dict(index=i,response=f'Action: {action.upper()} {target}',
                    parser_error=None,allowed=True,parsed_action=action.upper(),parsed_target=target))
            (bundle/'recording_index.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))
            write(bundle/'replay/audit.json',dict(player_steps=steps,executed_label_checks=checks))
            episode=dict(id='fixture',scene='FloorPlan7',seed=123,split='train',case='dirty_brew')
            with patch('run_coffee_teacher_repair.validate_recording'):
                result=export_recovery(bundle,output,episode)
            self.assertEqual(result['examples'],1)
            data=json.loads((output/'episodes/fixture.json').read_text())
            self.assertEqual(data['samples'][0]['conversations'][1]['value'],'Action: FIND SinkBasin')
            self.assertEqual(data['provenance'][0]['decision'],4)
            self.assertEqual(len(data['excluded']),3)


if __name__=='__main__':unittest.main()
