from pathlib import Path
from datetime import datetime
import json, shutil, subprocess

root=Path.cwd()
app=root/'app'
j=app/'app.js'; css=app/'style.css'
data=app/'intelligence-data/v35'
assert j.is_file() and css.is_file(), 'Run from project root'
q=json.loads((data/'review_queue.json').read_text())
g=json.loads((data/'display_sites_pixels.json').read_text())
s=json.loads((data/'summary.json').read_text())
assert s['version']=='V3.5' and len(q)==len(g['sites'])==s['total_candidates']
assert {x['site_id'] for x in q}=={x['site_id'] for x in g['sites']}
js=j.read_text(); style=css.read_text()
assert 'STARKSTELLAR_V40' not in js, 'Already installed'
def patch(a,b):
    global js
    if js.count(a)!=1: raise RuntimeError('Anchor mismatch: '+a[:100])
    js=js.replace(a,b,1)
patch("state.period1='2023-08-17';",'''/* STARKSTELLAR_V40 */
const intelligenceMode = !new URLSearchParams(location.search).get('run') && new URLSearchParams(location.search).get('engine') !== 'v0';
const categories = {
 construction_candidate:['Construction','#d06458'],
 agricultural_change:['Agriculture','#489465'],
 unresolved_change:['Unresolved','#b69a43'],
 conflicting_evidence:['Conflicting','#9878b6']
};
const layers=new Set(['construction_candidate','conflicting_evidence']);
const layerVisible=s=>!intelligenceMode||layers.has(s.experimental_class);
const className=s=>categories[s.experimental_class]?.[0]||'Requires review';
state.period1='2023-08-17';''')
patch("const base = run\n      ? '../runs/' + run + '/outputs/'\n      : '../outputs/';", "const base = intelligenceMode ? './intelligence-data/v35/' : run ? '../runs/' + run + '/outputs/' : '../outputs/';")
patch('const hasDiagnostics = !run &&','const hasDiagnostics = !intelligenceMode && !run &&')
patch(": 'New Tashkent pilot';", ": intelligenceMode ? 'New Tashkent · V3.5 experimental' : 'New Tashkent pilot · V0';")
patch('function drawOutlines() {','''function drawOutlines() {
  if(intelligenceMode){
    ctx.lineJoin='round';
    for(const s of state.outlines){
      if(!layerVisible(s)) continue;
      const color=categories[s.experimental_class][1];
      ctx.fillStyle=color+'38';ctx.strokeStyle=s.site_id===state.selected?'#ffffff':color;
      ctx.lineWidth=(s.site_id===state.selected?3:1.4)/state.scale;
      ctx.fill(s.path,'evenodd');ctx.stroke(s.path);
    }
    return;
  }''')
patch('function hit(site,x,y){','function hit(site,x,y){if(!layerVisible(site))return false;')
patch('function filtered(){','''function filtered(){
  if(intelligenceMode)return state.sites.filter(s=>(state.filter==='all'||s.experimental_class===state.filter)&&(!state.query||s.site_id.toLowerCase().includes(state.query)));
''')
patch("${s.farm_context?'Crop risk':'Review change'}", "${intelligenceMode?escapeHtml(className(s)):s.farm_context?'Crop risk':'Review change'}")
patch('state.selected=id;detail(site);', '''if(intelligenceMode){layers.add(site.experimental_class);const el=document.querySelector(`[data-v40-layer="${site.experimental_class}"]`);if(el)el.checked=true;}
  state.selected=id;detail(site);''')
patch('<span class="status">Requires review</span>', '''<span class="status">${intelligenceMode?escapeHtml(className(site)):'Requires review'}</span>
    ${intelligenceMode?`<div class="v40-evidence"><strong>Experimental model scores</strong><p>Construction: ${Number(site.construction_score).toFixed(3)} · Agriculture: ${Number(site.agriculture_score).toFixed(3)}</p><small>Uncalibrated scores; not verified probabilities or legal findings.</small></div>`:''}''')
patch("$('annotationForm').onsubmit=saveAnnotation;\n  loadAnnotation(site.site_id);",'''if(intelligenceMode){document.querySelector('.review-notes').innerHTML='<summary>Inspection records</summary><p>Operational recording is not yet enabled for V3.5. Research Studio remains separate.</p>';}
  else{$('annotationForm').onsubmit=saveAnnotation;loadAnnotation(site.site_id);}''')
