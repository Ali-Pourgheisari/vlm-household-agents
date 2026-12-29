#!/usr/bin/env python3
"""Paired base/adapter inference through the frozen official simulator runner."""
import argparse
import base64
from contextlib import contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler,HTTPServer
import io
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time
import traceback
import urllib.request

from coffee_training_common import PROJECT,now,read,write,sha,load_model,load_processor,generate_messages


def canonical_prompt(messages):
    """Undo the official actor's cache split to reproduce the exported training text."""
    static=[];dynamic=[]
    for message in messages:
        parts=message['content']
        if isinstance(parts,str):parts=[{'type':'text','text':parts}]
        for part in parts:
            if part['type']=='text':
                (static if message['role']=='system' else dynamic).append(part['text'])
    user='\n'.join(dynamic).strip()
    if static:return '\n'.join(static).strip()+'\n<<CACHE_BOUNDARY>>\n\n'+user
    return user


def evaluation_config(plan):
    value=plan.get('evaluation',{})
    if not isinstance(value,dict):raise ValueError('Evaluation configuration must be an object')
    return value


def checked_names(values,label):
    if (not isinstance(values,list) or not values
        or any(not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*',value) for value in values)
        or len(set(values))!=len(values)):
        raise ValueError(f'{label} must be unique safe names')
    return values


def evaluation_adapter_paths(plan):
    evaluation=evaluation_config(plan)
    if 'adapter_paths' not in evaluation:return None
    arms=checked_names(evaluation.get('arms'),'Evaluation arms')
    if len(arms)<2:raise ValueError('Evaluation requires at least two arms')
    if any('replay' in arm for arm in arms):
        raise ValueError('Inference arm names must not enable the official replay mode')
    paths=evaluation['adapter_paths']
    if not isinstance(paths,dict) or set(paths)!=set(arms):
        raise ValueError('Adapter paths must map every declared arm exactly once')
    if any(not isinstance(value,str) or not value or not Path(value).is_absolute() for value in paths.values()):
        raise ValueError('Adapter paths must be absolute directory paths')
    resolved={arm:Path(paths[arm]).resolve() for arm in arms}
    if len(set(resolved.values()))!=len(arms):raise ValueError('Adapter paths must refer to distinct directories')
    return resolved


def evaluation_arms(plan):
    evaluation=evaluation_config(plan)
    arms=evaluation.get('arms',['hf_nf4_base','hf_nf4_coffee_adapter'])
    if evaluation_adapter_paths(plan) is not None:return list(arms)
    expected=(['hf_nf4_previous_adapter','hf_nf4_recovery_adapter'] if plan.get('comparison_adapter')
        else ['hf_nf4_base','hf_nf4_coffee_adapter'])
    if arms!=expected:raise ValueError('Evaluation arms do not match declared comparison')
    return list(arms)


def evaluation_runtime_variant(plan,arm):
    arms=evaluation_arms(plan)
    if arm not in arms:raise ValueError('Unknown runtime arm')
    configured=evaluation_config(plan).get('runtime_variants',{})
    if not isinstance(configured,dict) or not set(configured).issubset(arms):
        raise ValueError('Runtime variants must refer only to declared arms')
    if any(value not in ('frozen_v2','coffee_observed_state','placement_feedback',
                         'coffee_brew_guard') for value in configured.values()):
        raise ValueError('Unknown runtime variant')
    return configured.get(arm,'frozen_v2')


def adapter_name(arms,arm):
    index=arms.index(arm)
    return 'default' if index==0 else f'evaluation_arm_{index}'


def load_inference_adapters(root,plan):
    paths=evaluation_adapter_paths(plan)
    if paths is not None:
        arms=evaluation_arms(plan)
        for path in paths.values():
            if not all((path/name).is_file() for name in ('adapter_config.json','adapter_model.safetensors')):
                raise ValueError(f'Incomplete evaluation adapter directory: {path}')
        model=load_model(root,training=False,adapter_path=paths[arms[0]]).eval()
        for arm in arms[1:]:
            model.load_adapter(str(paths[arm]),adapter_name=adapter_name(arms,arm),is_trainable=False)
        model.set_adapter('default');model.eval()
        return model
    model=load_model(root,training=False).eval()
    if plan.get('comparison_adapter'):
        if sha(Path(plan['comparison_adapter'])/'adapter_model.safetensors')!=plan['initial_adapter_sha256']:
            raise RuntimeError('Comparison adapter changed')
        model.load_adapter(plan['comparison_adapter'],adapter_name='previous',is_trainable=False)
        model.set_adapter('default');model.eval()
    return model


def evaluation_tasks(plan,collection=None):
    evaluation=evaluation_config(plan)
    if 'tasks' not in evaluation:
        collection=collection or PROJECT/'results/coffee_sft_pilot_20261218T114758+0100'
        tasks=[e for e in read(collection/'collection_plan.json')['episodes'] if e['split']=='development_test']
        if len(tasks)!=3 or {task['scene'] for task in tasks}!={'FloorPlan28'}:
            raise ValueError('Default evaluation requires the original three FloorPlan28 development tasks')
        result=[]
        for task in tasks:
            references=list((collection/'episodes'/task['id']/'replay/Test').rglob('plan.json'))
            if len(references)!=1:raise ValueError('Expected exactly one default reference plan')
            result.append({**task,'reference_plan':str(references[0]),'task_name':references[0].parent.name})
        return result
    tasks=evaluation['tasks']
    if not isinstance(tasks,list) or not tasks or any(not isinstance(task,dict) for task in tasks):
        raise ValueError('Evaluation tasks must be a nonempty list of objects')
    checked_names([task.get('id') for task in tasks],'Evaluation task ids')
    result=[];references=set()
    for task in tasks:
        if task.get('condition') not in ('Mug(d)','empty','has_coffee'):
            raise ValueError('Unknown coffee starting condition')
        if not isinstance(task.get('scene'),str) or not re.fullmatch(r'FloorPlan[0-9]+',task['scene']):
            raise ValueError('Evaluation task scene must be a FloorPlan name')
        reference=task.get('reference_plan')
        if not isinstance(reference,str) or not Path(reference).is_absolute():
            raise ValueError('Reference plan must be an absolute JSON path')
        path=Path(reference).resolve()
        if path.suffix!='.json' or not path.is_file() or path in references:
            raise ValueError('Reference plans must be existing distinct JSON files')
        if 'reference_sha256' in task:
            expected_hash=task['reference_sha256']
            if not isinstance(expected_hash,str) or not re.fullmatch(r'[0-9a-f]{64}',expected_hash):
                raise ValueError('Reference SHA256 must be a lowercase 64-character hexadecimal digest')
            if sha(path)!=expected_hash:raise ValueError('Reference plan SHA256 does not match the declared task')
        source=read(path)
        if not isinstance(source,dict):raise ValueError('Reference plan must be a JSON object')
        name=source.get('name')
        if (source.get('scene')!=task['scene'] or not isinstance(name,str)
            or not name or Path(name).name!=name or name in ('.','..') or path.parent.name!=name):
            raise ValueError('Reference plan scene or task identity does not match its declared task/path')
        if not isinstance(source.get('setup_actions'),list):
            raise ValueError('Reference plan setup actions must be a list')
        setups=[item for item in source['setup_actions']
            if isinstance(item,dict) and str(item.get('object_name','')).split('_')[0]=='Mug']
        expected={'Mug(d)':('dirty',None),'empty':('empty',None),'has_coffee':('fill','coffee')}[task['condition']]
        if [(item.get('action'),item.get('argument')) for item in setups]!=[expected]:
            raise ValueError('Reference plan Mug setup does not match its declared condition')
        references.add(path)
        result.append({**task,'reference_plan':str(path),'task_name':name})
    return result


def evaluation_order(arms,number):
    if len(arms)==2:return list(arms) if number%2==0 else list(reversed(arms))
    offset=number%len(arms)
    return list(arms[offset:])+list(arms[:offset])


def matched_initial_states(row,arms):
    first=row[arms[0]]
    return all(row[arm]['initial_image_sha256']==first['initial_image_sha256']
        and row[arm]['initial_pose']==first['initial_pose'] for arm in arms[1:])


def record_initial_match(row,arms,record_mismatch=False):
    row['matched_start']=matched_initial_states(row,arms)
    if not row['matched_start']:
        row['comparison_exclusion']='Initial image or pose differs; excluded from matched comparison'
        if not record_mismatch:raise RuntimeError('Paired initial states differ')
    return row['matched_start']


def comparison_counts(results,arms):
    matched=[row for row in results if row['matched_start']]
    return dict(totals={arm:sum(row[arm]['verified_full_success'] for row in results) for arm in arms},
        totals_scope='All observed rollouts; use matched_totals for controlled comparison',
        matched_totals={arm:sum(row[arm]['verified_full_success'] for row in matched) for arm in arms},
        matched_task_count=len(matched),all_starts_matched=len(matched)==len(results),
        unmatched_tasks=[row['episode'] for row in results if not row['matched_start']])


def evaluation_mismatch_policy(plan):
    policy=evaluation_config(plan).get('start_mismatch_policy','strict')
    if policy not in ('strict','record_and_exclude'):raise ValueError('Unknown start mismatch policy')
    return policy


def activate_inference_arm(model,arm,plan):
    arms=evaluation_arms(plan)
    if arm not in arms:raise ValueError('Unknown model arm')
    if evaluation_adapter_paths(plan) is not None:
        model.set_adapter(adapter_name(arms,arm))
        return False
    if plan.get('comparison_adapter'):
        model.set_adapter('previous' if arm=='hf_nf4_previous_adapter' else 'default')
        return False
    return arm=='hf_nf4_base'


def server(root,port):
    import torch
    from PIL import Image
    torch.set_num_threads(4)
    plan=read(root/'experiment_plan.json');arms=evaluation_arms(plan)
    model=load_inference_adapters(root,plan);processor=load_processor(root)
    events=root/'evaluation/inference_events.jsonl'
    class Handler(BaseHTTPRequestHandler):
        def respond(self,code,body):
            data=json.dumps(body).encode();self.send_response(code)
            self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)))
            self.end_headers();self.wfile.write(data)
        def do_GET(self):
            self.respond(200,{'ready':True,'model_revision':read(root/'experiment_plan.json')['model_revision']})
        def do_POST(self):
            try:
                request=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                if request['model'] not in arms:
                    raise ValueError('Unknown model arm')
                images=[];hashes=[]
                for message in request['messages']:
                    for part in message['content'] if isinstance(message['content'],list) else []:
                        if part['type']=='image_url':
                            url=part['image_url']['url']
                            if not url.startswith('data:image/png;base64,'):raise ValueError('Only inline PNG inputs accepted')
                            raw=base64.b64decode(url.split(',',1)[1],validate=True)
                            images.append(Image.open(io.BytesIO(raw)).convert('RGB'))
                            hashes.append(hashlib.sha256(raw).hexdigest())
                prompt=canonical_prompt(request['messages'])
                message={'role':'user','content':[{'type':'image','image':image} for image in images]+[{'type':'text','text':prompt}]}
                disable_base=activate_inference_arm(model,request['model'],plan)
                answer=generate_messages(model,processor,[message],base=disable_base)
                with events.open('a') as log:
                    log.write(json.dumps({'updated_berlin':now(),'arm':request['model'],
                        'prompt_sha256':hashlib.sha256(prompt.encode()).hexdigest(),
                        'images_previous_then_current_sha256':hashes,'response':answer})+'\n')
                self.respond(200,{'id':'coffee-local','object':'chat.completion','created':int(time.time()),
                    'model':request['model'],'choices':[{'index':0,'message':{'role':'assistant','content':answer},'finish_reason':'stop'}],
                    'usage':{'prompt_tokens':0,'completion_tokens':0,'total_tokens':0}})
            except Exception as error:
                traceback.print_exc();self.respond(500,{'error':{'message':str(error),'type':'local_inference_error'}})
    write(root/'evaluation/server_ready.json',{'ready_berlin':now(),'port':port,'pid':os.getpid()})
    HTTPServer(('127.0.0.1',port),Handler).serve_forever()


