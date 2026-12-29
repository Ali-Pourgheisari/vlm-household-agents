"""Exact simulator-state evidence for an explicitly versioned response-tape audit.

This is teacher/audit-only evidence, never student prompt content. It does not
execute simulator calls, restore a state, select actions, or approve a recording.
The legacy image-exact tape protocol remains independent of this helper.

All JSON metadata is retained, including every object property and transform.
Only ``sequenceId`` and ``currentTime`` are separated as request/elapsed-clock
bookkeeping: their values are retained for diagnostics, with exclusions named
explicitly in the snapshot. Fresh controlled startup evidence found these clocks
can differ while every other reported field matches; clock differences are not
evidence that two rendered inputs are equivalent. No coordinate rounding, float
tolerance, property whitelist, object filtering, or hidden-state reconstruction
is used. Object and inventory order is preserved because the official engine
can select the first matching instance. Missing metadata fails closed.

Equal physical snapshots are evidence of equal *reported* simulator state;
they do not prove equal engine internals or explain different rendered pixels.
Cross-run images must be reported separately. Original recorded prompt/image
hashes still require their own exact integrity and real-inference checks.
"""
import copy
import hashlib
import json
import math
import re


SCHEMA = 'coffee-physical-state-v2'
NONPHYSICAL_METADATA_FIELDS = ('sequenceId', 'currentTime')
_LEGACY_OBJECT_FIELDS = (
    'name', 'objectType', 'isDirty', 'isFilledWithLiquid', 'fillLiquid',
    'isPickedUp', 'parentReceptacles', 'isToggled', 'isOpen', 'visible',
)
_AGENT_FIELDS = ('position', 'rotation', 'cameraHorizon', 'isStanding')


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _json_value(value, path='$'):
    """Reject non-JSON, nonfinite, and aliased mutable simulator values."""
    if value is None or type(value) in (str, bool, int):
        return
    if type(value) is float:
        _require(math.isfinite(value), f'Nonfinite physical value at {path}')
        return
    if type(value) is list:
        for index, item in enumerate(value):
            _json_value(item, f'{path}/{index}')
        return
    if type(value) is dict:
        _require(all(type(key) is str for key in value), f'Non-string key at {path}')
        for key, item in value.items():
            _json_value(item, f'{path}/{key}')
        return
    raise ValueError(f'Non-JSON physical value at {path}: {type(value).__name__}')


def _plain_containers(value):
    """Use JSON's underlying strings for simulator dicts and str-enum goals."""
    if isinstance(value, dict):
        return {(str.__str__(key) if isinstance(key, str) else key): _plain_containers(item)
                for key, item in value.items()}
    if isinstance(value, list):
        return [_plain_containers(item) for item in value]
    if isinstance(value, str):
        return str.__str__(value)
    return copy.deepcopy(value)


def _vector(value, path):
    _require(isinstance(value, dict) and all(axis in value for axis in ('x', 'y', 'z')),
             f'Missing complete transform at {path}')
    _require(all(type(value[axis]) in (int, float) for axis in ('x', 'y', 'z')),
             f'Invalid transform at {path}')


def validate_snapshot(value):
    """Fail closed when required full-state evidence is missing or inconsistent."""
    _json_value(value)
    _require(isinstance(value, dict) and value.get('schema') == SCHEMA,
             'Missing versioned physical-state evidence')
    _require(set(value) == {'schema', 'metadata', 'audit_state', 'event_bookkeeping',
                           'excluded_metadata_fields'},
             'Unexpected physical-state envelope')
    metadata, audit = value['metadata'], value['audit_state']
    _require(isinstance(metadata, dict) and isinstance(audit, dict),
             'Missing metadata or legacy goal/state audit')
    _require(value['excluded_metadata_fields'] == list(NONPHYSICAL_METADATA_FIELDS)
             and not any(field in metadata for field in NONPHYSICAL_METADATA_FIELDS)
             and isinstance(value['event_bookkeeping'], dict)
             and set(value['event_bookkeeping']).issubset(NONPHYSICAL_METADATA_FIELDS),
             'Only declared sequenceId/currentTime may be separated from physical metadata')
    agent = metadata.get('agent')
    _require(isinstance(agent, dict) and all(field in agent for field in _AGENT_FIELDS),
             'Missing complete agent pose')
    _vector(agent['position'], 'agent/position')
    _vector(agent['rotation'], 'agent/rotation')
    _require(type(agent['cameraHorizon']) in (int, float)
             and type(agent['isStanding']) is bool, 'Invalid agent view/standing state')
    objects, inventory = metadata.get('objects'), metadata.get('inventoryObjects')
    _require(isinstance(objects, list) and bool(objects) and isinstance(inventory, list),
             'Missing full object or inventory metadata')
    identities = []
    for index, obj in enumerate(objects):
        _require(isinstance(obj, dict) and all(isinstance(obj.get(field), str) and obj[field]
                 for field in ('objectId', 'name', 'objectType')),
                 f'Missing object identity at {index}')
        _vector(obj.get('position'), f'objects/{index}/position')
        _vector(obj.get('rotation'), f'objects/{index}/rotation')
        identities.append(obj['objectId'])
    _require(len(set(identities)) == len(identities), 'Duplicate physical object identities')
    _require(all(isinstance(obj, dict) and obj.get('objectId') in identities for obj in inventory),
             'Inventory identity absent from full object metadata')
    _require(isinstance(audit.get('goals'), dict), 'Missing original evaluated goal summary')
    _require(_dump(audit.get('agent')) == _dump(agent)
             and _dump(audit.get('inventory')) == _dump(inventory),
             'Full metadata and legacy agent/inventory audit disagree')
    projected = [{field: obj.get(field) for field in _LEGACY_OBJECT_FIELDS} for obj in objects]
    _require(_dump(audit.get('objects')) == _dump(projected),
             'Full metadata and legacy physical object audit disagree')
    return value