patch("${site.farm_context?'Possible cultivation pattern. Compare the original imagery before treating this as construction.':'Satellite evidence shows physical change only. Check original imagery and field records before any decision.'}","${intelligenceMode?'Experimental classification only. Compare imagery and verify independently.':site.farm_context?'Possible cultivation pattern. Compare the original imagery before treating this as construction.':'Satellite evidence shows physical change only. Check original imagery and field records before any decision.'}")
patch('async function main(){','''async function configureV40(base){
  const bar=document.createElement('div');bar.className='v40-bar';
  bar.innerHTML=intelligenceMode?'<strong>V3.5 · Experimental intelligence</strong><a href="?engine=v0#overview">View V0 baseline</a>':'<strong>V0 · Mathematical analysis</strong><a href="./index.html#overview">View V3.5 intelligence</a>';
  $('page-overview').prepend(bar);
  const provenance=$('page-results').querySelector('.results-grid .content-card h3');
  if(provenance?.nextElementSibling)provenance.nextElementSibling.textContent=intelligenceMode?'V3.5: mathematical and neural candidate generation, Gradient Boosting construction classifier and Logistic Regression agriculture classifier. Independent validation pending.':'V0 mathematical detector. V2 neural training and V3.5 classification are separate research experiments.';
  if(!intelligenceMode)return;
  const response=await fetch(base+'summary.json',{cache:'no-store'});if(!response.ok)throw Error('V3.5 summary unavailable');
  const summary=await response.json();if(summary.total_candidates!==state.sites.length)throw Error('V3.5 data mismatch');
  const metrics=document.createElement('div');metrics.className='v40-metrics';
  metrics.innerHTML=Object.entries(categories).map(([k,[label,color]])=>{const r=summary.classifications.find(x=>x.class===k);return `<button class="v40-card" data-v40-class="${k}" style="--category:${color}"><span>${label}</span><strong>${fmt(r.candidates)}</strong><small>${r.area_ha.toLocaleString('en-US',{maximumFractionDigits:2})} ha</small></button>`;}).join('');bar.after(metrics);
  $('filter').innerHTML='<option value="all">All classifications</option>'+Object.entries(categories).map(([k,[name]])=>`<option value="${k}">${name}</option>`).join('');
  const panel=document.createElement('div');panel.className='v40-layers';panel.innerHTML='<strong>Classification layers</strong>'+Object.entries(categories).map(([k,[name,color]])=>`<label><input type="checkbox" data-v40-layer="${k}" ${layers.has(k)?'checked':''}><i style="background:${color}"></i>${name}</label>`).join('');
  $('allPolygons').closest('label').style.display='none';document.querySelector('.compare-box').append(panel);
  panel.onchange=e=>{const k=e.target.dataset.v40Layer;if(!k)return;e.target.checked?layers.add(k):layers.delete(k);render();};
  metrics.onclick=e=>{const b=e.target.closest('[data-v40-class]');if(!b)return;state.filter=b.dataset.v40Class;state.query='';state.visible=100;$('filter').value=state.filter;$('search').value='';navigate('review');list();requestAnimationFrame(()=>{const first=filtered()[0];if(first)select(first.site_id);});};
  $('overviewDiagnostic').textContent='Pending';$('resultDiagnostic').textContent='Pending';
  $('overviewDiagnosticNote').textContent='Independent validation';$('resultDiagnosticNote').textContent='Independent validation';
  $('validationNote').textContent='Exploratory grouped cross-validation: construction F1 86.67%, agriculture F1 85.71%. Not independent accuracy.';
  $('validationStats').textContent='Independent evaluation pending.';
  $('validationDownload').hidden=true;$('annotationDownload').hidden=true;
  $('polygonsDownload').href='../research_evidence/experiments/v3/classification/v35_20261206_000835_645592/inference/classified_candidates.gpkg';
  $('summaryDownload').href=base+'classification_summary.csv';
  const area=state.sites.reduce((total,s)=>total+Number(s.area_m2),0)/10000;
  for(const id of ['overviewArea','resultArea'])$(id).textContent=area.toLocaleString('en-US',{maximumFractionDigits:2})+' ha';
}
async function main(){''')
patch('    list();\n\n    state.before.src','    await configureV40(base);\n    list();\n\n    state.before.src')
style+='''\n/* V4.0 */
.v40-bar{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;padding:14px;background:#f6faf7;border:1px solid #dce6de;border-radius:12px;margin-bottom:16px}.v40-bar a{color:#245541;font-size:13px}.v40-metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-bottom:18px}.v40-card{display:flex;flex-direction:column;align-items:flex-start;gap:8px;background:white;border:1px solid #dce6de;border-radius:14px;padding:16px;cursor:pointer;text-align:left;transition:transform .2s,border-color .2s}.v40-card:hover{transform:translateY(-2px);border-color:var(--category)}.v40-card strong{font-size:28px;color:var(--category)}.v40-card small{color:#66776d}.v40-layers{display:grid;gap:7px;margin-top:12px;padding-top:10px;border-top:1px solid #dde6df;font-size:12px}.v40-layers label{display:flex;align-items:center;gap:7px}.v40-layers i{width:9px;height:9px;border-radius:2px}.v40-layers input{accent-color:#245541}.v40-evidence{padding:12px;background:#f6faf7;border-radius:10px;margin:10px 0;font-size:12px}@media(max-width:900px){.v40-metrics{grid-template-columns:repeat(2,minmax(0,1fr))}}@media(prefers-reduced-motion:reduce){.v40-card{transition:none}}
'''
# Syntax-check a temporary file before touching the application.
import tempfile
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)/'app.js';p.write_text(js)
    if shutil.which('node'):subprocess.run(['node','--check',str(p)],check=True)
backup=Path.home()/'uzspace-archive'/('dashboard_v40_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
backup.mkdir(parents=True)
for p in [j,css]:shutil.copy2(p,backup/p.name)
try:
    j.write_text(js);css.write_text(style)
except Exception:
    for p in [j,css]:shutil.copy2(backup/p.name,p)
    raise
print('V4.0 INSTALLED | Browser verification required')
print('Backup:',backup)
