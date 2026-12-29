#!/usr/bin/env python3
"""Collect and independently replay four controlled TRAIN recoveries. No training."""
import argparse
import fcntl
import os
from pathlib import Path
import shutil
import subprocess
import sys
import traceback

import collect_coffee_takeovers as collector
from coffee_training_common import PROJECT, now, read, write, sha
from coffee_compound_recovery import MODE, NATIVE, STARTS, cases, require, verify_recovery
from coffee_functional_replay import NORMALIZATION_CONTRACT
from coffee_takeover_export import export_bundle

RESULTS = PROJECT / 'results'
REPORT = PROJECT / 'reports/coffee_compound_recovery_2026-12-28.md'
PROTOCOL = 'functional_tape_v3'
FIRST_JOB = RESULTS / 'coffee_compound_recovery_20261228T160601+0100'
REPAIR_REPORT = PROJECT / 'reports/coffee_compound_cabinet_repair_2026-12-28.md'


def persist(root, status):
    status['updated_berlin'] = now()
    write(root / 'status.json', status)
    lines = ['# Coffee recovery after several mistakes', '',
             f"**{status['state']}** · {status['phase']} · {status['updated_berlin']}", '',
             'Four scripted cases use two original TRAIN starts in FloorPlan12 and FloorPlan13. '
             'The first recovery in each kitchen must find the sink after four errors and wash the dirty mug. '
             'The second must find the machine immediately after a fifth error, an out-of-view placement '
             'with a clean mug. Both must brew and drink coffee, clean up and satisfy all original goals.', '',
             'The official AsgardBench runner counts all actions against the original budget. '
             'Each successful recording requires a separate simulator replay with matching actions, '
             'failures, prompts and physical evidence under functional_tape_v3. Receptacle ID order '
             'and derived box differences up to one micrometre are allowed. Image hashes are checked '
             'within each run and cross-run differences are reported separately.', '',
             'Only successful teacher continuations can be exported. Scripted actions are context only. '
             'No Qwen calls, weight updates, evaluation inputs or outcome retries.', '',
             '| Case | Status | Mistakes | Wash step | Find machine | Drink step | Teacher labels |',
             '| --- | --- | ---: | ---: | ---: | ---: | ---: |']
    for row in status['results']:
        ev = row.get('evidence', {})
        cells = [row['id'], row['state'], *(ev.get(k, '—') for k in
                 ('failures', 'washed', 'find_machine', 'drank')), row.get('examples', '—')]
        lines.append('| ' + ' | '.join(map(str, cells)) + ' |')
    if 'exception' in status:
        lines.extend(['', '**Stopped**', '', status['exception'].strip().splitlines()[-1]])
    if 'integrity' in status:
        lines.extend(['', 'Source, inputs and runtime integrity ' +
                      ('passed.' if all(status['integrity'].values()) else 'failed.')])
    if status['state'] == 'completed':
        lines.extend(['', f"All four recoveries passed. {status['outcome']['examples']} teacher labels "
                      'are available for review. Training remains off.'])
    lines.extend(['', f'Full evidence and per-case verification files are in `{root}`.', ''])
    if status.get('cabinet_repair'):
        lines[0] = '# Coffee recovery collection after the cabinet selection fix'
        lines[4:4] = [
            'The [original attempt](coffee_compound_recovery_2026-12-28.md) stopped after eight '
            'cabinet opens. FloorPlan12 uses the original live and replay recordings, reverified '
            'without rerunning the simulator. Only FloorPlan13 runs with the corrected scripted '
            'teacher. It checks the cabinet that actually opened before placing the clean mug.', '']
    for path in (root / 'report.md', REPAIR_REPORT if status.get('cabinet_repair') else REPORT):
        path.write_text('\n'.join(lines))


def native_source(scene, inputs):
    key, seed, digest = STARTS[scene]
    plan = collector.PILOT / 'collection_plan.json'
    original = [e for e in read(plan)['episodes'] if e['id'] == key]
    require(original == [dict(id=key, scene=scene, split='train', condition='Mug(d)', seed=seed)],
            'TRAIN source identity or split changed')
    old = collector.PILOT / 'episodes' / key
    verification = old / 'verification.json'
    v = read(verification)
    require(v['summary']['ready_for_recording'] and v['source_unchanged'] and v['external_unchanged']
            and v['parent_random_seed'] == seed and v['scene'] == scene and v['condition'] == 'Mug(d)',
            'Original TRAIN recording did not pass verification')
    native, = (old / 'generate/dataset').glob('*/plan.json')
    require(sha(native) == digest, 'TRAIN reference changed')
    audit = old / 'replay/audit.json'
    route = read(audit)['player_steps'][:len(NATIVE[scene])]
    require(all(s['success'] is True for s in route)
            and [s['action'].upper() + ' ' + s['object_type'] for s in route] == NATIVE[scene],
            'Original wash route differs from the declared setup')
    for path in (plan, verification, native, audit):
        inputs[str(path)] = sha(path)
    return read(native)