def worker(root,job,arm):
    sys.path.insert(0,str(job/'benchmark'))
    from AsgardBench.scenario import Scenario
    scene_setups=read(root/'experiment_plan.json').get('evaluation',{}).get('scene_setup_repairs',{})
    if scene_setups:
        from coffee_scene_setup import install
        for setup in scene_setups.values():install(Scenario,setup['spec'],job)
    from AsgardBench.Model.model_tester import EvaluationConfig,run_tests
    from verify_coffee_teacher import state
    audit={'status':'running','initial_states':[],'final_states':[],'drink_events':[],
           'manual_drink_audit_enabled':True}
    scenarios=[]
    original_init=Scenario.__init__;original_drink=Scenario.do_drink
    original_empty=Scenario.agent_empty;original_complete=Scenario.complete
    original_manual=Scenario._do_manual_action
    def observe_init(self,*a,**kw):
        original_init(self,*a,**kw);scenarios.append(self)
        audit['initial_states'].append({'task':self.raw_plan.name,'state':state(self)})
        write(job/'audit.json',audit)
    def observe_drink(self,*a,**kw):
        self._coffee_action_context='drink'
        try:return original_drink(self,*a,**kw)
        finally:self._coffee_action_context=None
    def observe_manual(self,action,*a,**kw):
        previous=getattr(self,'_coffee_action_context',None)
        self._coffee_action_context='drink' if getattr(action,'value',action)=='drink' else None
        try:return original_manual(self,action,*a,**kw)
        finally:self._coffee_action_context=previous
    def observe_empty(self,name,*a,**kw):
        before=state(self);answer=original_empty(self,name,*a,**kw)
        audit['drink_events'].append({'task':self.raw_plan.name,'object_name':name,
            'admin_task':kw.get('admin_task',a[0] if a else False),
            'action_context':getattr(self,'_coffee_action_context',None),
            'result':answer,'before':before,'after':state(self)})
        write(job/'audit.json',audit);return answer
    def observe_complete(self,*a,**kw):
        answer=original_complete(self,*a,**kw)
        audit['final_states'].append({'task':self.raw_plan.name,**state(self)})
        write(job/'audit.json',audit);return answer
    Scenario.__init__=observe_init;Scenario.do_drink=observe_drink
    Scenario.agent_empty=observe_empty;Scenario.complete=observe_complete
    Scenario._do_manual_action=observe_manual
    try:
        config,_=EvaluationConfig.load_from_file(str(job/'config.json'))
        run_tests(test_name='coffee_development_test',model=arm,rep_number=1,config=config)
        audit['status']='complete'
    except Exception:
        audit['status']='error';audit['exception']=traceback.format_exc();traceback.print_exc()
    finally:
        for scenario in scenarios:
            try:scenario.controller.stop()
            except Exception:pass
        write(job/'audit.json',audit)
    return 0 if audit['status']=='complete' else 1


