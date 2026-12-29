"""Preserve pending subgoals and reject a false FIND from actual frozen code."""
import ast
import json
from enum import Enum
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest import mock

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(PROJECT / 'scripts'))
from interventions.coffee_goal_recovery import GoalRecovery, install
from interventions.coffee_task_state import CoffeeTaskState
from coffee_goal_patch import apply


def mug(*, dirty=False, filled=False, liquid=None, held=True, key='mug'):
    return dict(objectId=key, objectType='Mug', visible=True, isPickedUp=held,
                isDirty=dirty, isFilledWithLiquid=filled, fillLiquid=liquid)


def meta(obj):
    return dict(objects=[obj], inventoryObjects=[dict(objectId=obj['objectId'],objectType='Mug')]
                if obj.get('isPickedUp') else [])


class GoalLedgerTests(unittest.TestCase):
    def setUp(self):
        self.state = CoffeeTaskState()
        self.goals = GoalRecovery()

    def act(self, action, target, old, new, success=True):
        before_meta, after_meta = meta(old), meta(new)
        step = self.state.snapshot()['step'] + 1
        self.state.observe(before_meta, step-1)
        before = self.state.snapshot()
        self.state.before_action(action,target,before_meta)
        after = self.state.after_action(action,target,success,after_meta,step)
        self.goals.after_action(action,target,success,before,after,before_meta['inventoryObjects'],[],step)
        return self.goals.snapshot(after)

    def test_preparation_clean_and_storage_never_complete_consumption(self):
        self.act('clean','Mug',mug(dirty=True),mug())
        value=self.act('put','Cabinet',mug(),mug(held=False))
        self.assertEqual(value['priority'],'consume_coffee')
        self.assertEqual(len(value['pending']),3)
        self.assertIn('consumption remains unfinished',self.goals.block(self.state.snapshot()))

    def test_only_ordered_physical_evidence_advances_all_three_goals(self):
        value=self.act('drink','Mug',mug(filled=True,liquid='coffee'),mug(dirty=True))
        self.assertEqual(value['priority'],'clean_after_drinking')
        value=self.act('clean','Mug',mug(dirty=True),mug())
        self.assertEqual(value['priority'],'store_washed_mug')
        value=self.act('put','Cabinet',mug(),mug(held=False))
        self.assertEqual(value['pending'],[])
        value=self.act('pickup','Mug',mug(held=False),mug())
        self.assertEqual(value['pending'],['store_washed_mug'])

    def test_failed_drink_or_successful_water_drink_never_claim_coffee(self):
        for success,liquid in ((False,'coffee'),(True,'water')):
            self.setUp()
            value=self.act('drink','Mug',mug(filled=True,liquid=liquid),mug(),success)
            self.assertEqual(value['priority'],'consume_coffee')

    def test_different_mug_storage_and_counter_put_do_not_complete_storage(self):
        self.act('drink','Mug',mug(filled=True,liquid='coffee'),mug(dirty=True))
        self.act('clean','Mug',mug(dirty=True),mug())
        value=self.act('put','Cabinet',mug(key='other'),mug(key='other',held=False))
        self.assertIn('store_washed_mug',value['pending'])
        value=self.act('put','CounterTop',mug(),mug(held=False))
        self.assertIn('store_washed_mug',value['pending'])

    def test_navigation_feedback_and_successful_relocations_have_no_raw_ids(self):
        state=self.state.snapshot()
        self.goals.after_action('find','Egg',False,state,state,[],
                               [dict(action='find',visible_after=False)],1)
        self.assertIn('did not expose a visible target',self.goals.block(state))
        self.goals.after_action('put','Fridge',True,state,state,
            [dict(objectId='SECRET_ID',objectType='Egg')],[],2)
        block=self.goals.block(state)
        self.assertIn('successfully placed in Fridge',block)
        self.assertNotIn('SECRET_ID',block)
        self.goals.after_action('find','Egg',True,state,state,[],[],3)
        self.assertNotIn('did not expose a visible target',self.goals.block(state))


class TruthfulFindTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory();self.addCleanup(self.folder.cleanup)
        class Action(str,Enum):
            FIND='find'
            PICKUP='pickup'
        self.Action=Action
        class AgentFailure(Exception):pass
        class AgentCantDo(Exception):
            def __init__(self,message,error_type):super().__init__(message)
        constants=ModuleType('AsgardBench.constants');constants.Action=Action
        objects=ModuleType('AsgardBench.objects')
        objects.AgentCantDo=AgentCantDo;objects.StepErrorType=SimpleNamespace(UNDOABLE='undoable')
        self.modules=mock.patch.dict(sys.modules,{'AsgardBench':ModuleType('AsgardBench'),
            'AsgardBench.constants':constants,'AsgardBench.objects':objects})
        self.modules.start();self.addCleanup(self.modules.stop)
        lock=json.loads((PROJECT/'baselines/parser_feedback_v2/lock.json').read_text())
        source=Path(lock['artifact_root'])/'payload/benchmark/AsgardBench/scenario.py'
        tree=ast.parse(source.read_text())
        cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Scenario')
        method=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_do_manual_action')
        scope=dict(c=SimpleNamespace(Action=Action,Color=SimpleNamespace(YELLOW='yellow')),
            AgentFailure=AgentFailure,AgentCantDo=AgentCantDo,
            StepErrorType=objects.StepErrorType,Utils=SimpleNamespace(print_color=lambda *a:None))
        exec(compile(ast.Module(body=[method],type_ignores=[]),'actual frozen Scenario._do_manual_action','exec'),scope)
        class Scenario:
            _do_manual_action=scope['_do_manual_action']
            def __init__(self,visible):self.visible=visible;self.calls=0
            def is_sliced(self,name):return False
            def is_in_container(self,name):return False
            def is_visible(self,name):return self.visible
            def get_obj_by_name(self,name,must_exist=False):return dict(objectType='Egg')
            def execute_action(self,name,fn):
                self.calls+=1
                if not self.visible:raise AgentFailure('navigation exhausted')
            def agent_find(self,name):return self.visible
        class Player:
            def __init__(self):pass
            def step(self,*args):pass
        self.Scenario,self.Player,self.Error=Scenario,Player,AgentCantDo

    def test_actual_frozen_false_success_is_rejected_without_extra_navigation(self):
        scenario=self.Scenario(False)
        self.assertEqual(scenario._do_manual_action(self.Action.FIND,'Egg_instance','',[]),'Egg_instance')
        self.assertEqual(scenario.calls,1)
        receipt=install(self.Scenario,self.Player,self.folder.name)
        with self.assertRaisesRegex(self.Error,'did not make Egg_instance visible'):
            scenario._do_manual_action(self.Action.FIND,'Egg_instance','',[])
        self.assertEqual(scenario.calls,2)
        self.assertTrue(receipt['manual_attempts'][-1]['truthful_find_rejection'])

    def test_a_real_visible_find_is_preserved(self):
        scenario=self.Scenario(True)
        receipt=install(self.Scenario,self.Player,self.folder.name)
        self.assertEqual(scenario._do_manual_action(self.Action.FIND,'Egg_instance','',[]),'Egg_instance')
        self.assertEqual(scenario.calls,1)
        self.assertTrue(receipt['manual_attempts'][-1]['returned_success'])


class SnapshotPatchTests(unittest.TestCase):
    def test_only_four_declared_files_change_and_prompt_records_pending_goals(self):
        from verify_coffee_teacher import snapshot,inventory
        lock=json.loads((PROJECT/'baselines/parser_feedback_v2/lock.json').read_text())
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/'benchmark'
            snapshot(Path(lock['artifact_root'])/'payload/benchmark',target)
            before=inventory(target)
            receipt=apply(target,PROJECT/'interventions/coffee_task_state.py',
                          PROJECT/'interventions/coffee_goal_recovery.py')
            after=inventory(target)
            changed=sorted(k for k in before.keys()|after.keys() if before.get(k)!=after.get(k))
            self.assertEqual(changed,receipt['changed_files'])
            self.assertEqual(len(changed),4)
            tester=(target/'AsgardBench/Model/model_tester.py').read_text()
            self.assertIn('player.coffee_goal_recovery.block(',tester)
            self.assertIn('"coffee_goal_recovery": player.coffee_goal_recovery.snapshot',tester)
            self.assertIn('if goals_completed:\n                break',tester)


if __name__=='__main__':unittest.main()
