const $ = id => document.getElementById(id);
const canvas = $('mapCanvas'), ctx = canvas.getContext('2d');
const state = {sites:[], outlines:[], byId:new Map(), selected:null, visible:100, filter:'all', query:'', allPolygons:false,
  before:new Image(), after:new Image(), width:2359,height:2234, scale:1, offsetX:0,offsetY:0, fitDone:false, compare:.5,
  dragging:false, dragX:0,dragY:0, moved:false};
/* STARKSTELLAR_V40 */
const staticPilot = document.documentElement.dataset.deployment === 'static-pilot';
const query = new URLSearchParams(location.search);
const activeRun = staticPilot ? null : query.get('run');
const intelligenceMode = !activeRun && query.get('engine') !== 'v0';
const categories = {
 construction_candidate:['Construction','#ef695c'],
 agricultural_change:['Agriculture','#49c887'],
 unresolved_change:['Unresolved','#efc450'],
 conflicting_evidence:['Conflicting','#bb98e8']
};
const layers=new Set(['construction_candidate','conflicting_evidence']);
const layerVisible=s=>!intelligenceMode||layers.has(s.experimental_class);
const className=s=>categories[s.experimental_class]?.[0]||'Requires review';
state.period1='2023-08-17';state.period2='2025-08-16';
const fmt = n => Math.round(n).toLocaleString('en-US');
const escapeHtml = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

function resize() {
  const w = canvas.clientWidth;
  const h = canvas.clientHeight;
  const dpi = window.devicePixelRatio || 1;

  if (!w || !h) return;

  const oldW = state.viewportWidth || w;
  const oldH = state.viewportHeight || h;

  if (state.fitDone) {
    const cx = (oldW / 2 - state.offsetX) / state.scale;
    const cy = (oldH / 2 - state.offsetY) / state.scale;

    state.offsetX = w / 2 - cx * state.scale;
    state.offsetY = h / 2 - cy * state.scale;
  }

  state.viewportWidth = w;
  state.viewportHeight = h;

  canvas.width = Math.round(w * dpi);
  canvas.height = Math.round(h * dpi);

  if (!state.fitDone) fit();
  else render();
}

