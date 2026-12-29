#!/usr/bin/env python3
"""Four predeclared fresh TRAIN seeds; preserve old outcomes and gate continuation."""
import argparse
import copy
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import traceback

import collect_coffee_takeovers as collector
import complete_coffee_takeover_collection as completion
from coffee_training_common import PROJECT, now, read, write, sha

OLD = PROJECT / 'results/coffee_collection_completion_20261223T224704+0100'
CASES = tuple(dict(id=f'takeover_{n}', source_episode_id=f'brewing_seed_20261224{n:02d}',
    scene=scene, condition='empty', seed=2026122400+n, split='train', phase='brewing')
    for n, scene in zip(range(10,14), ('FloorPlan7','FloorPlan12','FloorPlan13','FloorPlan14')))


def declared_cases():
    return copy.deepcopy(list(CASES))


def verify_prior(old):
    status, plan, manifest = (read(old/name) for name in ('status.json','collection_plan.json','manifest.json'))
    expected_accepted = {'takeover_01','takeover_02','takeover_03','takeover_05','takeover_06'}
    rows = {r['id']:r for r in status['results']}
    if (status['state']!='completed' or status['phase']!='finished'
            or len(rows)!=9 or set(rows)!={f'takeover_{n:02d}' for n in range(1,10)}
            or {k for k,v in rows.items() if v['state']=='accepted'}!=expected_accepted
            or any(v['state']!='no_takeover' for k,v in rows.items() if k not in expected_accepted)
            or collector.coverage(status['results'])['accepted_by_phase']!={'preparation':2,'brewing':1,'cleanup':2}
            or status.get('training_started') is not False
            or not all(collector.integrity_checks(old,manifest).values())
            or plan.get('runtime_interface')!='frozen_v2'
            or plan.get('verification_protocol')!='functional_tape_v3'
            or plan.get('forced_student_errors') is not False):
        raise ValueError('Prior collection differs from declared preserved outcomes/protocol/integrity')
    return status, plan, manifest


def preserve_export(old, root, episode, result, old_plan, preserved, validate_only=False):
    """Keep exact export provenance even when it points to an earlier preserved recording."""
    from coffee_takeover_export import verify_bundle
    identity=episode['id'];bundle=root/'episodes'/identity
    native=read(bundle/'reference.json')['native_reference_steps']
    verified=verify_bundle(bundle,episode,native)
    verification_file=old/'dataset/verification'/(identity+'.json')
    saved=read(verification_file);data=read(old/'dataset/episodes'/(identity+'.json'))
    if (result.get('verification_sha256')!=sha(verification_file)
            or saved['source_trace_sha256']!=verified['source_trace_sha256']
            or data['episode']!=episode or len(data['samples'])!=result['examples']
            or len(data['provenance'])!=len(data['samples'])
            or len(verified['teacher_decisions'])!=len(data['samples'])):
        raise ValueError('Preserved verified export identity/count/hash differs')
    allowed_origins={str(old/'episodes'/identity)}
    if identity in old_plan.get('reused_recordings',{}):
        allowed_origins.add(old_plan['reused_recordings'][identity]['source_bundle'])
    live=read(bundle/'live/audit.json')
    for sample,origin,index in zip(data['samples'],data['provenance'],verified['teacher_decisions']):
        d=live['decisions'][index-1]
        expected=[{'from':'human','value':'<image>\n'*len(d['images'])+(bundle/'live'/d['prompt']).read_text()},
                  {'from':'gpt','value':d['response']}]
        if (sample['conversations']!=expected or origin['decision']!=index
                or origin['source_bundle'] not in allowed_origins
                or origin['source_trace_sha256']!=verified['source_trace_sha256']
                or origin['verification_sha256']!=sha(verification_file)
                or origin['prompt_sha256']!=d['prompt_sha256']
                or origin['image_sha256']!=d['image_sha256']
                or len(sample['image'])!=len(d['image_sha256'])):
            raise ValueError('Preserved export differs from actual teacher inputs/provenance')
        for relative,digest in zip(sample['image'],d['image_sha256']):
            original=(old/'dataset'/relative).resolve()
            if not original.is_relative_to((old/'dataset').resolve()) or sha(original)!=digest:
                raise ValueError('Preserved image hash/path invalid')
            if validate_only:continue
            target=root/'dataset'/relative
            if target.exists():
                if sha(target)!=digest:raise ValueError('Shared preserved image differs')
            else:completion.copy_preserved(original,target,preserved)
    if not validate_only:
        for directory in ('episodes','verification'):
            completion.copy_preserved(old/'dataset'/directory/(identity+'.json'),
                                      root/'dataset'/directory/(identity+'.json'),preserved)
    return verified


