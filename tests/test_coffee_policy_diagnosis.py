import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from diagnose_coffee_policy import history_text,training_case,dataset_audit,classify,summarize,SPECS


class PromptTests(unittest.TestCase):
    def test_only_last_actual_history_action_verbs_change(self):
        static='HISTORY OF ATTEMPTED ACTIONS:\n0. FIND Spoon  Failure: irrelevant\n\n'
        dynamic='SECTION: YOUR TASK\nHISTORY OF ATTEMPTED ACTIONS:\n0. FIND Mug  Success\n1. PICKUP Mug  Failure: PICKUP rejected; holding Mug.\n\nSECTION: VERIFIED CURRENT STATE\nHolding: Mug'
        result=training_case(static+dynamic)
        self.assertTrue(result.startswith(static))
        self.assertIn('0. find Mug  Success\n1. pickup Mug  Failure: PICKUP rejected; holding Mug.',result)
        self.assertTrue(result.endswith('Holding: Mug'))
        self.assertEqual(len(result),len(static+dynamic))
        self.assertEqual(training_case(result),result)

    def test_initial_prompt_without_history_stays_unchanged(self):
        self.assertEqual(training_case('No history'), 'No history')
        self.assertEqual(history_text('No history'),'')

    def test_training_audit_ignores_static_examples_and_handles_lowercase_drink(self):
        user='HISTORY OF ATTEMPTED ACTIONS:\n0. PICKUP Mug  Failure: No candidate objects\n\nSECTION: YOUR TASK\nHISTORY OF ATTEMPTED ACTIONS:\n0. drink Mug  Success\n\nSECTION: VERIFIED CURRENT STATE\nHolding: Mug\nHand available: no\n'
        example=dict(conversations=[dict(value=user),dict(value='Action: PUT Cabinet')])
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/'train.json').write_text(json.dumps([example]));(p/'train_provenance.json').write_text(json.dumps([{'training_source':'fixture','scene':'FloorPlanTest','episode_id':'fixture','source_bundle':'fixture'}]))
            v=dataset_audit(p)
        self.assertEqual(v['dynamic_history_failure_coverage']['missing_candidate'],0)
        self.assertEqual(v['mug_storage_labels_without_prior_recorded_drink'],[])
        self.assertEqual(v['history_styles'],{'fixture':{'lowercase':1}})

    def test_training_audit_flags_actual_occupied_pickup_and_storage_without_drink(self):
        prompt='SECTION: YOUR TASK\nHISTORY OF ATTEMPTED ACTIONS:\n0. find Mug  Success\n\nSECTION: VERIFIED CURRENT STATE\nHolding: Mug\nHand available: no\n'
        examples=[dict(conversations=[dict(value=prompt),dict(value=a)]) for a in ['Action: PICKUP Spoon','Action: PUT Fridge']]
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/'train.json').write_text(json.dumps(examples));(p/'train_provenance.json').write_text(json.dumps([{'training_source':'fixture','scene':'FloorPlanTest','episode_id':'fixture','source_bundle':'fixture'}]*2));v=dataset_audit(p)
        self.assertEqual(v['pickup_labels_with_occupied_hand'],[0]);self.assertEqual(v['mug_storage_labels_without_prior_recorded_drink'],[1])


class ClassificationTests(unittest.TestCase):
    def case(self):return dict(kind='known_invalid',hand_occupied=True,known_unavailable_types=['SaltShaker'],historical_response='Action: PICKUP Mug')

    def test_offered_type_still_invalid_when_executor_confirmed_absent(self):
        c=self.case();c['hand_occupied']=False
        v=classify('Action: FIND SaltShaker',c,['Mug','SaltShaker'])
        self.assertEqual(v['violations'],['known_unavailable_target'])
        v=classify('Action: FIND saltshaker',c,['Mug'])
        self.assertEqual(v['violations'],['target_not_offered','known_unavailable_target'])

    def test_occupied_hand_violation_and_alternative_is_not_task_success(self):
        c=self.case();v=classify('Action: PICKUP Mug',c,['Mug','SinkBasin'])
        self.assertIn('pickup_with_occupied_hand',v['violations'])
        v=classify('Action: PUT SinkBasin',c,['Mug','SinkBasin'])
        self.assertFalse(v['violations']);self.assertTrue(v['alternative_requires_simulator_verification']);self.assertIsNone(v['task_success'])

    def test_unsupported_response_is_not_scored_as_successful_recovery(self):
        v=classify('Action: <think>',self.case(),['Mug'])
        self.assertFalse(v['format_supported']);self.assertFalse(v['historical_response_match']);self.assertIsNone(v['task_success'])

    def test_control_historical_match_requires_known_success_control_kind(self):
        c=self.case();c.update(kind='observed_success_control',hand_occupied=False,historical_response='Action: DRINK Mug')
        v=classify('Action: DRINK Mug',c,['Mug'])
        self.assertTrue(v['observed_success_command_match']);self.assertFalse(v['alternative_requires_simulator_verification'])

    def test_calibration_gates_attribution_and_budget_is_exact(self):
        cases=[dict(id=s[0]) for s in SPECS];rows=[]
        for c in cases:
            for a in ['base','current_adapter']:
                for v in ['original','training_case']:
                    rows.append(dict(case=c['id'],weight_arm=a,history_variant=v,classification=dict(historical_response_match=True)))
        self.assertTrue(summarize(rows,cases)['original_failure_attribution_eligible'])
        rows[2]['classification']['historical_response_match']=False
        self.assertFalse(summarize(rows,cases)['original_failure_attribution_eligible'])
        self.assertFalse(summarize(rows,cases)['task_success_measured'])
        with self.assertRaises(ValueError):summarize(rows[:-1],cases)
        rows[-1]=copy.deepcopy(rows[0])
        with self.assertRaises(ValueError):summarize(rows,cases)


if __name__=='__main__':unittest.main()
