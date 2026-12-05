(()=>{
  const get=id=>document.getElementById(id);
  const custom=new URLSearchParams(location.search).get('run');
  const landing=get('orbitalLanding');
  if(!landing)return;
  if(custom && custom!=='pilot'){landing.hidden=true;get('orbitalPilotAnchor').hidden=true;return;}
  const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
  const scroll=id=>get(id)?.scrollIntoView({behavior:reduced?'auto':'smooth',block:'start'});
  get('orbitalExplore').onclick=()=>scroll('orbitalPilotAnchor');
  get('orbitalMethod').onclick=()=>{const button=document.querySelector('.primary-nav [data-page="results"]');if(button)button.click();else location.hash='results';window.scrollTo(0,0);};
  const swipe=get('orbitalSwipe'), comparison=get('orbitalComparison');
  function update(){comparison.style.setProperty('--split',swipe.value+'%');}
  swipe.addEventListener('input',update);
  let dragging=false;
  function position(e){const rect=comparison.getBoundingClientRect();swipe.value=Math.max(0,Math.min(100,Math.round(100*(e.clientX-rect.left)/rect.width)));update();}
  swipe.addEventListener('pointerdown',e=>{e.preventDefault();swipe.focus();dragging=true;swipe.setPointerCapture(e.pointerId);position(e);});
  swipe.addEventListener('pointermove',e=>{if(dragging)position(e);});
  for(const event of ['pointerup','pointercancel','lostpointercapture'])swipe.addEventListener(event,()=>dragging=false);
  const count=get('overviewCount');if(count){const sync=()=>get('orbitalCount').textContent=count.textContent;sync();new MutationObserver(sync).observe(count,{childList:true,subtree:true,characterData:true});}
  if(reduced || (location.hash && location.hash!=='#overview'))return;
  try{if(sessionStorage.getItem('starkstellar-orbital-v1'))return;sessionStorage.setItem('starkstellar-orbital-v1','1');}catch(e){}
  const target=document.querySelector('.brand strong');if(!target || typeof target.animate!=='function')return;
  const splash=document.createElement('div');splash.id='orbital-splash';splash.setAttribute('role','region');splash.setAttribute('aria-label','Starkstellar opening animation');
  splash.innerHTML=`<div id="orbital-space"><svg viewBox="0 0 1000 650" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><defs><radialGradient id="orbital-metal" cx="35%" cy="25%"><stop stop-color="#aebdc6"/><stop offset=".55" stop-color="#43545f"/><stop offset="1" stop-color="#101a22"/></radialGradient><linearGradient id="orbital-side"><stop stop-color="#202d36"/><stop offset=".52" stop-color="#85949f"/><stop offset="1" stop-color="#1b252f"/></linearGradient><pattern id="orbital-solar" width="18" height="12" patternUnits="userSpaceOnUse"><rect width="18" height="12" fill="#172c3e" stroke="#6b8191" stroke-width=".6"/></pattern></defs><g id="orbital-stars"/><g id="orbital-flight"><g transform="translate(500 315) rotate(23)"><path d="M-135-22L-440-58L-440-5L-135 22Z M135-12L440 18L440 70L135 36Z" fill="url(#orbital-solar)" stroke="#99acb5" stroke-width="2"/><ellipse cx="32" cy="-14" rx="154" ry="145" fill="url(#orbital-side)" stroke="#a2aeb4"/><g id="orbital-ribs"/><circle r="143" fill="url(#orbital-metal)" stroke="#a9b7c0" stroke-width="2"/><circle r="124" fill="none" stroke="#15232c" stroke-width="12"/><circle r="106" fill="none" stroke="#788b95" stroke-width="2"/><circle r="84" fill="#263640" stroke="#84949e" stroke-width="4"/><circle r="65" fill="url(#orbital-metal)" stroke="#1e2a32" stroke-width="6"/><g id="orbital-panels"/><circle r="35" fill="#17242d" stroke="#788b96" stroke-width="3"/><circle r="20" fill="#354a56"/><circle r="9" fill="#0b151c" stroke="#607b89"/></g></g></svg></div><div id="orbital-name">STARKSTELLAR</div><div id="orbital-sub">EARTH OBSERVATION &amp; INTELLIGENCE</div><button id="orbital-skip" type="button">Skip intro ↗</button>`;
  document.body.appendChild(splash);document.body.classList.add('orbital-playing');
  const ns='http://www.w3.org/2000/svg';function add(id,tag,attrs){const el=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))el.setAttribute(k,v);get(id).appendChild(el);}
  for(let i=0;i<230;i++)add('orbital-stars','circle',{cx:i*137.31%1000,cy:i*71.27%650,r:.35+(i%5)*.21,fill:'#e4ecef',opacity:.15+(i%7)*.1});
  for(let i=0;i<32;i++){const a=i*Math.PI/16,c=Math.cos(a),s=Math.sin(a);add('orbital-panels','path',{d:`M${c*70} ${s*70}L${c*139} ${s*139}`,stroke:'#a2b0b7','stroke-width':1});add('orbital-ribs','path',{d:`M${c*143} ${s*143}l32 -14`,stroke:'#b1bec5','stroke-width':3});}
  let done=false;function finish(){if(done)return;done=true;splash.remove();document.body.classList.remove('orbital-playing');document.removeEventListener('keydown',key);}
  function key(e){if(e.key==='Escape')finish();}document.addEventListener('keydown',key);get('orbital-skip').onclick=finish;
  // Actual shared-element handoff: measure the live navigation text, not a fixed coordinate.
  setTimeout(()=>{if(done)return;try{
    const name=get('orbital-name'), from=name.getBoundingClientRect(), to=target.getBoundingClientRect();
    const computed=getComputedStyle(target);name.style.animation='none';name.style.opacity='1';name.style.left=from.left+'px';name.style.top=from.top+'px';name.style.transform='none';name.style.transformOrigin='top left';name.style.textShadow='none';
    get('orbital-space').animate([{opacity:1},{opacity:0}],{duration:1400,fill:'forwards',easing:'ease-in-out'});get('orbital-sub').animate([{opacity:1},{opacity:0}],{duration:400,fill:'forwards'});
    const sx=to.width/from.width,sy=to.height/from.height;
    const flight=name.animate([{transform:'translate(0,0) scale(1)',color:'#fff',opacity:1},{offset:.85,transform:`translate(${to.left-from.left}px,${to.top-from.top}px) scale(${sx},${sy})`,color:computed.color,opacity:1},{transform:`translate(${to.left-from.left}px,${to.top-from.top}px) scale(${sx},${sy})`,color:computed.color,opacity:0}],{duration:1650,easing:'cubic-bezier(.45,.02,.2,1)',fill:'forwards'});
    flight.finished.then(finish,finish);
  }catch(e){console.warn('Intro handoff:',e);finish();}},2900);
  setTimeout(finish,5400);
})();
