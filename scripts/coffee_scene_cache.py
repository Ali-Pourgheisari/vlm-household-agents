#!/usr/bin/env python3
"""Provision an absent scene from audited simulator metadata; never change old scenes."""
import argparse
import ast
import copy
import json
import os
from pathlib import Path
import sys

from coffee_training_common import now, read, sha, write

CACHE = 'AsgardBench/Data/item_cache.json'
SCHEMA = 'coffee-scene-cache-extension-v1'


def build_extension(base, metadata, scene, sliced_types):
    if (set(base) != {'names', 'types'} or scene in base['names'] or scene in base['types']):
        raise ValueError('Only a wholly absent scene may be provisioned')
    if (metadata.get('sceneName') not in (scene, scene + '_physics')
            or metadata.get('lastActionSuccess') is not True):
        raise ValueError('Cache probe must be a successful initialization of the declared scene')
    objects = metadata.get('objects')
    if not isinstance(objects, list) or not objects:
        raise ValueError('Cache probe must retain actual object metadata')
    names, types, identities = [], set(), set()
    for obj in objects:
        name, kind, identity = (obj.get(k) for k in ('name', 'objectType', 'objectId'))
        if (not all(isinstance(v, str) and v for v in (name, kind, identity))
                or not name.startswith(kind + '_') or name in names or identity in identities):
            raise ValueError('Invalid or duplicate simulator object identity/type')
        names.append(name); types.add(kind); identities.add(identity)
    if not {'Mug', 'CoffeeMachine'}.issubset(types):
        raise ValueError('The fixed coffee kitchen must contain a real Mug and CoffeeMachine')
    if (not isinstance(sliced_types, dict) or not sliced_types
            or any(not isinstance(k, str) or not isinstance(v, str) or not k or not v
                   for k, v in sliced_types.items())):
        raise ValueError('Require the frozen official sliced-type mapping')
    # Existing official cache entries include all six possible sliced/cracked types.
    types.update(sliced_types.values())
    return dict(names=names, types=sorted(types))


def load_extension(spec, base_path, scene):
    path = Path(spec['path'])
    if not path.is_absolute() or sha(path) != spec['sha256']:
        raise ValueError('Cache extension path/hash changed')
    data = read(path)
    metadata = Path(data['metadata_path'])
    constants = Path(data['constants_path'])
    if (data['schema'] != SCHEMA or data['scene'] != scene
            or sha(base_path) != data['base_cache_sha256']
            or not metadata.is_absolute() or sha(metadata) != data['metadata_sha256']
            or not constants.is_absolute() or sha(constants) != data['constants_sha256']):
        raise ValueError('Cache extension provenance or declared scene changed')
    assignments = [node for node in ast.parse(constants.read_text()).body
                   if isinstance(node, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == 'SLICED_TYPES' for t in node.targets)]
    if len(assignments) != 1 or ast.literal_eval(assignments[0].value) != data['sliced_types']:
        raise ValueError('Sliced types differ from the frozen official constants')
    expected = build_extension(read(base_path), read(metadata), scene, data['sliced_types'])
    if expected != data['entry']:
        raise ValueError('Cache extension differs from actual simulator object metadata')
    return data


def apply_extension(benchmark, spec, scene):
    cache = Path(benchmark) / CACHE
    before = sha(cache)
    data = load_extension(spec, cache, scene)
    merged = copy.deepcopy(read(cache))
    for key in ('names', 'types'):
        merged[key][scene] = data['entry'][key]
    write(cache, merged)
    cache.chmod(0o444)
    return dict(scene=scene, extension=spec, changed_files=[CACHE],
                before_sha256=before, after_sha256=sha(cache))


def preflight(benchmark, scenes, extensions):
    cache = Path(benchmark) / CACHE
    base = read(cache)
    if not isinstance(extensions, dict) or not set(extensions).issubset(set(scenes)):
        raise ValueError('Cache extensions must name only fixed evaluation scenes')
    for scene in scenes:
        present = scene in base['names'] and scene in base['types']
        if scene in extensions:
            load_extension(extensions[scene], cache, scene)
        elif not present:
            raise ValueError(f'Missing scene cache for {scene}; provision it before launching')


def probe(benchmark, scene, output):
    """Only official initialization; no task actions, labels, model calls or training."""
    benchmark, output = Path(benchmark).resolve(), Path(output).resolve()
    for key, name in (('ASGARDBENCH_DATA_DIR', 'dataset'), ('ASGARDBENCH_TEST_DIR', 'Test')):
        directory = output / name
        directory.mkdir(parents=True, exist_ok=True)
        os.environ[key] = str(directory)
    sys.path.insert(0, str(benchmark))
    import AsgardBench.constants as c
    from AsgardBench.plan import PlanType
    from AsgardBench.scenario import Scenario
    original_cache = benchmark / CACHE
    base = read(original_cache)
    if scene in base['names'] or scene in base['types']:
        raise ValueError('Refuse to replace an already cached scene')
    scenario = None
    try:
        scenario = Scenario(task='Scene cache initialization audit', scene=scene,
                            name='cache_probe', plan_type=PlanType.GENERATED, data_folder='')
        metadata = json.loads(json.dumps(dict(scenario.controller.last_event.metadata), allow_nan=False))
        entry = build_extension(base, metadata, scene, c.SLICED_TYPES)
        metadata_file = output / 'initial_metadata.json'
        write(metadata_file, metadata)
        constants = benchmark / 'AsgardBench/constants.py'
        result = dict(schema=SCHEMA, created_berlin=now(), scene=scene,
            base_cache_sha256=sha(original_cache), metadata_path=str(metadata_file),
            metadata_sha256=sha(metadata_file), constants_path=str(constants), constants_sha256=sha(constants),
            sliced_types=c.SLICED_TYPES, entry=entry,
            scope='official default initialization metadata only; no task labels or post-init actions')
        target = output / 'extension.json'
        write(target, result)
        for path in (metadata_file, target):path.chmod(0o444)
        return dict(path=str(target), sha256=sha(target))
    finally:
        if scenario is not None:scenario.controller.stop()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--benchmark', type=Path, required=True)
    parser.add_argument('--scene', required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    print(probe(args.benchmark, args.scene, args.output_dir))
