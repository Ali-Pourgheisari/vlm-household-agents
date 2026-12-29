#!/usr/bin/env python3
"""Serve verified archived weights using fresh writable Ollama metadata."""
import argparse
import os
from pathlib import Path
import shutil

from freeze_reference_baseline import CATALOG, read, verify


def prepare_store(source, workspace):
    if workspace.exists():
        raise FileExistsError('Choose a new serving workspace; existing metadata is never reused')
    workspace.mkdir(parents=True)
    store=workspace/'models'
    store.mkdir()
    for path in sorted(source.rglob('*')):
        destination=store/path.relative_to(source)
        if path.is_symlink():
            destination.parent.mkdir(parents=True,exist_ok=True)
            destination.symlink_to(path.readlink())
        elif path.is_dir():
            destination.mkdir(parents=True,exist_ok=True)
        elif path.is_file():
            destination.parent.mkdir(parents=True,exist_ok=True)
            if path.parent.name=='blobs':
                destination.symlink_to(path.resolve())
            else:
                shutil.copyfile(path,destination)
    (store/'manifests').mkdir(exist_ok=True)
    return store


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lock',type=Path,default=CATALOG/'lock.json')
    parser.add_argument('--work-dir',type=Path,required=True,help='Fresh directory for server metadata, outside the archive')
    parser.add_argument('--host',default='127.0.0.1:11436')
    args=parser.parse_args()
    result=verify(args.lock)
    root=Path(result['artifact_root'])
    workspace=args.work_dir.resolve()
    if workspace.is_relative_to(root):
        parser.error('Serving workspace must be outside the frozen archive')
    store=prepare_store(root/'payload/model_store',workspace)
    env=os.environ.copy()
    env.update(OLLAMA_HOST=args.host,OLLAMA_MODELS=str(store),OLLAMA_NUM_PARALLEL='1',
        OLLAMA_MAX_LOADED_MODELS='1',OLLAMA_NO_CLOUD='true',OLLAMA_NOPRUNE='true')
    os.chdir(workspace)
    binary=root/'payload/ollama_runtime/bin/ollama'
    print(f'Serving frozen {result["baseline"]} on {args.host}; metadata: {workspace}',flush=True)
    os.execve(binary,[str(binary),'serve'],env)


if __name__=='__main__':main()
