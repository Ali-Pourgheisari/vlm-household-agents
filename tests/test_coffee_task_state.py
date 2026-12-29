"""Physical-observation and action-transition checks; no simulator or model."""

import json
from pathlib import Path
import sys
import unittest
from enum import Enum

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from interventions.coffee_task_state import CoffeeTaskState


def mug(key='mug-a', *, visible=True, held=True, dirty=False, filled=False,
        liquid=None):
    return dict(objectId=key, objectType='Mug', visible=visible, isPickedUp=held,
                isDirty=dirty, isFilledWithLiquid=filled, fillLiquid=liquid)


def metadata(*objects, inventory=None):
    if inventory is None:
        inventory = [dict(objectId=obj['objectId'], objectType=obj['objectType'])
                     for obj in objects if obj.get('isPickedUp')]
    return dict(objects=list(objects), inventoryObjects=inventory)


class HiddenObject(dict):
    """Disallow reading hidden object details, including type and locations."""
    def get(self, key, default=None):
        if key not in {'objectId', 'visible'}:
            raise AssertionError('Hidden object detail read: ' + key)
        return super().get(key, default)


class NoGoalMetadata(dict):
    def get(self, key, default=None):
        if key not in {'objects', 'inventoryObjects'}:
            raise AssertionError('Non-observation metadata read: ' + key)
        return super().get(key, default)