def snapshot_metadata(metadata, audit_state):
    """Pure capture from full controller metadata and verify_coffee_teacher.state."""
    _require(isinstance(metadata, dict), 'Full controller metadata is required')
    captured = _plain_containers(metadata)
    bookkeeping = {}
    for field in NONPHYSICAL_METADATA_FIELDS:
        if field in captured:
            bookkeeping[field] = captured.pop(field)
    value = dict(schema=SCHEMA, metadata=captured, audit_state=_plain_containers(audit_state),
                 event_bookkeeping=bookkeeping,
                 excluded_metadata_fields=list(NONPHYSICAL_METADATA_FIELDS))
    return validate_snapshot(value)


def physical_snapshot(scenario):
    """Read the current event without changing the engine or student interface."""
    from verify_coffee_teacher import state
    return snapshot_metadata(scenario.controller.last_event.metadata, state(scenario))


def _dump(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
                      allow_nan=False)


def _physical(value):
    validate_snapshot(value)
    return {key: value[key] for key in ('schema', 'metadata', 'audit_state',
                                      'excluded_metadata_fields')}


def snapshot_hash(value):
    """Hash exact reported state with explicit request/elapsed-clock exclusions."""
    return hashlib.sha256(_dump(_physical(value)).encode('utf-8')).hexdigest()


def _category(path):
    if path.startswith('/audit_state/goals'):
        return 'evaluated_goals'
    if '/agent/' in path or '/cameraPosition/' in path:
        return 'agent_pose_or_view'
    if '/inventoryObjects/' in path or '/inventory/' in path:
        return 'inventory'
    if '/objects/' in path:
        if re.search(r'/(position|rotation|axisAlignedBoundingBox|objectOrientedBoundingBox)(/|$)', path):
            return 'object_transform_or_bounds'
        if re.search(r'/(objectId|name|objectType)(/|$)', path):
            return 'object_identity'
        return 'object_property_or_capability'
    if any(f'/{field}' in path for field in ('lastAction', 'lastActionSuccess', 'errorMessage', 'actionReturn')):
        return 'engine_action_state'
    return 'other_reported_metadata'


def _escape(key):
    return str(key).replace('~', '~0').replace('/', '~1')


def compare_snapshots(left, right, max_differences=100):
    """Compare all reported physical fields exactly, with bounded path diagnostics."""
    _require(type(max_differences) is int and max_differences >= 0,
             'max_differences must be a nonnegative integer')
    left_physical, right_physical = _physical(left), _physical(right)
    differences, count = [], 0

    def add(path, a, b, left_present=True, right_present=True):
        nonlocal count
        count += 1
        if len(differences) < max_differences:
            differences.append(dict(path=path or '/', category=_category(path),
                                    left_present=left_present, right_present=right_present,
                                    left=copy.deepcopy(a), right=copy.deepcopy(b)))

    def walk(a, b, path):
        if type(a) is not type(b):
            add(path, a, b)
        elif isinstance(a, dict):
            for key in sorted(set(a) | set(b)):
                child = f'{path}/{_escape(key)}'
                if key not in a:
                    add(child, None, b[key], left_present=False)
                elif key not in b:
                    add(child, a[key], None, right_present=False)
                else:
                    walk(a[key], b[key], child)
        elif isinstance(a, list):
            for index in range(max(len(a), len(b))):
                child = f'{path}/{index}'
                if index >= len(a):
                    add(child, None, b[index], left_present=False)
                elif index >= len(b):
                    add(child, a[index], None, right_present=False)
                else:
                    walk(a[index], b[index], child)
        elif _dump(a) != _dump(b):
            add(path, a, b)

    walk(left_physical, right_physical, '')
    return dict(physical_equal=count == 0, left_sha256=snapshot_hash(left),
                right_sha256=snapshot_hash(right), difference_count=count,
                differences=differences, truncated=count > len(differences))


def require_equal_snapshots(left, right):
    report = compare_snapshots(left, right)
    if not report['physical_equal']:
        first = report['differences'][0]
        raise ValueError(f'Independent reported physical state differs at {first["path"]} '
                         f'({first["category"]}); {report["difference_count"]} differences')


def compare_image_hashes(left, right):
    """Separate diagnostic only: this does not accept or compare physical state."""
    _require(isinstance(left, list) and isinstance(right, list)
             and all(isinstance(item, str) and re.fullmatch(r'[0-9a-f]{64}', item)
                     for item in left + right), 'Expected ordered SHA256 image hash lists')
    indices = [index for index in range(max(len(left), len(right)))
               if index >= len(left) or index >= len(right) or left[index] != right[index]]
    return dict(image_hashes_equal=not indices, left_count=len(left), right_count=len(right),
                differing_indices=indices, acceptance_effect='diagnostic_only')
