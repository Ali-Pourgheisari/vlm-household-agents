#!/usr/bin/env python3
"""Probe the scripted coffee teacher and replay its flat plan in the official runner.

Uses fresh writable copies of the frozen v2 package. No model calls or training.
The observer hooks record metadata without choosing actions or changing budgets.
"""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import traceback
from zoneinfo import ZoneInfo

PROJECT = Path(os.environ.get('HOUSEHOLD_AGENT_PROJECT', Path(__file__).resolve().parents[1]))
EXTERNAL = PROJECT.parent / 'AsgardBench'


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, default=str) + '\n')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def native_action_limit(reference_steps):
    """Keep the original teacher's budget even when repair adds navigation."""
    if reference_steps <= 0:
        raise ValueError('Native teacher must contain actions')
    return max(15, int(reference_steps * 1.5))


def inventory(root):
    return {str(p.relative_to(root)): digest(p) for p in sorted(root.rglob('*'))
            if p.is_file() and '.venv' not in p.parts and '__pycache__' not in p.parts}


def snapshot(source, target):
    shutil.copytree(source, target, ignore=shutil.ignore_patterns('__pycache__', '*.pyc', '.git'))
    for p in [target, *target.rglob('*')]:
        p.chmod(p.stat().st_mode | 0o200)
    (target / '.venv').symlink_to(EXTERNAL / '.venv', target_is_directory=True)
    (target / '.git').write_text(f'gitdir: {EXTERNAL / ".git"}\n')


def state(scenario):
    meta = scenario.controller.last_event.metadata
    fields = ('name', 'objectType', 'isDirty', 'isFilledWithLiquid', 'fillLiquid',
              'isPickedUp', 'parentReceptacles', 'isToggled', 'isOpen', 'visible')
    return {'agent': meta.get('agent'), 'inventory': meta.get('inventoryObjects'),
            'objects': [{k: obj.get(k) for k in fields} for obj in meta.get('objects', [])],
            'goals': scenario.raw_plan.goal.to_dict()}



def goals_complete(goal):
    groups = ('state_goals', 'location_goals', 'put_away_goals', 'contents_goals')
    return (bool(goal.get('state_goals')) and bool(goal.get('put_away_goals'))
            and goal.get('action_goals', {}).get('Drink Coffee') is True
            and all(item.get('outcome') == 'success' for key in groups for item in goal.get(key, []))
            and all(value is True for value in goal.get('action_goals', {}).values()))


def coffee_events(audit):
    events = []
    for i, event in enumerate(audit.get('drink_events', [])):
        name = event['object_name']
        before = next((o for o in event['before']['objects'] if o['name'] == name), {})
        after = next((o for o in event['after']['objects'] if o['name'] == name), {})
        if (event.get('action_context') == 'drink' and event['result'] is True
                and event['admin_task'] is False and before.get('objectType') == 'Mug'
                and before.get('isPickedUp') is True and before.get('isFilledWithLiquid') is True
                and before.get('fillLiquid') == 'coffee' and after.get('isFilledWithLiquid') is False):
            events.append(i)
    return events


