"""Observed memory invalidation, navigation reuse, and ordered task evidence."""
import copy
import importlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import test_state_feedback as common
from interventions.episode_memory import EpisodeMemory
from interventions.memory_patch import patch_memory_sources
from interventions.visibility_patch import patch_visibility_sources
from run_state_feedback import patch_sources, replace_once, prepare, DEFAULT_BASELINE

PROJECT = Path(__file__).resolve().parents[1]


def object_data(kind='Mug', name=None, **extra):
    return dict(objectId=name or kind+'_1', name=name or kind+'_1', objectType=kind,
        position={'x': 1, 'y': 1, 'z': 1}, visible=True, parentReceptacles=[], **extra)


def environment(objects):
    goal = dict(state_goals=[dict(object_type='Faucet', state='isToggled', value=False, outcome='failure')],
        put_away_goals=[dict(object_type='Mug', outcome='failure')], action_goals={'Drink Coffee': False})
    return SimpleNamespace(controller=SimpleNamespace(last_event=SimpleNamespace(metadata=dict(
        objects=objects, inventoryObjects=[], agent={}))), raw_plan=SimpleNamespace(goal=SimpleNamespace(to_dict=lambda: goal)),
        get_agent_pose=Mock(return_value={'position': {'x': 0, 'y': 1, 'z': 0}, 'rotation': {'y': 90}, 'horizon': 20, 'standing': True}),
        is_visible=Mock(return_value=False), agent_teleport=Mock(return_value=True),
        distance_to_object=Mock(return_value=1.0), within_interaction_range=Mock(return_value=True))


