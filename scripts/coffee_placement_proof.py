"""Re-attest a finished placement repair before reusing its native reference."""
from pathlib import Path

from coffee_training_common import read, sha


def load_proof(path):
    from coffee_placement_guard import SCHEMA
    from verify_coffee_placement import CASES
    from verify_coffee_teacher import summarize, native_action_limit, inventory
    from collect_coffee_takeovers import verify_archive, LOCK
    from run_coffee_takeover_training import alive

    root = Path(path).resolve()
    status, intent, manifest = (read(root / name) for name in ('status.json', 'intent.json', 'manifest.json'))
    if (status['state'] != 'completed' or status['phase'] != 'finished'
            or alive(status.get('pid')) or status.get('child_pid') is not None
            or status.get('training_started') is not False or status.get('new_optimizer_updates') != 0
            or not status.get('integrity') or not all(status['integrity'].values())
            or intent['cases'] != list(CASES) or set(status['cases']) != {case['id'] for case in CASES}):
        raise ValueError('Placement proof requires both fixed tasks completed with immutable evidence')
    for key in ('source_sha256', 'input_sha256'):
        if not all(Path(p).is_file() and sha(p) == digest for p, digest in manifest[key].items()):
            raise ValueError('Placement proof source/input integrity failed')
    source, expected = verify_archive(read(LOCK))
    mutable = {'AsgardBench/Data/placement_cache.json', 'AsgardBench/Data/defective_containers.json'}
    native = None
    for case in CASES:
        bundle = root / 'cases' / case['id']
        for name, frozen_name in (('verifier_source.py', 'verify_coffee_teacher.py'),
                                  ('coffee_placement_guard.py', 'coffee_placement_guard.py'),
                                  ('coffee_training_common.py', 'coffee_training_common.py')):
            if sha(bundle / name) != sha(root / 'source' / frozen_name):
                raise ValueError('Placement proof worker helper differs from its frozen source')
        verification = read(bundle / 'verification.json')
        summary = summarize(bundle)
        count = verification['original_reference_steps']
        if (verification['scene'] != case['scene'] or verification['condition'] != case['condition']
                or verification['parent_random_seed'] != case['seed']
                or verification.get('placement_guard') is not True
                or verification.get('repair_navigation') is not True
                or verification.get('source_unchanged') is not True
                or verification.get('external_unchanged') is not True
                or verification['source_hashes'] != expected
                or summary['ready_for_recording'] is not True
                or verification['summary'].get('ready_for_recording') is not True
                or any(summary[phase] != verification['summary'][phase] for phase in ('generate', 'repair', 'replay'))
                or summary['replay']['steps'] > native_action_limit(count)):
            raise ValueError('Placement proof native/replay goals/actions/coffee/budget failed')
        for phase in ('generate', 'repair', 'replay'):
            current = inventory(bundle / phase / 'benchmark')
            if ({k:v for k,v in current.items() if k not in mutable}
                    != {k:v for k,v in expected.items() if k not in mutable}):
                raise ValueError('Placement proof used different benchmark code or inputs')
            receipt = read(bundle / phase / 'placement_guard.json')
            if receipt['schema'] != SCHEMA:
                raise ValueError('Placement proof used a different guard')
            if phase == 'replay' and (receipt['explicit_rejections'] or any(
                    batch['rejected'] or batch['input_names'] != batch['accepted_names']
                    for batch in receipt['candidate_batches'])):
                raise ValueError('Independent replay required placement candidate changes')
        if case['id'] == 'heldout_prefilled_16':
            paths = list((bundle / 'generate/dataset').glob('*/plan.json'))
            if len(paths) != 1:
                raise ValueError('Placement proof requires one successful fixed native reference')
            if read(bundle / 'initial_state_comparison.json')['exact_audited_initial_state'] is not True:
                raise ValueError('Placement proof changed the failed task start')
            native = paths[0]
    return dict(schema=SCHEMA, proof=str(root), status_sha256=sha(root / 'status.json'),
        helper_sha256=sha(root / 'source/coffee_placement_guard.py'),
        native_plan=str(native), native_plan_sha256=sha(native),
        evidence_sha256={str(p.relative_to(root)):sha(p) for p in (root / 'cases').rglob('*')
            if p.is_file() and not p.is_symlink() and 'benchmark' not in p.relative_to(root).parts},
        scope='versioned teacher/runtime affordance repair; same fixed tasks, not a model improvement')
