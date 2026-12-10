"""Autonomy stats UI: Home "Autonomy" panel + Settings > System > Stats. Data: GET /api/stats
(dashboard/stats.py, cached on the server). The browser fetches it only while Home or Stats is shown, at most every
2 minutes (no new background polling). Colours: alone = green, needed you = amber, stopped = red, open = grey.
"""

HOME_HTML = r"""
      <section class="hx-p hx-auto" id="hxAuto">
        <div class="hx-ph"><i></i><i></i><i></i><span>Autonomy</span><span class="sp"></span><span class="hx-dim" id="hxAutoS"></span></div>
        <div class="hx-pb"><div id="hxAutoB" class="hx-dim">reading /api/stats...</div></div>
      </section>
"""

PAGE_HTML = r"""
      <div id="stView"><div class="cdesc">loading stats&hellip;</div></div>
"""

CSS = r"""
/* ===== Autonomy stats ===== */
:root{--st-alone:#16a34a;--st-needed:#d97706;--st-stopped:#dc2626;--st-open:#94a3b8}
.st-win{display:inline-flex;gap:4px;border:1px solid var(--border);border-radius:99px;padding:3px}
.st-win button{border:0;background:none;border-radius:99px;padding:5px 12px;font-size:12.5px;font-weight:650;color:var(--muted);cursor:pointer;min-height:30px}
.st-win button[aria-pressed=true]{background:var(--accent-weak);color:var(--accent)}
.st-bar{display:flex;height:14px;border-radius:7px;overflow:hidden;background:color-mix(in srgb,var(--faint) 15%,transparent);gap:2px}
.st-bar i{display:block;height:100%;min-width:3px}
.st-bar i.alone,.st-k.alone b,.st-dot.alone{background:var(--st-alone)}
.st-bar i.needed,.st-dot.needed{background:var(--st-needed)}
.st-bar i.stopped,.st-dot.stopped{background:var(--st-stopped)}
.st-bar i.open,.st-dot.open{background:var(--st-open)}
.st-dot{display:inline-block;width:9px;height:9px;border-radius:3px;margin-right:5px;vertical-align:0}
.st-leg{display:flex;flex-wrap:wrap;gap:12px;font-size:12px;color:var(--muted);margin:6px 0 0}
.st-kpis{display:grid;grid-template-columns:repeat(auto-fill,minmax(118px,1fr));gap:10px;margin:12px 0}
.st-kpi{border:1px solid var(--border);border-radius:12px;padding:10px 12px;background:var(--surface)}
.st-kpi b{display:block;font-size:24px;line-height:1.15;font-variant-numeric:tabular-nums}
.st-kpi small{color:var(--faint);font-size:12px}
.st-kpi.alone b{color:var(--st-alone)}.st-kpi.needed b{color:var(--st-needed)}.st-kpi.stopped b{color:var(--st-stopped)}.st-kpi.open b{color:var(--st-open)}
.st-days{display:grid;grid-template-columns:repeat(14,minmax(0,1fr));gap:6px;align-items:end;height:130px;margin:8px 0 2px}
.st-day{display:flex;flex-direction:column-reverse;gap:1px;height:100%;justify-content:flex-start;position:relative}
.st-day i{display:block;width:100%;border-radius:2px}
.st-day i.alone{background:var(--st-alone)}.st-day i.needed{background:var(--st-needed)}.st-day i.stopped{background:var(--st-stopped)}.st-day i.open{background:var(--st-open)}
.st-dl{display:grid;grid-template-columns:repeat(14,minmax(0,1fr));gap:6px;font-size:10.5px;color:var(--faint);text-align:center}
.st-dl b{display:block;color:var(--muted);font-weight:650}
table.st-t{border-collapse:collapse;width:100%;font-size:13px}
table.st-t th{font:700 10.5px/1.2 var(--mono,monospace);letter-spacing:.06em;text-transform:uppercase;color:var(--faint);text-align:left;padding:6px 8px;border-bottom:1px solid var(--border);white-space:nowrap}
table.st-t th.n,table.st-t td.n{text-align:right;font-variant-numeric:tabular-nums}
table.st-t td{padding:7px 8px;border-bottom:1px solid var(--border);vertical-align:top}
table.st-t tr:last-child td{border-bottom:0}
table.st-t td .st-bar{height:8px;min-width:80px}
.st-3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
.st-pill{display:inline-block;font:700 10.5px/1 var(--mono,monospace);padding:4px 7px;border-radius:6px;white-space:nowrap;color:#fff}
.st-pill.alone{background:var(--st-alone)}.st-pill.needed{background:var(--st-needed)}.st-pill.stopped{background:var(--st-stopped)}.st-pill.open{background:var(--st-open)}
table.st-o tr{cursor:pointer}table.st-o tr:hover td{background:color-mix(in srgb,var(--accent) 5%,transparent)}
table.st-o td.why{font-size:12px;color:var(--muted)}
table.st-o td.ti{max-width:340px}
table.st-o td.ti small{display:block;color:var(--faint);font-size:11.5px}
.st-filt{display:flex;flex-wrap:wrap;gap:6px;margin:4px 0 8px}
.st-filt button{border:1px solid var(--border);background:none;border-radius:99px;padding:4px 10px;font-size:12px;color:var(--muted);cursor:pointer;min-height:30px}
.st-filt button[aria-pressed=true]{border-color:var(--accent);color:var(--accent);background:var(--accent-weak)}
@media (max-width:1000px){.st-3{grid-template-columns:1fr}}
@media (max-width:759px){
  .st-days{gap:3px;height:110px}.st-dl{gap:3px;font-size:9.5px}
  table.st-o thead{display:none}
  table.st-o tr{display:grid;grid-template-columns:auto 1fr;gap:3px 10px;padding:9px 0;border-bottom:1px solid var(--border)}
  table.st-o td{border:0;padding:0}
  table.st-o td.ti,table.st-o td.why{grid-column:1/-1;max-width:none}
}
/* Home panel (hacker look) */
.hx-auto{grid-column:span 12}
@media (max-width:1180px){.hx-auto{grid-column:span 6}}
@media (max-width:759px){.hx-auto{order:4}.hx-procs{order:5}.hx-log{order:6}.hx-acc{order:7}.hx-term{order:8}}
.hx-au{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr) minmax(0,.9fr);gap:16px;align-items:start}
@media (max-width:1180px){.hx-au{grid-template-columns:1fr}}
.hx-au-big{font-size:14px;margin:6px 0 2px}.hx-au-big b{font-size:26px;color:var(--hx-a,#3df5a6);margin-right:6px}
.hx-au-l{font-size:13px;line-height:1.55;color:var(--hx-t)}
.hx-au-l b{font-size:15px;color:#eafff6}
.hx-au-l .a{color:#3dffc0}.hx-au-l .n{color:var(--hx-a)}.hx-au-l .s{color:var(--hx-r)}.hx-au-l .o{color:var(--hx-d)}
.hx-au .st-bar{margin:8px 0 4px;height:10px;background:rgba(95,138,134,.18)}
.hx-au .st-bar i.alone{background:#3dffc0}.hx-au .st-bar i.needed{background:var(--hx-a)}.hx-au .st-bar i.stopped{background:var(--hx-r)}.hx-au .st-bar i.open{background:#3b5b58}
.hx-au .st-days{height:62px;gap:3px;margin:2px 0}
.hx-au .st-day i.alone{background:#3dffc0}.hx-au .st-day i.needed{background:var(--hx-a)}.hx-au .st-day i.stopped{background:var(--hx-r)}.hx-au .st-day i.open{background:#2b4542}
.hx-au .st-dl{font-size:9px;gap:3px;color:var(--hx-d)}.hx-au .st-dl b{color:var(--hx-d);font-weight:500}
.hx-au-w{display:flex;gap:4px;margin-bottom:6px}
.hx-au-w button{font:inherit;font-size:11px;letter-spacing:.06em;border:1px solid var(--hx-b);background:transparent;color:var(--hx-d);border-radius:6px;padding:3px 8px;cursor:pointer;min-height:26px}
.hx-au-w button[aria-pressed=true]{color:var(--hx-g);border-color:rgba(61,255,192,.5);background:rgba(61,255,192,.08)}
.hx-au-p{display:flex;flex-direction:column;gap:5px;font-size:12px}
.hx-au-p div{display:grid;grid-template-columns:minmax(0,1fr) 90px 40px;gap:8px;align-items:center}
.hx-au-p span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--hx-t)}
.hx-au-p .st-bar{height:7px;margin:0}
.hx-au-p em{font-style:normal;color:var(--hx-d);text-align:right}
.hx-au-h{font-size:10.5px;letter-spacing:.12em;text-transform:uppercase;color:var(--hx-c);margin:0 0 6px}
/* Home light theme: Autonomy panel on paper (dark rules above unchanged) */
:root.th-light .hx-au-l b{color:var(--hx-t)}:root.th-light .hx-au-l .a{color:var(--hx-g)}
:root.th-light .hx-au .st-bar{background:rgba(86,102,97,.18)}
:root.th-light .hx-au .st-bar i.alone,:root.th-light .hx-au .st-day i.alone{background:var(--hx-gf)}
:root.th-light .hx-au .st-bar i.needed,:root.th-light .hx-au .st-day i.needed{background:var(--hx-af)}
:root.th-light .hx-au .st-bar i.stopped,:root.th-light .hx-au .st-day i.stopped{background:var(--hx-rf)}
:root.th-light .hx-au .st-bar i.open{background:#9fb0aa}:root.th-light .hx-au .st-day i.open{background:#c9d3cf}
:root.th-light .hx-au-w button[aria-pressed=true]{border-color:rgba(8,116,79,.5);background:rgba(8,116,79,.08)}
"""

