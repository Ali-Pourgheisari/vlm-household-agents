"""Reuse actual verified evidence without rerunning or overwriting pristine inputs."""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import collect_coffee_takeovers as collector
from coffee_training_common import read, write, sha
from coffee_takeover_export import verify_bundle
import test_coffee_functional_tape_protocol as functional


class ReusedRecordingTests(unittest.TestCase):
    def setUp(self):
        composed = functional.CoffeeFunctionalTapeProtocolTests(methodName='runTest')
        composed.setUp()
        self.addCleanup(composed.doCleanups)
        fixture = composed.fixture
        self.old, self.new = fixture.root / 'old_job', fixture.root / 'new_job'
        self.episodes = [copy.deepcopy(fixture.episode)]
        self.episodes += [{**fixture.episode, 'id': f'other_{index}'} for index in range(2, 8)]
        self.protocol = 'functional_tape_v3'
        self.source = self.old / 'episodes' / fixture.episode['id']
        self.target = self.new / 'episodes' / fixture.episode['id']
        shutil.copytree(fixture.bundle, self.source)
        for name in ('native_plan.json', 'config.json'):
            write(self.source / name, {'original': name})
        for phase in ('live', 'tape'):
            (self.source / phase / 'console.log').write_text('Original official runner log\n')
            code = self.source / phase / 'benchmark/player.py'
            code.parent.mkdir()
            code.write_text('# preserved original source\n')
            target_code = self.target / phase / 'benchmark/player.py'
            target_code.parent.mkdir(parents=True)
            target_code.write_text('# new pristine source must remain untouched\n')
            (self.target / phase / 'Test').mkdir()
        for name in ('reference.json', 'native_plan.json', 'config.json'):
            shutil.copyfile(self.source / name, self.target / name)
        old_source = self.old / 'source/collector.py'
        old_source.parent.mkdir()
        old_source.write_text('# immutable prior collector\n')
        frozen = self.old / 'frozen.json'
        write(frozen, {'frozen': True})
        plan = dict(episodes=self.episodes, verification_protocol=self.protocol,
                    student_adapter_sha256='saved-adapter', runtime_interface='frozen_v2',
                    forced_student_errors=False)
        write(self.old / 'collection_plan.json', plan)
        write(self.old / 'status.json', {'state': 'completed', 'phase': 'proof_gate_failed',
                                        'results': [{'state': 'rejected', 'reason': 'old export bug'}]})
        # Replace fixture placeholders with genuine, one-based model-server attestations.
        audit = read(self.source / 'live/audit.json')
        events = []
        for decision in audit['decisions']:
            if decision['origin'] != 'student':
                continue
            event = dict(arm='hf_nf4_coffee_adapter', prompt_sha256=decision['prompt_sha256'],
                         images_previous_then_current_sha256=decision['image_sha256'],
                         response=decision['response'])
            raw = json.dumps(event)
            events.append(raw)
            decision.update(student_api_event_index=len(events),
                            student_api_event_sha256=hashlib.sha256(raw.encode()).hexdigest())
        write(self.source / 'live/audit.json', audit)
        event_file = self.old / 'evaluation/inference_events.jsonl'
        event_file.parent.mkdir()
        event_file.write_text('\n'.join(events) + '\n')
        manifest = dict(source_sha256={str(old_source): sha(old_source)},
                        preserved_input_sha256={str(self.old / 'collection_plan.json'):
                                                sha(self.old / 'collection_plan.json')},
                        frozen_source_sha256={str(frozen): sha(frozen)},
                        runtime_benchmark_sha256={str(self.source / phase / 'benchmark'):
                            collector.file_inventory(self.source / phase / 'benchmark')
                            for phase in ('live', 'tape')})
        write(self.old / 'manifest.json', manifest)

    def prepare(self):
        return collector.prepare_verified_first_reuse(self.new, self.old, self.episodes,
                                                      self.protocol, 'saved-adapter')

    def test_reuse_keeps_raw_evidence_old_failure_and_new_pristine_sources_unchanged(self):
        original = collector.file_inventory(self.old)
        pristine = {phase: sha(self.target / phase / 'benchmark/player.py')
                    for phase in ('live', 'tape')}
        reused = self.prepare()
        report = verify_bundle(self.target, self.episodes[0], 5)
        self.assertEqual(report['source_trace_sha256'], reused['source_trace_sha256'])
        self.assertEqual(len(report['teacher_decisions']), 5)
        self.assertEqual(collector.file_inventory(self.old), original)
        self.assertEqual(read(self.old / 'status.json')['results'][0]['state'], 'rejected')
        self.assertEqual((self.new / 'reused_first/evaluation/inference_events.jsonl').read_bytes(),
                         (self.old / 'evaluation/inference_events.jsonl').read_bytes())
        self.assertEqual((self.new / 'reused_first/source/collector.py').read_bytes(),
                         (self.old / 'source/collector.py').read_bytes())
        for phase in ('live', 'tape'):
            self.assertEqual(sha(self.target / phase / 'benchmark/player.py'), pristine[phase])
            self.assertFalse((self.target / phase / 'dataset').exists())
            self.assertEqual((self.target / phase / 'audit.json').read_bytes(),
                             (self.source / phase / 'audit.json').read_bytes())
        self.assertTrue(all(sha(path) == expected for path, expected in reused['preserved_sha256'].items()))

    def test_reuse_rejects_source_drift_or_incomplete_manifest_before_copy(self):
        path = self.old / 'source/collector.py'
        path.write_text('# changed source\n')
        with self.assertRaisesRegex(ValueError, 'integrity failed'):
            self.prepare()
        self.assertFalse((self.target / 'live/audit.json').exists())
        manifest = read(self.old / 'manifest.json')
        manifest['source_sha256'] = {}
        write(self.old / 'manifest.json', manifest)
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            self.prepare()

    def test_reuse_rejects_changed_fixed_cases_protocol_adapter_or_reference(self):
        for field, changed in [('episodes', self.episodes[:-1]), ('protocol', 'exact_tape_v1'),
                               ('adapter', 'different-adapter')]:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'fixed episodes'):
                collector.prepare_verified_first_reuse(
                    self.new, self.old, changed if field == 'episodes' else self.episodes,
                    changed if field == 'protocol' else self.protocol,
                    changed if field == 'adapter' else 'saved-adapter')
        reference = read(self.target / 'reference.json')
        reference['functional_normalization_contract']['meters_absolute_tolerance'] = 1.0
        write(self.target / 'reference.json', reference)
        with self.assertRaisesRegex(ValueError, 'reference differs'):
            self.prepare()

    def test_reuse_rejects_invalid_recording_or_model_server_attestation(self):
        path = self.source / 'tape/audit.json'
        original = read(path)
        changed = copy.deepcopy(original)
        changed['steps'][0]['success'] = False
        write(path, changed)
        with self.assertRaises(ValueError):
            self.prepare()
        write(path, original)
        events = self.old / 'evaluation/inference_events.jsonl'
        events.write_text(events.read_text().replace('Action: FIND Mug', 'Action: FIND Cabinet'))
        with self.assertRaisesRegex(ValueError, 'original API event'):
            self.prepare()
        self.assertFalse((self.target / 'live/audit.json').exists())

    def test_reuse_never_overwrites_existing_phase_evidence(self):
        path = self.target / 'live/audit.json'
        path.write_text('Existing new-attempt evidence')
        with self.assertRaisesRegex(ValueError, 'overwrite pristine file'):
            self.prepare()
        self.assertEqual(path.read_text(), 'Existing new-attempt evidence')
        self.assertFalse((self.new / 'reused_first').exists())

    def test_only_declared_first_case_can_skip_workers(self):
        reuse = dict(episode_id=self.episodes[0]['id'], verification_protocol=self.protocol)
        plan = dict(episodes=self.episodes, verification_protocol=self.protocol,
                    reused_first_recording=reuse)
        self.assertIs(collector.reused_first_for_episode(plan, self.episodes[0]), reuse)
        self.assertTrue(all(collector.reused_first_for_episode(plan, e) is None for e in self.episodes[1:]))
        self.assertIsNone(collector.reused_first_for_episode({'episodes': self.episodes}, self.episodes[0]))
        reuse['episode_id'] = self.episodes[1]['id']
        with self.assertRaisesRegex(ValueError, 'first-recording reuse declaration'):
            collector.reused_first_for_episode(plan, self.episodes[0])

    def test_supervisor_exports_reused_first_without_workers_then_runs_next_case(self):
        reuse = self.prepare()
        reuse.pop('preserved_sha256')
        episodes = self.episodes[:2]
        write(self.new / 'collection_plan.json', dict(episodes=episodes,
              verification_protocol=self.protocol, reused_first_recording=reuse,
              report_file=str(self.new / 'report.md')))
        write(self.new / 'manifest.json', {})
        server = mock.Mock()
        server.poll.return_value = None
        response = mock.MagicMock()
        response.__enter__.return_value.status = 200
        def persist(root, status):
            status['coverage'] = collector.coverage(status['results'])
            write(root / 'status.json', status)
        with mock.patch.object(collector, 'PROJECT', self.new), \
             mock.patch.object(collector, 'integrity_checks', return_value={'verified': True}), \
             mock.patch.object(collector, 'persist', side_effect=persist), \
             mock.patch.object(collector.subprocess, 'Popen', return_value=server), \
             mock.patch.object(collector.urllib.request, 'urlopen', return_value=response), \
             mock.patch.object(collector, 'stop_process_group'), \
             mock.patch.object(collector, 'run_worker', return_value=1) as run_worker, \
             mock.patch.object(collector, 'live_gate', return_value=('rejected', 'fixture incomplete')):
            self.assertEqual(collector.run(self.new), 0)
        self.assertEqual(run_worker.call_count, 1)
        self.assertEqual(run_worker.call_args.args[1:3], (episodes[1], 'live'))
        status = read(self.new / 'status.json')
        self.assertEqual(status['results'][0]['state'], 'accepted')
        self.assertTrue(status['results'][0]['reused_verified_recording'])
        self.assertEqual(status['results'][0]['reused_recording_origin'], str(self.source))
        self.assertEqual(status['results'][1]['state'], 'rejected')


if __name__ == '__main__':
    unittest.main()
