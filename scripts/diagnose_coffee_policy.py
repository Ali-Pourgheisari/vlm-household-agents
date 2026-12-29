#!/usr/bin/env python3
"""Fixed saved-input diagnostic: base vs retained adapter and history case only.

No simulator, training, task-success evaluation, or runtime deployment occurs.
"""
import argparse
import collections
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import traceback
from coffee_training_common import PROJECT, now, read, write, sha

PREVIOUS=PROJECT/'results/coffee_candidate_availability_20261226T005358+0100'
PARENT=PROJECT/'results/coffee_balanced_recovery_20261221T133805+0100'
BASE=PROJECT/'results/coffee_qlora_20261218T161457+0100'
REPORT=PROJECT/'reports/coffee_policy_diagnosis_2026-12-26.md'
WEIGHT_SHA='9af20b5e1550d75964f6174f7e47fc1b70eddc0aa6b6333ff429dc9c88ef8813'
ACTIONS={'CLEAN','CLOSE','EMPTY','DRINK','FIND','OPEN','PICKUP','PUT','SLICE','SPRAY','TOGGLE_OFF','TOGGLE_ON'}
SPECS=(
 ('phase_after_wash','original_16','current_runtime',24,'phase_review'),
 ('occupied_hand','original_16','current_runtime',12,'known_invalid'),
 ('absent_original','original_16','current_runtime',29,'known_invalid'),
 ('absent_filtered','original_16','candidate_availability',29,'known_invalid'),
 ('control_release','extra_dirty_19','current_runtime',20,'observed_success_control'),
 ('control_drink','heldout_prefilled_16','current_runtime',3,'observed_success_control'),
)


def history_span(prompt):
    start=prompt.rfind('HISTORY OF ATTEMPTED ACTIONS:')
    if start<0:return None
    m=re.match(r'(HISTORY OF ATTEMPTED ACTIONS:[ \t]*\r?\n)(.*?)(?=\r?\n[ \t]*\r?\n|\Z)',prompt[start:],re.S)
    if not m:raise ValueError('Unrecognized actual action-history structure')
    return start+m.start(2),start+m.end(2)


def history_text(prompt):
    span=history_span(prompt)
    return prompt[span[0]:span[1]] if span else ''


def training_case(prompt):
    span=history_span(prompt)
    if span is None:return prompt
    old=prompt[span[0]:span[1]]
    new=re.sub(r'(?m)^(\s*\d+\.\s+)([A-Za-z_]+)(?=\s+\S+)',
        lambda m:m[1]+(m[2].lower() if m[2].upper() in ACTIONS else m[2]),old)
    return prompt[:span[0]]+new+prompt[span[1]:]


def objects_offered(prompt):
    region=prompt.rsplit('SECTION: AVAILABLE OBJECTS',1)[1].split('SECTION:',1)[0]
    lines=[x.strip() for x in region.splitlines() if x.strip() and set(x.strip())!={'-'}]
    if len(lines)!=1:raise ValueError('Expected one actual offered-type line')
    return lines[0].split(', ')


def dataset_audit(dataset):
    examples=read(dataset/'train.json');provenance=read(dataset/'train_provenance.json')
    if len(examples)!=len(provenance):raise ValueError('Training provenance mismatch')
    counts=collections.Counter();styles=collections.defaultdict(collections.Counter);bad_pickups=[];early_storage=[]
    for i,(example,p) in enumerate(zip(examples,provenance)):
        text=example['conversations'][0]['value'];answer=example['conversations'][-1]['value']
        hist=history_text(text.rsplit('SECTION: YOUR TASK',1)[-1]);words=re.findall(r'^\s*\d+\.\s+([A-Za-z_]+)\s+\S+',hist,re.M)
        style='empty' if not words else 'lowercase' if all(w==w.lower() for w in words) else 'uppercase' if all(w==w.upper() for w in words) else 'mixed'
        styles[p['training_source']][style]+=1
        for key,token in [('any_failure','Failure:'),('missing_candidate','No candidate objects'),('visibility_failure','not visible'),('occupied_hand_failure','Pickup rejected:')]:counts[key]+=token.lower() in hist.lower()
        state=text.rsplit('SECTION: VERIFIED CURRENT STATE',1)[-1] if 'SECTION: VERIFIED CURRENT STATE' in text else ''
        hold=re.search(r'^Holding:\s*(.*)$',state,re.M);hand=re.search(r'^Hand available:\s*(.*)$',state,re.M)
        if re.search(r'Action:\s*PICKUP\s+',answer,re.I) and hand and hand[1].strip()=='no':bad_pickups.append(i)
        drank=bool(re.search(r'^\s*\d+\.\s+DRINK\s+Mug\s+Success\s*$',hist,re.M|re.I))
        if hold and hold[1].strip()=='Mug' and re.search(r'Action:\s*PUT\s+(Fridge|Cabinet)',answer,re.I) and not drank:early_storage.append(i)
    return dict(train_examples=len(examples),unique_episode_sources=len({(p.get('source_bundle'),p.get('episode_id')) for p in provenance}),
        training_scenes=sorted({p['scene'] for p in provenance}),
        training_sources=dict(collections.Counter(p['training_source'] for p in provenance)),
        history_styles={k:dict(v) for k,v in styles.items()},dynamic_history_failure_coverage=dict(counts),
        pickup_labels_with_occupied_hand=bad_pickups,mug_storage_labels_without_prior_recorded_drink=early_storage,
        scope='Original retained adapter data only; static examples excluded from history counts; these two label checks do not certify every label')