def render(root,status):
    intent=read(root/'extension_intent.json')
    lines=['# Additional natural brewing recovery collection — December 24, 2026','',
        f"Status: **{status['state']}**; phase **{status['phase']}**; updated {now()}.", '',
        'Preserve all nine earlier outcomes and the five accepted recoveries/129 teacher examples. '
        'Generate one native task at each fixed new seed in TRAIN kitchens7/12/13/14; clean-empty '
        'mug starts only. All four identities/seeds were fixed before generation or student inference. '
        'Attempt each once, retain no-takeover/failure outcomes, never force a student error or '
        'replace a case after observing its result. Only actual brewing-phase failures trigger '
        'the same teacher. Original native budgets, exact physical/temperature checks, original '
        'v2 prompts/media, functional-v3 comparison contract and fixed30-second first tape-response '
        'pacing remain declared. No new normalization or success override.', '',
        '| Case | Scene | Seed | Result | Teacher targets |','| --- | --- | ---: | --- | ---: |']
    results={r['id']:r for r in status['results']}
    for case in intent['additions']:
        row=results.get(case['id'],{})
        lines.append(f"| {case['id']} | {case['scene']} | {case['seed']} | {row.get('state','pending')} | {row.get('examples','—')} |")
    for key in ('coverage','dataset','integrity','training_launch','exception'):
        if key in status:lines += ['',f'{key}: `{status[key]}`','']
    lines += ['', 'The collection itself performs zero optimizer updates. Only a completed collection '
        'with at least two verified recoveries per phase, enough targets and intact artifacts permits '
        'a new launch of the previously authorized fixed540-example training pipeline. The parent '
        'balanced adapter, training settings, five-update smoke and nine-task retention/held-out '
        'evaluation remain fixed. Old failed training gate and all old collection outcomes remain '
        'preserved. Natural failure/recording success is not guaranteed.', '',
        f'Artifacts: `{root}`; prior provenance, fixed intent, native-generation audits, live/tape traces, '
        'data exports and continuation launch. Training report: '
        f'`{intent["training_report"]}`.', '']
    text='\n'.join(lines);(root/'report.md').write_text(text)
    Path(intent['report_file']).write_text(text)


def persist(root,status):
    status['updated_berlin']=now();status['coverage']=collector.coverage(status['results'])
    if status['state']=='failed' or not all(status.get('integrity',{}).values()):
        status['coverage']['ready_for_training_data']=False
    write(root/'status.json',status);render(root,status)


