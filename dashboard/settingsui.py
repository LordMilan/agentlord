"""Settings layout + read-only visuals.

- nav_html(): two-level navigation built from claudecfg.ORDER (Connections / Workers / System / You / About). Desktop:
  a sticky column with group headings next to the rail; phone: a sticky row of group chips + the open group's pages
  (wrapping, never sideways). Page ids (data-sub) are unchanged, so old #hashes keep working.
- Access matrix (People & spaces, Groups & access): person -> workspace, DM watched, replies, permission switches
  (core/perms.py), how their worker runs (safety profile / permission mode) and what it can reach (groups.py access).
  Read only; built in the browser from GET /api/groups, /api/perms and /api/safety (all existing, X-Dash).
- Group cards on the Groups overview, a Safety summary table above the folded profile forms.
No secret value is ever shown (the APIs do not return any).
"""
import html

import claudecfg

LABELS = {"conn": "Chat apps", "replies": "People & spaces", "workdirs": "Projects", "safety": "Safety",
          "groups": "Groups & access", "sched": "Scheduled", "know": "Knowledge", "stats": "Stats",
          "bots": "Bots & services", "lease": "Active computer", "logs": "Logs", "keys": "Look & keys",
          "notif": "Notifications", "about": "About"}
GROUP_ICON = {"Connections": "&#128279;", "Workers": "&#129302;", "System": "&#9881;&#65039;", "You": "&#128100;",
              "About": "&#8505;&#65039;"}


def nav_html():
    out = ['<nav class="setnav" aria-label="Settings sections">']
    for g, subs in claudecfg.ORDER:
        out.append('<div class="sn-g" data-grp="%s"><button type="button" class="sn-gh" data-sgrp="%s" data-first="%s">'
                   '<span class="sn-gi" aria-hidden="true">%s</span>%s</button><div class="sn-it" role="tablist" aria-label="%s">'
                   % (g, g, subs[0], GROUP_ICON.get(g, ""), html.escape(g), html.escape(g)))
        for s in subs:
            badge = '<span class="badge" id="s-upd"></span>' if s == "about" else ""  # Settings > About > Updates
            out.append('<button type="button" role="tab" data-sub="%s">%s%s</button>' % (s, html.escape(LABELS[s]), badge))
        out.append('</div></div>')
    out.append('</nav>')
    return "".join(out)


def sub_groups():
    return {s: g for g, subs in claudecfg.ORDER for s in subs}


