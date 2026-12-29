#!/usr/bin/env python3
"""CPU-only validation with pinned official Qwen loader/processor; no weights or training."""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import sys
import time
import traceback
from zoneinfo import ZoneInfo

PROJECT = Path(os.environ.get('HOUSEHOLD_AGENT_PROJECT',Path(__file__).resolve().parents[1]))


def now():
    return datetime.now(ZoneInfo('Europe/Berlin')).isoformat(timespec='seconds')


def write(path, data):
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(data, indent=2) + '\n')
    temp.replace(path)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_label_span(ids, labels, expected_tail, image_token_id):
    """Require only the exact assistant action and its terminator to receive loss."""
    if len(ids) != len(labels) or not expected_tail or ids[-len(expected_tail):] != expected_tail:
        raise ValueError('Assistant suffix differs from exact action target')
    start = len(ids) - len(expected_tail)
    if any(label != -100 for label in labels[:start]):
        raise ValueError('Prompt or image tokens receive unintended supervision')
    if labels[start:] != expected_tail:
        raise ValueError('Assistant action is masked or has incorrect labels')
    if any(label != -100 for token, label in zip(ids, labels) if token == image_token_id):
        raise ValueError('Image token receives supervision')
    return start


def validate_batch(batch, examples, pad_token_id, context):
    import torch
    maximum = max(e['input_ids'].shape[-1] for e in examples)
    if maximum > context:
        raise ValueError('Batch would truncate a source example')
    if batch['input_ids'].shape != (len(examples), maximum):
        raise ValueError('Unexpected collated input shape')
    for i, example in enumerate(examples):
        length = example['input_ids'].shape[-1]
        if not torch.equal(batch['input_ids'][i, :length], example['input_ids'][0]):
            raise ValueError('Collator modified input order/content')
        if not torch.equal(batch['labels'][i, :length], example['labels'][0]):
            raise ValueError('Collator modified action labels')
        if not torch.all(batch['labels'][i, length:] == -100):
            raise ValueError('Padding receives supervision')
        if not torch.all(batch['input_ids'][i, length:] == pad_token_id):
            raise ValueError('Incorrect padding token')
        if not torch.equal(batch['position_ids'][:, i:i+1, :length], example['position_ids']):
            raise ValueError('Collator changed multimodal position IDs')
    if not torch.isfinite(batch['pixel_values']).all():
        raise ValueError('Nonfinite collated pixels')


def render_report(root, result, report_file=None):
    counts = result.get('splits', {})
    lines = ['# Coffee dataset — Qwen training-loader validation', '',
        f"Status: **{result['state']}**. Updated {now()}.", '',
        'This is preprocessing and collator validation only. No model weights loaded, '
        'no forward/backward pass, no optimizer, no GPU use, and no training or inference.', '',
        f"Pinned official Qwen3-VL loader commit: `{result['loader_commit']}`. "
        f"Qwen/Qwen3-VL-8B-Instruct processor revision: `{result['processor_revision']}`.", '',
        '| Split | Examples validated | Minimum tokens | Maximum tokens |',
        '| --- | ---: | ---: | ---: |']
    for name, value in counts.items():
        lines.append(f"| {name} | {value['validated']} | {value.get('min_tokens', '—')} | {value.get('max_tokens', '—')} |")
    lines.extend(['', 'Checked: actual official LazySupervisedDataset item preprocessing (strict direct item_fn, '
        'without its next-sample fallback); Qwen image decoding/resizing and chat template; '
        'previous/current image order; image token/grid correspondence; exact action token labels; '
        'all prompt/image tokens masked; finite pixel tensors; Qwen3-VL multimodal position IDs; '
        'and official padded batch collation.', '',
        'Validation settings: data_flatten=false, data_packing=false, context=8192, '
        'official DataArguments pixel limits (min12544/max451584), CPU threads=4. '
        'Pixel limits come from the training loader, replacing the processor download defaults. '
        'These are declared candidate training settings, not a reproduction of Ollama vision preprocessing.', '',
        '## Sequence truncation checks', ''])
    for budget, data in result.get('context_checks', {}).items():
        lines.append(f"- {budget} tokens: {data['truncated_examples']} examples truncated; "
                     f"{data['lost_all_action_labels']} lose all action labels; "
                     f"{data['partial_action_labels']} retain only part of the target.")
    lines.extend(['', f"Official padded batches checked: {result.get('collated_batches', 0)}. "
        f"Examples actually collated: {result.get('collated_examples', 0)}.", '',
        'The exported targets are action-only; recorded model-written memory/plan are empty. '
        'This does not validate learned reasoning or memory generation. The dataset contains '
        'one coffee task family and previously explored scene partitions, so no unseen-environment '
        'generalization or Qwen task-success claim follows from a loader pass.', '',
        'These checks validate input preparation only. Training and task evaluation '
        'are tracked separately.', '',
        f'Artifacts: `{root}/result.json`, `examples.jsonl`, `source_manifest.json`, '
        '`environment.json`, `training_data_config.json`, and `console.log`.', '',
        '[Official loader source](https://github.com/QwenLM/Qwen3-VL/blob/' + result['loader_commit'] +
        '/qwen-vl-finetune/qwenvl/data/data_processor.py).', ''])
    if result.get('exception'):
        lines.extend(['Validation error:', '```', result['exception'], '```', ''])
    text = '\n'.join(lines)
    (root / 'report.md').write_text(text)
    Path(report_file or PROJECT/'reports/coffee_training_loader_validation_2026-12-18.md').write_text(text)