def classify(response,case,offered):
    m=re.fullmatch(r'Action:\s*([A-Za-z_]+)\s+([A-Za-z][A-Za-z0-9_]*)\s*',response)
    if not m or m[1].upper() not in ACTIONS:
        return dict(format_supported=False,violations=['unscorable_format'],historical_response_match=False,
                    observed_success_command_match=False if case['kind']=='observed_success_control' else None,
                    alternative_requires_simulator_verification=True,task_success=None)
    action,target=m[1].upper(),m[2];violations=[]
    known={n.lower():n for n in offered+case['known_unavailable_types']}
    target=known.get(target.lower(),target)
    if target not in offered:violations.append('target_not_offered')
    if case['hand_occupied'] and action=='PICKUP':violations.append('pickup_with_occupied_hand')
    if target in case['known_unavailable_types']:violations.append('known_unavailable_target')
    matched=response==case['historical_response']
    return dict(format_supported=True,action=action,target=target,violations=violations,
        historical_response_match=matched,
        observed_success_command_match=matched if case['kind']=='observed_success_control' else None,
        alternative_requires_simulator_verification=not violations and not (matched and case['kind']=='observed_success_control'),
        task_success=None)


def integrity(root):
    m=read(root/'manifest.json')
    return {k:all(Path(p).is_file() and sha(p)==h for p,h in m[k].items()) for k in ('source_sha256','input_sha256')}


def summarize(rows,cases):
    expected={(c['id'],a,v) for c in cases for a in ('base','current_adapter') for v in ('original','training_case')}
    if len(rows)!=24 or len(expected)!=24 or {(r['case'],r['weight_arm'],r['history_variant']) for r in rows}!=expected:
        raise ValueError('Incomplete or changed fixed 24-prediction diagnostic')
    reproduced=[r for r in rows if r['weight_arm']=='current_adapter' and r['history_variant']=='original']
    return dict(recorded_current_predictions_reproduced=sum(r['classification']['historical_response_match'] for r in reproduced),
        recorded_current_predictions_total=len(cases),
        original_failure_attribution_eligible=all(r['classification']['historical_response_match'] for r in reproduced),
        task_success_measured=False,deployment_recommendation='retain current; diagnostic is not an evaluation/adoption gate',
        scope='six selected saved states, base-vs-adapter and history-casing factors; alternative commands are unverified, not teacher labels')


