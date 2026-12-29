"""A failed proof cannot launch training; a passed proof has one fixed handoff."""
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import resume_after_scene_setup as handoff
from coffee_training_common import write,sha


class SceneHandoffTests(unittest.TestCase):
    def fixture(self,root,state):
        proof=root/'proof';write(proof/'status.json',dict(state=state,phase='finished'))
        job=root/'handoff';job.mkdir()
        intent=dict(proof=str(proof),training_job=str(root/'training'),collection='fixed_collection',
            training_report='fixed_report',cache_extension='fixed_cache',reuse_prior='fixed_prior')
        write(job/'intent.json',intent)
        write(job/'manifest.json',dict(source_sha256={},intent_sha256=sha(job/'intent.json')))
        return job

    def test_failed_proof_stops_without_any_training_or_retry(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);job=self.fixture(root,'failed')
            with mock.patch.object(handoff,'PROJECT',root),mock.patch.object(handoff.subprocess,'run') as command:
                self.assertEqual(handoff.run(job),1)
            command.assert_not_called()
            self.assertFalse(handoff.read(job/'status.json')['training_started'])

    def test_completed_proof_launches_exact_fixed_trainer_then_registers_it_once(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);job=self.fixture(root,'completed')
            with mock.patch.object(handoff,'PROJECT',root), \
                    mock.patch.object(handoff.subprocess,'run',return_value=SimpleNamespace(returncode=0)) as command:
                self.assertEqual(handoff.run(job),0)
            self.assertEqual(command.call_count,2)
            training=command.call_args_list[0].args[0]
            self.assertIn('--scene-setup-proof',training);self.assertIn(str(root/'proof'),training)
            self.assertEqual(training[training.index('--collection')+1],'fixed_collection')
            self.assertIn('--track',command.call_args_list[1].args[0])
            status=handoff.read(job/'status.json')
            self.assertEqual(status['phase'],'handed_off');self.assertFalse(status['training_started'])

    def test_launch_failure_never_reports_handoff_success_or_retries(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);job=self.fixture(root,'completed')
            with mock.patch.object(handoff,'PROJECT',root), \
                    mock.patch.object(handoff.subprocess,'run',return_value=SimpleNamespace(returncode=1)) as command:
                self.assertEqual(handoff.run(job),1)
            command.assert_called_once()
            self.assertEqual(handoff.read(job/'status.json')['state'],'failed')


if __name__=='__main__':unittest.main()