function fit() {
  const w=canvas.clientWidth,h=canvas.clientHeight;
  if(!w || !h){
    state.fitDone=false;
    return;
  }
  state.scale=Math.min(w/state.width,h/state.height)*.99;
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

/* STELLAR_PRECISION_INSPECTION */

const stellarBoundsCache = new WeakMap();

function candidateBounds(site) {
  if (!site || !site.geometry) return null;

  if (stellarBoundsCache.has(site)) {
    return stellarBoundsCache.get(site);
  }

  let minX = Infinity, minY = Infinity;
  let maxX = -Infinity, maxY = -Infinity;

  function walk(node) {
    if (!Array.isArray(node)) return;

    if (typeof node[0] === 'number' &&
        typeof node[1] === 'number') {

      if (!Number.isFinite(node[0]) ||
          !Number.isFinite(node[1])) return;

      minX = Math.min(minX, node[0]);
      minY = Math.min(minY, node[1]);
      maxX = Math.max(maxX, node[0]);
      maxY = Math.max(maxY, node[1]);

    } else {
      node.forEach(walk);
    }
  }

  walk(site.geometry.coordinates);

  if (!Number.isFinite(minX)) return null;

  const bounds = {
    minX, minY, maxX, maxY,
    width: Math.max(1, maxX - minX),
    height: Math.max(1, maxY - minY),
    cx: (minX + maxX) / 2,
    cy: (minY + maxY) / 2
  };

  stellarBoundsCache.set(site, bounds);
  return bounds;
}

function drawSelectedCandidate() {
  const site = state.byId.get(state.selected);

  if (!site || !site.path) return;

  /* STELLAR_SELECTION_COLOR */

  const selectionColor = intelligenceMode
    ? (categories[site.experimental_class]?.[1]
       || '#efc450')
    : (site.farm_context ? '#49c887' : '#efb452');



  const b = candidateBounds(site);
  if (!b) return;

  const dpi = window.devicePixelRatio || 1;
  const scale = state.scale;
  const w = canvas.clientWidth;
  const h = canvas.clientHeight;

  ctx.save();

  // Exact candidate geometry, not an approximate marker.
  ctx.setTransform(
    dpi * scale, 0, 0, dpi * scale,
    dpi * state.offsetX,
    dpi * state.offsetY
  );

  ctx.lineJoin = 'round';
  ctx.fillStyle = selectionColor + '40';
  ctx.fill(site.path, 'evenodd');

  // Dark casing improves visibility on bright imagery.
  ctx.strokeStyle = 'rgba(10,16,18,.9)';
  ctx.lineWidth = 6 / scale;
  ctx.stroke(site.path);

  ctx.strokeStyle = selectionColor;
  ctx.lineWidth = 2.7 / scale;
  ctx.stroke(site.path);

  // Screen-space annotation.
  ctx.setTransform(dpi, 0, 0, dpi, 0, 0);

  const x = b.cx * scale + state.offsetX;
  const y = b.cy * scale + state.offsetY;

  const hw = Math.max(23, b.width * scale / 2 + 13);
  const hh = Math.max(23, b.height * scale / 2 + 13);

  const l = x - hw, r = x + hw;
  const t = y - hh, bottom = y + hh;

  if (r < 0 || l > w || bottom < 0 || t > h) {
    ctx.restore();
    return;
  }

  const corner = 12;

  ctx.beginPath();

  ctx.moveTo(l, t + corner);
  ctx.lineTo(l, t);
  ctx.lineTo(l + corner, t);

  ctx.moveTo(r - corner, t);
  ctx.lineTo(r, t);
  ctx.lineTo(r, t + corner);

  ctx.moveTo(l, bottom - corner);
  ctx.lineTo(l, bottom);
  ctx.lineTo(l + corner, bottom);

  ctx.moveTo(r - corner, bottom);
  ctx.lineTo(r, bottom);
  ctx.lineTo(r, bottom - corner);

  ctx.strokeStyle = '#10191d';
  ctx.lineWidth = 4;
  ctx.stroke();

  ctx.strokeStyle = '#ffffff';
  ctx.lineWidth = 1.6;
  ctx.stroke();

  // Readable identifier, attached to selected geometry.
  ctx.font = '600 13px -apple-system, sans-serif';

  const label = site.site_id;
  const labelW = ctx.measureText(label).width + 28;
  const labelH = 30;

  const lx = Math.max(
    6, Math.min(w - labelW - 6, x - labelW / 2)
  );

  let ly = t - labelH - 12;
  if (ly < 6) ly = bottom + 12;
  if (ly + labelH > h - 6) ly = h - labelH - 6;

  ctx.fillStyle = 'rgba(17,27,30,.94)';
  ctx.beginPath();
  ctx.roundRect(lx, ly, labelW, labelH, 6);
  ctx.fill();

  ctx.strokeStyle = selectionColor;
  ctx.lineWidth = 1;
  ctx.stroke();

  ctx.fillStyle = '#ffffff';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(label, lx + labelW / 2, ly + labelH / 2);

  ctx.restore();
}


/* STELLAR_OVERLAY_ENGINE */

const overlaySettings = {
    intensity: 50,
    mode: 'combined',
    isolate: false
};

function drawOutlines() {
    ctx.save();
    ctx.lineJoin = 'round';

    const strength = overlaySettings.intensity / 100;

    if (strength <= 0) {
        ctx.restore();
        return;
    }

    const focused =
        state.byId.has(state.selected);

    const dim =
        focused && overlaySettings.isolate
        ? (.45 + .55 * strength) : 1;

    const candidates = intelligenceMode
        ? state.outlines
        : state.outlines.slice(
            0,
            state.allPolygons
                ? state.outlines.length
                : 100
        );

    const mode = overlaySettings.mode;

    const palette = {
        construction_candidate: '#ef695c',
        agricultural_change: '#49c887',
        unresolved_change: '#efc450',
        conflicting_evidence: '#bb98e8'
    };

    const view = {
        left: -state.offsetX / state.scale,
        top: -state.offsetY / state.scale,
        right: (
            canvas.clientWidth - state.offsetX
        ) / state.scale,
        bottom: (
            canvas.clientHeight - state.offsetY
        ) / state.scale
    };

    for (const site of candidates) {
        if (site.site_id === state.selected) continue;
        if (!layerVisible(site) || !site.path) continue;

        // Skip geometries outside the current viewport.
        const b = candidateBounds(site);

        if (b && (
            b.maxX < view.left ||
            b.minX > view.right ||
            b.maxY < view.top ||
            b.minY > view.bottom
        )) continue;

        const color = intelligenceMode
            ? palette[site.experimental_class] ||
              '#efc450'
            : site.farm_context
                ? '#49c887'
                : '#efb452';

        if (mode !== 'outline') {
            ctx.globalAlpha = strength * dim *
                (mode === 'fill' ? 1 : .82);

            ctx.fillStyle = color;
            ctx.fill(site.path, 'evenodd');
        }

        if (mode !== 'fill') {
            // Dark casing preserves contrast on
            // bright and visually complex imagery.
            ctx.globalAlpha = strength * dim * .75;
            ctx.strokeStyle = '#101719';
            ctx.lineWidth = 4.5 / state.scale;
            ctx.stroke(site.path);

            ctx.globalAlpha = strength * dim;
            ctx.strokeStyle = color;
            ctx.lineWidth = 2.4 / state.scale;
            ctx.stroke(site.path);
        }
    }

    ctx.restore();
}

function render(){
  const dpi=window.devicePixelRatio||1,w=canvas.clientWidth,h=canvas.clientHeight;
  ctx.setTransform(dpi,0,0,dpi,0,0);ctx.clearRect(0,0,w,h);
  ctx.fillStyle='#202a2c';ctx.fillRect(0,0,w,h);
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
  ctx.fillStyle='#2f6948';ctx.beginPath();ctx.arc(split,h*.82,13,0,Math.PI*2);ctx.fill();
  ctx.fillStyle='#fff';ctx.font='bold 15px sans-serif';
ctx.fillText('↔',split-9,h*.82+5);

  drawSelectedCandidate();

}
function filtered(){
  if(intelligenceMode)return state.sites.filter(s=>(state.filter==='all'||s.experimental_class===state.filter)&&(!state.query||s.site_id.toLowerCase().includes(state.query)));
return state.sites.filter(s=>(state.filter==='all'||(state.filter==='farm')===s.farm_context)&&
  (!state.query||s.site_id.toLowerCase().includes(state.query)));}
function list(){
  const matches=filtered(), shown=matches.slice(0,state.visible);
  $('queueCaption').textContent=`Showing ${fmt(shown.length)} of ${fmt(matches.length)}`;
  $('siteList').innerHTML=shown.map(s=>`<button class="site-row ${s.site_id===state.selected?'active':''}" data-site="${s.site_id}">
    <div class="row-top"><strong>${escapeHtml(s.site_id)}</strong><span>#${s.priority_rank}</span></div>
    <div class="row-bottom"><span>${fmt(s.area_m2)} m²</span><span class="${s.farm_context?'risk':''}">${intelligenceMode?escapeHtml(className(s)):s.farm_context?'Crop risk':'Review change'}</span></div></button>`).join('');
  $('loadMore').hidden=shown.length>=matches.length;
}
function zoomTo(site) {
  const w = canvas.clientWidth;
  const h = canvas.clientHeight;

  if (!w || !h || !site) return;

  const b = candidateBounds(site);
  if (!b) return;

  const fitScale = Math.min(
    w / state.width,
    h / state.height
  ) * .93;

  const contextWidth = Math.max(100, b.width * 3.2);
  const contextHeight = Math.max(100, b.height * 3.2);

  const targetScale = Math.min(
    w / contextWidth,
    h / contextHeight,
    8
  );

  state.scale = Math.max(fitScale, targetScale);

  state.offsetX = w / 2 - b.cx * state.scale;
  state.offsetY = h / 2 - b.cy * state.scale;

  state.viewportWidth = w;
  state.viewportHeight = h;
  state.fitDone = true;

  render();
}

function crop(img,element,x,y){
  const c=$(element),dc=c.getContext('2d');c.width=250;c.height=200;
  if(img.complete&&img.naturalWidth){const size=220, sx=Math.max(0,Math.min(img.naturalWidth-size,x-size/2)),
    sy=Math.max(0,Math.min(img.naturalHeight-size,y-size/2));dc.drawImage(img,sx,sy,size,size,0,0,c.width,c.height);}
}
function detail(site){
  const outline=state.byId.get(site.site_id);
  $('detailContent').innerHTML=`<span class="eyebrow">PRIORITY #${site.priority_rank}</span>
    <h2>${escapeHtml(site.site_id)}</h2><span class="status">${intelligenceMode?escapeHtml(className(site)):'Requires review'}</span>
    ${intelligenceMode?`<div class="v40-evidence"><strong>Classification scores</strong><p>Construction: ${Number(site.construction_score).toFixed(3)} · Agriculture: ${Number(site.agriculture_score).toFixed(3)}</p><small>Uncalibrated scores; not verified probabilities or legal findings.</small></div>`:''}
    <div class="evidence-images"><div><canvas id="cropBefore"></canvas><small>${escapeHtml(site.period_1)} · Before</small></div>
    <div><canvas id="cropAfter"></canvas><small>${escapeHtml(site.period_2)} · After</small></div></div>
    <div class="facts"><div class="fact"><small>Approximate area</small><strong>${fmt(site.area_m2)} m²</strong></div>
      <div class="fact"><small>Location</small><strong>${Number(site.lat).toFixed(4)}°, ${Number(site.lon).toFixed(4)}°</strong></div></div>

    <div class="detail-section">
      <h3>External reference</h3>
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
    <div class="detail-section caution">${intelligenceMode?'Experimental classification only. Compare imagery and verify independently.':site.farm_context?'Possible cultivation pattern. Compare the original imagery before treating this as construction.':'Satellite evidence shows physical change only. Check original imagery and field records before any decision.'}</div>
    <details class="review-notes"><summary>Record a team visual observation</summary><form id="annotationForm"><label>Visual label<select name="label" required><option value="">Choose a label</option><option value="possible_construction">Possible construction</option><option value="agricultural_change">Agricultural change</option><option value="uncertain">Uncertain</option></select></label><label>Image-based note<textarea name="note" maxlength="2000" placeholder="Describe what you can see in the two images"></textarea></label><button class="primary-button" type="submit">Save observation</button><p id="annotationStatus" role="status"></p></form><small>This is a visual observation, not field verification or a training result.</small></details>`;
  if(outline){crop(state.before,'cropBefore',outline.x,outline.y);crop(state.after,'cropAfter',outline.x,outline.y);}
  document.querySelector('.detail-panel').classList.add('open');
  if(staticPilot){document.querySelector('.review-notes').remove();}
  else if(intelligenceMode){document.querySelector('.review-notes').innerHTML='<summary>Inspection records</summary><p>Operational recording is not yet enabled for V3.5. Research Studio remains separate.</p>';}
  else{$('annotationForm').onsubmit=saveAnnotation;loadAnnotation(site.site_id);}
}
function select(id, move=true){
  const site=state.sites.find(s=>s.site_id===id);if(!site)return;
  if(intelligenceMode){layers.add(site.experimental_class);const el=document.querySelector(`[data-v40-layer="${site.experimental_class}"]`);if(el)el.checked=true;}

state.selected = id;
detail(site);

requestAnimationFrame(() => {
  if (state.selected !== id) return;

  resize();

  const outline = state.byId.get(id);

  if (move && outline) zoomTo(outline);
  else render();
});

  $('queuePanel').classList.remove('mobile-open');
  list();render();
}
function pointInRing(x,y,ring){let inside=false;for(let i=0,j=ring.length-1;i<ring.length;j=i++){
  const xi=ring[i][0],yi=ring[i][1],xj=ring[j][0],yj=ring[j][1];
  if(((yi>y)!==(yj>y))&&x<(xj-xi)*(y-yi)/(yj-yi)+xi)inside=!inside;
}return inside;}
function hit(site,x,y){if(!layerVisible(site))return false;const polys=site.geometry.type==='Polygon'?[site.geometry.coordinates]:site.geometry.coordinates;
  return polys.some(rings=>rings.length&&pointInRing(x,y,rings[0])&&!rings.slice(1).some(r=>pointInRing(x,y,r)));}
function zoom(factor,px=canvas.clientWidth/2,py=canvas.clientHeight/2){
  const x=(px-state.offsetX)/state.scale,y=(py-state.offsetY)/state.scale;
  state.scale=Math.max(.08,Math.min(8,state.scale*factor));state.offsetX=px-x*state.scale;state.offsetY=py-y*state.scale;render();
}
const runId=activeRun||'pilot';
const dateText=d=>{const [y,m,day]=d.split('-').map(Number);return new Intl.DateTimeFormat('en-GB',{day:'numeric',month:'short',year:'numeric'}).format(new Date(y,m-1,day));};
function navigate(page){
  if (typeof window.stellarBeforeNavigation === 'function') {
    window.stellarBeforeNavigation(page);
  }

  if(page==='studio' && !staticPilot)window.mountResearchStudio();
  if(!['overview','review','comparisons','results','studio'].includes(page))page='overview';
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
    $('annotationStatus').textContent='Saved visual observation.';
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
    const data=await fetch('/api/runs').then(response=>response.json());
    const runs=[{id:'pilot',period_1:'2023-08-17',period_2:'2025-08-16'},...(data.runs||[])];
    $('recentRuns').innerHTML=runs.map(r=>`<a href="?run=${r.id==='pilot'?'':escapeHtml(r.id)}#review"><strong>${r.id==='pilot'?'New Tashkent pilot':'Comparison '+escapeHtml(r.id)}</strong><small>${dateText(r.period_1)} → ${dateText(r.period_2)}</small><span>→</span></a>`).join('');
  }catch(error){$('recentRuns').textContent='Run history is unavailable.';}
}