def repair_inputs(inputs, source):
    """Reuse only the two accepted recordings of the pinned interrupted job."""
    status = FIRST_JOB / 'status.json'
    manifest = FIRST_JOB / 'manifest.json'
    proof = FIRST_JOB / 'cabinet_reproduction.json'
    require(sha(status) == '24e48e7d938e15c5cfb71cb33c768eebbf05339e4e9f37678caead5e2dd19c39'
            and sha(manifest) == '715c22f8e30d8b327c3b9a8a6999ab3c10e67c005e8946b9eafbf3b8f67b2737'
            and all(collector.integrity_checks(FIRST_JOB, read(manifest)).values()),
            'Interrupted job or evidence changed')
    audit = FIRST_JOB / 'episodes/compound_07_preparation/live/audit.json'
    trace = read(proof)
    require(sha(audit) == trace['source_sha256']
            and sha(source / 'coffee_takeover_teacher.py') == trace['fixed_teacher_sha256']
            and sha(FIRST_JOB / 'source/coffee_takeover_teacher.py') == trace['prior_teacher_sha256']
            and trace['tests'][-1] == dict(step=62, observed=['OPEN','Cabinet'], new_choice=['PUT','Cabinet']),
            'Teacher fix must reproduce the archived cabinet failure')
    for path in source.glob('*.py'):
        if path.name not in ('coffee_takeover_teacher.py', Path(__file__).name):
            require(sha(path) == sha(FIRST_JOB / 'source' / path.name), 'Unrelated source drift')
    for path in (status, manifest, proof, audit):
        inputs[str(path)] = sha(path)
    accepted = {r['id']: r['verification_sha256'] for r in read(status)['results']
                if r['state'] == 'accepted'}
    require(set(accepted) == {c['id'] for c in cases() if c['scene'] == 'FloorPlan12'},
            'Only the two completed FloorPlan12 recordings can be reused')
    return accepted


def prepare(root, repair=False):
    lock = read(collector.LOCK)
    benchmark, inventory = collector.verify_archive(lock)
    source = root / 'source'
    source.mkdir()
    names = (set(collector.SOURCES) - {'evaluate_coffee_qlora.py'}) | {
        Path(__file__).name, 'coffee_compound_recovery.py', 'coffee_recovery_curriculum.py'}
    for name in sorted(names):
        shutil.copyfile(PROJECT / 'scripts' / name, source / name)
        (source / name).chmod(0o444)
    inputs, runtime = {}, {}
    for path in (collector.LOCK, Path(lock['artifact_root']) / 'manifest.json'):
        inputs[str(path)] = sha(path)
    native = {s: native_source(s, inputs) for s in STARTS}
    episodes = cases()
    reuse = repair_inputs(inputs, source) if repair else {}
    write(root / 'collection_plan.json', dict(created_berlin=now(), episodes=episodes,
          mode=MODE, verification_protocol=PROTOCOL, no_outcome_selected_retries=True,
          training_authorized=False, student_inference=False, reuse_verification_sha256=reuse,
          repair_of=str(FIRST_JOB) if repair else None, report_file=str(REPAIR_REPORT if repair else REPORT)))
    for case in episodes:
        bundle = root / 'episodes' / case['id']
        if case['id'] in reuse:
            # Copy the completed bundle, keeping archived paths untouched. The
            # verifier regenerates the receipt before any new worker starts.
            old = FIRST_JOB / 'episodes' / case['id']
            shutil.copytree(old, bundle, symlinks=True)
            for phase in ('live', 'tape'):
                original = old / phase / 'benchmark'
                runtime[str(bundle / phase / 'benchmark')] = read(FIRST_JOB / 'manifest.json')[
                    'runtime_benchmark_sha256'][str(original)]
                reference, = (bundle / phase / 'dataset/learner_takeover').glob('*/plan.json')
                inputs[str(reference)] = sha(reference)
            continue
        plan = native[case['scene']]
        stripped, count = collector.stripped_reference(plan)
        write(bundle / 'native_plan.json', plan)
        write(bundle / 'config.json', lock['config'])
        write(bundle / 'reference.json', dict(episode=case, native_reference_steps=count,
              source_snapshot_unchanged=True, native_plan_sha256=STARTS[case['scene']][2],
              initial_pose=stripped['initial_pose'], verification_protocol=PROTOCOL,
              functional_normalization_contract=NORMALIZATION_CONTRACT,
              controlled_recovery=case['controlled_recovery']))
        for phase in ('live', 'tape'):
            info = collector.prepare_phase(bundle, phase, benchmark, stripped)
            runtime[str(bundle / phase / 'benchmark')] = info['initial_benchmark_sha256']
            inputs[info['reference']] = info['reference_sha256']
    for path in [root / 'collection_plan.json', *(root / 'episodes').glob('*/*.json')]:
        path.chmod(0o444)
        inputs[str(path)] = sha(path)
    write(root / 'manifest.json', dict(source_sha256={str(p): sha(p) for p in source.iterdir()},
          preserved_input_sha256=inputs, frozen_source_sha256={str(benchmark / k): v for k, v in inventory.items()},
          runtime_benchmark_sha256=runtime))
    (root / 'manifest.json').chmod(0o444)
    first_fresh = next(c['id'] for c in episodes if c['id'] not in reuse)
    work = root / 'episodes' / first_fresh / 'live/benchmark'
    boot = subprocess.run(['uv', 'run', '--project', str(work), '--no-sync', 'python', '-B', '-c',
        'import sys; sys.path.insert(0,' + repr(str(source)) + '); import coffee_takeover_runtime, '
        'collect_coffee_compound; from AsgardBench.Model.model_tester import run_tests'],
        cwd=work, capture_output=True, text=True, timeout=60)
    (root / 'bootstrap.log').write_text(boot.stdout + boot.stderr)
    require(boot.returncode == 0, 'Simulator import failed, see bootstrap.log')


