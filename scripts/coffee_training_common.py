"""Shared, explicit QLoRA settings and exact sparse-label loss for the coffee pilot."""
import hashlib
import json
import os
from pathlib import Path
import random
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

PROJECT=Path(os.environ.get('HOUSEHOLD_AGENT_PROJECT',Path(__file__).resolve().parents[1]))


def now():
    return datetime.now(ZoneInfo('Europe/Berlin')).isoformat(timespec='seconds')


def read(path):
    return json.loads(Path(path).read_text())


def write(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+'.tmp')
    temp.write_text(json.dumps(data,indent=2,default=str)+'\n');temp.replace(path)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_processor(root):
    from transformers import AutoProcessor
    processor=AutoProcessor.from_pretrained(root/'checkpoint',local_files_only=True,trust_remote_code=False)
    processor.tokenizer.model_max_length=8192
    processor.image_processor.size.update(shortest_edge=12544,longest_edge=451584)
    for key,value in [('min_pixels',12544),('max_pixels',451584)]:
        if hasattr(processor.image_processor,key):setattr(processor.image_processor,key,value)
    return processor


def load_model(root,training=True,adapter_path=None):
    import torch
    from transformers import BitsAndBytesConfig,Qwen3VLForConditionalGeneration
    from peft import PeftModel
    seed=read(root/'experiment_plan.json').get('protocol',{}).get('seed',20261218)
    random.seed(seed);torch.manual_seed(seed);torch.cuda.manual_seed_all(seed)
    quant=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type='nf4',
        bnb_4bit_use_double_quant=True,bnb_4bit_compute_dtype=torch.bfloat16,
        llm_int8_skip_modules=['visual','lm_head'])
    base=Qwen3VLForConditionalGeneration.from_pretrained(root/'checkpoint',local_files_only=True,
        trust_remote_code=False,quantization_config=quant,dtype=torch.bfloat16,
        device_map={'':0},attn_implementation='sdpa')
    base.config.use_cache=not training
    # Keep frozen embedding/output/vision matrices in BF16. The generic k-bit preparation
    # upcasts these large matrices to FP32; that is unnecessary for their frozen weights.
    for name,p in base.named_parameters():
        p.requires_grad_(False)
        if ('norm' in name) and p.dtype!=torch.uint8:
            p.data=p.data.float()
    if training:
        base.enable_input_require_grads()
        base.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant':False})
        model=attach_training_adapter(base,adapter_path)
    else:
        model=PeftModel.from_pretrained(base,adapter_path or root/'pilot/adapter',is_trainable=False)
    enable_chunked_mlp(model)
    return model


def attach_training_adapter(base,adapter_path=None):
    """Resume the saved adapter tensors, or create the original fresh adapter."""
    from peft import LoraConfig,get_peft_model,PeftModel,get_peft_model_state_dict
    if adapter_path:
        import torch
        from safetensors.torch import load_file
        model=PeftModel.from_pretrained(base,adapter_path,is_trainable=True)
        expected=load_file(str(Path(adapter_path)/'adapter_model.safetensors'))
        actual=get_peft_model_state_dict(model)
        if expected.keys()!=actual.keys() or not all(torch.equal(expected[k],actual[k].detach().cpu()) for k in expected):
            raise RuntimeError('Starting adapter tensors differ from saved checkpoint')
    else:
        config=LoraConfig(r=8,lora_alpha=16,lora_dropout=0.05,bias='none',task_type='CAUSAL_LM',
            target_modules=r'.*language_model\.layers\.\d+\.self_attn\.(q_proj|k_proj|v_proj|o_proj)$')
        model=get_peft_model(base,config)
    names=[n for n,p in model.named_parameters() if p.requires_grad]
    if not names or any('lora_' not in n or 'language_model' not in n or '.visual.' in n for n in names):
        raise RuntimeError('Unexpected trainable parameters')
    return model


def enable_chunked_mlp(model,chunk_size=512):
    """MLPs act independently on tokens; chunk them without removing any positions."""
    from types import MethodType
    import torch
    count=0
    for name,module in model.named_modules():
        if 'language_model' not in name or not name.endswith('.mlp') or hasattr(module,'_coffee_original_forward'):
            continue
        module._coffee_original_forward=module.forward
        def chunked(self,x):
            if x.shape[-2]<=chunk_size:return self._coffee_original_forward(x)
            return torch.cat([self._coffee_original_forward(part)
                for part in torch.split(x,chunk_size,dim=-2)],dim=-2)
        module.forward=MethodType(chunked,module);count+=1
    return count


