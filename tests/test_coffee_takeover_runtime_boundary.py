"""Actor errors must survive the official runner's API-failure catch boundary."""
import base64
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from coffee_takeover_runtime import worker


PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a0BsAAAAASUVORK5CYII=")


class RuntimeBoundaryTests(unittest.TestCase):
    def run_tape(self, *, mismatch=False, unused=False, protocol='exact_tape_v1',
                 fixed_contract=None):
        """Use actual worker/capture code with a fake official catch boundary."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        bundle = root / "episodes/case"
        (bundle / "live").mkdir(parents=True)
        (bundle / "tape").mkdir()
        (root / "collection_plan.json").write_text(json.dumps({
            "episodes": [{"id": "case", "phase": "brewing"}]}))
        reference = {"native_reference_steps": 20, "verification_protocol": protocol}
        metadata, audit_state = {"objects": []}, {"objects": [], "goals": {}}
        snapshot = None
        if protocol == 'functional_tape_v3':
            from coffee_functional_replay import NORMALIZATION_CONTRACT
            from test_coffee_replay_state import metadata as make_metadata, audit
            from coffee_replay_state import snapshot_metadata
            metadata = make_metadata()
            audit_state = audit(metadata)
            snapshot = snapshot_metadata(metadata, audit_state)
            reference['functional_normalization_contract'] = (
                NORMALIZATION_CONTRACT if fixed_contract is None else fixed_contract)
        (bundle / "reference.json").write_text(json.dumps(reference))
        (bundle / "config.json").write_text("{}")
        image = root / "current.png"
        image.write_bytes(PNG)
        prompt = "The exact original actor prompt"
        decision = dict(index=1, origin="student", response="Action: FIND Mug",
                        prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
                        image_sha256=[hashlib.sha256(PNG).hexdigest()])
        if snapshot is not None:
            decision['physical'] = snapshot
        if mismatch:
            decision["prompt_sha256"] = "0" * 64
        decisions = [decision]
        if unused:
            decisions.append({**decision, "index": 2})
        (bundle / "live/audit.json").write_text(json.dumps({
            "decisions": decisions, "takeover": {"after_decision": 1}}))
        observed = {"caught": [], "stops": 0, "run_kwargs": None}

        def stop():
            observed["stops"] += 1

        class FakePlayer:
            def __init__(self):
                self.plan = SimpleNamespace(steps=[])
                self.scenario = SimpleNamespace(step_error=None, controller=SimpleNamespace(
                    last_event=SimpleNamespace(metadata=metadata), stop=stop))

            def step(self, action, object_type):
                self.plan.steps.append(SimpleNamespace(action_success=True))

            def get_last_action_success(self):
                return self.plan.steps[-1].action_success if self.plan.steps else None

        class FakeActor:
            def get_response(self, current, previous, text):
                raise AssertionError("A tape run must never call original model inference")

        def fake_run_tests(**kwargs):
            observed["run_kwargs"] = kwargs
            player = FakePlayer()
            try:
                FakeActor().get_response(str(image), None, prompt)
            except Exception as error:
                # The real official tester turns an actor exception into
                # API_FAILURE and returns normally. Reproduce that boundary.
                observed["caught"].append(str(error))
                return
            player.step(SimpleNamespace(value="find"), "Mug")

        modules = {}
        for name in ("AsgardBench", "AsgardBench.Model", "AsgardBench.player",
                     "AsgardBench.Model.openai_actor", "AsgardBench.Model.model_tester"):
            modules[name] = ModuleType(name)
            modules[name].__path__ = []
        modules["AsgardBench.player"].Player = FakePlayer
        modules["AsgardBench.Model.openai_actor"].OpenAIActor = FakeActor
        modules["AsgardBench.Model.model_tester"].run_tests = fake_run_tests
        modules["AsgardBench.Model.model_tester"].EvaluationConfig = SimpleNamespace(
            load_from_file=lambda _: (SimpleNamespace(), None))
        old_path = sys.path.copy()
        try:
            with patch.dict(sys.modules, modules), patch("verify_coffee_teacher.state", return_value=
                    audit_state), patch("sys.stderr", new_callable=io.StringIO):
                result = worker(root, "case", "tape")
        finally:
            sys.path[:] = old_path
        audit = json.loads((bundle / "tape/audit.json").read_text())
        return result, audit, observed

    def test_swallowed_actor_exception_is_preserved_and_prevents_complete_status(self):
        result, audit, observed = self.run_tape(mismatch=True)
        self.assertEqual(len(observed["caught"]), 1)
        self.assertIn("prompt_sha256", observed["caught"][0])
        self.assertEqual(result, 1)
        self.assertEqual(audit["status"], "error")
        self.assertIn("Faithful response replay differs", audit["actor_exception"])
        self.assertIn("prompt_sha256", audit["actor_exception"])
        self.assertIn("Actor source failed", audit["exception"])
        self.assertEqual(audit["steps"], [])
        self.assertEqual(audit["decisions"], [])
        self.assertEqual(observed["stops"], 1)
        self.assertNotIn("replay", observed["run_kwargs"]["model"])

    def test_normal_runner_return_with_unused_tape_responses_is_rejected(self):
        result, audit, observed = self.run_tape(unused=True)
        self.assertEqual(observed["caught"], [])
        self.assertEqual(len(audit["steps"]), 1)
        self.assertEqual(len(audit["decisions"]), 1)
        self.assertEqual(result, 1)
        self.assertEqual(audit["status"], "error")
        self.assertNotIn("actor_exception", audit)
        self.assertIn("unused recorded responses", audit["exception"])
        self.assertEqual(observed["stops"], 1)

    def test_functional_worker_retains_complete_raw_state_at_every_boundary(self):
        from coffee_functional_replay import NORMALIZATION_CONTRACT
        result, audit, observed = self.run_tape(protocol='functional_tape_v3')
        self.assertEqual(result, 0)
        self.assertEqual(audit['status'], 'complete')
        self.assertEqual(audit['functional_normalization_contract'], NORMALIZATION_CONTRACT)
        self.assertIn('initial_physical', audit)
        self.assertIn('before_physical', audit['steps'][0])
        self.assertIn('after_physical', audit['steps'][0])
        decision = audit['decisions'][0]
        self.assertEqual(decision['physical'], audit['initial_physical'])
        self.assertTrue(decision['replay_input_check']['functional_state_check']['functional_equal'])
        self.assertEqual(observed['caught'], [])
        self.assertEqual(observed['stops'], 1)

    def test_functional_worker_rejects_changed_contract_before_state_capture(self):
        with patch('coffee_replay_state.physical_snapshot') as capture:
            with self.assertRaisesRegex(ValueError, 'normalization contract differs'):
                self.run_tape(protocol='functional_tape_v3', fixed_contract={})
        capture.assert_not_called()


if __name__ == "__main__":
    unittest.main()
