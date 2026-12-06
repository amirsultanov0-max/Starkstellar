"""Local Starkstellar annotation studio. Run from ml/v3/research_studio.py."""
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs
from datetime import datetime, timezone
import hashlib, json, io, sqlite3, random
import numpy as np
import geopandas as gpd
import rasterio
from rasterio.windows import from_bounds, Window
from rasterio.enums import Resampling
from PIL import Image
from scipy.ndimage import binary_erosion

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'research_evidence/experiments/v3'
OUT = BASE / 'research_studio_v1'
OUT.mkdir(parents=True, exist_ok=True)
GPKG = BASE / 'spectral_intelligence/enriched_candidates.gpkg'
IDS = BASE / 'candidate_generation/candidate_ids.tif'
CLASSES = ['construction','agriculture','infrastructure','other_change','no_relevant_change','uncertain','mixed']
def locate(name):
    files = list(ROOT.rglob(name))
    if len(files) != 1: raise RuntimeError(f'Expected one {name}: {files}')
    return files[0]
A = locate('s2_20230817_10m_6band.tif')
B = locate('s2_20250816_10m_6band.tif')
with rasterio.open(IDS) as r:
    W,H,T,CRS = r.width,r.height,r.transform,r.crs
for path in (A,B):
    with rasterio.open(path) as r:
        assert (r.width,r.height,r.transform,r.crs)==(W,H,T,CRS)
g = gpd.read_file(GPKG,layer='candidates').sort_values('site_id')
assert g.crs == CRS and g.site_id.is_unique
rows = {}
# West 60% development, next 20% validation, eastern 20% test.
# Require the complete candidate bounding box plus 128 pixels of buffer
# to remain inside its assigned zone. Boundary candidates are excluded.
for r in g.itertuples():
    win = from_bounds(*r.geometry.bounds,transform=T)
    left,right = win.col_off-128,win.col_off+win.width+128
    split = 'excluded'
    for name,lo,hi in [('train',0,.6*W),('validation',.6*W,.8*W),('test',.8*W,W)]:
        if left>=lo and right<=hi: split=name; break
    rows[r.site_id] = dict(id=r.site_id,component=int(r.component_id),source=r.source,area=float(r.area_m2),bounds=list(r.geometry.bounds),split=split)
manifest = OUT/'manifest.json'
fp = hashlib.sha256(GPKG.read_bytes()).hexdigest()
if manifest.exists():
    m=json.loads(manifest.read_text()); assert m['source_sha256']==fp, 'Candidate database changed; create a new studio directory rather than mixing labels.'
else:
    rng=random.Random(42); selected=[]
    # 120 initial training candidates, stratified by source and size.
    for source in ['mathematical_only','neural_only','mixed']:
        for lo,hi in [(0,1000),(1000,10000),(10000,float('inf'))]:
            pool=[k for k,v in rows.items() if v['split']=='train' and v['source']==source and lo<=v['area']<hi]
            selected.extend(rng.sample(pool,min(len(pool),14)))
    rng.shuffle(selected)
    m=dict(source_sha256=fp,seed=42,split_rule='west60/central20/east20; 128px horizontal guard',queue=selected,assignments={k:v['split'] for k,v in rows.items()})
    manifest.write_text(json.dumps(m,indent=2))
queue=m['queue']; assert queue and all(rows[k]['split']=='train' for k in queue)
db=sqlite3.connect(OUT/'annotations.sqlite3')
db.execute('CREATE TABLE IF NOT EXISTS annotations (site_id TEXT PRIMARY KEY, label TEXT NOT NULL, note TEXT NOT NULL, updated_utc TEXT NOT NULL)'); db.commit()
cloud = None
cloud_labels = 'starkstellar_research_labels'


def saved_labels():
    if cloud:
        for row in cloud.rows(cloud_labels, order='site_id', dataset=f'eq.{fp}'):
            if row['site_id'] in queue:
                yield row['site_id'], row['label'], row['note'], row['updated_utc']
    else:
        yield from db.execute('SELECT * FROM annotations ORDER BY site_id')


def export():
    import csv
    tmp=OUT/'training_annotations.tmp'
    with tmp.open('w',newline='') as f:
        w=csv.writer(f); w.writerow(['site_id','split','label','note','updated_utc'])
        for k,l,n,t in saved_labels():
            w.writerow([k,'train',l,n,t])
    tmp.replace(OUT/'training_annotations.csv')


def configure_cloud(store):
    global cloud
    cloud = store
    export()


