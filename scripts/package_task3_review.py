#!/usr/bin/env python3
"""Build offline review ZIPs from the saved task-3 parser-feedback episode."""
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import unquote
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import html
import io
import json
import zipfile
import argparse

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / 'results/parser_feedback_20261212T194050_973870Z'
OUT = ROOT / 'results/task3_parser_feedback_review'


def esc(value):
    return html.escape(str(value))


def write(name, data):
    target = OUT / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data if isinstance(data, bytes) else data.encode())


def details(title, value, opened=False):
    if not isinstance(value, str):
        value = json.dumps(value, indent=2, ensure_ascii=False)
    return f'<details {"open" if opened else ""}><summary>{esc(title)}</summary><pre>{esc(value)}</pre></details>'


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        self.links.extend(value for key, value in attrs if key in ('href', 'src') and value)


def main():
    global BUNDLE, OUT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, default=BUNDLE)
    parser.add_argument('--output-name', default=OUT.name)
    parser.add_argument('--report', type=Path, default=ROOT/'reports/parser_feedback_2026-12-12.md')
    args = parser.parse_args()
    BUNDLE = args.bundle.resolve()
    OUT = ROOT/'results'/args.output_name
    assert OUT.parent == ROOT/'results', 'Output name must be a plain directory name'
    OUT.mkdir(exist_ok=False)
    plan_path = next((BUNDLE / 'tasks/01/run').rglob('plan.json'))
    plan = json.loads(plan_path.read_text())
    result = json.loads((BUNDLE / 'tasks/01/result.json').read_text())
    refs = json.loads((BUNDLE / 'image_reference_resolution.json').read_text())
    steps = plan['steps']
    count = len(steps)
    assert count == len(refs) == result['recorded_decisions']
    variant = json.loads((BUNDLE/'manifest.json').read_text())['intervention']
    assets = {}
    sections = []
    mapping = []
    for number, (step, ref) in enumerate(zip(steps, refs), 1):
        assert ref['decision'] == number
        stem = f'decision_{number:04}'
        snapshot = plan_path.parent / f'state_feedback/{stem}.json'
        prompt = plan_path.parent / f'state_feedback/{stem}.txt'
        metadata = json.loads(snapshot.read_text())
        assert hashlib.sha256(prompt.read_bytes()).hexdigest() == metadata['prompt_sha256']
        write(f'prompts/{stem}.txt', prompt.read_bytes())
        write(f'evidence/state_feedback/{stem}.json', snapshot.read_bytes())
        response = step['model_response']
        write(f'responses/{stem}.txt', '' if response is None else response)
        for extra in ('memory_after', 'recovery'):
            path = plan_path.parent/f'state_feedback/{stem}_{extra}.json'
            if path.exists():
                write(f'evidence/state_feedback/{path.name}', path.read_bytes())
        panels = []
        image_map = {'decision': number}
        for key, label in [('current_image', 'Current input image (before this action)'),
                           ('previous_image', 'Previous image supplied with this decision')]:
            record = ref[key]
            if record is None:
                panels.append(f'<figure><figcaption>{esc(label)}: none</figcaption></figure>')
                image_map[key] = None
                continue
            data = (BUNDLE / record['resolved_relative_to_bundle']).read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            assert digest == record['sha256']
            if digest not in assets:
                assets[digest] = data
                with Image.open(io.BytesIO(data)) as original:
                    preview = original.convert('RGB')
                    preview.thumbnail((1024, 1024))
                    buf = io.BytesIO()
                    preview.save(buf, format='JPEG', quality=80, optimize=True)
                write(f'assets/{digest}.jpg', buf.getvalue())
            image_map[key] = {'original_sha256': digest, 'preview': f'assets/{digest}.jpg',
                              'original_recorded_path': record['recorded']}
            panels.append(f'<figure><figcaption>{esc(label)}</figcaption><a href="assets/{digest}.jpg"><img loading="lazy" src="assets/{digest}.jpg" alt="Decision {number}: {esc(label)}"></a></figure>')
        mapping.append(image_map)
        status = 'SUCCESS' if step['action_success'] is True else 'FAILURE'
        sections.append(
            f'<section id="decision-{number}" data-failed="{str(step["action_success"] is False).lower()}">'
            f'<h2>Decision {number}: {esc(step["action_desc"])} — <span class="{status.lower()}">{status}</span></h2>'
            f'<div class="images">{"".join(panels)}</div>'
            + details('Execution / parser log', step.get('log', ''), True)
            + details('Recorded current state and previous failure', metadata)
            + details('Full model response' if response is not None else 'Controller action — no model request or response', response, True)
            + details('Full saved prompt' if metadata.get('model_request_sent', True) else 'Rendered prompt — not sent to model', prompt.read_text())
            + f'<p><a href="prompts/{stem}.txt">Raw prompt</a> · <a href="responses/{stem}.txt">Raw response</a> · '
              f'<a href="evidence/state_feedback/{stem}.json">Raw state snapshot</a></p>'
            + details('Recorded observations, memory, history and pose',
                      {k: step.get(k) for k in ['observations', 'memory', 'updated_memory', 'history', 'pose']})
            + f'<p><a href="#decision-{max(1, number-1)}">Previous</a> · <a href="#decision-{min(count, number+1)}">Next</a> · <a href="#top">Top</a></p></section>')

    write('evidence/plan.json', plan_path.read_bytes())
    for name in ['manifest.json', 'summary.json', 'comparison.json', 'validation.json',
                 'parser_feedback_events.json', 'decision_analysis.json', 'image_reference_resolution.json',
                 'intervention.patch', 'visibility_recovery.patch', 'episode_memory.patch']:
        if (BUNDLE/name).exists():
            write(f'evidence/{name}', (BUNDLE / name).read_bytes())
    write('evidence/result.json', (BUNDLE / 'tasks/01/result.json').read_bytes())
    write('evidence/console.log', (BUNDLE / 'tasks/01/console.log').read_bytes())
    write('report.md', args.report.read_bytes())
    write('image_map.json', json.dumps(mapping, indent=2))
    write('README.txt', f'Task 3: {variant}.\n'
          'Extract the ZIP and open index.html in your browser. No server or internet required.\n'
          f'All {count} actions are included, with full saved prompts, responses, logs and recorded state.\n'
          'Screenshots show model inputs BEFORE each action, not final-state proof.\n'
          'Small ZIP: JPEG previews, quality 80, maximum dimension 1024. Raw prompts/evidence are unchanged.\n'
          'Original-images ZIP also includes byte-identical PNGs in originals/ and links in originals.html.\n'
          'Original absolute server paths are preserved; image_map.json maps them to portable previews.\n'
          'Controller actions have no model response. Their saved rendered prompts were not sent.\n'
          f'Outcome: {"PASS" if result["passed"] else "FAIL"}; {count} actions; stop: {result["fail_reason"] or "goals completed"}.\n')
    page = '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Task 3 — episode review</title><style>body{max-width:1250px;margin:auto;padding:20px;font:16px/1.5 system-ui;color:#222}section{border-top:2px solid #ccc;padding:20px 0}.images{display:flex;flex-wrap:wrap;gap:15px}figure{flex:1;min-width:280px;margin:0}img{width:100%;height:auto}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f3f4f6;padding:14px;max-height:650px;overflow:auto}summary{cursor:pointer;font-weight:600;padding:8px}a{color:#1454a0}.failure{color:#a41616}.success{color:#146b32}nav{display:flex;flex-wrap:wrap;gap:8px}nav a{padding:3px 7px;background:#eee}header{background:#f5f7fb;padding:20px}</style>'
    # Derive the header and navigation from the actual selected run.
    header = f'<header id="top"><h1>Task 3: coffee mug</h1><p>{esc(variant)}</p><p><strong>{"PASS" if result["passed"] else "FAIL"} · {count} actions · {esc(result["fail_reason"] or "goals completed")} · {result["invalid_responses"]} invalid responses</strong></p><p>Images show input before the action. Previews are compressed; full prompts and responses are preserved. Controller actions are labeled separately; their rendered prompts were not sent.</p><p><a href="report.md">Experiment report</a> · <a href="evidence/result.json">Official result</a> · <a href="README.txt">Package guide</a></p>'
    header += details('Final evaluator goals', plan['goal'])
    header += '<nav>'+''.join(f'<a href="#decision-{i}">{i}</a>' for i in range(1, count+1))+'</nav></header>'
    page += header+''.join(sections)+'</html>'
    write('index.html', page)

    # Validate all portable viewer links and decision anchors before packaging.
    parser = Links()
    parser.feed(page)
    for link in parser.links:
        if link.startswith('#'):
            assert f'id="{link[1:]}"' in page, link
        else:
            assert (OUT / unquote(link.split('#')[0])).is_file(), link
    common = [(p.relative_to(OUT).as_posix(), p.read_bytes()) for p in sorted(OUT.rglob('*')) if p.is_file()]
    archive_paths = []
    for original_images in (False, True):
        filename = args.output_name.removesuffix('_review')+'_original_images.zip' if original_images else args.output_name+'.zip'
        target = OUT.parent / filename
        with zipfile.ZipFile(target, 'x', zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for name, data in common:
                archive.writestr(f'{OUT.name}/{name}', data)
            if original_images:
                original_page = '<!doctype html><meta charset="utf-8"><title>Original input images</title><h1>Original task-3 PNG inputs</h1><a href="index.html">Return to review</a>'
                for item in mapping:
                    original_page += f'<h2>Decision {item["decision"]}</h2>'
                    for kind in ('current_image', 'previous_image'):
                        if item[kind]:
                            original_page += f'<p><a href="originals/{item[kind]["original_sha256"]}.png">{kind}</a></p>'
                archive.writestr(f'{OUT.name}/originals.html', original_page)
                for digest, data in assets.items():
                    archive.writestr(f'{OUT.name}/originals/{digest}.png', data)
        with zipfile.ZipFile(target) as archive:
            assert archive.testzip() is None
            for name, data in common:
                assert archive.read(f'{OUT.name}/{name}') == data
            if original_images:
                for digest, data in assets.items():
                    assert archive.read(f'{OUT.name}/originals/{digest}.png') == data
        archive_paths.append({'path': str(target), 'bytes': target.stat().st_size})
    validation = {'decisions': count, 'unique_input_images': len(assets), 'input_image_references': sum(bool(x[k]) for x in mapping for k in ('current_image', 'previous_image')),
                  'prompt_hashes_verified': count, 'viewer_links_verified': True, 'zip_crc_and_bytes_verified': True,
                  'browser_rendering_verified': False, 'archives': archive_paths}
    write('package_validation.json', json.dumps(validation, indent=2))
    stamp = datetime.now(ZoneInfo('Europe/Berlin')).isoformat(timespec='seconds')
    with (ROOT / 'progress.md').open('a') as log:
        log.write(f'\n- [{stamp}] Packaged task-03 {variant} without rerunning inference: {count} actions, {len(assets)} unique input images, full prompts/responses/state/logs, raw evaluator evidence; controller attribution retained. Archives: '+', '.join(a['path'] for a in archive_paths)+'. Prompt hashes, image hashes, portable links/anchors, ZIP CRCs and archived byte equality passed. Browser rendering not tested. Validation: '+str(OUT/'package_validation.json')+'.\n')
    print(json.dumps(validation, indent=2))


if __name__ == '__main__':
    main()
