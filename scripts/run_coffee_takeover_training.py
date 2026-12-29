#!/usr/bin/env python3
"""One gated learner-recovery continuation and predeclared current/new comparison."""
import argparse
import copy
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
import traceback

from coffee_training_common import PROJECT, now, read, write, sha
from coffee_takeover_dataset import collection_ready, prepare_dataset
from collect_coffee_takeovers import (BASE, PARENT, LOCK, SOURCES as COLLECTION_SOURCES,
                                     verify_archive, stripped_reference, file_inventory)


COLLECTION = PROJECT / 'results/coffee_collection_completion_20261223T224704+0100'
LOADER = PROJECT / 'results/coffee_loader_validation_20261218T160300+0100'
ARMS = ['current_adapter', 'takeover_candidate']
HELDOUT = [dict(id='heldout_dirty_2', scene='FloorPlan2', condition='Mug(d)', seed=2026122401),
           dict(id='heldout_empty_9', scene='FloorPlan9', condition='empty', seed=2026122402),
           dict(id='heldout_prefilled_16', scene='FloorPlan16', condition='has_coffee', seed=2026122403)]
EXTRA_SOURCES = ('run_coffee_takeover_training.py', 'coffee_takeover_dataset.py',
    'coffee_balanced_dataset.py', 'coffee_takeover_extension.py',
    'train_coffee_qlora.py', 'validate_coffee_training_loader.py', 'coffee_scene_cache.py',
    'coffee_scene_setup.py', 'verify_coffee_scene_setup.py')
TASK_IDS = ('original_16', 'original_17', 'original_18', 'extra_dirty_19',
            'extra_empty_26', 'extra_prefilled_3', *(case['id'] for case in HELDOUT))


def alive(pid):
    if type(pid) is not int:
        return False
    try:
        return Path(f'/proc/{pid}/stat').read_text().split(') ', 1)[1][0] != 'Z'
    except (OSError, IndexError):
        return False


def outcome(comparison, tasks):
    """Require primary recovery and retain every current success; loss is not a score."""
    rows = comparison.get('tasks', [])
    expected = [task['id'] for task in tasks]
    if (expected != list(TASK_IDS) or comparison.get('state') != 'completed'
            or comparison.get('source_unchanged') is not True
            or [row.get('episode') for row in rows] != expected):
        raise ValueError('The complete fixed evaluation must finish with source integrity')
    for row in rows:
        for arm in ARMS:
            if type(row[arm].get('verified_full_success')) is not bool:
                raise ValueError('Full-task results must be audited booleans')
    matched = [row for row in rows if row.get('matched_start') is True]
    counts = lambda group: {arm: sum(row[arm]['verified_full_success'] for row in group) for arm in ARMS}
    regressions = [row['episode'] for row in matched
                   if row[ARMS[0]]['verified_full_success'] and not row[ARMS[1]]['verified_full_success']]
    gains = [row['episode'] for row in matched
             if not row[ARMS[0]]['verified_full_success'] and row[ARMS[1]]['verified_full_success']]
    primary = [row for row in rows if row['episode'] in ('original_16', 'original_17', 'original_18')]
    primary_fixed = len(primary) == 3 and all(row[ARMS[1]]['verified_full_success'] for row in primary)
    eligible = len(matched) == len(rows) and primary_fixed and not regressions and bool(gains)
    return dict(meets_predeclared_selection_rule=eligible, matched_totals=counts(matched),
        observed_totals=counts(rows), all_starts_matched=len(matched) == len(rows),
        matched_task_count=len(matched), primary_three_all_pass=primary_fixed,
        regressions=regressions, gains=gains,
        heldout_matched_totals=counts([row for row in matched if row['episode'].startswith('heldout_')]),
        selected_arm=ARMS[1] if eligible else ARMS[0],
        selection_scope='experiment-local checkpoint selection; no global model default change',
        interpretation='candidate satisfies this fixed small suite' if eligible
            else 'retain current checkpoint; candidate did not meet the fixed improvement rule',
        generalization='three held-out coffee kitchens are a small test, not broad reliability evidence')


