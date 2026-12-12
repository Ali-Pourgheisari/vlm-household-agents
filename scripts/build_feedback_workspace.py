#!/usr/bin/env python3
"""Package existing paired evaluation evidence as an offline HTML workspace."""
from pathlib import Path
import hashlib, html, json, shutil, zipfile, re
from urllib.parse import quote, unquote
from html.parser import HTMLParser
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'results/development_baseline_20261203T075704Z'
DETAIL=ROOT/'results/development_detailed_20261203T113535Z'
OUT=ROOT/'results/feedback_investigation_workspace'
assert not OUT.exists(), f'Output already exists: {OUT}'
OUT.mkdir(); (OUT/'assets').mkdir(); (OUT/'evidence').mkdir()
comparison=json.loads((DETAIL/'comparison.json').read_text())
manifest=[]; image_count=0; episode_count=0

def esc(v): return html.escape(str(v))
def write(path,s): (OUT/path).write_text(s,encoding='utf-8')
def copy(src,dst):
 dst=OUT/dst;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst)
 assert hashlib.sha256(src.read_bytes()).digest()==hashlib.sha256(dst.read_bytes()).digest()

def image_asset(src):
 b=src.read_bytes(); sha=hashlib.sha256(b).hexdigest(); rel=f'assets/{sha}.png'
 if not (OUT/rel).exists():
  (OUT/rel).write_bytes(b); manifest.append({'path':rel,'sha256':sha,'bytes':len(b)})
 return rel

CSS='''*{box-sizing:border-box}body{margin:0;background:#f3f5f8;color:#1c2938;font:15px/1.5 system-ui,sans-serif}header,main{max-width:1550px;margin:auto;padding:20px}header{background:#142c44;color:white;max-width:none}header>div{max-width:1510px;margin:auto}a{color:#175b9d}header a{color:#c6e4ff}h1{font-size:26px;margin:6px 0}h2{font-size:21px}button,input,select,textarea{font:inherit;padding:8px;border:1px solid #bac8d6;border-radius:6px}button{cursor:pointer;background:white}nav,.toolbar{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin:15px 0}.card,section{background:white;border:1px solid #d5dfe9;border-radius:9px;padding:18px;margin:15px 0}.muted,small{color:#53677b}.pass{color:#087845}.fail{color:#ad293c}.badge{display:inline-block;background:#e6edf5;padding:3px 8px;border-radius:6px}table{border-collapse:collapse;width:100%;background:white}th,td{text-align:left;padding:11px;border-bottom:1px solid #dce4ec;vertical-align:top}th{background:#e8eef5}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f0f3f7;padding:12px;max-height:550px;overflow:auto}img{width:100%;max-height:580px;object-fit:contain;background:#e8edf2}.pair{display:grid;grid-template-columns:1fr 1fr;gap:20px}.steps{display:flex;flex-wrap:wrap;gap:5px}.steps a{padding:4px 8px;background:#e6edf5;border-radius:4px}.error{border-left:4px solid #b4414c;padding-left:12px}.notice{background:#fff3d4;padding:12px;border-radius:6px}.sticky{position:sticky;top:0;background:#f3f5f8;z-index:2;padding:10px;border-bottom:1px solid #d5dfe9}details{margin:10px 0}summary{cursor:pointer;font-weight:600}textarea{width:100%;min-height:180px}.thumbnail{max-width:150px;max-height:120px}.hidden{display:none!important}@media(max-width:850px){.pair{grid-template-columns:1fr}table{font-size:12px}th,td{padding:5px}}'''
write('style.css',CSS)

def page(title,body,script=''):
 return '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>'+esc(title)+'</title><link rel="stylesheet" href="style.css"><header><div><a href="index.html">All tasks</a><h1>'+esc(title)+'</h1></div></header><main>'+body+'</main>'+script+'</html>'

