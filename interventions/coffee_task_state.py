"""Observation-only coffee context for a separately labeled inference arm.

Only visible objects and the agent's inventory are inspected. No goal flags,
plans, locations, teacher labels, or future actions enter this state. Historical
facts are physical transitions around successfully executed actions, not inferred
progress. A post-drink clean fact means a successful CLEAN of that same observed
mug followed by an observed clean result; flowing water may have cleaned it
before CLEAN. This module never executes, replaces, or rejects an action.
"""

from copy import deepcopy


_TRACKED = frozenset({'Mug', 'CoffeeMachine', 'Faucet', 'SinkBasin', 'Cabinet',
                      'DishSponge'})
_FIELDS = ('isDirty', 'isFilledWithLiquid', 'fillLiquid', 'isToggled', 'isOpen')


def _action_name(action):
    value = getattr(action, 'value', action)
    return value.lower() if isinstance(value, str) else ''


def _target_name(target):
    value = getattr(target, 'value', target)
    return value if isinstance(value, str) else ''


def _bool(value):
    return value if isinstance(value, bool) else None


def _liquid(obj):
    filled = _bool(obj.get('isFilledWithLiquid'))
    if filled is False:
        return 'empty'
    if filled is None:
        return 'unknown'
    liquid = obj.get('fillLiquid')
    return liquid.lower() if isinstance(liquid, str) and liquid.lower() in {
        'coffee', 'water'} else 'filled (liquid unknown)'


def _observation(metadata):
    """Return whitelisted current observations, without reading hidden state."""
    if not isinstance(metadata, dict):
        return {}, False, None
    inventory = metadata.get('inventoryObjects')
    inventory_known = isinstance(inventory, list)
    held_ids = {row.get('objectId') for row in inventory
                if isinstance(row, dict) and isinstance(row.get('objectId'), str)
                } if inventory_known else set()
    observed = {}
    objects = metadata.get('objects')
    for row in objects if isinstance(objects, list) else []:
        if not isinstance(row, dict):
            continue
        visible = row.get('visible') is True
        key = row.get('objectId')
        held = (key in held_ids if inventory_known
                else row.get('isPickedUp') is True)
        if not visible and not held:
            continue
        kind = row.get('objectType')
        if kind not in _TRACKED or not isinstance(key, str) or not key:
            continue
        observed[key] = dict(object_type=kind, visible=visible, held=held,
                             **{field: row.get(field) for field in _FIELDS})
    # Inventory entries may have an identity/type but no matching object row.
    # Their physical properties remain unknown; they cannot prove transitions.
    if inventory_known:
        for row in inventory:
            if not isinstance(row, dict):
                continue
            key, kind = row.get('objectId'), row.get('objectType')
            if (isinstance(key, str) and key and key not in observed
                    and kind in _TRACKED):
                observed[key] = dict(object_type=kind, visible=False, held=True,
                                     **{field: None for field in _FIELDS})
    return observed, inventory_known, len(inventory) if inventory_known else None


