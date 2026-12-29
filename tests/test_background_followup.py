"""Local scheduling must avoid duplicate continuations and preserve running jobs."""
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import check_background_progress as followup


class BackgroundFollowupTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory();self.addCleanup(self.folder.cleanup)
        self.project=Path(self.folder.name);self.root=self.project/'results/followup'
        self.job=self.project/'results/test_job';self.job.mkdir(parents=True)
        self.runner=mock.Mock(return_value=SimpleNamespace(returncode=0))
        self.patch=mock.patch.object(followup,'PROJECT',self.project)
        self.patch.start();self.addCleanup(self.patch.stop)
        self.env=mock.patch.dict('os.environ',{'CODEX_THREAD_ID':'existing-session'})
        self.env.start();self.addCleanup(self.env.stop)

    def save(self,state='running',phase='pilot'):
        followup.write(self.job/'status.json',dict(state=state,phase=phase))

    def track(self,acknowledge=False):
        with mock.patch.object(followup.shutil,'which',return_value='/usr/bin/codex'):
            followup.track(self.root,self.job,acknowledge)

    def test_running_jobs_cost_no_model_call(self):
        self.save();self.track()
        result=followup.check(self.root,runner=self.runner)
        self.runner.assert_not_called()
        self.assertFalse(result['checks'][0]['followup_needed'])

    def test_registration_repairs_removed_cli_only_in_the_current_chat(self):
        self.save()
        self.track()
        with mock.patch('check_background_progress.os.access',return_value=False), \
                mock.patch('check_background_progress.shutil.which',return_value='/new/codex'):
            with mock.patch.dict('os.environ',{'CODEX_THREAD_ID':'different-session'}):
                followup.track(self.root,self.job)
            self.assertEqual(followup.read(self.root/'config.json')['codex'],'/usr/bin/codex')
            followup.track(self.root,self.job)
        config=followup.read(self.root/'config.json')
        self.assertEqual(config['codex'],'/new/codex')
        self.assertEqual(config['session_id'],'existing-session')
        self.assertEqual(config['jobs'],[str(self.job)])

    def test_finished_job_resumes_existing_session_once_then_deduplicates(self):
        self.save();self.track();self.save('completed','finished')
        followup.check(self.root,runner=self.runner)
        followup.check(self.root,runner=self.runner)
        self.runner.assert_called_once()
        command=self.runner.call_args.args[0]
        self.assertIn('resume',command);self.assertIn('existing-session',command)
        self.assertIn('--approve-for-me',command)
        self.assertNotIn('--dangerously-bypass-approvals-and-sandbox',command)
        self.assertIn('ALREADY AUTHORIZED',self.runner.call_args.kwargs['input'])

    def test_already_reported_blocker_is_not_repeated(self):
        self.save('failed','reference');self.track(acknowledge=True)
        followup.check(self.root,runner=self.runner)
        self.runner.assert_not_called()

    def test_inspection_never_consumes_or_dispatches_pending_event(self):
        self.save('failed');self.track()
        result=followup.check(self.root,dispatch=False,runner=self.runner)
        self.assertTrue(result['checks'][0]['followup_needed'])
        self.runner.assert_not_called()
        followup.check(self.root,runner=self.runner)
        self.runner.assert_called_once()

    def test_failed_cli_does_not_create_retry_storm(self):
        self.save('failed');self.track()
        self.runner.side_effect=OSError('unavailable')
        result=followup.check(self.root,runner=self.runner)
        self.assertIn('unavailable',result['checks'][0]['dispatch_error'])
        followup.check(self.root,runner=self.runner)
        self.runner.assert_called_once()

    def test_busy_existing_thread_stays_queued_without_bypassing_writer_then_completes_once(self):
        self.save('completed','finished');self.track()
        def busy(command, **kwargs):
            kwargs['stdout'].write(followup.BUSY_THREAD_MESSAGE)
            return SimpleNamespace(returncode=1)
        self.runner.side_effect=busy
        first=followup.check(self.root,runner=self.runner)
        self.assertTrue(first['checks'][0]['followup_needed'])
        self.assertNotIn(str(self.job),first['attempted'])
        self.assertIn(str(self.job),first['deferred'])
        followup.check(self.root,dispatch=False,runner=self.runner)
        self.assertEqual(self.runner.call_count,1)
        self.runner.side_effect=None
        second=followup.check(self.root,runner=self.runner)
        self.assertNotIn(str(self.job),second['deferred'])
        self.assertEqual(second['dispatches'][str(self.job)]['dispatch_exit_code'],0)
        followup.check(self.root,runner=self.runner)
        self.assertEqual(self.runner.call_count,2)

    def test_unrelated_cli_failure_is_retained_and_never_automatically_retried(self):
        self.save('completed','finished');self.track()
        self.runner.return_value=SimpleNamespace(returncode=1)
        first=followup.check(self.root,runner=self.runner)
        followup.check(self.root,runner=self.runner)
        self.runner.assert_called_once()
        self.assertEqual(first['dispatches'][str(self.job)]['dispatch_exit_code'],1)

    def test_track_new_job_preserves_existing_jobs_and_rejects_external_path(self):
        self.save();self.track()
        outside=self.project/'outside';outside.mkdir();followup.write(outside/'status.json',{})
        with self.assertRaises(ValueError):followup.track(self.root,outside)
        second=self.project/'results/next_job';second.mkdir();followup.write(second/'status.json',dict(state='running'))
        followup.track(self.root,second)
        self.assertEqual(len(followup.read(self.root/'config.json')['jobs']),2)

    def test_acknowledgement_during_parent_continuation_suppresses_child_dispatch(self):
        self.save('completed','finished');self.track()
        child=self.job/'training';child.mkdir()
        followup.write(child/'status.json',dict(state='completed',phase='finished'))
        followup.track(self.root,child)
        def parent_review(command, **kwargs):
            followup.track(self.root,child,acknowledge=True)
            return SimpleNamespace(returncode=0)
        self.runner.side_effect=parent_review
        result=followup.check(self.root,runner=self.runner)
        self.runner.assert_called_once()
        self.assertFalse(result['checks'][1]['followup_needed'])
        self.assertEqual(result['attempted'][str(child)],fingerprint:=followup.fingerprint(followup.read(child/'status.json')))
        self.assertTrue(followup.acknowledged(self.root,child,fingerprint))

    def test_old_checker_status_write_cannot_erase_reported_acknowledgement(self):
        self.save('failed','reference');self.track(acknowledge=True)
        # Simulate the old checker finishing with the snapshot it read before
        # the resumed session acknowledged this terminal event.
        followup.write(self.root/'status.json',dict(attempted={}))
        result=followup.check(self.root,runner=self.runner)
        self.runner.assert_not_called()
        self.assertFalse(result['checks'][0]['followup_needed'])

    def test_acknowledgement_does_not_hide_a_different_terminal_outcome(self):
        self.save('failed','reference');self.track(acknowledge=True)
        self.save('completed','finished')
        followup.check(self.root,runner=self.runner)
        followup.check(self.root,runner=self.runner)
        self.runner.assert_called_once()


if __name__=='__main__':unittest.main()
