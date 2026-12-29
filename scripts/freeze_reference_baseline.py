#!/usr/bin/env python3
"""Preserve or verify the archived parser-feedback v2 reference; never run inference."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import urllib.request
from zoneinfo import ZoneInfo

PROJECT = Path(__file__).resolve().parents[1]
NAME = 'parser_feedback_v2'
SOURCE = PROJECT/'results/parser_feedback_20261212T194050_973870Z'
COMPARISON = PROJECT/'results/five_coffee_comparison_20261213T140601_901848Z'
CATALOG = PROJECT/'baselines'/NAME
STORE = Path('/data/5pourghe/ollama-qwen/models')
RUNTIME = Path('/data/5pourghe/ollama-qwen/0.40.15')
API = 'http://127.0.0.1:11435'


def digest(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(4*1024*1024), b''):
            value.update(block)
    return value.hexdigest()


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True)+'\n')


def read(path):
    return json.loads(path.read_text())


def api(endpoint, data=None):
    request = urllib.request.Request(API+'/api/'+endpoint,
        data=json.dumps(data).encode() if data is not None else None,
        headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def check_identity(expected_version, expected_digest, model, version, tags):
    if version != expected_version:
        raise ValueError('Ollama version differs from the archived reference')
    matches = [item for item in tags['models'] if item['name'] == model]
    if len(matches) != 1 or matches[0]['digest'] != expected_digest:
        raise ValueError('Model digest differs from the archived reference')


def inventory(root):
    result = {}
    for path in sorted(root.rglob('*')):
        rel = str(path.relative_to(root))
        if path.is_symlink():
            target = path.readlink()
            if target.is_absolute() or not path.resolve().is_relative_to(root.resolve()):
                raise ValueError(f'External symlink forbidden in payload: {rel}')
            result[rel] = {'kind':'symlink', 'target':str(target)}
        elif path.is_file():
            result[rel] = {'kind':'file', 'sha256':digest(path), 'bytes':path.stat().st_size}
    return result


def check_inventory(root, expected):
    actual = inventory(root)
    changed = sorted(key for key in actual.keys() | expected.keys() if actual.get(key) != expected.get(key))
    if changed:
        raise ValueError(f'Frozen payload changed: {changed[:15]}')
    return actual


def copy_checked(source, destination, expected=None):
    if source.is_symlink():
        raise ValueError(f'Expected an independent regular source file: {source}')
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    actual = digest(destination)
    if expected is not None and actual != expected:
        raise ValueError(f'Source/copy hash mismatch: {source}')
    # Never make a hard link to a mutable source model/cache.
    if source.stat().st_dev == destination.stat().st_dev and source.stat().st_ino == destination.stat().st_ino:
        raise ValueError(f'Copy unexpectedly aliases its source: {source}')
    return actual



def copy_model_manifest(source, store, destination, expected):
    resolved = source.resolve()
    if not resolved.is_relative_to(store.resolve()):
        raise ValueError('Model manifest points outside its model store')
    relative = source.relative_to(store)
    if source.is_symlink():
        if source.readlink().is_absolute():
            raise ValueError('Absolute model manifest link is not portable')
        copy_checked(resolved, destination/resolved.relative_to(store.resolve()), expected)
        link = destination/relative
        link.parent.mkdir(parents=True,exist_ok=True)
        link.symlink_to(source.readlink())
    else:
        copy_checked(source, destination/relative, expected)


def verify(lock_path, live=False):
    lock = read(lock_path)
    root = Path(lock['artifact_root'])
    manifest_path = root/'manifest.json'
    if digest(manifest_path) != lock['manifest_sha256']:
        raise ValueError('Frozen manifest does not match the catalog lock')
    manifest = read(manifest_path)
    records = check_inventory(root/'payload', manifest['payload'])
    if live:
        check_identity(manifest['server_version'], manifest['model_digest'],
            manifest['config']['model'], api('version'), api('tags'))
    return {'verified':True, 'baseline':manifest['name'], 'artifact_root':str(root),
        'files':sum(v['kind']=='file' for v in records.values()),
        'bytes':sum(v.get('bytes',0) for v in records.values()),
        'model_digest':manifest['model_digest'], 'live_server_checked':live}


def freeze():
    if (CATALOG/'lock.json').exists():
        raise FileExistsError('Baseline is already frozen; use verify. Existing reference will not be overwritten.')
    original = read(SOURCE/'manifest.json')
    config = original['baseline_config']
    for rel, expected in original['frozen_sha256'].items():
        if digest(SOURCE/'frozen_benchmark'/rel) != expected:
            raise ValueError(f'Archived v2 source changed: {rel}')
    # Prove this is the same archived variant used in all five old arms.
    for number in range(1,6):
        job = COMPARISON/'jobs'/f'pair_{number:02d}_old'
        old = read(job/'manifest.json')
        if old['frozen_sha256'] != original['frozen_sha256'] or old['baseline_config'] != config:
            raise ValueError(f'Old comparison arm differs: {job}')
    expected_version = read(SOURCE/'server_version_before.json')
    expected_tag = next(t for t in read(SOURCE/'server_tags_before.json')['models'] if t['name']==config['model'])
    version, tags = api('version'), api('tags')
    check_identity(expected_version, expected_tag['digest'], config['model'], version, tags)
    show = api('show', {'model':config['model']})
    if '16384' not in show.get('parameters',''):
        raise ValueError('Expected 16K context alias parameters')
    tag_name = config['model'].split(':',1)[1]
    candidates = [p for p in STORE.rglob(tag_name) if p.is_file() and digest(p)==expected_tag['digest']]
    if len(candidates) != 1:
        raise ValueError(f'Expected exactly one matching on-disk model manifest, found {len(candidates)}')
    model_manifest = candidates[0]
    model_data = read(model_manifest)
    entries = [model_data['config'], *model_data['layers']]
    required = sum(entry['size'] for entry in entries) + sum(p.stat().st_size for p in RUNTIME.rglob('*') if p.is_file() and not p.is_symlink())
    if shutil.disk_usage(PROJECT).free < required + 1024**3:
        raise ValueError('Insufficient disk space for independent model/runtime copies')
    stamp = datetime.now(ZoneInfo('Europe/Berlin')).strftime('%Y%m%dT%H%M%S%z')
    root = PROJECT/'results/frozen_baselines'/f'{NAME}_{stamp}'
    root.mkdir(parents=True, exist_ok=False)
    payload = root/'payload'
    payload.mkdir()
    print(f'Freezing {NAME} in {root}', flush=True)
    for rel, expected in original['frozen_sha256'].items():
        copy_checked(SOURCE/'frozen_benchmark'/rel, payload/'benchmark'/rel, expected)
    tasks = []
    for rel, expected in sorted(original['external_sha256'].items()):
        if not rel.startswith('Generated/magt_benchmark/'):
            continue
        source = Path(original['benchmark'])/rel
        destination = payload/'dataset'/Path(rel).relative_to('Generated')
        copy_checked(source, destination, expected)
        task = read(destination)
        tasks.append({'name':task['name'], 'scene':task['scene'], 'sha256':expected,
            'path':str(destination.relative_to(payload)), 'randomization':task['randomization'],
            'initial_pose':task.get('initial_pose')})
    if len(tasks) != 108:
        raise ValueError(f'Expected 108 archived benchmark definitions, found {len(tasks)}')
    print('Archived source, prompts, starting caches and 108 tasks verified.', flush=True)
    copy_model_manifest(model_manifest, STORE, payload/'model_store', expected_tag['digest'])
    for entry in entries:
        algorithm, value = entry['digest'].split(':',1)
        if algorithm!='sha256':raise ValueError('Unsupported model digest')
        rel = Path('blobs')/('sha256-'+value)
        if (STORE/rel).stat().st_size != entry['size']:raise ValueError(f'Model blob size mismatch: {rel}')
        print(f'Copying model component ({entry["size"]:,} bytes)',flush=True)
        copy_checked(STORE/rel, payload/'model_store'/rel, value)
    print('Copying pinned Ollama executable and runtime libraries.',flush=True)
    shutil.copytree(RUNTIME, payload/'ollama_runtime', symlinks=True)
    save(payload/'config.json', config)
    save(payload/'tasks.json', tasks)
    save(payload/'provenance/original_manifest.json', original)
    save(payload/'provenance/model_show.json', show)
    save(payload/'provenance/server_version.json', version)
    save(payload/'provenance/model_tag.json', expected_tag)
    for name in ('summary.json','validation.json','server_ps_validation.json','intervention.patch'):
        copy_checked(SOURCE/name, payload/'provenance'/('v2_'+name))
    for number in range(1,6):
        job = COMPARISON/'jobs'/f'pair_{number:02d}_old'
        for name in ('comparison_result.json','validation.json'):
            copy_checked(job/name, payload/'provenance/comparison'/f'pair_{number:02d}_{name}')
    copy_checked(COMPARISON/'drink_audit.json', payload/'provenance/comparison/drink_audit.json')
    for name in ('launcher_snapshot.py','run_development_baseline.py','run_detailed_feedback.py'):
        copy_checked(SOURCE/name, payload/'tools'/name)
    copy_checked(Path(__file__), payload/'tools/freeze_reference_baseline.py')
    # Record installed package versions without copying a mutable shared venv.
    code = 'import sys,json,importlib.metadata as m; print(json.dumps({"python":sys.version,"executable":sys.executable,"packages":sorted([{"name":d.metadata["Name"],"version":d.version} for d in m.distributions()],key=lambda x:x["name"].lower())},indent=2))'
    capture = subprocess.run(['uv','run','--project',original['benchmark'],'--no-sync','--offline','python','-c',code],
        capture_output=True,text=True,check=True)
    save(payload/'environment.json', json.loads(capture.stdout))
    launcher = '''#!/usr/bin/env bash
set -eu
baseline_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
export OLLAMA_HOST="${BASELINE_OLLAMA_HOST:-127.0.0.1:11436}"
export OLLAMA_MODELS="$baseline_dir/model_store"
export OLLAMA_NUM_PARALLEL=1
export OLLAMA_MAX_LOADED_MODELS=1
export OLLAMA_NO_CLOUD=true
exec "$baseline_dir/ollama_runtime/bin/ollama" serve
'''
    (payload/'serve_reference.sh').write_text(launcher)
    (payload/'serve_reference.sh').chmod(0o755)
    records = inventory(payload)
    manifest = {'schema_version':1,'name':NAME,'created_berlin':datetime.now(ZoneInfo('Europe/Berlin')).isoformat(),
        'source_variant':str(SOURCE),'comparison':str(COMPARISON),'model_digest':expected_tag['digest'],
        'server_version':version,'config':config,'task_count':len(tasks),'payload':records,
        'features':{'verified_current_state':True,'occupied_hand_pickup_guard':True,'exact_parser_feedback':True,
            'model_written_memory':True,'controller_visibility_recovery':False,'observed_spatial_memory':False,'ordered_completion_gate':False},
        'historical_results':{'tasks':5,'full_passes':0,'actual_coffee_consumed':4},
        'scope':'Modified official AsgardBench runner with privileged verified state. Existing GGUF Q4_K_M inference baseline; no trainable checkpoint or training dataset created.',
        'dependencies':'Ollama binary/libraries, model files, source/uv.lock/python requirement and installed package inventory preserved. Shared Python venv, host GPU driver and AI2-THOR engine/assets are external; rebuild/check them before a future run. benchmark/.git is archived version-label pointer only, not a source dependency.',
        'reuse_policy':'Never execute in this archive. Verify lock, copy benchmark/tasks/caches into a fresh writable job, restore recorded Python environment and use official runner. Preserve model identity, num_ctx=16384 and API temperature=0 override (model default temperature is 1). Same software/seeds do not guarantee identical rendered pixels or model outputs.',
        'evaluation_policy':'All 108 tasks have been evaluated previously; no new train/validation/test scene split is assigned here. Do not call them unseen test data.'}
    save(root/'manifest.json',manifest)
    CATALOG.mkdir(parents=True,exist_ok=True)
    save(CATALOG/'lock.json',{'name':NAME,'artifact_root':str(root),'manifest_sha256':digest(root/'manifest.json'),
        'model_digest':expected_tag['digest'],'config':config,'source_variant':str(SOURCE),
        'frozen_files':sum(v['kind']=='file' for v in records.values()),'frozen_bytes':sum(v.get('bytes',0) for v in records.values())})
    # Protect the separate archive against accidental edits; preserve executable bits.
    for path in sorted(root.rglob('*'),key=lambda p:len(p.parts),reverse=True):
        if not path.is_symlink():path.chmod(path.stat().st_mode & ~0o222)
    root.chmod(root.stat().st_mode & ~0o222)
    print(json.dumps(verify(CATALOG/'lock.json',live=True),indent=2),flush=True)
    return root


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['freeze','verify'])
    parser.add_argument('--lock',type=Path,default=CATALOG/'lock.json')
    parser.add_argument('--check-live',action='store_true',help='Also check the existing server version/model identity; never loads a model')
    args = parser.parse_args()
    if args.action=='freeze':freeze()
    else:print(json.dumps(verify(args.lock,args.check_live),indent=2))


if __name__=='__main__':main()
