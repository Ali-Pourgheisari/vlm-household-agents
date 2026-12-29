"""Evaluation result identity must survive the official failed-folder rename."""
import json
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock,call,patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from evaluate_coffee_qlora import (summarize,evaluation_arms,activate_inference_arm,
    load_inference_adapters,evaluation_tasks,evaluation_order,matched_initial_states,
    record_initial_match,comparison_counts,evaluation_runtime_variant,evaluation_mismatch_policy)


class EvaluationResultTests(unittest.TestCase):
    def test_server_reaches_model_loader_without_orchestrator_local_variables(self):
        from types import SimpleNamespace
        from evaluate_coffee_qlora import server
        # Exercise the actual server entry point without importing torch or loading weights.
        modules={'torch':SimpleNamespace(set_num_threads=Mock()),
                 'PIL':SimpleNamespace(Image=Mock())}
        for policy in ('strict','record_and_exclude'):
            plan={'evaluation':{'start_mismatch_policy':policy}}
            with self.subTest(policy=policy),patch.dict(sys.modules,modules), \
                    patch('evaluate_coffee_qlora.read',return_value=plan), \
                    patch('evaluate_coffee_qlora.load_inference_adapters',
                          side_effect=RuntimeError('model loader reached')) as load:
                with self.assertRaisesRegex(RuntimeError,'model loader reached'):
                    server(Path('/tmp/server-startup-test'),12345)
                load.assert_called_once_with(Path('/tmp/server-startup-test'),plan)

    def test_predeclared_mismatch_policy_preserves_strict_default(self):
        self.assertEqual(evaluation_mismatch_policy({}),'strict')
        self.assertEqual(evaluation_mismatch_policy({'evaluation':{'start_mismatch_policy':'record_and_exclude'}}),
            'record_and_exclude')
        with self.assertRaises(ValueError):
            evaluation_mismatch_policy({'evaluation':{'start_mismatch_policy':'accept'}})

    def test_runtime_state_variant_is_explicit_and_never_changes_default(self):
        plan={'evaluation':{'arms':['a','b'],'adapter_paths':{'a':'/tmp/a','b':'/tmp/b'},
            'runtime_variants':{'b':'coffee_observed_state'}}}
        self.assertEqual(evaluation_runtime_variant(plan,'a'),'frozen_v2')
        self.assertEqual(evaluation_runtime_variant(plan,'b'),'coffee_observed_state')
        for value in [{'x':'coffee_observed_state'},{'b':'auto_actions'},[]]:
            plan['evaluation']['runtime_variants']=value
            with self.assertRaises(ValueError):evaluation_runtime_variant(plan,'b')

    def test_mismatch_accounting_keeps_strict_default_and_excludes_unmatched_scores(self):
        arms=['a','b','c']
        row=dict(episode='bad',**{arm:dict(initial_image_sha256='same',initial_pose={'x':1},
            verified_full_success=True) for arm in arms})
        row['c']['initial_image_sha256']='different'
        with self.assertRaisesRegex(RuntimeError,'initial states differ'):record_initial_match(row,arms)
        self.assertFalse(record_initial_match(row,arms,record_mismatch=True))
        good=dict(episode='good',**{arm:dict(initial_image_sha256='same',initial_pose={'x':1},
            verified_full_success=False) for arm in arms})
        self.assertTrue(record_initial_match(good,arms))
        counts=comparison_counts([good,row],arms)
        self.assertEqual(counts['totals'],dict(a=1,b=1,c=1))
        self.assertEqual(counts['matched_totals'],dict(a=0,b=0,c=0))
        self.assertEqual(counts['unmatched_tasks'],['bad'])
        self.assertFalse(counts['all_starts_matched'])

    def test_explicit_three_adapter_mapping_loads_and_selects_the_correct_saved_adapter(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);arms=['original450','dirty703','candidate']
            paths={arm:str(root/arm) for arm in arms}
            for value in paths.values():
                path=Path(value);path.mkdir()
                (path/'adapter_config.json').write_text('{}')
                (path/'adapter_model.safetensors').write_bytes(b'saved adapter')
            # An inherited continuation field must not override explicit arm paths.
            plan={'comparison_adapter':'legacy-parent','evaluation':{'arms':arms,'adapter_paths':paths}}
            model=Mock();model.eval.return_value=model
            with patch('evaluate_coffee_qlora.load_model',return_value=model) as load:
                self.assertIs(load_inference_adapters(root,plan),model)
            load.assert_called_once_with(root,training=False,adapter_path=Path(paths['original450']))
            self.assertEqual(model.load_adapter.call_args_list,[
                call(paths['dirty703'],adapter_name='evaluation_arm_1',is_trainable=False),
                call(paths['candidate'],adapter_name='evaluation_arm_2',is_trainable=False)])
            model.set_adapter.reset_mock()
            for arm in arms:self.assertFalse(activate_inference_arm(model,arm,plan))
            self.assertEqual(model.set_adapter.call_args_list,
                [call('default'),call('evaluation_arm_1'),call('evaluation_arm_2')])
            with self.assertRaisesRegex(ValueError,'Unknown model arm'):
                activate_inference_arm(model,'hf_nf4_base',plan)

    def test_explicit_arm_mapping_rejects_ambiguous_or_malformed_configuration(self):
        invalid=[
            {'arms':['a','a'],'adapter_paths':{'a':'/tmp/a'}},
            {'arms':['a','b'],'adapter_paths':{'a':'/tmp/a'}},
            {'arms':['a','b'],'adapter_paths':{'a':'/tmp/a','b':'relative'}},
            {'arms':['a','b'],'adapter_paths':{'a':'/tmp/a','b':'/tmp/a'}},
            {'arms':['a','../b'],'adapter_paths':{'a':'/tmp/a','../b':'/tmp/b'}},
            {'arms':['a','candidate_replay'],'adapter_paths':{'a':'/tmp/a','candidate_replay':'/tmp/b'}},
            {'arms':['a'],'adapter_paths':{'a':'/tmp/a'}},
            {'adapter_paths':{'a':'/tmp/a','b':'/tmp/b'}},
            {'arms':['a','b'],'adapter_paths':[]},
        ]
        for evaluation in invalid:
            with self.subTest(evaluation=evaluation),self.assertRaises(ValueError):
                evaluation_arms({'evaluation':evaluation})
        with self.assertRaises(ValueError):evaluation_arms({'evaluation':[]})
        with self.assertRaisesRegex(ValueError,'Incomplete evaluation adapter'):
            load_inference_adapters(Path('/tmp'),{'evaluation':{'arms':['a','b'],
                'adapter_paths':{'a':'/tmp/nonexistent_adapter_a','b':'/tmp/nonexistent_adapter_b'}}})

    def test_custom_task_reference_checks_scene_condition_identity_and_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);name='coffee__empty_FloorPlan19_V1';folder=root/name;folder.mkdir()
            path=folder/'plan.json'
            source={'name':name,'scene':'FloorPlan19','setup_actions':[
                {'action':'empty','object_name':'Mug_123','argument':None}]}
            path.write_text(json.dumps(source))
            task={'id':'fixed_empty_19','scene':'FloorPlan19','condition':'empty','reference_plan':str(path)}
            tasks=evaluation_tasks({'evaluation':{'tasks':[task]}})
            self.assertEqual(tasks,[{**task,'task_name':name}])
            invalid=[
                [{**task,'scene':'FloorPlan28'}],
                [{**task,'condition':'Mug(d)'}],
                [{**task,'id':'../escape'}],
                [{**task,'reference_plan':'relative/plan.json'}],
                [task,task],
                [task,{**task,'id':'another_id'}],
                [],None,
            ]
            for cases in invalid:
                with self.subTest(tasks=cases),self.assertRaises(ValueError):
                    evaluation_tasks({'evaluation':{'tasks':cases}})
            path.write_text(json.dumps({**source,'name':'different_task'}))
            with self.assertRaisesRegex(ValueError,'identity'):
                evaluation_tasks({'evaluation':{'tasks':[task]}})

    def test_default_tasks_keep_the_original_three_development_references(self):
        with tempfile.TemporaryDirectory() as temp:
            collection=Path(temp)
            episodes=[{'id':f'coffee_{i}','condition':condition,'scene':'FloorPlan28','split':'development_test'}
                for i,condition in enumerate(('Mug(d)','empty','has_coffee'),16)]
            episodes.append({'id':'training_episode','split':'train','scene':'FloorPlan7'})
            (collection/'collection_plan.json').write_text(json.dumps({'episodes':episodes}))
            for episode in episodes[:3]:
                folder=collection/'episodes'/episode['id']/'replay/Test/Plans'/('task_'+episode['id'])
                folder.mkdir(parents=True);(folder/'plan.json').write_text('{}')
            tasks=evaluation_tasks({},collection)
            self.assertEqual([task['id'] for task in tasks],['coffee_16','coffee_17','coffee_18'])
            self.assertEqual([task['task_name'] for task in tasks],
                ['task_coffee_16','task_coffee_17','task_coffee_18'])

    def test_declared_reference_hash_rejects_changed_or_malformed_task_digest(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)/'coffee__empty_FloorPlan26_V1';folder.mkdir();path=folder/'plan.json'
            path.write_text(json.dumps({'name':folder.name,'scene':'FloorPlan26',
                'setup_actions':[{'action':'empty','object_name':'Mug_123','argument':None}],
                'step_count':40,'initial_pose':{'position':{'x':1}}}))
            task={'id':'extra_empty_26','condition':'empty','scene':'FloorPlan26','reference_plan':str(path),
                'reference_sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
            self.assertEqual(evaluation_tasks({'evaluation':{'tasks':[task]}})[0]['reference_sha256'],
                task['reference_sha256'])
            for value in ('0'*64,'not-a-hash',None,123):
                with self.subTest(digest=value),self.assertRaisesRegex(ValueError,'SHA256'):
                    evaluation_tasks({'evaluation':{'tasks':[{**task,'reference_sha256':value}]}})
            path.write_text(path.read_text()+'\n')
            with self.assertRaisesRegex(ValueError,'SHA256'):
                evaluation_tasks({'evaluation':{'tasks':[task]}})

    def test_order_and_start_matching_cover_every_arm(self):
        arms=['original450','dirty703','candidate']
        self.assertEqual([evaluation_order(arms,i) for i in range(3)],
            [arms,['dirty703','candidate','original450'],['candidate','original450','dirty703']])
        self.assertEqual(evaluation_order(['a','b'],0),['a','b'])
        self.assertEqual(evaluation_order(['a','b'],1),['b','a'])
        row={arm:{'initial_image_sha256':'same','initial_pose':{'x':1}} for arm in arms}
        self.assertTrue(matched_initial_states(row,arms))
        row['candidate']['initial_image_sha256']='different'
        self.assertFalse(matched_initial_states(row,arms))
        row['candidate']['initial_image_sha256']='same'
        row['candidate']['initial_pose']={'x':2}
        self.assertFalse(matched_initial_states(row,arms))
        self.assertEqual(arms,['original450','dirty703','candidate'])

    def test_adapter_comparison_selects_both_saved_adapters_without_disabling_them(self):
        from types import SimpleNamespace
        selected=[]
        model=SimpleNamespace(set_adapter=selected.append)
        plan={'comparison_adapter':'previous','evaluation':{'arms':
            ['hf_nf4_previous_adapter','hf_nf4_recovery_adapter']}}
        self.assertFalse(activate_inference_arm(model,'hf_nf4_previous_adapter',plan))
        self.assertFalse(activate_inference_arm(model,'hf_nf4_recovery_adapter',plan))
        self.assertEqual(selected,['previous','default'])
        self.assertEqual(evaluation_arms({}),['hf_nf4_base','hf_nf4_coffee_adapter'])
        with self.assertRaises(ValueError):
            activate_inference_arm(model,'hf_nf4_base',plan)

    def test_failed_folder_is_found_by_recorded_task_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            job=Path(temp);episode=job/'Test/Plans/_coffee_task';episode.mkdir(parents=True)
            (episode/'plan.json').write_text(json.dumps({'name':'coffee_task','task_failed':True,'steps':[],
                'goal':{'action_goals':{'Drink Coffee':False}}}))
            (job/'audit.json').write_text(json.dumps({'status':'complete','drink_events':[]}))
            result=summarize(job,'coffee_task')
            self.assertFalse(result['verified_full_success'])
            self.assertFalse(result['actual_coffee_consumed'])
            self.assertEqual(result['steps'],0)

    def test_other_task_cannot_be_substituted(self):
        with tempfile.TemporaryDirectory() as temp:
            job=Path(temp);episode=job/'Test/Plans/coffee_task';episode.mkdir(parents=True)
            (episode/'plan.json').write_text(json.dumps({'name':'another_task'}))
            with self.assertRaisesRegex(RuntimeError,'exactly one'):
                summarize(job,'coffee_task')


if __name__=='__main__':unittest.main()
