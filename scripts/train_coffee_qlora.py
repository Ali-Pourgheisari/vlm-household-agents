#!/usr/bin/env python3
"""Smoke-test or train one fixed coffee QLoRA pilot with official data preprocessing."""
import argparse
import gc
import math
from pathlib import Path
import random
import sys
import time
import traceback

from coffee_training_common import (PROJECT,now,read,write,sha,load_model,load_processor,
    dataset,batch_for,action_loss,generate_action,valid_action)


def evaluate(model,data,collator):
    import torch
    model.eval();total=0.;tokens=0
    with torch.inference_mode(),torch.autocast('cuda',dtype=torch.bfloat16):
        for index in range(len(data)):
            batch=batch_for(data,collator,index)
            loss,count=action_loss(model,batch)
            if not torch.isfinite(loss):raise RuntimeError('Nonfinite validation loss')
            total+=float(loss)*count;tokens+=count
            del batch,loss
    return total/tokens


def reload_check(root,phase,model,processor,data,collator):
    import torch
    from peft import get_peft_model_state_dict
    model.eval()
    before={k:v.detach().cpu().clone() for k,v in get_peft_model_state_dict(model).items()}
    model.save_pretrained(root/phase/'adapter',safe_serialization=True)
    model.load_adapter(root/phase/'adapter',adapter_name='roundtrip',is_trainable=False)
    after={k:v.detach().cpu() for k,v in get_peft_model_state_dict(model,adapter_name='roundtrip').items()}
    if before.keys()!=after.keys() or not all(torch.equal(before[k],after[k]) for k in before):
        raise RuntimeError('Saved adapter failed exact tensor round trip')
    model.set_adapter('roundtrip');model.eval()
    probes=[]
    for index in [0,len(data)//2,len(data)-1]:
        sample=data.list_data_dict[index]
        answer=generate_action(model,processor,sample)
        probes.append({'train_index':index,'response':answer,'valid_action':valid_action(answer,sample)})
    write(root/phase/'reload_and_generation.json',{'exact_tensor_roundtrip':True,'probes':probes})
    if not all(p['valid_action'] for p in probes):raise RuntimeError('Reloaded adapter generated an invalid action')
    return probes


def main(root,phase,output_name=None):
    import torch
    plan=read(root/'experiment_plan.json')
    name=output_name or phase
    out=root/name;out.mkdir(exist_ok=False)
    result={'state':'running','phase':phase,'started_berlin':now(),'optimizer_steps':0,'microsteps':0,
        'context':8192,'full_images_retained':True,'training_started':False}
    write(out/'result.json',result)
    started=time.monotonic()
    try:
        torch.set_num_threads(4)
        processor=load_processor(root);data,collator=dataset(root,processor,'train')
        starting_adapter=plan.get('initial_adapter')
        if starting_adapter:
            if sha(Path(starting_adapter)/'adapter_model.safetensors')!=plan['initial_adapter_sha256']:
                raise RuntimeError('Starting adapter file changed')
            result['starting_adapter_sha256']=plan['initial_adapter_sha256']
        model=load_model(root,adapter_path=starting_adapter)
        trainable=[p for p in model.parameters() if p.requires_grad]
        result['trainable_parameters']=sum(p.numel() for p in trainable)
        write(out/'trainable_parameters.json',{n:{'shape':list(p.shape),'dtype':str(p.dtype)}
            for n,p in model.named_parameters() if p.requires_grad})
        result['loaded_gpu_allocated_bytes']=torch.cuda.memory_allocated()
        torch.cuda.reset_peak_memory_stats()
        initial={n:p.detach().cpu().clone() for n,p in model.named_parameters() if p.requires_grad}
        if phase=='pilot':
            validation,v_collator=dataset(root,processor,'validation')
            result['validation_nll_before']=evaluate(model,validation,v_collator)
            write(out/'result.json',result)
        import json
        validation_records=[json.loads(line) for line in (PROJECT/plan['loader_validation']/'examples.jsonl').read_text().splitlines()]
        longest=max((r for r in validation_records if r['split']=='train'),key=lambda r:r['tokens'])['index']
        if phase=='smoke':
            probes=list(dict.fromkeys([longest]+plan['protocol'].get('smoke_train_indices',[0,49,93,190,300,390,449])))
            if any(i<0 or i>=len(data) for i in probes):raise ValueError('Smoke index outside training data')
            order=[probes[i%len(probes)] for i in range(plan['protocol'].get('smoke_optimizer_steps',20))];accumulation=1
        else:
            order=list(range(len(data)));random.Random(plan['protocol']['seed']).shuffle(order)
            accumulation=plan['protocol'].get('gradient_accumulation',4)
        result['planned_microsteps']=len(order)
        write(out/'sample_order.json',order)
        optimizer=torch.optim.AdamW(trainable,lr=plan['protocol'].get('learning_rate',0.0001),weight_decay=0.01)
        optimizer.zero_grad(set_to_none=True);model.train()
        window_losses=[]
        with (out/'training_metrics.jsonl').open('w') as stream:
            for step,index in enumerate(order):
                window_start=(step//accumulation)*accumulation
                divisor=min(accumulation,len(order)-window_start)
                batch=batch_for(data,collator,index)
                with torch.autograd.graph.save_on_cpu(pin_memory=True),torch.autocast('cuda',dtype=torch.bfloat16):
                    loss,count=action_loss(model,batch)
                if not torch.isfinite(loss):raise RuntimeError('Nonfinite training loss')
                result['training_started']=True
                value=float(loss.detach());window_losses.append(value)
                (loss/divisor).backward()
                del batch,loss
                result['microsteps']=step+1
                if (step-window_start+1)==divisor:
                    norm=torch.nn.utils.clip_grad_norm_(trainable,1.,error_if_nonfinite=True)
                    if not torch.isfinite(norm) or float(norm)<=0:raise RuntimeError('Invalid or zero adapter gradient')
                    optimizer.step();optimizer.zero_grad(set_to_none=True)
                    result['optimizer_steps']+=1
                    metric={'updated_berlin':now(),'microsteps':step+1,'optimizer_step':result['optimizer_steps'],
                        'loss':sum(window_losses)/len(window_losses),'gradient_norm':float(norm),
                        'gpu_peak_allocated_bytes':torch.cuda.max_memory_allocated(),
                        'gpu_peak_reserved_bytes':torch.cuda.max_memory_reserved()}
                    stream.write(json.dumps(metric)+'\n');stream.flush()
                    result['last_metric']=metric;window_losses=[]
                    write(out/'result.json',result)
                    print(phase,metric,flush=True)
        result['updated_adapter_tensors']=sum(not torch.equal(p.detach().cpu(),initial[n])
            for n,p in model.named_parameters() if n in initial)
        if result['updated_adapter_tensors']==0:raise RuntimeError('Optimizer did not change adapter weights')
        del optimizer,initial;gc.collect();torch.cuda.empty_cache()
        if phase=='pilot':
            result['validation_nll_after']=evaluate(model,validation,v_collator)
        result['reload_generation_probes']=reload_check(root,name,model,processor,data,collator)
        result['adapter_sha256']=sha(out/'adapter/adapter_model.safetensors')
        result['peak_gpu_allocated_bytes']=torch.cuda.max_memory_allocated()
        result['peak_gpu_reserved_bytes']=torch.cuda.max_memory_reserved()
        result['state']='passed'
    except Exception:
        result['state']='failed';result['exception']=traceback.format_exc();traceback.print_exc()
        result['oom']='out of memory' in result['exception'].lower()
    finally:
        result['finished_berlin']=now();result['elapsed_seconds']=round(time.monotonic()-started,1)
        write(out/'result.json',result)
    return 0 if result['state']=='passed' else 1


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job',type=Path,required=True)
    parser.add_argument('--phase',choices=['smoke','pilot'],required=True)
    parser.add_argument('--output-name')
    args=parser.parse_args();sys.exit(main(args.job.resolve(),args.phase,args.output_name))
