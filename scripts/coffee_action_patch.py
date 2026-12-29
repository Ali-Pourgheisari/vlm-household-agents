"""Versioned action feedback on a private copy of the official v2 runner."""
import difflib
from pathlib import Path
import tempfile

from coffee_state_patch import (FROZEN_SHA256, PLAYER, _check_destination, _inventory,
                                _replace_once)


SCENARIO = 'AsgardBench/scenario.py'
GUARD = 'AsgardBench/Model/coffee_brew_guard.py'
SCENARIO_SHA = '052b7ec780bced6af1331e6ce28a2cb1c6394245cd0732d084072afd8c65cbc9'


def scenario_source(text):
    # A fallback can be empty before or after the placement filter. Do not
    # discard the original failure unless the fallback supplies a real result.
    text = _replace_once(text,
        '            if result is None and secondary_candidates is not None:\n'
        '                result, errors = self.do_candidates(\n',
        '            if result is None and secondary_candidates:\n'
        '                result, fallback_errors = self.do_candidates(\n')
    text = _replace_once(text,
        '            if result is not None:\n                self.count_action(action_type)\n',
        '                if fallback_errors:\n'
        '                    errors = fallback_errors\n'
        '            if result is not None:\n                self.count_action(action_type)\n')
    return _replace_once(text,
        '            if len(errors) > 0:\n                self.add_step_errors(errors)\n',
        '            if len(errors) > 0:\n                self.add_step_errors(errors)\n'
        '            elif action_type == c.Action.PUT and not object_specifier.all:\n'
        '                self.record_step_error(\n'
        '                    action_name=action_type.value, object_name=object_specifier.to_simple_name(),\n'
        '                    error_msg="PUT failed. No eligible placement target remained.",\n'
        '                    error_type=StepErrorType.UNDOABLE)\n')


def player_source(text, brew):
    if brew:
        text = _replace_once(text, 'import copy\n',
            'from AsgardBench.Model.coffee_brew_guard import BrewGuard\nimport copy\n')
        text = _replace_once(text, '        self.plan.steps = []\n',
            '        self.plan.steps = []\n        self.brew_guard = BrewGuard()\n')
        text = _replace_once(text, '        self.last_action = action\n',
            '        self.brew_guard.observe(action, new_step.object, new_step.action_success,\n'
            '            getattr(self.scenario.step_error, "error_msg", None))\n'
            '        self.last_action = action\n')
    prefix = '        rejection = pickup_precondition_error(action, object_type, state)\n'
    checks = (
        '        guard_label = "[INVENTORY GUARD] "\n'
        '        if (action == c.Action.PUT and state["inventory_known"] is True\n'
        '                and state["hand_available"] is True and not state["held_objects"]):\n'
        '            rejection = "No object held. PUT rejected. No action was executed."\n')
    if brew:
        checks += (
            '        if rejection is None:\n'
            '            rejection = self.brew_guard.rejection(\n'
            '                self.plan.task_description, action, object_type, state)\n'
            '            guard_label = "[BREW GUARD] "\n')
    text = _replace_once(text, prefix, prefix + checks)
    return _replace_once(text, 'new_step.log += "[INVENTORY GUARD] " + rejection',
                         'new_step.log += guard_label + rejection')


def apply(snapshot, variant):
    if variant not in ('placement_feedback', 'coffee_brew_guard'):
        raise ValueError('Unknown action feedback variant')
    brew = variant == 'coffee_brew_guard'
    snapshot = Path(snapshot).resolve()
    _check_destination(snapshot)
    before = _inventory(snapshot)
    for name, digest in {**FROZEN_SHA256, SCENARIO: SCENARIO_SHA}.items():
        if before.get(name) != digest:
            raise ValueError(f'Frozen source drift: {name}')
    scenario = snapshot / SCENARIO
    if scenario.stat().st_nlink != 1 or not scenario.stat().st_mode & 0o222 or GUARD in before:
        raise ValueError('Expected a fresh writable private copy')
    previous = {name: (snapshot / name).read_text() for name in (PLAYER, SCENARIO)}
    sources = {PLAYER: player_source(previous[PLAYER], brew),
               SCENARIO: scenario_source(previous[SCENARIO])}
    if brew:
        sources[GUARD] = Path(__file__).with_name('coffee_brew_guard.py').read_text()
    for name, source in sources.items():
        compile(source, name, 'exec')
    with tempfile.TemporaryDirectory(dir=snapshot) as stage:
        for name, source in sources.items():
            tmp = Path(stage) / Path(name).name
            tmp.write_text(source)
            tmp.replace(snapshot / name)
    after = _inventory(snapshot)
    changed = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
    if changed != sorted(sources):
        raise ValueError('Unexpected changes to private runner')
    patch = ''.join(''.join(difflib.unified_diff(
        previous.get(k, '').splitlines(True), sources[k].splitlines(True),
        fromfile='frozen/' + k, tofile='intervention/' + k)) for k in changed)
    return dict(variant=variant, changed_files=changed, patch=patch,
                before_sha256={k: before.get(k) for k in changed},
                after_sha256={k: after[k] for k in changed})
