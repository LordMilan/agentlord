"""Settings > Safety: worker permission mode, bubblewrap sandbox + folder lists, hard limits, gates.

Injected by ui.page(): HTML into <div class="subp" data-sub="safety">, JS + CSS next to the others.
Data: GET /api/safety (core/safety.py view()); actions safety_set / safety_test / safety_gate.
"""

HTML = r"""
      <p class="desc">How workers run. <b>Applies to workers started after you save</b>; running ones keep what they started with (hard limits are read live by the guard). Saved on both computers. Defaults: workers <b>ask permission</b> (teammates and the remote machine in Ask mode, your own sessions in Accept edits), no sandbox, no limits.</p>
      <div class="panel sf-ai ask-claude">
        <div class="vhead"><h2>Tell Claude what you want</h2></div>
        <p class="desc">Describe it in plain words; Claude asks anything unclear, sets the profiles up, tests the sandbox and shows you the result before you rely on it.</p>
        <textarea id="sfAiText" rows="3" maxlength="4000" placeholder="e.g. Teammates' workers should only see ~/work, never ~/.secrets or my SSH keys, must ask before any change, and can never run terraform destroy or delete storage buckets."></textarea>
        <div class="row" style="gap:6px;margin-top:8px"><button class="btn primary sm" id="sfAiGo">Set it up with Claude</button><span class="small">opens as a chat; nothing changes until Claude saves it here</span></div>
      </div>
      <div id="sfList"><div class="cdesc">loading...</div></div>
      <div class="panel" id="sfGateP">
        <div class="vhead"><h2>Open the limits for one session</h2></div>
        <p class="desc">Lets one worker through its hard limits for its profile's gate minutes (this computer only). Only this dashboard can open a gate; a worker that tries to touch it is blocked.</p>
        <div class="row" style="gap:6px"><input id="sfGateName" placeholder="ORDER-1234" maxlength="64" style="max-width:220px" aria-label="Session name"><button class="btn warn sm" id="sfGateOpen">Open limits</button><button class="btn ghost sm" id="sfGateClose">Close</button></div>
        <div class="small" id="sfGates" style="margin-top:6px"></div>
      </div>
"""

