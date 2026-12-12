#!/usr/bin/env python3
"""Prepare (or explicitly run) a state-feedback intervention on the official runner."""
import argparse
from datetime import datetime, timezone
import difflib
import json
from pathlib import Path
import shutil
import sys

import run_development_baseline as baseline

PROJECT = Path(__file__).resolve().parents[1]
DEFAULT_BASELINE = PROJECT / 'results/development_baseline_20261203T075704Z'
DETAIL = PROJECT / 'results/development_detailed_20261203T113535Z'
STATE_V1_COFFEE = PROJECT / 'results/state_feedback_20261210T130336_062145Z'


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Expected exactly one patch anchor: {old[:100]!r}')
    return text.replace(old, new, 1)


def patch_sources(snapshot, parser_feedback=False):
    """Fail on upstream drift; patch only the copied official Player and prompt call."""
    player = snapshot / 'AsgardBench/player.py'
    original_player = player.read_text()
    text = replace_once(original_player, 'import copy\n',
        'from AsgardBench.Model.state_feedback import capture_state, pickup_precondition_error\n'
        'from AsgardBench.objects import StepErrorType\n\nimport copy\n')
    begin = text.index('        last_object_name = self.get_last_object_name(action, object_type)')
    end = text.index('        # Set action_success based on whether there was an error', begin)
    original = text[begin:end]
    text = text[:begin] + (
        '        state = capture_state(self.scenario)\n'
        '        rejection = pickup_precondition_error(action, object_type, state)\n'
        '        if rejection:\n'
        '            self.scenario.step_error = None\n'
        '            self.scenario.record_step_error(\n'
        '                action_name=action.value, object_name=object_type,\n'
        '                error_msg=rejection, error_type=StepErrorType.UNDOABLE)\n'
        '            new_step.log += "[INVENTORY GUARD] " + rejection + "\\n"\n'
        '        else:\n' + ''.join('    ' + line if line.strip() else line
                                     for line in original.splitlines(keepends=True))
    ) + text[end:]
    text = replace_once(text, '        self.scenario.capture_world_state()\n\n        return self.scenario.cur_image',
        '        if not rejection:\n            self.scenario.capture_world_state()\n\n        return self.scenario.cur_image')
    player.write_text(text)
    tester = snapshot / 'AsgardBench/Model/model_tester.py'
    original_tester = tester.read_text()
    text = replace_once(original_tester, 'import argparse\n',
        'from pathlib import Path\n'
        'from AsgardBench.Model.state_feedback import capture_state, state_block\n\nimport argparse\n')
    text = replace_once(text, '            prompt = render_prompt(prompt_params)\n',
        '            verified_state = capture_state(player.scenario)\n'
        '            verified_state_text = state_block(\n'
        '                verified_state, step_error_msgs[-1] if step_error_msgs else None)\n'
        '            prompt = render_prompt(prompt_params) + "\\n\\n" + verified_state_text\n'
        '            evidence_dir = Path(self.plan_folder) / test_plan.name / "state_feedback"\n'
        '            evidence_dir.mkdir(exist_ok=True)\n'
        '            evidence_prefix = evidence_dir / f"decision_{step_count + 1:04d}"\n'
        '            evidence_prefix.with_suffix(".json").write_text(json.dumps({\n'
        '                "state": verified_state, "last_failure": step_error_msgs[-1] if step_error_msgs else None,\n'
        '                "current_image": image_filename, "previous_image": previous_image_filename,\n'
        '                "prompt_sha256": __import__("hashlib").sha256(prompt.encode()).hexdigest()\n'
        '            }, indent=2) + "\\n")\n'
        '            evidence_prefix.with_suffix(".txt").write_text(prompt)\n')
    text = replace_once(text,
        '                player.plan.steps[-1].partial_prompt = partial_prompt\n',
        '                partial_prompt += "\\n\\n" + verified_state_text\n'
        '                player.plan.steps[-1].partial_prompt = partial_prompt\n')
    if parser_feedback:
        text = replace_once(text, 'from pathlib import Path\n',
            'from AsgardBench.Model.parser_feedback import make_parser_feedback, apply_parser_feedback\n'
            'from pathlib import Path\n')
        text = replace_once(text, '            clear_log_buffer()\n',
            '            clear_log_buffer()\n'
            '            parser_error_feedback = None\n')
        text = replace_once(text,
            '                        log_print(f"[ERROR] {err}")\n'
            '                        action = c.Action.INVALID_RESPONSE\n',
            '                        log_print(f"[ERROR] {err}")\n'
            '                        parser_error_feedback = make_parser_feedback(err, action_name, object_type)\n'
            '                        action = c.Action.INVALID_RESPONSE\n')
        text = replace_once(text, '            cur_image = player.step(action, object_type)\n',
            '            cur_image = player.step(action, object_type)\n'
            '            if parser_error_feedback is not None:\n'
            '                apply_parser_feedback(player, parser_error_feedback)\n'
            '                log_print("[PARSER FEEDBACK]", parser_error_feedback)\n')
    tester.write_text(text)
    runtime = snapshot / 'AsgardBench/Model/state_feedback.py'
    shutil.copy2(PROJECT/'interventions/state_feedback.py', runtime)
    diffs = []
    files = [(player, original_player), (tester, original_tester), (runtime, '')]
    if parser_feedback:
        feedback_runtime = snapshot / 'AsgardBench/Model/parser_feedback.py'
        shutil.copy2(PROJECT/'interventions/parser_feedback.py', feedback_runtime)
        files.append((feedback_runtime, ''))
    for path, old in files:
        rel = str(path.relative_to(snapshot))
        compile(path.read_text(), str(path), 'exec')
        diffs.extend(difflib.unified_diff(old.splitlines(True), path.read_text().splitlines(True),
                                        fromfile='original/'+rel, tofile='intervention/'+rel))
    return ''.join(diffs)