def render(root, status):
    intent = read(root / 'intent_plan.json')
    lines = ['# Natural coffee-recovery training', '',
        f"Status: **{status['state']}**; phase **{status['phase']}**; updated {now()}.", '',
        'The collector must finish with at least two independently verified recoveries in each '
        'takeover phase, unchanged source/input integrity and no remaining GPU worker. '
        'A failed collection gate stops this pipeline before training.', '',
        'Fixed training mix: all 450 original successful examples plus 30 targets per takeover '
        'phase (90 new targets, 540 total). Episode quotas are shared without replacement; '
        'first/last teacher labels and teacher coffee consumption are retained, then remaining '
        'positions are spread over full continuations. Original prompts and ordered images '
        'are unchanged. Validation96 and development90 remain byte-identical and excluded from '
        'optimizer updates.', '',
        'Continue the saved balanced adapter with a fresh optimizer, learning rate1e-5, one '
        'pass/135 updates, seed20261223, microbatch1/accumulation4. Keep pinned Qwen3-VL-8B, '
        'NF4/BF16, frozen vision, LoRA8, full8192 context/image settings and existing memory '
        'strategy. Gates: exact recording/label/media audit; official loader; separate five-update '
        'smoke including longest/original/all phases; full continuation restarts from the parent; '
        'validation and exact save/reload; current-versus-new official full-task evaluation.', '',
        'Nine evaluation tasks are fixed before training: six unchanged development/retention '
        'references plus newly generated native dirty2/empty9/prefilled16 coffee references. '
        'The latter kitchens are held out from coffee training and validation, not guaranteed '
        'unseen in legacy inference or base-model pretraining. Native generation uses the frozen '
        'official generator and one fixed seed each; no replacement/retry and no held-out labels '
        'enter training. Initial PNG/pose mismatches are retained and excluded; any unmatched '
        'task prevents candidate selection. Selection also requires all original three tasks '
        'passing, at least one gain and no lost current success across the nine tasks.', '']
    if intent.get('scene_cache_extensions'):
        lines += ['Infrastructure repair: the missing FloorPlan9 item-cache entry is derived '
            'from audited official simulator initialization metadata and pinned by hash. '
            'The same addition is applied to generation and both evaluation arms; every '
            'previously cached scene, benchmark code, task identity and seed remains unchanged. '
            'The failed earlier job is preserved; completed native references are reused.', '']
    if intent.get('scene_setup_repairs'):
        lines += ['Versioned scene correction: heldout_empty_9 uses the independently verified '
            'FloorPlan9 CoffeeMachine fixture lift. Generation and both evaluation arms apply '
            'the same pinned setup hook before any agent observation. This is a corrected '
            'evaluation setup, distinct from the original failed scene. Original failed '
            'geometry/traces are retained; all other task setups and the training data/recipe '
            'remain unchanged. No model improvement is inferred from repairing a scene.', '']
    if status.get('collection'):
        lines += [f"Collection: `{status['collection']}`.", '']
    for phase in ('loader', 'smoke', 'pilot'):
        path = root / phase / 'result.json'
        if path.exists():
            value = read(path)
            fields = ('state', 'microsteps', 'optimizer_steps', 'planned_microsteps',
                      'validation_nll_before', 'validation_nll_after', 'last_metric')
            lines += [f"{phase}: `{ {key:value[key] for key in fields if key in value} }`.", '']
    for key in ('dataset', 'outcome', 'integrity', 'exception'):
        if key in status:
            lines += [f'{key}: `{status[key]}`', '']
    lines += [f'Artifacts: `{root}`; immutable intent/source/input manifests, exact data provenance, '
              'stage logs/results, adapters and full evaluation traces. Earlier artifacts remain '
              'preserved. One final checkpoint only; no automatic retry or hyperparameter search.', '']
    text = '\n'.join(lines)
    (root / 'report.md').write_text(text)
    Path(intent['report_file']).write_text(text)


def persist(root, status):
    status['updated_berlin'] = now()
    write(root / 'status.json', status)
    render(root, status)


def stop_group(process):
    for sig, timeout in ((signal.SIGINT, 30), (signal.SIGTERM, 15), (signal.SIGKILL, 10)):
        if process.poll() is not None:
            return
        try:
            os.killpg(process.pid, sig)
        except ProcessLookupError:
            return
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            continue


