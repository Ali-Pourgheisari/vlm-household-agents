"""Explicit training-only functional equality; strict physical replay is unchanged.

Raw snapshots, exact input hashes and response/action evidence remain retained by
the caller. This helper never executes a simulator or approves training targets.
It permits only unique receptacle-content ID permutations and derived perobject
bounding-box differences of at most one micrometre. Root object/agent transforms,
view, distances, task/action state and every other reported field remain exact.
"""
import copy
import json
import re

from coffee_replay_state import (SCHEMA, NONPHYSICAL_METADATA_FIELDS,
                                 compare_snapshots, snapshot_hash, validate_snapshot)


METERS_ABSOLUTE_TOLERANCE = 1e-6
_METERS_PATHS = (
    r'^/metadata/objects/[0-9]+/(axisAlignedBoundingBox|objectOrientedBoundingBox)/(center|size)/(x|y|z)$',
    r'^/metadata/objects/[0-9]+/(axisAlignedBoundingBox|objectOrientedBoundingBox)/cornerPoints/[0-7]/[0-2]$',
)
NORMALIZATION_CONTRACT = {
    'schema': 'coffee-functional-replay-v1',
    'scope': 'Training-only fixed-response replay; not exact-state or benchmark equivalence',
    'physical_snapshot_schema': SCHEMA,
    'excluded_metadata_fields': list(NONPHYSICAL_METADATA_FIELDS),
    'unordered_membership_path': '/metadata/objects/*/receptacleObjectIds',
    'unordered_membership_rule': 'Only unique nonempty string IDs; null remains null',
    'preserved_order': ['objects', 'inventoryObjects', 'parentReceptacles',
                        'all other arrays including bounding-box corners'],
    'meters_absolute_tolerance': METERS_ABSOLUTE_TOLERANCE,
    'meters_path_patterns': list(_METERS_PATHS),
    'always_exact_geometry': ['object root position/rotation', 'agent position/rotation',
                              'cameraPosition', 'cameraHorizon', 'distance', 'sceneBounds'],
    'numeric_type_rule': 'JSON numeric types must match, even on geometry paths',
    'all_other_fields': 'Exact JSON structure, types and values; unknown fields included',
    'images': 'No pixel gate; original-input integrity and cross-run diagnostics handled separately',
}
_METERS = tuple(re.compile(pattern) for pattern in _METERS_PATHS)


def _dump(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
                      allow_nan=False)


def _geometry_contract(path):
    if any(pattern.fullmatch(path) for pattern in _METERS):
        return METERS_ABSOLUTE_TOLERANCE, 'meters'
    return None


def _canonical_physical(snapshot):
    validate_snapshot(snapshot)
    value = copy.deepcopy({key: snapshot[key] for key in
                           ('schema', 'metadata', 'audit_state', 'excluded_metadata_fields')})
    original_contents = {}
    for index, obj in enumerate(value['metadata']['objects']):
        if 'receptacleObjectIds' not in obj or obj['receptacleObjectIds'] is None:
            continue
        contents = obj['receptacleObjectIds']
        if (not isinstance(contents, list)
                or not all(type(identity) is str and identity for identity in contents)
                or len(contents) != len(set(contents))):
            raise ValueError(f'Functional replay requires unique nonempty string content IDs '
                             f'at /metadata/objects/{index}/receptacleObjectIds')
        path = f'/metadata/objects/{index}/receptacleObjectIds'
        original_contents[path] = copy.deepcopy(contents)
        obj['receptacleObjectIds'] = sorted(contents)
    return value, original_contents


def compare_functional_snapshots(left, right, max_differences=100):
    """Return exact raw hashes, explicit tolerated deltas, and remaining failures."""
    if type(max_differences) is not int or max_differences < 0:
        raise ValueError('max_differences must be a nonnegative integer')
    left_canonical, left_contents = _canonical_physical(left)
    right_canonical, right_contents = _canonical_physical(right)
    strict = compare_snapshots(left, right, max_differences=0)
    differences, tolerated, normalizations = [], [], []
    failure_count, tolerated_count, normalization_count = 0, 0, 0
    for path in sorted(left_contents.keys() & right_contents.keys()):
        a, b = left_contents[path], right_contents[path]
        if a != b and sorted(a) == sorted(b):
            normalization_count += 1
            if len(normalizations) < max_differences:
                normalizations.append(dict(path=path, kind='receptacle_content_id_permutation',
                                           left=a, right=b, canonical=sorted(a)))

    def fail(path, a, b, left_present=True, right_present=True):
        nonlocal failure_count
        failure_count += 1
        if len(differences) < max_differences:
            differences.append(dict(path=path or '/', left_present=left_present,
                                    right_present=right_present,
                                    left=copy.deepcopy(a), right=copy.deepcopy(b)))

    def walk(a, b, path):
        nonlocal tolerated_count
        if type(a) is not type(b):
            fail(path, a, b)
        elif isinstance(a, dict):
            for key in sorted(set(a) | set(b)):
                escaped = key.replace('~', '~0').replace('/', '~1')
                child = f'{path}/{escaped}'
                if key not in a:
                    fail(child, None, b[key], left_present=False)
                elif key not in b:
                    fail(child, a[key], None, right_present=False)
                else:
                    walk(a[key], b[key], child)
        elif isinstance(a, list):
            for index in range(max(len(a), len(b))):
                child = f'{path}/{index}'
                if index >= len(a):
                    fail(child, None, b[index], left_present=False)
                elif index >= len(b):
                    fail(child, a[index], None, right_present=False)
                else:
                    walk(a[index], b[index], child)
        elif _dump(a) != _dump(b):
            contract = _geometry_contract(path) if type(a) in (int, float) else None
            if contract is not None and abs(a - b) <= contract[0]:
                tolerated_count += 1
                if len(tolerated) < max_differences:
                    tolerated.append(dict(path=path, kind='bounded_geometry_difference',
                                          left=a, right=b, absolute_difference=abs(a - b),
                                          absolute_tolerance=contract[0], unit=contract[1]))
            else:
                fail(path, a, b)

    walk(left_canonical, right_canonical, '')
    return dict(functional_equal=failure_count == 0,
                strict_physical_equal=strict['physical_equal'],
                strict_difference_count=strict['difference_count'],
                left_sha256=snapshot_hash(left), right_sha256=snapshot_hash(right),
                difference_count=failure_count, differences=differences,
                tolerated_difference_count=tolerated_count, tolerated_differences=tolerated,
                normalization_count=normalization_count, normalizations=normalizations,
                truncated=(failure_count > len(differences) or tolerated_count > len(tolerated)
                           or normalization_count > len(normalizations)),
                normalization_contract=copy.deepcopy(NORMALIZATION_CONTRACT))


def require_functional_snapshots(left, right):
    """Return the complete comparison report, or reject an unpermitted difference."""
    report = compare_functional_snapshots(left, right)
    if not report['functional_equal']:
        raise ValueError(f'Independent functional state differs at '
                         f'{report["differences"][0]["path"]}; '
                         f'{report["difference_count"]} unpermitted differences')
    return report