CSS = r"""
/* ===== Settings: two-level navigation ===== */
.set-wrap{display:grid;grid-template-columns:208px minmax(0,1fr);gap:24px;align-items:start}
.set-main{min-width:0}
@media (min-width:760px){
  .pg[data-pg="settings"]{padding:18px 20px 60px 14px}
  .pg[data-pg="settings"] .pg-in{max-width:none;margin:0}
  .set-wrap{grid-template-columns:212px minmax(0,1fr);gap:20px}
  .setnav{top:0;max-height:calc(100vh - 20px);overflow-y:auto}
  .set-main p.desc,.set-main p.cdesc,.set-main .cfg-ask>p{max-width:900px}
  .set-main table{width:100%}
  .set-main table.ax th{white-space:normal;padding:6px 6px;vertical-align:bottom}.set-main table.ax td{padding:7px 6px}.set-main .ax-reach{min-width:130px}
}
.setnav{position:sticky;top:10px;display:flex;flex-direction:column;gap:14px;padding:4px 0}
.sn-g{display:flex;flex-direction:column;gap:2px}
.sn-gh{display:flex;align-items:center;gap:7px;font:700 11px/1.2 var(--mono,monospace);letter-spacing:.08em;text-transform:uppercase;color:var(--faint);
  background:none;border:0;padding:4px 10px;cursor:pointer;text-align:left}
.sn-gh:hover{color:var(--text)}
.sn-gi{font-size:13px;filter:grayscale(.3)}
.sn-it{display:flex;flex-direction:column;gap:2px}
.sn-it button{text-align:left;border:0;background:none;padding:8px 10px 8px 30px;border-radius:9px;color:var(--muted);font-size:14px;font-weight:600;cursor:pointer;min-height:36px;display:flex;align-items:center;gap:6px}
.sn-it button:hover{background:color-mix(in srgb,var(--accent) 6%,transparent);color:var(--text)}
.sn-it button[aria-selected=true]{background:var(--accent-weak);color:var(--accent)}
.sn-it button:focus-visible,.sn-gh:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.sn-it .badge:empty{display:none}
.sn-g.on .sn-gh{color:var(--text)}
@media (max-width:759px){
  .set-wrap{display:block}
  .setnav{position:sticky;top:-12px;z-index:6;background:var(--bg);margin:0 -14px 12px;padding:8px 14px 10px;border-bottom:1px solid var(--border);
    flex-direction:row;flex-wrap:wrap;gap:6px}
  .sn-g{display:contents}
  .sn-gh{order:0;border:1px solid var(--border);border-radius:99px;padding:6px 11px;min-height:36px;font-size:11px;letter-spacing:.05em}
  .sn-g.on .sn-gh{border-color:var(--accent);color:var(--accent);background:var(--accent-weak)}
  .sn-it{order:1;flex-basis:100%;display:none;flex-direction:row;flex-wrap:wrap;gap:6px;margin-top:2px}
  .sn-g.on .sn-it{display:flex}
  .sn-it button{flex:none;border:1px solid var(--border);border-radius:var(--b-r,8px);min-height:38px;padding:6px 11px;font-size:13px}
}
/* folded manual forms */
details.man-fold{border:1px dashed var(--border);border-radius:var(--r-lg,14px);padding:0 14px;margin:14px 0}
details.man-fold>summary{cursor:pointer;list-style:none;padding:11px 0;font-size:13px;font-weight:650;color:var(--muted)}
details.man-fold>summary::before{content:"\25B8  "}details.man-fold[open]>summary::before{content:"\25BE  "}
details.man-fold>summary small{font-weight:500;color:var(--faint)}
details.man-fold[open]{padding-bottom:12px}
details.man-fold .panel{box-shadow:none}
/* ===== access matrix ===== */
.ax-wrap{overflow-x:auto;margin:6px -2px 0;-webkit-overflow-scrolling:touch}
table.ax{border-collapse:separate;border-spacing:0;width:100%;font-size:13px;min-width:760px}
table.ax th{font:700 10.5px/1.2 var(--mono,monospace);letter-spacing:.06em;text-transform:uppercase;color:var(--faint);text-align:left;padding:6px 8px;border-bottom:1px solid var(--border);white-space:nowrap;position:sticky;top:0;background:var(--surface)}
table.ax th.c,table.ax td.c{text-align:center}
table.ax td{padding:7px 8px;border-bottom:1px solid var(--border);vertical-align:middle}
table.ax tr:last-child td{border-bottom:0}
table.ax td.nm b{font-weight:650}
table.ax td.nm small{display:block;color:var(--faint);font-size:11.5px}
.ax-y,.ax-n,.ax-na{display:inline-grid;place-items:center;width:22px;height:22px;border-radius:6px;font-size:12px;font-weight:800}
.ax-y{background:var(--run-weak,rgba(22,163,74,.14));color:var(--run,#16a34a)}
.ax-n{background:color-mix(in srgb,var(--faint) 14%,transparent);color:var(--faint)}
.ax-na{color:var(--faint);font-weight:500}
.ax-y.hot{background:color-mix(in srgb,var(--warn,#d97706) 18%,transparent);color:var(--warn,#d97706)}
.ax-grp{display:inline-block;font:700 10.5px/1 var(--mono,monospace);letter-spacing:.05em;padding:4px 7px;border-radius:6px;border:1px solid var(--border);white-space:nowrap;
  color:var(--accent);border-color:color-mix(in srgb,var(--accent) 40%,transparent);background:color-mix(in srgb,var(--accent) 9%,transparent)}
.ax-grp.g-client{color:#d97706;border-color:color-mix(in srgb,#d97706 40%,transparent);background:color-mix(in srgb,#d97706 9%,transparent)}
.ax-grp.g-me{color:#7c3aed;border-color:color-mix(in srgb,#7c3aed 40%,transparent);background:color-mix(in srgb,#7c3aed 9%,transparent)}
.ax-run{font-size:12px;line-height:1.35;min-width:200px}
.ax-run .tag{display:inline-block;font:600 10.5px/1 var(--mono,monospace);padding:3px 6px;border-radius:5px;margin:0 3px 2px 0;border:1px solid var(--border);color:var(--muted);white-space:nowrap}
.ax-run .tag.sb{color:var(--run,#16a34a);border-color:color-mix(in srgb,var(--run,#16a34a) 45%,transparent)}
.ax-run .tag.open{color:var(--warn,#d97706);border-color:color-mix(in srgb,var(--warn,#d97706) 45%,transparent)}
.ax-reach{font-size:12px;color:var(--muted);min-width:170px;max-width:300px;line-height:1.35}
table.ax td.nm{min-width:130px}
.ax-legend{display:flex;flex-wrap:wrap;gap:12px;font-size:12px;color:var(--faint);margin-top:8px;align-items:center}
.ax-legend span{display:inline-flex;align-items:center;gap:5px}
.ax-sum{display:flex;flex-wrap:wrap;gap:8px;margin:4px 0 8px}
.ax-sum .k{border:1px solid var(--border);border-radius:10px;padding:8px 12px;min-width:110px}
.ax-sum .k b{display:block;font-size:20px;line-height:1.1}
.ax-sum .k small{color:var(--faint);font-size:11.5px}
@media (max-width:759px){
  table.ax{min-width:0}
  table.ax thead{display:none}
  table.ax tr{display:grid;grid-template-columns:1fr auto;gap:4px 10px;padding:10px 2px;border-bottom:1px solid var(--border)}
  table.ax td{border:0;padding:0}
  table.ax td.nm{grid-column:1/-1}
  table.ax td.c{display:inline-flex;align-items:center;gap:6px;justify-content:flex-start;font-size:12px;color:var(--muted)}
  table.ax td.c::before{content:attr(data-l);min-width:84px}
  table.ax td.ax-run,table.ax td.ax-reach{grid-column:1/-1;max-width:none;min-width:0}
  table.ax td.grp{grid-column:1/-1}
}
/* ===== group cards ===== */
.gc-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px;margin:6px 0 14px}
.gc{border:1px solid var(--border);border-radius:var(--r-lg,14px);padding:14px;background:var(--surface);display:flex;flex-direction:column;gap:8px;cursor:pointer;text-align:left;color:var(--text);font:inherit}
.gc:hover{border-color:var(--accent)}
.gc-h{display:flex;align-items:center;gap:10px}
.gc-h b{font-size:15.5px;flex:1}
.gc-h small{color:var(--faint);font-size:12px}
.gc-r{display:grid;grid-template-columns:86px minmax(0,1fr);gap:6px;font-size:12.5px;line-height:1.35}
.gc-r span{color:var(--faint)}
.gc-r code{font-size:11.5px;overflow-wrap:anywhere}
.gc-st{display:flex;flex-wrap:wrap;gap:5px}
.gc-st .tag{font:600 10.5px/1 var(--mono,monospace);padding:4px 7px;border-radius:6px;border:1px solid var(--border);color:var(--muted)}
.gc-st .tag.ok{color:var(--run,#16a34a);border-color:color-mix(in srgb,var(--run,#16a34a) 45%,transparent)}
.gc-st .tag.warn{color:var(--warn,#d97706);border-color:color-mix(in srgb,var(--warn,#d97706) 45%,transparent)}
@media (max-width:759px){.gc-grid{grid-template-columns:1fr}}
/* safety summary */
table.sf-sum{border-collapse:collapse;width:100%;font-size:13px}
table.sf-sum th{font:700 10.5px/1.2 var(--mono,monospace);letter-spacing:.06em;text-transform:uppercase;color:var(--faint);text-align:left;padding:6px 8px;border-bottom:1px solid var(--border)}
table.sf-sum td{padding:8px;border-bottom:1px solid var(--border);vertical-align:top}
table.sf-sum tr:last-child td{border-bottom:0}
@media (max-width:759px){table.sf-sum thead{display:none}table.sf-sum tr{display:block;padding:8px 0;border-bottom:1px solid var(--border)}table.sf-sum td{display:block;border:0;padding:2px 0}
  table.sf-sum td::before{content:attr(data-l);display:inline-block;min-width:96px;color:var(--faint);font-size:12px}}
"""