def crop(k):
    r=rows[k]; win=from_bounds(*r['bounds'],transform=T)
    # Entire candidate plus context; preserve aspect, limit display to 900px.
    x=max(0,int(np.floor(win.col_off))-24); y=max(0,int(np.floor(win.row_off))-24)
    x2=min(W,int(np.ceil(win.col_off+win.width))+24); y2=min(H,int(np.ceil(win.row_off+win.height))+24)
    # Do not cross the development zone boundary.
    x2=min(x2,int(.6*W)); win=Window(x,y,x2-x,y2-y)
    scale=min(1,900/max(win.width,win.height)); h=max(1,round(win.height*scale)); w=max(1,round(win.width*scale))
    images=[]; masks=[]
    for path in (A,B):
        with rasterio.open(path) as src:
            a=src.read([3,2,1],window=win,out_shape=(3,h,w),resampling=Resampling.nearest,masked=True)
            images.append(a.data.transpose(1,2,0).astype(np.float32)); masks.append(~np.ma.getmaskarray(a).any(axis=0))
    with rasterio.open(IDS) as src:
        ids=src.read(1,window=win,out_shape=(h,w),resampling=Resampling.nearest)
    valid=masks[0]&masks[1]&(ids>=0); mask=ids==r['component']; edge=mask&~binary_erosion(mask)
    values=np.concatenate([a[valid] for a in images]); assert len(values)
    low,high=np.percentile(values,[2,98],axis=0)
    result=[]
    for a in images:
        rgb=(255*np.clip((a-low)/np.maximum(high-low,1),0,1)).astype(np.uint8); rgb[~valid]=0
        plain=Image.fromarray(rgb); rgb[edge]=[255,210,40]; outlined=Image.fromarray(rgb)
        result.extend([plain,outlined])
    return result
