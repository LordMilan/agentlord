"""Settings > Projects: where workers start (the workdir map, core/workdirs.py, config/workdirs.json).

Shows who -> folder -> Claude config folder with badges (has CLAUDE.md / memory / N past sessions), the config
folders and their login state, and the page's "Configure with Claude" box (dashboard/claudecfg.py PAGES["workdirs"]).
Manual edit is minimal on purpose: Remove a route. Data: GET /api/workdirs; action workdir_remove {index}.
"""

HTML = r"""
      <p class="desc">Where each worker starts. In your real project folder, with the Claude config folder you normally use, a worker gets that project's <b>CLAUDE.md</b>, its <b>memory</b> and its <b>earlier sessions</b> (resume / continue work there). Only new workers use a change; running ones keep their folder. This computer only.</p>
      <div id="wdList"><div class="cdesc">loading...</div></div>
"""

JS = r"""
/* Settings > Projects: the workdir map (core/workdirs.py; GET /api/workdirs, action workdir_remove) */
const WD={d:null};
function wdHome(p){p=p||'';const h=(WD.d&&WD.d.home)||'';return h&&(p===h||p.startsWith(h+'/'))?'~'+p.slice(h.length):p;}
function wdBadges(r){const b=[];
  if(!r.exists)b.push('<span class="chip bad">folder missing</span>');
  if(r.agentlord)b.push('<span class="chip idle" title="This is the AgentLord folder itself">AgentLord folder</span>');
  b.push(r.claude_md&&r.claude_md.length?'<span class="chip run" title="'+esc(r.claude_md.join(', '))+'">CLAUDE.md</span>':'<span class="chip">no CLAUDE.md</span>');
  b.push(r.memory?'<span class="chip run">memory · '+r.memory+'</span>':'<span class="chip">no memory</span>');
  b.push(r.sessions?'<span class="chip run" title="past sessions in '+esc(wdHome(r.config_used))+'">'+r.sessions+' past session'+(r.sessions===1?'':'s')+'</span>':'<span class="chip">no past sessions</span>');
  return b.join(' ');}
function wdLogin(dir){const c=(WD.d.config_dirs||[]).find(x=>x.dir===dir);if(!c)return '';
  return c.logged_in?'<span class="chip run">logged in</span>':'<span class="chip bad" title="'+esc(c.how||'')+'">not logged in</span>';}
function wdRow(r,i){const cfg=r.config_dir||r.config_used;
  return '<tr'+(r.fallback?' class="wd-fb"':'')+'><td><b>'+esc(r.label||'')+'</b>'+(r.label?'<div class="small">':'<div>')+esc(r.who)+(r.fallback?' <span class="small">(not set: workspace folder)</span>':'')+'</div></td>'+
    '<td><code>'+esc(wdHome(r.cwd))+'</code></td>'+
    '<td><code>'+esc(wdHome(cfg))+'</code>'+(r.config_dir?'':' <span class="small">(default)</span>')+' '+wdLogin(cfg)+'</td>'+
    '<td class="wd-b">'+wdBadges(r)+'</td>'+
    '<td>'+(i===null?'':'<button class="btn ghost sm" data-wd-del="'+i+'">Remove</button>')+'</td></tr>';}
async function workdirsLoad(){
  try{const r=await fetch(api('/api/workdirs'),{headers:{'X-Dash':'1'}});WD.d=await r.json();}
  catch(e){$('wdList').innerHTML='<div class="small">could not load the workdir map</div>';return;}
  if(WD.d.error){$('wdList').innerHTML='<div class="small">'+esc(WD.d.error)+'</div>';return;}
  const d=WD.d;
  let h='<div class="panel"><div class="vhead"><h2>Who starts where</h2></div>';
  if(!d.configured)h+='<p class="desc">Nothing set yet: every worker starts in its workspace folder. Tell Claude above where your projects are.</p>';
  h+='<div class="wd-tw"><table class="wd-t"><thead><tr><th>Who</th><th>Folder</th><th>Claude config folder</th><th>What Claude knows there</th><th></th></tr></thead><tbody>'+
    (d.routes||[]).map((r,i)=>wdRow(r,i)).join('')+wdRow(d.default,null)+'</tbody></table></div>'+
    '<p class="small">Matching order: person, space, keyword, group (work = Google Chat, client = Teams, me = your own tasks), then everyone else. File: <code>'+esc(d.file)+'</code>.</p></div>';
  h+='<div class="panel"><div class="vhead"><h2>Claude config folders on this computer</h2></div><div class="wd-dirs">'+
    (d.config_dirs||[]).map(c=>'<div><code>'+esc(wdHome(c.dir))+'</code> '+(c.logged_in?'<span class="chip run">logged in</span>':'<span class="chip bad">not logged in</span>')+'</div>').join('')+
    '</div><p class="small">A worker only starts with a folder that is logged in; otherwise Needs you shows which one to log in.</p></div>';
  $('wdList').innerHTML=h;
}
document.addEventListener('click',async e=>{
  const b=e.target.closest('[data-wd-del]');if(!b)return;
  const r=(WD.d.routes||[])[+b.dataset.wdDel];if(!r)return;
  if(!confirm('Remove the route '+(r.label||r.who)+' -> '+wdHome(r.cwd)+'? New workers for it then start in the default folder.'))return;
  const j=await post({action:'workdir_remove',index:+b.dataset.wdDel});toast(j.msg||(j.ok?'Removed':'failed'));workdirsLoad();
});
"""

CSS = r"""
.wd-tw{overflow-x:auto}
.wd-t{width:100%;border-collapse:collapse;font-size:13px}
.wd-t th{text-align:left;font-size:11px;text-transform:uppercase;letter-spacing:.04em;opacity:.7;padding:6px 8px;border-bottom:1px solid var(--border)}
.wd-t td{padding:8px;border-bottom:1px solid var(--line,rgba(127,127,127,.15));vertical-align:top}
.wd-t code{font-size:12px;word-break:break-all}
.wd-b .chip{margin:0 4px 4px 0}
.wd-fb td{opacity:.85}
.wd-dirs{display:grid;gap:6px}
@media (max-width:759px){.wd-t thead{display:none}.wd-t tr{display:block;border-bottom:1px solid var(--border);padding:6px 0}.wd-t td{display:block;border:0;padding:3px 4px}}
"""