def rawdetails(label,obj):
 return '<details><summary>'+esc(label)+'</summary><pre>'+esc(obj if isinstance(obj,str) else json.dumps(obj,indent=2))+'</pre></details>'

def render_step(step,idx,img,ep,previous=None,total=0):
 success=step.get('action_success'); status='SUCCESS' if success is True else 'FAILURE' if success is False else 'UNKNOWN'
 repeated=previous and success is False and previous.get('action_success') is False and (step.get('action'),step.get('object'))==(previous.get('action'),previous.get('object'))
 return f'''<section id="step-{idx}" data-failed="{str(success is False).lower()}" data-invalid="{str(step.get('action')=='invalid_response').lower()}"><h2>Decision {idx+1}: {esc(step.get('action_desc',''))}</h2><p class="{'pass' if success else 'fail'}">Recorded action: {status} {' · repeated consecutive failed action/object' if repeated else ''}</p><small>Model input before this action. Click to open original PNG.</small><a href="{img}"><img loading="lazy" src="{img}" alt="{ep} decision {idx+1}: input before action"></a><h3>Execution / parser log</h3><pre class="{'error' if success is False else ''}">{esc(step.get('log','No log recorded'))}</pre>{rawdetails('Full model response',step.get('model_response',''))}{rawdetails('Recorded prompt excerpt',step.get('partial_prompt',''))}{rawdetails('Observed state and inventory',step.get('observations',[]))}{rawdetails('Pose / memory / stored history', {k:step.get(k) for k in ['pose','memory','updated_memory','history','reasoning']})}<p><a href="#step-{max(0,idx-1)}">Previous decision</a> · <a href="#step-{min(idx+1,total-1)}">Next decision</a> · <a href="{ep}.html">Episode top</a></p></section>'''

