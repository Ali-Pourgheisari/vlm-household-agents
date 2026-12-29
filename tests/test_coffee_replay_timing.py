"""Passive tape pacing is explicit, bounded and cannot waive physical evidence."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from coffee_replay_timing import (PASSIVE_RESPONSE_DELAY_POLICY,
                                  validate_response_timing_policy,
                                  apply_response_timing_policy,
                                  verify_response_timing_evidence)
import test_coffee_functional_tape_protocol as functional


class PassiveTimingHelperTests(unittest.TestCase):
    def test_policy_requires_the_single_finite_predeclared_delay(self):
        policy = copy.deepcopy(PASSIVE_RESPONSE_DELAY_POLICY)
        self.assertEqual(validate_response_timing_policy(policy), policy)
        self.assertIsNone(validate_response_timing_policy(None))
        for key, value in [('delay_seconds', 0.0), ('delay_seconds', 30),
                           ('delay_seconds', float('nan')), ('delay_seconds', float('inf')),
                           ('decision', True), ('decision', 2), ('phase', 'live'),
                           ('direct_state_mutation', 0), ('adds_simulator_actions', True),
                           ('schema', 'different')]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                validate_response_timing_policy({**policy, key: value})
        for changed in [{**policy, 'extra': 1}, {key: value for key, value in policy.items()
                                                if key != 'schema'}]:
            with self.assertRaises(ValueError):
                validate_response_timing_policy(changed)

    def test_only_first_tape_response_waits_and_elapsed_is_measured(self):
        calls = []
        times = iter([100.0, 130.125])
        result = apply_response_timing_policy(PASSIVE_RESPONSE_DELAY_POLICY, 'tape', 1,
                     sleep_fn=calls.append, monotonic_fn=lambda: next(times))
        self.assertEqual(calls, [30.0])
        self.assertEqual(result, {'requested_seconds': 30.0, 'elapsed_seconds': 30.125})
        for policy, phase, index in [(None, 'tape', 1),
                                    (PASSIVE_RESPONSE_DELAY_POLICY, 'live', 1),
                                    (PASSIVE_RESPONSE_DELAY_POLICY, 'tape', 2)]:
            self.assertIsNone(apply_response_timing_policy(policy, phase, index,
                              sleep_fn=calls.append,
                              monotonic_fn=lambda: self.fail('unexpected clock read')))
        self.assertEqual(calls, [30.0])

    def test_short_nonfinite_or_backward_wait_fails_closed(self):
        for end in [29.99, -1.0, float('nan'), float('inf')]:
            times = iter([0.0, end])
            with self.subTest(end=end), self.assertRaisesRegex(ValueError, 'wait evidence'):
                apply_response_timing_policy(PASSIVE_RESPONSE_DELAY_POLICY, 'tape', 1,
                    sleep_fn=lambda _: None, monotonic_fn=lambda: next(times))

    def test_default_rejects_undeclared_wait_or_policy(self):
        self.assertFalse(verify_response_timing_evidence(None, {'decisions': []}, {'decisions': []}))
        for tape in [{'response_timing_policy': PASSIVE_RESPONSE_DELAY_POLICY, 'decisions': []},
                     {'decisions': [{'passive_replay_wait': {'requested_seconds': 30.0,
                                                           'elapsed_seconds': 30.0}}]}]:
            with self.assertRaisesRegex(ValueError, 'Undeclared'):
                verify_response_timing_evidence(None, {'decisions': []}, tape)


class PassiveTimingExportTests(unittest.TestCase):
    def setUp(self):
        self.protocol = functional.CoffeeFunctionalTapeProtocolTests(methodName='runTest')
        self.protocol.setUp()
        self.addCleanup(self.protocol.doCleanups)
        self.fixture = self.protocol.fixture
        reference = self.fixture.load('reference.json')
        reference['response_timing_policy'] = copy.deepcopy(PASSIVE_RESPONSE_DELAY_POLICY)
        self.fixture.write('reference.json', reference)
        tape = self.fixture.load('tape/audit.json')
        tape['response_timing_policy'] = copy.deepcopy(PASSIVE_RESPONSE_DELAY_POLICY)
        tape['decisions'][0]['passive_replay_wait'] = {
            'requested_seconds': 30.0, 'elapsed_seconds': 30.1}
        self.fixture.write('tape/audit.json', tape)

    def test_declared_once_wait_passes_without_touching_original_live_recording(self):
        fixture = self.fixture
        before = (fixture.bundle / 'live/audit.json').read_bytes()
        result = fixture.verify()
        self.assertEqual(result['response_timing_policy'], PASSIVE_RESPONSE_DELAY_POLICY)
        self.assertTrue(result['passive_replay_wait_verified'])
        self.assertTrue(result['independent_functional_replay_verified'])
        self.assertEqual((fixture.bundle / 'live/audit.json').read_bytes(), before)

    def test_export_rejects_policy_missing_changed_or_on_legacy_protocol(self):
        fixture = self.fixture
        for relative, callback in [
            ('reference.json', lambda x: x.pop('response_timing_policy')),
            ('reference.json', lambda x: x.update(verification_protocol='exact_tape_v1')),
            ('tape/audit.json', lambda x: x.pop('response_timing_policy')),
            ('tape/audit.json', lambda x: x['response_timing_policy'].update(delay_seconds=31.0)),
            ('live/audit.json', lambda x: x.update(response_timing_policy=PASSIVE_RESPONSE_DELAY_POLICY)),
        ]:
            with self.subTest(relative=relative):
                original = fixture.load(relative)
                changed = copy.deepcopy(original)
                callback(changed)
                fixture.write(relative, changed)
                with self.assertRaisesRegex(ValueError, 'timing|experiment'):
                    fixture.verify()
                fixture.write(relative, original)

    def test_export_rejects_missing_short_nonfinite_extra_or_live_waits(self):
        fixture = self.fixture
        for mode, callback in [
            ('tape', lambda x: x['decisions'][0].pop('passive_replay_wait')),
            ('tape', lambda x: x['decisions'][0]['passive_replay_wait'].update(elapsed_seconds=29.0)),
            ('tape', lambda x: x['decisions'][0]['passive_replay_wait'].update(elapsed_seconds=float('nan'))),
            ('tape', lambda x: x['decisions'][0]['passive_replay_wait'].update(requested_seconds=31.0)),
            ('tape', lambda x: x['decisions'][1].update(passive_replay_wait={
                'requested_seconds': 30.0, 'elapsed_seconds': 30.0})),
            ('live', lambda x: x['decisions'][0].update(passive_replay_wait={
                'requested_seconds': 30.0, 'elapsed_seconds': 30.0})),
        ]:
            with self.subTest(mode=mode):
                relative = f'{mode}/audit.json'
                original = fixture.load(relative)
                changed = copy.deepcopy(original)
                callback(changed)
                fixture.write(relative, changed)
                with self.assertRaisesRegex(ValueError, 'wait'):
                    fixture.verify()
                fixture.write(relative, original)

    def test_temperature_difference_is_still_rejected_with_valid_wait(self):
        fixture = self.fixture
        for mode in ('live', 'tape'):
            audit = fixture.load(f'{mode}/audit.json')
            for snapshot in functional.snapshots(audit):
                snapshot['metadata']['objects'][0]['temperature'] = 'RoomTemp'
            if mode == 'tape':
                audit['steps'][0]['after_physical']['metadata']['objects'][0]['temperature'] = 'Hot'
            fixture.write(f'{mode}/audit.json', audit)
        with self.assertRaisesRegex(ValueError, 'temperature'):
            fixture.verify()


if __name__ == '__main__':
    unittest.main()
