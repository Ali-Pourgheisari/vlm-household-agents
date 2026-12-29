"""Recovery selection and counted actions through the patched official runner."""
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
from interventions.visibility_patch import patch_visibility_sources
from interventions.visibility_recovery import choose_recovery
from run_state_feedback import patch_sources, replace_once

PROJECT = Path(__file__).resolve().parents[1]


class SelectionTests(unittest.TestCase):
    def player(self, action='put', reason=None):
        from PIL import Image
        env = SimpleNamespace(
            step_error=SimpleNamespace(object_name='SinkBasin_exact',
                error_msg=reason or 'Cannot PUT in SinkBasin_exact as it is not visible.'),
            controller=SimpleNamespace(last_event=SimpleNamespace(metadata={'agent': {'rotation': {'y': 220}}})),
            cur_image=Image.new('RGB', (4, 4)),
            is_visible=Mock(return_value=False),
            get_obj_by_name=Mock(return_value={'objectType': 'SinkBasin'}))
        return SimpleNamespace(scenario=env, plan=SimpleNamespace(steps=[
            SimpleNamespace(action=action, object='SinkBasin', action_success=False)]))

    def test_only_real_interaction_visibility_errors_schedule_exact_target(self):
        player = self.player()
        choice = choose_recovery(player, ['SinkBasin'])
        self.assertEqual(choice['object_name'], 'SinkBasin_exact')
        self.assertEqual(choice['source_action'], 'put')
        self.assertFalse(choice['before']['target_visible'])
        player.scenario.controller.last_event.metadata['agent']['rotation']['y'] = 1
        self.assertEqual(choice['before']['agent']['rotation']['y'], 220)
        for action, reason in [('find', None), ('invalid_response', None),
                ('put', 'No object held.'), ('put', 'Cannot PUT in SinkBasin_exact as it is dirty.'),
                ('put', 'Parser rejected your response: sink not visible.')]:
            with self.subTest(action=action, reason=reason):
                self.assertIsNone(choose_recovery(self.player(action, reason), ['SinkBasin']))
        player.plan.steps[-1].action_success = True
        self.assertIsNone(choose_recovery(player, ['SinkBasin']))

    def test_unknown_wrong_instance_or_disallowed_target_does_not_dispatch(self):
        for obj in [None, {'objectType': 'Mug'}]:
            player = self.player()
            player.scenario.get_obj_by_name.return_value = obj
            self.assertIsNone(choose_recovery(player, ['SinkBasin']))
        self.assertIsNone(choose_recovery(self.player(), ['Mug']))


class RecoveryIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.snapshot = Path(cls.tmp.name)/'benchmark'
        source = PROJECT/'results/development_baseline_20261203T075704Z/frozen_benchmark'
        shutil.copytree(source, cls.snapshot, symlinks=True)
        patch_sources(cls.snapshot, parser_feedback=True)
        patch_visibility_sources(cls.snapshot, replace_once)
        # Other integration tests use a preserved earlier variant in this same
        # test process. Reload the package from this actual v3 source snapshot.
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
        cls.tmp.cleanup()

    make_player = common.OfficialIntegrationTests.make_player

    def run_case(self, folder, visible_after=True, find_error=False, stop_after_recovery=False):
        from AsgardBench.Model import model_tester as module
        from AsgardBench.Utils.config_utils import EvaluationConfig
        from AsgardBench.constants import FeedbackType
        player = self.make_player(Path(folder))
        env = player.scenario
        env.controller.last_event.metadata.update(inventoryObjects=[{'objectId': 'mug-id', 'objectType': 'Mug'}],
            agent={'position': {'x': 0, 'y': 1, 'z': 0}, 'rotation': {'y': 220}})
        env.get_obj_by_name = Mock(return_value={'name': 'SinkBasin_exact', 'objectType': 'SinkBasin'})
        env.is_visible = Mock(return_value=False)
        env.is_used_for_goal = Mock(return_value=False)
        player.start = Mock(return_value=env.cur_image)
        player.complete = Mock()
        env.raw_plan.goal.evaluate_goals = Mock(side_effect=[False, False, True])
        def dispatch(action, specifier, *args):
            env.step_error = None
            if action == self.Action.PUT and len(player.plan.steps) == 1:
                env.record_step_error(action_name='put', object_name='SinkBasin_exact',
                    error_msg='Cannot PUT in SinkBasin_exact as it is not visible.', error_type='Undoable')
                return None
            if action == self.Action.FIND:
                # A mere preferred_name still permits the official executor
                # to fall back to another object of the same type.
                self.assertEqual(specifier.names, ['SinkBasin_exact'])
                self.assertIsNone(specifier.types)
                env.cur_image = self.Image.new('RGB', (16, 16), 'blue')
                env.controller.last_event.metadata['agent']['rotation']['y'] = 180
                env.is_visible.return_value = visible_after
                if find_error:
                    env.record_step_error(action_name='find', object_name='SinkBasin_exact',
                        error_msg='Cannot find SinkBasin_exact as it is not visible.', error_type='Undoable')
            return 'SinkBasin_exact'
        env.do.side_effect = dispatch
        tester = module.ModelTester.__new__(module.ModelTester)
        tester.config = EvaluationConfig(feedback_type=FeedbackType.DETAILED, use_memory=True, full_steps=True)
        tester.plan_folder, tester.test_plan_dir, tester.model_id = folder, 'offline', 'offline'
        tester.replay = False
        tester.check_step_limit = Mock(side_effect=[False, True] if stop_after_recovery else [False, False])
        tester.model = Mock()
        tester.model.get_response.side_effect = [
            'THINGS TO REMEMBER:\nMug held\n\nAction: PUT SinkBasin',
            'Action: PUT SinkBasin']
        with patch.object(module, 'Player', return_value=player), patch.object(module.ItemCache,
                'get_scene_types', return_value=['SinkBasin', 'Mug']):
            tester.test_plan(player.plan, 0, 1, time.time(), 0)
        return player, tester, Path(folder)/player.plan.name/'state_feedback'

    def test_failed_put_then_counted_exact_find_then_new_model_choice_and_image(self):
        with tempfile.TemporaryDirectory() as folder:
            player, tester, evidence = self.run_case(folder)
            self.assertEqual([s.action for s in player.plan.steps], [self.Action.PUT, self.Action.FIND, self.Action.PUT])
            self.assertEqual(tester.model.get_response.call_count, 2)
            self.assertEqual(len(player.scenario.plan_errors), 1)
            self.assertFalse(player.plan.steps[0].action_success)
            self.assertTrue(player.plan.steps[1].action_success)
            self.assertIsNone(player.plan.steps[1].model_response)
            self.assertIn('[VISIBILITY RECOVERY]', player.plan.steps[1].log)
            self.assertIsNone(player.visibility_recovery_instance)
            prompt = tester.model.get_response.call_args_list[1].args[2]
            self.assertIn('Target visible now: yes', prompt)
            self.assertIn('The failed interaction has not been retried.', prompt)
            self.assertIn('Mug held', prompt)
            self.assertIn('Hand available: no', prompt)
            state = json.loads((evidence/'decision_0002.json').read_text())
            self.assertEqual(state['decision_source'], 'controller_visibility_recovery')
            self.assertFalse(state['model_request_sent'])
            result = json.loads((evidence/'decision_0002_recovery.json').read_text())
            self.assertTrue(result['pose_changed'])
            self.assertTrue(result['image_changed'])
            self.assertTrue(result['after']['target_visible'])
            current = tester.model.get_response.call_args_list[1].args[0]
            # The official loop removes the final temporary input, but the
            # before-action step image retains the fresh navigation result.
            self.assertTrue(current.endswith('2_cur_image.png'))
            saved = Path(folder)/player.plan.steps[2].image_filename
            self.assertEqual(self.Image.open(saved).getpixel((0, 0)), (0, 0, 255))

    def test_failed_or_ineffective_find_never_recurses_or_claims_visibility(self):
        for failed in [False, True]:
            with self.subTest(find_error=failed), tempfile.TemporaryDirectory() as folder:
                player, tester, evidence = self.run_case(folder, visible_after=False, find_error=failed)
                self.assertEqual(len(player.plan.steps), 3)
                self.assertEqual(tester.model.get_response.call_count, 2)
                self.assertIn('Target visible now: no', tester.model.get_response.call_args_list[1].args[2])
                result = json.loads((evidence/'decision_0002_recovery.json').read_text())
                self.assertFalse(result['after']['target_visible'])
                self.assertEqual(result['official_action_success'], not failed)
                self.assertEqual(len(player.scenario.plan_errors), 2 if failed else 1)

    def test_recovery_consumes_regular_step_budget_and_does_not_retry_put(self):
        with tempfile.TemporaryDirectory() as folder:
            player, tester, _ = self.run_case(folder, stop_after_recovery=True)
            self.assertEqual(len(player.plan.steps), 2)
            self.assertEqual(tester.model.get_response.call_count, 1)
            self.assertEqual(tester.check_step_limit.call_args.args[0], 2)
            self.assertEqual([c.args[0] for c in player.scenario.do.call_args_list], [self.Action.PUT, self.Action.FIND])

    def test_parser_feedback_variant_still_matches_preserved_v2(self):
        import hashlib
        with tempfile.TemporaryDirectory() as folder:
            snapshot = Path(folder)/'benchmark'
            source = PROJECT/'results/development_baseline_20261203T075704Z/frozen_benchmark'
            shutil.copytree(source, snapshot, symlinks=True)
            patch_sources(snapshot, parser_feedback=True)
            actual = {str(p.relative_to(snapshot)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in snapshot.rglob('*') if p.is_file() and '.venv' not in p.parts and '__pycache__' not in p.parts}
            prior = json.loads((PROJECT/'results/parser_feedback_20261212T194050_973870Z/manifest.json').read_text())
            self.assertEqual(actual, prior['frozen_sha256'])


if __name__ == '__main__':
    unittest.main()