episodes={}; rows=[]; total_decisions=0
for i,task in enumerate(comparison['tasks'],1):
 tid=f'{i:02}'; arms={}
 for arm,source in [('simple',BASE),('detailed',DETAIL)]:
  ep=f'{tid}_{arm}'; dst=f'evidence/{ep}'; source_task=source/'tasks'/tid
  plans=list(source_task.glob('run/**/Plans/*/plan.json')); assert len(plans)==1
  p=plans[0]; plan=json.loads(p.read_text()); steps=plan['steps']; result=task[arm]
  assert len(steps)==result['recorded_decisions']; assert plan['name']==task['task_name']
  runroot=p.parent.parent.parent
  for src,filename in [(p,'plan.json'),(source_task/'result.json','result.json'),(runroot/'test_results.json','test_results.json'),(runroot/'config.json','config.json')]: copy(src,f'{dst}/{filename}')
  prompt=p.parent/'sample_prompt/sample_prompt.txt'
  prompt_panel='<p class="notice">No complete sample prompt was saved for this episode (the runner saves it at decision 5).</p>'
  if prompt.exists():
   copy(prompt,f'{dst}/sample_prompt.txt')
   sample_images=[]
   for sample_img in ['previous_image.png','current_image.png']:
    src=prompt.parent/sample_img
    if src.exists():
     asset=image_asset(src);sample_images.append({'recorded_filename':sample_img,'asset':asset})
   write(f'{dst}/sample_prompt_images.json',json.dumps(sample_images,indent=2))
   prompt_panel='<details><summary>Full saved input prompt — decision 5 (text and images)</summary><p>This is the exact saved rendered prompt at decision 5, not a reconstruction. The actor splits text at the cache boundary into system and user content; images accompany the user message, previous first.</p>'+rawdetails('Complete prompt text',prompt.read_text())+'<div class="pair">'+''.join('<div><p>'+esc(x['recorded_filename'])+'</p><a href="'+x['asset']+'"><img loading="lazy" src="'+x['asset']+'" alt="Saved sample prompt image"></a></div>' for x in sample_images)+'</div></details>'
  images=[]; image_map={}
  for idx,s in enumerate(steps):
   src=p.parent/s['image_filename']; assert src.is_file(); img=image_asset(src);images.append(img);image_map[s['image_filename']]=img;image_count+=1
  write(f'{dst}/image_map.json',json.dumps(image_map,indent=2))
  links=' · '.join(f'<a href="{dst}/{name}">{name}</a>' for name in ['plan.json','result.json','test_results.json','config.json','image_map.json']+(['sample_prompt.txt'] if prompt.exists() else []))
  evaluator=json.loads((runroot/'test_results.json').read_text())['test_results'][0]
  errorrows=''.join(f'<tr><td>{esc(k)}</td><td>{v}</td></tr>' for k,v in sorted(result['recorded_error_counts'].items(),key=lambda x:-x[1]))
  body=f'<nav><a href="task_{tid}.html">Compare both arms</a><a href="{tid}_{"detailed" if arm=="simple" else "simple"}.html">Other feedback arm</a></nav><h2>{esc(task["task_name"])}</h2><p>{esc(plan.get("task_description",""))} · {esc(plan.get("scene",""))}</p><p><strong>{"PASS" if result["passed"] else "FAIL"}</strong> · {len(steps)} decisions · Stop reason: {esc(result["fail_reason"] or "Goal passed")}</p><p class="notice">Screenshots show model inputs before each action, not final-state proof. Outcomes and goals come from the benchmark evaluator. Execution logs are evaluator evidence; a model’s explanation is a claim. Simple feedback did not supply the detailed errors to the model even though they are recorded here. The saved sample prompt is one sample, not the full request for every decision.</p>{prompt_panel}<p><a href="prompts.html">Prompt templates and request assembly guide</a></p>{rawdetails("Final evaluator goals and errors",evaluator)}<details><summary>Recorded error frequencies</summary><table>{errorrows or "<tr><td>No recorded errors</td></tr>"}</table></details><details><summary>Original evidence downloads</summary>{links}</details><div class="sticky"><label>Show <select id="filter"><option value="all">All decisions</option><option value="failed">Failed actions</option><option value="invalid">Invalid responses</option></select></label><div class="steps">'+''.join(f'<a href="#step-{j}">{j+1}</a>' for j in range(len(steps)))+'</div></div>'
  body+=''.join(render_step(s,j,images[j],ep,steps[j-1] if j else None,len(steps)) for j,s in enumerate(steps))
  script='<script>document.getElementById("filter").onchange=function(){document.querySelectorAll("section[data-failed]").forEach(s=>s.classList.toggle("hidden",this.value!=="all"&&s.dataset[this.value]==="false"))};</script>'
  write(f'{ep}.html',page(f'{tid} · {arm.capitalize()} feedback',body,script))
  arms[arm]={'steps':steps,'images':images,'result':result,'ep':ep};episode_count+=1;total_decisions+=len(steps)
 # Independent decision selectors avoid implying temporal/state alignment.
 body=f'<nav><a href="task_{i-1:02}.html">Previous task</a>' if i>1 else '<nav>'
 if i<14:body+=f'<a href="task_{i+1:02}.html">Next task</a>'
 body+=f'</nav><h2>{esc(task["task_name"])}</h2><p class="badge">{esc(task["transition"].replace("_"," "))}</p><p>Compare independently selected decisions. Equal decision numbers do not imply matching scene states. Use the complete timelines for sequential review.</p><div class="pair">'
 data={}
 for arm,a in arms.items():
  r=a['result'];body+=f'<div class="card"><h2>{arm.capitalize()} · {"PASS" if r["passed"] else "FAIL"}</h2><p>{len(a["steps"])} decisions · {r["invalid_responses"]} invalid responses · {r["consecutive_identical_failed_actions"]} repeated failed pairs</p><p>Stop: {esc(r["fail_reason"] or "Goal passed")}</p><a href="{a["ep"]}.html">Open full episode timeline</a><div class="toolbar"><button onclick="move(\'{arm}\',-1)">Previous</button><select id="select-{arm}" onchange="show(\'{arm}\')">'+''.join(f'<option value="{j}">{j+1}: {esc(s.get("action_desc",""))}{" [FAIL]" if s.get("action_success") is False else ""}</option>' for j,s in enumerate(a['steps']))+f'</select><button onclick="move(\'{arm}\',1)">Next</button></div><div id="view-{arm}"></div></div>'
  data[arm]=[{'image':img,'action':s.get('action_desc'),'success':s.get('action_success'),'log':s.get('log',''),'response':s.get('model_response',''),'prompt':s.get('partial_prompt',''),'observations':s.get('observations',[]),'link':f'{a["ep"]}.html#step-{j}'} for j,(s,img) in enumerate(zip(a['steps'],a['images']))]
 body+='</div><p><a href="prompts.html">Prompt guide and frozen templates</a> · Open each full episode timeline for its complete saved decision-5 prompt and input images.</p><section><h2>Your investigation notes</h2><p>Record the first consequential mistake, the feedback, the next action, and evidence supporting your interpretation. Download notes before closing; browser storage for local files varies.</p><textarea id="notes" placeholder="Observed evidence:\nDecision(s):\nSuspected cause:\nAlternative explanation:\nNext test:"></textarea><p><button id="save">Download notes</button> <span id="saved"></span></p></section>'
 js='''<script>const data=DATA;function show(arm){const j=+document.getElementById('select-'+arm).value,s=data[arm][j],el=document.getElementById('view-'+arm);el.replaceChildren();let a=document.createElement('a');a.href=s.image;let img=document.createElement('img');img.src=s.image;img.alt='Model input before decision '+(j+1);a.append(img);el.append(a);let p=document.createElement('p');p.textContent='Recorded action success: '+s.success;el.append(p);for(const [title,text] of [['Execution / parser log',s.log],['Full recorded model response / emitted reasoning',s.response],['Saved input prompt excerpt',s.prompt],['Observed state',JSON.stringify(s.observations,null,2)]]){let d=document.createElement('details'),sum=document.createElement('summary'),pre=document.createElement('pre');sum.textContent=title;pre.textContent=text;d.open=title==='Execution / parser log';d.append(sum,pre);el.append(d)}let link=document.createElement('a');link.href=s.link;link.textContent='Open this decision in full timeline';el.append(link)}function move(arm,n){let s=document.getElementById('select-'+arm);s.value=Math.max(0,Math.min(data[arm].length-1,+s.value+n));show(arm)}show('simple');show('detailed');const notes=document.getElementById('notes'),key='feedback-investigation-TASK';try{notes.value=localStorage.getItem(key)||''}catch(e){}notes.oninput=()=>{try{localStorage.setItem(key,notes.value)}catch(e){}};document.getElementById('save').onclick=()=>{const blob=new Blob(['TASKNAME\n\n'+notes.value],{type:'text/plain'}),a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='task-TASK-notes.txt';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)};</script>'''.replace('TASKNAME',task['task_name']).replace('TASK',tid).replace('DATA',json.dumps(data).replace('<','\\u003c'))
 write(f'task_{tid}.html',page(f'Task {tid} · paired investigation',body,js))
 rows.append(f'<tr data-search="{esc(task["task_name"].lower())}" data-transition="{task["transition"]}"><td>{tid}</td><td><a href="task_{tid}.html">{esc(task["task_name"])}</a></td><td>{esc(task["transition"].replace("_"," "))}</td>'+''.join(f'<td><a href="{tid}_{arm}.html">{"PASS" if task[arm]["passed"] else "FAIL"}</a><br>{task[arm]["recorded_decisions"]} decisions<br>{task[arm]["invalid_responses"]} invalid</td>' for arm in ['simple','detailed'])+'</tr>')
