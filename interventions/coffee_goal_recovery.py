"""Observed coffee priorities and truthful FIND results for an opt-in runtime.

No action is inserted, replaced, or selected here. Navigation, candidate
fallbacks, action counting, limits and final goal evaluation remain official.
Only visible/held coffee observations, executed actions and actual executor
feedback enter the prompt. Concrete executor identities stay in audit files.
"""
from functools import wraps
import json
from pathlib import Path

VARIANT = 'coffee-pending-goals-truthful-find-v1'


class GoalRecovery:
    def __init__(self):
        self.storage = False
        self.drink_step = None
        self.relocation = None
        self.navigation_failures = {}
        self.last_navigation = None

    def after_action(self, action, target, success, before, state, held_before, attempts, step):
        action = getattr(action, 'value', action)
        if state['coffee_consumed_step'] != self.drink_step:
            self.drink_step = state['coffee_consumed_step']
            self.storage = False
        mug = state['coffee_consumed_mug']
        if success is True and action == 'pickup' and mug in state['held_objects']:
            self.storage = False
        if success is True and action == 'put':
            if (state['post_drink_clean_verified'] and mug in before['held_objects']
                    and target in ('Cabinet', 'Drawer')):
                self.storage = True
            if len(held_before) == 1 and held_before[0].get('objectType') != 'Mug':
                self.relocation = dict(object_type=held_before[0].get('objectType', 'object'),
                                       destination=target, step=step)
        if action == 'find':
            failed = [a for a in attempts if a['action'] == 'find' and not a['visible_after']]
            if success is True:
                self.navigation_failures.pop(target, None)
                self.last_navigation = dict(target=target, exposed=True, count=0)
            elif failed:
                count = self.navigation_failures.get(target, 0) + 1
                self.navigation_failures[target] = count
                self.last_navigation = dict(target=target, exposed=False, count=count)

    def snapshot(self, state):
        done = dict(consume_coffee=state['coffee_consumed'],
                    clean_after_drinking=state['post_drink_clean_verified'],
                    store_washed_mug=self.storage)
        pending = [name for name, complete in done.items() if not complete]
        return dict(completed=done, pending=pending,
                    priority=pending[0] if pending else 'check_original_task_goals',
                    last_successful_relocation=self.relocation,
                    last_navigation=self.last_navigation)

    def block(self, state):
        value = self.snapshot(state)
        labels = dict(consume_coffee='consume coffee',
                      clean_after_drinking='wash the same mug after drinking',
                      store_washed_mug='store the washed mug')
        pending = '; '.join(labels[name] for name in value['pending']) or 'none recorded'
        lines = ['SECTION: UNFINISHED COFFEE GOALS', 'Still pending: ' + pending + '.',
                 'Current priority: ' + labels.get(value['priority'], 'check original task goals') + '.']
        if not state['coffee_consumed']:
            lines.append('Cleaning or storing a mug before drinking is preparation; coffee consumption remains unfinished. '
                         'Resolve the current mug/basin prerequisite, then return to preparing and consuming coffee.')
        else:
            lines.append('Coffee consumption was physically confirmed. Continue the remaining wash/storage goals.')
        lines.append('Handle other objects only as needed for a recorded obstruction to the pending goal. '
                     'Do not continue unrelated tidying while a coffee goal remains unfinished.')
        moved = self.relocation
        if moved:
            lines.append(f'A held {moved["object_type"]} was successfully placed in {moved["destination"]} '
                         f'at step {moved["step"]}. That placement already succeeded; '
                         'check a fresh obstruction before trying to move it again.')
        nav = self.last_navigation
        if nav and not nav['exposed']:
            lines.append(f'FIND {nav["target"]} did not expose a visible target '
                         f'({nav["count"]} unsuccessful navigation decisions). '
                         'Do not assume the target was found. Change the view/approach or address another relevant prerequisite; '
                         'repeating the same FIND/PICKUP pair is not progress.')
        lines.append('These observed facts do not override the original task completion checks. '
                     'Use available object TYPE names in Action targets.')
        return '\n'.join(lines)


def install(scenario_class, player_class, audit_dir):
    from AsgardBench.constants import Action
    from AsgardBench.objects import AgentCantDo, StepErrorType
    if '_coffee_goal_recovery' in scenario_class.__dict__:
        raise ValueError('Goal recovery is already installed')
    original_manual = scenario_class._do_manual_action
    original_init = player_class.__init__
    original_step = player_class.step
    audit_dir = Path(audit_dir)
    evidence = dict(variant=VARIANT, manual_attempts=[], decisions=[])

    def save():
        path = audit_dir / 'goal_recovery.json'
        temporary = path.with_suffix('.tmp')
        temporary.write_text(json.dumps(evidence, indent=2) + '\n')
        temporary.replace(path)

    @wraps(original_manual)
    def manual(self, action, object_name, reasoning, flags):
        if action not in (Action.FIND, Action.PICKUP):
            return original_manual(self, action, object_name, reasoning, flags)
        obj = self.get_obj_by_name(object_name, must_exist=False)
        row = dict(decision=getattr(self, '_coffee_goal_decision', None),
                   action=action.value, object_name=object_name,
                   object_type=obj.get('objectType') if obj else None,
                   visible_before=self.is_visible(object_name) if obj else False)
        try:
            result = original_manual(self, action, object_name, reasoning, flags)
            row['visible_after'] = self.is_visible(object_name) if obj else False
            if action == Action.FIND and not row['visible_after']:
                row['truthful_find_rejection'] = True
                raise AgentCantDo(f'FIND did not make {object_name} visible. '
                    'Navigation did not expose the requested target; choose a different view or approach.',
                    StepErrorType.UNDOABLE)
            row['returned_success'] = True
            return result
        except Exception as error:
            row.update(returned_success=False, error=str(error))
            raise
        finally:
            row.setdefault('visible_after', self.is_visible(object_name) if obj else False)
            evidence['manual_attempts'].append(row)
            save()

    @wraps(original_init)
    def initialize(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        if not hasattr(self, 'coffee_task_state'):
            raise ValueError('Goal recovery requires the verified observed-state runtime')
        self.coffee_goal_recovery = GoalRecovery()

    @wraps(original_step)
    def step(self, action, object_type):
        decision = len(self.plan.steps) + 1
        self.scenario._coffee_goal_decision = decision
        self.coffee_task_state.observe(self.scenario.controller.last_event.metadata, len(self.plan.steps))
        before = self.coffee_task_state.snapshot()
        held = self.scenario.controller.last_event.metadata.get('inventoryObjects', [])
        held = [dict(objectId=o.get('objectId'), objectType=o.get('objectType')) for o in held]
        start = len(evidence['manual_attempts'])
        result = original_step(self, action, object_type)
        state = self.coffee_task_state.snapshot()
        self.coffee_goal_recovery.after_action(action, object_type,
            self.plan.steps[-1].action_success, before, state, held,
            evidence['manual_attempts'][start:], len(self.plan.steps))
        evidence['decisions'].append(dict(decision=decision,
            action=getattr(action, 'value', action), target=object_type,
            success=self.plan.steps[-1].action_success,
            goal_recovery=self.coffee_goal_recovery.snapshot(state)))
        save()
        return result

    scenario_class._do_manual_action = manual
    scenario_class._coffee_goal_recovery = VARIANT
    player_class.__init__ = initialize
    player_class.step = step
    save()
    return evidence