def run_command(root, status, phase, command, env, timeout):
    status.update(phase=phase, phase_started_berlin=now())
    persist(root, status)
    with (PROJECT / 'progress.md').open('a') as log:
        log.write(f'\n- [{now()}] Natural recovery training pipeline entered {phase}; {root}/status.json.\n')
    with (root / f'{phase}.log').open('w') as stream:
        process = subprocess.Popen(command, cwd=PROJECT, env=env, stdout=stream,
            stderr=subprocess.STDOUT, start_new_session=True)
        status['child_pid'] = process.pid
        deadline = time.monotonic() + timeout
        try:
            while process.poll() is None:
                path = root / phase / 'result.json'
                if path.exists():
                    result = read(path)
                    status[phase] = {key: result[key] for key in ('state', 'microsteps',
                        'optimizer_steps', 'planned_microsteps', 'last_metric', 'splits') if key in result}
                    status['training_started'] |= result.get('training_started', False)
                persist(root, status)
                if time.monotonic() > deadline:
                    raise TimeoutError(f'{phase} exceeded its declared timeout; no retry')
                time.sleep(10)
        except BaseException:
            stop_group(process)
            raise
    status['child_pid'] = None
    status['stages'][phase] = dict(exit_code=process.returncode)
    path = root / phase / 'result.json'
    if path.exists():
        result = read(path)
        status[phase] = {key: result[key] for key in ('state', 'microsteps', 'optimizer_steps',
            'planned_microsteps', 'last_metric', 'splits') if key in result}
        status['training_started'] |= result.get('training_started', False)
    if process.returncode:
        raise RuntimeError(f'{phase} failed; preserve {phase}.log and all outputs')


def immutable_checks(root):
    name = 'pipeline_manifest.json' if (root / 'pipeline_manifest.json').exists() else 'preparation_manifest.json'
    manifest = read(root / name)
    checks = {key: all(Path(path).is_file() and sha(path) == digest for path, digest in manifest[key].items())
              for key in ('source_sha256', 'preserved_input_sha256')}
    checks['intent_unchanged'] = sha(root / 'intent_plan.json') == manifest['intent_sha256']
    if 'dataset_sha256' in manifest:
        checks['dataset_unchanged'] = all(sha(path) == digest for path, digest in manifest['dataset_sha256'].items())
        checks['experiment_plan_unchanged'] = sha(root / 'experiment_plan.json') == manifest['experiment_plan_sha256']
    return checks


def wait_for_collection(root, status, intent):
    collection = Path(intent['collection'])
    deadline = time.monotonic() + 21600
    while True:
        value = read(collection / 'status.json')
        status['collection'] = {key: value.get(key) for key in ('state', 'phase', 'coverage', 'dataset')}
        persist(root, status)
        if value['state'] in ('completed', 'failed', 'error'):
            if not collection_ready(value):
                raise ValueError('Collection did not pass the fixed complete-coverage/integrity gate; no training')
            if not any(alive(value.get(key)) for key in ('pid', 'server_pid', 'child_pid')):
                return
        elif not alive(value.get('pid')):
            raise RuntimeError('Collector stopped without a terminal result')
        if time.monotonic() > deadline:
            raise TimeoutError('Collection/worker shutdown did not finish within six hours')
        time.sleep(10)


