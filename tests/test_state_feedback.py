"""Offline checks of verified state and the actual patched official action loop."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT/'scripts'))
sys.path.insert(0, str(PROJECT))
from interventions.state_feedback import capture_state, pickup_precondition_error, state_block
from interventions.parser_feedback import make_parser_feedback, apply_parser_feedback
from run_state_feedback import patch_sources
import shutil


def scenario(inventory=None, goals=None):
    return SimpleNamespace(
        controller=SimpleNamespace(last_event=SimpleNamespace(metadata={
            'inventoryObjects': [] if inventory is None else inventory,
            'objects': [{'objectId':'spray-id', 'objectType':'SprayBottle'}]})),
        raw_plan=SimpleNamespace(goal=SimpleNamespace(action_goals=goals or {})))


class StateTests(unittest.TestCase):
    def test_inventory_and_spray_flag_are_from_recorded_state(self):
        env = scenario([{'objectId':'spray-id'}], {'Spray Mirror':False})
        before = capture_state(env)
        self.assertIn('Holding: SprayBottle', state_block(before))
        self.assertIn('Hand available: no', state_block(before))
        self.assertIn('not per-instance): no', state_block(before))
        self.assertIn('occupied by SprayBottle', pickup_precondition_error('pickup','Cloth',before))
        self.assertIsNone(pickup_precondition_error('spray','Mirror',before))
        env.raw_plan.goal.action_goals['Spray Mirror'] = True
        self.assertTrue(capture_state(env)['mirror_sprayed_task_flag'])
        self.assertFalse(before['mirror_sprayed_task_flag'])

    def test_missing_state_is_unknown_not_free_or_unsprayed(self):
        env = scenario()
        del env.controller.last_event.metadata['inventoryObjects']
        state = capture_state(env)
        self.assertIn('Holding: unknown', state_block(state))
        self.assertIn('Hand available: unknown', state_block(state))
        self.assertIn('not per-instance): unknown', state_block(state))
        self.assertIsNone(pickup_precondition_error('pickup','Cloth',state))
        self.assertIn('Last action failure: exact error', state_block(state,'exact error'))

    def test_empty_hand_and_unknown_held_identity(self):
        self.assertTrue(capture_state(scenario())['hand_available'])
        state = capture_state(scenario([{'objectId':'not-in-metadata'}]))
        self.assertFalse(state['hand_available'])
        self.assertIn('UnknownObject', pickup_precondition_error('pickup','Cloth',state))


class ParserFeedbackTests(unittest.TestCase):
    def test_exact_reason_and_choice_are_preserved_without_name_substitution(self):
        reason = '- FAIL: Invalid object extracted: [Bottle]'
        message = make_parser_feedback(reason, 'PICKUP', 'Bottle')
        self.assertIn(reason, message)
        self.assertIn('Attempted action: PICKUP; object: Bottle', message)
        self.assertIn('AVAILABLE OBJECTS', message)
        self.assertNotIn('WineBottle', message)

    def test_existing_error_identity_and_count_are_preserved(self):
        error = SimpleNamespace(error_msg='generic', error_type='Undoable')
        player = SimpleNamespace(
            scenario=SimpleNamespace(step_error=error, plan_errors=[error]),
            plan=SimpleNamespace(steps=[SimpleNamespace(action_success=False)]))
        apply_parser_feedback(player, 'specific')
        self.assertIs(player.scenario.step_error, error)
        self.assertEqual(len(player.scenario.plan_errors), 1)
        self.assertEqual(error.error_msg, 'specific')
        self.assertEqual(error.error_type, 'Undoable')
        player.plan.steps[-1].action_success = True
        with self.assertRaises(RuntimeError):
            apply_parser_feedback(player, 'must not override success')


class OfficialIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.snapshot = Path(cls.tmp.name)/'benchmark'
        source = PROJECT/'results/development_baseline_20261203T075704Z/frozen_benchmark'
        shutil.copytree(source, cls.snapshot, symlinks=True)
        patch_sources(cls.snapshot, parser_feedback=True)
        sys.path.insert(0, str(cls.snapshot))
        from AsgardBench.player import Player
        from AsgardBench.plan import Plan
        from AsgardBench.constants import Action
        from PIL import Image
        cls.Player, cls.Plan, cls.Action, cls.Image = Player, Plan, Action, Image

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def make_player(self, folder):
        env = scenario([{'objectId':'spray-id'}], {'Spray Mirror':False})
        env.save_dir = str(folder)
        env.cur_image = self.Image.new('RGB',(16,16))
        env.cur_observations = ["I'm holding SprayBottle"]
        env.cur_bounding_boxes = {}
        env.cur_pose = None
        env.step_error = None
        env.plan_errors = []
        env.capture_world_state = Mock()
        def record(**kwargs):
            env.step_error = SimpleNamespace(**kwargs)
            env.plan_errors.append(env.step_error)
        env.record_step_error = record
        env.do = Mock()
        player = self.Player.__new__(self.Player)
        player.scenario = env
        plan_data = json.loads((PROJECT/'results/feedback_investigation_workspace/evidence/01_simple/plan.json').read_text())
        player.plan = self.Plan.from_dict(plan_data)
        player.plan.steps = []
        player.last_object_name_dict = {}
        player.last_action = None
        return player

    def test_guard_records_a_failed_official_step_without_dispatch_or_camera_change(self):
        with tempfile.TemporaryDirectory() as folder:
            player = self.make_player(Path(folder))
            player.get_last_object_name = Mock(side_effect=AssertionError('Should not resolve an object on rejection'))
            image = player.step(self.Action.PICKUP, 'Cloth')
            player.scenario.do.assert_not_called()
            player.scenario.capture_world_state.assert_not_called()
            player.get_last_object_name.assert_not_called()
            self.assertIs(image, player.scenario.cur_image)
            self.assertFalse(player.plan.steps[-1].action_success)
            self.assertEqual(len(player.plan.steps),1)
            self.assertEqual(len(player.scenario.plan_errors),1)
            self.assertEqual(player.last_action,self.Action.PICKUP)
            saved = json.loads((Path(folder)/'plan.json').read_text())['steps'][0]
            self.assertEqual(saved['action'],'pickup')
            self.assertEqual(saved['object'],'Cloth')
            self.assertIn('[INVENTORY GUARD]', saved['log'])

    def test_free_hand_pickup_and_nonpickup_still_use_official_dispatch(self):
        with tempfile.TemporaryDirectory() as folder:
            player = self.make_player(Path(folder))
            player.get_last_object_name = Mock(return_value=None)
            def dispatch(action,*args):
                player.scenario.step_error = None
            player.scenario.do.side_effect = dispatch
            player.scenario.controller.last_event.metadata['inventoryObjects'] = []
            player.step(self.Action.PICKUP,'Cloth')
            self.assertTrue(player.plan.steps[-1].action_success)
            self.assertEqual(player.scenario.do.call_args.args[0], self.Action.PICKUP)
            player.scenario.controller.last_event.metadata['inventoryObjects'] = [{'objectId':'spray-id'}]
            player.step(self.Action.SPRAY,'Mirror')
            self.assertEqual(player.scenario.do.call_args.args[0], self.Action.SPRAY)
            self.assertEqual(player.scenario.do.call_count,2)

    def test_actual_official_loop_supplies_updated_state_and_specific_failure(self):
        from AsgardBench.Model import model_tester as module
        from AsgardBench.Utils.config_utils import EvaluationConfig
        from AsgardBench.constants import FeedbackType
        import time
        with tempfile.TemporaryDirectory() as folder:
            player = self.make_player(Path(folder))
            player.start = Mock(return_value=player.scenario.cur_image)
            player.complete = Mock()
            player.scenario.raw_plan.goal.evaluate_goals = Mock(side_effect=[False, True])
            player.get_last_object_name = Mock(return_value=None)
            player.scenario.do.side_effect = lambda *a: setattr(player.scenario,'step_error',None)
            tester = module.ModelTester.__new__(module.ModelTester)
            tester.config = EvaluationConfig(feedback_type=FeedbackType.DETAILED, use_memory=False, full_steps=False)
            tester.plan_folder = folder
            tester.test_plan_dir = 'offline'
            tester.model_id = 'offline'
            tester.replay = False
            tester.check_step_limit = Mock(return_value=False)
            tester.model = Mock()
            tester.model.get_response.side_effect = ['Action: PICKUP Cloth', 'Action: SPRAY Mirror']
            with patch.object(module, 'Player', return_value=player), patch.object(module.ItemCache,'get_scene_types',return_value=['Cloth','Mirror','SprayBottle']):
                tester.test_plan(player.plan,0,1,time.time(),0)
            self.assertEqual(tester.model.get_response.call_count,2)
            first = tester.model.get_response.call_args_list[0].args[2]
            second = tester.model.get_response.call_args_list[1].args[2]
            self.assertIn('Holding: SprayBottle', first)
            self.assertIn('Hand available: no',first)
            self.assertIn('Last action failure: Pickup rejected:', second)
            self.assertIn('your hand is occupied by SprayBottle',second)
            self.assertEqual(player.scenario.do.call_count,1)
            self.assertIn('VERIFIED CURRENT STATE',player.plan.steps[0].partial_prompt)
            evidence = Path(folder)/player.plan.name/'state_feedback'
            prompts = sorted(evidence.glob('*.txt'))
            self.assertEqual(len(prompts),2)
            self.assertEqual(prompts[1].read_text(),second)
            state = json.loads((evidence/'decision_0002.json').read_text())
            self.assertFalse(state['state']['mirror_sprayed_task_flag'])
            self.assertIn('occupied by SprayBottle',state['last_failure'])

    def run_parser_case(self, response):
        from AsgardBench.Model import model_tester as module
        from AsgardBench.Utils.config_utils import EvaluationConfig
        from AsgardBench.constants import FeedbackType
        import time
        with tempfile.TemporaryDirectory() as folder:
            player = self.make_player(Path(folder))
            player.scenario.controller.last_event.metadata['inventoryObjects'] = []
            player.start = Mock(return_value=player.scenario.cur_image)
            player.complete = Mock()
            player.get_last_object_name = Mock(return_value=None)
            player.scenario.raw_plan.goal.evaluate_goals = Mock(side_effect=[False, True])
            def dispatch(action, specifier, *args):
                player.scenario.step_error = None
                if action == self.Action.INVALID_RESPONSE:
                    player.scenario.record_step_error(
                        action_name=action.value, object_name=specifier.types[0],
                        error_msg='Object name cannot be None', error_type='Undoable')
            player.scenario.do.side_effect = dispatch
            tester = module.ModelTester.__new__(module.ModelTester)
            tester.config = EvaluationConfig(feedback_type=FeedbackType.DETAILED, use_memory=False, full_steps=False)
            tester.plan_folder, tester.test_plan_dir, tester.model_id = folder, 'offline', 'offline'
            tester.replay = False
            tester.check_step_limit = Mock(return_value=False)
            tester.model = Mock()
            tester.model.get_response.side_effect = [response, 'Action: FIND Mug']
            with patch.object(module, 'Player', return_value=player), patch.object(module.ItemCache,'get_scene_types',return_value=['Mug','WineBottle']):
                tester.test_plan(player.plan,0,1,time.time(),0)
            self.assertEqual(tester.model.get_response.call_count, 2)
            self.assertEqual(len(player.plan.steps), 2)
            self.assertEqual(len(player.scenario.plan_errors), 1)
            self.assertEqual(player.plan.steps[0].action, self.Action.INVALID_RESPONSE)
            self.assertFalse(player.plan.steps[0].action_success)
            self.assertTrue(player.plan.steps[1].action_success)
            self.assertEqual(player.plan.steps[0].model_response, response)
            self.assertEqual(player.scenario.do.call_args_list[0].args[0], self.Action.INVALID_RESPONSE)
            self.assertEqual(player.scenario.do.call_args_list[1].args[0], self.Action.FIND)
            error = player.scenario.plan_errors[0].error_msg
            second = tester.model.get_response.call_args_list[1].args[2]
            self.assertIn(error, second)
            self.assertNotIn('Object name cannot be None', second)
            evidence = Path(folder)/player.plan.name/'state_feedback'
            snapshot = json.loads((evidence/'decision_0002.json').read_text())
            self.assertEqual(snapshot['last_failure'], error)
            self.assertEqual((evidence/'decision_0002.txt').read_text(), second)
            self.assertIn('[PARSER FEEDBACK]', player.plan.steps[0].log)
            return error

    def test_actual_loop_returns_specific_parser_rejections_without_free_retries(self):
        cases = [
            ('Action: PICKUP Bottle', 'Invalid object extracted: [Bottle]'),
            ('There is a mug.', 'Action content not found'),
            ('Action: FLY Mug', 'Invalid action extracted: [FLY]'),
            ('Action: FLY Bottle', 'Invalid action and object extracted: [FLY] [Bottle]'),
            ('Action: PICKUP', 'Action content not found'),
        ]
        for response, reason in cases:
            with self.subTest(response=response):
                self.assertIn(reason, self.run_parser_case(response))

    def test_default_patch_matches_the_preserved_v1_runner(self):
        import hashlib
        with tempfile.TemporaryDirectory() as folder:
            snapshot = Path(folder)/'benchmark'
            source = PROJECT/'results/development_baseline_20261203T075704Z/frozen_benchmark'
            shutil.copytree(source, snapshot, symlinks=True)
            patch_sources(snapshot)
            actual = {str(p.relative_to(snapshot)):hashlib.sha256(p.read_bytes()).hexdigest()
                      for p in snapshot.rglob('*') if p.is_file() and '.venv' not in p.parts and '__pycache__' not in p.parts}
            previous = json.loads((PROJECT/'results/state_feedback_20261210T130336_062145Z/manifest.json').read_text())
            self.assertEqual(actual, previous['frozen_sha256'])


if __name__ == '__main__':
    unittest.main()
