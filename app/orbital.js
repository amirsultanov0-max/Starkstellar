(async()=>{
  const get=id=>document.getElementById(id);
  const custom=new URLSearchParams(location.search).get('run');
  const landing=get('orbitalLanding');
  if(!landing)return;
  if(custom && custom!=='pilot'){landing.hidden=true;get('orbitalPilotAnchor').hidden=true;return;}
  const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
  const scroll=id=>get(id)?.scrollIntoView({behavior:reduced?'auto':'smooth',block:'start'});

  get('orbitalExplore').onclick=()=>{
    const button=document.querySelector(
      '.primary-nav [data-page="review"]'
    );
    if(button)button.click();
    window.scrollTo(0,0);
  };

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

  /* STELLAR_DECODE_SYNC */
  const spacecraftAsset = new Image();
  spacecraftAsset.src =
    './assets/cinematic/spacecraft-4k.jpg';

  try {
    await Promise.race([
      spacecraftAsset.decode(),
      new Promise((_, reject) =>
        setTimeout(() => reject(
          new Error('Image loading timeout')
        ), 1800)
      )
    ]);
  } catch(error) {
    console.warn('Intro skipped:', error);
    return;
  }

  if(location.hash &&
     location.hash !== '#overview') return;

  const splash=document.createElement('div');
splash.id='orbital-splash';splash.setAttribute('role','region');splash.setAttribute('aria-label','Starkstellar opening animation');
  splash.innerHTML=`<div id="orbital-space"><div class="stellar-spacecraft-scene" aria-hidden="true"></div></div><div id="orbital-name">STARKSTELLAR</div><div id="orbital-sub">EARTH OBSERVATION &amp; INTELLIGENCE</div><button id="orbital-skip" type="button">Skip intro ↗</button>`;
  document.body.appendChild(splash);document.body.classList.add('orbital-playing');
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
