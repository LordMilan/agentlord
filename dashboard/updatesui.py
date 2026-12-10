"""Settings > About: Updates panel (core/updates.py).

Shows the installed version (VERSION + short sha + date), "Up to date" / "N updates available" with the new commit
subjects (max 15) and a GitHub compare link, and local uncommitted changes. Buttons: primary "Update / install with
Claude" (a worker chat that updates AND finishes / repairs the install), secondary "Check for updates", and folded
under it a plain "Update now (no Claude)" with a confirm. A badge on the Settings rail item, the bottom-bar Settings
tab and the About sub-tab shows when updates exist. Data: GET /api/update (?check=1 = fetch now); actions
update_claude, update_now.
"""

HTML = r"""
      <div class="panel upd" id="updPanel">
        <div class="vhead"><h2>Updates</h2><span class="sp"></span><span class="small" id="updWhen"></span></div>
        <div id="updBody"><p class="small">checking...</p></div>
        <div class="upd-acts">
          <button class="btn primary" id="updClaude" title="Claude pulls the update, reads the changelog, installs what is missing, finishes or repairs the setup, restarts the bots and tells you what changed">Update / install with Claude</button>
          <button class="btn sm" id="updCheck">Check for updates</button>
        </div>
        <p class="small">Also for a fresh install that was never finished, or one that stopped working: Claude checks every setup step and fixes what is missing. Your config, logins and local changes are kept.</p>
        <details class="upd-plain"><summary>Update now (no Claude)</summary>
          <p class="small">Fast-forwards this folder to the latest version and restarts the bots. Your local changes are set aside and put back. It does not install new dependencies or run setup steps: use the button above for that.</p>
          <button class="btn sm warn" id="updNow">Update now</button>
        </details>
      </div>
"""

