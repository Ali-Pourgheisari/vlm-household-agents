"""Apply the opt-in controller recovery to an already patched isolated runner."""
import difflib
from pathlib import Path
import shutil


def patch_visibility_sources(snapshot, replace_once):
    player = snapshot / 'AsgardBench/player.py'
    original_player = player.read_text()
    text = replace_once(original_player,
        '    def get_last_object_name(self, action: c.Action, object_type: str):\n',
        '    def get_last_object_name(self, action: c.Action, object_type: str):\n'
        '        recovery_instance = getattr(self, "visibility_recovery_instance", None)\n'
        '        if action == c.Action.FIND and recovery_instance is not None:\n'
        '            return recovery_instance\n')
    text = replace_once(text,
        '            specifier = Specifier(types=[object_type], preferred_name=last_object_name)\n',
        '            if action == c.Action.FIND and getattr(self, "visibility_recovery_instance", None) is not None:\n'
        '                specifier = Specifier(names=[last_object_name], observe=False)\n'
        '            else:\n'
        '                specifier = Specifier(types=[object_type], preferred_name=last_object_name)\n')
    player.write_text(text)
    tester = snapshot / 'AsgardBench/Model/model_tester.py'
    original_tester = tester.read_text()
    text = replace_once(original_tester, 'from pathlib import Path\n',
        'from AsgardBench.Model.visibility_recovery import (\n'
        '    MARKER, choose_recovery, recovery_feedback, finish_recovery)\n'
        'from pathlib import Path\n')
    text = replace_once(text, '            verified_state = capture_state(player.scenario)\n',
        '            recovery_choice = None if self.replay else choose_recovery(player, objects_in_scene_list)\n'
        '            verified_state = capture_state(player.scenario)\n')
    text = replace_once(text,
        '            prompt = render_prompt(prompt_params) + "\\n\\n" + verified_state_text\n',
        '            verified_state_text += recovery_feedback(player)\n'
        '            prompt = render_prompt(prompt_params) + "\\n\\n" + verified_state_text\n')
    text = replace_once(text,
        '                "state": verified_state, "last_failure": step_error_msgs[-1] if step_error_msgs else None,\n',
        '                "decision_source": "controller_visibility_recovery" if recovery_choice else "replay" if self.replay else "model",\n'
        '                "model_request_sent": not self.replay and recovery_choice is None,\n'
        '                "visibility_recovery": recovery_choice,\n'
        '                "state": verified_state, "last_failure": step_error_msgs[-1] if step_error_msgs else None,\n')
    text = replace_once(text,
        '                memory = ""\n            else:\n                if image_filename is None:\n',
        '                memory = ""\n'
        '            elif recovery_choice is not None:\n'
        '                action_name = "FIND"\n'
        '                action = c.Action.FIND\n'
        '                object_type = recovery_choice["object_type"]\n'
        '                response = None  # Controller action; never fabricate a model response\n'
        '                log_print(MARKER, "Controller selected counted FIND for",\n'
        '                          recovery_choice["object_name"], "after:", recovery_choice["source_error"])\n'
        '            else:\n                if image_filename is None:\n')
    text = replace_once(text, '            cur_image = player.step(action, object_type)\n',
        '            player.visibility_recovery_instance = recovery_choice["object_name"] if recovery_choice else None\n'
        '            try:\n'
        '                cur_image = player.step(action, object_type)\n'
        '            finally:\n'
        '                player.visibility_recovery_instance = None\n'
        '            if recovery_choice is not None:\n'
        '                recovery_result = finish_recovery(player, recovery_choice, evidence_dir, step_count)\n'
        '                log_print(MARKER, "Outcome:", json.dumps(recovery_result, sort_keys=True))\n')
    tester.write_text(text)
    runtime = snapshot / 'AsgardBench/Model/visibility_recovery.py'
    shutil.copy2(Path(__file__).with_name('visibility_recovery.py'), runtime)
    diffs = []
    for path, old in [(player, original_player), (tester, original_tester), (runtime, '')]:
        compile(path.read_text(), str(path), 'exec')
        rel = str(path.relative_to(snapshot))
        diffs.extend(difflib.unified_diff(old.splitlines(True), path.read_text().splitlines(True),
                    fromfile='before-visibility/'+rel, tofile='intervention/'+rel))
    return ''.join(diffs)