def check_export(root, case):
    output = root / 'dataset'
    key = case['id']
    verification = output / 'verification' / (key + '.json')
    receipt = read(verification)
    data = read(output / 'episodes' / (key + '.json'))
    live = root / 'episodes' / key / 'live'
    audit = read(live / 'audit.json')
    first = len(case['controlled_recovery']['prefix']) + 1
    indices = list(range(first, len(audit['steps']) + 1))
    require(data['episode'] == case and receipt['episode'] == case and receipt['full_task_verified']
            and receipt['independent_functional_replay_verified'] and receipt['controlled_recovery_verified']
            and receipt['real_learner_state_verified'] is False
            and receipt['compound_evidence']['live'] == receipt['compound_evidence']['tape']
            and indices == receipt['teacher_decisions'] == [p['decision'] for p in data['provenance']]
            and len(data['samples']) == len(indices) > 0, 'Incomplete teacher-only export')
    for index, sample, prov in zip(indices, data['samples'], data['provenance']):
        d = audit['decisions'][index - 1]
        images = [sha(output / path) for path in sample['image']]
        require(d['origin'] == 'teacher' and audit['steps'][index - 1]['success'] is True
                and prov['verification_sha256'] == sha(verification) and prov['split'] == 'train'
                and prov['controlled_failure_context'] and prov['real_learner_state'] is False
                and images == prov['image_sha256'] == d['image_sha256']
                and sha(live / d['prompt']) == prov['prompt_sha256'] == d['prompt_sha256']
                and sample['conversations'] == [
                    {'from': 'human', 'value': '<image>\n' * len(images) + (live / d['prompt']).read_text()},
                    {'from': 'gpt', 'value': d['response']}], 'Exported teacher example differs')
    return receipt['compound_evidence']['live']


def verify_export(root, case, status, row, expected_hash=None):
    bundle = root / 'episodes' / case['id']
    status['phase'] = row['state'] = 'verifying'
    persist(root, status)
    count = read(bundle / 'reference.json')['native_reference_steps']
    row.update(export_bundle(bundle, root / 'dataset', case, count))
    if expected_hash is not None:
        require(row['verification_sha256'] == expected_hash,
                'Recomputed verification receipt differs from the accepted original')
    row.update(evidence=check_export(root, case), state='accepted')
    persist(root, status)


def collect(root, case, status):
    bundle = root / 'episodes' / case['id']
    row = dict(id=case['id'], state='recording')
    status['results'].append(row)
    for phase in ('live', 'tape'):
        row['state'] = phase
        code = collector.run_worker(root, case, phase, 1, status, os.environ)
        row[phase + '_exit_code'] = code
        require(code == 0, f"{case['id']} {phase} worker failed, see its audit and console.log")
        if phase == 'live':
            gate, reason = collector.live_gate(bundle)
            require(gate == 'ready_for_tape', reason)
            verify_recovery(case, read(bundle / 'live/audit.json')['steps'])
    verify_export(root, case, status, row)


