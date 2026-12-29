#!/usr/bin/env python3
"""Download the pinned public HF checkpoint into an isolated training job."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import time


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for data in iter(lambda:stream.read(8*1024*1024),b''):
            h.update(data)
    return h.hexdigest()


def main(root):
    os.environ['HF_HUB_DISABLE_IMPLICIT_TOKEN']='1'
    os.environ['HF_HUB_DISABLE_XET']='1'
    from huggingface_hub import snapshot_download, HfApi
    plan=json.loads((root/'experiment_plan.json').read_text())
    metadata=HfApi(token=False).model_info(plan['model_id'],revision=plan['model_revision'],files_metadata=True)
    expected={f.rfilename:{'bytes':f.size,'sha256':f.lfs.sha256} for f in metadata.siblings if f.rfilename.endswith('.safetensors')}
    (root/'checkpoint_expected.json').write_text(json.dumps(expected,indent=2)+'\n')
    path=snapshot_download(repo_id=plan['model_id'],revision=plan['model_revision'],
        local_dir=root/'checkpoint',cache_dir=root/'hf_cache',token=False,max_workers=2,
        allow_patterns=['*.safetensors','*.json','*.txt','LICENSE*','README.md'])
    verified={}
    for name,item in expected.items():
        target=Path(path)/name
        actual=sha(target)
        if target.stat().st_size!=item['bytes'] or actual!=item['sha256']:
            raise ValueError(f'Checkpoint integrity failure: {name}')
        verified[name]={**item,'verified':True}
    (root/'checkpoint_verified.json').write_text(json.dumps({'model_id':plan['model_id'],
        'revision':plan['model_revision'],'files':verified,'verified_unix':time.time()},indent=2)+'\n')
    print('Checkpoint download and all upstream LFS SHA256 checks passed',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job',type=Path,required=True)
    main(parser.parse_args().job.resolve())
