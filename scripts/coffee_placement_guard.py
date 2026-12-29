"""Check real receptacle affordances before official placement selection.

This opt-in runtime patch leaves destination ordering, fallback, navigation,
execution and action accounting with AsgardBench. It never moves objects or
substitutes another destination for an explicit model action.
"""
from functools import wraps
from pathlib import Path

from coffee_training_common import write

SCHEMA = 'simulator-receptacle-affordance-v1'


def rejection(obj):
    if obj is None:
        return 'target object does not exist'
    if obj.get('receptacle') is not True:
        return 'target is not a receptacle in current simulator metadata'
    if obj.get('isPickedUp') is True:
        return 'target is currently held'
    return None


def install(scenario_class, audit_dir):
    """Install once per worker; return the receipts for the observer to retain."""
    if '_coffee_placement_guard' in scenario_class.__dict__:
        raise ValueError('Placement guard already installed in this worker')
    original_candidates = scenario_class.do_candidates
    original_compatible = scenario_class.is_compatible
    original_manual = scenario_class.can_do_manual_action
    from AsgardBench.constants import Action

    evidence = dict(schema=SCHEMA, candidate_batches=[], explicit_rejections=[])
    path = Path(audit_dir) / 'placement_guard.json'

    @wraps(original_compatible)
    def compatible(self, object_name, receptacle_name):
        obj = self.get_obj_by_name(receptacle_name, must_exist=False)
        return rejection(obj) is None and original_compatible(self, object_name, receptacle_name)

    @wraps(original_candidates)
    def candidates(self, candidate_objs, preferred_name, action_type, reasoning, flags, do_all):
        if action_type == Action.PUT:
            kept, rejected = [], []
            for obj in candidate_objs:
                # Read live metadata rather than trusting a cached type list.
                current = self.get_obj_by_name(obj['name'], must_exist=False)
                reason = rejection(current)
                if reason:
                    rejected.append(dict(name=obj['name'], reason=reason,
                        receptacle=current.get('receptacle') if current else None))
                else:
                    kept.append(obj)
            evidence['candidate_batches'].append(dict(
                held_object=self.holding_obj_name(),
                input_names=[obj['name'] for obj in candidate_objs],
                accepted_names=[obj['name'] for obj in kept], rejected=rejected))
            write(path, evidence)
            candidate_objs = kept
        return original_candidates(self, candidate_objs, preferred_name, action_type,
                                   reasoning, flags, do_all)

    @wraps(original_manual)
    def manual(self, action_type, object_name, reasoning, flags):
        # Preserve the official empty-hand error and all other preconditions.
        if action_type == Action.PUT and self.holding_obj_name() is not None:
            obj = self.get_obj_by_name(object_name, must_exist=False)
            reason = rejection(obj)
            if reason:
                from AsgardBench.objects import StepErrorType
                message = f'Cannot PUT in {object_name}: {reason}.'
                evidence['explicit_rejections'].append(dict(target=object_name, reason=message))
                write(path, evidence)
                return message, StepErrorType.UNDOABLE
        return original_manual(self, action_type, object_name, reasoning, flags)

    scenario_class.is_compatible = compatible
    scenario_class.do_candidates = candidates
    scenario_class.can_do_manual_action = manual
    scenario_class._coffee_placement_guard = SCHEMA
    write(path, evidence)
    return evidence
