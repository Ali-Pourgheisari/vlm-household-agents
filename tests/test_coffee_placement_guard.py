"""Placement filtering must preserve legal alternatives and explicit actions."""
import copy
from enum import Enum
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from coffee_placement_guard import install


class PlacementGuardTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        constants = ModuleType('AsgardBench.constants')
        constants.Action = SimpleNamespace(PUT='put', FIND='find')
        objects = ModuleType('AsgardBench.objects')
        objects.StepErrorType = SimpleNamespace(UNDOABLE='undoable')
        self.modules = patch.dict(sys.modules, {'AsgardBench': ModuleType('AsgardBench'),
            'AsgardBench.constants': constants, 'AsgardBench.objects': objects})
        self.modules.start()
        self.addCleanup(self.modules.stop)
        class Scenario:
            def __init__(self):
                self.objects = {
                    'Sink': dict(name='Sink', receptacle=False),
                    'SinkBasin': dict(name='SinkBasin', receptacle=True),
                    'Table': dict(name='Table', receptacle=True),
                    'HeldBowl': dict(name='HeldBowl', receptacle=True, isPickedUp=True),
                    'Unknown': dict(name='Unknown')}
                self.calls = []
                self.holding = 'WineBottle'
            def get_obj_by_name(self, name, must_exist=False):
                return self.objects.get(name)
            def holding_obj_name(self):
                return self.holding
            def is_compatible(self, source, target):
                return target != 'SinkBasin'  # retain original type restrictions
            def do_candidates(self, candidates, preferred, action, reasoning, flags, do_all):
                self.calls.append((copy.deepcopy(candidates), action, flags, preferred, do_all))
                return (candidates[0]['name'] if candidates else None), []
            def can_do_manual_action(self, action, target, reasoning, flags):
                return ('official result', 'official error')
        self.cls = Scenario
        self.evidence = install(Scenario, self.folder.name)
        self.scenario = Scenario()

    def choose(self, names, action='put'):
        return self.scenario.do_candidates([self.scenario.objects[n] for n in names],
                                          None, action, 'reason', ['flag'], False)

    def test_bad_sink_is_removed_before_any_execution_and_order_is_preserved(self):
        self.assertEqual(self.choose(['Sink', 'Table', 'SinkBasin'])[0], 'Table')
        self.assertEqual([o['name'] for o in self.scenario.calls[0][0]], ['Table', 'SinkBasin'])
        self.assertEqual(self.evidence['candidate_batches'][0]['rejected'][0]['name'], 'Sink')

    def test_empty_primary_returns_to_official_fallback_without_inventing_a_target(self):
        self.assertIsNone(self.choose(['Sink'])[0])
        self.assertEqual(self.choose(['Table'])[0], 'Table')
        self.assertEqual(self.choose([]), (None, []))

    def test_live_metadata_overrides_cached_candidates_and_rejects_missing_held_unknown(self):
        cached = [dict(name='Sink', receptacle=True), dict(name='Gone', receptacle=True),
                  self.scenario.objects['HeldBowl'], self.scenario.objects['Unknown']]
        self.assertEqual(self.scenario.do_candidates(cached, None, 'put', '', [], False), (None, []))
        self.assertEqual(len(self.evidence['candidate_batches'][0]['rejected']), 4)

    def test_compatibility_requires_real_affordance_and_original_type_rules(self):
        self.assertFalse(self.scenario.is_compatible('WineBottle', 'Sink'))
        self.assertFalse(self.scenario.is_compatible('WineBottle', 'SinkBasin'))
        self.assertTrue(self.scenario.is_compatible('WineBottle', 'Table'))

    def test_explicit_bad_target_returns_reason_without_redirecting_or_executing(self):
        message, kind = self.scenario.can_do_manual_action('put', 'Sink', '', [])
        self.assertIn('not a receptacle', message)
        self.assertEqual(kind, 'undoable')
        self.assertEqual(self.scenario.calls, [])
        self.assertEqual(self.scenario.can_do_manual_action('put', 'Table', '', []),
                         ('official result', 'official error'))
        self.scenario.holding = None
        self.assertEqual(self.scenario.can_do_manual_action('put', 'Sink', '', []),
                         ('official result', 'official error'))

    def test_other_actions_and_flags_and_preference_are_unchanged(self):
        self.assertEqual(self.scenario.do_candidates([self.scenario.objects['Sink']],
            'Sink', 'find', 'reason', ['original'], True)[0], 'Sink')
        self.assertEqual(self.scenario.calls[0][1:], ('find', ['original'], 'Sink', True))
        self.assertEqual(self.evidence['candidate_batches'], [])
        with self.assertRaisesRegex(ValueError, 'already installed'):
            install(self.cls, self.folder.name)


if __name__ == '__main__':
    unittest.main()