def prepare_native(root,case,frozen,manifest,status,env):
    from verify_coffee_teacher import snapshot,summarize
    from coffee_functional_replay import NORMALIZATION_CONTRACT
    from coffee_replay_timing import PASSIVE_RESPONSE_DELAY_POLICY
    native_root=root/'native_generation'/case['id'];work=native_root/'generate'
    snapshot(frozen,work/'benchmark')
    manifest['runtime_benchmark_sha256'][str(work/'benchmark')]=collector.file_inventory(work/'benchmark')
    write(root/'manifest.json',manifest)
    command=['xvfb-run','-a','uv','run','--project',str(work/'benchmark'),'--no-sync','python','-B',
        str(root/'source/verify_coffee_teacher.py'),'--worker','generate','--bundle',str(native_root),
        '--scene',case['scene'],'--condition','empty','--seed',str(case['seed']),'--path-compat']
    child_env=dict(env,ASGARDBENCH_DATA_DIR=str(work/'dataset'),ASGARDBENCH_TEST_DIR=str(work/'Test'),
        PYTHONPATH=str(work/'benchmark'),ASGARDBENCH_QUIET='1',OPENAI_BASE_URL='http://127.0.0.1:1/v1',OPENAI_API_KEY='unused')
    status.update(phase='native_generation',current=case)
    with (work/'console.log').open('w') as stream:
        process=subprocess.Popen(command,cwd=work/'benchmark',env=child_env,stdout=stream,
            stderr=subprocess.STDOUT,start_new_session=True)
        status['child_pid']=process.pid;deadline=time.monotonic()+900
        try:
            while process.poll() is None:
                persist(root,status)
                if time.monotonic()>deadline:raise TimeoutError('Fixed native generation timed out; no replacement')
                time.sleep(10)
        except BaseException:
            collector.stop_process_group(process);raise
    status['child_pid']=None
    summary=summarize(native_root)['generate']
    if process.returncode or summary.get('status')!='complete' or not summary.get('full_task_pass') or not summary.get('verified_coffee_events'):
        raise ValueError('Native teacher generation failed; no replacement or model attempt')
    candidates=list((work/'dataset').glob('*/plan.json'))
    if len(candidates)!=1:raise ValueError('Expected one native reference')
    native_path=candidates[0];reference,count=collector.stripped_reference(read(native_path))
    if reference['scene']!=case['scene']:raise ValueError('Generated TRAIN scene changed')
    generation=dict(scene=case['scene'],condition='empty',parent_random_seed=case['seed'],
        scope='native generation only; learner recovery still requires independent live/tape acceptance',
        summary=dict(generate=summary,ready_for_recording=False))
    write(native_root/'verification.json',generation)
    episode=dict(case,source_bundle=str(native_root),native_plan=str(native_path),native_plan_sha256=sha(native_path))
    bundle=root/'episodes'/case['id'];bundle.mkdir()
    shutil.copyfile(native_path,bundle/'native_plan.json')
    write(bundle/'config.json',read(collector.LOCK)['config'])
    write(bundle/'reference.json',dict(episode=episode,native_reference_steps=count,source_snapshot_unchanged=True,
        native_plan_sha256=sha(native_path),initial_pose=reference['initial_pose'],verification_protocol='functional_tape_v3',
        functional_normalization_contract=copy.deepcopy(NORMALIZATION_CONTRACT),
        response_timing_policy=copy.deepcopy(PASSIVE_RESPONSE_DELAY_POLICY)))
    for phase in ('live','tape'):
        details=collector.prepare_phase(bundle,phase,frozen,reference)
        manifest['runtime_benchmark_sha256'][str(bundle/phase/'benchmark')]=details['initial_benchmark_sha256']
        manifest['preserved_input_sha256'][details['reference']]=details['reference_sha256']
    for path in [native_path,work/'audit.json',native_root/'verification.json',
                 bundle/'native_plan.json',bundle/'config.json',bundle/'reference.json']:
        path.chmod(0o444);manifest['preserved_input_sha256'][str(path)]=sha(path)
    write(root/'manifest.json',manifest)
    return episode


