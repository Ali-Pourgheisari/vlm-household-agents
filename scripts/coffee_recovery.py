"""Explicitly scheduled coffee errors and strict recovery-only data export."""
import copy
import json
from pathlib import Path
import shutil

CASES = ('empty_drink', 'dirty_brew', 'combined')


def make_recovery_plan(native, case):
    if case not in CASES:
        raise ValueError('Unknown recovery case')
    plan = copy.deepcopy(native)
    original = plan['steps']
    index = next(i for i,s in enumerate(original) if s['action']=='pickup' and s['object'].startswith('Mug_'))
    mug = original[index]['object']
    machine = next(s['object'] for s in original if s['object'].startswith('CoffeeMachine_'))
    injected = []
    def add(action, target, expected=None, exclude=False):
        step = copy.deepcopy(original[index])
        step.update(action=action, object=target, action_desc=f'{action} {target}', reasoning=[])
        injected.append((step, expected, exclude))
    if case in ('empty_drink','combined'):
        add('drink',mug,'not filled with liquid',True)
    if case in ('dirty_brew','combined'):
        add('put',machine,exclude=True)
        add('toggle_on',machine,'mug is dirty',True)
        add('find',mug)
        add('pickup',mug)
    plan['steps'] = original[:index+1]+[s for s,_,_ in injected]+original[index+1:]
    plan['recovery_case'] = case
    plan['recovery_reference_steps'] = len(original)
    plan['recovery_expected_failures'] = {str(index+2+i):error for i,(_,error,_) in enumerate(injected) if error}
    plan['recovery_excluded_decisions'] = [index+2+i for i,(_,_,exclude) in enumerate(injected) if exclude]
    return plan


def bind_recovery_steps(plan, metadata):
    plan._step_count = metadata['recovery_reference_steps']
    expected = metadata['recovery_expected_failures']
    excluded = set(metadata['recovery_excluded_decisions'])
    for i,step in enumerate(plan.steps,1):
        step._recovery_expected_error = expected.get(str(i))
        step._recovery_exclude_target = i in excluded


def check_expected_failure(expected, action, target, before, success, error):
    if not expected:
        return False
    if success is not False or expected not in (error or '').lower():
        raise ValueError('Scheduled failure did not occur with the declared reason')
    mugs = [o for o in before['objects'] if o['objectType']=='Mug']
    if expected=='not filled with liquid':
        if action!='drink' or target!='Mug' or not any(o['isPickedUp'] and not o['isFilledWithLiquid'] for o in mugs):
            raise ValueError('Empty-drink failure does not match physical preconditions')
    elif expected=='mug is dirty':
        if action!='toggle_on' or target!='CoffeeMachine' or not any(o['isDirty'] for o in mugs):
            raise ValueError('Dirty-brew failure does not match physical preconditions')
    else:
        raise ValueError('Undeclared failure class')
    return True


def phase_recovery_ok(item):
    return (item.get('status')=='complete' and item.get('full_task_pass')
        and bool(item.get('verified_coffee_events')) and item.get('model_action_labels_valid')
        and not item.get('missing_images') and item.get('expected_failures_declared',0)>0
        and item.get('expected_failures_matched')==item.get('expected_failures_declared')
        and not item.get('unexpected_failed_actions'))


def recorded_metadata(plan, audit, case, reference):
    plan['recovery_case']=case
    plan['recovery_reference_steps']=reference
    plan['recovery_expected_failures']={str(s['index']):s['expected_failure'] for s in audit['player_steps'] if s.get('expected_failure')}
    plan['recovery_excluded_decisions']=[s['index'] for s in audit['player_steps'] if s.get('exclude_training_target')]
    return plan


def check_recovery_condition(condition,first):
    if condition=='empty':
        held=[o for o in first['before']['objects'] if o['objectType']=='Mug' and o['isPickedUp']]
        if len(held)!=1 or held[0]['isDirty'] is not False or held[0]['isFilledWithLiquid'] is not False:
            raise ValueError('Clean-empty recovery does not match physical preconditions')