JS = r"""
/* Autonomy stats: Home panel + Settings > Stats (GET /api/stats; fetched only while one of them is shown) */
const ST={d:null,at:0,busy:false,win:localStorage.getItem('stWin')||'7d',hwin:localStorage.getItem('stHWin')||'7d',filt:'all'};
const ST_WN={today:'Today','7d':'7 days','30d':'30 days'}, ST_WL={today:'Today','7d':'This week','30d':'Last 30 days'};
const ST_CL=[['alone','handled by the bots alone'],['needed','needed you'],['stopped','stopped'],['open','still open']];
async function statsLoad(force){
  if(ST.busy)return; if(!force&&ST.d&&Date.now()-ST.at<120000){statsPaint();return;}
  ST.busy=true;
  if(!ST.d&&$('stView')&&typeof ldrHtml==='function')$('stView').innerHTML=ldrHtml('Loading stats\u2026');  // shared loader + tip (chatui.py)
  try{const r=await fetch(api('/api/stats'+(force?'?force=1':'')),{headers:{'X-Dash':'1'}});if(!r.ok)throw new Error('HTTP '+r.status);
    const d=await r.json(); if(d.error)throw new Error(d.error); ST.d=d; ST.at=Date.now();}
  catch(e){const m='<div class="cdesc">Could not load the stats: '+esc(''+e)+'</div>';if($('stView'))$('stView').innerHTML=m;if($('hxAutoB'))$('hxAutoB').innerHTML=m;ST.busy=false;return;}
  ST.busy=false; statsPaint();
}
function statsPaint(){if(sec==='settings'&&sub==='stats')statsRender();if(typeof HX!=='undefined'&&HX.on)hxAutoRender();}
function stDur(s){if(s==null)return '–';if(s<90)return s+' s';if(s<5400)return Math.round(s/60)+' min';return (s/3600).toFixed(1)+' h';}
function stBar(c,tot){tot=tot||1;return '<div class="st-bar" role="img" aria-label="'+ST_CL.map(x=>(c[x[0]]||0)+' '+x[1]).join(', ')+'">'+
  ST_CL.filter(x=>c[x[0]]).map(x=>'<i class="'+x[0]+'" style="flex:'+c[x[0]]+'" title="'+c[x[0]]+' '+x[1]+'"></i>').join('')+'</div>';}
function stDays(days){const mx=Math.max(1,...days.map(d=>d.total));
  return '<div class="st-days">'+days.map(d=>'<div class="st-day" title="'+esc(d.day+': '+d.total+' asks · '+ST_CL.map(x=>d[x[0]]+' '+x[1]).join(' · '))+'">'+
    ST_CL.filter(x=>d[x[0]]).map(x=>'<i class="'+x[0]+'" style="height:'+(100*d[x[0]]/mx)+'%"></i>').join('')+'</div>').join('')+'</div>'+
    '<div class="st-dl">'+days.map((d,i)=>'<span><b>'+(d.total||'')+'</b>'+(i===days.length-1?'today':d.dow.slice(0,2))+'</span>').join('')+'</div>';}
function stLine(w,s){const pc=s.total?Math.round(100*s.alone/s.total):0;
  return '<b>'+ST_WL[w]+': '+s.total+' ask'+(s.total===1?'':'s')+'</b> · <span class="a">'+s.alone+' handled by bots alone ('+pc+'%)</span> · <span class="n">'+s.needed+' needed you</span> · <span class="s">'+s.stopped+' stopped</span> · <span class="o">'+s.open+' open</span>';}
// simple view: one big number + 3 plain counts; details in the tooltip
function stSimple(s){const pc=s.total?Math.round(100*s.alone/s.total):0, other=(s.stopped||0)+(s.open||0);
  const tip=s.total+' asks: '+s.alone+' handled by the bots alone'+(s.trivial?' ('+s.trivial+' were just thanks / FYI)':'')+', '+s.needed+' needed you, '+(s.stopped||0)+' stopped, '+(s.open||0)+' still open';
  return '<div class="hx-au-big" title="'+esc(tip)+'"><b>'+pc+'%</b> handled by the bots alone</div>'+
    '<div class="hx-au-l"><span class="a">'+s.alone+' alone</span> · <span class="n">'+s.needed+' needed you</span>'+(other?' · <span class="o">'+other+' open or stopped</span>':'')+' <span class="hx-dim">of '+s.total+' asks</span></div>';}
function hxAutoRender(){const el=$('hxAutoB'); if(!el)return; const d=ST.d; if(!d){statsLoad();return;}
  const w=ST.hwin, s=d.windows[w];
  $('hxAutoS').textContent='read '+d.built_at+(s.median_first_reply_s!=null?' · first reply '+stDur(s.median_first_reply_s):'');
  const pp=(s.by_person||[]).slice(0,5);
  el.innerHTML='<div class="hx-au"><div><div class="hx-au-w">'+Object.keys(ST_WN).map(k=>'<button type="button" data-hxw="'+k+'" aria-pressed="'+(k===w)+'">'+ST_WN[k]+'</button>').join('')+'</div>'+
    stSimple(s)+stBar(s,s.total)+'</div>'+
    '<div><div class="hx-au-h">Last 14 days</div>'+stDays(d.days)+'</div>'+
    '<div><div class="hx-au-h">Top people · '+ST_WN[w]+'</div><div class="hx-au-p">'+(pp.length?pp.map(p=>'<div><span title="'+esc(p.name)+'">'+esc(p.name)+'</span>'+stBar(p,p.total)+'<em>'+p.total+'</em></div>').join(''):'<span class="hx-dim">no teammate asks</span>')+'</div>'+
    '<div style="margin-top:8px;text-align:right"><button type="button" class="btn sm ghost" data-go="stats">details &gt;</button></div></div></div>';
}
document.addEventListener('click',e=>{const b=e.target.closest('[data-hxw]');if(b){ST.hwin=b.dataset.hxw;localStorage.setItem('stHWin',ST.hwin);hxAutoRender();}});
function stTable(rows,first){if(!rows.length)return '<div class="cdesc">nothing in this window</div>';
  return '<table class="st-t"><thead><tr><th>'+first+'</th><th class="n">Asks</th><th></th><th class="n">Alone</th><th class="n">Needed you</th><th class="n">Stopped</th><th class="n">Open</th><th class="n">1st reply</th></tr></thead><tbody>'+
    rows.map(r=>'<tr><td>'+esc(r.label||r.name)+'</td><td class="n">'+r.total+'</td><td>'+stBar(r,r.total)+'</td><td class="n">'+r.alone+(r.pct_alone!=null?' <small>('+r.pct_alone+'%)</small>':'')+'</td><td class="n">'+r.needed+'</td><td class="n">'+r.stopped+'</td><td class="n">'+r.open+'</td><td class="n">'+stDur(r.median_first_reply_s)+'</td></tr>').join('')+'</tbody></table>';}
const ST_SRC={gchat:'Google Chat',teams:'Teams',dashboard:'Dashboard (your tasks)',schedule:'Scheduled'};
function statsRender(){const el=$('stView'); if(!el)return; const d=ST.d; if(!d){statsLoad();return;}
  const w=ST.win, s=d.windows[w];
  const k=(cls,v,l)=>'<div class="st-kpi '+cls+'"><b>'+v+'</b><small>'+l+'</small></div>';
  let h='<div class="panel"><div class="vhead"><h2>Asks handled by the bots alone vs. needed you</h2><span class="sp"></span><div class="st-win" role="group" aria-label="Window">'+
    Object.keys(ST_WN).map(x=>'<button type="button" data-stw="'+x+'" aria-pressed="'+(x===w)+'">'+ST_WN[x]+'</button>').join('')+'</div></div>'+
    '<div class="st-kpis">'+k('',s.total,'asks')+k('alone',s.alone+(s.total?' <small>'+Math.round(100*s.alone/s.total)+'%</small>':''),'handled by the bots alone')+
      k('needed',s.needed,'needed you')+k('stopped',s.stopped,'stopped before finishing')+k('open',s.open,'still open')+k('',stDur(s.median_first_reply_s),'median time to first reply')+'</div>'+
    stBar(s,s.total)+'<div class="st-leg">'+ST_CL.map(x=>'<span><span class="st-dot '+x[0]+'"></span>'+x[1]+'</span>').join('')+(s.trivial?'<span>'+s.trivial+' of the alone ones were thanks / FYI</span>':'')+'</div></div>';
  h+='<div class="panel"><div class="vhead"><h2>Last 14 days</h2><span class="sp"></span><span class="small">by the day the ask came in ('+esc(d.tz||'your timezone')+')</span></div>'+stDays(d.days)+'</div>';
  h+='<div class="st-3"><div class="panel"><div class="vhead"><h2>By person</h2></div>'+stTable(s.by_person||[],'Person')+'</div>'+
    '<div class="panel"><div class="vhead"><h2>By group</h2></div>'+stTable(s.by_group||[],'Group')+'</div>'+
    '<div class="panel"><div class="vhead"><h2>By source</h2></div>'+stTable((s.by_source||[]).map(r=>Object.assign({},r,{label:ST_SRC[r.name]||r.name})),'Source')+'</div></div>';
  const cut=w==='today'?(d.built-0)-((d.built+20700)%86400):d.built-(w==='7d'?7:30)*86400;
  const os=(d.orders||[]).filter(o=>o.t>=cut&&(ST.filt==='all'||o.cls===ST.filt));
  h+='<div class="panel"><div class="vhead"><h2>Every ask</h2><span class="sp"></span><span class="small">'+os.length+' shown · click to open the chat</span></div>'+
    '<div class="st-filt" role="group" aria-label="Filter">'+[['all','All']].concat(ST_CL.map(x=>[x[0],x[1]])).map(x=>'<button type="button" data-stf="'+x[0]+'" aria-pressed="'+(ST.filt===x[0])+'">'+esc(x[1])+'</button>').join('')+'</div>'+
    (os.length?'<table class="st-t st-o"><thead><tr><th>When</th><th>Who</th><th>Ask</th><th></th><th>Why</th></tr></thead><tbody>'+os.slice(0,200).map(o=>
      '<tr data-sto="'+esc(o.name)+'" data-host="'+esc((o.host||'').split('+')[0])+'"><td><small>'+esc(o.day.slice(5))+' '+new Date(o.t*1000).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})+'</small></td>'+
      '<td>'+esc(o.who)+'<br><small class="small">'+esc((ST_SRC[o.source]||o.source)+' · '+o.group)+'</small></td>'+
      '<td class="ti">'+esc(o.title||o.name)+'<small>'+esc(o.name)+(o.result?' · '+o.result.slice(0,90):'')+'</small></td>'+
      '<td><span class="st-pill '+o.cls+'">'+esc({alone:'ALONE',needed:'NEEDED YOU',stopped:'STOPPED',open:'OPEN'}[o.cls])+'</span></td>'+
      '<td class="why">'+esc((o.reasons||[]).join(' · ')||(o.cls==='alone'?'no sign you were needed':''))+(o.first_reply_s!=null?'<br><small>first reply '+stDur(o.first_reply_s)+'</small>':'')+'</td></tr>').join('')+'</tbody></table>':'<div class="cdesc">nothing here</div>')+'</div>';
  h+='<div class="panel"><div class="vhead"><h2>How it is counted</h2></div><ul class="small" style="line-height:1.6;margin:0 0 0 18px">'+
    '<li><b>Handled alone</b>: finished, and you were never needed: no "waiting on you" note, no question to you, never in Needs you, no answer, reply, Chat post or resume from you.</li>'+
    '<li><b>Needed you</b>: any of those happened. For <i>your own</i> tasks (New task, schedules) your follow-up messages do not count; a question or Needs-you item does.</li>'+
    '<li><b>Stopped</b>: ended before finishing without you. <b>Open</b>: still running.</li>'+
    '<li><b>First reply</b>: teammate asks = their first Chat answer; your tasks = Claude\'s first message.</li>'+
    '<li>'+esc(d.note)+' Read '+esc(d.built_at)+(d.tz?' '+esc(d.tz):'')+' on the '+esc(d.host)+' (cached 90 s; transcripts '+d.sources.transcripts+', history events '+d.sources.history_events+').</li></ul>'+
    '<div class="row" style="margin-top:8px"><button type="button" class="btn sm" id="stReload">Recount now</button></div></div>';
  el.innerHTML=h;
}
document.addEventListener('click',e=>{
  const w=e.target.closest('[data-stw]'); if(w){ST.win=w.dataset.stw;localStorage.setItem('stWin',ST.win);statsRender();return;}
  const f=e.target.closest('[data-stf]'); if(f){ST.filt=f.dataset.stf;statsRender();return;}
  if(e.target.closest('#stReload')){statsLoad(true);toast('Recounting');return;}
  const o=e.target.closest('[data-sto]'); if(o&&typeof chatOpen==='function'){chatOpen(o.dataset.sto,o.dataset.host||'');}});
/* Home: piggy-back on the existing hooks (no timer of our own) */
if(typeof homeVis==='function'){const _hv=homeVis;homeVis=function(on){_hv(on);if(on)statsLoad();};}
if(typeof homeActivity==='function'){const _ha=homeActivity;homeActivity=function(d){_ha(d);if(typeof HX!=='undefined'&&HX.on&&Date.now()-ST.at>120000)statsLoad();};}
"""