def main(args):
    root, dataset_path = args.run_dir.resolve(), args.dataset_dir.resolve()
    manifest = json.loads((root / 'download_manifest.json').read_text())
    for relative, entry in manifest['files'].items():
        if digest(root / relative) != entry['sha256']:
            raise ValueError(f'Pinned dependency changed: {relative}')
    dependencies = {relative: digest(root / relative) for relative in manifest['files']}
    datasets_before = {path.name: digest(path) for path in dataset_path.glob('*.json')}
    result = {'state': 'running', 'started_berlin': now(), 'training_started': False,
        'model_weights_loaded': False, 'loader_commit': manifest['loader_commit'],
        'processor_revision': manifest['model_revision'], 'splits': {}, 'collated_batches': 0,
        'collated_examples': 0, 'context_checks': {str(n): {'truncated_examples': 0,
            'lost_all_action_labels': 0, 'partial_action_labels': 0} for n in (512,4096,8192,16384)}}
    write(root / 'result.json', result)
    started = time.monotonic()
    try:
        import torch
        from transformers import AutoProcessor
        torch.set_num_threads(4)
        torch.set_grad_enabled(False)
        sys.path.insert(0, str(root / 'upstream'))
        import qwenvl.data as registry
        from qwenvl.data.data_processor import LazySupervisedDataset, DataCollatorForSupervisedDataset, _build_messages
        from qwenvl.train.argument import DataArguments
        processor = AutoProcessor.from_pretrained(root / 'processor', local_files_only=True, trust_remote_code=False)
        processor.tokenizer.model_max_length = 8192
        packages = {}
        for name in ('torch','torchvision','transformers','tokenizers','huggingface-hub','qwen-vl-utils','Pillow'):
            packages[name] = importlib.metadata.version(name)
        write(root / 'environment.json', {'python': sys.version, 'packages': packages,
            'processor_class': type(processor).__name__, 'image_processor_class': type(processor.image_processor).__name__,
            'device': 'cpu', 'threads': 4})
        image_token_id = processor.tokenizer.convert_tokens_to_ids('<|image_pad|>')
        config = {'processor': str(root / 'processor'), 'model_max_length': 8192,
            'data_flatten': False, 'data_packing': False, 'model_type': 'qwen3vl',
            'action_only': True, 'datasets': {}}
        for split in ('train','validation','development_test'):
            key = 'coffee_' + split
            registry.data_dict[key] = {'annotation_path': str(dataset_path / f'{split}.json'),
                                       'data_path': str(dataset_path)}
            config['datasets'][key] = registry.data_dict[key]
        write(root / 'training_data_config.json', config)
        from PIL import Image
        sizes = Counter()
        for image in (dataset_path / 'images').glob('*.png'):
            with Image.open(image) as media:
                sizes[str(media.size)] += 1
        result['original_image_sizes'] = dict(sizes)
        result['processed_image_grids'] = {}
        collator = DataCollatorForSupervisedDataset(processor.tokenizer)
        with (root / 'examples.jsonl').open('w') as stream:
            for split in ('train','validation','development_test'):
                data_args = DataArguments(dataset_use='coffee_' + split, data_flatten=False, data_packing=False)
                data_args.model_type = 'qwen3vl'
                dataset = LazySupervisedDataset(processor, data_args)
                provenance = json.loads((dataset_path / f'{split}_provenance.json').read_text())
                if len(dataset) != len(provenance):
                    raise ValueError('Loader and provenance counts differ')
                split_stats = {'validated': 0}
                result['splits'][split] = split_stats
                batch_items = []
                for index, sample in enumerate(dataset.list_data_dict):
                    messages = _build_messages(sample, dataset_path)
                    expected_images = [str((dataset_path / path).resolve()) for path in sample['image']]
                    actual_images = [c['image'] for c in messages[0]['content'] if c['type'] == 'image']
                    if actual_images != expected_images:
                        raise ValueError('Loader changed previous/current image order')
                    # The normal __getitem__ silently substitutes the next example after failures.
                    # Directly invoke its real item_fn so each requested example must succeed itself.
                    item = dataset.item_fn([sample])
                    ids, labels = item['input_ids'][0].tolist(), item['labels'][0].tolist()
                    target = sample['conversations'][1]['value']
                    tail = processor.tokenizer.encode(target + '<|im_end|>\n', add_special_tokens=False)
                    answer_start = validate_label_span(ids, labels, tail, image_token_id)
                    grids = item['image_grid_thw']
                    if grids.shape != (len(expected_images), 3):
                        raise ValueError('Image grid count/shape mismatch')
                    image_tokens = int(sum(int(row.prod()) // processor.image_processor.merge_size**2 for row in grids))
                    if ids.count(image_token_id) != image_tokens:
                        raise ValueError('Visual grid and image tokens disagree')
                    if not torch.isfinite(item['pixel_values']).all():
                        raise ValueError('Nonfinite processed image values')
                    expected_patches = int(grids.prod(dim=1).sum())
                    if item['pixel_values'].shape[0] != expected_patches:
                        raise ValueError('Pixel patch and image grid mismatch')
                    if item['position_ids'].shape != (3,1,len(ids)):
                        raise ValueError('Invalid multimodal position IDs')
                    for grid in grids.tolist():
                        name = str(grid)
                        result['processed_image_grids'][name] = result['processed_image_grids'].get(name,0)+1
                    for budget, entry in result['context_checks'].items():
                        limit = int(budget)
                        if len(ids) > limit:
                            entry['truncated_examples'] += 1
                        if limit <= answer_start:
                            entry['lost_all_action_labels'] += 1
                        elif limit < len(ids):
                            entry['partial_action_labels'] += 1
                    if len(ids) > 8192:
                        raise ValueError('8192-token training context truncates this example')
                    record = {'split': split, 'index': index, 'episode': provenance[index]['episode_id'],
                        'decision': provenance[index]['decision'], 'tokens': len(ids),
                        'supervised_tokens': len(tail), 'images': len(expected_images),
                        'image_tokens': image_tokens, 'target': target, 'passed': True}
                    stream.write(json.dumps(record)+'\n')
                    split_stats['validated'] += 1
                    split_stats['min_tokens'] = min(split_stats.get('min_tokens',len(ids)),len(ids))
                    split_stats['max_tokens'] = max(split_stats.get('max_tokens',0),len(ids))
                    batch_items.append(item)
                    if len(batch_items) == 2 or index == len(dataset)-1:
                        batch = collator(batch_items)
                        validate_batch(batch, batch_items, processor.tokenizer.pad_token_id,8192)
                        result['collated_batches'] += 1
                        result['collated_examples'] += len(batch_items)
                        batch_items.clear()
                        del batch
                    if index % 20 == 0:
                        result['updated_berlin'] = now()
                        write(root / 'result.json', result)
                        stream.flush()
                        print(f'{split}: {index+1}/{len(dataset)} validated',flush=True)
        result['state'] = 'passed'
    except Exception:
        result['state'] = 'failed'
        result['exception'] = traceback.format_exc()
        traceback.print_exc()
    finally:
        result['datasets_unchanged'] = datasets_before == {path.name: digest(path) for path in dataset_path.glob('*.json')}
        result['upstream_unchanged'] = dependencies == {path: digest(root / path) for path in dependencies}
        if not result['datasets_unchanged'] or not result['upstream_unchanged']:
            result['state'] = 'failed'
        result['finished_berlin'] = now()
        result['elapsed_seconds'] = round(time.monotonic()-started,1)
        write(root / 'result.json', result)
        render_report(root,result,args.report_file)
        with (PROJECT / 'progress.md').open('a') as log:
            log.write(f"\n- [{now()}] Official Qwen training-loader validation finalized: {result['state']}; "
                f"validated {sum(s['validated'] for s in result['splits'].values())} examples, "
                f"{result['collated_batches']} actual batches. Pinned upstream/processor metadata and "
                f"details {root}/result.json; report {args.report_file or 'reports/coffee_training_loader_validation_2026-12-18.md'}. "
                f"Context checks {json.dumps(result['context_checks'])}. No model weights loaded, training, "
                'optimizer, forward pass, GPU allocation, baseline edits, commit or push.\n')
    return 0 if result['state']=='passed' else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir',type=Path,required=True)
    parser.add_argument('--dataset-dir',type=Path,required=True)
    parser.add_argument('--report-file',type=Path)
    sys.exit(main(parser.parse_args()))
