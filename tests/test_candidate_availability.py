import ast
import copy
from enum import Enum
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from types import SimpleNamespace

PROJECT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PROJECT/'interventions'))
sys.path.insert(0,str(PROJECT/'scripts'))
from candidate_availability import CandidateAvailability
from candidate_availability_patch import apply
from run_coffee_availability import outcome,ARMS,TASKS


def missing(name='SaltShaker'):
    return 'No candidate objects for action find with specifier Types: '+name


class AvailabilityTests(unittest.TestCase):
    def make(self):
        a=CandidateAvailability(['Mug','SaltShaker','Egg','EggCracked'])
        a.after_action('find','SaltShaker',missing(),1)
        return a

    def test_exact_frozen_failure_excludes_only_that_canonical_type(self):
        a=self.make()
        self.assertEqual(a.allowed_types(),['Mug','Egg','EggCracked'])
        self.assertEqual(a.snapshot()['master_vocabulary'],['Mug','SaltShaker','Egg','EggCracked'])
        self.assertEqual(a.events[0]['decision'],1)

    def test_visibility_inventory_compatibility_and_goal_errors_never_mean_absent(self):
        for error in ['Cannot pick up SaltShaker as it is not visible.',
                      'Pickup rejected: your hand is occupied by Mug.',
                      'Cannot PUT SaltShaker in CoffeeMachine as they are not compatible.',
                      'All Types: SaltShaker are already being used to fullfill a goal',None]:
            a=CandidateAvailability(['Mug','SaltShaker'])
            a.after_action('find','SaltShaker',error,1)
            self.assertEqual(a.allowed_types(),['Mug','SaltShaker'])

    def test_nonfind_and_noncanonical_specifiers_never_exclude(self):
        for action,target,error in [('pickup','SaltShaker',missing()),('find','Shaker',missing('Shaker')),
                                    ('find','SaltShaker',missing()+', Egg'),('find','SaltShaker',missing()+' other')]:
            a=CandidateAvailability(['Mug','SaltShaker'])
            a.after_action(action,target,error,1)
            self.assertFalse(a.blocked)

    def test_real_enum_and_error_shape(self):
        class Action(Enum): FIND='find'
        a=CandidateAvailability(['SaltShaker'])
        a.after_action(Action.FIND,'SaltShaker',SimpleNamespace(error_msg=missing()),8)
        self.assertFalse(a.allowed_types())

    def test_unrelated_success_does_not_clear_and_episode_does_not_leak(self):
        a=self.make();a.after_action('find','Mug',None,2)
        a.observe({'objects':[],'inventoryObjects':[]},3)
        self.assertIn('SaltShaker',a.blocked)
        self.assertIn('SaltShaker',CandidateAvailability(a.vocabulary).allowed_types())

    def test_hidden_metadata_does_not_restore(self):
        a=self.make();a.observe({'objects':[{'objectType':'SaltShaker','objectId':'hidden','visible':False}], 'inventoryObjects':[]},2)
        self.assertIn('SaltShaker',a.blocked)

    def test_visible_instance_restores_and_can_be_excluded_again(self):
        a=self.make();a.observe({'objects':[{'objectType':'SaltShaker','objectId':'new','visible':True}], 'inventoryObjects':[]},2)
        self.assertIn('SaltShaker',a.allowed_types())
        self.assertEqual(a.events[-1]['event'],'restored')
        a.after_action('find','SaltShaker',missing(),3)
        self.assertIn('SaltShaker',a.blocked)

    def test_held_id_or_inventory_type_restores_without_hidden_inventory(self):
        for data in [{'objects':[{'objectType':'SaltShaker','objectId':'held','visible':False}], 'inventoryObjects':[{'objectId':'held'}]},
                     {'objects':[], 'inventoryObjects':[{'objectType':'SaltShaker'}]}]:
            a=self.make();a.observe(data,2)
            self.assertIn('SaltShaker',a.allowed_types())

    def test_multiple_candidates_visible_or_held_restore_type(self):
        a=self.make();a.observe({'objects':[{'objectType':'SaltShaker','objectId':'a','visible':False},
                                                   {'objectType':'SaltShaker','objectId':'b','visible':True}]},2)
        self.assertIn('SaltShaker',a.allowed_types())

    def test_future_creation_vocabulary_is_not_globally_pruned(self):
        a=self.make();a.observe({'objects':[]},2)
        self.assertIn('EggCracked',a.allowed_types())
        self.assertEqual(len(a.events),1)

    def test_snapshot_is_defensive(self):
        a=self.make();s=a.snapshot();s['blocked']['SaltShaker']['decision']=999;s['events'].clear()
        self.assertEqual(a.blocked['SaltShaker']['decision'],1);self.assertEqual(len(a.events),1)


