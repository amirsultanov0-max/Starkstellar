const $ = id => document.getElementById(id);
const canvas = $('mapCanvas'), ctx = canvas.getContext('2d');
const state = {sites:[], outlines:[], byId:new Map(), selected:null, visible:100, filter:'all', query:'', allPolygons:false,
  before:new Image(), after:new Image(), width:2359,height:2234, scale:1, offsetX:0,offsetY:0, fitDone:false, compare:.5,
  dragging:false, dragX:0,dragY:0, moved:false};
state.period1='2023-08-17';state.period2='2025-08-16';
const fmt = n => Math.round(n).toLocaleString('en-US');
const escapeHtml = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

function resize() {
  const bounds = canvas.getBoundingClientRect(), dpi = window.devicePixelRatio || 1;
  if(!bounds.width || !bounds.height)return;
  canvas.width = Math.round(bounds.width*dpi); canvas.height = Math.round(bounds.height*dpi);
  ctx.setTransform(dpi,0,0,dpi,0,0);
  if (!state.fitDone) fit(); else render();
}
function fit() {
  const w=canvas.clientWidth,h=canvas.clientHeight;
  if(!w || !h){
    state.fitDone=false;
    return;
  }
  state.scale=Math.min(w/state.width,h/state.height)*.93;
  state.offsetX=(w-state.width*state.scale)/2; state.offsetY=(h-state.height*state.scale)/2;
  state.fitDone=true; render();
}
function geometryPath(geometry) {
  const path=new Path2D();
  const polygons=geometry.type==='Polygon'?[geometry.coordinates]:geometry.coordinates;
  for (const rings of polygons) for (const ring of rings) {
    if (!ring.length) continue;
    path.moveTo(ring[0][0],ring[0][1]);
    for (let i=1;i<ring.length;i++) path.lineTo(ring[i][0],ring[i][1]);
    path.closePath();
  }
  return path;
}
function drawOutlines() {
  const limit=state.allPolygons?state.outlines.length:Math.min(100,state.outlines.length);
  ctx.lineJoin='round';
  for(let i=0;i<limit;i++) {
    const site=state.outlines[i]; if(site.site_id===state.selected) continue;
    ctx.fillStyle=site.farm_context?'rgba(105,128,105,.075)':'rgba(229,153,52,.12)';
    ctx.strokeStyle=site.farm_context?'rgba(97,118,99,.45)':'rgba(210,131,37,.8)';
    ctx.lineWidth=(site.farm_context?1:1.5)/state.scale;
    ctx.fill(site.path,'evenodd'); ctx.stroke(site.path);
  }
  const selected=state.byId.get(state.selected);
  if(selected){ctx.fillStyle='rgba(55,143,99,.24)';ctx.strokeStyle='#1a7548';ctx.lineWidth=3/state.scale;
    ctx.fill(selected.path,'evenodd');ctx.stroke(selected.path);}
}
function render(){
  const dpi=window.devicePixelRatio||1,w=canvas.clientWidth,h=canvas.clientHeight;
  ctx.setTransform(dpi,0,0,dpi,0,0);ctx.clearRect(0,0,w,h);
  ctx.fillStyle='#e8eee9';ctx.fillRect(0,0,w,h);
  ctx.setTransform(dpi*state.scale,0,0,dpi*state.scale,dpi*state.offsetX,dpi*state.offsetY);
  if(state.after.complete&&state.after.naturalWidth) ctx.drawImage(state.after,0,0);
  ctx.save();
  const split=w*state.compare;
  ctx.setTransform(dpi,0,0,dpi,0,0);
  ctx.beginPath();ctx.rect(0,0,split,h);ctx.clip();
  ctx.setTransform(dpi*state.scale,0,0,dpi*state.scale,dpi*state.offsetX,dpi*state.offsetY);
  if(state.before.complete&&state.before.naturalWidth) ctx.drawImage(state.before,0,0);
  ctx.restore();
  drawOutlines();
  ctx.setTransform(dpi,0,0,dpi,0,0);
  ctx.fillStyle='#fff';ctx.fillRect(split-1,0,2,h);
  ctx.fillStyle='#2f6948';ctx.beginPath();ctx.arc(split,h/2,16,0,Math.PI*2);ctx.fill();
  ctx.fillStyle='#fff';ctx.font='bold 15px sans-serif';ctx.fillText('↔',split-9,h/2+5);
}
function filtered(){return state.sites.filter(s=>(state.filter==='all'||(state.filter==='farm')===s.farm_context)&&
  (!state.query||s.site_id.toLowerCase().includes(state.query)));}