def run(root):
    from coffee_takeover_export import export_bundle
    from coffee_takeover_dataset import collection_ready
    intent=read(root/'extension_intent.json');plan=read(root/'collection_plan.json');manifest=read(root/'manifest.json')
    status=dict(state='running',phase='reverify_preserved',pid=os.getpid(),started_berlin=now(),results=[],
        current=None,child_pid=None,training_started=False,new_optimizer_updates=0)
    server=None
    env=dict(os.environ,HOUSEHOLD_AGENT_PROJECT=str(PROJECT),PYTHONDONTWRITEBYTECODE='1',HF_HUB_OFFLINE='1',
        HF_HUB_DISABLE_IMPLICIT_TOKEN='1',TOKENIZERS_PARALLELISM='false')
    try:
        status['integrity']=collector.integrity_checks(root,manifest)
        if not all(status['integrity'].values()):raise ValueError('Preserved extension integrity failed')
        old=Path(intent['source_collection']);old_status,old_plan,_=verify_prior(old)
        if intent['additions']!=declared_cases() or plan['episodes']!=old_plan['episodes']:
            raise ValueError('Declared fresh seeds or preserved nine-case prefix changed')
        outcomes={r['id']:r for r in old_status['results']}
        for episode in plan['episodes']:
            row=copy.deepcopy(outcomes[episode['id']]);bundle=root/'episodes'/episode['id']
            if row['state']=='accepted':
                preserve_export(old,root,episode,row,old_plan,manifest['preserved_input_sha256'])
            elif collector.live_gate(bundle)[0]!='no_takeover':raise ValueError('Historical no-takeover changed')
            status['results'].append(row)
        status['dataset']=collector.assemble(root/'dataset');write(root/'manifest.json',manifest)
        status['integrity']=collector.integrity_checks(root,manifest);persist(root,status)
        frozen,_=collector.verify_archive(read(collector.LOCK))
        additions=[]
        for case in intent['additions']:
            additions.append(prepare_native(root,case,frozen,manifest,status,env))
        plan['episodes']+=additions;write(root/'collection_plan.json',plan)
        (root/'collection_plan.json').chmod(0o444)
        manifest['preserved_input_sha256'][str(root/'collection_plan.json')]=sha(root/'collection_plan.json')
        write(root/'manifest.json',manifest)
        with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        server=completion.start_server(root,port,status,env,persist_fn=persist)
        for episode in additions:
            row=dict(id=episode['id'],phase='brewing',state='rejected');bundle=root/'episodes'/episode['id']
            try:
                if server.poll() is not None:raise RuntimeError('Model server stopped')
                row['live_exit_code']=completion.run_worker(root,episode,'live',port,status,env,persist_fn=persist)
                row['state'],row['reason']=collector.live_gate(bundle)
                if row['live_exit_code']:row.update(state='rejected',reason='Official live worker failed; no retry')
                if row['state']=='ready_for_tape':
                    row['tape_exit_code']=completion.run_worker(root,episode,'tape',port,status,env,persist_fn=persist)
                    if row['tape_exit_code']:raise ValueError('Independent official tape failed; strict gates retained')
                    row.update(export_bundle(bundle,root/'dataset',episode,read(bundle/'reference.json')['native_reference_steps']))
                    row.update(state='accepted',reason='Verified natural brewing recovery and full original task')
            except Exception:row.update(state='rejected',reason=traceback.format_exc())
            row['finished_berlin']=now();status['results'].append(row)
            status['dataset']=collector.assemble(root/'dataset');status.update(current=None,phase='between_cases')
            status['integrity']=collector.integrity_checks(root,manifest);persist(root,status)
        status.update(state='completed',phase='finished')
    except Exception:status.update(state='failed',exception=traceback.format_exc());traceback.print_exc()
    finally:
        if server is not None:collector.stop_process_group(server)
        status['integrity']=collector.integrity_checks(root,manifest)
        if not all(status['integrity'].values()):status['state']='failed'
        status.update(current=None,child_pid=None,finished_berlin=now());persist(root,status)
        with (PROJECT/'progress.md').open('a') as log:
            log.write(f"\n- [{now()}] Fresh TRAIN-seed brewing extension finalized {status['state']}; coverage{status['coverage']}; "
                f"data{status.get('dataset')}; integrity{status['integrity']}. All old outcomes and new attempts preserved at {root}/status.json. "
                'No forced learner error, case replacement, tolerance change or optimizer update during collection.\n')
    if collection_ready(status):
        # Release the collector/server before the unchanged training pipeline acquires the GPU.
        status['collection_pid']=status.pop('pid');status.pop('server_pid',None);status.pop('server_port',None)
        status['training_launch']=dict(state='delegated_after_collection_gate',job=intent['training_job'])
        persist(root,status)
        command=[str(root/'.venv/bin/python'),'-B',str(root/'source/run_coffee_takeover_training.py'),
            '--job',intent['training_job'],'--collection',str(root),'--source-dir',str(root/'source'),
            '--report-file',intent['training_report']]
        with (root/'training_launch.log').open('w') as stream:
            done=subprocess.run(command,cwd=PROJECT,env=env,stdout=stream,stderr=subprocess.STDOUT,timeout=300)
        # Training captures status.json as immutable data provenance. Never change it
        # after handing off, even if the child starts before this launcher returns.
        write(root/'training_launch_result.json',dict(exit_code=done.returncode,job=intent['training_job'],finished_berlin=now()))
    return 0 if status['state']=='completed' else 1