class PatchTests(unittest.TestCase):
    def test_actual_frozen_source_patch_changes_only_two_files_and_preserves_loop(self):
        source=PROJECT/'results/coffee_goal_recovery_20261225T142613+0100/evaluation/original_16_current_runtime/benchmark'
        with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
            root=Path(tmp)/'private';root.mkdir()
            for name in ['AsgardBench/player.py','AsgardBench/Model/model_tester.py']:
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source/name,p)
            original=(root/'AsgardBench/Model/model_tester.py').read_text()
            receipt=apply(root,PROJECT/'interventions/candidate_availability.py')
            self.assertEqual(receipt['changed_files'],['AsgardBench/Model/candidate_availability.py','AsgardBench/Model/model_tester.py'])
            actual=(root/'AsgardBench/Model/model_tester.py').read_text()
            self.assertEqual(original.count('player.step('),actual.count('player.step('))
            for term in ['MAX_CONSECUTIVE_FAILURES','MAX_REPEATS','MAX_STEPS','player.task_done()']:
                self.assertEqual(original.count(term),actual.count(term))
            self.assertEqual(sum(isinstance(n,ast.While) for n in ast.walk(ast.parse(original))),sum(isinstance(n,ast.While) for n in ast.walk(ast.parse(actual))))
            self.assertNotIn('UNFINISHED COFFEE GOALS',actual)
            self.assertIn('objects_in_scene_list = target_availability.allowed_types()',actual)
            self.assertIn('response, objects_in_scene_list',actual)
            compile(actual,'patched','exec')
            with self.assertRaises(ValueError):apply(root,PROJECT/'interventions/candidate_availability.py')

    def test_actual_postaction_hook_uses_counted_plan_length_after_official_increment(self):
        source=PROJECT/'results/coffee_goal_recovery_20261225T142613+0100/evaluation/original_16_current_runtime/benchmark'
        with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
            root=Path(tmp)/'private';root.mkdir()
            for name in ['AsgardBench/player.py','AsgardBench/Model/model_tester.py']:
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source/name,p)
            apply(root,PROJECT/'interventions/candidate_availability.py')
            tree=ast.parse((root/'AsgardBench/Model/model_tester.py').read_text())
            calls=[n for n in ast.walk(tree) if isinstance(n,ast.Expr) and isinstance(n.value,ast.Call)
                   and isinstance(n.value.func,ast.Attribute) and n.value.func.attr=='after_action'
                   and isinstance(n.value.func.value,ast.Name) and n.value.func.value.id=='target_availability']
            writes=[n for n in ast.walk(tree) if isinstance(n,ast.Expr) and isinstance(n.value,ast.Call)
                    and isinstance(n.value.func,ast.Attribute) and n.value.func.attr=='write_text'
                    and 'availability_after_' in ast.unparse(n)]
            self.assertEqual(len(calls),1);self.assertEqual(len(writes),1)
            a=CandidateAvailability(['Mug','SaltShaker'])
            player=SimpleNamespace(plan=SimpleNamespace(steps=[None]*28),
                                   scenario=SimpleNamespace(step_error=SimpleNamespace(error_msg=missing())))
            env=dict(target_availability=a,player=player,step_count=28,action='find',object_type='SaltShaker',
                     evidence_prefix=Path(tmp)/'decision_0028',json=json)
            exec(compile(ast.Module(body=calls+writes,type_ignores=[]),'actual_injected_hook','exec'),env)
            self.assertEqual(a.events[-1]['decision'],28)
            self.assertEqual(a.blocked['SaltShaker']['decision'],28)
            self.assertTrue((Path(tmp)/'availability_after_0028.json').exists())
            self.assertFalse((Path(tmp)/'availability_after_0029.json').exists())

    def test_saved_primary_failure_and_visibility_loop_have_different_treatment(self):
        r=PROJECT/'results/coffee_goal_recovery_20261225T142613+0100'
        c=json.loads((r/'evaluation/comparison.json').read_text())
        p=json.loads(Path(c['tasks'][0]['current_runtime']['plan']).read_text())
        a=CandidateAvailability(['Mug','SaltShaker'])
        for i,s in enumerate(p['steps'][27:]):
            error=s['log'].split('[STEP ERROR] ')[1].splitlines()[0]
            a.after_action(s['action'],s['object'],error,28+i)
        self.assertEqual(a.allowed_types(),['Mug']);self.assertEqual(len(a.events),1)
        a=CandidateAvailability(['Mug','SaltShaker'])
        a.after_action('find','Mug','Cannot pick up Mug as it is not visible.',1)
        self.assertEqual(a.allowed_types(),['Mug','SaltShaker'])


class AcceptanceTests(unittest.TestCase):
    def comparison(self):
        return dict(state='completed',source_unchanged=True,tasks=[dict(episode=t,matched_start=True,
            **{ARMS[0]:dict(verified_full_success=i!=0),ARMS[1]:dict(verified_full_success=True)}) for i,t in enumerate(TASKS)])

    def test_fixed_rule_requires_primary_gain_retention_and_matching(self):
        c=self.comparison();self.assertTrue(outcome(c)['meets_fixed_rule'])
        for mutate in [lambda c:c['tasks'][1][ARMS[1]].update(verified_full_success=False),
                       lambda c:c['tasks'][0][ARMS[1]].update(verified_full_success=False),
                       lambda c:c['tasks'][3].update(matched_start=False)]:
            x=copy.deepcopy(c);mutate(x);self.assertFalse(outcome(x)['meets_fixed_rule'])
        c['tasks'].reverse()
        with self.assertRaises(ValueError):outcome(c)

    def test_no_default_adoption_or_training(self):
        v=outcome(self.comparison())
        self.assertFalse(v['automatic_default_change']);self.assertEqual(v['new_optimizer_updates'],0)


if __name__=='__main__':unittest.main()
