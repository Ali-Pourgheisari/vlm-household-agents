"""Predeclare two additional TRAIN starts without replacing prior outcomes."""
import copy
from pathlib import Path

from coffee_training_common import read, sha
from collect_coffee_takeovers import PILOT, collection_plan, stripped_reference


ORIGINAL_CASES = (
    ('coffee_01', 'preparation', 'FloorPlan7', 'Mug(d)', 2026121801),
    ('coffee_04', 'preparation', 'FloorPlan12', 'Mug(d)', 2026121804),
    ('coffee_08', 'brewing', 'FloorPlan13', 'empty', 2026121808),
    ('coffee_11', 'brewing', 'FloorPlan14', 'empty', 2026121811),
    ('coffee_03', 'cleanup', 'FloorPlan7', 'has_coffee', 2026121803),
    ('coffee_06', 'cleanup', 'FloorPlan12', 'has_coffee', 2026121806),
    ('coffee_02', 'brewing', 'FloorPlan7', 'empty', 2026121802),
)
EXTENSION_CASES = (
    ('takeover_08', 'coffee_05', 'FloorPlan12', 'empty', 2026121805, 32),
    ('takeover_09', 'coffee_07', 'FloorPlan13', 'Mug(d)', 2026121807, 52),
)


def extension_plan(pilot=PILOT):
    """Return fixed cases 08/09; retain all seven original cases unchanged.

    The dirty-start second case still requires a natural *brewing*-phase failed
    learner action. No takeover, successful rescue, or coverage is guaranteed.
    This function only reads original sources; it runs no simulator or model.
    """
    pilot = Path(pilot)
    prior = collection_plan(pilot, include_brewing_retention=True)
    identities = [(e['source_episode_id'], e['phase'], e['scene'], e['condition'], e['seed'])
                  for e in prior]
    if (identities != list(ORIGINAL_CASES)
            or [e['id'] for e in prior] != [f'takeover_{n:02d}' for n in range(1, 8)]):
        raise ValueError('Original seven fixed cases must remain unchanged')
    entries = read(pilot / 'collection_plan.json')['episodes']
    if len({e['id'] for e in entries}) != len(entries):
        raise ValueError('Original source episode identities must be unique')
    originals = {e['id']: e for e in entries}
    result = []
    for identity, source_id, scene, condition, seed, expected_count in EXTENSION_CASES:
        original = originals[source_id]
        if (original['split'], original['scene'], original['condition'], original['seed']) != (
                'train', scene, condition, seed):
            raise ValueError('Fixed extension differs from original TRAIN source identity')
        bundle = pilot / 'episodes' / source_id
        verification = read(bundle / 'verification.json')
        if (not verification['summary'].get('ready_for_recording')
                or not verification.get('source_unchanged')
                or not verification.get('external_unchanged')
                or verification['scene'] != scene or verification['condition'] != condition
                or verification['parent_random_seed'] != seed):
            raise ValueError('Original extension source verification failed')
        native_plans = list((bundle / 'generate/dataset').glob('*/plan.json'))
        if len(native_plans) != 1:
            raise ValueError('Expected exactly one original extension native plan')
        native_path = native_plans[0]
        native = read(native_path)
        _, count = stripped_reference(native)
        if (native.get('scene') != scene or count != expected_count
                or verification.get('original_reference_steps') != count):
            raise ValueError('Original extension native scene or reference count differs')
        entry = copy.deepcopy(original)
        entry.update(id=identity, source_episode_id=source_id, phase='brewing',
                     source_bundle=str(bundle), native_plan=str(native_path),
                     native_plan_sha256=sha(native_path))
        result.append(entry)
    return result