function list(){
  const matches=filtered(), shown=matches.slice(0,state.visible);
  $('queueCaption').textContent=`Showing ${fmt(shown.length)} of ${fmt(matches.length)}`;
  $('siteList').innerHTML=shown.map(s=>`<button class="site-row ${s.site_id===state.selected?'active':''}" data-site="${s.site_id}">
    <div class="row-top"><strong>${escapeHtml(s.site_id)}</strong><span>#${s.priority_rank}</span></div>
    <div class="row-bottom"><span>${fmt(s.area_m2)} m²</span><span class="${s.farm_context?'risk':''}">${s.farm_context?'Crop risk':'Review change'}</span></div></button>`).join('');
  $('loadMore').hidden=shown.length>=matches.length;
}
function zoomTo(site){
  const w=canvas.clientWidth,h=canvas.clientHeight;
  if(!w || !h) return;
  state.scale=Math.max(Math.min(w/480,h/480),Math.min(w/state.width,h/state.height)*.93);
  state.offsetX=w/2-site.x*state.scale;state.offsetY=h/2-site.y*state.scale;
  render();
}
function crop(img,element,x,y){
  const c=$(element),dc=c.getContext('2d');c.width=250;c.height=200;
  if(img.complete&&img.naturalWidth){const size=220, sx=Math.max(0,Math.min(img.naturalWidth-size,x-size/2)),
    sy=Math.max(0,Math.min(img.naturalHeight-size,y-size/2));dc.drawImage(img,sx,sy,size,size,0,0,c.width,c.height);}
}
function detail(site){
  const outline=state.byId.get(site.site_id);
  $('detailContent').innerHTML=`<span class="eyebrow">SITE EVIDENCE · PRIORITY #${site.priority_rank}</span>
    <h2>${escapeHtml(site.site_id)}</h2><span class="status">Requires review</span>
    <div class="evidence-images"><div><canvas id="cropBefore"></canvas><small>${escapeHtml(site.period_1)} · Before</small></div>
    <div><canvas id="cropAfter"></canvas><small>${escapeHtml(site.period_2)} · After</small></div></div>
    <div class="facts"><div class="fact"><small>Approximate area</small><strong>${fmt(site.area_m2)} m²</strong></div>
      <div class="fact"><small>Location</small><strong>${Number(site.lat).toFixed(4)}°, ${Number(site.lon).toFixed(4)}°</strong></div></div>
    
    <div class="detail-section">
      <h3>External visual reference</h3>
      ${Number.isFinite(Number(site.lat)) &&
        Number.isFinite(Number(site.lon)) &&
        site.lat != null && site.lon != null
        ? `<a class="primary-button"
             href="https://www.google.com/maps/search/?api=1&amp;query=${encodeURIComponent(site.lat+','+site.lon)}"
             target="_blank" rel="noopener noreferrer">
             Open in Google Maps ↗
           </a>`
        : '<p>Coordinates unavailable.</p>'}
      <p>Supplementary visual context, not proof of construction date or legal status.</p>
    </div>
    <div class="detail-section"><h3>Why this site is ranked</h3><p>${escapeHtml(site.priority_reason)}</p></div>
    <div class="detail-section"><h3>Observed evidence</h3><p>${escapeHtml(site.evidence_note)}</p></div>
    <div class="detail-section caution">${site.farm_context?'Possible cultivation pattern. Compare the original imagery before treating this as construction.':'Satellite evidence shows physical change only. Check original imagery and field records before any decision.'}</div>
    <details class="review-notes"><summary>Record a team visual observation</summary><form id="annotationForm"><label>Visual label<select name="label" required><option value="">Choose a label</option><option value="possible_construction">Possible construction</option><option value="agricultural_change">Agricultural change</option><option value="uncertain">Uncertain</option></select></label><label>Image-based note<textarea name="note" maxlength="2000" placeholder="Describe what you can see in the two images"></textarea></label><button class="primary-button" type="submit">Save observation</button><p id="annotationStatus" role="status"></p></form><small>This is a visual observation, not field verification or a training result.</small></details>`;
  if(outline){crop(state.before,'cropBefore',outline.x,outline.y);crop(state.after,'cropAfter',outline.x,outline.y);}
  document.querySelector('.detail-panel').classList.add('open');
  $('annotationForm').onsubmit=saveAnnotation;
  loadAnnotation(site.site_id);
}
function select(id, move=true){
  const site=state.sites.find(s=>s.site_id===id);if(!site)return;
  state.selected=id;detail(site);if(move){const outline=state.byId.get(id);if(outline)zoomTo(outline);}
  $('queuePanel').classList.remove('mobile-open');
  list();render();
}
function pointInRing(x,y,ring){let inside=false;for(let i=0,j=ring.length-1;i<ring.length;j=i++){
  const xi=ring[i][0],yi=ring[i][1],xj=ring[j][0],yj=ring[j][1];
  if(((yi>y)!==(yj>y))&&x<(xj-xi)*(y-yi)/(yj-yi)+xi)inside=!inside;
}return inside;}
function hit(site,x,y){const polys=site.geometry.type==='Polygon'?[site.geometry.coordinates]:site.geometry.coordinates;
  return polys.some(rings=>rings.length&&pointInRing(x,y,rings[0])&&!rings.slice(1).some(r=>pointInRing(x,y,r)));}