def prepare(root,old=OLD):
    from run_coffee_takeover_training import EXTRA_SOURCES
    old_status,old_plan,old_manifest=verify_prior(old)
    parent=read(collector.PARENT/'pilot/result.json')
    if old_plan['student_adapter_sha256']!=parent['adapter_sha256'] or sha(collector.PARENT/'pilot/adapter/adapter_model.safetensors')!=parent['adapter_sha256']:
        raise ValueError('Balanced collection policy changed')
    root.mkdir(parents=True,exist_ok=False)
    for name in ('checkpoint','.venv'):(root/name).symlink_to(collector.BASE/name,target_is_directory=True)
    shutil.copytree(collector.PARENT/'pilot/adapter',root/'pilot/adapter')
    names=tuple(dict.fromkeys(collector.SOURCES+completion.EXTRA_SOURCES+EXTRA_SOURCES+('extend_coffee_brewing_collection.py',)))
    (root/'source').mkdir()
    for name in names:
        shutil.copyfile(PROJECT/'scripts'/name,root/'source'/name);(root/'source'/name).chmod(0o444)
    preserved=dict(old_manifest['preserved_input_sha256'])
    preserved.update(old_manifest['source_sha256']);preserved.update(old_manifest['frozen_source_sha256'])
    for relative in ('collection_plan.json','status.json','manifest.json','experiment_plan.json'):
        completion.copy_preserved(old/relative,root/'prior_collection'/relative,preserved)
    reused={}
    results={r['id']:r for r in old_status['results']}
    for episode in old_plan['episodes']:
        identity=episode['id'];source=old/'episodes'/identity;target=root/'episodes'/identity
        for name in ('reference.json','native_plan.json','config.json'):
            completion.copy_preserved(source/name,target/name,preserved)
        completion.copy_phase_evidence(source,target,'live',preserved)
        if results[identity]['state']=='accepted':completion.copy_phase_evidence(source,target,'tape',preserved)
        event=old_plan.get('reused_recordings',{}).get(identity,{}).get('student_api_log')
        event=Path(event) if event else old/'evaluation/inference_events.jsonl'
        completion.attest_student_events(source,event);preserved[str(event)]=sha(event)
        reused[identity]=dict(source_bundle=str(source),student_api_log=str(event),student_api_log_sha256=sha(event))
        if results[identity]['state']=='accepted':
            preserve_export(old,root,episode,results[identity],old_plan,preserved,validate_only=True)
    (root/'evaluation').mkdir()
    shutil.copyfile(old/'evaluation/inference_events.jsonl',root/'evaluation/inference_events.jsonl')
    write(root/'experiment_plan.json',read(old/'experiment_plan.json'))
    report_file=PROJECT/'reports/coffee_brewing_extension_2026-12-24.md'
    training_job=root.parent/(root.name.replace('coffee_brewing_extension_','coffee_takeover_training_'))
    intent=dict(created_berlin=now(),source_collection=str(old),additions=declared_cases(),
        report_file=str(report_file),training_job=str(training_job),
        training_report=str(PROJECT/'reports/coffee_takeover_training_2026-12-24.md'),
        fixed_coverage_required=dict(preparation=2,brewing=2,cleanup=2),
        all_four_attempted_once=True,no_forced_errors=True,no_outcome_selected_replacements=True,
        source_policy_adapter_sha256=parent['adapter_sha256'],training_settings_unchanged=True)
    write(root/'extension_intent.json',intent);(root/'extension_intent.json').chmod(0o444)
    plan=dict(created_berlin=now(),project=str(PROJECT),report_file=str(report_file),episodes=copy.deepcopy(old_plan['episodes']),
        student_adapter_sha256=parent['adapter_sha256'],runtime_interface='frozen_v2',forced_student_errors=False,
        verification_protocol='functional_tape_v3',reused_recordings=reused,source_collection=str(old),
        training_started=False,new_optimizer_updates=0)
    write(root/'collection_plan.json',plan)
    for path in [root/'extension_intent.json',root/'experiment_plan.json',collector.LOCK,collector.PARENT/'pilot/result.json',
                 *list((root/'pilot/adapter').glob('*'))]:
        if path.is_file():path.chmod(0o444) if path.is_relative_to(root) else None;preserved[str(path)]=sha(path)
    manifest=dict(source_sha256={str(p):sha(p) for p in (root/'source').iterdir()},
        preserved_input_sha256=preserved,frozen_source_sha256=old_manifest['frozen_source_sha256'],runtime_benchmark_sha256={})
    write(root/'manifest.json',manifest)
    persist(root,dict(state='prepared',phase='awaiting_launch',results=[],training_started=False,new_optimizer_updates=0,
        integrity=collector.integrity_checks(root,manifest)))
    return intent


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--job',type=Path,required=True)
    parser.add_argument('--run',action='store_true');args=parser.parse_args();root=args.job.resolve()
    if args.run:sys.exit(run(root))
    prepare(root)
    env=dict(os.environ,HOUSEHOLD_AGENT_PROJECT=str(PROJECT),PYTHONDONTWRITEBYTECODE='1')
    with (root/'supervisor.log').open('w') as stream:
        process=subprocess.Popen([str(root/'.venv/bin/python'),'-B',str(root/'source'/Path(__file__).name),
            '--job',str(root),'--run'],cwd=PROJECT,env=env,stdout=stream,stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,start_new_session=True)
    write(root/'launch.json',dict(pid=process.pid,started_berlin=now(),job=str(root)))
    print(dict(pid=process.pid,job=str(root)))