def load_setup_proof(proof):
    """Consume only a completed immutable proof, never a favorable task rerun."""
    from coffee_scene_setup import load_spec
    from verify_coffee_teacher import summarize, inventory
    proof=Path(proof).resolve()
    status=read(proof/'status.json');verification=read(proof/'verification.json')
    intent=read(proof/'intent.json');manifest=read(proof/'manifest.json')
    expected=dict(scene='FloorPlan9',condition='empty',seed=2026122402)
    if (status['state']!='completed' or status['phase']!='finished' or alive(status.get('pid'))
            or intent['case']!=expected or verification['passed'] is not True
            or not verification['checks'] or not all(v is True for v in verification['checks'].values())
            or not all(status['integrity'].values()) or status['training_started'] is not False):
        raise ValueError('Corrected scene requires a finished, passing paired-start/replay proof')
    for key in ('source_sha256','input_sha256'):
        if not all(Path(p).is_file() and sha(p)==d for p,d in manifest[key].items()):
            raise ValueError('Scene proof immutable source/input hash failed')
    exclude={'AsgardBench/Data/placement_cache.json','AsgardBench/Data/defective_containers.json'}
    for directory,original in manifest['benchmark_sha256'].items():
        if ({k:v for k,v in inventory(Path(directory)).items() if k not in exclude}
                != {k:v for k,v in original.items() if k not in exclude}):
            raise ValueError('Scene proof benchmark changed')
    summary=summarize(proof)
    if summary!=verification['summary'] or not(summary['generate']['full_task_pass']
            and summary['generate']['verified_coffee_events'] and summary['replay']['full_task_pass']
            and summary['replay']['all_replay_actions_successful'] and summary['replay']['verified_coffee_events']):
        raise ValueError('Scene proof does not match independently recomputed full task/replay evidence')
    load_spec(intent['scene_setup'])
    paths=list((proof/'generate/dataset').glob('*/plan.json'))
    if len(paths)!=1:raise ValueError('Corrected proof needs exactly one native reference')
    if (sha(proof/'native_reference.json')!=verification['native_reference_sha256']
            or stripped_reference(read(paths[0]))[0]!=read(proof/'native_reference.json')):
        raise ValueError('Corrected native reference differs from verified initial-start inputs')
    starts=[read(proof/p/'result.json') for p in ('start_current','start_candidate')]
    if (starts[0]['agent']!=starts[1]['agent']
            or not starts[0]['png_sha256']==sha(proof/'start_current/initial.png')
                ==starts[1]['png_sha256']==sha(proof/'start_candidate/initial.png')):
        raise ValueError('Corrected paired initial images/agent poses changed')
    return dict(spec=intent['scene_setup'],proof=str(proof),
        verification_sha256=sha(proof/'verification.json'),native_plan=str(paths[0]),native_plan_sha256=sha(paths[0]))


