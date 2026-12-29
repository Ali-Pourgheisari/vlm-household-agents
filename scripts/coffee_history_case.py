"""Private official-runner patch for the coffee history-format comparison."""
import difflib
from pathlib import Path

from coffee_action_patch import apply
from coffee_state_patch import TESTER, _replace_once, _sha
from diagnose_coffee_policy import ACTIONS, training_case

CONTROL, LOWER = ARMS = ('original_history', 'lowercase_history')


def history_prompt(base):
    """Independent audit using the earlier diagnostic, excluding static examples."""
    static, marker, dynamic = base.rpartition('SECTION: YOUR TASK')
    if not marker:
        raise ValueError('Missing live task section')
    return static + marker + training_case(dynamic)


def tester_source(text):
    # Re-render from a display-only list. Never mutate the list used for
    # repeat detection or the actions passed to the simulator.
    render = '            prompt = render_prompt(prompt_params) + "\\n\\n" + verified_state_text\n'
    text = _replace_once(text, render, render +
        '            original_prompt = prompt\n'
        '            if not first_action:\n'
        '                displayed_history = []\n'
        '                for entry in step_history:\n'
        '                    verb, sep, rest = entry.partition(" ")\n'
        f'                    if verb.upper() in {tuple(sorted(ACTIONS))!r}:\n'
        '                        verb = verb.lower()\n'
        '                    displayed_history.append(verb + sep + rest)\n'
        '                prompt_params.action_history = Prompts.history_to_prompt(\n'
        '                    displayed_history, step_error_msgs, feedback_type=self.config.feedback_type.value)\n'
        '                prompt = render_prompt(prompt_params) + "\\n\\n" + verified_state_text\n')
    save = '            evidence_prefix.with_suffix(".txt").write_text(prompt)\n'
    return _replace_once(text, save, save +
        '            evidence_prefix.with_suffix(".original").write_text(original_prompt)\n')


def prepare_worker(snapshot, variant, arm):
    if arm not in ARMS or variant != 'placement_feedback':
        raise ValueError('Expected the same placement feedback for both history arms')
    receipt = apply(snapshot, variant)
    receipt['history_arm'] = arm
    if arm == LOWER:
        path = Path(snapshot) / TESTER
        before = path.read_text()
        after = tester_source(before)
        compile(after, str(path), 'exec')
        path.write_text(after)
        receipt['changed_files'] = sorted(receipt['changed_files'] + [TESTER])
        receipt['before_sha256'][TESTER] = _sha(before.encode())
        receipt['after_sha256'][TESTER] = _sha(after.encode())
        receipt['patch'] += ''.join(difflib.unified_diff(
            before.splitlines(True),after.splitlines(True),fromfile='frozen/'+TESTER,
            tofile='intervention/'+TESTER))
    return receipt


def evaluator_source(text):
    """The frozen evaluator retains its scene fixes, start policy and server."""
    return _replace_once(text,
        '                    from coffee_action_patch import apply\n'
        "                    write(job/'runtime_variant.json',apply(job/'benchmark',variant))",
        '                    from coffee_history_case import prepare_worker\n'
        "                    write(job/'runtime_variant.json',prepare_worker(job/'benchmark',variant,arm))")