def dataset(root,processor,split):
    plan=read(root/'experiment_plan.json')
    validated=PROJECT/plan['loader_validation']
    sys.path.insert(0,str(validated/'upstream'))
    import qwenvl.data as registry
    from qwenvl.data.data_processor import LazySupervisedDataset,DataCollatorForSupervisedDataset
    from qwenvl.train.argument import DataArguments
    data=PROJECT/plan['dataset'];key='coffee_'+split
    registry.data_dict[key]={'annotation_path':str(data/f'{split}.json'),'data_path':str(data)}
    args=DataArguments(dataset_use=key,data_flatten=False,data_packing=False)
    args.model_type='qwen3vl'
    return LazySupervisedDataset(processor,args),DataCollatorForSupervisedDataset(processor.tokenizer)


def batch_for(data,collator,index,device='cuda:0'):
    item=data.item_fn([data.list_data_dict[index]])
    batch=collator([item])
    if batch['input_ids'].shape[-1]>8192:raise ValueError('Training input exceeds declared context')
    return {k:v.to(device) for k,v in batch.items() if v is not None}


def action_loss(model,batch):
    """Exactly the ordinary masked causal loss, without allocating prompt-position logits."""
    import torch
    from torch.nn import functional as F
    labels=batch['labels']
    if labels.shape[0]!=1:raise ValueError('Sparse-label training requires microbatch one')
    positions=torch.where(labels[0]!=-100)[0]
    if len(positions)==0 or int(positions[0])==0:raise ValueError('Missing/invalid next-token targets')
    inputs={k:v for k,v in batch.items() if k!='labels'}
    outputs=model(**inputs,logits_to_keep=positions-1,use_cache=False)
    return F.cross_entropy(outputs.logits[0].float(),labels[0,positions]),len(positions)


def generate_action(model,processor,sample,base=False):
    import contextlib
    import torch
    plan_path=sample.get('data_path','')
    from qwenvl.data.data_processor import _build_messages
    messages=_build_messages(sample,Path(plan_path))[:1]
    return generate_messages(model,processor,messages,base=base)


def generate_messages(model,processor,messages,base=False):
    import contextlib
    import torch
    inputs=processor.apply_chat_template(messages,tokenize=True,add_generation_prompt=True,
        return_dict=True,return_tensors='pt')
    prefix=processor.tokenizer.encode('Action:',add_special_tokens=False)
    inputs['input_ids']=torch.cat([inputs['input_ids'],torch.tensor([prefix])],dim=1)
    inputs['attention_mask']=torch.ones_like(inputs['input_ids'])
    if inputs['input_ids'].shape[-1]>8192:raise ValueError('Inference prompt exceeds declared context')
    inputs={k:v.to('cuda:0') for k,v in inputs.items() if k!='token_type_ids'}
    context=model.disable_adapter() if base else contextlib.nullcontext()
    with context,torch.inference_mode(),torch.autocast('cuda',dtype=torch.bfloat16):
        generated=model.generate(**inputs,max_new_tokens=24,do_sample=False,use_cache=True,
            pad_token_id=processor.tokenizer.pad_token_id)
    answer='Action:'+processor.tokenizer.decode(generated[0,inputs['input_ids'].shape[-1]:],skip_special_tokens=True)
    return answer.splitlines()[0].strip()


def valid_action(text,sample):
    import re
    match=re.fullmatch(r'Action: (FIND|PICKUP|PUT|OPEN|CLOSE|CLEAN|EMPTY|DRINK|SLICE|SPRAY|TOGGLE_ON|TOGGLE_OFF) ([A-Za-z]+)',text)
    prompt=sample['conversations'][0]['value']
    objects=prompt.split('SECTION: AVAILABLE OBJECTS',1)[1].split('SECTION: IMAGE GUIDANCE',1)[0]
    return bool(match and re.search(r'\b'+re.escape(match[2])+r'\b',objects))
