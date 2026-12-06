
(function(){
    window.mountResearchStudio = function(){
        const host = document.getElementById(
            'researchStudioHost'
        );

        if(!host || host.shadowRoot) return;

        const shadow = host.attachShadow({
            mode:'open'
        });

        shadow.innerHTML = "<style>\n*{box-sizing:border-box}:host{display:block;width:100%;margin:0;background:#f5f7f4;color:#20382e;font:15px -apple-system,BlinkMacSystemFont,sans-serif}header{display:flex;justify-content:space-between;padding:20px 5%;background:white;border-bottom:1px solid #dae3da}main{max-width:1450px;margin:auto;padding:25px 4%}h1{font-size:30px;margin:8px 0}small,p{color:#64776b} .pair{display:grid;grid-template-columns:1fr 1fr;gap:16px}.panel{background:white;border:1px solid #dae3da;border-radius:12px;padding:14px}.panel img{width:100%;height: min(48vh,520px);object-fit:contain;background:#17241d;image-rendering:pixelated;border-radius:6px}button{font:inherit;cursor:pointer;border:1px solid #b9cbbb;background:white;color:#20382e;padding:12px;border-radius:8px}button:hover,button.active{background:#245541;color:white}button:disabled{opacity:.4;cursor:default}.choices{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}textarea{width:100%;padding:10px;border:1px solid #b9cbbb;border-radius:8px;font:inherit}.bar{display:flex;gap:10px;align-items:center;justify-content:space-between;margin:12px 0}progress{width:100%;accent-color:#245541}#status{min-height:24px;color:#245541}@media(max-width:700px){.pair{grid-template-columns:1fr}.choices{grid-template-columns:1fr 1fr}}\n\n:host{\n    min-height:calc(100dvh - 76px);\n    isolation:isolate;\n}\n</style><header><strong>STARKSTELLAR / RESEARCH STUDIO</strong><span>Training annotations</span></header><main><small>V3 · HUMAN REFERENCE DATA</small><h1>Review physical changes</h1><p>Classify only visible evidence inside the outlined region. Use uncertain if ambiguous, mixed if multiple changes cannot be separated. Do not infer legality. Detector scores and provenance are hidden to reduce bias.</p><progress id=\"progress\"></progress><div class=\"bar\"><strong id=\"site\"></strong><span id=\"count\"></span><label><input id=\"outline\" type=\"checkbox\" checked> Boundary outline</label></div><div class=\"pair\"><div class=\"panel\"><strong>17 August 2023</strong><img id=\"before\"></div><div class=\"panel\"><strong>16 August 2025</strong><img id=\"after\"></div></div><p>Same display stretch for both dates. Yellow marks candidate boundary, not verified construction. Native imagery is 10 m; zoom cannot add detail.</p><div class=\"panel\"><strong>Observed change</strong><p>Choose one class (keys 1–7). Infrastructure includes roads; construction means visible building/site development.</p><div class=\"choices\" id=\"choices\"></div><p>Optional evidence note</p><textarea id=\"note\" rows=\"2\" placeholder=\"What changed? What makes you uncertain?\"></textarea><div class=\"bar\"><button id=\"prev\">Previous</button><button id=\"next\">Skip / Next</button><button id=\"save\">Save label &amp; next</button></div><div id=\"status\" role=\"status\"></div></div></main>";

let researchSession = localStorage.getItem('starkstellar-research-session');

if (!/^[a-f0-9]{64}$/.test(researchSession || '')) {
    researchSession = Array.from(
        crypto.getRandomValues(new Uint8Array(32)),
        b => b.toString(16).padStart(2, '0')
    ).join('');
    localStorage.setItem('starkstellar-research-session', researchSession);
}

function researchFetch(url, options = {}) {
    return fetch(url, {
        ...options,
        headers: {
            ...(options.headers || {}),
            'X-Research-Session': researchSession
        }
    });
}

const classes=['construction','agriculture','infrastructure','other_change','no_relevant_change','uncertain','mixed'];let i=0,data=null,choice=null,busy=false;const $=id=>shadow.getElementById(id);const status=t=>$('status').textContent=t;
classes.forEach((c,j)=>{const b=document.createElement('button');b.textContent=(j+1)+' · '+c.replaceAll('_',' ');b.onclick=()=>select(c);$('choices').append(b)});function select(c){choice=c;[...$('choices').children].forEach((b,j)=>b.classList.toggle('active',classes[j]===c))}
function imgs(){if(!data)return;const q='?id='+encodeURIComponent(data.id)+'&outline='+($('outline').checked?1:0);$('before').src='/research-studio/image'+q+'&date=0';$('after').src='/research-studio/image'+q+'&date=1'}
async function load(n){if(busy)return;busy=true;try{const r=await researchFetch('/research-studio/item?i='+n);if(!r.ok)throw Error(await r.text());data=await r.json();i=data.index;$('site').textContent=data.id+' · '+Math.round(data.area).toLocaleString()+' m²';$('count').textContent=(i+1)+' / '+data.total+' · '+data.completed+' saved';$('progress').max=data.total;$('progress').value=data.completed;$('note').value=data.note||'';select(data.label||null);imgs();$('prev').disabled=i===0;$('next').disabled=i===data.total-1;status('')}catch(e){status(e.message)}finally{busy=false}}
async function save(){if(busy||!choice)return status('Select a label first.');busy=true;try{const r=await researchFetch('/research-studio/label',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:data.id,label:choice,note:$('note').value})});if(!r.ok)throw Error(await r.text());busy=false;await load(Math.min(i+1,data.total-1));status('Label saved.')}catch(e){status(e.message)}finally{busy=false}}
$('outline').onchange=imgs;$('prev').onclick=()=>load(i-1);$('next').onclick=()=>load(i+1);$('save').onclick=save;document.addEventListener('keydown',e=>{if(!document.getElementById('page-studio').classList.contains('active'))return;const target=e.composedPath()[0];if(target.matches?.('textarea,input,select,[contenteditable=true]')||busy)return;if(/^[1-7]$/.test(e.key))select(classes[+e.key-1]);if(e.key==='Enter'){e.preventDefault();save()}});load(-1);

    };
})();