def persist(root,status):
    status['updated_berlin']=now();write(root/'status.json',status)
    lines=['# Coffee policy diagnosis — 2026-12-26','',f"Status: **{status['state']}**; phase **{status['phase']}**; updated {now()}.",'',
        'A fixed diagnostic of six saved decisions, not another full task rollout. Same exact saved images, '
        'same forced Action: prefix, greedy decoding and24-token cap. Two weight conditions (retained '
        'adapter enabled versus disabled) and two prompt conditions (original versus only actual history '
        'action verbs changed to the lowercase used in training).24predictions total. No simulator, '
        'training, new policy deployment or adaptive retry.', '',
        'Questions: does disabling the adapter change repeated invalid choices? Does matching the '
        'training history casing change them? The six recorded current predictions must reproduce '
        'before attributing any difference to the original failures. A different command is not '
        'automatically valid or a completed task.', '']
    p=root/'dataset_audit.json'
    if p.exists():
        d=read(p);lines += [f"Training audit: {d['train_examples']}examples; dynamic failure coverage {d['dynamic_history_failure_coverage']}; history styles {d['history_styles']}.",'',
            'Current inference pre-fills Action: and returns a single action line, with no generated '
            'plan or memory used by this endpoint. This is a declared action-only policy interface, '
            'not evidence of an underlying cause on its own.','']
    results=root/'predictions.json'
    if results.exists():
        rows=read(results);lines += ['| Saved case | Weights | History | Action | Observed violations |','| --- | --- | --- | --- | --- |']
        for r in rows:lines.append('| '+r['case']+' | '+r['weight_arm']+' | '+r['history_variant']+' | '+r['response']+' | '+(', '.join(r['classification']['violations']) or 'none detected; execution unverified')+' |')
        lines.append('')
    for k in ('outcome','integrity','exception'):
        if k in status:lines += [f'{k}: `{status[k]}`','']
    lines += [f'Artifacts: `{root}`. Training dataset and original episodes remain unchanged.','']
    text='\n'.join(lines);(root/'report.md').write_text(text);REPORT.write_text(text)