class CoffeeTaskStateTests(unittest.TestCase):
    def test_only_visible_or_held_whitelisted_objects_are_inspected(self):
        hidden = HiddenObject(objectId='secret-mug', visible=False,
                              objectType='Mug', position='SECRET_LOCATION')
        data = NoGoalMetadata(metadata(
            hidden, mug(),
            dict(objectId='distractor', objectType='SaltShaker', visible=True),
            inventory=[dict(objectId='mug-a', objectType='Mug')]),
            raw_plan='SECRET_TEACHER', goal='SECRET_GOAL')
        state = CoffeeTaskState()
        block = state.block(data, 0)
        encoded = json.dumps(state.snapshot())
        self.assertIn('Mug#1 [held, visible, now]: clean, empty', block)
        for forbidden in ('secret-mug', 'SECRET_', 'SaltShaker', 'distractor', 'mug-a'):
            self.assertNotIn(forbidden, block + encoded)
        self.assertEqual(len(state.snapshot()['objects']), 1)

    def test_held_mug_is_observable_even_when_not_visible(self):
        state = CoffeeTaskState()
        block = state.block(metadata(mug(visible=False, dirty=True, filled=True,
                                         liquid='water')), 0)
        self.assertIn('Mug#1 [held, now]: dirty, water', block)
        self.assertEqual(state.snapshot()['held_objects'], ['Mug#1'])

    def test_unknown_inventory_does_not_assert_empty_hands(self):
        state = CoffeeTaskState()
        block = state.block({'objects': [mug(held=False)]}, 0)
        self.assertIn('Holding: unknown', block)
        block = state.block({'objects': [mug(visible=False)]}, 0)
        self.assertIn('remaining inventory unknown', block)
        self.assertFalse(state.snapshot()['inventory_known'])

    def test_missing_inventory_object_properties_remain_unknown(self):
        data = metadata(inventory=[dict(objectId='held-mug', objectType='Mug')])
        state = CoffeeTaskState()
        self.assertIn('cleanliness unknown, unknown', state.block(data, 0))
        state.before_action('drink', 'Mug', data)
        result = state.after_action('drink', 'Mug', True,
                                    metadata(mug('held-mug')), 1)
        self.assertFalse(result['coffee_consumed'])

    def test_stale_mug_is_explicitly_last_seen_not_current(self):
        state = CoffeeTaskState()
        state.observe(metadata(mug(dirty=True, filled=True, liquid='coffee')), 0)
        block = state.block(metadata(mug(visible=False, held=False,
                                         dirty=False, filled=False)), 1)
        self.assertIn('last seen step 0; current state unknown', block)
        self.assertIn('dirty, coffee (then)', block)
        self.assertIn('Holding: nothing', block)
        obj = state.snapshot()['objects'][0]
        self.assertFalse(obj['current'])
        self.assertEqual(obj['liquid'], 'coffee')
        self.assertEqual(state.snapshot()['held_objects'], [])

    def test_reobservation_missing_fields_does_not_reuse_old_current_values(self):
        state = CoffeeTaskState()
        state.observe(metadata(mug(dirty=True, filled=True, liquid='coffee')), 0)
        fresh = dict(objectId='mug-a', objectType='Mug', visible=True,
                     isPickedUp=True)
        block = state.block(metadata(fresh), 1)
        self.assertIn('cleanliness unknown, unknown', block)
        self.assertNotIn('dirty, coffee', block)

    def test_observed_appliance_toggle_status_and_empty_override_stale_liquid(self):
        state = CoffeeTaskState()
        data = metadata(mug(liquid='coffee'),
                        dict(objectId='machine', objectType='CoffeeMachine',
                             visible=True, isToggled=False),
                        dict(objectId='faucet', objectType='Faucet', visible=True,
                             isToggled=True),
                        dict(objectId='cabinet', objectType='Cabinet', visible=True,
                             isOpen=False))
        block = state.block(data, 0)
        self.assertIn('CoffeeMachine#1 [visible, now]: off', block)
        self.assertIn('Faucet#1 [visible, now]: on', block)
        self.assertIn('Cabinet#1 [visible, now]: closed', block)
        self.assertEqual(state.snapshot()['objects'][-1]['liquid'], 'empty')

    def _confirmed_drink(self, state, *, step=1, key='mug-a'):
        before = metadata(mug(key, filled=True, liquid='coffee'))
        state.before_action('drink', 'Mug', before)
        return state.after_action('drink', 'Mug', True,
                                  metadata(mug(key, dirty=True)), step)

    def test_only_successful_held_coffee_to_empty_transition_confirms_drinking(self):
        state = CoffeeTaskState()
        result = self._confirmed_drink(state)
        self.assertTrue(result['coffee_consumed'])
        self.assertEqual(result['coffee_consumed_step'], 1)
        self.assertFalse(result['post_drink_clean_verified'])
        self.assertEqual(result['phase_events'], [dict(event='coffee_consumed',
                                                       object='Mug#1', step=1)])
        self.assertTrue(result['last_action']['phase_changed'])

    def test_failed_empty_drink_and_failed_coffee_drink_do_not_advance(self):
        for before in (metadata(mug()),
                       metadata(mug(filled=True, liquid='coffee'))):
            with self.subTest(before=before):
                state = CoffeeTaskState()
                state.before_action('DRINK', 'Mug', before)
                result = state.after_action('DRINK', 'Mug', False,
                                             metadata(mug(dirty=True)), 1)
                self.assertFalse(result['coffee_consumed'])
                self.assertFalse(result['last_action']['phase_changed'])
                self.assertEqual(result['phase_events'], [])

    def test_success_flag_alone_or_coffee_seen_alone_never_confirms_drinking(self):
        cases = [
            (metadata(mug()), metadata(mug(dirty=True)), 'Mug'),
            (metadata(mug(filled=True, liquid='water')), metadata(mug()), 'Mug'),
            (metadata(mug(held=False, filled=True, liquid='coffee')),
             metadata(mug(dirty=True)), 'Mug'),
            (metadata(mug(filled=True, liquid='coffee')),
             metadata(mug(filled=True, liquid='coffee')), 'Mug'),
            (metadata(mug(filled=True, liquid='coffee')), metadata(), 'Mug'),
            (metadata(mug(filled=True, liquid='coffee')),
             metadata(mug('different-mug')), 'Mug'),
            (metadata(mug(filled=True, liquid='coffee')), metadata(mug()), 'Cup'),
        ]
        for before, after, target in cases:
            with self.subTest(before=before, after=after, target=target):
                state = CoffeeTaskState()
                state.observe(before, 0)
                self.assertFalse(state.snapshot()['coffee_consumed'])
                state.before_action('drink', target, before)
                result = state.after_action('drink', target, True, after, 1)
                self.assertFalse(result['coffee_consumed'])

    def test_washing_before_drinking_is_not_post_drink_washing(self):
        state = CoffeeTaskState()
        state.before_action('clean', 'Mug', metadata(mug(dirty=True)))
        result = state.after_action('clean', 'Mug', True, metadata(mug()), 1)
        self.assertFalse(result['post_drink_clean_verified'])
        self.assertFalse(result['coffee_consumed'])
        self._confirmed_drink(state, step=2)
        self.assertFalse(state.snapshot()['post_drink_clean_verified'])
        self.assertIn('Washing before coffee consumption is preparation',
                      state.block(metadata(mug(dirty=True)), 2))

    def test_post_drink_clean_requires_success_same_mug_and_clean_result(self):
        state = CoffeeTaskState()
        self._confirmed_drink(state)
        state.before_action('clean', 'Mug', metadata(mug(dirty=True)))
        result = state.after_action('clean', 'Mug', True, metadata(mug()), 2)
        self.assertTrue(result['post_drink_clean_verified'])
        self.assertEqual(result['post_drink_clean_verified_step'], 2)
        self.assertEqual(result['phase_events'][-1],
                         dict(event='post_drink_clean_verified', object='Mug#1', step=2))

    def test_auto_cleaned_mug_can_verify_successful_post_drink_clean(self):
        state = CoffeeTaskState()
        self._confirmed_drink(state)
        state.observe(metadata(mug()), 2)  # Water may clean before explicit CLEAN.
        self.assertFalse(state.snapshot()['post_drink_clean_verified'])
        state.before_action('clean', 'Mug', metadata(mug()))
        result = state.after_action('clean', 'Mug', True, metadata(mug()), 3)
        self.assertTrue(result['post_drink_clean_verified'])
        self.assertIn('Post-drink clean verified: yes (step 3)',
                      state.block(metadata(mug()), 3))

    def test_type_only_clean_cannot_guess_between_multiple_observed_mugs(self):
        state = CoffeeTaskState()
        self._confirmed_drink(state)
        before = metadata(mug(dirty=False), mug('other-mug', held=False, dirty=True))
        after = metadata(mug(dirty=False), mug('other-mug', held=False, dirty=False))
        state.before_action('clean', 'Mug', before)
        result = state.after_action('clean', 'Mug', True, after, 2)
        self.assertFalse(result['post_drink_clean_verified'])
        # An explicit observed identity can disambiguate without reading any
        # hidden locations or querying the simulator's goal state.
        state.before_action('clean', 'mug-a', before)
        result = state.after_action('clean', 'mug-a', True, after, 3)
        self.assertTrue(result['post_drink_clean_verified'])

    def test_post_drink_clean_rejects_failure_other_mug_missing_or_dirty_result(self):
        cases = [
            (metadata(mug(dirty=True)), metadata(mug()), False),
            (metadata(mug('other-mug', dirty=True)), metadata(mug('other-mug')), True),
            (metadata(mug(dirty=True)), metadata(mug(dirty=True)), True),
            (metadata(mug(dirty=True)), metadata(), True),
        ]
        for before, after, success in cases:
            with self.subTest(before=before, after=after, success=success):
                state = CoffeeTaskState()
                self._confirmed_drink(state)
                state.before_action('clean', 'Mug', before)
                result = state.after_action('clean', 'Mug', success, after, 2)
                self.assertFalse(result['post_drink_clean_verified'])

    def test_observation_or_storage_alone_cannot_confirm_post_drink_washing(self):
        state = CoffeeTaskState()
        self._confirmed_drink(state)
        state.observe(metadata(mug()), 2)
        self.assertFalse(state.snapshot()['post_drink_clean_verified'])
        state.before_action('put', 'Cabinet', metadata(mug()))
        result = state.after_action('put', 'Cabinet', True,
                                    metadata(mug(held=False, visible=False)), 3)
        self.assertFalse(result['post_drink_clean_verified'])
        self.assertNotIn('complete', result)
        self.assertIn('do not certify task completion', state.block(metadata(), 3))

    def test_missing_mismatched_or_duplicate_before_action_cannot_prove_event(self):
        before = metadata(mug(filled=True, liquid='coffee'))
        after = metadata(mug())
        state = CoffeeTaskState()
        self.assertFalse(state.after_action('drink', 'Mug', True, after, 1)['coffee_consumed'])
        state.before_action('drink', 'Mug', before)
        self.assertFalse(state.after_action('clean', 'Mug', True, after, 2)['coffee_consumed'])
        self.assertFalse(state.after_action('drink', 'Mug', True, after, 3)['coffee_consumed'])
        state = CoffeeTaskState()
        state.before_action('drink', 'Mug', before)
        self.assertFalse(state.after_action('drink', 'Mug', True, after, 0)['coffee_consumed'])

    def test_snapshot_is_detached_json_safe_and_new_episode_has_no_phase_cache(self):
        state = CoffeeTaskState()
        self._confirmed_drink(state)
        result = state.snapshot()
        json.dumps(result, allow_nan=False)
        result['objects'][0]['liquid'] = 'tampered'
        result['phase_events'].clear()
        self.assertEqual(len(state.snapshot()['phase_events']), 1)
        self.assertNotEqual(state.snapshot()['objects'][0]['liquid'], 'tampered')
        fresh = CoffeeTaskState()
        self.assertFalse(fresh.snapshot()['coffee_consumed'])
        self.assertEqual(fresh.snapshot()['objects'], [])
        with self.assertRaises(ValueError):
            state.observe(metadata(), 0)

    def test_enum_actions_and_second_drink_require_new_post_drink_wash(self):
        class Action(Enum):
            DRINK = 'drink'
        state = CoffeeTaskState()
        state.before_action(Action.DRINK, 'Mug', metadata(mug(filled=True, liquid='coffee')))
        self.assertTrue(state.after_action(Action.DRINK, 'Mug', True,
                                           metadata(mug(dirty=True)), 1)['coffee_consumed'])
        state.before_action('clean', 'Mug', metadata(mug(dirty=True)))
        state.after_action('clean', 'Mug', True, metadata(mug()), 2)
        self.assertTrue(state.snapshot()['post_drink_clean_verified'])
        self._confirmed_drink(state, step=3)
        self.assertFalse(state.snapshot()['post_drink_clean_verified'])
        self.assertEqual(state.snapshot()['coffee_consumed_step'], 3)


if __name__ == '__main__':
    unittest.main()
