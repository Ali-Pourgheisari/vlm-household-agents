"""Offline regression tests on private copies of the actual v2 official code."""
from contextlib import contextmanager, redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / 'scripts'))
from coffee_action_patch import apply, SCENARIO
from coffee_brew_guard import BrewGuard, TASK, COFFEE_TASKS
from evaluate_coffee_qlora import evaluation_runtime_variant
from verify_coffee_teacher import snapshot

LOCK = json.loads((PROJECT / 'baselines/parser_feedback_v2/lock.json').read_text())
SOURCE = Path(LOCK['artifact_root']) / 'payload/benchmark'
DIRTY = 'Cannot toggle CoffeeMachine_a321 as the mug is dirty.'
INVISIBLE = 'Cannot PUT in CoffeeMachine_a321 as it is not visible.'
HELD = dict(inventory_known=True, hand_available=False, held_objects=[dict(object_type='Mug')])


class GuardTests(unittest.TestCase):
    def pending(self):
        guard = BrewGuard()
        guard.observe('toggle_on', 'CoffeeMachine', False, DIRTY)
        guard.observe('clean', 'Mug', True, None)
        return guard

    def test_requires_exact_machine_rejection_then_successful_wash(self):
        for error, washed in [(None, True), (INVISIBLE, True), (DIRTY, False),
                              ('Parser: ' + DIRTY, True)]:
            guard = BrewGuard()
            guard.observe('toggle_on', 'CoffeeMachine', False, error)
            guard.observe('clean', 'Mug', washed, None)
            self.assertIsNone(guard.rejection(TASK, 'put', 'Cabinet', HELD))
        for task in COFFEE_TASKS:
            self.assertIn('rejected', self.pending().rejection(task, 'put', 'Fridge', HELD))

    def test_allows_navigation_staging_other_objects_unknown_state_and_other_tasks(self):
        guard = self.pending()
        for action, target in [('open', 'Cabinet'), ('put', 'CounterTop'),
                               ('put', 'CoffeeMachine'), ('put', 'SinkBasin')]:
            self.assertIsNone(guard.rejection(TASK, action, target, HELD))
        for state in [{}, dict(HELD, inventory_known=False), dict(HELD, held_objects=[]),
                      dict(HELD, held_objects=[dict(object_type='SoapBottle')])]:
            self.assertIsNone(guard.rejection(TASK, 'put', 'Drawer', state))
        self.assertIsNone(guard.rejection('Store a mug', 'put', 'Cabinet', HELD))
        self.assertIsNone(BrewGuard().rejection(TASK, 'put', 'Cabinet', HELD))

    def test_failed_drink_never_advances_successful_brew_or_drink_clears(self):
        for action, target in [('toggle_on', 'CoffeeMachine'), ('drink', 'Mug')]:
            guard = self.pending()
            guard.observe('drink', 'Mug', False, 'Empty')
            self.assertTrue(guard.rejection(TASK, 'put', 'Cabinet', HELD))
            guard.observe(action, target, True, None)
            guard.observe('clean', 'Mug', True, None)
            self.assertIsNone(guard.rejection(TASK, 'put', 'Cabinet', HELD))

    def test_old_visibility_error_is_not_presented_as_a_current_fact(self):
        guard = self.pending()
        guard.observe('put', 'CoffeeMachine', False, INVISIBLE)
        self.assertIn('was out of view', guard.rejection(TASK, 'put', 'Cabinet', HELD))
        guard.observe('find', 'CoffeeMachine', True, None)
        self.assertNotIn('out of view', guard.rejection(TASK, 'put', 'Cabinet', HELD))

    def test_explicit_variants_keep_default(self):
        for variant in ('placement_feedback', 'coffee_brew_guard'):
            plan = {'evaluation': {'arms': ['a', 'b'], 'adapter_paths': {'a':'/a','b':'/b'},
                                   'runtime_variants': {'b': variant}}}
            self.assertEqual(evaluation_runtime_variant(plan, 'a'), 'frozen_v2')
            self.assertEqual(evaluation_runtime_variant(plan, 'b'), variant)


