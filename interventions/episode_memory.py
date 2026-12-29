"""Episode-scoped observed locations and an explicit coffee-task progress profile.

Object records use visible/held metadata and confirmed placements, never unseen
object coordinates. Navigation reuses the official teleport primitive. Final
goal outcomes are privileged benchmark feedback, explicitly kept separate from
observed object records. No model-written memory can complete a requirement.
"""
import copy
import json


def value(item):
    return getattr(item, 'value', item)


def capture_pose(scenario):
    pose = scenario.get_agent_pose()
    if pose is None:
        return None
    pose = copy.deepcopy(pose.to_dict() if hasattr(pose, 'to_dict') else pose)
    # Official Pose serialization and agent_teleport use different key names.
    pose['standing'] = pose.get('standing', pose.get('isStanding', True))
    return pose


class EpisodeMemory:
    def __init__(self, scene, task_name, description):
        self.scene, self.task_name = scene, task_name
        self.coffee_profile = task_name.startswith('coffee__') and 'coffee' in description.lower()
        self.objects = {}
        self.events = []
        self.brewed = False
        self.drink = None
        self.cleaned_after_drink = False
        self.before = {}
        self.before_held = []

    def observe(self, scenario, step):
        metadata = scenario.controller.last_event.metadata
        held = {o['objectId'] for o in metadata.get('inventoryObjects', [])}
        visible = [o for o in metadata.get('objects', []) if o.get('visible') or o.get('objectId') in held]
        known_names = {o['objectId']: o['name'] for o in visible}
        known_names.update({k: o['name'] for k, o in self.objects.items()})
        pose = capture_pose(scenario)
        for obj in visible:
            key = obj['objectId']
            old = self.objects.get(key, {})
            position = copy.deepcopy(obj.get('position'))
            in_hand = key in held
            parents = list(obj.get('parentReceptacles') or [])
            moved = bool(old) and (old.get('position') != position
                or old.get('held') != in_hand or old.get('parent_ids') != parents)
            viewpoints = {} if moved else copy.deepcopy(old.get('viewpoints', {}))
            entry = dict(old, object_id=key, name=obj['name'], object_type=obj['objectType'],
                position=position, held=in_hand, parent_ids=parents,
                containers=[known_names.get(p, 'unidentified container') for p in parents],
                last_seen_step=step, source='visible_or_held_metadata', viewpoints=viewpoints)
            for state in ('isDirty', 'isFilledWithLiquid', 'fillLiquid', 'isToggled', 'isOpen'):
                if state in obj:
                    entry[state] = obj[state]
            # A visible object's pose can be tried for FIND, but is not proof
            # that PICKUP/PUT is possible from that position.
            if obj.get('visible') and not in_hand and pose is not None:
                entry['viewpoints']['find'] = copy.deepcopy(pose)
            self.objects[key] = entry
            if self.coffee_profile and obj['objectType'] == 'Mug':
                if obj.get('isFilledWithLiquid') is True and obj.get('fillLiquid') == 'coffee':
                    self.brewed = True
                if self.drink and self.drink['object_id'] == key:
                    if obj.get('isDirty') is True:
                        self.cleaned_after_drink = False
                    elif obj.get('isDirty') is False and step > self.drink['step']:
                        self.cleaned_after_drink = True

    def before_action(self, scenario):
        self.before = copy.deepcopy(self.objects)
        self.before_held = [o['objectId'] for o in scenario.controller.last_event.metadata.get('inventoryObjects', [])]

    def after_action(self, player):
        scenario, step = player.scenario, player.plan.steps[-1]
        number = len(player.plan.steps)
        action = value(step.action)
        name = player.last_object_name_dict.get(step.object)
        if step.action_success is True:
            # A successful placement is evidence even if the deposited object
            # is subsequently occluded. Never retain its old viewpoint.
            if action == 'put' and name:
                for key in self.before_held:
                    if key in self.objects:
                        self.objects[key].update(held=False, position=None, parent_ids=[],
                            containers=[name], viewpoints={}, source='successful_put', updated_step=number)
            if action == 'pickup' and name:
                for entry in self.objects.values():
                    if entry['name'] == name:
                        entry.update(held=True, position=None, containers=[], parent_ids=[], viewpoints={})
            if action == 'drink':
                candidates = [o for k, o in self.before.items()
                    if k in self.before_held and o['object_type'] == step.object
                    and o.get('isFilledWithLiquid') is True and o.get('fillLiquid') == 'coffee']
                if self.coffee_profile and len(candidates) == 1:
                    self.brewed = True
                    self.drink = {'object_id': candidates[0]['object_id'], 'step': number,
                                  'source': 'successful_DRINK_with_observed_coffee_in_held_mug'}
                    self.cleaned_after_drink = False
        self.observe(scenario, number)
        if step.action_success is True and name and action not in ('pickup', 'drink', 'invalid_response'):
            for entry in self.objects.values():
                if (entry['name'] == name and not entry['held']
                        and entry['last_seen_step'] == number and scenario.is_visible(name)):
                    entry['viewpoints'][action] = capture_pose(scenario)

    def preferred_name(self, object_type):
        candidates = [o for o in self.objects.values()
            if o['object_type'] == object_type and not o['held'] and o['viewpoints']]
        return max(candidates, key=lambda o: o['last_seen_step'])['name'] if candidates else None

    def try_viewpoint(self, scenario, name):
        entry = next((o for o in self.objects.values() if o['name'] == name), None)
        if not entry or entry['held'] or not entry['viewpoints'] or scenario.is_visible(name):
            return False
        # Prefer an actual successful placement/interaction pose over a sighting.
        poses = entry['viewpoints']
        pose = poses.get('put') or poses.get('clean') or poses.get('toggle_on') or poses.get('find')
        if pose is None:
            return False
        before = capture_pose(scenario)
        arrived = bool(scenario.agent_teleport(copy.deepcopy(pose), name))
        visible = bool(scenario.is_visible(name))
        reachable = bool(scenario.within_interaction_range(name, scenario.distance_to_object(name))) if visible else False
        usable = arrived and visible and reachable
        self.events.append(dict(target=name, source='episode_viewpoint', remembered_step=entry['last_seen_step'],
            before_pose=before, requested_pose=pose, after_pose=capture_pose(scenario),
            teleport_succeeded=arrived, target_visible=visible, within_interaction_range=reachable,
            reused=usable, fallback_to_official_find=not usable))
        if not usable:
            entry['viewpoints'] = {}
        return usable

    def progress(self, scenario):
        goal = scenario.raw_plan.goal.to_dict()
        requirements = []
        for kind in ('state_goals', 'location_goals', 'put_away_goals', 'contents_goals'):
            for item in goal.get(kind, []):
                requirements.append(dict(kind=kind, **item))
        official_ready = bool(requirements or goal.get('action_goals')) and all(
            r.get('outcome') == 'success' for r in requirements) and all(goal.get('action_goals', {}).values())
        stages = {}
        if self.coffee_profile:
            stored = any(r.get('object_type') == 'Mug' and r.get('outcome') == 'success'
                for r in goal.get('put_away_goals', []))
            stages = {'Prepare coffee': self.brewed, 'Drink coffee': self.drink is not None,
                      'Wash mug after drinking': bool(self.drink) and self.cleaned_after_drink,
                      'Store clean mug': bool(self.drink) and self.cleaned_after_drink and stored}
        pending = [k for k, done in stages.items() if not done]
        pending.extend(f"{r.get('object_type', r.get('container_type'))}: {r.get('state', r['kind'])}={r.get('value', 'required')}"
                       for r in requirements if r.get('outcome') != 'success')
        return dict(profile='coffee_prepare_drink_wash_store' if self.coffee_profile else 'official_goal_checklist',
            stages=stages, drink_evidence=self.drink, official_requirements=requirements,
            official_action_goals=goal.get('action_goals', {}), pending=pending,
            next_requirement=pending[0] if pending else 'Verify all final conditions',
            completion_ready=official_ready and all(stages.values()))

    def snapshot(self, scenario, step):
        return dict(scene=self.scene, task_name=self.task_name, step=step,
            objects=copy.deepcopy(self.objects), navigation_events=copy.deepcopy(self.events),
            progress=self.progress(scenario))

    def block(self, scenario, step):
        known = []
        # Keep the prompt bounded. Full records, including poses, are saved.
        relevant = {'Mug', 'SinkBasin', 'Faucet', 'CoffeeMachine', 'Cabinet', 'DishSponge', 'CounterTop'}
        records = sorted(self.objects.values(), key=lambda o: o['last_seen_step'], reverse=True)
        for obj in [o for o in records if o['object_type'] in relevant][:16]:
            location = 'held' if obj['held'] else ', '.join(obj['containers']) or 'last observed location recorded'
            state = ', '.join(f'{key}={obj[key]}' for key in ('isDirty', 'isFilledWithLiquid', 'fillLiquid', 'isToggled', 'isOpen') if key in obj)
            known.append(f'- {obj["name"]}: {location}; {state}; confirmed at step {obj["last_seen_step"]}; reusable viewpoint={bool(obj["viewpoints"])}')
        progress = self.progress(scenario)
        lines = ['SECTION: OBSERVED OBJECT MEMORY', *known,
            'Remembered locations are not proof of current visibility. FIND reuses a known viewpoint when possible and verifies it.',
            'SECTION: VERIFIED TASK PROGRESS']
        lines.extend(f'- {name}: {"complete" if done else "INCOMPLETE"}' for name, done in progress['stages'].items())
        lines.append('Remaining final conditions: ' + '; '.join(progress['pending']))
        lines.append('Next unfinished requirement: ' + progress['next_requirement'])
        lines.append('Satisfy this requirement or its necessary preconditions before advancing. A failed attempt does not complete it. Washing before drinking does not count as washing afterward. Turn off Faucet and CoffeeMachine before finishing. Use exact AVAILABLE OBJECTS names and the required Action line.')
        return '\n\n' + '\n'.join(lines)


def save_memory(memory, player, path):
    path.write_text(json.dumps(memory.snapshot(player.scenario, len(player.plan.steps)), indent=2) + '\n')
