"""Prevent false teacher acceptance from flags or successful process exits."""
import copy
from enum import Enum
from types import SimpleNamespace
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from verify_coffee_teacher import coffee_events, goals_complete, adapt_teacher_queue


class TeacherEvidenceTests(unittest.TestCase):
    def test_consumption_requires_coffee_held_mug_drink_and_success(self):
        mug = dict(name='Mug_1', objectType='Mug', isPickedUp=True,
                   isFilledWithLiquid=True, fillLiquid='coffee')
        after = dict(mug, isFilledWithLiquid=False)
        event = dict(object_name='Mug_1', result=True, admin_task=False,
                     action_context='drink', before={'objects': [mug]}, after={'objects': [after]})
        self.assertEqual(coffee_events({'drink_events': [event]}), [0])
        for field, value in [('fillLiquid', 'water'), ('isPickedUp', False)]:
            changed = copy.deepcopy(event)
            changed['before']['objects'][0][field] = value
            self.assertEqual(coffee_events({'drink_events': [changed]}), [])
        for field, value in [('action_context', 'empty'), ('result', False), ('admin_task', True)]:
            changed = copy.deepcopy(event)
            changed[field] = value
            self.assertEqual(coffee_events({'drink_events': [changed]}), [])

    def test_drink_flag_alone_or_unfinished_cleanup_is_not_full_success(self):
        self.assertFalse(goals_complete({'action_goals': {'Drink Coffee': True}}))
        goal = dict(action_goals={'Drink Coffee': True},
                    state_goals=[{'outcome': 'success'}],
                    put_away_goals=[{'outcome': 'success'}])
        self.assertTrue(goals_complete(goal))
        goal['put_away_goals'][0]['outcome'] = 'failure'
        self.assertFalse(goals_complete(goal))
        goal['put_away_goals'][0]['outcome'] = None
        self.assertFalse(goals_complete(goal))


class QueueRepairTests(unittest.TestCase):
    class Action(str, Enum):
        FIND = 'find'
        PUT = 'put'
        EMPTY = 'empty'

    def adapt(self, pending, visible=True, filled=True, last=None):
        return adapt_teacher_queue(pending, 0, lambda _: visible, lambda _: filled,
            self.Action.FIND, lambda name: name.split('_')[0], last, 'Mug')

    def step(self, action):
        return SimpleNamespace(action=action, object='Mug_1', action_desc='', reasoning=[])

    def test_inserts_a_real_find_only_for_invisible_target(self):
        pending = [self.step(self.Action.PUT)]
        added, omitted = self.adapt(pending, visible=False)
        self.assertEqual([s.action for s in pending], [self.Action.FIND, self.Action.PUT])
        self.assertEqual(len(added), 1)
        self.assertEqual(omitted, [])
        unchanged = [self.step(self.Action.PUT)]
        self.assertEqual(self.adapt(unchanged), ([], []))
        self.assertEqual(len(unchanged), 1)

    def test_failed_visibility_recovery_stops_instead_of_looping(self):
        with self.assertRaisesRegex(RuntimeError, 'did not establish'):
            self.adapt([self.step(self.Action.PUT)], visible=False, last=self.Action.FIND)

    def test_only_omits_empty_when_no_liquid_remains(self):
        pending = [self.step(self.Action.EMPTY), self.step(self.Action.PUT)]
        added, omitted = self.adapt(pending, filled=False)
        self.assertEqual([s.action for s in pending], [self.Action.PUT])
        self.assertEqual(len(omitted), 1)
        self.assertEqual(added, [])
        filled = [self.step(self.Action.EMPTY)]
        self.assertEqual(self.adapt(filled, filled=True), ([], []))
        self.assertEqual(len(filled), 1)


if __name__ == '__main__':
    unittest.main()