function zoom(factor,px=canvas.clientWidth/2,py=canvas.clientHeight/2){
  const x=(px-state.offsetX)/state.scale,y=(py-state.offsetY)/state.scale;
  state.scale=Math.max(.08,Math.min(8,state.scale*factor));state.offsetX=px-x*state.scale;state.offsetY=py-y*state.scale;render();
}
const runId=new URLSearchParams(location.search).get('run')||'pilot';
const dateText=d=>{const [y,m,day]=d.split('-').map(Number);return new Intl.DateTimeFormat('en-GB',{day:'numeric',month:'short',year:'numeric'}).format(new Date(y,m-1,day));};
function navigate(page){
  if(!['overview','review','comparisons','results'].includes(page))page='overview';
  document.querySelectorAll('.page').forEach(el=>el.classList.toggle('active',el.id==='page-'+page));
  document.querySelectorAll('[data-page]').forEach(el=>el.classList.toggle('active',el.dataset.page===page));
  if(location.hash!=='#'+page)history.replaceState(null,'',location.pathname+location.search+'#'+page);
  if(page==='review'){
    requestAnimationFrame(()=>{
      requestAnimationFrame(()=>{
        state.fitDone=false;
        resize();
        const selected=state.byId.get(state.selected);
        if(selected) zoomTo(selected);
      });
    });
  }
}
async function loadAnnotation(site){
  try{
    const response=await fetch('/api/annotations?run='+encodeURIComponent(runId)+'&site='+encodeURIComponent(site));
    if(!response.ok)return;
    const item=await response.json();
    if(state.selected!==site || !item.label)return;
    $('annotationForm').elements.label.value=item.label;
    $('annotationForm').elements.note.value=item.note||'';
    $('annotationStatus').textContent='Saved '+new Date(item.saved_at).toLocaleString()+'.';
    $('annotationForm').parentElement.open=true;
  }catch(error){console.warn(error);}
}
async function saveAnnotation(event){
  event.preventDefault();
  const form=event.currentTarget,button=form.querySelector('button');
  button.disabled=true;$('annotationStatus').textContent='Saving…';
  try{
    const res=await fetch('/api/annotations',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
      run:runId,site_id:state.selected,label:form.elements.label.value,note:form.elements.note.value
    })});
    const item=await res.json();if(!res.ok)throw Error(item.error||'Could not save');
    $('annotationStatus').textContent='Saved visual observation locally.';
  }catch(error){$('annotationStatus').textContent=error.message;}
  button.disabled=false;
}
function preview(){
  const c=$('overviewCanvas'),rect=c.getBoundingClientRect(),dpi=devicePixelRatio||1;
  if(!rect.width||!rect.height)return;
  c.width=Math.round(rect.width*dpi);c.height=Math.round(rect.height*dpi);
  const context=c.getContext('2d');context.setTransform(dpi,0,0,dpi,0,0);
  const w=rect.width,h=rect.height,scale=Math.min(w/state.width,h/state.height);
  const x=(w-state.width*scale)/2,y=(h-state.height*scale)/2;
  context.fillStyle='#e8eee9';context.fillRect(0,0,w,h);
  context.drawImage(state.after,x,y,state.width*scale,state.height*scale);
  context.save();context.beginPath();context.rect(0,0,w/2,h);context.clip();
  context.drawImage(state.before,x,y,state.width*scale,state.height*scale);context.restore();
  context.fillStyle='white';context.fillRect(w/2-1,0,2,h);
  context.fillStyle='#245541';context.beginPath();context.arc(w/2,h/2,17,0,Math.PI*2);context.fill();
  context.fillStyle='white';context.font='bold 16px sans-serif';context.fillText('↔',w/2-10,h/2+5);
}
async function recentRuns(){
  try{
    const response=await fetch('/api/runs');const data=await response.json();
    const runs=[{id:'pilot',period_1:'2023-08-17',period_2:'2025-08-16'},...(data.runs||[])];
    $('recentRuns').innerHTML=runs.map(r=>`<a href="?run=${r.id==='pilot'?'':escapeHtml(r.id)}#review"><strong>${r.id==='pilot'?'New Tashkent pilot':'Comparison '+escapeHtml(r.id)}</strong><small>${dateText(r.period_1)} → ${dateText(r.period_2)}</small><span>→</span></a>`).join('');
  }catch(error){$('recentRuns').textContent='Run history is unavailable.';}
}
function bind(){
  const on = (id, event, callback) => {
    const element = $(id);
    if(element) element.addEventListener(event, callback);
  };

  document.querySelectorAll('[data-page]').forEach(el => {
    el.addEventListener('click', event => {
      event.preventDefault();
      navigate(el.dataset.page);
      if(el.dataset.page === 'overview' &&
         state.before.naturalWidth &&
         state.after.naturalWidth) preview();
    });
  });

  on('startReview', 'click', e => {
    e.preventDefault();
    navigate('review');
  });

  on('viewQueue', 'click', e => {
    e.preventDefault();
    navigate('review');
  });

  on('closeDetail', 'click', () => {
    $('detailPanel').classList.remove('open');
  });

  on('mobileQueue', 'click', () => {
    $('queuePanel').classList.toggle('mobile-open');
  });

  const toggleQueue = () => {
    const panel = $('queuePanel');

    if(window.innerWidth <= 700){
      panel.hidden = false;
      panel.classList.remove('collapsed');
      panel.classList.toggle('mobile-open');
    }else{
      panel.hidden = false;
      panel.classList.toggle('collapsed');
    }

    requestAnimationFrame(resize);
  };

  on('toggleQueue', 'click', toggleQueue);

  on('collapseQueue', 'click', () => {
    if(window.innerWidth <= 700){
      $('queuePanel').classList.remove('mobile-open');
    }else{
      $('queuePanel').classList.add('collapsed');
    }
    requestAnimationFrame(resize);
  });

  on('focusSite', 'click', () => {
    const site = state.byId.get(state.selected);
    if(site) zoomTo(site);
  });

  window.addEventListener('resize', () => {
    if(state.before.naturalWidth &&
       state.after.naturalWidth) preview();
  });

  window.addEventListener('hashchange', () => {
    navigate(location.hash.slice(1));
    if(state.before.naturalWidth &&
       state.after.naturalWidth) preview();
  });

  $('siteList').onclick=e=>{const row=e.target.closest('[data-site]');if(row)select(row.dataset.site);};
  $('search').oninput=e=>{state.query=e.target.value.toLowerCase().trim();state.visible=100;list();};
  $('filter').onchange=e=>{state.filter=e.target.value;state.visible=100;list();};
  $('loadMore').onclick=()=>{state.visible+=100;list();};
  $('compare').oninput=e=>{state.compare=Number(e.target.value)/100;$('compareValue').textContent=e.target.value+'%';render();};
  $('allPolygons').onchange=e=>{state.allPolygons=e.target.checked;render();};
  $('zoomIn').onclick=()=>zoom(1.4);$('zoomOut').onclick=()=>zoom(1/1.4);$('resetView').onclick=fit;
  $('importForm').onsubmit=importImages;
  canvas.addEventListener('wheel',e=>{e.preventDefault();const r=canvas.getBoundingClientRect();zoom(e.deltaY<0?1.12:1/1.12,e.clientX-r.left,e.clientY-r.top);},{passive:false});
  canvas.addEventListener('pointerdown',e=>{state.dragging=true;state.moved=false;state.dragX=e.clientX;state.dragY=e.clientY;canvas.setPointerCapture(e.pointerId);canvas.parentElement.classList.add('dragging');});
  canvas.addEventListener('pointermove',e=>{if(!state.dragging)return;const dx=e.clientX-state.dragX,dy=e.clientY-state.dragY;
    if(Math.abs(dx)+Math.abs(dy)>2)state.moved=true;state.offsetX+=dx;state.offsetY+=dy;state.dragX=e.clientX;state.dragY=e.clientY;render();});
  canvas.addEventListener('pointerup',e=>{state.dragging=false;canvas.parentElement.classList.remove('dragging');
    if(state.moved)return;const r=canvas.getBoundingClientRect(),x=(e.clientX-r.left-state.offsetX)/state.scale,y=(e.clientY-r.top-state.offsetY)/state.scale;
    const candidates=state.allPolygons?state.outlines:state.outlines.slice(0,100);
    for(let i=candidates.length-1;i>=0;i--)if(hit(candidates[i],x,y)){select(candidates[i].site_id,false);break;}});
  window.addEventListener('resize',resize);
}
async function importImages(event){
  event.preventDefault();
  const form=event.currentTarget,submit=form.querySelector('[type=submit]');
  const data=new FormData(form);
  for(const name of ['scl_before','scl_after'])if(!data.get(name)?.name)data.delete(name);
  submit.disabled=true;$('importStatus').textContent='Uploading and checking the image pair…';
  try{
    const response=await fetch('/api/import',{method:'POST',body:data});
    const job=await response.json();if(!response.ok)throw new Error(job.error||'Upload failed');
    $('importStatus').textContent='Processing imagery. This may take a few minutes…';
    for(let attempt=0;attempt<900;attempt++){
      await new Promise(resolve=>setTimeout(resolve,1000));
      const status=await fetch('/api/status?id='+encodeURIComponent(job.run_id)).then(r=>r.json());
      if(status.state==='ready'){location.search='?run='+job.run_id;return;}
      if(status.state==='error')throw new Error(status.message||'Processing failed');
    }
    throw new Error('Processing timed out. Check the local server output.');
  }catch(error){$('importStatus').textContent=error.message;submit.disabled=false;}
}