def heldout_references(root, status, intent, env, preserved):
    from verify_coffee_teacher import snapshot, goals_complete, coffee_events
    from coffee_scene_cache import apply_extension
    frozen, _ = verify_archive(read(LOCK))
    tasks = copy.deepcopy(intent['retention_tasks'])
    for case in intent['heldout_tasks']:
        bundle = root / 'heldout_references' / case['id']
        work = bundle / 'generate'
        snapshot(frozen, work / 'benchmark')
        spec = intent.get('scene_cache_extensions', {}).get(case['scene'])
        if spec:
            write(work / 'scene_cache_extension.json', apply_extension(work / 'benchmark', spec, case['scene']))
        before = file_inventory(work / 'benchmark')
        for path in (work / 'benchmark').rglob('*.py'):
            path.chmod(0o444)
        (work / 'dataset').mkdir()
        (work / 'Test').mkdir()
        child_env = dict(env, ASGARDBENCH_DATA_DIR=str(work / 'dataset'),
            ASGARDBENCH_TEST_DIR=str(work / 'Test'), PYTHONPATH=str(work / 'benchmark'),
            ASGARDBENCH_QUIET='1', OPENAI_BASE_URL='http://127.0.0.1:1/v1', OPENAI_API_KEY='unused')
        command = ['xvfb-run', '-a', 'uv', 'run', '--project', str(work / 'benchmark'), '--no-sync',
            'python', '-B', str(root / 'source/verify_coffee_teacher.py'), '--worker', 'generate',
            '--bundle', str(bundle), '--scene', case['scene'], '--condition', case['condition'],
            '--seed', str(case['seed']), '--path-compat']
        previous = (Path(intent['resume_inputs_from']) / 'heldout_references' / case['id'] / 'generate'
                    if intent.get('resume_inputs_from') else None)
        setup=intent.get('scene_setup_repairs',{}).get(case['scene'])
        if setup:
            verified=load_setup_proof(setup['proof'])
            if verified!=setup:raise ValueError('Declared corrected reference proof changed')
            previous=Path(setup['proof'])/'generate'
        if previous is not None and (previous / 'audit.json').exists():
            previous_audit = read(previous / 'audit.json')
            if previous_audit['status'] == 'complete':
                original = file_inventory(previous / 'benchmark')
                exclude = {'AsgardBench/Data/placement_cache.json', 'AsgardBench/Data/defective_containers.json'}
                if ({k:v for k,v in original.items() if k not in exclude}
                        != {k:v for k,v in before.items() if k not in exclude}):
                    raise ValueError('Completed native reference used a different benchmark/input cache')
                prior_paths = list((previous / 'dataset').glob('*/plan.json'))
                if len(prior_paths) != 1:
                    raise ValueError('Expected exactly one completed native reference to preserve')
                for source in (previous / 'audit.json', prior_paths[0]):
                    target = work / source.relative_to(previous)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source, target)
                    target.chmod(0o444)
                    preserved.update({str(source):sha(source), str(target):sha(target)})
                for relative, digest in original.items():
                    if relative not in exclude:preserved[str(previous / 'benchmark' / relative)] = digest
                write(work / 'reuse.json', dict(source=str(previous), reason='Completed fixed native reference retained without rerun'))
                status['stages']['reference_' + case['id']] = dict(state='reused_completed', source=str(previous))
                persist(root, status)
            else:
                if previous_audit.get('initial_states') or previous_audit.get('player_steps'):
                    raise ValueError('Refuse an outcome-selected retry after task initialization/actions')
                run_command(root, status, 'reference_' + case['id'], command, child_env, 900)
        else:
            run_command(root, status, 'reference_' + case['id'], command, child_env, 900)
        audit = read(work / 'audit.json')
        paths = list((work / 'dataset').glob('*/plan.json'))
        if len(paths) != 1:
            raise ValueError('Held-out native generation did not produce exactly one reference')
        native = read(paths[0])
        if (audit['status'] != 'complete' or native.get('task_failed') is not False
                or native.get('scene') != case['scene'] or not goals_complete(native['goal'])
                or not coffee_events(audit)):
            raise ValueError('Held-out native reference failed original goals/actual coffee; no replacement')
        # Only the two documented runtime caches may change in a copied source.
        after = file_inventory(work / 'benchmark')
        exclude = {'AsgardBench/Data/placement_cache.json', 'AsgardBench/Data/defective_containers.json'}
        if ({k:v for k,v in before.items() if k not in exclude}
                != {k:v for k,v in after.items() if k not in exclude}):
            raise ValueError('Held-out generation changed benchmark code or pristine inputs')
        reference, _ = stripped_reference(native)
        target = root / 'evaluation_tasks' / case['id'] / reference['name'] / 'plan.json'
        write(target, reference)
        target.chmod(0o444)
        for path in (paths[0], work / 'audit.json', target):
            preserved[str(path)] = sha(path)
        for relative, digest in after.items():
            if relative not in exclude:
                preserved[str(work / 'benchmark' / relative)] = digest
        tasks.append(dict(id=case['id'], scene=case['scene'], condition=case['condition'],
            reference_plan=str(target), reference_sha256=sha(target),
            prior_exposure='held out from coffee optimizer training/validation; legacy inference exposure uncontrolled'))
    return tasks


def build_inputs(root, status, intent, env):
    summary = prepare_dataset(root / 'dataset', Path(intent['collection']))
    if summary['counts'] != dict(train=540, validation=96, development_test=90):
        raise ValueError('The fixed 450+90 dataset mix changed')
    status['dataset'] = {key: summary[key] for key in ('counts', 'original_train', 'recovery_train')}
    manifest = read(root / 'preparation_manifest.json')
    preserved = manifest['preserved_input_sha256']
    preserved.update(summary['preserved_inputs'])
    for name, entry in read(root / 'checkpoint_verified.json')['files'].items():
        path = root / 'checkpoint' / name
        if path.stat().st_size != entry['bytes'] or sha(path) != entry['sha256']:
            raise ValueError('Pinned checkpoint shard integrity failed')
        preserved[str(path)] = entry['sha256']
    tasks = heldout_references(root, status, intent, env, preserved)
    plan = copy.deepcopy(read(PARENT / 'experiment_plan.json'))
    plan.update(created_berlin=now(), dataset=str(root / 'dataset'), loader_validation=str(root / 'loader'),
        initial_adapter=str(root / 'starting_adapter'), initial_adapter_sha256=intent['parent_adapter_sha256'],
        parent_experiment=str(PARENT))
    plan.pop('comparison_adapter', None)
    plan['protocol'].update(learning_rate=1e-5, seed=20261223, pilot_epochs=1,
        gradient_accumulation=4, smoke_optimizer_steps=5, smoke_train_indices=[0, 450, 480, 510],
        planned_train_examples=540, planned_optimizer_steps=135,
        mixing='original450 + 30 per natural takeover phase; unchanged complete recorded inputs',
        selection='one fixed final checkpoint; no outcome-selected retry or hyperparameter search')
    plan['evaluation'] = dict(arms=ARMS,
        adapter_paths={ARMS[0]: str(root / 'starting_adapter'), ARMS[1]: str(root / 'pilot/adapter')},
        tasks=tasks, runtime_variants={arm: 'frozen_v2' for arm in ARMS},
        scene_cache_extensions=intent.get('scene_cache_extensions', {}),
        scene_setup_repairs=intent.get('scene_setup_repairs', {}),
        start_mismatch_policy='record_and_exclude',
        comparison_scope='six previously exposed retention/development tasks and three held-out coffee kitchens; '
            'strict initial image/pose matching; no broad reliability claim')
    write(root / 'experiment_plan.json', plan)
    (root / 'experiment_plan.json').chmod(0o444)
    manifest.update(preserved_input_sha256=preserved,
        dataset_sha256={str(path): sha(path) for path in (root / 'dataset').rglob('*') if path.is_file()},
        experiment_plan_sha256=sha(root / 'experiment_plan.json'))
    write(root / 'pipeline_manifest.json', manifest)
    (root / 'pipeline_manifest.json').chmod(0o444)
    return summary, plan