def summarize(bundle):
    summary = {}
    for phase in ('generate', 'repair', 'replay'):
        path = bundle / phase / 'audit.json'
        if not path.exists():
            summary[phase] = {'status': 'not_run'}
            continue
        audit = json.loads(path.read_text())
        plans = (list((bundle / 'generate/dataset').glob('*/plan.json')) if phase == 'generate'
                 else list((bundle / phase / 'Test').rglob('plan.json')))
        plan = json.loads(plans[0].read_text()) if len(plans) == 1 else {}
        final = audit.get('final_states', [])
        goal = plan.get('goal', {}) if phase == 'generate' else (final[-1]['goals'] if final else {})
        steps = audit.get('player_steps', [])
        checks = audit.get('executed_label_checks', audit.get('label_checks', []))
        summary[phase] = {'status': audit['status'], 'steps': len(plan.get('steps', [])),
            'full_task_pass': bool(plan) and not plan.get('task_failed', True) and goals_complete(goal),
            'verified_coffee_events': coffee_events(audit),
            'all_replay_actions_successful': bool(steps) and all(s['success'] is True for s in steps),
            'replay_failed_actions': [{'index': s['index'], 'action': s['action'], 'object': s['object_type']}
                                      for s in steps if s['success'] is not True],
            'model_action_labels_valid': bool(checks) and all(c['allowed'] and c['parser_error'] is None for c in checks),
            'invalid_labels': [c for c in checks if not c['allowed'] or c['parser_error'] is not None],
            'missing_images': [s['image_filename'] for s in plan.get('steps', [])
                               if not (plans[0].parent / s['image_filename']).is_file()],
            'goal': goal,
            'expected_failures_declared': audit.get('expected_failures_declared',0),
            'expected_failures_matched': sum(bool(s.get('expected_failure_matched')) for s in steps),
            'unexpected_failed_actions': [s['index'] for s in steps if s['success'] is not True and not s.get('expected_failure_matched')]}

    replay = summary['replay']
    summary['ready_for_recording'] = (summary['generate'].get('status') == 'complete'
        and summary['generate'].get('full_task_pass', False)
        and bool(summary['generate'].get('verified_coffee_events')) and replay.get('status') == 'complete'
        and replay.get('full_task_pass', False) and bool(replay.get('verified_coffee_events'))
        and replay.get('all_replay_actions_successful', False) and replay.get('model_action_labels_valid', False)
        and not replay.get('missing_images', []))
    return summary



def adapt_teacher_queue(pending, index, is_visible, is_filled, find_action, short_name,
                        last_action, last_object):
    """Normalize teacher instructions to actual state before the official next turn.

    This edits the teacher's input queue, never substitutes an executed action.
    Omitted EMPTY operations have no simulator effect and are recorded separately.
    """
    import copy
    omitted = []
    while index < len(pending) and pending[index].action == 'empty' and not is_filled(pending[index].object):
        step = pending.pop(index)
        omitted.append({'after_action': index, 'action': 'empty', 'target': step.object,
                        'reason': 'liquid already absent in current simulator state'})
    inserted = []
    if index < len(pending):
        step = pending[index]
        if step.action != find_action and not is_visible(step.object):
            if last_action == find_action and short_name(step.object) == last_object:
                raise RuntimeError('FIND did not establish target visibility; repair stopped')
            nav = copy.deepcopy(step)
            nav.action = find_action
            if hasattr(nav,'_recovery_expected_error'):nav._recovery_expected_error=None
            nav.action_desc = f'Find {short_name(step.object)}'
            nav.reasoning = ['Establish visibility before the next teacher interaction.']
            pending.insert(index, nav)
            inserted.append({'after_action': index, 'before_action': step.action.value,
                             'target': step.object, 'reason': 'target not visible in current simulator state'})
    return inserted, omitted