HTML='''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Starkstellar Research Studio</title><style>
*{box-sizing:border-box}body{margin:0;background:#f5f7f4;color:#20382e;font:15px -apple-system,BlinkMacSystemFont,sans-serif}header{display:flex;justify-content:space-between;padding:20px 5%;background:white;border-bottom:1px solid #dae3da}main{max-width:1450px;margin:auto;padding:25px 4%}h1{font-size:30px;margin:8px 0}small,p{color:#64776b} .pair{display:grid;grid-template-columns:1fr 1fr;gap:16px}.panel{background:white;border:1px solid #dae3da;border-radius:12px;padding:14px}.panel img{width:100%;height: min(48vh,520px);object-fit:contain;background:#17241d;image-rendering:pixelated;border-radius:6px}button{font:inherit;cursor:pointer;border:1px solid #b9cbbb;background:white;color:#20382e;padding:12px;border-radius:8px}button:hover,button.active{background:#245541;color:white}button:disabled{opacity:.4;cursor:default}.choices{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}textarea{width:100%;padding:10px;border:1px solid #b9cbbb;border-radius:8px;font:inherit}.bar{display:flex;gap:10px;align-items:center;justify-content:space-between;margin:12px 0}progress{width:100%;accent-color:#245541}#status{min-height:24px;color:#245541}@media(max-width:700px){.pair{grid-template-columns:1fr}.choices{grid-template-columns:1fr 1fr}}
</style></head><body><header><strong>STARKSTELLAR / RESEARCH STUDIO</strong><span>Training annotations</span></header><main><small>V3 · HUMAN REFERENCE DATA</small><h1>Review physical changes</h1><p>Classify only visible evidence inside the outlined region. Use uncertain if ambiguous, mixed if multiple changes cannot be separated. Do not infer legality. Detector scores and provenance are hidden to reduce bias.</p><progress id="progress"></progress><div class="bar"><strong id="site"></strong><span id="count"></span><label><input id="outline" type="checkbox" checked> Boundary outline</label></div><div class="pair"><div class="panel"><strong>17 August 2023</strong><img id="before"></div><div class="panel"><strong>16 August 2025</strong><img id="after"></div></div><p>Same display stretch for both dates. Yellow marks candidate boundary, not verified construction. Native imagery is 10 m; zoom cannot add detail.</p><div class="panel"><strong>Observed change</strong><p>Choose one class (keys 1–7). Infrastructure includes roads; construction means visible building/site development.</p><div class="choices" id="choices"></div><p>Optional evidence note</p><textarea id="note" rows="2" placeholder="What changed? What makes you uncertain?"></textarea><div class="bar"><button id="prev">Previous</button><button id="next">Skip / Next</button><button id="save">Save label &amp; next</button></div><div id="status" role="status"></div></div></main><script>
const classes=['construction','agriculture','infrastructure','other_change','no_relevant_change','uncertain','mixed'];let i=0,data=null,choice=null,busy=false;const $=id=>document.getElementById(id);const status=t=>$('status').textContent=t;
classes.forEach((c,j)=>{const b=document.createElement('button');b.textContent=(j+1)+' · '+c.replaceAll('_',' ');b.onclick=()=>select(c);$('choices').append(b)});function select(c){choice=c;[...$('choices').children].forEach((b,j)=>b.classList.toggle('active',classes[j]===c))}
function imgs(){if(!data)return;const q='?id='+encodeURIComponent(data.id)+'&outline='+($('outline').checked?1:0);$('before').src='image'+q+'&date=0';$('after').src='image'+q+'&date=1'}
async function load(n){if(busy)return;busy=true;try{const r=await fetch('item?i='+n);if(!r.ok)throw Error(await r.text());data=await r.json();i=data.index;$('site').textContent=data.id+' · '+Math.round(data.area).toLocaleString()+' m²';$('count').textContent=(i+1)+' / '+data.total+' · '+data.completed+' saved';$('progress').max=data.total;$('progress').value=data.completed;$('note').value=data.note||'';select(data.label||null);imgs();$('prev').disabled=i===0;$('next').disabled=i===data.total-1;status('')}catch(e){status(e.message)}finally{busy=false}}
async function save(){if(busy||!choice)return status('Select a label first.');busy=true;try{const r=await fetch('label',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:data.id,label:choice,note:$('note').value})});if(!r.ok)throw Error(await r.text());busy=false;await load(Math.min(i+1,data.total-1));status('Label saved.')}catch(e){status(e.message)}finally{busy=false}}
$('outline').onchange=imgs;$('prev').onclick=()=>load(i-1);$('next').onclick=()=>load(i+1);$('save').onclick=save;document.addEventListener('keydown',e=>{if(e.target.matches('textarea,input')||busy)return;if(/^[1-7]$/.test(e.key))select(classes[+e.key-1]);if(e.key==='Enter'){e.preventDefault();save()}});load(-1);
</script></body></html>'''
class Handler(BaseHTTPRequestHandler):
    def send(self,body,kind='application/json',code=200):
        if not isinstance(body,bytes): body=body.encode()
        self.send_response(code); self.send_header('Content-Type',kind); self.send_header('Content-Length',str(len(body))); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        try:
            u=urlparse(self.path); q=parse_qs(u.query)
            if u.path=='/': return self.send(HTML,'text/html; charset=utf-8')
            if u.path=='/item':
                saved={r[0]:r[1:] for r in saved_labels()}; i=int(q['i'][0]); i=next((j for j,k in enumerate(queue) if k not in saved),len(queue)-1) if i==-1 else max(0,min(i,len(queue)-1)); k=queue[i]; v=rows[k]; old=saved.get(k,('','',''))
                return self.send(json.dumps(dict(id=k,area=v['area'],index=i,total=len(queue),completed=len(saved),label=old[0],note=old[1])))
            if u.path=='/image':
                k=q['id'][0]; assert k in queue; date=int(q['date'][0]); outline=int(q['outline'][0]); assert date in (0,1) and outline in (0,1)
                im=crop(k)[date*2+outline]; buf=io.BytesIO(); im.save(buf,format='PNG'); return self.send(buf.getvalue(),'image/png')
            self.send('Not found','text/plain',404)
        except Exception as e: self.send(str(e),'text/plain',400)
    def do_POST(self):
        try:
            assert self.path=='/label'; assert self.headers.get('Origin') in (f'http://127.0.0.1:{self.server.server_address[1]}',f'http://localhost:{self.server.server_address[1]}'); assert self.headers.get_content_type()=='application/json'
            n=int(self.headers['Content-Length']); assert 0<n<=20000; v=json.loads(self.rfile.read(n)); assert v['id'] in queue and v['label'] in CLASSES; note=str(v.get('note',''))[:2000]
            updated = datetime.now(timezone.utc).isoformat()
            if cloud:
                cloud.save(cloud_labels, {
                    'dataset': fp, 'site_id': v['id'], 'label': v['label'],
                    'note': note, 'updated_utc': updated,
                })
            else:
                db.execute('INSERT OR REPLACE INTO annotations VALUES (?,?,?,?)',
                           (v['id'], v['label'], note, updated))
                db.commit()
            export()
            self.send('{"saved":true}')
        except Exception as e: self.send(str(e),'text/plain',400)
if __name__=='__main__':
    export()
    print('STARKSTELLAR RESEARCH STUDIO | http://127.0.0.1:8877')
    print('Training queue:',len(queue),'| Validation/test candidates reserved, not displayed')
    from collections import Counter
    print('Spatial assignments:',dict(Counter(m['assignments'].values())))
    print('Saved annotations:',OUT/'training_annotations.csv',flush=True)
    try: HTTPServer(('127.0.0.1',8877),Handler).serve_forever()
    except KeyboardInterrupt: print('\nStudio stopped. Labels saved.')
    finally: db.close()