# Preserve frozen prompt templates and exact request/history assembly source.
prompt_links=[]
for arm,source in [('simple',BASE),('detailed',DETAIL)]:
 frozen=source/'frozen_benchmark/AsgardBench'
 files=list((frozen/'Data/prompts').glob('*.prompt'))+[frozen/'Model'/name for name in ['prompt_templates.py','prompt_dsl.py','openai_actor.py','model_tester.py']]
 for src in files:
  rel=f'evidence/prompt_sources/{arm}/{src.relative_to(frozen)}';copy(src,rel)
  prompt_links.append(f'<li><a href="{quote(rel)}">{arm}: {esc(src.relative_to(frozen))}</a></li>')
write('prompts.html',page('Model inputs and recorded outputs','''<section><h2>What is saved</h2><p>Every recorded decision includes its complete model response, including the model’s emitted observation, planning, and reasoning sections. No output text has been summarized or substituted. These sections are model claims, not verified simulator facts.</p><p>The official runner saves a complete rendered prompt and exact accompanying previous/current image files at decision 5. Each episode timeline displays that saved sample. Episodes shorter than five decisions have no full sample. Per-decision prompt excerpts are retained exactly; in these runs they can contain only image references because the extractor searches for a section marker absent from the rendered prompt.</p><p>Complete API request bodies and complete prompt text for every decision were not saved. This workspace does not label reconstructed inputs as original requests. Each episode provides its exact configuration and all recorded memory/history/observations fields.</p></section><section><h2>How inputs were assembled</h2><p>The frozen model_tester.py builds PromptParams with the task, object vocabulary, feedback mode, memory, suggested plan, and history, then renders the templates. history_to_prompt in prompt_templates.py appends Success/Failure for simple feedback and the cleaned error reason for detailed feedback. openai_actor.py splits the rendered text at the cache boundary into system and user content and appends the previous image followed by the current image to the user message.</p><p>The files below are unchanged frozen source evidence. They explain construction; they are not captured per-decision request bodies.</p><ul>'''+''.join(prompt_links)+'</ul></section>'))
for src,name in [(DETAIL/'comparison.json','comparison.json'),(DETAIL/'comparison.md','comparison.md'),(BASE/'summary.json','simple_summary.json'),(DETAIL/'summary.json','detailed_summary.json')]:copy(src,f'evidence/{name}')
body='''<p>All 14 fixed development tasks · 28 episodes · 781 decisions · Qwen3-VL 8B · December 3, 2026</p><p>Extract this ZIP, then open <strong>index.html</strong>. Everything works locally without a server or internet connection.</p><div class="card"><h2>Simple → detailed feedback</h2><table><tr><th>Metric</th><th>Simple</th><th>Detailed</th></tr><tr><td>Tasks passed</td><td>3/14 (21.4%)</td><td>4/14 (28.6%)</td></tr><tr><td>Invalid responses</td><td>73/350 (20.9%)</td><td>47/431 (10.9%)</td></tr><tr><td>Consecutive identical failed action/object pairs</td><td>88</td><td>44</td></tr><tr><td>Decisions</td><td>350</td><td>431</td></tr></table><p>Two fail → pass, one pass → fail, nine fail → fail, two pass → pass. This is one paired diagnostic run, not a full-suite success estimate or evidence of reliability.</p></div><p class="notice">The earlier chat incorrectly reported 98 baseline repeated failed pairs; the saved comparison records 88. Stop reasons explain termination, not root cause. This workspace presents recorded evidence for investigation; it does not assert that feedback caused a change in outcome.</p><section><h2>How to investigate</h2><p>Open a task for a two-column comparison, or open either full timeline. Inspect the first consequential mistake, the actual execution error, the next model choice, and the final evaluator goals. Each timeline retains all decisions including invalid responses. Notes can be downloaded per task.</p></section><div class="toolbar"><input id="search" placeholder="Search task or scene" aria-label="Search tasks"><select id="transition"><option value="">All outcomes</option><option value="fail_to_fail">Fail → fail</option><option value="fail_to_pass">Fail → pass</option><option value="pass_to_fail">Pass → fail</option><option value="pass_to_pass">Pass → pass</option></select></div><table><thead><tr><th>#</th><th>Task / paired workspace</th><th>Outcome change</th><th>Simple timeline</th><th>Detailed timeline</th></tr></thead><tbody>'''+''.join(rows)+'''</tbody></table><p><a href="evidence/comparison.json">Raw paired comparison</a> · <a href="evidence/comparison.md">Comparison table</a> · <a href="README.txt">Evidence guide</a> · <a href="prompts.html">Prompt and output coverage</a></p>'''
script='''<script>function filter(){let q=document.getElementById('search').value.toLowerCase(),t=document.getElementById('transition').value;document.querySelectorAll('tr[data-search]').forEach(r=>r.classList.toggle('hidden',!r.dataset.search.includes(q)||(t&&r.dataset.transition!==t)))}document.getElementById('search').oninput=filter;document.getElementById('transition').onchange=filter;</script>'''
write('index.html',page('Feedback investigation workspace',body,script))
write('README.txt','''Extract the complete ZIP and open index.html in a browser. No server required.
Includes all 14 paired tasks: simple baseline and detailed feedback, 28 episodes / 781 decisions.
Each paired page has independent decision selectors. Timelines include every decision and original model-input screenshots, full recorded responses, logs, observations, and prompt excerpts.
Evidence contains unchanged plan.json, evaluator test_results.json, result.json, config.json, and the saved sample prompt per episode. The sample is not a full request trace for every decision. Raw plans preserve all saved fields.
Screenshots are original PNG bytes, deduplicated by SHA-256 in assets/. Each episode image_map.json maps recorded filenames to workspace-root-relative assets. Temporary working images and repeated sample images are omitted.
Images are BEFORE actions; they do not prove final state. Goal results come from the evaluator. Simple-arm logs may record errors not exposed to the model as detailed feedback.
Full decision-5 sample prompts and their exact previous/current images appear in episode timelines where saved. Frozen prompt templates and request/history assembly source are linked from prompts.html. Complete requests for every decision were not saved; none are invented. All model_response fields include the complete emitted reasoning text.
Notes are saved in browser storage when available. Download notes explicitly to preserve them reliably.
No inference or benchmark rerun was performed. No root cause is asserted without review.
Baseline repeated failed pairs: 88 (not 98 previously stated in chat).
''')
# Verify every generated local link and every image digest before packaging.
class Links(HTMLParser):
 def handle_starttag(self,tag,attrs):
  for key,val in attrs:
   if key in ['href','src'] and val and not val.startswith(('#','http:','https:','blob:','data:')):
    dest=OUT/unquote(val.split('#')[0]);assert dest.exists(),(self.file,val)
for f in OUT.glob('*.html'):
 parser=Links();parser.file=f.name;parser.feed(f.read_text())
assert episode_count==28 and total_decisions==781 and image_count==781
for m in manifest: assert hashlib.sha256((OUT/m['path']).read_bytes()).hexdigest()==m['sha256']
validation={'tasks':14,'episodes':episode_count,'decisions':total_decisions,'screenshot_references':image_count,'unique_original_pngs':len(manifest),'local_links':'all verified','copied_evidence_sha256':'all verified','browser_rendering':'Unavailable: installed Firefox snap rejects workspace home path before launch'}
write('asset_manifest.json',json.dumps(manifest,indent=2));write('validation.json',json.dumps(validation,indent=2))
archive=OUT.with_suffix('.zip')
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=4) as z:
 for f in sorted(OUT.rglob('*')):
  if f.is_file():z.write(f,str(Path(OUT.name)/f.relative_to(OUT)))
with zipfile.ZipFile(archive) as z: assert z.testzip() is None
print(json.dumps({**validation,'archive':str(archive),'archive_bytes':archive.stat().st_size},indent=2))