def prepare(source, task_ids, parser_feedback=False):
    source = source.resolve()
    original = json.loads((source/'manifest.json').read_text())
    for rel, expected in original['frozen_sha256'].items():
        assert baseline.digest(source/'frozen_benchmark'/rel) == expected, f'Frozen source drift: {rel}'
    selected = [original['development_tasks'][i-1] for i in task_ids]
    for i, task in zip(task_ids, selected):
        plans = list((source/'tasks'/f'{i:02}'/'dataset').rglob('plan.json'))
        assert len(plans) == 1 and baseline.digest(plans[0]) == task['sha256']
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
    prefix = 'parser_feedback' if parser_feedback else 'state_feedback'
    label = 'Parser-feedback intervention' if parser_feedback else 'Verified-state intervention'
    variant = 'verified-state-v1-parser-feedback-v2' if parser_feedback else 'verified-state-v1'
    bundle = PROJECT/'results'/f'{prefix}_{stamp}'
    bundle.mkdir()
    snapshot = bundle/'frozen_benchmark'
    shutil.copytree(source/'frozen_benchmark', snapshot, symlinks=True)
    (bundle/'intervention.patch').write_text(patch_sources(snapshot, parser_feedback=parser_feedback))
    config = dict(original['baseline_config'], feedback_type='detailed')
    manifest = dict(original, created_berlin=baseline.now(), baseline_config=config,
                    progress_label=label, development_tasks=selected,
                    intervention=variant, intervention_source_baseline=str(source),
                    selected_original_task_ids=task_ids,
                    scope='modified official runner; privileged state feedback; diagnostic pilot, not unchanged baseline')
    manifest['frozen_sha256'] = {str(p.relative_to(snapshot)): baseline.digest(p)
                               for p in snapshot.rglob('*')
                               if p.is_file() and '.venv' not in p.parts and '__pycache__' not in p.parts}
    if parser_feedback:
        prior = json.loads((STATE_V1_COFFEE/'manifest.json').read_text())
        assert prior['baseline_config'] == config, 'Configuration differs from the v1 arm'
        before = prior['frozen_sha256']
        after = manifest['frozen_sha256']
        changed = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
        assert changed == ['AsgardBench/Model/model_tester.py', 'AsgardBench/Model/parser_feedback.py'], changed
        manifest['paired_state_feedback'] = str(STATE_V1_COFFEE)
        manifest['source_differences_from_v1'] = changed
        manifest['change_from_v1'] = 'Preserve parser rejection in existing step error and next-decision feedback only'
    baseline.save(bundle/'manifest.json', manifest)
    shutil.copy2(__file__, bundle/'run_state_feedback.py')
    shutil.copy2(baseline.__file__, bundle/'run_development_baseline.py')
    shutil.copy2(PROJECT/'scripts/run_detailed_feedback.py', bundle/'run_detailed_feedback.py')
    shutil.copy2(PROJECT/'scripts/run_benchmark.py', bundle/'launcher_snapshot.py')
    baseline.save(bundle/'summary.json', {'state':'prepared', 'planned':len(selected), 'completed':0,
                                        'updated_berlin':baseline.now(), 'tasks':[]})
    baseline.progress(PROJECT, f'prepared {len(selected)} task(s), original IDs {task_ids}; '
                      f'{bundle.relative_to(PROJECT)}/manifest.json. No inference yet.',
                      label=label)
    print(bundle, flush=True)
    return bundle