JS = r"""
/* Settings > About > Updates (core/updates.py; GET /api/update, actions update_claude / update_now) */
const UPD={d:null};
function updBadge(){const n=UPD.d&&UPD.d.ok&&UPD.d.behind?(UPD.d.updates||UPD.d.behind):0, v=n?String(n):'';
  ['b-upd','t-upd','s-upd'].forEach(id=>{const e=$(id);if(e){e.textContent=v;e.title=n?n+' update'+(n===1?'':'s')+' available':'';}});}
function updAgo(t){if(!t)return '';const s=Math.max(0,Date.now()/1000-t);
  return 'checked '+(s<90?'just now':s<5400?Math.round(s/60)+' min ago':s<129600?Math.round(s/3600)+' h ago':Math.round(s/86400)+' days ago');}
function updRender(){const d=UPD.d,b=$('updBody');if(!b)return;
  if(!d){b.innerHTML='<p class="small">Updates are checked by the main computer\'s dashboard.</p>';return;}
  const c=d.current||{}, l=d.latest||{};
  const vn=c.version?'v'+c.version:(c.tag||'');
  let h='<div class="upd-ver"><span class="upd-k">Installed</span>'+(vn?'<b>'+esc(vn)+'</b> ':'')+'<code>'+esc(c.sha||'?')+'</code> <span class="small">'+esc(c.date||'')+'</span></div>';
  if(!d.ok){h+='<div class="upd-st off"><span class="sdot"></span>'+esc(d.msg||"Can't check right now.")+'</div>';}
  else if(d.behind){
    const n=d.updates||d.behind;
    h+='<div class="upd-st new"><span class="sdot run"></span><b>'+n+' update'+(n===1?'':'s')+' available</b>'+
      (l.version&&l.version!==c.version?' <span class="chip run">v'+esc(l.version)+'</span>':'')+' <code>'+esc(l.sha||'')+'</code></div>';
    const cm=d.commits||[];
    if(cm.length)h+='<ul class="upd-list">'+cm.map(x=>'<li><code>'+esc(x.sha)+'</code> '+esc(x.subject)+' <span class="small">'+esc(x.date)+'</span></li>').join('')+'</ul>'+
      (n>cm.length?'<p class="small">and '+(n-cm.length)+' more.</p>':'');
    if(d.compare)h+='<p><a href="'+esc(d.compare)+'" target="_blank" rel="noopener">See all changes on GitHub &rsaquo;</a></p>';
  } else h+='<div class="upd-st ok"><span class="sdot run"></span><b>Up to date</b> <span class="small">(latest on '+esc(d.base||'main')+')</span></div>';
  if(d.ok&&d.ahead)h+='<p class="small">This copy also has '+d.ahead+' commit'+(d.ahead===1?'':'s')+' of its own: Claude rebases them onto the update.</p>';
  if(d.changes&&d.changes.length)h+='<div class="upd-dirty"><b>Local changes</b> in '+d.changes.length+' file'+(d.changes.length===1?'':'s')+
    ' (<span title="'+esc(d.changes.join('\n'))+'">'+esc(d.changes.slice(0,4).join(', '))+(d.changes.length>4?', ...':'')+'</span>). Claude keeps them when it updates.</div>';
  b.innerHTML=h; $('updWhen').textContent=updAgo(d.checked);
  const nb=$('updNow'); if(nb)nb.disabled=!(d.ok&&d.behind);
  updBadge();}
async function updLoad(force){
  try{const r=await fetch(api('/api/update'+(force?'?check=1':'')),{headers:{'X-Dash':'1'}});UPD.d=r.ok?await r.json():null;}
  catch(e){UPD.d={ok:false,msg:"Can't check right now: the dashboard did not answer."};}
  updRender();}
document.addEventListener('click',async e=>{
  if(e.target.closest('#updCheck')){const b=e.target.closest('#updCheck');b.disabled=true;const t=b.textContent;b.textContent='Checking…';
    await updLoad(true);b.disabled=false;b.textContent=t;toast((UPD.d&&UPD.d.msg)||'checked');return;}
  if(e.target.closest('#updClaude')){const b=e.target.closest('#updClaude');b.disabled=true;
    try{const j=await post({action:'update_claude',origin:location.origin});
      if(j.ok&&j.name){toast('Started');chatOpen(j.name,j.host||'',{starting:true});}else toast(j.msg||'Could not start');}
    catch(x){toast(''+x);} b.disabled=false;return;}
  if(e.target.closest('#updNow')){const d=UPD.d||{};
    if(!confirm('Update now without Claude?\n\nPulls '+(d.updates||d.behind||0)+' update(s) and restarts the bots (the dashboard is back in a few seconds). Local changes are set aside and put back. New dependencies or setup steps are NOT done: use "Update / install with Claude" for those.'))return;
    const b=e.target.closest('#updNow');b.disabled=true;
    try{const j=await post({action:'update_now'});toast(j.msg||(j.ok?'Updated':'failed'));
      if(j.ok&&/Restarting/.test(j.msg||''))setTimeout(()=>location.reload(),8000);else updLoad(false);}
    catch(x){toast(''+x);} return;}
});
setTimeout(()=>updLoad(false),1500);
setInterval(()=>updLoad(false),3600*1000);
"""

CSS = r"""
.upd-ver{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap;margin:4px 0 8px}
.upd-k{font-size:11px;text-transform:uppercase;letter-spacing:.05em;opacity:.7}
.upd-st{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:6px 0}
.upd-st.off{opacity:.85}
.upd-list{margin:6px 0 8px;padding-left:18px;font-size:13px;max-height:320px;overflow:auto}
.upd-list li{margin:3px 0;line-height:1.35}
.upd-list code{font-size:11.5px;opacity:.75}
.upd-dirty{margin:8px 0;padding:8px 10px;border-radius:8px;border:1px dashed var(--border);font-size:13px}
.upd-acts{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:12px 0 6px}
.upd-plain{margin-top:8px}
.upd-plain summary{cursor:pointer;font-size:13px;opacity:.85}
.upd-plain p{margin:6px 0}
.subtabs [data-sub] .badge{margin-left:6px;font-size:10.5px;padding:0 6px}
#b-upd,#t-upd,#s-upd{background:var(--accent);color:#fff}
"""
