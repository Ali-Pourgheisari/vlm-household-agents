#!/usr/bin/env python3
"""Recheck an already-trained smoke adapter after fixing inference autocast; no updates."""
import argparse
from pathlib import Path
import sys
import traceback

from coffee_training_common import (now,read,write,sha,load_model,load_processor,
    dataset,generate_action,valid_action)


def main(root):
    import torch
    from peft import get_peft_model_state_dict
    original=root/'smoke_memory_offload'
    prior=read(original/'result.json')
    if prior['optimizer_steps']!=20 or prior.get('updated_adapter_tensors',0)==0:
        raise RuntimeError('No completed training updates to recover')
    out=root/'smoke_generation_recovery';out.mkdir(exist_ok=False)
    adapter=original/'adapter'
    before_sha=sha(adapter/'adapter_model.safetensors')
    result={'state':'running','phase':'generation_recovery','started_berlin':now(),
        'optimizer_steps':20,'training_updates_reused_from':str(original),
        'new_optimizer_steps':0,'training_started':False,'adapter_before_sha256':before_sha,
        'inference_precision':'same CUDA BF16 autocast as training'}
    write(out/'result.json',result)
    try:
        torch.set_num_threads(4)
        model=load_model(root,training=False,adapter_path=adapter).eval()
        processor=load_processor(root);data,_=dataset(root,processor,'train')
        before={k:v.detach().cpu().clone() for k,v in get_peft_model_state_dict(model).items()}
        model.load_adapter(adapter,adapter_name='roundtrip',is_trainable=False)
        after={k:v.detach().cpu() for k,v in get_peft_model_state_dict(model,adapter_name='roundtrip').items()}
        if before.keys()!=after.keys() or not all(torch.equal(before[k],after[k]) for k in before):
            raise RuntimeError('Adapter tensor reload differs')
        result['exact_tensor_roundtrip']=True
        model.set_adapter('roundtrip');model.eval()
        probes=[]
        for index in [0,len(data)//2,len(data)-1]:
            sample=data.list_data_dict[index]
            text=generate_action(model,processor,sample)
            probes.append({'train_index':index,'response':text,'valid_action':valid_action(text,sample)})
            result['probes']=probes;write(out/'result.json',result)
            print(probes[-1],flush=True)
        if not all(p['valid_action'] for p in probes):raise RuntimeError('Invalid generated action')
        result['state']='passed'
    except Exception:
        result['state']='failed';result['exception']=traceback.format_exc();traceback.print_exc()
    finally:
        result['adapter_after_sha256']=sha(adapter/'adapter_model.safetensors')
        result['adapter_unchanged']=result['adapter_after_sha256']==before_sha
        if not result['adapter_unchanged']:result['state']='failed'
        result['finished_berlin']=now();write(out/'result.json',result)
    return 0 if result['state']=='passed' else 1


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',type=Path,required=True)
    sys.exit(main(p.parse_args().job.resolve()))