def run(root):
    intent = read(root / 'intent_plan.json')
    status = dict(state='running', phase='waiting_for_collection', pid=os.getpid(), started_berlin=now(),
        training_started=False, stages={}, child_pid=None)
    env = dict(os.environ, HOUSEHOLD_AGENT_PROJECT=str(PROJECT), PYTHONDONTWRITEBYTECODE='1',
        HF_HUB_OFFLINE='1', HF_HUB_DISABLE_IMPLICIT_TOKEN='1', TOKENIZERS_PARALLELISM='false',
        PYTORCH_ALLOC_CONF='expandable_segments:True')
    try:
        persist(root, status)
        if not all(immutable_checks(root).values()):
            raise ValueError('Immutable preparation source/input integrity failed')
        wait_for_collection(root, status, intent)
        status['phase'] = 'freezing_dataset'
        persist(root, status)
        summary, plan = build_inputs(root, status, intent, env)
        if not all(immutable_checks(root).values()):
            raise ValueError('Frozen dataset/source/input integrity failed before training')
        source = root / 'source'
        run_command(root, status, 'loader', [sys.executable, '-B', str(source / 'validate_coffee_training_loader.py'),
            '--run-dir', str(root / 'loader'), '--dataset-dir', str(root / 'dataset'),
            '--report-file', str(root / 'loader_report.md')], env, 3600)
        loaded = read(root / 'loader/result.json')
        if (loaded['state'] != 'passed' or not loaded['datasets_unchanged'] or not loaded['upstream_unchanged']
                or {key:value['validated'] for key,value in loaded['splits'].items()} != summary['counts']):
            raise ValueError('Strict official loader/context/label gate failed')
        for phase in ('smoke', 'pilot'):
            run_command(root, status, phase, [sys.executable, '-B', str(source / 'train_coffee_qlora.py'),
                '--job', str(root), '--phase', phase], env, 3600 if phase == 'smoke' else 28800)
            trained = read(root / phase / 'result.json')
            expected = (5, 5) if phase == 'smoke' else (540, 135)
            if (trained['state'] != 'passed' or (trained['microsteps'], trained['optimizer_steps']) != expected
                    or trained['starting_adapter_sha256'] != intent['parent_adapter_sha256']):
                raise ValueError('Fixed training, parent/reload or gradient gate failed')
        run_command(root, status, 'evaluation', [sys.executable, '-B', str(source / 'evaluate_coffee_qlora.py'),
            '--job', str(root)], env, 86400)
        value = outcome(read(root / 'evaluation/comparison.json'), plan['evaluation']['tasks'])
        write(root / 'outcome.json', value)
        status.update(state='completed', phase='finished', outcome=value)
    except Exception:
        status.update(state='failed', exception=traceback.format_exc())
        traceback.print_exc()
    finally:
        checks = immutable_checks(root)
        status['integrity'] = checks
        if not all(checks.values()):
            status['state'] = 'failed'
        if status['state'] == 'completed':
            value = status['outcome']
            write(root / 'selected_adapter.json', dict(arm=value['selected_arm'],
                path=plan['evaluation']['adapter_paths'][value['selected_arm']],
                scope=value['selection_scope'], automatic_global_default_change=False))
        status.update(child_pid=None, finished_berlin=now())
        persist(root, status)
        with (PROJECT / 'progress.md').open('a') as log:
            log.write(f"\n- [{now()}] Natural-recovery training pipeline finalized {status['state']}, "
                f"phase {status['phase']}; outcome{status.get('outcome')}; integrity{checks}. "
                f"Evidence {root}/status.json; report {intent['report_file']}. "
                'Parent/base/baseline/data and failed attempts preserved; one fixed checkpoint, no automatic retry.\n')
    return 0 if status['state'] == 'completed' else 1


