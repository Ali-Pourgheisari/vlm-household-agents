#!/usr/bin/env python3
"""Repair the proven post-action audit counter on saved data; never run a model."""
import argparse
import copy
from datetime import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import traceback
from zoneinfo import ZoneInfo


def now():return datetime.now(ZoneInfo('Europe/Berlin')).isoformat(timespec='seconds')
def read(p):return json.loads(Path(p).read_text())
def write(p,v):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2)+'\n')
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()


def normalize_counter(value):
    """Only exclusion timestamps used the post-action +1; restore timestamps did not."""
    v=copy.deepcopy(value)
    if v['variant']!='explicit-find-availability-v1':raise ValueError('Unknown receipt schema')
    for event in v['events']:
        if event['event']=='excluded':
            if type(event['decision']) is not int or event['decision']<2:raise ValueError('Invalid original post-action timestamp')
            event['decision']-=1
        elif event['event']!='restored':raise ValueError('Unknown event type')
    for entry in v['blocked'].values():
        if type(entry['decision']) is not int or entry['decision']<2:raise ValueError('Invalid blocked timestamp')
        entry['decision']-=1
    return v


def require_exclusion_evidence(event,steps):
    if event['event']!='excluded':raise ValueError('Expected exclusion event')
    i=event['decision']-1
    if i<0 or i>=len(steps):raise ValueError('Exclusion outside actual plan')
    s=steps[i];name=event['object_type']
    expected='No candidate objects for action find with specifier Types: '+name
    log=s.get('log','')
    error=log.split('[STEP ERROR] ',1)[1].splitlines()[0] if '[STEP ERROR] ' in log else None
    if (s['action']!='find' or s.get('object')!=name or s.get('action_success') is not False
            or event['evidence']!=expected or error!=expected):
        raise ValueError('Exclusion lacks exact matching failed FIND evidence')


