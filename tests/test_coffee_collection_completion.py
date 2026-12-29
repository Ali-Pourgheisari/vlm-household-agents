"""The completion pipeline preserves evidence and gates expensive work strictly."""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import complete_coffee_takeover_collection as completion
from coffee_training_common import read, write, sha


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_api_attestation_uses_correct_log_and_rejects_mutated_tuple(self):
        old = self.root / 'old'
        episode = {'id': 'takeover_01'}
        event = dict(arm='hf_nf4_coffee_adapter', prompt_sha256='prompt',
                     images_previous_then_current_sha256=['image'], response='Action: FIND Mug')
        raw = json.dumps(event)
        decision = dict(origin='student', student_api_event_index=1,
                        student_api_event_sha256=hashlib.sha256(raw.encode()).hexdigest(),
                        prompt_sha256='prompt', image_sha256=['image'], response=event['response'])
        bundle = old / 'episodes/takeover_01'
        write(bundle / 'live/audit.json', dict(decisions=[decision]))
        correct = old / 'reused_first/evaluation/inference_events.jsonl'
        correct.parent.mkdir(parents=True)
        correct.write_text(raw + '\n')
        wrong = old / 'evaluation/inference_events.jsonl'
        wrong.parent.mkdir()
        wrong.write_text(raw.replace('FIND Mug', 'FIND Cabinet') + '\n')
        plan = dict(reused_first_recording={'episode_id': episode['id']})
        self.assertEqual(completion.event_log_for_episode(old, plan, episode), correct)
        with self.assertRaisesRegex(ValueError, 'original API event'):
            completion.attest_student_events(bundle, wrong)
        decision['student_api_event_index'] = 0
        write(bundle / 'live/audit.json', dict(decisions=[decision]))
        with self.assertRaisesRegex(ValueError, 'index is invalid'):
            completion.attest_student_events(bundle, correct)

    def test_preservation_is_byte_exact_and_never_overwrites_or_follows_links(self):
        original, target = self.root / 'original', self.root / 'copy'
        original.write_bytes(b'actual immutable evidence\x00\n')
        preserved = {}
        completion.copy_preserved(original, target, preserved)
        self.assertEqual(target.read_bytes(), original.read_bytes())
        self.assertEqual(preserved, {str(original): sha(original), str(target): sha(original)})
        with self.assertRaises(ValueError):
            completion.copy_preserved(original, target, preserved)
        link = self.root / 'linked'
        link.symlink_to(original)
        with self.assertRaises(ValueError):
            completion.copy_preserved(link, self.root / 'not_created', preserved)
        self.assertFalse((self.root / 'not_created').exists())

    def test_original_gate_rejects_changed_plan_adapter_outcomes_or_manifest(self):
        old = self.root / 'old'
        episodes = [{'id': f'takeover_{index:02d}'} for index in range(1, 10)]
        plan = dict(episodes=episodes[:7], verification_protocol=completion.PROTOCOL,
                    student_adapter_sha256='saved', runtime_interface='frozen_v2', forced_student_errors=False)
        expected = {**{key: 'accepted' for key in completion.ACCEPTED},
                    **{key: 'no_takeover' for key in completion.HISTORICAL},
                    **{key: 'rejected' for key in completion.CLEANUP}}
        status = dict(state='completed', results=[dict(id=key, state=value) for key, value in expected.items()])
        manifest = {key: {'a': 'hash'} for key in ('source_sha256', 'preserved_input_sha256',
                    'frozen_source_sha256', 'runtime_benchmark_sha256')}
        for name, value in [('collection_plan.json', plan), ('status.json', status), ('manifest.json', manifest)]:
            write(old / name, value)
        with mock.patch.object(completion.collector, 'integrity_checks', return_value={'verified': True}):
            self.assertEqual(len(completion.validate_original(old, episodes, 'saved')[2]), 7)
            with self.assertRaisesRegex(ValueError, 'fixed episodes'):
                completion.validate_original(old, episodes, 'different')
            changed = copy.deepcopy(status)
            changed['results'][0]['state'] = 'rejected'
            write(old / 'status.json', changed)
            with self.assertRaisesRegex(ValueError, 'seven outcomes'):
                completion.validate_original(old, episodes, 'saved')
            write(old / 'status.json', status)
            manifest['source_sha256'] = {}
            write(old / 'manifest.json', manifest)
            with self.assertRaisesRegex(ValueError, 'incomplete'):
                completion.validate_original(old, episodes, 'saved')

    def test_real_verified_export_and_images_are_preserved_unchanged(self):
        import test_coffee_functional_tape_protocol as functional
        from coffee_takeover_export import export_bundle
        composed = functional.CoffeeFunctionalTapeProtocolTests(methodName='runTest')
        composed.setUp()
        self.addCleanup(composed.doCleanups)
        fixture = composed.fixture
        old = self.root / 'old'
        root = self.root / 'new'
        original_bundle = old / 'episodes' / fixture.episode['id']
        shutil.copytree(fixture.bundle, original_bundle)
        exported_result = export_bundle(original_bundle, old / 'dataset', fixture.episode, fixture.native)
        write(old / 'status.json', dict(results=[dict(exported_result, id=fixture.episode['id'], state='accepted')]))
        bundle = root / 'episodes' / fixture.episode['id']
        shutil.copytree(original_bundle, bundle)
        before = completion.collector.file_inventory(old)
        preserved = {}
        completion.preserve_accepted_dataset(old, root, fixture.episode, preserved)
        self.assertEqual(completion.collector.file_inventory(old), before)
        for relative in completion.collector.file_inventory(old / 'dataset'):
            self.assertEqual((old / 'dataset' / relative).read_bytes(), (root / 'dataset' / relative).read_bytes())
        self.assertTrue(all(sha(path) == expected for path, expected in preserved.items()))
        # A changed original exported target is rejected even though its raw trace is valid.
        episode_path = old / 'dataset/episodes' / (fixture.episode['id'] + '.json')
        exported = read(episode_path)
        exported['samples'][0]['conversations'][1]['value'] = 'Action: FIND Cabinet'
        write(episode_path, exported)
        alternate = self.root / 'alternate'
        shutil.copytree(original_bundle, alternate / 'episodes' / fixture.episode['id'])
        with self.assertRaisesRegex(ValueError, 'actual teacher input/response'):
            completion.preserve_accepted_dataset(old, alternate, fixture.episode, {})
        original_export = read(root / 'dataset/episodes' / (fixture.episode['id'] + '.json'))
        for field in ('length', 'verification_sha256', 'image_sha256', 'prompt_sha256', 'source_bundle'):
            with self.subTest(field=field):
                changed = copy.deepcopy(original_export)
                if field == 'length':
                    changed['provenance'].pop()
                else:
                    changed['provenance'][0][field] = ['changed'] if field == 'image_sha256' else 'changed'
                write(episode_path, changed)
                alternate = self.root / ('alternate_' + field)
                shutil.copytree(original_bundle, alternate / 'episodes' / fixture.episode['id'])
                with self.assertRaisesRegex(ValueError, 'identity or target count|provenance differs'):
                    completion.preserve_accepted_dataset(old, alternate, fixture.episode, {})
        write(episode_path, original_export)
        verification = old / 'dataset/verification' / (fixture.episode['id'] + '.json')
        verification.write_text(verification.read_text() + ' ')
        alternate = self.root / 'alternate_verification'
        shutil.copytree(original_bundle, alternate / 'episodes' / fixture.episode['id'])
        with self.assertRaisesRegex(ValueError, 'preserved supervisor outcome'):
            completion.preserve_accepted_dataset(old, alternate, fixture.episode, {})


class CompletionGateTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.episodes = [dict(id=f'takeover_{index:02d}', source_episode_id=f'coffee_{index:02d}',
            phase='preparation' if index < 3 else 'cleanup' if index in (5, 6) else 'brewing',
            scene='FloorPlan7', condition='empty', split='train') for index in range(1, 10)]
        preserved = {}
        for episode in self.episodes[:7]:
            identity = episode['id']
            state = 'accepted' if identity in completion.ACCEPTED else 'no_takeover' if identity in completion.HISTORICAL else 'rejected'
            preserved[identity] = dict(id=identity, phase=episode['phase'], state=state,
                                      examples=33 if state == 'accepted' else 0)
        self.plan = dict(episodes=self.episodes, preserved_results=preserved,
            reused_recordings={episode['id']: dict(source_trace_sha256='unchanged-trace', source_bundle='old/live')
                              for episode in self.episodes[:7]}, report_file=str(self.root / 'external_report.md'))
        write(self.root / 'collection_plan.json', self.plan)
        write(self.root / 'manifest.json', {})
        for episode in self.episodes:
            write(self.root / 'episodes' / episode['id'] / 'reference.json', {'native_reference_steps': 5})
        for identity in completion.ACCEPTED:
            write(self.root / 'dataset/episodes' / (identity + '.json'),
                dict(samples=[{'original': index} for index in range(33)],
                     provenance=[{'original': index} for index in range(33)]))
        self.calls = []

    def run_pipeline(self, failed_cleanup=None, no_takeover=None):
        def worker(root, episode, phase, port, status, env):
            self.calls.append((episode['id'], phase))
            return 1 if episode['id'] == failed_cleanup else 0
        def gate(bundle):
            identity = bundle.name
            if identity in completion.HISTORICAL or identity == no_takeover:
                return 'no_takeover', 'No qualifying natural failure'
            return 'ready_for_tape', 'Live passes'
        def export(bundle, output, episode, native):
            write(output / 'episodes' / (episode['id'] + '.json'),
                  dict(samples=[{'new': episode['id']}], provenance=[{'new': episode['id']}]))
            return dict(examples=1, accepted=True)
        server = mock.Mock()
        server.poll.return_value = None
        with mock.patch.object(completion, 'PROJECT', self.root), \
             mock.patch.object(completion.collector, 'integrity_checks', return_value={'verified': True}), \
             mock.patch.object(completion.collector, 'live_gate', side_effect=gate), \
             mock.patch.object(completion.collector, 'stop_process_group'), \
             mock.patch('coffee_takeover_export.verify_bundle', return_value={'source_trace_sha256': 'unchanged-trace'}), \
             mock.patch('coffee_takeover_export.export_bundle', side_effect=export), \
             mock.patch.object(completion, 'run_worker', side_effect=worker), \
             mock.patch.object(completion, 'start_server', return_value=server) as startup:
            self.assertEqual(completion.run(self.root), 0)
            return read(self.root / 'status.json'), startup.call_count

    def test_first_cleanup_failure_prevents_second_cleanup_server_and_new_student_work(self):
        status, server_calls = self.run_pipeline(failed_cleanup='takeover_05')
        self.assertEqual(self.calls, [('takeover_05', 'tape')])
        self.assertEqual(server_calls, 0)
        self.assertEqual(status['phase'], 'cleanup_proof_gate_failed')
        self.assertEqual(status['gated_cases_not_attempted'], ['takeover_06', 'takeover_08', 'takeover_09'])
        self.assertEqual(status['dataset']['examples'], 99)
        self.assertFalse(status['coverage']['ready_for_training_data'])
        self.assertEqual(sum(row['state'] == 'no_takeover' for row in status['results']), 2)

    def test_second_cleanup_failure_still_prevents_model_startup(self):
        status, server_calls = self.run_pipeline(failed_cleanup='takeover_06')
        self.assertEqual(self.calls, [('takeover_05', 'tape'), ('takeover_06', 'tape')])
        self.assertEqual(server_calls, 0)
        self.assertEqual(status['dataset']['examples'], 100)
        self.assertEqual(status['gated_cases_not_attempted'], ['takeover_08', 'takeover_09'])

    def test_successful_cleanup_gate_dispatches_only_two_fixed_new_live_and_tape_cases(self):
        status, server_calls = self.run_pipeline()
        self.assertEqual(self.calls, [('takeover_05', 'tape'), ('takeover_06', 'tape'),
            ('takeover_08', 'live'), ('takeover_08', 'tape'), ('takeover_09', 'live'), ('takeover_09', 'tape')])
        self.assertEqual(server_calls, 1)
        self.assertEqual(status['dataset']['examples'], 103)
        self.assertTrue(status['coverage']['ready_for_training_data'])
        self.assertFalse(status['training_started'])
        self.assertEqual(status['new_optimizer_updates'], 0)
        self.assertEqual({row['id'] for row in status['results']}, {row['id'] for row in self.episodes})

    def test_additional_no_takeover_is_retained_and_never_replaced_or_replayed(self):
        status, server_calls = self.run_pipeline(no_takeover='takeover_08')
        self.assertNotIn(('takeover_08', 'tape'), self.calls)
        self.assertEqual(self.calls[-2:], [('takeover_09', 'live'), ('takeover_09', 'tape')])
        self.assertEqual(server_calls, 1)
        self.assertEqual(next(row['state'] for row in status['results'] if row['id'] == 'takeover_08'), 'no_takeover')
        self.assertEqual(status['dataset']['examples'], 102)

    def test_worker_command_uses_official_existing_worker_and_pristine_paths(self):
        episode = self.episodes[4]
        target = self.root / 'episodes' / episode['id'] / 'tape'
        target.mkdir()
        process = mock.Mock(returncode=0)
        process.poll.return_value = 0
        with mock.patch.object(completion.subprocess, 'Popen', return_value=process) as popen:
            self.assertEqual(completion.run_worker(self.root, episode, 'tape', 12345,
                {'results': []}, {'EXISTING': 'preserved'}), 0)
        arguments, keyword = popen.call_args
        command = arguments[0]
        self.assertEqual(command[:4], ['xvfb-run', '-a', 'uv', 'run'])
        self.assertIn(str(self.root / 'source/collect_coffee_takeovers.py'), command)
        self.assertEqual(command[-4:], ['--worker', 'tape', '--episode-id', episode['id']])
        self.assertEqual(keyword['cwd'], target / 'benchmark')
        self.assertEqual(keyword['env']['ASGARDBENCH_DATA_DIR'], str(target / 'dataset'))
        self.assertTrue(keyword['start_new_session'])


if __name__ == '__main__':
    unittest.main()