async function main(){

  const set = (id, value) => {
    const el = $(id);
    if(el) el.textContent = value;
  };

  try {

    bind();
    navigate(location.hash.slice(1) || 'overview');
    recentRuns();

    const run = new URLSearchParams(location.search).get('run');

    if(run && !/^[a-f0-9]{12}$/.test(run)){
      throw new Error('Invalid run identifier');
    }

    const base = run
      ? '../runs/' + run + '/outputs/'
      : '../outputs/';

    async function load(name, type){
      const response = await fetch(base + name);
      if(!response.ok){
        throw new Error(name + ': HTTP ' + response.status);
      }
      return type === 'json'
        ? response.json()
        : response.text();
    }

    const [queue, geo, metrics] = await Promise.all([
      load('review_queue.json', 'json'),
      load('display_sites_pixels.json', 'json'),
      load('summary_metrics.csv', 'text')
    ]);

    if(!Array.isArray(queue) || !Array.isArray(geo.sites)){
      throw new Error('Invalid detection output structure');
    }

    state.sites = queue;
    state.width = geo.width;
    state.height = geo.height;

    state.outlines = geo.sites.map(s => ({
      ...s,
      path: geometryPath(s.geometry)
    }));

    state.byId = new Map(
      state.outlines.map(s => [s.site_id, s])
    );

    const values = Object.fromEntries(
      metrics.trim()
        .split(/\r?\n/)
        .slice(1)
        .map(line => line.split(',').slice(0, 2))
    );

    const area = Number(
      values.candidate_change_total_area_ha
    );

    for(const id of [
      'overviewCount', 'resultCount',
      'queueTotal', 'mobileQueueCount'
    ]) set(id, fmt(queue.length));

    for(const id of ['overviewArea', 'resultArea']){
      set(id, Number.isFinite(area)
        ? area.toLocaleString('en-US', {
            maximumFractionDigits: 2
          }) + ' ha'
        : 'Unavailable');
    }

    const diagnosticKeys = [
      ['supported_detections', 'Supported'],
      ['false_positives', 'False positives'],
      ['missed_changes', 'Missed'],
      ['correctly_unchanged', 'Unchanged'],
      ['uncertain_cases', 'Uncertain']
    ];

    const diagnosticCounts = diagnosticKeys.map(
      ([key]) => Number(values['diag_' + key])
    );

    const hasDiagnostics = !run &&
      diagnosticCounts.every(Number.isFinite);

    const diagnosticTotal = diagnosticCounts.reduce(
      (sum, value) => sum + value, 0
    );

    set('overviewDiagnostic',
      hasDiagnostics ? diagnosticTotal : 'N/A');

    set('resultDiagnostic',
      hasDiagnostics ? diagnosticTotal : 'N/A');

    set('overviewDiagnosticNote',
      hasDiagnostics
        ? 'Exploratory reference points'
        : 'No reference data supplied');

    set('resultDiagnosticNote',
      hasDiagnostics
        ? 'Exploratory, not independent validation'
        : 'No accuracy estimate available');

    $('validationStats').innerHTML = hasDiagnostics
      ? diagnosticKeys.map(([key, label]) =>
          `<div><strong>${escapeHtml(values['diag_'+key])}</strong>
          <small>${escapeHtml(label)}</small></div>`
        ).join('')
      : '<p>No reference data supplied for this comparison.</p>';

    let period1 = queue[0]?.period_1;
    let period2 = queue[0]?.period_2;

    if(!period1 || !period2){
      if(!run){
        period1 = '2023-08-17';
        period2 = '2025-08-16';
      }else{
        try{
          const config = await load('run_config.json', 'json');
          period1 = config.period_1;
          period2 = config.period_2;
        }catch(error){
          console.warn('Run dates unavailable', error);
        }
      }
    }

    state.period1 = period1 || '';
    state.period2 = period2 || '';

    set('overviewBeforeDate', period1 || 'Unavailable');
    set('overviewAfterDate', period2 || 'Unavailable');

    const label = run
      ? 'Custom satellite comparison'
      : 'New Tashkent pilot';

    const subtitle = [
      label, period1, period2
    ].filter(Boolean).join(' · ');

    set('projectLabel', label);
    set('overviewSubtitle', subtitle);
    set('mapSubtitle', subtitle);
    set('resultsSubtitle', subtitle);

    if(run){
      set('validationNote',
        'This custom comparison has no independent reference set.');
      $('validationDownload').hidden = true;
    }

    const downloads = {
      queueDownload: 'review_queue.csv',
      polygonsDownload: 'candidate_sites.gpkg',
      summaryDownload: 'summary_metrics.csv',
      validationDownload: 'validation_results.csv'
    };

    Object.entries(downloads).forEach(([id, file]) => {
      if($(id)) $(id).href = base + file;
    });

    $('annotationDownload').href =
      '/api/annotations?run=' + encodeURIComponent(runId);

    $('featuredSites').innerHTML = queue.slice(0, 5).map(s =>
      `<button class="site-row" data-featured="${escapeHtml(s.site_id)}">
        <div class="row-top">
          <strong>${escapeHtml(s.site_id)}</strong>
          <span>#${escapeHtml(s.priority_rank)}</span>
        </div>
        <div class="row-bottom">
          <span>${fmt(s.area_m2)} m²</span>
          <span>Requires review</span>
        </div>
      </button>`
    ).join('') || '<p>No candidate sites detected.</p>';

    $('featuredSites').onclick = event => {
      const item = event.target.closest('[data-featured]');
      if(!item) return;

      navigate('review');

      requestAnimationFrame(() => {
        resize();
        select(item.dataset.featured);
      });
    };

    list();

    state.before.src = base + 'before.png';
    state.after.src = base + 'after.png';

    await Promise.all([
      state.before.decode(),
      state.after.decode()
    ]);

    preview();

    if(location.hash === '#review'){
      resize();
      if(queue.length) select(queue[0].site_id, true);
    }

    console.info('Starkstellar ready:', queue.length, 'candidate sites');

  }catch(error){

    console.error('Starkstellar initialisation failed:', error);

    const message = 'Unable to load results: ' + error.message;

    set('siteList', message);
    set('featuredSites', message);
    set('overviewSubtitle', message);
    set('resultsSubtitle', message);
  }
}



/* WORKSPACE RESIZE OBSERVER */

if(typeof ResizeObserver !== 'undefined'){
  let resizePending = false;

  const observer = new ResizeObserver(() => {
    if(resizePending) return;
    resizePending = true;

    requestAnimationFrame(() => {
      resizePending = false;

      if(canvas.clientWidth && canvas.clientHeight){
        const selected = state.byId.get(state.selected);

        state.fitDone = false;
        resize();

        if(selected) zoomTo(selected);
      }

      if(state.before.naturalWidth &&
         state.after.naturalWidth){
        preview();
      }
    });
  });

  observer.observe(canvas);
  observer.observe($('overviewCanvas'));
}


main();
