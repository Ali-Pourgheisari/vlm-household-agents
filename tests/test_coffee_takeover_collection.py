"""Recording gates: no staged errors, altered budgets, partial coverage or drift."""
import copy
from pathlib import Path
import shutil
import sys
import tempfile
import signal
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from coffee_training_common import read, write, sha
from collect_coffee_takeovers import (assemble, collection_plan, coverage,
    integrity_checks, live_gate, prepare_phase, run_worker, stripped_reference, proof_gate_failed, launch)


class CollectionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)

    def tearDown(self):
        self.temporary.cleanup()

    def test_stripped_reference_keeps_native_count_pose_and_identity(self):
        native = dict(name='coffee_fixture', scene='FloorPlan7', goal={'keep': True},
                      steps=[dict(pose={'x': 1}, action='find'), dict(pose={'x': 2}, action='pickup')])
        original = copy.deepcopy(native)
        result, count = stripped_reference(native)
        self.assertNotIn('steps', result)
        self.assertEqual(result['step_count'], 2)
        self.assertEqual(result['initial_pose'], {'x': 1})
        self.assertEqual(count, 2)
        self.assertEqual(result['goal'], native['goal'])
        self.assertEqual(native, original)

    def test_missing_native_pose_cannot_silently_change_start(self):
        for value in ({'steps': []}, {'steps': [{'pose': None}]}):
            with self.assertRaises(ValueError):
                stripped_reference(value)

    def pilot_fixture(self):
        episodes = []
        cases = [('coffee_01', 'FloorPlan7', 'Mug(d)'), ('coffee_04', 'FloorPlan12', 'Mug(d)'),
                 ('coffee_08', 'FloorPlan13', 'empty'), ('coffee_11', 'FloorPlan14', 'empty'),
                 ('coffee_03', 'FloorPlan7', 'has_coffee'), ('coffee_06', 'FloorPlan12', 'has_coffee')]
        for number, (identity, scene, condition) in enumerate(cases, 1):
            episode = dict(id=identity, scene=scene, condition=condition, split='train', seed=number)
            episodes.append(episode)
            bundle = self.root / 'episodes' / identity
            write(bundle / 'verification.json', dict(summary={'ready_for_recording': True},
                  source_unchanged=True, external_unchanged=True, scene=scene,
                  condition=condition, parent_random_seed=number))
            write(bundle / 'generate/dataset/native/plan.json', dict(scene=scene, steps=[{'pose': {'x': 1}}]))
            # Packaging duplicates must not create another nominal native source.
            write(bundle / 'generate/dataset/new_plans/native/plan.json', {'packaged': True})
        write(self.root / 'collection_plan.json', {'episodes': episodes})
        return episodes

    def test_fixed_cases_are_train_only_two_per_phase_from_exact_prior_sources(self):
        self.pilot_fixture()
        result = collection_plan(self.root)
        self.assertEqual([e['source_episode_id'] for e in result],
                         ['coffee_01', 'coffee_04', 'coffee_08', 'coffee_11', 'coffee_03', 'coffee_06'])
        self.assertEqual([e['phase'] for e in result],
                         ['preparation', 'preparation', 'brewing', 'brewing', 'cleanup', 'cleanup'])
        self.assertTrue(all(e['split'] == 'train' for e in result))
        self.assertTrue(all(e['native_plan_sha256'] == sha(e['native_plan']) for e in result))

    def test_partition_or_prior_verification_failure_rejects_fixed_plan(self):
        episodes = self.pilot_fixture()
        episodes[0]['split'] = 'development_test'
        write(self.root / 'collection_plan.json', {'episodes': episodes})
        with self.assertRaises(ValueError):
            collection_plan(self.root)
        episodes[0]['split'] = 'train'
        write(self.root / 'collection_plan.json', {'episodes': episodes})
        path = self.root / 'episodes/coffee_01/verification.json'
        value = read(path)
        value['source_unchanged'] = False
        write(path, value)
        with self.assertRaises(ValueError):
            collection_plan(self.root)

    def test_complete_phase_coverage_requires_six_accepted_not_six_attempts(self):
        results = [dict(state='accepted', phase=p) for p in
                   ('preparation', 'preparation', 'brewing', 'brewing', 'cleanup', 'cleanup')]
        self.assertTrue(coverage(results)['ready_for_training_data'])
        results[-1]['state'] = 'no_takeover'
        self.assertFalse(coverage(results)['ready_for_training_data'])
        results[-1]['state'] = 'rejected'
        self.assertFalse(coverage(results)['ready_for_training_data'])
        self.assertFalse(coverage(results)['training_started'])
        self.assertEqual(coverage(results)['new_optimizer_updates'], 0)

    def test_extra_fixed_brewing_case_does_not_replace_original_no_takeover(self):
        episodes = self.pilot_fixture()
        original = dict(id='coffee_02', scene='FloorPlan7', condition='empty', split='train', seed=7)
        write(self.root / 'collection_plan.json', {'episodes': episodes + [original]})
        bundle = self.root / 'episodes/coffee_02'
        write(bundle / 'verification.json', dict(summary={'ready_for_recording': True},
              source_unchanged=True, external_unchanged=True, scene='FloorPlan7',
              condition='empty', parent_random_seed=7))
        write(bundle / 'generate/dataset/native/plan.json', dict(scene='FloorPlan7', steps=[{'pose': {'x': 1}}]))
        selected = collection_plan(self.root, include_brewing_retention=True)
        self.assertEqual(len(selected), 7)
        self.assertEqual(selected[3]['source_episode_id'], 'coffee_11')
        self.assertEqual(selected[-1]['source_episode_id'], 'coffee_02')
        self.assertEqual(selected[-1]['phase'], 'brewing')
        self.assertEqual(selected[-1]['id'], 'takeover_07')

    def test_coverage_accepts_more_than_two_verified_cases_without_changing_minimum(self):
        results = [dict(state='accepted', phase=p) for p in
                   ('preparation', 'preparation', 'brewing', 'brewing', 'brewing', 'cleanup', 'cleanup')]
        self.assertTrue(coverage(results)['ready_for_training_data'])

    def test_failed_or_absent_first_takeover_stops_proof_gated_expansion(self):
        for state in ('rejected', 'no_takeover'):
            self.assertTrue(proof_gate_failed({'gate_first_case': True}, [{'state': state}]))
        self.assertFalse(proof_gate_failed({'gate_first_case': True}, [{'state': 'accepted'}]))
        self.assertFalse(proof_gate_failed({}, [{'state': 'rejected'}]))
        self.assertFalse(proof_gate_failed({'gate_first_case': True}, []))

    def test_unknown_protocol_rejected_before_creating_attempt(self):
        target = self.root / 'new_attempt'
        with self.assertRaisesRegex(ValueError, 'Unknown verification protocol'):
            launch(target, verification_protocol='accept_anything')
        self.assertFalse(target.exists())

    def test_live_and_tape_start_with_independent_pristine_cache_copies(self):
        source = self.root / 'frozen'
        write(source / 'AsgardBench/Data/placement_cache.json', {'old': True})
        (source / 'player.py').write_text('# exact official source\n')
        bundle = self.root / 'bundle'
        bundle.mkdir()
        reference = dict(name='original', scene='FloorPlan7', step_count=40, initial_pose={'x': 1})
        def copy_snapshot(src, dst):
            shutil.copytree(src, dst)
        with mock.patch('verify_coffee_teacher.snapshot', side_effect=copy_snapshot):
            live = prepare_phase(bundle, 'live', source, reference)
            write(bundle / 'live/benchmark/AsgardBench/Data/placement_cache.json', {'mutated': True})
            tape = prepare_phase(bundle, 'tape', source, reference)
        self.assertEqual(read(bundle / 'tape/benchmark/AsgardBench/Data/placement_cache.json'), {'old': True})
        self.assertEqual(read(Path(live['reference'])), reference)
        self.assertEqual(read(Path(tape['reference'])), reference)
        self.assertEqual((bundle / 'tape/benchmark/player.py').stat().st_mode & 0o222, 0)

    def test_integrity_allows_only_two_known_runtime_cache_mutations(self):
        code = self.root / 'benchmark/player.py'
        code.parent.mkdir()
        code.write_text('# official\n')
        cache = self.root / 'benchmark/AsgardBench/Data/placement_cache.json'
        write(cache, {'initial': True})
        defective = self.root / 'benchmark/AsgardBench/Data/defective_containers.json'
        write(defective, {'initial': True})
        immutable = self.root / 'intent.json'
        write(immutable, {'fixed': True})
        manifest = dict(source_sha256={str(immutable): sha(immutable)},
                        preserved_input_sha256={}, frozen_source_sha256={},
                        runtime_benchmark_sha256={str(code.parent): {
                            'player.py': sha(code), 'AsgardBench/Data/placement_cache.json': sha(cache),
                            'AsgardBench/Data/defective_containers.json': sha(defective)}})
        write(cache, {'updated': True})
        write(defective, {'updated': True})
        self.assertTrue(all(integrity_checks(self.root, manifest).values()))
        code.write_text('# drift\n')
        self.assertFalse(integrity_checks(self.root, manifest)['runtime_code_and_pristine_inputs'])
        code.write_text('# official\n')
        write(immutable, {'fixed': False})
        self.assertFalse(integrity_checks(self.root, manifest)['source_sha256'])

    def test_worker_timeout_kills_own_process_group_and_preserves_no_retry(self):
        episode = dict(id='takeover_01', phase='preparation')
        (self.root / 'episodes/takeover_01/live').mkdir(parents=True)
        process = mock.Mock(pid=1234, returncode=0)
        process.poll.return_value = None
        status = {'results': []}
        with mock.patch('collect_coffee_takeovers.subprocess.Popen', return_value=process) as launch, \
             mock.patch('collect_coffee_takeovers.persist'), \
             mock.patch('collect_coffee_takeovers.time.monotonic', side_effect=[0, 5401]), \
             mock.patch('collect_coffee_takeovers.os.killpg') as terminate:
            with self.assertRaisesRegex(TimeoutError, 'no retry'):
                run_worker(self.root, episode, 'live', 12345, status, {})
        self.assertTrue(launch.call_args.kwargs['start_new_session'])
        terminate.assert_called_once_with(1234, signal.SIGTERM)
        process.wait.assert_called_once_with(timeout=15)
        self.assertIsNone(status['child_pid'])

    def live_fixture(self, takeover=True):
        bundle = self.root / 'case'
        write(bundle / 'reference.json', {'native_reference_steps': 2})
        before = {'objects': [dict(name='Mug_1', objectType='Mug', isPickedUp=True,
                                  isFilledWithLiquid=True, fillLiquid='coffee')]}
        after = {'objects': [dict(name='Mug_1', objectType='Mug', isFilledWithLiquid=False)]}
        audit = dict(status='complete', takeover={'after_decision': 1} if takeover else None,
                     decisions=[{}, {}], steps=[dict(action='drink', object_type='Mug', success=True,
                                                    before=before, after=after), {}])
        write(bundle / 'live/audit.json', audit)
        write(bundle / 'live/Test/Plans/original/plan.json',
              dict(task_failed=False, goal={'fixture': True}, steps=[{}, {}]))
        return bundle

    def test_no_natural_takeover_stays_unlabeled_without_replacement(self):
        bundle = self.live_fixture(takeover=False)
        self.assertEqual(live_gate(bundle)[0], 'no_takeover')
        self.assertFalse((bundle / 'tape').exists())

    def test_live_gate_requires_real_coffee_and_full_original_goals(self):
        bundle = self.live_fixture()
        with mock.patch('verify_coffee_teacher.goals_complete', return_value=True):
            self.assertEqual(live_gate(bundle)[0], 'ready_for_tape')
            audit = read(bundle / 'live/audit.json')
            audit['steps'][0]['before']['objects'][0]['fillLiquid'] = 'water'
            write(bundle / 'live/audit.json', audit)
            self.assertEqual(live_gate(bundle)[0], 'rejected')
        with mock.patch('verify_coffee_teacher.goals_complete', return_value=False):
            self.assertEqual(live_gate(bundle)[0], 'rejected')

    def test_assembly_exports_only_existing_accepted_episode_samples(self):
        output = self.root / 'dataset'
        write(output / 'episodes/accepted.json', dict(samples=[{'target': 'Action: CLEAN Mug'}],
                                                     provenance=[{'teacher': True}]))
        result = assemble(output)
        self.assertEqual(result['examples'], 1)
        self.assertEqual(result['failed_action_targets'], 0)
        self.assertEqual(read(output / 'train.json'), [{'target': 'Action: CLEAN Mug'}])
        self.assertFalse(result['training_started'])


if __name__ == '__main__':
    unittest.main()