def verify(source,job):
    source=source.resolve();job=job.resolve()
    if source==job or source in job.parents or job in source.parents:raise ValueError('Repair output must be separate from preserved job')
    status=dict(state='running',phase='offline_audit',started_berlin=now(),source_job=str(source),
                model_calls=0,simulator_actions=0,new_optimizer_updates=0,default_changed=False)
    write(job/'status.json',status)
    reads={}
    def load(p):reads[str(p)]=sha(p);return read(p)
    try:
        manifest=load(source/'manifest.json');original_status=load(source/'status.json')
        if original_status['state']!='failed' or 'Exclusion lacks matching explicit failed FIND evidence' not in original_status['exception']:
            raise ValueError('Source is not the preserved known audit failure')
        spec=importlib.util.spec_from_file_location('preserved_availability',source/'source/candidate_availability.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        sys.path.insert(0,str(source/'source'))
        from coffee_start_matching import compare_capture_directories
        from run_coffee_availability import outcome,ARMS,TASKS
        c=load(source/'evaluation/comparison.json')
        if c['state']!='completed' or tuple(r['episode'] for r in c['tasks'])!=TASKS:raise ValueError('Incomplete fixed rollouts')
        event_path=source/'evaluation/inference_events.jsonl';reads[str(event_path)]=sha(event_path)
        events=[json.loads(line) for line in event_path.read_text().splitlines()]
        positions={arm:0 for arm in ARMS};rows=[];maps=[];audits=[]
        for row in c['tasks']:
            rebuilt={}
            for arm in ARMS:
                root=source/'evaluation'/(row['episode']+'_'+arm);saved=row[arm]
                p=Path(saved['plan']);plan=load(p);audit=load(root/'audit.json');steps=plan['steps']
                actual=False
                for e in audit['drink_events']:
                    if e['task']!=row['task_name']:continue
                    b=next((x for x in e['before']['objects'] if x['name']==e['object_name']),{})
                    a=next((x for x in e['after']['objects'] if x['name']==e['object_name']),{})
                    actual|=(e.get('action_context')=='drink' and e['result'] is True and e['admin_task'] is False
                             and b.get('objectType')=='Mug' and b.get('isPickedUp') is True
                             and b.get('isFilledWithLiquid') is True and b.get('fillLiquid')=='coffee'
                             and a.get('isFilledWithLiquid') is False)
                g=plan['goal'];complete=bool(g.get('state_goals')) and bool(g.get('put_away_goals')) and g.get('action_goals',{}).get('Drink Coffee') is True and all(x.get('outcome')=='success' for k in ('state_goals','location_goals','put_away_goals','contents_goals') for x in g.get(k,[])) and all(v is True for v in g.get('action_goals',{}).values())
                summary=dict(official_task_pass=not plan.get('task_failed',True),full_goals=complete,
                             actual_coffee_consumed=bool(actual),verified_full_success=not plan.get('task_failed',True) and complete and bool(actual),
                             steps=len(steps),failed_actions=sum(s.get('action_success') is not True for s in steps))
                if any(saved[k]!=v for k,v in summary.items()):raise ValueError('Saved task summary disagrees with raw plan/drink audit')
                if audit['status']!='complete' or not audit['manual_drink_audit_enabled']:raise ValueError('Incomplete physical coffee audit')
                console=root/'console.log';reads[str(console)]=sha(console)
                if 'Total:' not in console.read_text(errors='replace'):raise ValueError('Missing terminal official summary')
                patch=load(root/'runtime_variant.json')
                folder=p.parent/'state_feedback';records=sorted(folder.glob('decision_*.json'))
                if len(records)!=len(steps):raise ValueError('Missing counted prompts')
                after=sorted(folder.glob('availability_after_*.json'))
                counter_proof=None;availability=None
                if arm==ARMS[1]:
                    if sorted(patch['changed_files'])!=['AsgardBench/Model/candidate_availability.py','AsgardBench/Model/model_tester.py']:raise ValueError('Unexpected intervention files')
                    for rel,digest in patch['after_sha256'].items():
                        if sha(root/'benchmark'/rel)!=digest:raise ValueError('Actual patched private source changed')
                    tester=root/'benchmark/AsgardBench/Model/model_tester.py';reads[str(tester)]=sha(tester);code=tester.read_text()
                    before=code.index('target_availability.observe(');increment=code.index('step_count += 1',before);post=code.index('target_availability.after_action(',increment)
                    if not before<increment<post or 'action, object_type, player.scenario.step_error, step_count + 1)' not in code[post:post+200]:raise ValueError('Known source-level counter proof absent')
                    if [f.name for f in after]!=[f'availability_after_{i+1:04d}.json' for i in range(1,len(steps)+1)]:raise ValueError('Original after-record sequence is not exactly the proven +1 offset')
                    counter_proof=dict(source=str(tester),source_sha256=sha(tester),normalization='Only excluded-event/blocked timestamps and post-action filenames minus one; other fields unchanged',before_increment_line=code[:before].count('\n')+1,increment_line=code[:increment].count('\n')+1,post_action_line=code[:post].count('\n')+1)
                elif patch['changed_files']:raise ValueError('Control runtime changed')
                arm_events=[e for e in events if e['arm']==arm]
                for i,(f,step) in enumerate(zip(records,steps),1):
                    record=load(f);prompt=f.with_suffix('.txt');reads[str(prompt)]=sha(prompt)
                    event=arm_events[positions[arm]];positions[arm]+=1
                    if reads[str(prompt)]!=record['prompt_sha256'] or event['prompt_sha256']!=record['prompt_sha256']:raise ValueError('Actual prompt hash mismatch')
                    image=p.parent/step['image_filename'];reads[str(image)]=sha(image)
                    if event['images_previous_then_current_sha256'][-1]!=reads[str(image)] or event['response'].strip()!=step['model_response'].strip():raise ValueError('Actual image/response mismatch')
                    if record['previous_image']:
                        prev=p.parent/Path(record['previous_image']).name;reads[str(prev)]=sha(prev)
                        if reads[str(prev)]!=event['images_previous_then_current_sha256'][0]:raise ValueError('Previous image ordering/identity mismatch')
                    if arm==ARMS[1]:
                        raw=load(after[i-1]);norm=normalize_counter(raw);before_state=normalize_counter(record['target_availability'])
                        if availability is None:availability=module.CandidateAvailability(before_state['master_vocabulary'])
                        # This run has no restoration events; require exact temporal replay,
                        # not just matching the last receipt or accepting any +/-1 match.
                        if any(e['event']=='restored' for e in raw['events']):raise ValueError('Unexpected restore requires separate proof')
                        if before_state!=availability.snapshot():raise ValueError('Pre-action availability disagrees with complete temporal replay')
                        error=None
                        if step.get('action_success') is not True:
                            if '[STEP ERROR] ' not in step.get('log',''):raise ValueError('Missing exact step error')
                            error=step['log'].split('[STEP ERROR] ',1)[1].splitlines()[0]
                        availability.after_action(step['action'],step.get('object'),error,i)
                        if norm!=availability.snapshot():raise ValueError('Corrected post-action receipt disagrees with exact executor-error replay')
                        expected=[n for n in before_state['master_vocabulary'] if n not in before_state['blocked']]
                        region=prompt.read_text().rsplit('SECTION: AVAILABLE OBJECTS',1)[1].split('SECTION:',1)[0]
                        lines=[l.strip() for l in region.splitlines() if l.strip() and set(l.strip())!={'-'}]
                        if expected!=before_state['allowed_types'] or lines!=[', '.join(expected)]:raise ValueError('Offered/parser whitelist mismatch')
                        target=job/'normalized_receipts'/row['episode']/f'availability_after_{i:04d}.json';write(target,norm)
                        write(target.with_name(f'decision_{i:04d}_availability.json'),before_state)
                        maps.append(dict(task=row['episode'],actual_decision=i,raw_receipt=str(after[i-1]),raw_sha256=reads[str(after[i-1])],normalized_receipt=str(target),normalized_sha256=sha(target)))
                if arm==ARMS[1]:
                    for exclusion in availability.events:require_exclusion_evidence(exclusion,steps)
                    audits.append(dict(task=row['episode'],decisions=len(steps),events=availability.events,counter_proof=counter_proof))
                rebuilt[arm]=summary
            start=compare_capture_directories(Path(row[ARMS[0]]['initial_capture']),Path(row[ARMS[1]]['initial_capture']),c['start_matching_policy'])
            if start!=row['start_match_report'] or start['matched']!=row['matched_start']:raise ValueError('Saved start report not reproducible')
            rows.append(dict(task=row['episode'],results=rebuilt,start_match=start))
        if sum(positions.values())!=len(events):raise ValueError('Uncounted inference requests')
        out=outcome(c)
        integrity={k:dict(file_count=len(manifest[k]),mismatches=[p for p,h in manifest[k].items() if not Path(p).is_file() or sha(p)!=h]) for k in ('source_sha256','input_sha256')}
        if any(v['mismatches'] for v in integrity.values()):raise ValueError('Original frozen source/input integrity failed')
        if any(sha(p)!=h for p,h in reads.items()):raise ValueError('Original evidence changed during verification')
        write(job/'verified_outcome.json',out);write(job/'normalization_map.json',maps);write(job/'read_input_sha256.json',reads)
        result=dict(verified_berlin=now(),source_job=str(source),original_pipeline_state=original_status['state'],
                    original_pipeline_failure=original_status['exception'],outcome=out,
                    checks=dict(all_eight_raw_task_and_physical_coffee_summaries=True,all_four_start_reports_recomputed=True,
                                all_request_prompt_current_previous_image_response_receipts=True,all_counted_action_receipts=True,
                                complete_availability_temporal_replay=True,exact_explicit_failed_find_exclusion_evidence=True,
                                original_frozen_source_and_input_integrity=True,original_evidence_unchanged=True),
                    verified_requests=positions,context_audit=audits,integrity=integrity,tasks=rows,
                    model_calls=0,simulator_actions=0,new_optimizer_updates=0,default_changed=False)
        write(job/'verification.json',result)
        status.update(state='completed',phase='offline_verification_finished',outcome=out,integrity=integrity,
                      original_pipeline_remains_failed=True,verified_requests=positions,finished_berlin=now())
        write(job/'status.json',status);print(json.dumps(dict(job=str(job),outcome=out,verified_requests=positions,integrity=integrity),indent=2))
    except Exception:
        status.update(state='failed',exception=traceback.format_exc(),finished_berlin=now());write(job/'status.json',status);raise


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--source-job',required=True,type=Path);parser.add_argument('--job',required=True,type=Path);args=parser.parse_args();verify(args.source_job,args.job)
