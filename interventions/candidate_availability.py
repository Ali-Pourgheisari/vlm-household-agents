"""Episode-local target exclusions learned only from explicit executor feedback."""


class CandidateAvailability:
    def __init__(self, vocabulary):
        self.vocabulary = tuple(vocabulary)
        self.blocked = {}
        self.events = []

    def observe(self, metadata, decision):
        objects = metadata.get('objects') or []
        inventory = metadata.get('inventoryObjects') or []
        held_ids = {o.get('objectId') for o in inventory if o.get('objectId') is not None}
        known_types = {o.get('objectType') for o in inventory if o.get('objectType')}
        known_types.update(o.get('objectType') for o in objects
                           if o.get('visible') is True or o.get('objectId') in held_ids)
        for name in list(self.blocked):
            if name in known_types:
                self.events.append(dict(event='restored', object_type=name, decision=decision,
                                        evidence='currently visible or held candidate'))
                del self.blocked[name]

    def after_action(self, action, target, error, decision):
        # FIND has no compatibility/receptacle filtering. Do not generalize a
        # failed manipulation or a differently scoped specifier into absence.
        action = getattr(action, 'value', action)
        message = getattr(error, 'error_msg', error)
        if action != 'find' or target not in self.vocabulary or not isinstance(message, str):
            return
        expected = f'No candidate objects for action find with specifier Types: {target}'
        if message != expected:
            return
        if target not in self.blocked:
            self.blocked[target] = dict(decision=decision, error=message)
            self.events.append(dict(event='excluded', object_type=target, decision=decision,
                                    evidence=message))

    def allowed_types(self):
        return [name for name in self.vocabulary if name not in self.blocked]

    def snapshot(self):
        return dict(variant='explicit-find-availability-v1',
                    master_vocabulary=list(self.vocabulary), allowed_types=self.allowed_types(),
                    blocked={k:dict(v) for k,v in self.blocked.items()},
                    events=[dict(event) for event in self.events])
