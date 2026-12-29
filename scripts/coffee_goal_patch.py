"""Extend the private observed-state snapshot with explicit pending-goal context."""
import difflib
from pathlib import Path
import shutil

from coffee_state_patch import apply as apply_observed, _replace_once, _inventory


def apply(snapshot, state_module, goal_module):
    snapshot = Path(snapshot)
    original = _inventory(snapshot)
    receipt = apply_observed(snapshot, state_module)
    tester = snapshot / 'AsgardBench/Model/model_tester.py'
    before = tester.read_text()
    after = _replace_once(before,
        '                player.scenario.controller.last_event.metadata, len(player.plan.steps))\n',
        '                player.scenario.controller.last_event.metadata, len(player.plan.steps))\n'
        '            verified_state_text += "\\n\\n" + player.coffee_goal_recovery.block(\n'
        '                player.coffee_task_state.snapshot())\n')
    after = _replace_once(after,
        '                "coffee_task_state": player.coffee_task_state.snapshot(),\n',
        '                "coffee_task_state": player.coffee_task_state.snapshot(),\n'
        '                "coffee_goal_recovery": player.coffee_goal_recovery.snapshot(player.coffee_task_state.snapshot()),\n')
    compile(after, str(tester), 'exec')
    module = Path(goal_module).read_text()
    compile(module, str(goal_module), 'exec')
    tester.write_text(after)
    destination = snapshot / 'AsgardBench/Model/coffee_goal_recovery.py'
    shutil.copyfile(goal_module, destination)
    current = _inventory(snapshot)
    changed = sorted(name for name in original.keys() | current.keys() if original.get(name) != current.get(name))
    expected = sorted(receipt['changed_files'] + ['AsgardBench/Model/coffee_goal_recovery.py'])
    if changed != expected:
        raise ValueError('Unexpected goal-recovery snapshot mutations')
    receipt.update(variant='coffee-pending-goals-truthful-find-v1', changed_files=changed,
        before_sha256={name:original.get(name) for name in changed},
        after_sha256={name:current[name] for name in changed},
        goal_patch=''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True))),
        scope='visible/held progress context and truthful FIND feedback; official execution loop and budgets retained')
    return receipt