def compare(bundle):
    manifest = json.loads((bundle/'manifest.json').read_text())
    summary = json.loads((bundle/'summary.json').read_text())
    previous = {}
    for label, root in [('simple', DEFAULT_BASELINE), ('detailed', DETAIL)]:
        previous[label] = {r['task_name']:r for r in json.loads((root/'summary.json').read_text())['tasks']}
    if manifest.get('paired_state_feedback'):
        prior = Path(manifest['paired_state_feedback'])
        previous['verified_state_v1'] = {r['task_name']:r for r in json.loads((prior/'summary.json').read_text())['tasks']}
    rows = []
    for result in summary['tasks']:
        task_root = bundle/'tasks'/f'{len(rows)+1:02}'
        plans = list((task_root/'run').glob('**/Plans/*/plan.json'))
        data = json.loads(plans[0].read_text())
        row = dict(result, inventory_guard_rejections=sum('[INVENTORY GUARD]' in s.get('log','') for s in data['steps']))
        if manifest.get('paired_state_feedback'):
            row['specific_parser_feedback_count'] = sum('[PARSER FEEDBACK]' in s.get('log','') for s in data['steps'])
        row['previous'] = {label: arm[result['task_name']] for label,arm in previous.items() if result['task_name'] in arm}
        rows.append(row)
    baseline.save(bundle/'comparison.json', {'intervention':manifest['intervention'], 'complete':summary.get('complete',False),
        'caveat':'Single pilot pass on previously reviewed tasks; no reliability or causal improvement claim.', 'tasks':rows})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path, default=DEFAULT_BASELINE)
    parser.add_argument('--tasks', nargs='+', type=int, default=[1], help='Original development task IDs (1-14)')
    parser.add_argument('--parser-feedback', action='store_true', help='Preserve exact parser errors; opt-in feedback-only change from v1')
    parser.add_argument('--run', action='store_true', help='Run prepared pilot; default only prepares the isolated arm')
    parser.add_argument('--run-bundle', type=Path, help='Run an already prepared bundle once')
    args = parser.parse_args()
    if args.run_bundle:
        if args.parser_feedback:
            parser.error('--parser-feedback is set when preparing a bundle; run-bundle uses its frozen variant')
        bundle = args.run_bundle.resolve()
        assert not args.run, 'Use either --run-bundle or --run'
    else:
        if len(set(args.tasks)) != len(args.tasks) or any(t<1 or t>14 for t in args.tasks):
            parser.error('Task IDs must be unique and between 1 and 14')
        bundle = prepare(args.baseline, args.tasks, parser_feedback=args.parser_feedback)
        if not args.run:
            return 0
    from run_detailed_feedback import verify_hashes, verify_server
    manifest = json.loads((bundle/'manifest.json').read_text())
    verify_hashes(bundle/'frozen_benchmark', manifest['frozen_sha256'])
    verify_hashes(Path(manifest['benchmark']), manifest['external_sha256'])
    verify_server(bundle, Path(manifest['intervention_source_baseline']))
    try:
        return baseline.run(bundle)
    finally:
        compare(bundle)


if __name__ == '__main__':
    sys.exit(main())
