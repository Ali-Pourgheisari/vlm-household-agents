"""Add memory hooks only to an isolated v3 runner, failing on source drift."""
import difflib
from pathlib import Path
import shutil


def patch_memory_sources(snapshot, replace_once):
    paths = [snapshot/'AsgardBench/player.py', snapshot/'AsgardBench/scenario.py',
             snapshot/'AsgardBench/Model/model_tester.py']
    originals = {p: p.read_text() for p in paths}
    player, scenario, tester = paths
    text = originals[player]
    text = replace_once(text, '            return recovery_instance\n',
        '            return recovery_instance\n'
        '        episode_memory = getattr(self.scenario, "episode_memory", None)\n'
        '        if action == c.Action.FIND and episode_memory is not None:\n'
        '            remembered = episode_memory.preferred_name(object_type)\n'
        '            if remembered is not None:\n'
        '                return remembered\n')
    text = replace_once(text, '        if not rejection:\n            self.scenario.capture_world_state()\n',
        '        if not rejection:\n            self.scenario.capture_world_state()\n'
        '        episode_memory = getattr(self.scenario, "episode_memory", None)\n'
        '        if episode_memory is not None:\n'
        '            episode_memory.after_action(self)\n')
    player.write_text(text)
    text = originals[scenario]
    anchor = '        # Special case for FIND as it handles facing on its own\n        if action_type == c.Action.FIND:\n'
    text = replace_once(text, anchor, anchor +
        '            episode_memory = getattr(self, "episode_memory", None)\n'
        '            if episode_memory is not None and episode_memory.try_viewpoint(self, object_name):\n'
        '                return object_name\n')
    scenario.write_text(text)
    text = originals[tester]
    text = replace_once(text, 'from pathlib import Path\n',
        'from AsgardBench.Model.episode_memory import EpisodeMemory, save_memory\nfrom pathlib import Path\n')
    text = replace_once(text, '        cur_image = player.start()\n',
        '        cur_image = player.start()\n'
        '        episode_memory = EpisodeMemory(test_plan.scene, test_plan.name, test_plan.task_description)\n'
        '        player.scenario.episode_memory = episode_memory\n')
    text = replace_once(text, '            verified_state = capture_state(player.scenario)\n',
        '            episode_memory.observe(player.scenario, len(player.plan.steps))\n'
        '            verified_state = capture_state(player.scenario)\n')
    text = replace_once(text, '            verified_state_text += recovery_feedback(player)\n',
        '            verified_state_text += recovery_feedback(player)\n'
        '            verified_state_text += episode_memory.block(player.scenario, len(player.plan.steps))\n')
    text = replace_once(text, '                "visibility_recovery": recovery_choice,\n',
        '                "visibility_recovery": recovery_choice,\n'
        '                "episode_memory": episode_memory.snapshot(player.scenario, len(player.plan.steps)),\n')
    text = replace_once(text, '            player.visibility_recovery_instance = recovery_choice["object_name"] if recovery_choice else None\n',
        '            episode_memory.before_action(player.scenario)\n'
        '            player.visibility_recovery_instance = recovery_choice["object_name"] if recovery_choice else None\n')
    text = replace_once(text, '            if goals_completed:\n                break\n',
        '            memory_path = evidence_dir / f"decision_{step_count:04d}_memory_after.json"\n'
        '            save_memory(episode_memory, player, memory_path)\n'
        '            memory_ready = episode_memory.progress(player.scenario)["completion_ready"]\n'
        '            if goals_completed and not memory_ready:\n'
        '                log_print("[TASK PROGRESS] Official conditions met, but ordered task evidence remains incomplete")\n'
        '            if goals_completed and memory_ready:\n                break\n')
    tester.write_text(text)
    runtime = snapshot/'AsgardBench/Model/episode_memory.py'
    shutil.copy2(Path(__file__).with_name('episode_memory.py'), runtime)
    originals[runtime] = ''
    diffs = []
    for path, old in originals.items():
        compile(path.read_text(), str(path), 'exec')
        rel = str(path.relative_to(snapshot))
        diffs.extend(difflib.unified_diff(old.splitlines(True), path.read_text().splitlines(True),
                     fromfile='before-memory/'+rel, tofile='memory/'+rel))
    return ''.join(diffs)