def export_recovery(bundle, output, episode):
    from export_coffee_sft import read,write,sha,checked_path
    from run_coffee_teacher_repair import validate_recording
    bundle,output=Path(bundle).resolve(),Path(output).resolve()
    v=read(bundle/'verification.json')
    condition=episode.get('condition','Mug(d)')
    if condition not in ('Mug(d)','empty') or (condition=='empty' and episode['case']!='empty_drink'):
        raise ValueError('Unsupported recovery condition/case')
    if (episode['split']!='train' or episode['scene'] not in ['FloorPlan7','FloorPlan12','FloorPlan13','FloorPlan14']
            or v['recovery_case']!=episode['case'] or v['scene']!=episode['scene']
            or v['condition']!=condition or v['parent_random_seed']!=episode['seed']
            or not v['summary'].get('ready_for_recovery_recording')
            or not v['source_unchanged'] or not v['external_unchanged']):
        raise ValueError('Recovery identity, training partition, or acceptance failed')
    if not all(phase_recovery_ok(v['summary'][p]) for p in ['repair','replay']):
        raise ValueError('Recovery and independent replay must both pass')
    validate_recording(bundle)
    rows=[json.loads(line) for line in (bundle/'recording_index.jsonl').read_text().splitlines()]
    audit=read(bundle/'replay/audit.json')
    if not len(rows)==len(audit['player_steps'])==len(audit['executed_label_checks']):
        raise ValueError('Mismatched action records')
    first_error=min(s['index'] for s in audit['player_steps'] if s.get('expected_failure_matched'))
    first=next(s for s in audit['player_steps'] if s['index']==first_error)
    check_recovery_condition(condition,first)
    samples=[];provenance=[];excluded=[]
    for row,step,check in zip(rows,audit['player_steps'],audit['executed_label_checks']):
        decision=row['decision']
        if decision<=first_error or step.get('exclude_training_target') or row['action_success'] is not True:
            excluded.append({'decision':decision,'reason':'pre-error context or scheduled intervention/error; never a target'})
            continue
        target=f"Action: {row['expert_action'].upper()} {row['expert_object']}"
        if (row['decision']!=step['index'] or row['decision']!=check['index']
                or check['response']!=target or check['parser_error'] is not None or not check['allowed']
                or str(check['parsed_action']).lower()!=row['expert_action'].lower()
                or check['parsed_target']!=row['expert_object']):
            raise ValueError('Unverified recovery target')
        prompt=checked_path(bundle,row['prompt'])
        if sha(prompt)!=row['prompt_sha256']:raise ValueError('Prompt hash changed')
        text=prompt.read_text();live=text.split('<<CACHE_BOUNDARY>>')[-1]
        if 'Failure' not in live:raise ValueError('Recovery target has no live failure context')
        paths=[]
        if not len(row['images_previous_then_current'])==len(row['image_sha256']) in (1,2):
            raise ValueError('Expected current image and optional previous image')
        for path,expected in zip(row['images_previous_then_current'],row['image_sha256']):
            source=checked_path(bundle,path)
            if sha(source)!=expected:raise ValueError('Recovery image hash changed')
            destination=output/'images'/f'{expected}.png';destination.parent.mkdir(parents=True,exist_ok=True)
            if destination.exists():
                if sha(destination)!=expected:raise ValueError('Corrupt exported recovery image')
            else:shutil.copyfile(source,destination)
            paths.append(str(destination.relative_to(output)))
        samples.append({'image':paths,'conversations':[{'from':'human','value':'<image>\n'*len(paths)+text},{'from':'gpt','value':target}]})
        provenance.append({'episode_id':episode['id'],'scene':episode['scene'],'split':'train',
            'case':episode['case'],'condition':condition,'decision':decision,'source_bundle':str(bundle),
            'prompt_sha256':row['prompt_sha256'],'image_sha256':row['image_sha256'],
            'verification_sha256':sha(bundle/'verification.json'),'successful_target_after_observed_failure':True})
    if not samples:raise ValueError('No verified recovery targets')
    write(output/'episodes'/f"{episode['id']}.json",{'episode':episode,'samples':samples,'provenance':provenance,'excluded':excluded})
    return {'examples':len(samples),'excluded_context_decisions':len(excluded),'first_expected_error':first_error,
            'full_task_verified':True,'independent_replay_verified':True}