def launch(root, collection=COLLECTION, report_file=None, source_dir=None,
           scene_cache_extension=None, resume_inputs_from=None, scene_setup_proof=None):
    collection = Path(collection).resolve()
    source_dir = Path(source_dir or PROJECT / 'scripts').resolve()
    from coffee_takeover_extension import extension_plan
    from collect_coffee_takeovers import collection_plan
    collection_plan(include_brewing_retention=True)
    extension_plan()
    parent_result = read(PARENT / 'pilot/result.json')
    if (parent_result.get('state') != 'passed'
            or sha(PARENT / 'pilot/adapter/adapter_model.safetensors') != parent_result['adapter_sha256']):
        raise ValueError('Current balanced parent adapter integrity failed')
    extensions = {}
    if scene_cache_extension:
        path = Path(scene_cache_extension).resolve()
        extensions[read(path)['scene']] = dict(path=str(path), sha256=sha(path))
    from coffee_scene_cache import preflight, load_extension
    frozen, _ = verify_archive(read(LOCK))
    all_scenes = [task['scene'] for task in read(PARENT / 'experiment_plan.json')['evaluation']['tasks']] + [case['scene'] for case in HELDOUT]
    preflight(frozen, all_scenes, extensions)
    scene_setups={}
    if scene_setup_proof:
        setup=load_setup_proof(scene_setup_proof)
        if sha(source_dir/'coffee_scene_setup.py')!=sha(Path(setup['proof'])/'source/coffee_scene_setup.py'):
            raise ValueError('Generation and evaluation must use the exact verified setup implementation')
        scene_setups['FloorPlan9']=setup
    prior = Path(resume_inputs_from).resolve() if resume_inputs_from else None
    if prior:
        old_intent, old_status = read(prior / 'intent_plan.json'), read(prior / 'status.json')
        if (old_status['state'] != 'failed' or old_status['training_started'] is not False
                or old_status['phase'] != 'reference_heldout_empty_9'
                or old_intent['heldout_tasks'] != HELDOUT
                or old_intent['collection'] != str(collection)
                or old_intent['parent_adapter_sha256'] != parent_result['adapter_sha256']
                or not all(immutable_checks(prior).values())):
            raise ValueError('Only the unchanged pre-training cache failure may resume inputs')
    root.mkdir(parents=True, exist_ok=False)
    for name in ('checkpoint', '.venv'):
        (root / name).symlink_to(BASE / name, target_is_directory=True)
    shutil.copytree(PARENT / 'pilot/adapter', root / 'starting_adapter')
    preserved = {}
    for directory in (PARENT / 'pilot/adapter', root / 'starting_adapter'):
        for path in directory.iterdir():
            if path.is_file():
                if directory == root / 'starting_adapter':
                    path.chmod(0o444)
                preserved[str(path)] = sha(path)
    (root / 'source').mkdir()
    names = tuple(dict.fromkeys(COLLECTION_SOURCES + EXTRA_SOURCES))
    for name in names:
        shutil.copyfile(source_dir / name, root / 'source' / name)
        (root / 'source' / name).chmod(0o444)
    loader = root / 'loader'
    loader.mkdir()
    for name in ('upstream', 'processor'):
        (loader / name).symlink_to(LOADER / name, target_is_directory=True)
    shutil.copyfile(LOADER / 'download_manifest.json', loader / 'download_manifest.json')
    shutil.copyfile(BASE / 'checkpoint_verified.json', root / 'checkpoint_verified.json')
    tasks = []
    for task in read(PARENT / 'experiment_plan.json')['evaluation']['tasks']:
        source = Path(task['reference_plan'])
        if sha(source) != task['reference_sha256']:
            raise ValueError('Fixed retention reference hash failed')
        target = root / 'evaluation_tasks' / task['id'] / source.parent.name / 'plan.json'
        target.parent.mkdir(parents=True)
        shutil.copyfile(source, target)
        target.chmod(0o444)
        preserved.update({str(source):sha(source), str(target):sha(target)})
        tasks.append(dict(task, reference_plan=str(target)))
    for path in (LOCK, PARENT / 'pilot/result.json', PARENT / 'experiment_plan.json',
                 collection / 'manifest.json', collection / 'collection_plan.json',
                 root / 'checkpoint_verified.json', loader / 'download_manifest.json'):
        preserved[str(path)] = sha(path)
    for scene, spec in extensions.items():
        data = load_extension(spec, frozen / 'AsgardBench/Data/item_cache.json', scene)
        for path in (spec['path'], data['metadata_path'], data['constants_path']):
            preserved[str(path)] = sha(path)
    if prior:
        for name in ('intent_plan.json', 'status.json', 'preparation_manifest.json', 'reference_heldout_empty_9.log'):
            preserved[str(prior / name)] = sha(prior / name)
    for setup in scene_setups.values():
        proof=Path(setup['proof'])
        manifest=read(proof/'manifest.json')
        for key in ('source_sha256','input_sha256'):preserved.update(manifest[key])
        for path in proof.rglob('*'):
            if path.is_file() and not path.is_symlink() and 'benchmark' not in path.relative_to(proof).parts:
                preserved[str(path)]=sha(path)
    intent = dict(created_berlin=now(), collection=str(collection), parent_experiment=str(PARENT),
        parent_adapter_sha256=parent_result['adapter_sha256'], targets_per_takeover_phase=30,
        train_examples=540, learning_rate=1e-5, seed=20261223, epochs=1,
        smoke_updates=5, full_optimizer_updates=135, retention_tasks=tasks, heldout_tasks=HELDOUT,
        evaluation_arms=ARMS, evaluation_start_mismatch_policy='record_and_exclude',
        scene_cache_extensions=extensions, resume_inputs_from=str(prior) if prior else None,
        scene_setup_repairs=scene_setups,
        selection_rule='all9 starts matched; original3 all pass; at least1 gain; zero lost current successes',
        report_file=str(report_file or PROJECT / 'reports/coffee_takeover_training_2026-12-23.md'),
        new_training_started=False, no_automatic_retries=True)
    write(root / 'intent_plan.json', intent)
    (root / 'intent_plan.json').chmod(0o444)
    write(root / 'preparation_manifest.json', dict(source_sha256={str(path):sha(path)
        for path in (root / 'source').iterdir()}, preserved_input_sha256=preserved,
        intent_sha256=sha(root / 'intent_plan.json')))
    (root / 'preparation_manifest.json').chmod(0o444)
    persist(root, dict(state='starting', phase='waiting_for_collection', training_started=False, stages={}))
    env = dict(os.environ, HOUSEHOLD_AGENT_PROJECT=str(PROJECT), PYTHONDONTWRITEBYTECODE='1')
    with (root / 'supervisor.log').open('w') as stream:
        process = subprocess.Popen([str(root / '.venv/bin/python'), '-B', str(root / 'source' / Path(__file__).name),
            '--job', str(root), '--run'], cwd=PROJECT, env=env, stdout=stream,
            stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
    result = dict(pid=process.pid, job=str(root), started_berlin=now())
    write(root / 'launch.json', result)
    print(result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job', type=Path, required=True)
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--collection', type=Path, default=COLLECTION)
    parser.add_argument('--report-file', type=Path)
    parser.add_argument('--source-dir', type=Path)
    parser.add_argument('--scene-cache-extension', type=Path)
    parser.add_argument('--resume-inputs-from', type=Path)
    parser.add_argument('--scene-setup-proof', type=Path)
    args = parser.parse_args()
    if args.run:
        sys.exit(run(args.job.resolve()))
    launch(args.job.resolve(), args.collection, args.report_file, args.source_dir,
           args.scene_cache_extension, args.resume_inputs_from, args.scene_setup_proof)