def worker(args):
    bundle = args.bundle.resolve()
    phase = args.worker
    sys.path.insert(0, str(bundle / phase / 'benchmark'))
    import AsgardBench.constants as c
    from AsgardBench.scenario import Scenario
    if getattr(args, 'placement_guard', False):
        from coffee_placement_guard import install
        install(Scenario, bundle / phase)
    evidence = {'phase': phase, 'status': 'running', 'initial_states': [],
                'drink_events': [], 'final_states': [], 'player_steps': []}
    evidence_file = bundle / phase / 'audit.json'
    scenarios = []
    original_init = Scenario.__init__
    original_empty = Scenario.agent_empty
    original_complete = Scenario.complete
    original_drink = Scenario.do_drink

    def observed_init(self, *a, **kw):
        original_init(self, *a, **kw)
        scenarios.append(self)
        evidence['initial_states'].append(state(self))
        if getattr(args, 'placement_guard', False):
            save(bundle / phase / 'initial_metadata.json', dict(self.controller.last_event.metadata))
        save(evidence_file, evidence)

    def observed_empty(self, name, *a, **kw):
        before = state(self)
        result = original_empty(self, name, *a, **kw)
        evidence['drink_events'].append({'object_name': name,
            'admin_task': kw.get('admin_task', a[0] if a else False),
            'action_context': getattr(self, '_teacher_audit_action', None),
            'result': result, 'before': before, 'after': state(self)})
        save(evidence_file, evidence)
        return result

    def observed_drink(self, *a, **kw):
        previous = getattr(self, '_teacher_audit_action', None)
        self._teacher_audit_action = 'drink'
        try:
            return original_drink(self, *a, **kw)
        finally:
            self._teacher_audit_action = previous

    def observed_complete(self):
        evidence['final_states'].append(state(self))
        save(evidence_file, evidence)
        return original_complete(self)

    Scenario.__init__ = observed_init
    Scenario.agent_empty = observed_empty
    Scenario.complete = observed_complete
    Scenario.do_drink = observed_drink
    try:
        if phase == 'generate':
            import random
            from AsgardBench.plan_generator import PlanGenerator
            random.seed(args.seed)
            if args.path_compat:
                # Packaging-only fix for str containment in Scenario.complete().
                c.DATASET_DIR = str(c.DATASET_DIR)
                evidence['compatibility_override'] = 'constants.DATASET_DIR cast Path to str'
            gen = PlanGenerator(skip_completed=False, max_examples=1,
                                num_to_create=1, num_injections=0)
            gen.plan_make_coffee(args.scene, args.condition, num_to_create=1, num_injections=0)
            gen.end_run()
        else:
            import copy
            from AsgardBench.player import Player
            from AsgardBench.plan import PlanType,Plan
            original_player_init = Player.__init__
            original_step = Player.step
            original_player_complete = Player.complete

            def observed_player_init(self, test_plan, *a, **kw):
                original_player_init(self, test_plan, *a, **kw)
                self._teacher_source_plan = test_plan
                evidence['original_reference_steps'] = test_plan.step_count
                if args.recovery_case:
                    from coffee_recovery import bind_recovery_steps
                    bind_recovery_steps(test_plan,source_plan)
                    evidence['expected_failures_declared']=len(source_plan['recovery_expected_failures'])


            def observed_step(self, action, object_type):
                before = state(self.scenario)
                source_step=self._teacher_source_plan.steps[len(self.plan.steps)]
                expected=getattr(source_step,'_recovery_expected_error',None)
                excluded=getattr(source_step,'_recovery_exclude_target',False)
                self.scenario._teacher_audit_action = action.value
                try:
                    result = original_step(self, action, object_type)
                finally:
                    self.scenario._teacher_audit_action = None
                evidence['player_steps'].append({'index': len(self.plan.steps),
                    'action': action.value, 'object_type': object_type,
                    'success': self.get_last_action_success(), 'before': before,
                    'after': state(self.scenario)})
                if args.recovery_case:
                    from coffee_recovery import check_expected_failure
                    error=self.scenario.step_error.error_msg if self.scenario.step_error else None
                    matched=check_expected_failure(expected,action.value,object_type,before,self.get_last_action_success(),error)
                    evidence['player_steps'][-1].update(expected_failure=expected,expected_failure_matched=matched,
                        exclude_training_target=excluded,error=error)
                    if not expected and self.get_last_action_success() is not True:
                        raise RuntimeError('Unexpected recovery action rejection; no targets accepted')

                response = f'Action: {action.value.upper()} {object_type}'
                pa, pt, error = extract_action_object(response, objects)
                evidence.setdefault('executed_label_checks', []).append({
                    'index': len(self.plan.steps), 'response': response,
                    'allowed': action.value.upper() in allowed, 'parser_error': error,
                    'parsed_action': pa, 'parsed_target': pt})
                if phase == 'repair':
                    if self.get_last_action_success() is not True and not (args.recovery_case and expected):
                        raise RuntimeError('Repair stopped on rejected action; no failed targets accepted')
                    insertions, omissions = adapt_teacher_queue(
                        self._teacher_source_plan.steps, len(self.plan.steps),
                        self.scenario.is_visible, self.scenario.is_filled,
                        c.Action.FIND, Utils.short_name, action, object_type)
                    evidence.setdefault('navigation_insertions', []).extend(insertions)
                    evidence.setdefault('omitted_teacher_steps', []).extend(omissions)
                save(evidence_file, evidence)
                return result

            def observed_player_complete(self):
                result = original_player_complete(self)
                evidence['final_states'].append(state(self.scenario))
                save(evidence_file, evidence)
                return result

            Player.__init__ = observed_player_init
            Player.step = observed_step
            Player.complete = observed_player_complete
            from AsgardBench.Model.model_tester import run_tests
            from AsgardBench.Utils.config_utils import EvaluationConfig
            # Check labels through the real parser: replay itself bypasses it.
            from AsgardBench.Model.prompt_templates import extract_action_object
            from AsgardBench.cache.item_cache import ItemCache
            from AsgardBench import utils as Utils
            import re
            vocabulary = (bundle / phase / 'benchmark/AsgardBench/Data/prompts/available_actions.prompt').read_text()
            allowed = set(re.findall(r'- ([A-Z_]+) \{', vocabulary))
            source_plan = json.loads(next((bundle / phase / 'dataset/teacher').glob('*/plan.json')).read_text())
            if args.recovery_case:
                from coffee_recovery import bind_recovery_steps
                original_from_dict=Plan.from_dict.__func__
                def recovery_from_dict(cls,data):
                    plan=original_from_dict(cls,data)
                    if 'recovery_reference_steps' in data:bind_recovery_steps(plan,data)
                    return plan
                Plan.from_dict=classmethod(recovery_from_dict)
            objects = ItemCache.get_scene_types(source_plan['scene'])
            evidence['label_checks'] = []
            for i, step in enumerate(source_plan['steps']):
                action = step['action'].upper()
                target = Utils.short_name(step['object'])
                response = f'Action: {action} {target}'
                parsed_action, parsed_target, error = extract_action_object(response, objects)
                evidence['label_checks'].append({'index': i, 'response': response,
                    'allowed': action in allowed, 'parser_error': error,
                    'parsed_action': parsed_action, 'parsed_target': parsed_target})
            save(evidence_file, evidence)
            # The official replay branch never instantiates OpenAIActor.
            config, _ = EvaluationConfig.load_from_file(str(bundle / 'reference_config.json'))
            run_tests(test_name='teacher', model='replay-coffee-teacher', rep_number=1, config=config)
        evidence['status'] = 'complete'
    except Exception:
        evidence['status'] = 'error'
        evidence['exception'] = traceback.format_exc()
        traceback.print_exc()
    finally:
        for scenario in scenarios:
            try:
                scenario.controller.stop()
            except Exception:
                pass
        save(evidence_file, evidence)
    return 0 if evidence['status'] == 'complete' else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path)
    parser.add_argument('--scene', default='FloorPlan7')
    parser.add_argument('--condition', choices=['Mug(d)', 'empty', 'has_coffee', 'has_water'], default='Mug(d)')
    parser.add_argument('--seed', type=int, default=20261217)
    parser.add_argument('--path-compat', action='store_true', help='Cast dataset Path to str for generator packaging only')
    parser.add_argument('--repair-navigation', action='store_true', help='Record missing FINDs in a teacher pass, then confirm with plain official replay')
    parser.add_argument('--placement-guard', action='store_true', help='Check actual simulator receptacle affordances before official placement selection')
    parser.add_argument('--reuse-generation', type=Path, help='Reuse a previously verified native teacher run without rerunning generation')
    parser.add_argument('--recovery-case', choices=['empty_drink','dirty_brew','combined'])
    parser.add_argument('--worker', choices=['generate', 'repair', 'replay'], help=argparse.SUPPRESS)
    parser.add_argument('--bundle', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        return worker(args)
    stamp = datetime.now(ZoneInfo('Europe/Berlin')).strftime('%Y%m%dT%H%M%S%z')
    bundle = (args.output_dir or PROJECT / 'results' / f'coffee_teacher_{stamp}').resolve()
    bundle.mkdir(parents=True, exist_ok=False)
    lock = json.loads((PROJECT / 'baselines/parser_feedback_v2/lock.json').read_text())
    source = Path(lock['artifact_root']) / 'payload/benchmark'
    # Check all copied runtime inputs against the frozen manifest before execution.
    manifest_path = Path(lock['artifact_root']) / 'manifest.json'
    assert digest(manifest_path) == lock['manifest_sha256'], 'Archive manifest differs from lock'
    before = inventory(source)
    external_before = inventory(EXTERNAL / 'AsgardBench')
    manifest = json.loads(manifest_path.read_text())
    expected_entries = manifest['payload']
    for rel, sha in before.items():
        key = 'benchmark/' + rel
        entry = expected_entries.get(key, expected_entries.get('payload/' + key))
        assert entry and entry.get('sha256') == sha, f'Unverified archived source: {rel}'
    save(bundle / 'reference_config.json', lock['config'])
    shutil.copy2(Path(__file__), bundle / 'verifier_source.py')
    if args.placement_guard:
        for name in ('coffee_placement_guard.py', 'coffee_training_common.py'):
            shutil.copy2(Path(__file__).with_name(name), bundle / name)
    if args.recovery_case:
        if not args.repair_navigation:raise ValueError('Recovery requires teacher repair and independent replay')
        shutil.copy2(Path(__file__).with_name('coffee_recovery.py'),bundle/'coffee_recovery.py')
    result = {'started_berlin': stamp, 'scene': args.scene, 'condition': args.condition,
              'parent_random_seed': args.seed, 'path_compat': args.path_compat,
              'repair_navigation': args.repair_navigation, 'recovery_case':args.recovery_case,
              'placement_guard': args.placement_guard,
              'scope': 'one development teacher task; not a model benchmark or training',
              'source': str(source), 'source_hashes': before, 'stages': {}}
    save(bundle / 'verification.json', result)
    print(bundle, flush=True)
    try:
        for phase in (('generate', 'repair', 'replay') if args.repair_navigation else ('generate', 'replay')):
            work = bundle / phase
            if phase == 'generate' and args.reuse_generation:
                previous = args.reuse_generation.resolve()
                prior = json.loads((previous / 'verification.json').read_text())
                prior_summary = summarize(previous)['generate']
                assert prior['source_hashes'] == before, 'Reused source differs from reference'
                assert prior['condition'] == args.condition and prior['parent_random_seed'] == args.seed
                assert prior_summary['status'] == 'complete' and prior_summary['full_task_pass']
                assert prior_summary['verified_coffee_events'], 'Unverified native teacher consumption'
                assert json.loads((previous / 'reference_config.json').read_text()) == lock['config']
                candidates = [p for p in (previous / 'generate/dataset').glob('*/plan.json')
                              if not p.parent.name.startswith('_')]
                assert len(candidates) == 1
                source_plan = json.loads(candidates[0].read_text())
                assert source_plan['scene'] == args.scene
                work.mkdir()
                shutil.copytree(candidates[0].parent, work / 'dataset' / candidates[0].parent.name)
                shutil.copy2(previous / 'generate/audit.json', work / 'audit.json')
                result['stages'][phase] = {'status': 'reused', 'from': str(previous),
                    'plan_sha256': digest(candidates[0]), 'native_steps': len(source_plan['steps'])}
                result['original_reference_steps'] = len(source_plan['steps'])
                save(bundle / 'verification.json', result)
                continue
            snapshot(source, work / 'benchmark')
            dataset = work / 'dataset'
            dataset.mkdir()
            if phase != 'generate':
                candidates = (list((bundle / 'repair/Test').rglob('plan.json'))
                    if phase == 'replay' and args.repair_navigation else
                    [p for p in (bundle / 'generate/dataset').glob('*/plan.json') if not p.parent.name.startswith('_')])
                if phase == 'replay' and args.repair_navigation:
                    repaired = summarize(bundle)['repair']
                    assert repaired['status'] == 'complete' and repaired['full_task_pass'], 'Teacher repair failed'
                    if args.recovery_case:
                        from coffee_recovery import phase_recovery_ok
                        assert phase_recovery_ok(repaired), 'Recovery did not match expected error protocol'
                    else:assert repaired['all_replay_actions_successful'] and repaired['verified_coffee_events']
                    reference = result['original_reference_steps']
                    assert repaired['steps'] <= native_action_limit(reference), 'Repair exceeds original soft action limit'
                if len(candidates) != 1:
                    result['stages'][phase] = {'status': 'blocked', 'reason': 'No single successful generated plan'}
                    break
                plan = json.loads(candidates[0].read_text())
                if plan.get('task_failed'):
                    result['stages'][phase] = {'status': 'blocked', 'reason': 'Generated plan task_failed'}
                    break
                target = dataset / 'teacher' / candidates[0].parent.name
                target.mkdir(parents=True)
                if args.recovery_case:
                    from coffee_recovery import make_recovery_plan,recorded_metadata
                    if phase=='repair':plan=make_recovery_plan(plan,args.recovery_case)
                    else:plan=recorded_metadata(plan,json.loads((bundle/'repair/audit.json').read_text()),args.recovery_case,result['original_reference_steps'])
                    save(target/'plan.json',plan)
                else:shutil.copy2(candidates[0], target / 'plan.json')
                save(bundle / 'generated_actions.json', [{'action': s['action'], 'object': s['object'],
                     'image': s['image_filename']} for s in plan['steps']])
            env = os.environ.copy()
            env.update(ASGARDBENCH_DATA_DIR=str(dataset), ASGARDBENCH_TEST_DIR=str(work / 'Test'),
                       PYTHONPATH=str(work / 'benchmark'), PYTHONDONTWRITEBYTECODE='1',
                       ASGARDBENCH_QUIET='1', PYTHONUNBUFFERED='1', OPENAI_BASE_URL='http://127.0.0.1:1/v1', OPENAI_API_KEY='unused')
            command = ['xvfb-run', '-a', 'uv', 'run', '--project', str(work / 'benchmark'), '--no-sync',
                       'python', '-B', str(bundle / 'verifier_source.py'), '--worker', phase, '--bundle', str(bundle),
                       '--scene', args.scene, '--condition', args.condition, '--seed', str(args.seed)]
            if args.path_compat:
                command.append('--path-compat')
            if args.placement_guard:
                command.append('--placement-guard')
            if args.recovery_case:command.extend(['--recovery-case',args.recovery_case])
            with (work / 'console.log').open('w') as stream:
                completed = subprocess.run(command, cwd=work / 'benchmark', env=env,
                                           stdout=stream, stderr=subprocess.STDOUT, timeout=900)
            result['stages'][phase] = {'exit_code': completed.returncode, 'command': command}
            if phase == 'generate' and completed.returncode == 0:
                native_plans = list((work / 'dataset').glob('*/plan.json'))
                assert len(native_plans) == 1, 'Expected exactly one native plan'
                result['original_reference_steps'] = len(json.loads(native_plans[0].read_text())['steps'])
            save(bundle / 'verification.json', result)
            print(f'{phase}: exit {completed.returncode}', flush=True)
            if completed.returncode:
                break
    finally:
        result['source_unchanged'] = inventory(source) == before
        result['external_unchanged'] = inventory(EXTERNAL / 'AsgardBench') == external_before
        result['finished_berlin'] = datetime.now(ZoneInfo('Europe/Berlin')).isoformat()
        result['summary'] = summarize(bundle)
        if 'original_reference_steps' in result:
            result['original_soft_action_limit'] = native_action_limit(result['original_reference_steps'])
            result['summary']['within_original_soft_limit'] = result['summary']['replay'].get('steps', 10**9) <= result['original_soft_action_limit']
            result['summary']['ready_for_recording'] &= result['summary']['within_original_soft_limit']
        result['summary']['ready_for_recording'] = (result['summary']['ready_for_recording']
            and result['source_unchanged'] and result['external_unchanged'])
        if args.recovery_case:
            from coffee_recovery import phase_recovery_ok
            result['summary']['ready_for_recovery_recording']=(
                all(phase_recovery_ok(result['summary'].get(phase,{})) for phase in ['repair','replay'])
                and result['summary'].get('within_original_soft_limit',False)
                and result['source_unchanged'] and result['external_unchanged'])
        save(bundle / 'verification.json', result)
    return 0 if (result.get('summary', {}).get('ready_for_recording') or result.get('summary', {}).get('ready_for_recovery_recording')) else 1


if __name__ == '__main__':
    sys.exit(main())