function prepareStaticPilot(){
  $('page-comparisons').replaceChildren($('pilotComparisonTemplate').content.cloneNode(true));
  const swipe = $('pilotComparisonSwipe');
  swipe.addEventListener('input', () => {
    $('pilotComparisonImages').style.setProperty('--split', `${swipe.value}%`);
  });

  $('annotationDownload').hidden = true;
  const report = $('starkstellar-research-report');
  const reportLink = document.createElement('a');
  reportLink.className = 'pilot-action';
  reportLink.href = '#studio';
  reportLink.textContent = 'Explore methods and research evidence →';
  report.before(reportLink);
  $('researchStudioHost').append(report);
  $('sr-title').textContent = 'New Tashkent research';
  report.querySelector('.sr-header > p').textContent =
    'Pilot experiments on satellite imagery from 17 August 2023 and 16 August 2025. Team labeling runs in the local Starkstellar workspace.';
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

const candidates = intelligenceMode || state.allPolygons
  ? state.outlines
  : state.outlines.slice(0,100);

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
    const job = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(job.error || `Upload unavailable (HTTP ${response.status})`);
    }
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

async function configureV40(base){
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
async function main(){

  const set = (id, value) => {
    const el = $(id);
    if(el) el.textContent = value;
  };

  try {

    bind();
    if(staticPilot) prepareStaticPilot();
    else recentRuns();
    navigate(location.hash.slice(1) || 'overview');

    const run = activeRun;

    if(run && !/^[a-f0-9]{12}$/.test(run)){
      throw new Error('Invalid run identifier');
    }

    const base = intelligenceMode ? './intelligence-data/v35/' : run ? '../runs/' + run + '/outputs/' : '../outputs/';

    state.before.src = base + 'before.png';
    state.after.src = base + 'after.png';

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

    const hasDiagnostics = !intelligenceMode && !run &&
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
      : intelligenceMode ? 'New Tashkent · V3.5 experimental' : 'New Tashkent pilot · V0';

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

    if(!staticPilot){
      $('annotationDownload').href =
        '/api/annotations?run=' + encodeURIComponent(runId);
    }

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

    await configureV40(base);
    list();


    await Promise.all([
      state.before.decode(),
      state.after.decode()
    ]);

    render();
    requestAnimationFrame(render);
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
        resize();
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


/* V41_LAYOUT_REFINEMENT */

function refineDashboardLayout(){
  const overview = document.getElementById('page-overview');
  const results = document.getElementById('page-results');

  if(!overview || !results) return;

  const banner = Array.from(overview.querySelectorAll('div'))
    .find(el =>
      el.querySelector(':scope > strong') &&
      el.querySelector(':scope > a') &&
      /V3.5|V0/.test(el.textContent)
    );

  if(banner){
    const heading = results.querySelector('.page-heading');
    heading.after(banner);

    banner.querySelectorAll('a').forEach(a=>{
      a.href = a.href.replace('#overview','#results');
    });
  }

  const pill = overview.querySelector('.baseline-pill');

  if(pill && pill.textContent !== 'REQUIRES REVIEW'){
    pill.textContent = 'REQUIRES REVIEW';
  }

  if(intelligenceMode){
    const subtitle = document.getElementById('overviewSubtitle');

    if(subtitle && subtitle.textContent !==
      'Satellite monitoring · 17 Aug 2023 — 16 Aug 2025'){
      subtitle.textContent =
        'Satellite monitoring · 17 Aug 2023 — 16 Aug 2025';
    }
  }
}

const layoutObserver = new MutationObserver(()=>{
  refineDashboardLayout();
});

layoutObserver.observe(
  document.getElementById('page-overview'),
  {childList:true,subtree:true}
);

refineDashboardLayout();


/* STELLAR_OVERLAY_CONTROLS */

function installOverlayControls() {
    const container = document.querySelector(
        '#page-review .compare-box'
    );

    if (!container ||
        document.getElementById('stellarOverlayControls')
    ) return;

    const panel = document.createElement('div');

    panel.id = 'stellarOverlayControls';
    panel.className = 'stellar-overlay-controls';

    panel.innerHTML = `
        <div class="stellar-opacity-control">
            <div class="stellar-opacity-heading">
                <label for="stellarOverlayIntensity">
                    Overlay intensity
                </label>

                <output id="stellarIntensityValue">
                    50%
                </output>
            </div>

            <input type="range"
                   id="stellarOverlayIntensity"
                   min="0"
                   max="100"
                   value="50"
                   aria-label="Classification overlay intensity">

            <div class="stellar-range-labels">
                <span>Hidden</span>
                <span>Maximum</span>
            </div>
        </div>

        <div class="stellar-mode-control">
            <label for="stellarOverlayMode">
                Display style
            </label>

            <select id="stellarOverlayMode">
                <option value="combined">Combined</option>
                <option value="outline">Outline only</option>
                <option value="fill">Filled areas</option>
            </select>

            <label class="stellar-isolate">
                <input type="checkbox"
                       id="stellarIsolateCandidate">
                Emphasise selected site
            </label>
        </div>
    `;

    container.appendChild(panel);

    const slider =
        document.getElementById('stellarOverlayIntensity');

    const output =
        document.getElementById('stellarIntensityValue');

    slider.addEventListener('input', () => {
        overlaySettings.intensity = Number(slider.value);

        output.textContent = slider.value + '%';

        slider.style.setProperty(
            '--intensity', slider.value + '%'
        );

        render();
    });

    document.getElementById('stellarOverlayMode')
        .addEventListener('change', event => {
            overlaySettings.mode = event.target.value;
            render();
        });

    document.getElementById('stellarIsolateCandidate')
        .addEventListener('change', event => {
            overlaySettings.isolate = event.target.checked;
            render();
        });
}

if (document.readyState === 'loading') {
    document.addEventListener(
        'DOMContentLoaded',
        installOverlayControls,
        { once: true }
    );
} else {
    installOverlayControls();
}


/* STELLAR_COMPACT_WORKSPACE */

function installCompactWorkspace() {
    const box = document.querySelector(
        '#page-review .compare-box'
    );

    const panel = $('stellarOverlayControls');
    const slider = $('compare');

    if (!box || !panel || !slider) return;
    if ($('stellarDisplayMenu')) return;

    // Preserve the existing comparison input.
    const heading = slider.previousElementSibling;

    if (heading &&
        heading.querySelector('#compareValue')) {

        const swipe = document.createElement('div');

        swipe.className = 'stellar-compact-swipe';

        box.insertBefore(swipe, heading);

        swipe.appendChild(heading);
        swipe.appendChild(slider);
    }

    // Move existing display controls into a menu.
    // All original event handlers remain connected.

    const menu = document.createElement('details');

    menu.id = 'stellarDisplayMenu';
    menu.className = 'stellar-display-menu';

    const summary = document.createElement('summary');

    summary.innerHTML = `
        <svg width="15" height="15"
             viewBox="0 0 24 24"
             fill="none"
             stroke="currentColor"
             stroke-width="1.7"
             stroke-linecap="round"
             aria-hidden="true">
          <path d="M4 6h16M4 12h16M4 18h16"/>
          <circle cx="9" cy="6" r="2" fill="white"/>
          <circle cx="15" cy="12" r="2" fill="white"/>
          <circle cx="8" cy="18" r="2" fill="white"/>
        </svg>
        <span>Display</span>
    `;

    menu.appendChild(summary);
    menu.appendChild(panel);
    box.appendChild(menu);

    function syncLayers() {
        box.querySelectorAll(
            'input[data-v40-layer]'
        ).forEach(input => {
            const label = input.closest('label');

            if (!label) return;

            const parent = label.parentElement;

            if (parent !== box) {
                parent.classList.add(
                    'stellar-compact-layers'
                );
            }
        });
    }

    new MutationObserver(syncLayers).observe(box, {
        childList: true,
        subtree: true
    });

    syncLayers();

    document.addEventListener('pointerdown', e => {
        if (menu.open && !menu.contains(e.target)) {
            menu.open = false;
        }
    });

    document.addEventListener('keydown', e => {
        if (e.key === 'Escape' && menu.open) {
            menu.open = false;
            summary.focus();
        }
    });
}

if (document.readyState === 'loading') {
    document.addEventListener(
        'DOMContentLoaded',
        installCompactWorkspace,
        {once:true}
    );
} else {
    installCompactWorkspace();
}


/* STELLAR_LOCATION_HEADER */

function updateLocationHeader() {
    const subtitle = $('mapSubtitle');
    if (!subtitle) return;

    const site = state.sites.find(
        s => s.site_id === state.selected
    );

    if (!site ||
        site.lat == null ||
        site.lon == null ||
        !Number.isFinite(Number(site.lat)) ||
        !Number.isFinite(Number(site.lon))) {
        subtitle.hidden = true;
        return;
    }

    const lat = Number(site.lat);
    const lon = Number(site.lon);

    subtitle.textContent =
        Math.abs(lat).toFixed(5) + '° ' +
        (lat >= 0 ? 'N' : 'S') + ' · ' +
        Math.abs(lon).toFixed(5) + '° ' +
        (lon >= 0 ? 'E' : 'W');

    subtitle.hidden = false;
}

new MutationObserver(updateLocationHeader).observe(
    $('siteList'),
    { childList: true, subtree: true }
);

new MutationObserver(updateLocationHeader).observe(
    $('mapTitle'),
    { childList: true }
);

updateLocationHeader();


/* STELLAR_REVIEW_V2 */

(function upgradeReviewWorkspace() {

    const page = $('page-review');
    const map = page.querySelector('.map-area');
    const tools = page.querySelector('.map-tools');
    const controls = page.querySelector('.compare-box');
    const reduced = matchMedia(
        '(prefers-reduced-motion: reduce)'
    );

    if (!map || !tools || !controls) return;

    const icons = {
        expand: '<path d="M9 3H3v6M15 3h6v6M3 15v6h6M21 15v6h-6"/>',
        shrink: '<path d="M3 9h6V3M21 9h-6V3M9 21v-6H3M15 21v-6h6"/>',
        left: '<path d="m15 18-6-6 6-6"/>',
        right: '<path d="m9 18 6-6-6-6"/>'
    };

    function icon(name) {
        return `<svg width="17" height="17"
            viewBox="0 0 24 24"
            fill="none" stroke="currentColor"
            stroke-width="1.7"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true">${icons[name]}</svg>`;
    }

    function button(id, label, symbol) {
        const el = document.createElement('button');
        el.type = 'button';
        el.id = id;
        el.className = 'icon-button';
        el.title = label;
        el.setAttribute('aria-label', label);
        el.innerHTML = icon(symbol);
        return el;
    }

    // Ensure the header comes before the canvas.

    map.insertBefore(
        map.querySelector('.map-head'),
        canvas
    );

    // 1. Fullscreen inspection.

    const fullscreen = button(
        'stellarFullscreen',
        'Expand map workspace',
        'expand'
    );

    fullscreen.setAttribute('aria-pressed', 'false');
    tools.appendChild(fullscreen);

    function setFullscreen(enabled) {
        map.classList.toggle(
            'stellar-map-fullscreen',
            enabled
        );

        document.body.classList.toggle(
            'stellar-fullscreen-active',
            enabled
        );

        fullscreen.innerHTML = icon(
            enabled ? 'shrink' : 'expand'
        );

        const label = enabled
            ? 'Exit expanded workspace'
            : 'Expand map workspace';

        fullscreen.title = label;
        fullscreen.setAttribute('aria-label', label);
        fullscreen.setAttribute(
            'aria-pressed', String(enabled)
        );

        requestAnimationFrame(resize);
    }

    fullscreen.onclick = () => {
        setFullscreen(
            !map.classList.contains(
                'stellar-map-fullscreen'
            )
        );
    };

    window.addEventListener('hashchange', () => {
        setFullscreen(false);
    });

    // 2. Observation date indicators.

    const dates = document.createElement('div');

    dates.className = 'stellar-observation-dates';

    dates.innerHTML = `
        <div class="stellar-date">
            <small>BEFORE</small>
            <strong id="stellarBeforeDate"></strong>
        </div>
        <div class="stellar-date">
            <small>AFTER</small>
            <strong id="stellarAfterDate"></strong>
        </div>
    `;

    map.appendChild(dates);

    function readableDate(value) {
        if (!value) return 'Date unavailable';

        const date = new Date(value + 'T00:00:00Z');

        if (!Number.isFinite(date.getTime())) {
            return String(value);
        }

        return date.toLocaleDateString('en-GB', {
            day: 'numeric',
            month: 'short',
            year: 'numeric',
            timeZone: 'UTC'
        });
    }

    function syncDates() {
        const site = state.sites.find(
            s => s.site_id === state.selected
        );

        $('stellarBeforeDate').textContent =
            readableDate(site?.period_1 || state.period1);

        $('stellarAfterDate').textContent =
            readableDate(site?.period_2 || state.period2);
    }

    function positionDates() {
        dates.style.top =
            (canvas.offsetTop + 12) + 'px';
    }

    // 3. Smooth geometry-aware camera.

    let cameraFrame = 0;

    function cancelCamera() {
        if (cameraFrame) {
            cancelAnimationFrame(cameraFrame);
            cameraFrame = 0;
        }
    }

    zoomTo = function(site) {
        cancelCamera();

        const w = canvas.clientWidth;
        const h = canvas.clientHeight;
        const b = candidateBounds(site);

        if (!w || !h || !b) return;

        const fitScale = Math.min(
            w / state.width,
            h / state.height
        ) * .99;

        const target = Math.max(
            fitScale,
            Math.min(
                w / Math.max(140, b.width * 3.2),
                h / Math.max(140, b.height * 3.2),
                6
            )
        );

        const startScale = state.scale;

        const startX =
            (w / 2 - state.offsetX) / startScale;

        const startY =
            (h / 2 - state.offsetY) / startScale;

        state.fitDone = true;
        state.viewportWidth = w;
        state.viewportHeight = h;

        function place(scale, x, y) {
            state.scale = scale;
            state.offsetX = canvas.clientWidth / 2
                - x * scale;
            state.offsetY = canvas.clientHeight / 2
                - y * scale;
            render();
        }

        if (reduced.matches) {
            place(target, b.cx, b.cy);
            return;
        }

        const started = performance.now();
        const duration = 420;

        function frame(now) {
            const t = Math.min(
                1, (now - started) / duration
            );

            const ease = t * t * (3 - 2 * t);

            const scale = Math.exp(
                Math.log(startScale) +
                (Math.log(target) -
                 Math.log(startScale)) * ease
            );

            place(
                scale,
                startX + (b.cx - startX) * ease,
                startY + (b.cy - startY) * ease
            );

            cameraFrame = t < 1
                ? requestAnimationFrame(frame)
                : 0;
        }

        cameraFrame = requestAnimationFrame(frame);
    };

    canvas.addEventListener(
        'pointerdown', cancelCamera, true
    );

    canvas.addEventListener(
        'wheel', cancelCamera, true
    );

    for (const id of ['zoomIn','zoomOut','resetView']) {
        $(id)?.addEventListener(
            'click', cancelCamera, true
        );
    }

    // 4. Navigate through actual filtered candidates.

    const navigation = document.createElement('div');

    navigation.className = 'stellar-candidate-nav';

    const previous = button(
        'stellarPreviousSite',
        'Previous candidate',
        'left'
    );

    const next = button(
        'stellarNextSite',
        'Next candidate',
        'right'
    );

    const counter = document.createElement('span');
    counter.setAttribute('aria-live', 'polite');

    navigation.append(previous, counter, next);

    $('detailPanel')
        .querySelector('.detail-top')
        .appendChild(navigation);

    function syncNavigation() {
        const matches = filtered();

        const index = matches.findIndex(
            s => s.site_id === state.selected
        );

        counter.textContent = index < 0
            ? '—'
            : `${fmt(index + 1)} / ${fmt(matches.length)}`;

        previous.disabled = index <= 0;

        next.disabled =
            index < 0 ||
            index >= matches.length - 1;
    }

    function navigateCandidate(direction) {
        const matches = filtered();

        const index = matches.findIndex(
            s => s.site_id === state.selected
        );

        const target = index + direction;

        if (index < 0 ||
            target < 0 ||
            target >= matches.length) return;

        state.visible = Math.max(
            state.visible,
            target + 1
        );

        const id = matches[target].site_id;

        select(id);

        requestAnimationFrame(() => {
            const row = Array.from(
                $('siteList').querySelectorAll('[data-site]')
            ).find(el => el.dataset.site === id);

            row?.scrollIntoView({
                block: 'nearest',
                behavior: reduced.matches
                    ? 'auto' : 'smooth'
            });
        });
    }

    previous.onclick = () => navigateCandidate(-1);
    next.onclick = () => navigateCandidate(1);

    // 5. Enlargable original evidence imagery.

    const dialog = document.createElement('dialog');

    dialog.id = 'stellarEvidenceViewer';

    dialog.innerHTML = `
        <div class="stellar-viewer-head">
            <div>
                <strong id="stellarViewerTitle"></strong>
                <small>Original satellite observations</small>
            </div>
            <button type="button"
                    id="stellarCloseViewer"
                    class="icon-button"
                    aria-label="Close evidence viewer">×</button>
        </div>

        <div class="stellar-viewer-images">
            <figure>
                <canvas id="stellarLargeBefore"></canvas>
                <figcaption id="stellarLargeBeforeDate"></figcaption>
            </figure>

            <figure>
                <canvas id="stellarLargeAfter"></canvas>
                <figcaption id="stellarLargeAfterDate"></figcaption>
            </figure>
        </div>

        <p class="stellar-viewer-note">
            Display enlargement does not increase
            the original spatial resolution.
            Coloured outlines represent detected candidates,
            not verified building boundaries.
        </p>
    `;

    document.body.appendChild(dialog);

    $('stellarCloseViewer').onclick = () => dialog.close();

    dialog.addEventListener('click', event => {
        if (event.target === dialog) dialog.close();
    });

    function drawEvidenceImage(image, target, site) {
        if (!image.complete || !image.naturalWidth) {
            return;
        }

        const b = candidateBounds(site);

        if (!b) return;

        const size = Math.min(
            image.naturalWidth,
            image.naturalHeight,
            Math.max(140, b.width * 2.8, b.height * 2.8)
        );

        const x = Math.max(
            0, Math.min(
                image.naturalWidth - size,
                b.cx - size / 2
            )
        );

        const y = Math.max(
            0, Math.min(
                image.naturalHeight - size,
                b.cy - size / 2
            )
        );

        target.width = 700;
        target.height = 700;

        const c = target.getContext('2d');

        c.imageSmoothingEnabled = true;
        c.drawImage(
            image, x, y, size, size,
            0, 0, 700, 700
        );

        if (site.path) {
            const scale = 700 / size;

            c.setTransform(
                scale, 0, 0, scale,
                -x * scale, -y * scale
            );

            c.strokeStyle = intelligenceMode
                ? (categories[site.experimental_class]?.[1]
                   || '#efc450')
                : (site.farm_context
                   ? '#49c887' : '#efb452');
            c.lineWidth = 2.5 / scale;
            c.stroke(site.path);

            c.resetTransform();
        }
    }

    function openEvidence() {
        const site = state.byId.get(state.selected);

        if (!site ||
            !state.before.naturalWidth ||
            !state.after.naturalWidth) return;

        $('stellarViewerTitle').textContent =
            site.site_id;

        drawEvidenceImage(
            state.before,
            $('stellarLargeBefore'),
            site
        );

        drawEvidenceImage(
            state.after,
            $('stellarLargeAfter'),
            site
        );

        $('stellarLargeBeforeDate').textContent =
            'Before · ' + $('stellarBeforeDate').textContent;

        $('stellarLargeAfterDate').textContent =
            'After · ' + $('stellarAfterDate').textContent;

        dialog.showModal();
    }

    function enhanceEvidence() {
        const content = $('detailContent');
        const images = content.querySelector(
            '.evidence-images'
        );

        if (!images ||
            content.querySelector('#stellarOpenEvidence')) {
            return;
        }

        const open = document.createElement('button');

        open.id = 'stellarOpenEvidence';
        open.type = 'button';
        open.className = 'stellar-evidence-button';
        open.innerHTML = icon('expand') +
            '<span>Compare evidence images</span>';

        open.onclick = openEvidence;

        images.after(open);
    }

    // 6. Put Display alongside classification chips.

    function compactBottomControls() {
        const layers = controls.querySelector(
            '.stellar-compact-layers'
        );

        const menu = $('stellarDisplayMenu');

        if (!layers || !menu) return;

        let row = controls.querySelector(
            '.stellar-bottom-row'
        );

        if (!row) {
            row = document.createElement('div');
            row.className = 'stellar-bottom-row';
            controls.appendChild(row);
        }

        if (layers.parentElement !== row) {
            row.prepend(layers);
        }

        if (menu.parentElement !== row) {
            row.appendChild(menu);
        }
    }

    function syncWorkspace() {
        syncDates();
        syncNavigation();
        positionDates();
        enhanceEvidence();
        compactBottomControls();
    }

    new MutationObserver(syncWorkspace).observe(
        $('siteList'),
        {childList: true}
    );

    new MutationObserver(syncWorkspace).observe(
        $('detailContent'),
        {childList: true}
    );

    new MutationObserver(compactBottomControls).observe(
        controls,
        {childList: true, subtree: true}
    );

    if (typeof ResizeObserver !== 'undefined') {
        new ResizeObserver(positionDates).observe(canvas);
    }

    window.addEventListener('resize', positionDates);

    document.addEventListener('keydown', event => {
        if (event.key === 'Escape' && !dialog.open) {
            setFullscreen(false);
        }
    });

    const intensity = $('stellarOverlayIntensity');

    if (intensity) {
        intensity.value = 50;

        intensity.dispatchEvent(
            new Event('input')
        );
    }

    syncWorkspace();
    requestAnimationFrame(resize);

})();


/* STELLAR_DIRECT_SWIPE */

(function installDirectSwipe() {
    let pointer = null;

    function updateSwipe(event) {
        const rect = canvas.getBoundingClientRect();

        const ratio = Math.max(0, Math.min(
            1, (event.clientX - rect.left) / rect.width
        ));

        const slider = $('compare');

        slider.value = Math.round(ratio * 100);

        slider.dispatchEvent(
            new Event('input', {bubbles:true})
        );
    }

    canvas.addEventListener('pointerdown', event => {
        const rect = canvas.getBoundingClientRect();

        const x = event.clientX - rect.left;

        const divider = rect.width * state.compare;

        if (Math.abs(x - divider) > 15) return;

        event.preventDefault();
        event.stopImmediatePropagation();

        pointer = event.pointerId;

        canvas.setPointerCapture(pointer);
        canvas.style.cursor = 'ew-resize';

        updateSwipe(event);

    }, true);

    canvas.addEventListener('pointermove', event => {
        if (pointer === event.pointerId) {
            event.preventDefault();
            event.stopImmediatePropagation();

            updateSwipe(event);
            return;
        }

        if (!state.dragging) {
            const rect = canvas.getBoundingClientRect();

            const distance = Math.abs(
                event.clientX - rect.left -
                rect.width * state.compare
            );

            canvas.style.cursor =
                distance <= 15 ? 'ew-resize' : '';
        }

    }, true);

    function finish(event) {
        if (pointer !== event.pointerId) return;

        event.stopImmediatePropagation();

        if (canvas.hasPointerCapture(pointer)) {
            canvas.releasePointerCapture(pointer);
        }

        pointer = null;
        canvas.style.cursor = '';
    }

    canvas.addEventListener('pointerup', finish, true);
    canvas.addEventListener('pointercancel', finish, true);
    canvas.addEventListener('lostpointercapture', event => {
        if (event.pointerId === pointer) {
            pointer = null;
            canvas.style.cursor = '';
        }
    });
})();


/* STELLAR_INSPECTION_REFINED */

(function refineInspection() {

    const content = $('detailContent');

    if (!content) return;

    function update() {
        const site = state.sites.find(
            s => s.site_id === state.selected
        );

        if (!site) return;

        const title = content.querySelector('h2');
        const facts = content.querySelector('.facts');
        const scores = content.querySelector('.v40-evidence');
        const images = content.querySelector('.evidence-images');
        const status = content.querySelector('.status');

        if (!title || !facts || !images) return;

        if (content.querySelector('.stellar-inspection-heading'))
            return;

        // Compact identity and priority.

        const heading = document.createElement('div');
        heading.className = 'stellar-inspection-heading';

        const priority = document.createElement('span');
        priority.textContent = '#' + site.priority_rank;

        const oldPriority =
            content.querySelector(':scope > .eyebrow');

        if (oldPriority) oldPriority.remove();

        title.before(heading);
        heading.append(title, priority);

        // Classification indicator.

        if (status) {
            const color = intelligenceMode
                ? categories[site.experimental_class]?.[1]
                : '#efc450';

            status.style.setProperty(
                '--class-color', color || '#efc450'
            );

            status.classList.add('stellar-inspection-class');

            if (intelligenceMode &&
                site.experimental_class === 'construction_candidate') {
                status.textContent = 'Construction candidate';
            }
        }

        // Move essential geographic information above evidence.

        if (status) status.after(facts);
        else heading.after(facts);

        const values = facts.querySelectorAll('.fact');

        if (values.length >= 2) {
            values[0].querySelector('small').textContent =
                'Detected area';

            const lat = Number(site.lat);
            const lon = Number(site.lon);

            if (site.lat != null &&
                site.lon != null &&
                Number.isFinite(lat) &&
                Number.isFinite(lon)) {

                values[1].querySelector('strong').textContent =
                    Math.abs(lat).toFixed(4) + '° ' +
                    (lat >= 0 ? 'N' : 'S') + ' · ' +
                    Math.abs(lon).toFixed(4) + '° ' +
                    (lon >= 0 ? 'E' : 'W');
            }
        }

        // Evidence is the primary inspection material.

        const evidenceHeading = document.createElement('h3');
        evidenceHeading.className = 'stellar-section-heading';
        evidenceHeading.textContent = 'Satellite evidence';

        images.before(evidenceHeading);

        // Preserve raw model scores and disclaimer.

        if (scores) {
            const wrapper = document.createElement('div');
            wrapper.className = 'stellar-score-chart';

            for (const [name, value, color] of [
                ['Construction', site.construction_score, '#ef695c'],
                ['Agriculture', site.agriculture_score, '#49c887']
            ]) {
                const n = Number(value);

                if (value == null || !Number.isFinite(n)) continue;

                const item = document.createElement('div');
                item.className = 'stellar-score-item';

                const line = document.createElement('div');
                line.className = 'stellar-score-label';

                const label = document.createElement('span');
                label.textContent = name;

                const number = document.createElement('strong');
                number.textContent = n.toFixed(3);

                line.append(label, number);

                const track = document.createElement('div');
                track.className = 'stellar-score-track';

                const fill = document.createElement('div');

                fill.style.width =
                    Math.max(0, Math.min(100, n * 100)) + '%';

                fill.style.background = color;

                track.appendChild(fill);
                item.append(line, track);
                wrapper.appendChild(item);
            }

            const oldScores = scores.querySelector('p');

            if (wrapper.children.length && oldScores) {
                oldScores.replaceWith(wrapper);
            }

            const compare = $('stellarOpenEvidence');

            if (compare) compare.after(scores);
            else images.after(scores);
        }

        // Group supplementary explanations.

        const sections = Array.from(
            content.querySelectorAll('.detail-section')
        );

        const technical = sections.filter(section => {
            const text =
                section.querySelector('h3')?.textContent || '';

            return /Why this site|Observed evidence/i.test(text);
        });

        if (technical.length) {
            const details = document.createElement('details');

            details.className = 'stellar-technical-details';

            const summary = document.createElement('summary');
            summary.textContent = 'Detection methodology';

            details.appendChild(summary);

            technical[0].before(details);

            technical.forEach(section =>
                details.appendChild(section)
            );
        }

        const external = sections.find(section =>
            /External reference/i.test(
                section.querySelector('h3')?.textContent || ''
            )
        );

        if (external) {
            external.classList.add('stellar-external-reference');
        }
    }

    new MutationObserver(update).observe(content, {
        childList: true
    });

    update();

})();


/* STELLAR_INSPECTION_UTILITIES */

(function refineInspectionUtilities() {
    const content = $('detailContent');
    if (!content) return;

    const icons = {
        map: '<path d="M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/>',
        scan: '<path d="M8 3H3v5M16 3h5v5M3 16v5h5M21 16v5h-5"/><circle cx="12" cy="12" r="4"/>',
        records: '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 9h6M9 13h6M9 17h4"/>',
        arrow: '<path d="M7 17 17 7M7 7h10v10"/>',
        info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7h.01"/>'
    };

    function icon(name) {
        return `<svg viewBox="0 0 24 24"
            width="17" height="17"
            fill="none" stroke="currentColor"
            stroke-width="1.6"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true">${icons[name]}</svg>`;
    }

    function update() {
        if (content.querySelector('.stellar-utilities'))
            return;

        const external = content.querySelector(
            '.stellar-external-reference'
        );

        if (!external) return;

        const technical = content.querySelector(
            '.stellar-technical-details'
        );

        const records = content.querySelector(
            '.review-notes'
        );

        const caution = content.querySelector(
            '.caution'
        );

        const group = document.createElement('section');
        group.className = 'stellar-utilities';

        const heading = document.createElement('h3');
        heading.className = 'stellar-utilities-title';
        heading.textContent = 'Additional information';

        group.appendChild(heading);
        external.before(group);

        const link = external.querySelector('a');
        const referenceNote = external.querySelector('p');

        if (link) {
            link.classList.remove('primary-button');
            link.classList.add('stellar-utility-link');


            link.textContent = 'Open in Google Maps ↗';

            group.appendChild(link);
        }

        for (const [element, symbol] of [
            [technical, 'scan'],
            [records, 'records']
        ]) {
            if (!element) continue;

            element.classList.add(
                'stellar-utility-accordion'
            );

            const summary = element.querySelector('summary');

            if (summary) {
                const text = summary.textContent;
                summary.innerHTML =
                    icon(symbol) +
                    '<span></span>';

                summary.querySelector('span').textContent =
                    text;
            }

            group.appendChild(element);
        }

        const note = document.createElement('div');
        note.className = 'stellar-utility-note';

        const copy = document.createElement('div');

        if (caution) {
            const p = document.createElement('p');
            p.textContent = caution.textContent;
            copy.appendChild(p);
            caution.remove();
        }

        if (referenceNote) {
            const p = document.createElement('p');
            p.textContent = referenceNote.textContent;
            copy.appendChild(p);
        }

        note.innerHTML = icon('info');
        note.appendChild(copy);

        if (copy.children.length) group.appendChild(note);

        external.remove();
    }

    new MutationObserver(update).observe(content, {
        childList: true
    });

    update();
})();