JS = r"""
/* Claude-first: "write what you want and Claude configures it" (a worker that interviews you, then saves through
   the dashboard's own safety_set action so both computers get it) */
document.addEventListener('click',async e=>{const b=e.target.closest('#sfAiGo');if(!b)return;
  const t=($('sfAiText').value||'').trim(); if(!t){toast('Describe what you want first');$('sfAiText').focus();return;}
  b.disabled=true; const o=location.origin;
  const text='Configure worker safety on this dashboard (Settings > Safety) for me. What I want:\n\n'+t+'\n\n'+
   'How: read the current settings with `curl -s -H "X-Dash: 1" '+o+'/api/safety` and the design in core/safety.py of the dashboard\'s repo folder '+
   '(profiles owner / teammate / remote; permission bypass|acceptEdits|default|plan; sandbox on/off; folders rw/ro/hidden; limits [{pattern, reason, kind command|path}]; gate_minutes). '+
   'If anything is unclear (which profile, which folders, how strict), ask me with the AskUserQuestion tool (arrow-key options, short descriptions). '+
   'Then show me the exact change (a short table per profile) and save it ONLY through the dashboard so both computers get it: '+
   'POST '+o+'/api/action with header "X-Dash: 1" and JSON {"action":"safety_set","profile":"<name>","data":{...full profile...}}. '+
   'Then run the sandbox test ({"action":"safety_test","profile":"<name>"}) and check each hard limit regex against 2 sample commands that must be blocked and 2 that must pass. '+
   'Warn me about anything risky (e.g. a key file inside a read-write folder, secrets in the environment). Never print secret values. Finish with a 3-line summary.';
  try{const j=await post({action:'worker_request',label:'Safety setup',text});
    if(j.ok&&j.name){toast('Started');$('sfAiText').value='';chatOpen(j.name,j.host||'',{starting:true});}else toast(j.msg||'Could not start');}
  catch(x){toast(''+x);} b.disabled=false;});

/* Settings > Safety (core/safety.py; GET /api/safety, actions safety_set / safety_test / safety_gate) */
const SF={d:null,lim:{},rep:{}};
const SF_INFO={owner:['Owner','Your own tasks: New task, Continue, scheduled tasks and your Telegram sessions.'],
  teammate:['Teammates','Workers started from a teammate\'s ask (Google Chat, Teams).'],
  remote:['Remote machine','Workers on the remote machine (Settings > Connections). Stored only for now: enforcement there comes later.']};
const SF_MODES={bypass:'Bypass: every permission prompt skipped (--dangerously-skip-permissions)',acceptEdits:'Accept edits: file edits allowed, commands ask',
  default:'Ask: every risky action asks (the question shows in the chat)',plan:'Plan: read-only planning, no changes'};
async function safetyLoad(){
  try{const r=await fetch(api('/api/safety'),{headers:{'X-Dash':'1'}});SF.d=await r.json();}
  catch(e){$('sfList').innerHTML='<div class="small">could not load the safety settings</div>';return;}
  if(SF.d.error){$('sfList').innerHTML='<div class="small">'+esc(SF.d.error)+'</div>';return;}
  for(const n in SF.d.profiles)SF.lim[n]=JSON.parse(JSON.stringify(SF.d.profiles[n].limits||[]));
  safetyRender();
}
function sfLimRows(n){const L=SF.lim[n]||[];
  if(!L.length)return '<div class="small sf-none">No hard limits.</div>';
  return L.map((r,i)=>'<div class="sf-lim" data-sf-p="'+n+'" data-i="'+i+'">'+
    '<input class="sf-pat" value="'+esc(r.pattern)+'" placeholder="regex, e.g. \\bterraform\\s+destroy\\b" aria-label="Pattern" spellcheck="false">'+
    '<input class="sf-why" value="'+esc(r.reason)+'" placeholder="reason shown to Claude" aria-label="Reason">'+
    '<select class="sf-kind" aria-label="Matches"><option value="command"'+(r.kind!=='path'?' selected':'')+'>Bash command</option><option value="path"'+(r.kind==='path'?' selected':'')+'>file path (Write/Edit)</option></select>'+
    '<button class="btn ghost sm" data-sf-limdel="'+n+'" data-i="'+i+'" title="Remove this limit">&times;</button></div>').join('');}
function safetyRender(){
  const d=SF.d, bw=d.bwrap;
  $('sfList').innerHTML=['owner','teammate','remote'].map(n=>{const p=d.profiles[n],inf=SF_INFO[n],f=p.folders||{};
    const ta=(k,lab,hint)=>'<label class="sf-ta"><span><b>'+lab+'</b> <span class="small">'+hint+'</span></span><textarea rows="4" data-sf-f="'+k+'" spellcheck="false" placeholder="one path per line, ~/ allowed">'+esc((f[k]||[]).join('\n'))+'</textarea></label>';
    return '<div class="panel sf-card" data-sf="'+n+'">'+
      '<div class="vhead"><h2>'+esc(inf[0])+'</h2><span class="sp"></span><span class="pill" title="current saved setting"><span class="dot" style="background:'+(p.permission==='bypass'&&!p.sandbox?'var(--bad,#e5534b)':'var(--ok,#3fb950)')+'"></span>'+esc((d.summary||{})[n]||n)+'</span></div>'+
      '<p class="desc">'+esc(inf[1])+'</p>'+
      '<div class="sf-sec"><h3>Permission mode</h3><div class="sf-modes" role="radiogroup" aria-label="Permission mode for '+esc(inf[0])+'">'+
        d.modes.map(m=>'<label><input type="radio" name="sfm-'+n+'" value="'+m+'"'+(p.permission===m?' checked':'')+'> '+esc(SF_MODES[m]||m)+'</label>').join('')+'</div>'+
        '<div class="sf-warn" data-sf-warn'+(p.permission==='bypass'?'':' hidden')+'>Bypass: this worker never asks. It can run any command and change any file you can'+(p.sandbox?', inside its sandbox.':'. Only the sandbox and hard limits below stop it.')+'</div></div>'+
      '<div class="sf-sec"><h3>Sandbox (bubblewrap)</h3>'+
        '<label class="row" style="gap:8px"><input type="checkbox" data-sf-sb'+(p.sandbox?' checked':'')+'> <span>On: the whole disk read-only, your home hidden, only the folders below bound back; network kept; own process list; ends with its tmux pane.</span></label>'+
        (bw?'':'<div class="sf-warn">bubblewrap (bwrap) is not installed on this computer: with the sandbox on, workers here will not start.</div>')+
        '<p class="small">Always inside: the worker\'s start folder and Claude config folder (read-write), the bot\'s orders/ and run/ (read-write), ~/.local, ~/bin, ~/.nvm, ~/.gitconfig and the bot\'s core/scripts/config (read-only).</p>'+
        '<div class="sf-tas">'+ta('rw','Read-write','work folders')+ta('ro','Read-only','configs, tools')+ta('hidden','Hidden','never visible')+'</div>'+
        '<div class="row" style="gap:6px;margin-top:6px"><button class="btn ghost sm" data-sf-sugg="'+n+'">Use suggested folders</button><button class="btn sm" data-sf-test="'+n+'">Test sandbox</button></div>'+
        '<pre class="log sf-rep" data-sf-rep'+(SF.rep[n]?'':' hidden')+'>'+esc(SF.rep[n]||'')+'</pre></div>'+
      '<div class="sf-sec"><h3>Hard limits</h3><p class="small">Regex rules (case-insensitive) checked before every Bash command / file write, even in bypass mode. A match blocks it and the reason goes back to Claude.</p>'+
        '<div data-sf-lims="'+n+'">'+sfLimRows(n)+'</div>'+
        '<div class="row" style="gap:6px;margin-top:6px"><button class="btn ghost sm" data-sf-limadd="'+n+'">+ Add limit</button><button class="btn ghost sm" data-sf-limsugg="'+n+'">Add suggested limits</button>'+
        '<span class="sp"></span><label class="small">Gate opens for <input type="number" min="1" max="1440" data-sf-gate value="'+(+p.gate_minutes||30)+'" style="width:70px"> min</label></div></div>'+
      '<div class="row sf-act"><button class="btn primary" data-sf-save="'+n+'">Save</button><button class="btn ghost sm" data-sf-reset="'+n+'">Reset to defaults</button><span class="small" data-sf-msg></span></div>'+
      '</div>';}).join('');
  const g=d.gates||{}, gn=Object.keys(g);
  $('sfGates').innerHTML=gn.length?'Gates: '+gn.map(k=>esc(k)+' ('+Math.floor(g[k]/60)+' min ago)').join(', '):'No gate open.';
}
function sfSync(n){/* read the limit rows of a card into SF.lim before re-rendering them */
  const c=document.querySelector('.sf-card[data-sf="'+n+'"]');if(!c)return;
  SF.lim[n]=[...c.querySelectorAll('.sf-lim')].map(r=>({pattern:r.querySelector('.sf-pat').value,reason:r.querySelector('.sf-why').value,kind:r.querySelector('.sf-kind').value}));}
function sfCollect(n){const c=document.querySelector('.sf-card[data-sf="'+n+'"]');sfSync(n);
  const lines=k=>c.querySelector('[data-sf-f="'+k+'"]').value.split('\n').map(s=>s.trim()).filter(Boolean);
  const m=c.querySelector('input[name="sfm-'+n+'"]:checked');
  return {permission:m?m.value:'default',sandbox:c.querySelector('[data-sf-sb]').checked,
    folders:{rw:lines('rw'),ro:lines('ro'),hidden:lines('hidden')},
    limits:SF.lim[n].filter(r=>r.pattern.trim()),gate_minutes:+c.querySelector('[data-sf-gate]').value||30};}
function sfRedrawLims(n){const c=document.querySelector('.sf-card[data-sf="'+n+'"]');c.querySelector('[data-sf-lims]').innerHTML=sfLimRows(n);}
document.addEventListener('change',ev=>{const c=ev.target.closest('.sf-card');if(!c)return;
  if(ev.target.name&&ev.target.name.startsWith('sfm-')||ev.target.matches('[data-sf-sb]')){
    const w=c.querySelector('[data-sf-warn]'),m=c.querySelector('input[name^="sfm-"]:checked');if(w)w.hidden=!(m&&m.value==='bypass');}});
document.addEventListener('click',async ev=>{
  const t=ev.target.closest('[data-sf-save],[data-sf-reset],[data-sf-test],[data-sf-sugg],[data-sf-limadd],[data-sf-limdel],[data-sf-limsugg],#sfGateOpen,#sfGateClose');
  if(!t)return;
  if(t.id==='sfGateOpen'||t.id==='sfGateClose'){const nm=$('sfGateName').value.trim();if(!nm){toast('Session name first');return;}
    if(t.id==='sfGateOpen'&&!confirm('Open the hard limits for '+nm+'? It can then run anything its permission mode allows, for its profile\'s gate minutes.'))return;
    const j=await post({action:'safety_gate',name:nm,close:t.id==='sfGateClose'?1:0});toast(j.msg||(j.ok?'done':'failed'));safetyLoad();return;}
  const n=t.dataset.sfSave||t.dataset.sfReset||t.dataset.sfTest||t.dataset.sfSugg||t.dataset.sfLimadd||t.dataset.sfLimdel||t.dataset.sfLimsugg;
  const c=document.querySelector('.sf-card[data-sf="'+n+'"]'), msg=c&&c.querySelector('[data-sf-msg]');
  if(t.dataset.sfLimadd){sfSync(n);SF.lim[n].push({pattern:'',reason:'',kind:'command'});sfRedrawLims(n);return;}
  if(t.dataset.sfLimdel){sfSync(n);SF.lim[n].splice(+t.dataset.i,1);sfRedrawLims(n);return;}
  if(t.dataset.sfLimsugg){sfSync(n);const have=new Set(SF.lim[n].map(r=>r.pattern));(SF.d.suggested_limits||[]).forEach(r=>{if(!have.has(r.pattern))SF.lim[n].push(Object.assign({},r));});sfRedrawLims(n);return;}
  if(t.dataset.sfSugg){const s=(SF.d.suggested||{})[n]||{};['rw','ro','hidden'].forEach(k=>{c.querySelector('[data-sf-f="'+k+'"]').value=(s[k]||[]).join('\n');});toast('Suggested folders filled in: check them, then Save');return;}
  if(t.dataset.sfTest){const pre=c.querySelector('[data-sf-rep]');pre.hidden=false;pre.textContent='running...';
    const j=await post({action:'safety_test',profile:n,data:sfCollect(n)});SF.rep[n]=j.msg||(j.ok?'ok':'failed');pre.textContent=SF.rep[n];return;}
  if(t.dataset.sfReset){if(!confirm('Reset '+SF_INFO[n][0]+' to the defaults ('+(((SF.d.defaults||{})[n]||{}).permission||'default')+', no sandbox, no limits)?'))return;
    const j=await post({action:'safety_set',profile:n,reset:1});toast(j.ok?'Reset':(j.msg||'failed'));if(j.ok)safetyLoad();else if(msg)msg.textContent=j.msg||'';return;}
  if(t.dataset.sfSave){const data=sfCollect(n);
    if(data.permission==='bypass'&&!data.sandbox&&n!=='owner'&&!confirm('Bypass without a sandbox: '+SF_INFO[n][0]+' workers can do anything you can. Save anyway?'))return;
    const j=await post({action:'safety_set',profile:n,data});if(msg)msg.textContent=j.ok?'':(j.msg||'failed');toast(j.ok?'Saved':(j.msg||'failed'));if(j.ok)safetyLoad();}
});
"""

