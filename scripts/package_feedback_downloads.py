#!/usr/bin/env python3
"""Package the existing workspace for small, independently extractable downloads."""
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import unquote
import hashlib, html, json, re, zipfile
ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'results/feedback_investigation_workspace'
OUT = ROOT / 'results/feedback_small_downloads'
LIMIT = 4_000_000

def archive(path, files):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, data in files:
            z.writestr('feedback_review/' + name, data)
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None

class Links(HTMLParser):
    def __init__(self):
        super().__init__(); self.paths = set()
    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key in ('href', 'src') and value and not value.startswith(('#', 'http:', 'https:', 'blob:', 'data:')):
                self.paths.add(unquote(value.split('#')[0]))

def main():
    OUT.mkdir(exist_ok=False)
    core = []
    for path in sorted(SRC.rglob('*')):
        if not path.is_file() or path.suffix == '.png':
            continue
        name = path.relative_to(SRC).as_posix()
        data = path.read_bytes()
        if path.suffix == '.html':
            text = data.decode()
            text = text.replace('<main>', '<main><p class="notice">Small-download edition: screenshots are optional. Extract screenshot ZIPs beside the text ZIP so all files merge into feedback_review/. Recorded text is retained. Original screenshots load when their packs are installed.</p>', 1)
            text = text.replace('<img ', '<img onerror="this.alt=\'Screenshot not downloaded: install the optional image packs for this task\';this.style.height=\'60px\'" ')
            data = text.encode()
        core.append((name, data))
    instructions = ('Extract feedback_text.zip, then open feedback_review/index.html.\n'
                    'This package includes all 14 task comparisons, all episode text, saved prompts, outputs and raw text evidence.\n'
                    'Screenshots are optional: extract the desired task image ZIPs into the SAME parent directory.\n'
                    'Allow folder merging. All ZIPs contain feedback_review/; no joining command is required.\n'
                    'Each screenshot ZIP is independently extractable and under 4,000,000 bytes.\n'
                    'Install every image part for a task for complete screenshot coverage, then refresh the page.\n'
                    'Original PNG bytes are unchanged. Some screenshots are shared across tasks and may be present in several packs.\n'
                    'The original workspace and archive remain unchanged.\n')
    core.append(('SMALL_DOWNLOADS.txt', instructions.encode()))
    archive(OUT / 'feedback_text.zip', core)
    core_names = {name for name, _ in core}
    image_names = {p.relative_to(SRC).as_posix() for p in (SRC/'assets').glob('*.png')}
    for name, data in core:
        if name.endswith('.html'):
            links = Links(); links.feed(data.decode())
            assert all(x in core_names or x in image_names for x in links.paths), (name, links.paths - core_names - image_names)
    comparison = json.loads((SRC/'evidence/comparison.json').read_text())
    records = []
    for number, task in enumerate(comparison['tasks'], 1):
        tid = f'{number:02}'
        pages = [SRC/f'task_{tid}.html', SRC/f'{tid}_simple.html', SRC/f'{tid}_detailed.html']
        images = sorted(set(re.findall(r'assets/[a-f0-9]+\.png', ''.join(p.read_text() for p in pages))))
        chunks = []; current = []; size = 0
        for name in images:
            data = (SRC/name).read_bytes()
            assert len(data) + 1000 < LIMIT
            if current and size + len(data) + 1000 > LIMIT:
                chunks.append(current); current = []; size = 0
            current.append((name, data)); size += len(data) + 1000
        if current:
            chunks.append(current)
        packs = []
        for part, files in enumerate(chunks, 1):
            filename = f'task_{tid}_images_{part:02}.zip'
            archive(OUT/filename, files)
            assert (OUT/filename).stat().st_size < LIMIT
            # Verify unmodified source bytes in the completed archive.
            with zipfile.ZipFile(OUT/filename) as z:
                for name, data in files:
                    assert z.read('feedback_review/' + name) == data
            packs.append({'file': filename, 'bytes': (OUT/filename).stat().st_size, 'images': len(files)})
        records.append({'task': tid, 'name': task['task_name'], 'transition': task['transition'], 'packs': packs, 'images': len(images)})
    manifest = {'core_bytes': (OUT/'feedback_text.zip').stat().st_size, 'limit_bytes': LIMIT, 'tasks': records,
                'validation': 'ZIP CRCs, HTML file links, and exact original PNG bytes verified; browser rendering not verified.'}
    (OUT/'manifest.json').write_text(json.dumps(manifest, indent=2))
    rows = []
    for r in sorted(records, key=lambda x: (x['task'] not in ['01','04','09'], x['task'])):
        links = ' · '.join(f'<a href="{p["file"]}" download>Part {i} ({p["bytes"]/1e6:.2f} MB)</a>' for i,p in enumerate(r['packs'],1))
        rows.append(f'<section><h2>Task {r["task"]}: {html.escape(r["name"])}</h2><p>{r["transition"].replace("_", " ")} · {r["images"]} unique screenshots</p><p>{links}</p></section>')
    (OUT/'index.html').write_text('<!doctype html><html lang="en"><meta charset="utf-8"><title>Small feedback downloads</title><style>body{max-width:950px;margin:40px auto;padding:20px;font:16px/1.6 system-ui}section{border-top:1px solid #ccc}a{color:#1454a0}</style><h1>Small feedback downloads</h1><p>1. <a download href="feedback_text.zip">Download all task text (' + f'{manifest["core_bytes"]/1e6:.2f}' + ' MB)</a>, extract it and open feedback_review/index.html.</p><p>2. Optionally download screenshot parts for a task below. Each is under 4 MB. Extract them into the same parent folder, merging feedback_review/. Refresh the task page after extraction. No file joining is needed.</p><p>Start with tasks 01, 04 and 09. Text includes saved prompts, full model outputs, execution logs and raw evidence. Original screenshots are unchanged; missing images remain visibly labeled until installed.</p>'+''.join(rows)+'</html>')
    (OUT/'README.txt').write_text(instructions)
    print(json.dumps({'core_MB': manifest['core_bytes']/1e6, 'task_packs': {r['task']: len(r['packs']) for r in records}, 'validation': manifest['validation']}, indent=2))

if __name__ == '__main__':
    main()