class MemoryTests(unittest.TestCase):
    def memory(self):
        return EpisodeMemory('FloorPlan7', 'coffee__Mug_test', 'Prepare coffee, drink, wash and store mug')

    def test_preparation_rejects_unimplemented_noncoffee_profiles_before_creating_bundle(self):
        with self.assertRaisesRegex(ValueError, 'coffee tasks only'):
            prepare(DEFAULT_BASELINE, [1], episode_memory=True)

    def test_only_observed_objects_recorded_and_movement_invalidates_interaction_pose(self):
        mug = object_data(isDirty=True)
        hidden = object_data('Cabinet'); hidden['visible'] = False
        env, memory = environment([mug, hidden]), self.memory()
        memory.observe(env, 0)
        self.assertNotIn('Cabinet_1', memory.objects)
        memory.objects['Mug_1']['viewpoints']['put'] = {'position': {'x': 99}}
        mug['position']['x'] = 3
        memory.observe(env, 1)
        self.assertNotIn('put', memory.objects['Mug_1']['viewpoints'])
        env.controller.last_event.metadata['inventoryObjects'] = [{'objectId': 'Mug_1'}]
        memory.observe(env, 2)
        self.assertTrue(memory.objects['Mug_1']['held'])
        self.assertFalse(memory.objects['Mug_1']['viewpoints'])

    def test_cached_find_verifies_target_and_range_and_invalidates_bad_pose(self):
        for arrived, visible, reachable in [(True, True, True), (False, True, True), (True, False, True), (True, True, False)]:
            with self.subTest(arrived=arrived, visible=visible, reachable=reachable):
                env, memory = environment([object_data('SinkBasin')]), self.memory()
                memory.observe(env, 1)
                env.agent_teleport.return_value = arrived
                env.is_visible.side_effect = [False, visible]
                env.within_interaction_range.return_value = reachable
                success = arrived and visible and reachable
                self.assertEqual(memory.try_viewpoint(env, 'SinkBasin_1'), success)
                self.assertEqual(memory.events[-1]['fallback_to_official_find'], not success)
                self.assertEqual(bool(memory.objects['SinkBasin_1']['viewpoints']), success)

    def test_unseen_target_never_uses_a_cached_viewpoint(self):
        env, memory = environment([]), self.memory()
        self.assertFalse(memory.try_viewpoint(env, 'SinkBasin_never_seen'))
        env.agent_teleport.assert_not_called()

    def test_drinking_water_or_failed_coffee_does_not_complete_coffee_goal(self):
        for liquid, successful in [('water', True), ('coffee', False)]:
            env, memory = environment([object_data(isFilledWithLiquid=True, fillLiquid=liquid, isDirty=False)]), self.memory()
            env.controller.last_event.metadata['inventoryObjects'] = [{'objectId': 'Mug_1'}]
            memory.observe(env, 0); memory.before_action(env)
            player = SimpleNamespace(scenario=env, last_object_name_dict={'Mug': 'Mug_1'}, plan=SimpleNamespace(steps=[
                SimpleNamespace(action='drink', object='Mug', action_success=successful)]))
            memory.after_action(player)
            env.raw_plan.goal.to_dict()['action_goals']['Drink Coffee'] = True
            self.assertFalse(memory.progress(env)['stages']['Drink coffee'])
            self.assertFalse(memory.progress(env)['completion_ready'])

    def test_clean_before_drink_does_not_satisfy_after_drink_and_goal_can_regress(self):
        mug = object_data(isDirty=False, isFilledWithLiquid=True, fillLiquid='coffee')
        env, memory = environment([mug]), self.memory()
        env.controller.last_event.metadata['inventoryObjects'] = [{'objectId': 'Mug_1'}]
        memory.observe(env, 0); memory.before_action(env)
        player = SimpleNamespace(scenario=env, last_object_name_dict={'Mug': 'Mug_1'}, plan=SimpleNamespace(steps=[
            SimpleNamespace(action='drink', object='Mug', action_success=True)]))
        mug.update(isDirty=True, isFilledWithLiquid=False, fillLiquid=None)
        memory.after_action(player)
        self.assertTrue(memory.progress(env)['stages']['Drink coffee'])
        self.assertFalse(memory.progress(env)['stages']['Wash mug after drinking'])
        mug['isDirty'] = False
        memory.observe(env, 2)
        goal = env.raw_plan.goal.to_dict()
        goal['put_away_goals'][0]['outcome'] = 'success'
        goal['state_goals'][0]['outcome'] = 'success'
        goal['action_goals']['Drink Coffee'] = True
        self.assertTrue(memory.progress(env)['completion_ready'])
        mug['isDirty'] = True
        memory.observe(env, 3)
        self.assertFalse(memory.progress(env)['completion_ready'])
        self.assertFalse(memory.progress(env)['stages']['Store clean mug'])

    def test_successful_put_updates_occluded_object_without_hidden_coordinates(self):
        mug = object_data(isDirty=False)
        env, memory = environment([mug]), self.memory()
        env.controller.last_event.metadata['inventoryObjects'] = [{'objectId': 'Mug_1'}]
        memory.observe(env, 0); memory.before_action(env)
        env.controller.last_event.metadata['inventoryObjects'] = []
        mug['visible'] = False
        player = SimpleNamespace(scenario=env, last_object_name_dict={'Cabinet': 'Cabinet_exact'}, plan=SimpleNamespace(steps=[
            SimpleNamespace(action='put', object='Cabinet', action_success=True)]))
        memory.after_action(player)
        stored = memory.objects['Mug_1']
        self.assertEqual(stored['containers'], ['Cabinet_exact'])
        self.assertIsNone(stored['position'])
        self.assertFalse(stored['viewpoints'])
        self.assertFalse(stored['held'])


class MemoryIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.snapshot = Path(cls.tmp.name)/'benchmark'
        shutil.copytree(PROJECT/'results/development_baseline_20261203T075704Z/frozen_benchmark', cls.snapshot, symlinks=True)
        patch_sources(cls.snapshot, parser_feedback=True)
        patch_visibility_sources(cls.snapshot, replace_once)
        patch_memory_sources(cls.snapshot, replace_once)
        for name in list(sys.modules):
            if name == 'AsgardBench' or name.startswith('AsgardBench.'):
                del sys.modules[name]
        sys.path.insert(0, str(cls.snapshot))
        cls.Player = importlib.import_module('AsgardBench.player').Player
        cls.Plan = importlib.import_module('AsgardBench.plan').Plan
        cls.Action = importlib.import_module('AsgardBench.constants').Action
        from PIL import Image
        cls.Image = Image

    @classmethod
    def tearDownClass(cls):
        sys.path.remove(str(cls.snapshot))
        # Do not let this variant's imported modules leak into older-variant
        # integration tests later in the same unittest discovery process.
        for name in list(sys.modules):
            if name == 'AsgardBench' or name.startswith('AsgardBench.'):
                del sys.modules[name]
        cls.tmp.cleanup()

    make_player = common.OfficialIntegrationTests.make_player

    def test_actual_loop_records_memory_next_prompt_and_strict_completion_gate(self):
        from AsgardBench.Model import model_tester as module
        from AsgardBench.Utils.config_utils import EvaluationConfig
        from AsgardBench.constants import FeedbackType
        with tempfile.TemporaryDirectory() as folder:
            player = self.make_player(Path(folder)); env = player.scenario
            player.plan.name = 'coffee__Mug_offline'
            player.plan.task_description = 'Prepare coffee, drink, wash and store mug'
            env.get_agent_pose = Mock(return_value={'position': {'x': 0, 'y': 1, 'z': 0}, 'rotation': {'y': 90}, 'horizon': 0, 'standing': True})
            env.controller.last_event.metadata.update(objects=[object_data('SinkBasin')], inventoryObjects=[])
            env.raw_plan.goal.to_dict = Mock(return_value={'state_goals': [], 'put_away_goals': [], 'action_goals': {'Drink Coffee': True}})
            # Official success alone must not finish an episode without ordered evidence.
            env.raw_plan.goal.evaluate_goals = Mock(return_value=True)
            env.is_visible = Mock(return_value=True)
            env.do.return_value = 'SinkBasin_1'
            player.start = Mock(return_value=env.cur_image); player.complete = Mock()
            tester = module.ModelTester.__new__(module.ModelTester)
            tester.config = EvaluationConfig(feedback_type=FeedbackType.DETAILED, use_memory=True, full_steps=True)
            tester.plan_folder, tester.test_plan_dir, tester.model_id = folder, 'offline', 'offline'
            tester.replay = False
            tester.check_step_limit = Mock(side_effect=[False, True])
            tester.model = Mock()
            tester.model.get_response.return_value = 'Action: FIND SinkBasin'
            with patch.object(module, 'Player', return_value=player), patch.object(module.ItemCache,
                    'get_scene_types', return_value=['Mug', 'SinkBasin']):
                tester.test_plan(player.plan, 0, 1, time.time(), 0)
            self.assertEqual(len(player.plan.steps), 2)
            self.assertEqual(tester.model.get_response.call_count, 2)
            prompt = tester.model.get_response.call_args.args[2]
            self.assertIn('SECTION: OBSERVED OBJECT MEMORY', prompt)
            self.assertIn('SinkBasin_1', prompt)
            self.assertIn('Drink coffee: INCOMPLETE', prompt)
            evidence = Path(folder)/player.plan.name/'state_feedback'
            memory = json.loads((evidence/'decision_0002_memory_after.json').read_text())
            self.assertFalse(memory['progress']['completion_ready'])
            self.assertEqual(memory['step'], 2)

    def test_actual_scenario_find_uses_cached_viewpoint_and_preserves_fallback(self):
        from AsgardBench.scenario import Scenario
        from AsgardBench.constants import Action
        for reused in (True, False):
            env = Scenario.__new__(Scenario)
            env.episode_memory = Mock()
            env.episode_memory.try_viewpoint.return_value = reused
            env.is_sliced = Mock(return_value=False)
            env.is_in_container = Mock(return_value=False)
            env.agent_find = Mock()
            env.execute_action = Mock()
            result = env._do_manual_action(Action.FIND, 'SinkBasin_exact', '', [])
            self.assertEqual(result, 'SinkBasin_exact')
            env.episode_memory.try_viewpoint.assert_called_once_with(env, 'SinkBasin_exact')
            self.assertEqual(env.execute_action.call_count, 0 if reused else 1)

    def test_real_official_pose_and_distance_signature_work_for_navigation(self):
        from AsgardBench.objects import Pose
        env, memory = environment([object_data('SinkBasin')]), EpisodeMemory('FloorPlan7', 'coffee__test', 'coffee')
        env.get_agent_pose.return_value = Pose(position={'x': 0, 'y': 1, 'z': 0}, rotation=90, isStanding=False, horizon=30)
        memory.observe(env, 0)
        json.dumps(memory.snapshot(env, 0))
        env.is_visible.side_effect = [False, True]
        self.assertTrue(memory.try_viewpoint(env, 'SinkBasin_1'))
        self.assertFalse(env.agent_teleport.call_args.args[0]['standing'])
        env.within_interaction_range.assert_called_once_with('SinkBasin_1', 1.0)


if __name__ == '__main__':
    unittest.main()