@contextmanager
def isolated_benchmark_modules():
    def loaded():
        return {k: v for k, v in sys.modules.copy().items()
                if k == 'AsgardBench' or k.startswith('AsgardBench.')}
    original = loaded()
    for key in original:
        del sys.modules[key]
    try:
        yield
    finally:
        for key in loaded():
            del sys.modules[key]
        sys.modules.update(original)


@contextmanager
def runner(variant):
    # Keep module identity local even in a suite importing other runner snapshots.
    with tempfile.TemporaryDirectory() as folder, isolated_benchmark_modules(), patch.object(
            sys, 'path', list(sys.path)), redirect_stdout(io.StringIO()):
        root = Path(folder)
        snapshot(SOURCE, root / 'benchmark')
        if variant:
            apply(root / 'benchmark', variant)
        sys.path.insert(0, str(root / 'benchmark'))
        from AsgardBench import player
        yield root, player


class OfficialTests(unittest.TestCase):
    def test_preserved_paths_drift_and_double_patch_refused(self):
        with self.assertRaisesRegex(ValueError, 'preserved'):
            apply(SOURCE, 'placement_feedback')
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / 'benchmark'
            snapshot(SOURCE, dest)
            text = (dest / SCENARIO).read_text()
            (dest / SCENARIO).write_text(text + '\n')
            with self.assertRaisesRegex(ValueError, 'drift'):
                apply(dest, 'placement_feedback')
            (dest / SCENARIO).write_text(text)
            receipt = apply(dest, 'placement_feedback')
            self.assertEqual(receipt['changed_files'], ['AsgardBench/player.py', SCENARIO])
            with self.assertRaisesRegex(ValueError, 'drift'):
                apply(dest, 'placement_feedback')

    def attempt(self, official, aliases, batches):
        from AsgardBench.objects import StepError, StepErrorType
        scene = official.Scenario.__new__(official.Scenario)
        scene.raw_plan = SimpleNamespace(step_count=lambda: 0, task_failed=False,
                                         plan_type=official.PlanType.MODEL)
        scene.plan_errors = []
        scene.get_specifier_objects = lambda spec: [dict(name='CounterTop_1')]
        scene.get_specifier_secondary_objects = lambda spec: None
        scene.get_specifier_alias_objects = lambda spec: aliases
        scene.filter_objects = lambda objs, flags: objs
        scene.try_graduate_candidates = Mock()
        scene.count_action = Mock()
        scene.holding_obj_name = lambda: None
        scene.get_obj_by_name = lambda *args, **kw: dict(name='CounterTop_1')
        action = official.c.Action.PUT
        reason, kind = scene.can_do_manual_action(action, 'CounterTop_1', '', [])
        self.assertEqual(reason, 'No object held.')
        primary = StepError('put', 'CounterTop_1', reason, kind)
        secondary = StepError('put', 'SideTable_1', 'Secondary failed', StepErrorType.UNDOABLE)
        choices = {'primary': (None, [primary]), 'secondary': (None, [secondary]),
                   'empty': (None, []), 'success': ('SideTable_1', [])}
        scene.do_candidates = Mock(side_effect=[choices[k] for k in batches])
        result = scene.do(action, official.Specifier(types=['CounterTop']), '', [])
        return result, scene

    def test_reproduce_frozen_error_loss_and_confirm_fix(self):
        for variant in (None, 'placement_feedback', 'coffee_brew_guard'):
            with runner(variant) as (_, official):
                result, scene = self.attempt(official, [], ['primary', 'empty'])
                self.assertIsNone(result)
                if variant is None:
                    self.assertIsNone(scene.step_error)
                    self.assertEqual(scene.do_candidates.call_count, 2)
                else:
                    self.assertEqual(scene.step_error.error_msg, 'No object held.')
                    self.assertEqual(len(scene.plan_errors), 1)
                    self.assertEqual(scene.do_candidates.call_count, 1)

    def test_filtered_and_real_fallbacks(self):
        with runner('placement_feedback') as (_, official):
            aliases = [dict(name='SideTable_1')]
            for outcome, reason in [('secondary', 'Secondary failed'), ('empty', 'No object held.')]:
                _, scene = self.attempt(official, aliases, ['primary', outcome])
                self.assertEqual(scene.step_error.error_msg, reason)
            result, scene = self.attempt(official, aliases, ['primary', 'success'])
            self.assertEqual(result, 'SideTable_1')
            self.assertIsNone(scene.step_error)
            scene.count_action.assert_called_once()
            _, scene = self.attempt(official, aliases, ['empty', 'empty'])
            self.assertIn('No eligible placement', scene.step_error.error_msg)

    def test_official_loop_records_failures_and_delivers_feedback_on_the_next_decision(self):
        with runner('coffee_brew_guard') as (root, official):
            from AsgardBench.Model import model_tester as tester_module
            from AsgardBench.constants import FeedbackType
            from PIL import Image
            config = official.EvaluationConfig(feedback_type=FeedbackType.DETAILED,
                                               use_memory=False, full_steps=False)
            plan = official.Plan.from_dict(json.loads((PROJECT /
                'results/feedback_investigation_workspace/evidence/01_simple/plan.json').read_text()))
            plan.task_description = TASK
            meta = dict(inventoryObjects=[], objects=[])
            env = SimpleNamespace(controller=SimpleNamespace(last_event=SimpleNamespace(metadata=meta)),
                raw_plan=SimpleNamespace(goal=SimpleNamespace(action_goals={},
                    evaluate_goals=Mock(side_effect=[False]*5 + [True]))),
                save_dir=str(root), cur_image=Image.new('RGB', (16,16)), cur_observations=[],
                cur_bounding_boxes={}, cur_pose=None, step_error=None, plan_errors=[],
                capture_world_state=Mock())
            def record(**kwargs):
                env.step_error = SimpleNamespace(**kwargs)
                env.plan_errors.append(env.step_error)
            def dispatch(action, spec, *args):
                env.step_error = None
                if action == official.c.Action.TOGGLE_ON:
                    record(action_name=action.value, object_name='CoffeeMachine_a321',
                           error_msg=DIRTY, error_type=official.StepErrorType.UNDOABLE)
                if action == official.c.Action.PICKUP:
                    meta['inventoryObjects'] = [dict(objectId='m', objectType='Mug')]
            env.record_step_error = record
            env.do = Mock(side_effect=dispatch)
            with patch.object(official, 'Scenario', return_value=env):
                player = official.Player(plan, official.PlanType.MODEL, config)
            player.complete = Mock()
            player.get_last_object_name = Mock(return_value=None)
            tester = tester_module.ModelTester.__new__(tester_module.ModelTester)
            tester.config, tester.model_id = config, 'offline'
            tester.plan_folder, tester.test_plan_dir = str(root), 'offline'
            tester.replay = False
            tester.check_step_limit = Mock(return_value=False)
            tester.model = Mock()
            tester.model.get_response.side_effect = ['Action: ' + a for a in (
                'PUT CounterTop', 'TOGGLE_ON CoffeeMachine', 'CLEAN Mug',
                'PICKUP Mug', 'PUT Cabinet', 'FIND CoffeeMachine')]
            with patch.object(tester_module, 'Player', return_value=player), patch.object(
                    tester_module.ItemCache, 'get_scene_types',
                    return_value=['Mug', 'CoffeeMachine', 'Cabinet', 'CounterTop']):
                tester.test_plan(player.plan, 0, 1, time.time(), 0)
            calls = tester.model.get_response.call_args_list
            self.assertEqual(len(calls), 6)
            self.assertIn('Last action failure: No object held.', calls[1].args[2])
            self.assertIn('Last action failure: Mug storage rejected.', calls[5].args[2])
            self.assertEqual([s.action_success for s in player.plan.steps],
                             [False, False, True, True, False, True])
            self.assertEqual(len(env.plan_errors), 3)
            self.assertEqual(env.do.call_count, 4)
            self.assertEqual([c.args[0].value for c in env.do.call_args_list],
                             ['toggle_on', 'clean', 'pickup', 'find'])


if __name__ == '__main__':
    unittest.main()