JS = r"""
/* Settings: two-level nav sync (called from go()), access matrix, group cards, safety summary */
function setNavSync(){
  const g=SUB_GRP[sub]||'';
  document.querySelectorAll('.setnav .sn-g').forEach(x=>x.classList.toggle('on',x.dataset.grp===g));
  document.querySelectorAll('.setnav [data-sub]').forEach(b=>b.setAttribute('aria-selected',String(b.dataset.sub===sub)));
}
document.querySelectorAll('.setnav [data-sub]').forEach(b=>b.onclick=()=>go(b.dataset.sub));
document.querySelectorAll('.setnav [data-sgrp]').forEach(b=>b.onclick=()=>{
  const cur=SUB_GRP[sub]; go(cur===b.dataset.sgrp?sub:b.dataset.first);});
/* ---- access matrix: who has what access (read only) ---- */
const AX={at:0,d:null,busy:false};
async function axLoad(force){
  if(AX.busy)return; if(!force&&AX.d&&Date.now()-AX.at<60000){axPaint();return;}
  AX.busy=true;
  const get=p=>fetch(api(p),{headers:{'X-Dash':'1'}}).then(r=>r.ok?r.json():null).catch(()=>null);
  const [pm,sf]=await Promise.all([get('/api/perms'),get('/api/safety')]);
  AX.d={pm,sf}; AX.at=Date.now(); AX.busy=false;
  if(!grpData&&typeof loadGroups==='function')await loadGroups();
  axPaint();
}
function axPaint(){['axPeople','axGroups'].forEach(id=>{const el=$(id);if(el)el.innerHTML=axHtml(id==='axGroups');});}
const AX_PERMS=[['nonprod','Non-prod'],['nonprod_release','Non-prod rel.'],['prod_read','Prod read'],['prod_write','Prod write'],['prod_release','Prod release']];
function axGroup(org){return grpData&&(grpData.groups||[]).find(g=>g.id===org);}
function axShort(s,n){s=String(s||'');const i=s.search(/[:(.;]/);s=(i>0?s.slice(0,i):s).trim();return s.length>(n||40)?s.slice(0,(n||40)-1)+'…':s;}
function axProfile(org){const g=axGroup(org),a=(g&&g.access)||{};return org==='me'?'owner':/remote/i.test(a.runs_as||'')?'remote':'teammate';}
function axRuns(org){
  const g=axGroup(org), a=(g&&g.access)||{}, sf=(AX.d&&AX.d.sf&&AX.d.sf.profiles)||{}, prof=sf[axProfile(org)];
  if(!prof)return '<span class="tag">'+esc(axShort(a.permission_mode,30)||'?')+'</span>';
  const perm={bypass:'all prompts skipped',acceptEdits:'accept edits',default:'asks first',plan:'plan only'}[prof.permission]||prof.permission;
  return (prof.sandbox?'<span class="tag sb">sandboxed</span>':'<span class="tag open" title="runs as you; only rules and hard limits stop it">no sandbox</span>')+
    '<span class="tag'+(prof.permission==='bypass'?' open':'')+'">'+esc(perm)+'</span>'+((prof.limits||[]).length?'<span class="tag">'+prof.limits.length+' hard limits</span>':'')+
    (axProfile(org)==='remote'?'<span class="tag">on the remote machine</span>':'');
}
function axReach(org){
  const g=axGroup(org), a=(g&&g.access)||{};
  const aws=(a.aws||[]).map(o=>o.key||o.org).filter(Boolean);
  let s=esc(a.start_folder||(a.repos&&a.repos.root)||'');
  if(aws.length)s+=' · AWS '+esc(aws.join(', '));
  return s||'<span class="ax-na">?</span>';
}
function axRows(){
  const d=AX.d||{}, orgs=(d.pm&&d.pm.orgs)||[], G=(grpData&&grpData.groups)||[];
  const pp={}; orgs.forEach(o=>(o.people||[]).forEach(p=>{pp[o.id+'|'+(p.name||'').toLowerCase()]=p;}));
  const rows=[], seen=new Set();
  G.filter(g=>g.id!=='me').forEach(g=>(g.members||[]).forEach(m=>{const k=g.id+'|'+(m.name||'').toLowerCase(); if(seen.has(k))return; seen.add(k);
    const p=pp[k];
    rows.push({name:m.name,src:g.platform==='Microsoft Teams'?'Teams':g.platform,org:g.id,short:g.short||g.name,
      dm:m.dm_watched==null?null:!!m.dm_watched,rep:m.dm_reply==null&&m.group_reply==null?null:!!(m.dm_reply||m.group_reply),perm:p?p.perms:null});}));
  orgs.forEach(o=>(o.people||[]).forEach(p=>{const k=o.id+'|'+(p.name||'').toLowerCase(); if(seen.has(k))return; seen.add(k);
    const g=axGroup(o.id);
    rows.push({name:p.name,src:o.platform==='Microsoft Teams'?'Teams':o.platform,org:o.id,short:(g&&g.short)||o.name,dm:null,rep:null,perm:p.perms});}));
  return rows;
}
function axHtml(withSpaces){
  if(!AX.d)return '<div class="cdesc">loading&hellip;</div>';
  const rows=axRows(); if(!rows.length)return '<div class="cdesc">No teammates set up yet. Ask Claude above to add people.</div>';
  const yn=(v,hot,l,t)=>'<td class="c" data-l="'+l+'"'+(t?' title="'+esc(t)+'"':'')+'>'+(v==null?'<span class="ax-na">&ndash;</span>':v?'<span class="ax-y'+(hot?' hot':'')+'">&#10003;</span>':'<span class="ax-n">&ndash;</span>')+'</td>';
  const on=(r,k)=>!!(r.perm&&(r.perm[k]||{}).on);
  const prodN=rows.filter(r=>on(r,'prod_write')).length, readN=rows.filter(r=>on(r,'prod_read')).length;
  const sb=rows.filter(r=>{const s=AX.d.sf&&AX.d.sf.profiles&&AX.d.sf.profiles[axProfile(r.org)];return s&&s.sandbox;}).length;
  let h='<div class="ax-sum"><div class="k"><b>'+rows.length+'</b><small>people</small></div><div class="k"><b>'+readN+'</b><small>may read prod</small></div>'+
    '<div class="k"><b>'+prodN+'</b><small>may change prod</small></div><div class="k"><b>'+sb+'</b><small>in a sandbox</small></div></div>';
  h+='<div class="ax-wrap"><table class="ax"><thead><tr><th>Person</th><th>Workspace</th><th class="c">DM watched</th><th class="c">Replies</th>'+
    AX_PERMS.map(p=>'<th class="c">'+p[1]+'</th>').join('')+'<th>Worker runs</th><th>Can reach</th></tr></thead><tbody>';
  rows.sort((a,b)=>(a.org+a.name).localeCompare(b.org+b.name)).forEach(r=>{const pm=r.perm||{};
    h+='<tr><td class="nm"><b>'+esc(r.name)+'</b><small>'+esc(r.src||'')+'</small></td><td class="grp"><span class="ax-grp g-'+esc(r.org)+'">'+esc(String(r.short).toUpperCase())+'</span></td>'+
      yn(r.dm,false,'DM watched')+yn(r.rep,false,'Replies')+
      AX_PERMS.map(p=>{const x=pm[p[0]];return yn(r.perm?!!(x&&x.on):null,p[0]==='prod_write'||p[0]==='prod_release',p[1],
        x?(x.on?'on':'off')+(x.src?' ('+x.src+')':''):'no switches for this person');}).join('')+
      '<td class="ax-run">'+axRuns(r.org)+'</td><td class="ax-reach">'+axReach(r.org)+'</td></tr>';});
  h+='</tbody></table></div><div class="ax-legend"><span><span class="ax-y">&#10003;</span> allowed without asking you</span><span><span class="ax-y hot">&#10003;</span> prod change allowed</span>'+
    '<span><span class="ax-n">&ndash;</span> asks you first / off</span><span><span class="ax-na">&ndash;</span> not applicable</span><span>Read only. Change it with Claude above.</span></div>';
  if(withSpaces){const sp=((grpData&&grpData.groups)||[]).flatMap(g=>(g.spaces||[]).map(s=>Object.assign({grp:g.short||g.name,platform:g.platform},s)));
    if(sp.length)h+='<div class="sub-h" style="margin-top:14px">Spaces and group chats</div><div class="gx-tags">'+sp.map(s=>'<span class="gx-tag">'+esc(s.name)+' <small>'+esc(s.platform+' · '+s.grp+(s.reply===false?' · replies off':''))+'</small></span>').join('')+'</div>';}
  return h;
}
/* ---- group cards (Groups overview) ---- */
function gcHtml(){
  if(!grpData)return '';
  return '<div class="gc-grid">'+(grpData.groups||[]).map(g=>{const a=g.access||{}, prof=(AX.d&&AX.d.sf&&AX.d.sf.profiles||{})[axProfile(g.id)];
    const aws=(a.aws||[]).map(o=>o.key||o.org).filter(Boolean);
    return '<button type="button" class="gc" data-gc="'+esc(g.id)+'"><div class="gc-h"><span class="gx-av">'+esc(initials(g.name))+'</span><b>'+esc(g.name)+'</b><small>'+esc(g.platform)+'</small></div>'+
      '<div class="gc-st"><span class="tag">'+(g.members||[]).length+' people</span><span class="tag">'+(g.spaces||[]).length+' spaces</span>'+
      (prof&&prof.sandbox?'<span class="tag ok">sandboxed</span>':g.id==='me'?'<span class="tag">you</span>':'<span class="tag warn">runs as you</span>')+'</div>'+
      '<div class="gc-r"><span>Starts in</span><code>'+esc(a.start_folder||'?')+'</code><span>Mode</span><div>'+esc(axShort(a.permission_mode,60))+'</div>'+
      (aws.length?'<span>AWS</span><div>'+esc(aws.join(', '))+'</div>':'')+'</div></button>';}).join('')+'</div>';
}
document.addEventListener('click',e=>{const c=e.target.closest('[data-gc]');if(!c)return;grpSel=c.dataset.gc;grpTab='people';renderGroups();
  const v=$('grpView');if(v)v.scrollIntoView({block:'start',behavior:'smooth'});});
/* Groups overview: cards replace the plain list; the access matrix shows only while no single group is open */
if(typeof renderGroups==='function'){const _rg=renderGroups;renderGroups=function(){_rg();const ov=$('grpOverview');if(ov)ov.hidden=!!grpSel;
  if(!grpSel&&grpData&&$('grpView'))$('grpView').innerHTML='<p class="desc">A group (workspace) is a set of people and chat spaces the bot answers, with the rules its workers follow and what they can reach. Click one for details.</p>'+gcHtml();};}
/* ---- Safety: a read-only summary above the folded profile forms ---- */
function sfSummary(){const el=$('sfSum'); if(!el||!SF.d||!SF.d.profiles)return;
  const P=SF.d.profiles, M={bypass:'all prompts skipped',acceptEdits:'accept edits, commands ask',default:'asks before risky actions',plan:'plan only'};
  const who={owner:'You (New task, schedules, Telegram)',teammate:'Teammates (chat asks)',remote:'Remote machine'};
  el.innerHTML='<table class="sf-sum"><thead><tr><th>Who</th><th>Permission</th><th>Sandbox</th><th>Folders</th><th>Hard limits</th></tr></thead><tbody>'+
    ['owner','teammate','remote'].map(n=>{const p=P[n]||{},f=p.folders||{};
      return '<tr><td data-l="Who"><b>'+esc(who[n])+'</b></td><td data-l="Permission">'+esc(M[p.permission]||p.permission||'?')+'</td>'+
        '<td data-l="Sandbox">'+(p.sandbox?'<span class="ax-y">&#10003;</span> on':'<span class="ax-n">&ndash;</span> off')+'</td>'+
        '<td data-l="Folders">'+(p.sandbox?esc((f.rw||[]).length+' rw · '+(f.ro||[]).length+' ro · '+(f.hidden||[]).length+' hidden'):'everything you can reach')+'</td>'+
        '<td data-l="Hard limits">'+((p.limits||[]).length?esc((p.limits||[]).map(l=>l.reason||l.pattern).slice(0,3).join('; '))+((p.limits||[]).length>3?' +'+((p.limits.length-3)):''):'none')+'</td></tr>';}).join('')+
    '</tbody></table><p class="small" style="margin:8px 0 0">Prod rights per person: the access matrix under Groups &amp; access.</p>';}
if(typeof safetyRender==='function'){const _sr=safetyRender;safetyRender=function(){_sr();sfSummary();};}
"""