def run(root):
    status=dict(state='running',phase='loading_model',pid=os.getpid(),started_berlin=now(),
                training_started=False,new_optimizer_updates=0,simulator_actions=0,predictions_completed=0)
    rows=[]
    try:
        if not all(integrity(root).values()):raise ValueError('Frozen diagnostic preflight failed')
        gpu=subprocess.run(['nvidia-smi','--query-compute-apps=pid','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True)
        if gpu.stdout.strip():raise ValueError('GPU busy; refuse overlapping model jobs')
        persist(root,status)
        import torch
        from PIL import Image
        from coffee_training_common import load_model,load_processor,generate_messages
        torch.set_num_threads(4)
        model=load_model(root,training=False,adapter_path=root/'adapter').eval();processor=load_processor(root)
        plan=read(root/'experiment_plan.json');cases=plan['diagnostic']['cases'];deadline=time.monotonic()+1800
        for n,case in enumerate(cases):
            variants=['original','training_case'] if n%2==0 else ['training_case','original']
            for k,variant in enumerate(variants):
                arms=['current_adapter','base'] if (n+k)%2==0 else ['base','current_adapter']
                for arm in arms:
                    if time.monotonic()>deadline:raise TimeoutError('Diagnostic exceeded30minutes; no retry')
                    status.update(phase='saved_input_predictions',current_case=case['id'],weight_arm=arm,history_variant=variant)
                    persist(root,status)
                    directory=root/'cases'/case['id'];prompt_path=directory/(variant+'.txt');prompt=prompt_path.read_text()
                    paths=[directory/name for name in ['previous.png','current.png']]
                    images=[Image.open(p).convert('RGB') for p in paths]
                    message={'role':'user','content':[{'type':'image','image':image} for image in images]+[{'type':'text','text':prompt}]}
                    model.set_adapter('default');model.eval()
                    started=time.monotonic();response=generate_messages(model,processor,[message],base=arm=='base')
                    row=dict(case=case['id'],weight_arm=arm,history_variant=variant,response=response,
                        prompt_sha256=sha(prompt_path),images_previous_then_current_sha256=[sha(p) for p in paths],
                        elapsed_seconds=round(time.monotonic()-started,3),completed_berlin=now(),
                        classification=classify(response,case,objects_offered(prompt)))
                    rows.append(row);write(root/'predictions.json',rows)
                    status['predictions_completed']=len(rows);persist(root,status)
        status['outcome']=summarize(rows,cases);write(root/'outcome.json',status['outcome'])
        status.update(state='completed',phase='diagnostic_finished')
    except Exception:
        status.update(state='failed',exception=traceback.format_exc());traceback.print_exc()
    finally:
        status['integrity']=integrity(root)
        if not all(status['integrity'].values()):status['state']='failed'
        status['finished_berlin']=now();persist(root,status)
        with (PROJECT/'progress.md').open('a') as f:f.write(f"\n- [{now()}] Saved-input policy diagnostic finalized{status['state']}; predictions{len(rows)}/24; outcome{status.get('outcome')}; integrity{status['integrity']}. Evidence{root}; report reports/{REPORT.name}. No simulator/training/default changes.\n")
    return 0 if status['state']=='completed' else 1


def prepare(root):
    gpu=subprocess.run(['nvidia-smi','--query-compute-apps=pid','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True)
    if gpu.stdout.strip():raise ValueError('GPU busy; no duplicate model worker')
    root.mkdir(parents=True,exist_ok=False);(root/'source').mkdir()
    manifest=read(PREVIOUS/'manifest.json');preserved=dict(manifest['input_sha256'])
    for group in ('source_sha256','input_sha256'):
        for p,h in manifest[group].items():
            if sha(p)!=h:raise ValueError('Preserved source/input drift: '+p)
    shutil.copyfile(__file__,root/'source/diagnose_coffee_policy.py')
    shutil.copyfile(PREVIOUS/'source/coffee_training_common.py',root/'source/coffee_training_common.py')
    for p in (root/'source').iterdir():p.chmod(0o444)
    for name in ('checkpoint','.venv'):(root/name).symlink_to(BASE/name,target_is_directory=True)
    shutil.copytree(PREVIOUS/'adapters/current_runtime',root/'adapter')
    for p in (root/'adapter').iterdir():
        if p.is_file():p.chmod(0o444);preserved[str(p)]=sha(p)
    if sha(root/'adapter/adapter_model.safetensors')!=WEIGHT_SHA:raise ValueError('Retained weight changed')
    dataset=PARENT/'dataset';dataset_manifest=read(PARENT/'pipeline_manifest.json')['dataset_sha256']
    for name in ('train.json','train_provenance.json','summary.json'):
        p=dataset/name
        if sha(p)!=dataset_manifest[str(p)]:raise ValueError('Retained training dataset changed')
        preserved[str(p)]=sha(p)
    write(root/'dataset_audit.json',dataset_audit(dataset));preserved[str(root/'dataset_audit.json')]=sha(root/'dataset_audit.json')
    comparison=read(PREVIOUS/'evaluation/comparison.json');by_id={r['episode']:r for r in comparison['tasks']}
    supplied=[]
    for row in comparison['tasks']:
        for arm in ('current_runtime','candidate_availability'):
            p=Path(row[arm]['plan']);preserved[str(p)]=sha(p);supplied.extend(read(p)['steps'])
    write(root/'interface_audit.json',dict(recorded_actions=len(supplied),single_line_action_responses=sum(s['model_response'].startswith('Action:') and '\n' not in s['model_response'] for s in supplied),generated_memory_updates=sum(s.get('updated_memory') not in (None,'',{},[]) for s in supplied),decoding_source=str(root/'source/coffee_training_common.py'),declared_assistant_prefill='Action:',declared_max_new_tokens=24,training_started=False))
    preserved[str(root/'interface_audit.json')]=sha(root/'interface_audit.json')
    event_path=PREVIOUS/'evaluation/inference_events.jsonl';events=[json.loads(line) for line in event_path.read_text().splitlines()];preserved[str(event_path)]=sha(event_path)
    cases=[]
    for name,episode,arm,decision,kind in SPECS:
        p=Path(by_id[episode][arm]['plan']);plan=read(p);step=plan['steps'][decision-1]
        f=p.parent/'state_feedback'/f'decision_{decision:04d}.json';record=read(f);prompt_path=f.with_suffix('.txt');prompt=prompt_path.read_text()
        if sha(prompt_path)!=record['prompt_sha256']:raise ValueError('Saved prompt hash mismatch')
        prev=p.parent/Path(record['previous_image']).name;cur=p.parent/step['image_filename'];hashes=[sha(prev),sha(cur)]
        if not any(e['arm']==arm and e['prompt_sha256']==sha(prompt_path) and e['images_previous_then_current_sha256']==hashes and e['response']==step['model_response'] for e in events):raise ValueError('Saved case has no exact inference-server receipt')
        normalized=training_case(prompt)
        if normalized==prompt:raise ValueError('Selected case has no uppercase actual action history')
        directory=root/'cases'/name;directory.mkdir(parents=True)
        for source,target in [(prompt_path,directory/'original.txt'),(prev,directory/'previous.png'),(cur,directory/'current.png')]:
            shutil.copyfile(source,target);preserved[str(source)]=sha(source);preserved[str(target)]=sha(target)
        (directory/'training_case.txt').write_text(normalized);preserved[str(directory/'training_case.txt')]=sha(directory/'training_case.txt')
        preserved[str(f)]=sha(f);preserved[str(p)]=sha(p)
        unavailable=['SaltShaker'] if name.startswith('absent_') else []
        if unavailable and 'No candidate objects for action find with specifier Types: SaltShaker'!=record['last_failure']:raise ValueError('Missing explicit no-candidate fact')
        held=record['state']['inventory_known'] and record['state']['hand_available'] is False
        if name=='occupied_hand' and not held:raise ValueError('Missing occupied-hand evidence')
        if kind=='observed_success_control' and step['action_success'] is not True:raise ValueError('Control action not successful')
        cases.append(dict(id=name,source_episode=episode,source_arm=arm,source_decision=decision,
            source_plan=str(p),source_feedback=str(f),kind=kind,historical_response=step['model_response'],
            historical_action_success=step['action_success'],hand_occupied=held,known_unavailable_types=unavailable,
            image_sha256=hashes,original_prompt_sha256=sha(prompt_path),training_case_prompt_sha256=sha(directory/'training_case.txt')))
    a=root/'cases/absent_original';b=root/'cases/absent_filtered'
    if [sha(a/n) for n in ('previous.png','current.png')]!=[sha(b/n) for n in ('previous.png','current.png')]:raise ValueError('Paired availability cases have different images')
    before=(a/'original.txt').read_text();after=(b/'original.txt').read_text()
    old=', '.join(objects_offered(before));new=', '.join(n for n in objects_offered(before) if n!='SaltShaker')
    if before.replace(old,new,1)!=after:raise ValueError('Paired prompts differ beyond offered SaltShaker')
    plan=read(PREVIOUS/'experiment_plan.json');plan.update(created_berlin=now(),scope='fixed saved-input diagnostic, no simulator or training')
    plan['diagnostic']=dict(cases=cases,prediction_count=24,weight_arms=['base','current_adapter'],history_variants=['original','training_case'],
        decoding='Unchanged archived generate_messages: Action: prefill, greedy, max24newtokens; no truncation/retry',
        calibration='All6 original current responses must reproduce before original-failure attribution',
        hypotheses=['adapter weight contribution','actual-history verb case distribution shift'],
        nonclaims=['alternative action execution success','full task success','training benefit','generalization','default adoption'])
    write(root/'experiment_plan.json',plan);(root/'experiment_plan.json').chmod(0o444);preserved[str(root/'experiment_plan.json')]=sha(root/'experiment_plan.json')
    write(root/'manifest.json',dict(created_berlin=now(),source_sha256={str(p):sha(p) for p in (root/'source').iterdir()},input_sha256=preserved))
    for p in (root/'cases').rglob('*'):
        if p.is_file():p.chmod(0o444)
    env=dict(os.environ,HOUSEHOLD_AGENT_PROJECT=str(PROJECT),PYTHONDONTWRITEBYTECODE='1',HF_HUB_OFFLINE='1',HF_HUB_DISABLE_IMPLICIT_TOKEN='1',TOKENIZERS_PARALLELISM='false')
    boot=subprocess.run([str(BASE/'.venv/bin/python'),'-B','-c','import diagnose_coffee_policy; from coffee_training_common import load_model,load_processor,generate_messages'],cwd=root/'source',env=env,capture_output=True,text=True,timeout=30)
    (root/'bootstrap.log').write_text(boot.stdout+boot.stderr);write(root/'bootstrap_result.json',dict(passed=boot.returncode==0,exit_code=boot.returncode))
    if boot.returncode:raise ValueError('Frozen diagnostic import bootstrap failed')
    persist(root,dict(state='prepared',phase='awaiting_diagnostic',training_started=False,new_optimizer_updates=0,simulator_actions=0,predictions_completed=0))
    with (root/'worker.log').open('w') as stream:
        child=subprocess.Popen([str(BASE/'.venv/bin/python'),'-B',str(root/'source/diagnose_coffee_policy.py'),'--job',str(root),'--run'],cwd=PROJECT,env=env,stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
    write(root/'launch.json',dict(pid=child.pid,started_berlin=now()))
    subprocess.run([sys.executable,'-B',str(PROJECT/'scripts/check_background_progress.py'),'--track',str(root)],check=True,stdout=subprocess.DEVNULL)
    print(dict(job=str(root),pid=child.pid))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',type=Path,required=True);p.add_argument('--run',action='store_true');args=p.parse_args();root=args.job.resolve()
    if args.run:sys.exit(run(root))
    try:prepare(root)
    except Exception:
        if root.exists():persist(root,dict(state='failed',phase='preparation',exception=traceback.format_exc(),finished_berlin=now(),training_started=False,new_optimizer_updates=0,simulator_actions=0))
        raise
