"""Offline integration checks against the exact archived official runner source."""
import ast
import copy
from enum import Enum
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import textwrap
from types import SimpleNamespace
import unittest

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / 'scripts'))
import coffee_state_patch as patcher

LOCK = json.loads((PROJECT / 'baselines/parser_feedback_v2/lock.json').read_text())
FROZEN = Path(LOCK['artifact_root']) / 'payload/benchmark'
MODULE = '''class CoffeeTaskState:
    def __init__(self):
        self.events = []
    def observe(self, metadata, step):
        self.events.append(['observe', step, metadata.get('stage')])
    def before_action(self, action, target, metadata):
        self.events.append(['before', action.value, target, metadata.get('stage')])
    def after_action(self, action, target, success, metadata, step):
        self.events.append(['after', action.value, target, success, metadata.get('stage'), step])
    def block(self, metadata, step):
        self.events.append(['block', step])
        return 'OBSERVED COFFEE STATE'
    def snapshot(self):
        return {'events': self.events}
'''


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Action(Enum):
    PICKUP = 'pickup'
    FIND = 'find'
    TOGGLE_ON = 'toggle_on'
    OPEN = 'open'
    PUT = 'put'


class FakePlan:
    task_description = 'Coffee task'
    scene = 'FloorPlan7'
    name = 'coffee'
    object_setup = None
    goal = None
    setup_actions = []
    randomization = None

    def __init__(self):
        self.steps = ['discarded original reference steps']

    def to_dict(self):
        return {'steps': [{'action': step.action.value,
                           'action_success': step.action_success}
                          for step in self.steps]}


class FakeImage:
    def save(self, filename):
        pass


class FakeScenario:
    def __init__(self, **kwargs):
        self.save_dir = str(Path(kwargs['data_folder']) / kwargs['name'])
        Path(self.save_dir).mkdir()
        self.controller = SimpleNamespace(last_event=SimpleNamespace(
            metadata={'stage': 'before'}))
        self.cur_image = FakeImage()
        self.cur_observations = []
        self.cur_bounding_boxes = []
        self.cur_pose = {}
        self.step_error = None
        self.reject = False
        self.executed_actions = []
        self.captures = 0

    def do(self, action, specifier, argument, history):
        self.executed_actions.append((action, specifier, argument, history))
        self.controller.last_event.metadata['stage'] = 'after'

    def record_step_error(self, **kwargs):
        self.step_error = SimpleNamespace(**kwargs)

    def capture_world_state(self):
        self.captures += 1


class FakeStep:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)
        self.log = ''


class CoffeeStatePatchTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.snapshot = self.root / 'benchmark'
        self.snapshot.mkdir()
        self.module = self.root / 'coffee_task_state.py'
        self.module.write_text(MODULE)
        self.originals = {}
        for relative in patcher.FROZEN_SHA256:
            source = FROZEN / relative
            data = source.read_bytes()
            self.originals[relative] = data
            target = self.snapshot / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        (self.snapshot / 'unchanged.txt').write_text('preserve this file\n')

    def apply(self):
        return patcher.apply(self.snapshot, self.module)

    def player_class(self):
        module_scope = {}
        exec(MODULE, module_scope)
        tree = ast.parse((self.snapshot / patcher.PLAYER).read_text())
        # Exercise the actual patched official Player methods with an offline
        # scenario stub; do not import the simulator or a model runtime.
        tree.body = [node for node in tree.body
                     if not isinstance(node, (ast.Import, ast.ImportFrom))]
        scope = {'copy': copy, 'json': json, 'Path': Path,
                 'CoffeeTaskState': module_scope['CoffeeTaskState'],
                 'Scenario': FakeScenario, 'Step': FakeStep, 'Plan': FakePlan,
                 'PlanType': object, 'EvaluationConfig': object,
                 'Specifier': lambda **kwargs: kwargs,
                 'StepErrorType': SimpleNamespace(UNDOABLE='Undoable'),
                 'capture_state': lambda scenario: scenario,
                 'pickup_precondition_error': lambda action, target, scenario:
                     'occupied hand' if scenario.reject else None,
                 'c': SimpleNamespace(Action=Action,
                                      Color=SimpleNamespace(LIGHT_BLUE='blue')),
                 'Utils': SimpleNamespace(short_name=lambda target: target.split('_')[0],
                                          print_color=lambda *args: None)}
        exec(compile(tree, 'patched official Player', 'exec'), scope)
        return scope['Player']

    def test_exact_frozen_copy_only_three_changes_and_archive_preserved(self):
        before = patcher._inventory(self.snapshot)
        manifest = self.apply()
        after = patcher._inventory(self.snapshot)
        self.assertEqual(manifest['changed_files'], sorted(
            [patcher.PLAYER, patcher.TESTER, patcher.RUNTIME]))
        self.assertEqual([relative for relative in before if before[relative] != after[relative]],
                         [patcher.PLAYER, patcher.TESTER])
        self.assertEqual((self.snapshot / patcher.RUNTIME).read_bytes(), self.module.read_bytes())
        self.assertEqual(manifest['module_source_sha256'], sha(self.module))
        self.assertIn('self.coffee_task_state.before_action', manifest['patch'])
        self.assertEqual((self.snapshot / 'unchanged.txt').read_text(), 'preserve this file\n')
        for relative, expected in patcher.FROZEN_SHA256.items():
            self.assertEqual(sha(FROZEN / relative), expected)
        json.dumps(manifest)

    def test_source_drift_fails_before_any_mutation(self):
        for relative in patcher.FROZEN_SHA256:
            with self.subTest(relative=relative):
                path = self.snapshot / relative
                original = path.read_bytes()
                path.write_bytes(original + b'\n# changed upstream\n')
                before = patcher._inventory(self.snapshot)
                with self.assertRaisesRegex(ValueError, 'source drift'):
                    self.apply()
                self.assertEqual(patcher._inventory(self.snapshot), before)
                path.write_bytes(original)

    def test_second_application_is_rejected_without_changes(self):
        self.apply()
        before = patcher._inventory(self.snapshot)
        with self.assertRaisesRegex(ValueError, 'already exists'):
            self.apply()
        self.assertEqual(patcher._inventory(self.snapshot), before)

    def test_invalid_module_is_rejected_before_source_mutation(self):
        for source in ('this is not valid Python!', MODULE.replace('def after_action(', 'def different('),
                       MODULE.replace('def __init__(self):', 'def __init__(self, required):')):
            with self.subTest(source=source[:60]):
                self.module.write_text(source)
                before = patcher._inventory(self.snapshot)
                with self.assertRaises((SyntaxError, ValueError)):
                    self.apply()
                self.assertEqual(patcher._inventory(self.snapshot), before)

    def test_archive_and_readonly_copy_are_refused(self):
        with self.assertRaisesRegex(ValueError, 'preserved source'):
            patcher.apply(FROZEN, self.module)
        target = self.snapshot / patcher.PLAYER
        target.chmod(0o444)
        before = patcher._inventory(self.snapshot)
        with self.assertRaisesRegex(ValueError, 'writable source copy'):
            self.apply()
        self.assertEqual(patcher._inventory(self.snapshot), before)

    def test_symlink_and_shared_inode_cannot_mutate_an_external_file(self):
        target = self.snapshot / patcher.PLAYER
        outside = self.root / 'outside.py'
        outside.write_bytes(target.read_bytes())
        original = outside.read_bytes()
        target.unlink()
        target.symlink_to(outside)
        with self.assertRaisesRegex(ValueError, 'symlink'):
            self.apply()
        self.assertEqual(outside.read_bytes(), original)
        target.unlink()
        os.link(outside, target)
        with self.assertRaisesRegex(ValueError, 'hard links'):
            self.apply()
        self.assertEqual(outside.read_bytes(), original)

    def test_temporary_collision_is_detected_before_all_mutations(self):
        path = self.snapshot / patcher.TESTER
        path.with_name(path.name + '.coffee_state.tmp').write_text('unrelated data')
        before = patcher._inventory(self.snapshot)
        with self.assertRaisesRegex(ValueError, 'Temporary patch file'):
            self.apply()
        self.assertEqual(patcher._inventory(self.snapshot), before)

    def test_player_hooks_enclose_unchanged_single_successful_action(self):
        self.apply()
        Player = self.player_class()
        original_plan = FakePlan()
        player = Player(original_plan, object(), SimpleNamespace(hand_transparency=60),
                        save_directory=str(self.root))
        self.assertEqual(original_plan.steps, ['discarded original reference steps'])
        self.assertEqual(player.plan.steps, [])
        self.assertEqual(player.coffee_task_state.snapshot()['events'], [['observe', 0, 'before']])
        image = player.step(Action.PICKUP, 'Mug_123')
        self.assertIs(image, player.scenario.cur_image)
        self.assertEqual(player.scenario.executed_actions, [(Action.PICKUP,
            {'types': ['Mug_123'], 'preferred_name': None}, '', [])])
        self.assertEqual(len(player.plan.steps), 1)
        self.assertTrue(player.get_last_action_success())
        self.assertEqual(player.scenario.captures, 1)
        expected = [['observe', 0, 'before'], ['before', 'pickup', 'Mug_123', 'before'],
                    ['after', 'pickup', 'Mug_123', True, 'after', 1]]
        self.assertEqual(player.coffee_task_state.snapshot()['events'], expected)
        audit = json.loads((Path(player.scenario.save_dir) / 'coffee_task_state/step_0001.json').read_text())
        self.assertEqual(audit['coffee_task_state']['events'], expected)
        self.assertTrue(audit['action_success'])
        self.assertEqual(audit['completed_steps'], 1)

    def test_failed_inventory_guard_is_audited_once_without_extra_action(self):
        self.apply()
        Player = self.player_class()
        player = Player(FakePlan(), object(), SimpleNamespace(hand_transparency=60),
                        save_directory=str(self.root))
        player.scenario.reject = True
        player.step(Action.PICKUP, 'Mug')
        self.assertEqual(player.scenario.executed_actions, [])
        self.assertEqual(player.scenario.captures, 0)
        self.assertEqual(len(player.plan.steps), 1)
        self.assertFalse(player.get_last_action_success())
        self.assertEqual(player.scenario.step_error.error_msg, 'occupied hand')
        self.assertEqual(player.coffee_task_state.snapshot()['events'][-1],
                         ['after', 'pickup', 'Mug', False, 'before', 1])
        self.assertEqual(len([event for event in player.coffee_task_state.snapshot()['events']
                              if event[0] == 'after']), 1)

    def test_same_predecision_state_block_is_reused_in_full_and_partial_prompts(self):
        self.apply()
        tester = (self.snapshot / patcher.TESTER).read_text()
        start = tester.index('            verified_state = capture_state(player.scenario)\n')
        end = tester.index('\n            if not _QUIET_MODE:', start)
        code = textwrap.dedent(tester[start:end])
        module_scope = {}
        exec(MODULE, module_scope)
        tracker = module_scope['CoffeeTaskState']()
        episode = self.root / 'coffee'
        episode.mkdir()
        scope = {'capture_state': lambda scenario: {'held': 'Mug'},
                 'state_block': lambda state, error: 'FROZEN VERIFIED STATE',
                 'player': SimpleNamespace(coffee_task_state=tracker,
                     scenario=SimpleNamespace(controller=SimpleNamespace(
                         last_event=SimpleNamespace(metadata={'stage': 'current'}))),
                     plan=SimpleNamespace(steps=['first', 'second'])),
                 'step_error_msgs': ['specific previous failure'],
                 'render_prompt': lambda params: 'TASK PROMPT',
                 'prompt_params': object(), 'Path': Path,
                 'self': SimpleNamespace(plan_folder=str(self.root)),
                 'test_plan': SimpleNamespace(name='coffee'), 'step_count': 2,
                 'image_filename': 'current.png', 'previous_image_filename': 'previous.png',
                 'json': json}
        exec(code, scope)
        expected_block = 'FROZEN VERIFIED STATE\n\nOBSERVED COFFEE STATE'
        self.assertEqual(scope['verified_state_text'], expected_block)
        self.assertEqual(scope['prompt'], 'TASK PROMPT\n\n' + expected_block)
        partial_anchor = '                partial_prompt += "\\n\\n" + verified_state_text\n'
        self.assertEqual(tester.count(partial_anchor), 1)
        scope['partial_prompt'] = 'PARTIAL TASK PROMPT'
        exec(textwrap.dedent(partial_anchor), scope)
        self.assertEqual(scope['partial_prompt'], 'PARTIAL TASK PROMPT\n\n' + expected_block)
        self.assertEqual(tracker.snapshot()['events'], [['block', 2]])
        evidence = json.loads((episode / 'state_feedback/decision_0003.json').read_text())
        self.assertEqual(evidence['coffee_task_state'], {'events': [['block', 2]]})
        self.assertEqual(evidence['prompt_sha256'],
                         hashlib.sha256(scope['prompt'].encode()).hexdigest())
        self.assertEqual((episode / 'state_feedback/decision_0003.txt').read_text(), scope['prompt'])
        self.assertEqual(tester.count('player.coffee_task_state.block('), 1)


if __name__ == '__main__':
    unittest.main()