def run(root, fd):
    # The launcher passes the same open file description, keeping the lock
    # continuously from preflight to the last worker and final export.
    lock = RESULTS / 'coffee_recovery_curriculum.lock'
    require(os.path.samestat(os.fstat(fd), lock.stat()), 'Missing inherited supervisor lock')
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    status = read(root / 'status.json')
    require(status['state'] == 'prepared', 'Refusing to restart an attempted collection')
    status.update(state='running', pid=os.getpid(), started_berlin=now(), phase='preflight')
    collector.persist = persist
    manifest = read(root / 'manifest.json')
    try:
        persist(root, status)
        require(all(collector.integrity_checks(root, manifest).values()), 'Preflight integrity failed')
        plan = read(root / 'collection_plan.json')
        require(plan['episodes'] == cases(), 'Fixed cases changed')
        reuse = plan['reuse_verification_sha256']
        require(bool(reuse) == status['cabinet_repair'], 'Unexpected reuse mode')
        for case in plan['episodes']:
            if case['id'] in reuse:
                row = dict(id=case['id'], reused_from=plan['repair_of'])
                status['results'].append(row)
                verify_export(root, case, status, row, reuse[case['id']])
            else:
                collect(root, case, status)
        require(all(collector.integrity_checks(root, manifest).values()), 'Collection integrity failed')
        output = root / 'dataset'
        require({p.stem for p in (output / 'episodes').glob('*.json')} == {e['id'] for e in cases()},
                'Incomplete or unexpected case set')
        summary = collector.assemble(output)
        require(summary['accepted_episodes'] == 4 and summary['examples'] ==
                sum(r['examples'] for r in status['results']), 'Combined dataset count mismatch')
        write(root / 'export_sha256.json', collector.file_inventory(output))
        status.update(state='completed', phase='finished', outcome=summary)
    except Exception:
        if status['results'] and status['results'][-1]['state'] != 'accepted':
            status['results'][-1]['state'] = 'rejected'
        status.update(state='failed', exception=traceback.format_exc())
        traceback.print_exc()
    finally:
        status['integrity'] = collector.integrity_checks(root, manifest)
        if not all(status['integrity'].values()):
            status['state'] = 'failed'
        status.update(current=None, child_pid=None, finished_berlin=now())
        persist(root, status)
        accepted = sum(row['state'] == 'accepted' for row in status['results'])
        with (PROJECT / 'progress.md').open('a') as log:
            log.write(f"\n- [{now()}] Compound TRAIN recovery collection {status['state']} "
                      f"at {status['phase']}. Accepted {accepted}/4 scripted cases across two starts. "
                      f"Integrity {status['integrity']}. No training, model calls or retries. "
                      f"Terminal review pending. See {REPAIR_REPORT if status.get('cabinet_repair') else REPORT} and {root}.\n")
    return int(status['state'] != 'completed')


def launch(root, repair=False):
    require(root.parent == RESULTS and root.name.startswith('coffee_compound_recovery_'),
            'Expected a separate project results directory')
    with (RESULTS / 'coffee_recovery_curriculum.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for job in read(RESULTS / 'background_followup/config.json')['jobs']:
            require(read(Path(job) / 'status.json')['state'] not in ('running', 'prepared', 'starting'),
                    'Another tracked worker is active')
        require(not subprocess.check_output(['nvidia-smi', '--query-compute-apps=pid',
                                             '--format=csv,noheader']).strip(), 'GPU busy')
        root.mkdir()
        prepare(root, repair)
        persist(root, dict(state='prepared', phase='launch', results=[], training_started=False,
                           new_optimizer_updates=0, model_calls=0, child_pid=None, cabinet_repair=repair))
        env = dict(os.environ, HOUSEHOLD_AGENT_PROJECT=str(PROJECT), PYTHONDONTWRITEBYTECODE='1',
                   HF_HUB_OFFLINE='1', HF_HUB_DISABLE_IMPLICIT_TOKEN='1')
        with (root / 'supervisor.log').open('w') as stream:
            process = subprocess.Popen([sys.executable, '-B', str(root / 'source' / Path(__file__).name),
                '--job', str(root), '--lock-fd', str(lock.fileno())], cwd=PROJECT, env=env,
                stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
                start_new_session=True, pass_fds=(lock.fileno(),))
        write(root / 'launch.json', dict(pid=process.pid, started_berlin=now(), job=str(root)))
        print(dict(job=str(root), pid=process.pid), flush=True)
        subprocess.run(['python3', '-B', str(PROJECT / 'scripts/check_background_progress.py'),
                        '--track', str(root)], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job', type=Path, required=True)
    parser.add_argument('--lock-fd', type=int)
    parser.add_argument('--repair-cabinets', action='store_true')
    args = parser.parse_args()
    job = args.job.resolve()
    if args.lock_fd is None:
        launch(job, args.repair_cabinets)
    else:
        sys.exit(run(job, args.lock_fd))