class CoffeeTaskState:
    """Episode-local observed facts; construct a fresh instance per episode.

    ``step`` is the number of completed official decisions. Call ``observe`` at
    episode start (step 0), ``before_action`` immediately before dispatch, and
    ``after_action`` immediately after the recorded result. ``block`` refreshes
    observations before rendering. ``snapshot`` is JSON-safe audit evidence.
    """

    def __init__(self):
        self._step = 0
        self._seen = {}
        self._counts = {}
        self._inventory_known = False
        self._inventory_count = None
        self._pending = None
        self._drink = None
        self._wash = None
        self._events = []
        self._last_action = None

    def observe(self, metadata, step):
        if (not isinstance(step, int) or isinstance(step, bool) or step < self._step):
            raise ValueError('Observation step must be a nondecreasing integer')
        self._step = step
        observed, self._inventory_known, self._inventory_count = _observation(metadata)
        for entry in self._seen.values():
            entry['current'] = False
        for key, fields in observed.items():
            old = self._seen.get(key)
            if old:
                alias = old['object']
            else:
                kind = fields['object_type']
                self._counts[kind] = self._counts.get(kind, 0) + 1
                alias = f'{kind}#{self._counts[kind]}'
            # Missing fields overwrite prior observations with unknown rather
            # than silently carrying old values into a current observation.
            self._seen[key] = dict(fields, object=alias, current=True,
                                   last_seen_step=step)
        return self.snapshot()

    def before_action(self, action, target, metadata):
        self.observe(metadata, self._step)
        observed, _, _ = _observation(metadata)
        self._pending = dict(action=_action_name(action), target=_target_name(target),
                             observed_step=self._step, objects=deepcopy(observed))

    @staticmethod
    def _matches_mug(target, key):
        return target.lower() == 'mug' or target == key

    def after_action(self, action, target, success, metadata, step):
        pending, self._pending = self._pending, None
        self.observe(metadata, step)
        action, target = _action_name(action), _target_name(target)
        self._last_action = dict(action=action, success=_bool(success), step=step,
                                 phase_changed=False)
        if (success is not True or pending is None
                or pending['action'] != action or pending['target'] != target
                or step <= pending['observed_step']):
            return self.snapshot()
        before = pending['objects']
        after, _, _ = _observation(metadata)
        if action == 'drink':
            candidates = [(key, obj) for key, obj in before.items()
                          if obj['object_type'] == 'Mug' and obj['held']
                          and self._matches_mug(target, key)]
            # Never guess which of multiple possible held mugs was acted on.
            if len(candidates) == 1:
                key, obj = candidates[0]
                new = after.get(key)
                if (_liquid(obj) == 'coffee' and new is not None
                        and _liquid(new) == 'empty'):
                    self._drink = dict(key=key, object=self._seen[key]['object'],
                                       step=step)
                    self._wash = None
                    self._record('coffee_consumed', self._drink)
        elif action == 'clean' and self._drink is not None:
            key = self._drink['key']
            old, new = before.get(key), after.get(key)
            candidates = [mug_key for mug_key, obj in before.items()
                          if obj['object_type'] == 'Mug'
                          and self._matches_mug(target, mug_key)]
            if (step > self._drink['step'] and self._matches_mug(target, key)
                    and candidates == [key]
                    and old is not None and new is not None
                    and new.get('isDirty') is False):
                self._wash = dict(key=key, object=self._drink['object'], step=step)
                # Flowing water can clean a mug before the explicit CLEAN.
                # This proves a successful post-drink CLEAN with a clean
                # result, not that CLEAN itself caused a dirty->clean change.
                self._record('post_drink_clean_verified', self._wash)
        return self.snapshot()

    def _record(self, event, evidence):
        self._events.append(dict(event=event, object=evidence['object'],
                                 step=evidence['step']))
        self._last_action['phase_changed'] = True

    def snapshot(self):
        """Return independent JSON-safe observations, without raw object IDs."""
        objects = []
        for obj in self._seen.values():
            objects.append(dict(object=obj['object'], object_type=obj['object_type'],
                current=obj['current'], last_seen_step=obj['last_seen_step'],
                visible=obj['visible'], held=obj['held'],
                dirty=_bool(obj.get('isDirty')), liquid=_liquid(obj),
                toggled=_bool(obj.get('isToggled')), opened=_bool(obj.get('isOpen'))))
        objects.sort(key=lambda obj: (obj['object_type'], obj['object']))
        held = [obj['object'] for obj in objects if obj['current'] and obj['held']]
        return dict(step=self._step, objects=objects,
            inventory_known=self._inventory_known, held_objects=held,
            other_held_object_count=(max(0, self._inventory_count - len(held))
                                     if self._inventory_known else None),
            coffee_consumed=self._drink is not None,
            coffee_consumed_step=self._drink['step'] if self._drink else None,
            coffee_consumed_mug=self._drink['object'] if self._drink else None,
            post_drink_clean_verified=self._wash is not None,
            post_drink_clean_verified_step=self._wash['step'] if self._wash else None,
            last_action=deepcopy(self._last_action), phase_events=deepcopy(self._events))

    def block(self, metadata, step):
        state = self.observe(metadata, step)
        lines = ['SECTION: OBSERVED COFFEE STATE']
        held = ', '.join(state['held_objects'])
        if state['inventory_known']:
            if state['other_held_object_count']:
                held = ', '.join(filter(None, (held, 'untracked object')))
            lines.append('Holding: ' + (held or 'nothing'))
        else:
            lines.append('Holding: ' + (held + '; remaining inventory unknown'
                                        if held else 'unknown'))
        for obj in state['objects']:
            facts = []
            if obj['object_type'] == 'Mug':
                facts.extend(['dirty' if obj['dirty'] is True else
                              'clean' if obj['dirty'] is False else 'cleanliness unknown',
                              obj['liquid']])
            if obj['object_type'] in {'CoffeeMachine', 'Faucet'}:
                facts.append('on' if obj['toggled'] is True else
                             'off' if obj['toggled'] is False else 'toggle state unknown')
            if obj['object_type'] == 'Cabinet':
                facts.append('open' if obj['opened'] is True else
                             'closed' if obj['opened'] is False else 'open state unknown')
            if obj['current']:
                source = ', '.join(label for label, yes in
                                   [('held', obj['held']), ('visible', obj['visible'])] if yes)
                lines.append(f'{obj["object"]} [{source}, now]: ' +
                             (', '.join(facts) or 'observed'))
            else:
                lines.append(f'{obj["object"]} [last seen step {obj["last_seen_step"]}; '
                             'current state unknown]: ' +
                             (', '.join(facts) or 'observed') + ' (then)')
        consumed = (f'yes ({state["coffee_consumed_mug"]}, step '
                    f'{state["coffee_consumed_step"]})' if state['coffee_consumed']
                    else 'not observed')
        washed = (f'yes (step {state["post_drink_clean_verified_step"]})'
                  if state['post_drink_clean_verified'] else 'not observed')
        lines.extend(['Confirmed coffee consumption: ' + consumed,
                      'Post-drink clean verified: ' + washed,
                      'Dependencies: an empty mug needs coffee preparation before drinking; '
                      'a dirty mug needs cleaning before brewing. Washing before coffee '
                      'consumption is preparation. Final cleaning follows confirmed '
                      'coffee drinking; final storage follows post-drink cleaning. '
                      'Failed actions do not advance these '
                      'phase facts. These facts alone do not certify task completion.',
                      'Use AVAILABLE OBJECTS type names for Action targets; observation '
                      'labels such as Mug#1 are not action targets.'])
        return '\n'.join(lines)