CSS = r"""
/* Claude-first boxes ("Tell Claude what you want"): highlighted on every settings page that has one */
.ask-claude{border:1px solid color-mix(in srgb,var(--accent) 55%,transparent)!important;background:color-mix(in srgb,var(--accent) 8%,var(--surface))!important}
.ask-claude h2{color:var(--accent)}
.sf-ai textarea{width:100%;box-sizing:border-box;font:inherit;font-size:14px;padding:8px 10px;border-radius:8px;border:1px solid var(--border);background:var(--surface);color:var(--text);resize:vertical}

.sf-card{margin:12px 0}
.sf-card h3{margin:12px 0 6px;font-size:13px;text-transform:uppercase;letter-spacing:.04em;opacity:.8}
.sf-sec{border-top:1px solid var(--line,rgba(127,127,127,.2));padding-top:4px;margin-top:8px}
.sf-modes{display:grid;gap:4px}.sf-modes label{display:flex;gap:8px;align-items:center;cursor:pointer}
.sf-warn{color:var(--bad,#e5534b);font-weight:600;margin:6px 0;font-size:13px}
.sf-tas{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:8px}
.sf-ta{display:grid;gap:4px}.sf-ta textarea{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12px;width:100%;box-sizing:border-box;min-width:0}
.sf-lim{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1.4fr) auto auto;gap:6px;margin:4px 0;align-items:center}
.sf-lim input{min-width:0;font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12px}.sf-lim .sf-why{font-family:inherit}
.sf-rep{max-height:360px;overflow:auto;white-space:pre-wrap;font-size:12px}
.sf-act{gap:8px;margin-top:12px;align-items:center}
@media (max-width:759px){.sf-lim{grid-template-columns:1fr auto}.sf-lim .sf-why,.sf-lim .sf-kind{grid-column:1/2}}
"""
