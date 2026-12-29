"""Keep real learner failures as context and require exact independent evidence."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import coffee_takeover_export as exporter


def goals(complete):
    outcome = 'success' if complete else 'not_satisfied'
    return {'state_goals': [{'object_type': 'Mug', 'outcome': outcome}],
            'location_goals': [], 'contents_goals': [],
            'put_away_goals': [{'object_type': 'Mug', 'outcome': outcome}],
            'action_goals': {'Drink Coffee': complete}}


def state(dirty=True, filled=False, liquid=None, held=True, complete=False):
    return {'agent': {'position': {'x': 0}}, 'inventory': [{'objectType': 'Mug'}] if held else [],
            'objects': [{'name': 'Mug_fixture', 'objectType': 'Mug', 'isPickedUp': held,
                         'isDirty': dirty, 'isFilledWithLiquid': filled, 'fillLiquid': liquid,
                         'visible': True}, {'name': 'CoffeeMachine_fixture', 'objectType': 'CoffeeMachine'},
                        {'name': 'Cabinet_fixture', 'objectType': 'Cabinet'}], 'goals': goals(complete)}


class TakeoverExportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bundle, self.output = self.root / 'bundle', self.root / 'dataset'
        self.episode = {'id': 'student_preparation_7', 'scene': 'FloorPlan7', 'condition': 'Mug(d)',
                        'split': 'train', 'phase': 'preparation'}
        self.native = 5
        self.build()

    def write(self, relative, data):
        exporter.write(self.bundle / relative, data)

    def load(self, relative):
        return exporter.read(self.bundle / relative)

    def build(self, phase='preparation'):
        self.episode['phase'] = phase
        self.episode['condition'] = {'preparation': 'Mug(d)', 'brewing': 'empty', 'cleanup': 'has_coffee'}[phase]
        initial = state(dirty=(phase == 'preparation'), filled=(phase == 'cleanup'),
                        liquid='coffee' if phase == 'cleanup' else None)
        actions = [('drink', 'Mug', True)] if phase == 'cleanup' else [('find', 'Mug', True)]
        actions += [('drink', 'Mug', False)]
        if phase != 'cleanup':
            actions += [('clean', 'Mug', True), ('toggle_on', 'CoffeeMachine', True), ('drink', 'Mug', True)]
        actions += [('clean', 'Mug', True), ('put', 'Cabinet', True)]
        steps = []
        current = copy.deepcopy(initial)
        for index, (action, target, success) in enumerate(actions, 1):
            before, after = copy.deepcopy(current), copy.deepcopy(current)
            mug = after['objects'][0]
            if success:
                if action == 'drink':
                    mug.update(isFilledWithLiquid=False, fillLiquid=None, isDirty=True)
                elif action == 'clean':
                    mug['isDirty'] = False
                elif action == 'toggle_on':
                    mug.update(isFilledWithLiquid=True, fillLiquid='coffee')
                elif action == 'put':
                    mug['isPickedUp'] = False
                    after['inventory'] = []
                    after['goals'] = goals(True)
            steps.append({'index': index, 'action': action, 'object_type': target, 'success': success,
                          'error': None if success else 'Mug is not filled with liquid',
                          'before': before, 'after': after})
            current = after
        for mode in ('live', 'tape'):
            decisions, raw_steps = [], []
            root = self.bundle / mode
            previous_image = None
            for index, step in enumerate(steps, 1):
                response = f"Action: {step['action'].upper()} {step['object_type']}"
                history = '\n'.join(f"{old['index'] - 1}. {old['action'].upper()} {old['object_type']}  "
                                    + ('Success' if old['success'] else 'Failure: ' + old['error'])
                                    for old in steps[:index - 1])
                prompt = ('SECTION: AVAILABLE ACTIONS\n- DRINK {container_name}\n'
                          '<<CACHE_BOUNDARY>>\nSECTION: YOUR TASK\nDrink coffee, wash and store the mug.\n'
                          'SECTION: AVAILABLE OBJECTS\n----------\nMug, CoffeeMachine, Cabinet\n'
                          'SECTION: AGENT NOTES\nHISTORY OF ATTEMPTED ACTIONS:\n' + history
                          + '\nSECTION: VERIFIED CURRENT STATE\nHolding: Mug\n')
                prompt_relative = f'prompts/decision_{index:04d}.txt'
                prompt_path = root / prompt_relative
                prompt_path.parent.mkdir(parents=True, exist_ok=True)
                prompt_path.write_text(prompt)
                image_relative = f'Test/episode/frame_{index}.png'
                image_path = root / image_relative
                image_path.parent.mkdir(parents=True, exist_ok=True)
                image_path.write_bytes(exporter.PNG_SIGNATURE + f'frame {index}'.encode())
                images = ([previous_image] if previous_image else []) + [image_relative]
                origin = 'student' if index <= 2 else 'teacher'
                decision = {'index': index, 'origin': origin if mode == 'live' else 'tape',
                            'response': response, 'prompt': prompt_relative,
                            'prompt_sha256': exporter.sha(prompt_path), 'images': images,
                            'image_sha256': [exporter.sha(root / relative) for relative in images]}
                if mode == 'tape':
                    decision['source_origin'] = origin
                elif origin == 'student':
                    decision['student_api_event_index'] = index - 1
                    decision['student_api_event_sha256'] = hashlib.sha256(response.encode()).hexdigest()
                decisions.append(decision)
                raw_steps.append({'action': step['action'], 'object': step['object_type'],
                                  'action_success': step['success'], 'model_response': response,
                                  'image_filename': image_path.name})
                previous_image = image_relative
            audit = {'status': 'complete', 'initial_state': initial, 'steps': copy.deepcopy(steps),
                     'decisions': decisions, 'native_reference_steps': self.native,
                     'action_limit': 15, 'runtime_interface': 'frozen_v2',
                     'privileged_future_goal': 'DO_NOT_EXPORT_PRIVILEGED_AUDIT'}
            if mode == 'live':
                audit['takeover'] = {'after_decision': 2, 'phase': phase, 'reason': 'executed_student_failure'}
            self.write(f'{mode}/audit.json', audit)
            self.write(f'{mode}/Test/episode/plan.json', {'scene': self.episode['scene'], 'task_failed': False,
                                                        'goal': goals(True), 'steps': raw_steps})
        self.write('reference.json', {'episode': self.episode, 'native_reference_steps': self.native,
                                      'source_snapshot_unchanged': True})

    def verify(self):
        return exporter.verify_bundle(self.bundle, self.episode, self.native)

    def mutate_both(self, callback):
        for mode in ('live', 'tape'):
            audit = self.load(f'{mode}/audit.json')
            plan = self.load(f'{mode}/Test/episode/plan.json')
            callback(audit, plan, mode)
            self.write(f'{mode}/audit.json', audit)
            self.write(f'{mode}/Test/episode/plan.json', plan)

    def rewrite_prompt(self, mode, index, function):
        audit = self.load(f'{mode}/audit.json')
        decision = audit['decisions'][index - 1]
        path = self.bundle / mode / decision['prompt']
        path.write_text(function(path.read_text()))
        decision['prompt_sha256'] = exporter.sha(path)
        self.write(f'{mode}/audit.json', audit)

    def test_exact_recording_exports_only_successful_teacher_continuation(self):
        before = {str(path.relative_to(self.bundle)): exporter.sha(path)
                  for path in self.bundle.rglob('*') if path.is_file()}
        report = self.verify()
        self.assertEqual(report['teacher_decisions'], [3, 4, 5, 6, 7])
        self.assertEqual(report['actual_coffee_decisions'], {'live': [5], 'tape': [5]})
        summary = exporter.export_bundle(self.bundle, self.output, self.episode, self.native)
        self.assertEqual(summary['examples'], 5)
        exported = exporter.read(self.output / 'episodes/student_preparation_7.json')
        self.assertEqual([row['decision'] for row in exported['provenance']], [3, 4, 5, 6, 7])
        self.assertTrue(all(row['real_learner_state'] for row in exported['provenance']))
        first = exported['samples'][0]
        self.assertEqual(first['conversations'][1]['value'], 'Action: CLEAN Mug')
        self.assertIn('1. DRINK Mug  Failure:', first['conversations'][0]['value'])
        self.assertEqual(len(first['image']), 2)
        self.assertEqual(exported['samples'][-1]['conversations'][1]['value'], 'Action: PUT Cabinet')
        self.assertNotIn('DO_NOT_EXPORT_PRIVILEGED_AUDIT', json.dumps(exported))
        self.assertEqual(exported['provenance'][0]['verification_sha256'],
                         exporter.sha(self.output / 'verification/student_preparation_7.json'))
        after = {str(path.relative_to(self.bundle)): exporter.sha(path)
                 for path in self.bundle.rglob('*') if path.is_file()}
        self.assertEqual(before, after)

    def test_all_three_phases_require_their_actual_physical_trigger(self):
        for phase in ('preparation', 'brewing', 'cleanup'):
            with self.subTest(phase=phase):
                self.build(phase)
                self.assertTrue(self.verify()['accepted'])

    def test_original_first_action_has_no_agent_notes_or_prior_memory(self):
        for mode in ('live', 'tape'):
            self.rewrite_prompt(mode, 1, lambda text: text.replace(
                'SECTION: AGENT NOTES\nHISTORY OF ATTEMPTED ACTIONS:\n',
                '\n'.join(exporter.FIRST_ACTION_MARKERS)))
        self.assertTrue(self.verify()['accepted'])

    def test_missing_first_action_notes_requires_original_first_action_instructions(self):
        for mode in ('live', 'tape'):
            self.rewrite_prompt(mode, 1, lambda text: text.replace('SECTION: AGENT NOTES', ''))
        with self.assertRaisesRegex(ValueError, 'complete original v2 prompt'):
            self.verify()

    def test_later_action_cannot_use_first_action_instructions_instead_of_notes(self):
        for mode in ('live', 'tape'):
            self.rewrite_prompt(mode, 3, lambda text: text.replace(
                'SECTION: AGENT NOTES', '\n'.join(exporter.FIRST_ACTION_MARKERS)))
        with self.assertRaisesRegex(ValueError, 'complete original v2 prompt'):
            self.verify()

    def test_rejects_modified_prompt_or_png_before_export(self):
        for relative in ('live/prompts/decision_0003.txt', 'tape/Test/episode/frame_3.png'):
            with self.subTest(path=relative):
                path = self.bundle / relative
                old = path.read_bytes()
                path.write_bytes(old + b'tampered')
                with self.assertRaisesRegex(ValueError, 'hash differs'):
                    self.verify()
                path.write_bytes(old)
        self.assertFalse(self.output.exists())

    def test_rejects_independent_state_mismatch_despite_goal_flags(self):
        audit = self.load('tape/audit.json')
        audit['steps'][3]['after']['objects'][0]['isDirty'] = True
        self.write('tape/audit.json', audit)
        with self.assertRaisesRegex(ValueError, 'Independent executed step/state differs'):
            self.verify()

    def test_rejects_teacher_failure_even_if_tape_reproduces_it(self):
        def mutate(audit, plan, mode):
            audit['steps'][2].update(success=False, error='Teacher CLEAN rejected')
            plan['steps'][2]['action_success'] = False
        self.mutate_both(mutate)
        with self.assertRaisesRegex(ValueError, 'Unsuccessful teacher action'):
            self.verify()

    def test_rejects_student_actions_relabelled_as_supervision(self):
        audit = self.load('live/audit.json')
        audit['decisions'][0]['origin'] = 'teacher'
        self.write('live/audit.json', audit)
        with self.assertRaisesRegex(ValueError, 'source origin|student/teacher origin'):
            self.verify()

    def test_rejects_unconfirmed_coffee_even_with_complete_goal(self):
        def mutate(audit, plan, mode):
            audit['steps'][4]['before']['objects'][0]['fillLiquid'] = 'water'
        self.mutate_both(mutate)
        with self.assertRaisesRegex(ValueError, 'actual coffee drink'):
            self.verify()

    def test_rejects_uncorrelated_mug_identity_during_drink(self):
        def mutate(audit, plan, mode):
            audit['steps'][4]['after']['objects'][0]['name'] = 'OtherMug'
        self.mutate_both(mutate)
        with self.assertRaisesRegex(ValueError, 'actual coffee drink'):
            self.verify()

    def test_rejects_incomplete_cleanup_despite_actual_coffee(self):
        def mutate(audit, plan, mode):
            audit['steps'][-1]['after']['goals']['put_away_goals'][0]['outcome'] = 'not_satisfied'
        self.mutate_both(mutate)
        with self.assertRaisesRegex(ValueError, 'original full task'):
            self.verify()

    def test_rejects_extended_budget_even_when_observed_count_is_small(self):
        def mutate(audit, plan, mode):
            audit['action_limit'] = 16
        self.mutate_both(mutate)
        with self.assertRaisesRegex(ValueError, 'native action budget'):
            self.verify()

    def test_rejects_native_count_mismatch(self):
        with self.assertRaisesRegex(ValueError, 'native budget'):
            exporter.verify_bundle(self.bundle, self.episode, self.native + 1)

    def test_rejects_failed_source_preservation(self):
        reference = self.load('reference.json')
        reference['source_snapshot_unchanged'] = False
        self.write('reference.json', reference)
        with self.assertRaisesRegex(ValueError, 'source preservation'):
            self.verify()

    def test_rejects_nontraining_or_excluded_scenes(self):
        for scene in ('FloorPlan19', 'FloorPlan28'):
            episode = dict(self.episode, scene=scene)
            with self.subTest(scene=scene), self.assertRaisesRegex(ValueError, 'training scene'):
                exporter.verify_bundle(self.bundle, episode, self.native)

    def test_rejects_tape_using_student_or_teacher_inference(self):
        audit = self.load('tape/audit.json')
        audit['decisions'][3]['origin'] = 'teacher'
        self.write('tape/audit.json', audit)
        with self.assertRaisesRegex(ValueError, 'non-tape actor'):
            self.verify()

    def test_rejects_wrong_physical_takeover_phase(self):
        audit = self.load('live/audit.json')
        audit['takeover']['phase'] = 'cleanup'
        self.write('live/audit.json', audit)
        with self.assertRaisesRegex(ValueError, 'Takeover phase'):
            self.verify()

    def test_rejects_trigger_on_successful_student_action(self):
        audit = self.load('live/audit.json')
        audit['takeover']['after_decision'] = 1
        self.write('live/audit.json', audit)
        with self.assertRaisesRegex(ValueError, 'executed student failure'):
            self.verify()

    def test_rejects_teacher_prefix_without_executed_failure_takeover(self):
        audit = self.load('live/audit.json')
        audit.pop('takeover')
        self.write('live/audit.json', audit)
        with self.assertRaisesRegex(ValueError, 'actual executed'):
            self.verify()

    def test_rejects_null_takeover_without_attribute_error(self):
        audit = self.load('live/audit.json')
        audit['takeover'] = None
        self.write('live/audit.json', audit)
        with self.assertRaisesRegex(ValueError, 'actual executed'):
            self.verify()

    def test_rejects_missing_actual_student_inference_provenance(self):
        audit = self.load('live/audit.json')
        audit['decisions'][0].pop('student_api_event_sha256')
        self.write('live/audit.json', audit)
        with self.assertRaisesRegex(ValueError, 'actual student inference provenance'):
            self.verify()

    def test_rejects_reused_student_api_event_as_another_decision(self):
        audit = self.load('live/audit.json')
        audit['decisions'][1]['student_api_event_index'] = audit['decisions'][0]['student_api_event_index']
        self.write('live/audit.json', audit)
        with self.assertRaisesRegex(ValueError, 'student inference provenance'):
            self.verify()

    def test_rejects_added_state_interface_even_when_both_traces_match(self):
        for mode in ('live', 'tape'):
            self.rewrite_prompt(mode, 3, lambda text: text + '\nSECTION: OBSERVED COFFEE STATE\n')
        with self.assertRaisesRegex(ValueError, 'original v2 prompt'):
            self.verify()

    def test_rejects_omitted_student_failure_from_both_teacher_prompts(self):
        for mode in ('live', 'tape'):
            self.rewrite_prompt(mode, 3, lambda text: text.replace('1. DRINK Mug  Failure:', '1. DRINK Mug  Success:'))
        with self.assertRaisesRegex(ValueError, 'omits executed student failure'):
            self.verify()

    def test_rejects_current_image_not_used_by_official_plan(self):
        plan = self.load('live/Test/episode/plan.json')
        plan['steps'][2]['image_filename'] = 'frame_4.png'
        self.write('live/Test/episode/plan.json', plan)
        with self.assertRaisesRegex(ValueError, 'current image differs'):
            self.verify()

    def test_rejects_reversed_ordered_images(self):
        audit = self.load('live/audit.json')
        audit['decisions'][2]['images'].reverse()
        audit['decisions'][2]['image_sha256'].reverse()
        self.write('live/audit.json', audit)
        with self.assertRaisesRegex(ValueError, 'current image differs|previous image'):
            self.verify()

    def test_rejects_teacher_label_that_does_not_match_executed_action(self):
        def mutate(audit, plan, mode):
            audit['decisions'][2]['response'] = 'Action: CLEAN Mug\nextra explanation'
            plan['steps'][2]['model_response'] = audit['decisions'][2]['response']
        self.mutate_both(mutate)
        with self.assertRaisesRegex(ValueError, 'teacher action label'):
            self.verify()

    def test_rejects_extra_raw_plan_and_path_traversal(self):
        self.write('live/Test/unexpected/plan.json', {})
        with self.assertRaisesRegex(ValueError, 'unique official final plan'):
            self.verify()
        (self.bundle / 'live/Test/unexpected/plan.json').unlink()
        audit = self.load('live/audit.json')
        audit['decisions'][0]['prompt'] = '../reference.json'
        self.write('live/audit.json', audit)
        with self.assertRaisesRegex(ValueError, 'Invalid evidence path'):
            self.verify()


if __name__ == '__main__':
    unittest.main()