def summarize(job,task_name):
    from verify_coffee_teacher import goals_complete,coffee_events
    plans=[p for p in (job/'Test').rglob('plan.json') if read(p).get('name')==task_name]
    if len(plans)!=1:raise RuntimeError('Expected exactly one evaluated plan')
    path=plans[0];plan=read(path);audit=read(job/'audit.json')
    events={'drink_events':[e for e in audit['drink_events'] if e['task']==task_name]}
    actual=bool(coffee_events(events))
    steps=plan['steps']
    first=path.parent/steps[0]['image_filename'] if steps else None
    return {'official_task_pass':not plan.get('task_failed',True),
        'full_goals':goals_complete(plan['goal']),'actual_coffee_consumed':actual,
        'verified_full_success':not plan.get('task_failed',True) and goals_complete(plan['goal']) and actual,
        'steps':len(steps),'failed_actions':sum(s.get('action_success') is not True for s in steps),
        'initial_image_sha256':sha(first) if first else None,'initial_pose':steps[0]['pose'] if steps else None,
        'plan':str(path)}


def main(root,resume=False,record_start_mismatches=False):
    from verify_coffee_teacher import inventory,snapshot
    if record_start_mismatches and not resume:
        raise ValueError('Mismatch accounting is only supported when completing a preserved evaluation')
    out=root/'evaluation';out.mkdir(exist_ok=resume)
    plan=read(root/'experiment_plan.json');arms=evaluation_arms(plan)
    record_start_mismatches|=evaluation_mismatch_policy(plan)=='record_and_exclude'
    lock=read(PROJECT/'baselines/parser_feedback_v2/lock.json')
    source=Path(lock['artifact_root'])/'payload/benchmark';before=inventory(source)
    manifest_path=Path(lock['artifact_root'])/'manifest.json'
    assert sha(manifest_path)==lock['manifest_sha256']
    entries=read(manifest_path)['payload']
    for name,value in before.items():
        entry=entries.get('benchmark/'+name,entries.get('payload/benchmark/'+name))
        assert entry and entry['sha256']==value
    tasks=evaluation_tasks(plan)
    extensions=plan.get('evaluation',{}).get('scene_cache_extensions',{})
    if extensions:
        from coffee_scene_cache import preflight,apply_extension
        preflight(source,[task['scene'] for task in tasks],extensions)
    for arm in arms:evaluation_runtime_variant(plan,arm)
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    env=os.environ.copy();env.update(HF_HUB_OFFLINE='1',HOUSEHOLD_AGENT_PROJECT=str(PROJECT),PYTHONDONTWRITEBYTECODE='1')
    with (out/'server.log').open('w') as stream:
        process=subprocess.Popen([sys.executable,'-B',__file__,'--job',str(root),'--server','--port',str(port)],
            env=env,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
    results=[]
    try:
        deadline=time.monotonic()+300
        while True:
            if process.poll() is not None:raise RuntimeError('Inference server exited; inspect server.log')
            try:
                urllib.request.urlopen(f'http://127.0.0.1:{port}/health',timeout=2).close();break
            except Exception:
                if time.monotonic()>deadline:raise TimeoutError('Inference server startup timeout')
                time.sleep(2)
        for number,task in enumerate(tasks):
            reference=Path(task['reference_plan']);task_name=task['task_name']
            order=evaluation_order(arms,number)
            row={'episode':task['id'],'condition':task['condition'],'scene':task['scene'],'task_name':task_name}
            for arm in order:
                job=out/(task['id']+'_'+arm)
                if resume and job.exists():
                    existing=read(job/'audit.json')
                    if existing['status']!='complete':raise RuntimeError('Refusing to overwrite an incomplete episode')
                    existing_summary=summarize(job,task_name)
                    # The old observer missed manual DRINK context. Only reuse legacy
                    # episodes without a successful DRINK, so no consumption is guessed.
                    if not existing.get('manual_drink_audit_enabled'):
                        old=read(Path(existing_summary['plan']))
                        if any(s['action']=='drink' and s.get('action_success') for s in old['steps']):
                            raise RuntimeError('Legacy successful DRINK needs an independent audit')
                    row[arm]=existing_summary
                    row.setdefault('reused_completed_arms',[]).append(arm)
                    write(out/'comparison.json',{'state':'running','tasks':results+[row]})
                    continue
                job.mkdir()
                snapshot(source,job/'benchmark')
                if task['scene'] in extensions:
                    write(job/'scene_cache_extension.json',apply_extension(
                        job/'benchmark',extensions[task['scene']],task['scene']))
                variant=evaluation_runtime_variant(plan,arm)
                if variant=='coffee_observed_state':
                    from coffee_state_patch import apply
                    patch=apply(job/'benchmark',Path(__file__).with_name('coffee_task_state.py'))
                    write(job/'runtime_variant.json',patch)
                elif variant in ('placement_feedback','coffee_brew_guard'):
                    from coffee_action_patch import apply
                    write(job/'runtime_variant.json',apply(job/'benchmark',variant))
                else:write(job/'runtime_variant.json',{'variant':'frozen_v2','changed_files':[]})
                target=job/'dataset/coffee_development_test'/task_name;target.mkdir(parents=True)
                shutil.copyfile(reference,target/'plan.json')
                write(job/'config.json',lock['config'])
                worker_env=env.copy();worker_env.update(ASGARDBENCH_DATA_DIR=str(job/'dataset'),
                    ASGARDBENCH_TEST_DIR=str(job/'Test'),PYTHONPATH=str(job/'benchmark'),
                    ASGARDBENCH_QUIET='1',PYTHONUNBUFFERED='1',OPENAI_BASE_URL=f'http://127.0.0.1:{port}/v1',OPENAI_API_KEY='local-unused')
                command=['xvfb-run','-a','uv','run','--project',str(job/'benchmark'),'--no-sync','python','-B',
                    __file__,'--job',str(root),'--worker-job',str(job),'--arm',arm]
                with (job/'console.log').open('w') as stream:
                    result=subprocess.run(command,cwd=job/'benchmark',env=worker_env,stdout=stream,
                        stderr=subprocess.STDOUT,timeout=5400)
                if result.returncode:raise RuntimeError(f'Official evaluation worker failed: {job}')
                row[arm]=summarize(job,task_name)
                write(out/'comparison.json',{'state':'running','tasks':results+[row]})
            record_initial_match(row,arms,record_start_mismatches)
            results.append(row)
        write(out/'comparison.json',{'state':'completed','finished_berlin':now(),'tasks':results,
            **comparison_counts(results,arms),
            'source_unchanged':inventory(source)==before,
            'scope':plan.get('evaluation',{}).get('comparison_scope',
                'three development coffee tasks, same NF4 HF base/adapter and normalized action-only interface; not frozen Ollama reproduction')})
        if inventory(source)!=before:raise RuntimeError('Frozen source integrity changed')
    finally:
        process.terminate()
        try:process.wait(timeout=20)
        except subprocess.TimeoutExpired:process.kill();process.wait()
    return 0


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job',type=Path,required=True);parser.add_argument('--server',action='store_true')
    parser.add_argument('--resume',action='store_true');parser.add_argument('--port',type=int);parser.add_argument('--worker-job',type=Path);parser.add_argument('--arm')
    parser.add_argument('--record-start-mismatches',action='store_true',
        help='Resume-only: preserve unmatched tasks as excluded and finish remaining declared tasks')
    a=parser.parse_args()
    if a.server:server(a.job.resolve(),a.port)
    elif a.worker_job:sys.exit(worker(a.job.resolve(),a.worker_job.resolve(),a.arm))
    else:sys.exit(main(a.job.resolve(),resume=a.resume,record_start_mismatches=a.record_start_mismatches))
