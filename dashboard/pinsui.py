"""Pinned messages in the dashboard: pin a chat message, give it a title, see all pins on the Pinned page.
Storage + API: core/pins.py (GET /api/pins, action pin).

- In a chat: a pin button in each message's name row (on hover with a mouse; on a phone the long-press menu has
  "Pin message"), the right-click / long-press menu has Pin / Edit pin title / Unpin. A pinned message keeps the pin
  visible and a coloured edge; tapping the pin opens that menu.
- Pinned page (rail + bottom bar "Pinned", #pinned): all pins newest first, title editable inline, chat / platform /
  author / time, preview (Show all = full text), Open chat (jumps to the message when it is loaded), Unpin (tap twice),
  search over title, text and chat.
Injected by ui.page(): HTML (the .pg section), CSS, JS (after chatui.JS: uses esc, $, api, post, toast, md, plain, go,
chatOpen, chRender, CH, DELMAP, partyOf, labOf).
"""

ICON = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
        'stroke-linejoin="round"><path d="M9 4h6l-1 5 3 3v2H7v-2l3-3z"/><path d="M12 14v6"/></svg>')

HTML = r"""
<section class="pg" data-pg="pinned" aria-label="Pinned messages">
  <div class="pg-in">
    @@BRANDBAR@@
    <div class="pg-h"><h1>Pinned</h1><span class="small" id="pinCnt"></span></div>
    <p class="desc">Messages you pinned in any chat. A copy is kept here, so a pin stays even when the chat is gone.</p>
    <div class="cl-search pin-search"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>
      <input id="pinQ" type="search" placeholder="Search pins" aria-label="Search pins" autocomplete="off"></div>
    <div id="pinList"><div class="small">Loading...</div></div>
  </div>
</section>
"""

CSS = r"""
.pg[data-pg="pinned"] .pg-in{max-width:none;margin:0}
/* ===== pinned messages ===== */
body[data-sec=pinned] .ms{grid-template-columns:76px 1fr}
body[data-sec=pinned] .cl,body[data-sec=pinned] .cvp{display:none}
body[data-sec=pinned] .pg[data-pg=pinned]{display:block}
.pin-search{margin:6px 0 12px}
.bb-n .pinb{border:0;background:none;padding:0 3px;margin-left:2px;font-size:12px;line-height:1;cursor:pointer;border-radius:6px;
  opacity:0;filter:grayscale(1);transition:opacity .12s}
.bb:hover .bb-n .pinb,.bb-n .pinb:focus-visible{opacity:.75}
.bb-n .pinb.on{opacity:1;filter:none}
.bb-n .pinb:hover{opacity:1;background:var(--surface-2)}
@media (hover:none){.bb-n .pinb:not(.on){display:none}}
.bb.pinned .bb-b{box-shadow:inset 3px 0 0 var(--accent)}
.bb.pin-flash .bb-b{outline:2px solid var(--accent);outline-offset:2px;transition:outline-color 1.5s}
.pin-card{margin:8px 0;padding:10px 12px}
.pin-top{display:flex;align-items:center;gap:8px}
.pin-ic{flex:none}
.pin-ti{flex:1;min-width:0;font:inherit;font-weight:650;font-size:15px;color:inherit;background:transparent;border:1px solid transparent;
  border-radius:8px;padding:5px 7px;min-height:34px}
.pin-ti:hover{border-color:var(--border)}
.pin-ti:focus{border-color:var(--accent);background:var(--surface);outline:none}
.pin-meta{margin:2px 0 6px 2px;color:var(--muted)}
.pin-tx{margin:4px 2px 8px;white-space:pre-wrap;overflow-wrap:anywhere;color:var(--text)}
.pin-tx.md{white-space:normal}
.pin-acts{display:flex;gap:6px;flex-wrap:wrap}
.pin-acts .btn.sure{background:#ff6b6b;color:#fff;border-color:#ff6b6b}
"""

JS = r"""
/* pinned messages (core/pins.py; GET /api/pins, action pin {op:add|title|unpin}) */
const PINS={list:[],by:{},max:120,open:{},loaded:false};
function pinKey(chat,mid){return String(chat||'')+'\u0001'+String(mid||'');}
function pinIndex(){PINS.by={};PINS.list.forEach(p=>{PINS.by[pinKey(p.chat,p.mid)]=p;});}
function pinChatOf(e){return (e&&e.ord)||CH.name||'';}
function pinOf(e){return e&&e.id?PINS.by[pinKey(pinChatOf(e),e.id)]||null:null;}
function pinOk(e){return !!(e&&e.id&&!/^(tmp|q\d)/.test(e.id)&&!/(^|:)ask$/.test(e.id)&&String(e.text||'').trim());}
function pinChatRefresh(){try{if(!$('chp').hidden&&CH.name)chRender();}catch(_){}}
async function pinsLoad(render){
  try{const r=await fetch(api('/api/pins'),{headers:{'X-Dash':'1'}});const d=await r.json();
    PINS.list=d.pins||[];PINS.max=d.max_title||120;PINS.loaded=true;pinIndex();}
  catch(e){if(render&&$('pinList'))$('pinList').innerHTML='<div class="small">Could not load the pins.</div>';return;}
  if(render||(typeof sec!=='undefined'&&sec==='pinned'))pinsRender();
  pinChatRefresh();
}
/* the button in a message's name row (evHtml -> delBtn) */
function pinBtn(e,o){
  if(!pinOk(e))return '';
  const p=pinOf(e);
  if(p)return '<button type="button" class="pinb on" data-pin="'+esc(e.id)+'" title="Pinned: '+esc(p.title)+'. Tap to edit the title or unpin" aria-label="Pinned: '+esc(p.title)+'">\u{1F4CC}</button>';
  if(o&&o.peek)return '';
  return '<button type="button" class="pinb" data-pin="'+esc(e.id)+'" title="Pin this message" aria-label="Pin this message">\u{1F4CC}</button>';
}
function pinPlatform(e,chat){
  if(/^TEAMS-/.test(chat)||e.src==='teams')return 'Teams';
  if(e.src==='Chat'||e.both||(e.srcs||[]).includes('Chat'))return 'Google Chat';
  return 'Claude';
}
function pinWho(e){const p=partyOf(e);return p==='claude'?'Claude':p==='bot'?'Bot as '+OWNER:p==='me'?OWNER:(e.who||'Teammate');}
function pinLabel(e,chat){
  if(e.ord&&e.ord!==CH.name)return (typeof labOf==='function'&&labOf(e.ord,e.ordHost||''))||e.ord;
  const t=(($('chpTitle')||{}).textContent||'').trim();return t||chat;
}
function pinDefault(text){const t=plain(String(text||'')).replace(/\s+/g,' ').trim();return t.length<=60?t:t.slice(0,59).trim()+'\u2026';}
function pinAskTitle(cur){
  const v=prompt('Title for this pin (max '+PINS.max+' characters). Leave empty for the start of the message.',cur||'');
  return v===null?null:v.trim().slice(0,PINS.max);
}
function pinPut(p){PINS.list=PINS.list.filter(x=>x.id!==p.id&&pinKey(x.chat,x.mid)!==pinKey(p.chat,p.mid));PINS.list.unshift(p);
  PINS.list.sort((a,b)=>(b.created||0)-(a.created||0));pinIndex();}
function pinDrop(id){PINS.list=PINS.list.filter(x=>x.id!==id);pinIndex();}
async function pinAdd(id){
  const e=DELMAP[id]; if(!pinOk(e))return;
  if(pinOf(e))return pinRetitle(pinOf(e));
  const t=pinAskTitle(pinDefault(e.text)); if(t===null)return;
  const chat=pinChatOf(e), text=String(e.text||'');
  const r=await post({action:'pin',op:'add',chat,host:e.ordHost||CH.host||'',label:pinLabel(e,chat),platform:pinPlatform(e,chat),
    mid:e.id,t:e.t||0,who:pinWho(e),text:text.slice(0,20000),truncated:text.length>20000,title:t});
  if(!r||!r.ok){toast('Not pinned: '+((r&&r.msg)||'error'));return;}
  pinPut(r.pin); toast(r.msg==='pinned'?'Pinned':(r.msg||'Pinned')); pinChatRefresh();
}
async function pinRetitle(p,val){
  const t=val!==undefined?String(val).trim().slice(0,PINS.max):pinAskTitle(p.title); if(t===null)return false;
  const r=await post({action:'pin',op:'title',id:p.id,title:t});
  if(!r||!r.ok){toast('Title not saved: '+((r&&r.msg)||'error'));return false;}
  pinPut(r.pin); toast('Title saved'); pinChatRefresh(); if(typeof sec!=='undefined'&&sec==='pinned')pinsRender(); return true;
}
async function pinUnpin(p){
  const r=await post({action:'pin',op:'unpin',id:p.id});
  if(!r||!r.ok){toast('Not unpinned: '+((r&&r.msg)||'error'));return;}
  pinDrop(p.id); toast('Unpinned'); pinChatRefresh(); if(typeof sec!=='undefined'&&sec==='pinned')pinsRender();
}
/* menu rows for chatui msgMenu (right-click / long-press) */
function pinMenuHtml(e){
  if(!pinOk(e))return '';
  const p=pinOf(e);
  if(!p)return '<button type="button" data-mm="pin" role="menuitem"><span class="ic">\u{1F4CC}</span><span>Pin message</span></button>';
  return '<button type="button" data-mm="pint" role="menuitem"><span class="ic">\u270F</span><span>Edit pin title<small>'+esc(p.title)+'</small></span></button>'+
    '<button type="button" data-mm="unpin" role="menuitem"><span class="ic">\u{1F4CC}</span><span>Unpin</span></button>';
}
function pinMenuWire(m,e,id){
  const a=m.querySelector('[data-mm="pin"]'), b=m.querySelector('[data-mm="pint"]'), c=m.querySelector('[data-mm="unpin"]');
  if(a)a.onclick=()=>{msgMenuClose();pinAdd(id);};
  if(b)b.onclick=()=>{msgMenuClose();const p=pinOf(e);if(p)pinRetitle(p);};
  if(c)c.onclick=()=>{msgMenuClose();const p=pinOf(e);if(p)pinUnpin(p);};
}
document.addEventListener('click',ev=>{
  const b=ev.target.closest('.bb-n [data-pin]'); if(!b)return;
  ev.preventDefault(); ev.stopPropagation();
  const id=b.dataset.pin, e=DELMAP[id];
  if(e&&pinOf(e)){const r=b.getBoundingClientRect();msgMenu(id,r.left,r.bottom+4);} else pinAdd(id);
});
/* Pinned page */
function pinWhen(t){return t?new Date(t*1000).toLocaleString('en-GB',{timeZone:OWNER_TZ,day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit'}):'';}
function pinsRender(){
  const box=$('pinList'); if(!box)return;
  const q=(($('pinQ')||{}).value||'').trim().toLowerCase();
  const xs=PINS.list.filter(p=>!q||[p.title,p.text,p.label,p.chat,p.who,p.platform].join(' ').toLowerCase().includes(q));
  $('pinCnt').textContent=PINS.list.length?(q?xs.length+' of ':'')+PINS.list.length+' pinned':'';
  if(!PINS.list.length){box.innerHTML='<div class="small">Nothing pinned yet. In a chat, hover a message and tap \u{1F4CC}, or right-click / long-press it and choose Pin message.</div>';return;}
  if(!xs.length){box.innerHTML='<div class="small">No pins match.</div>';return;}
  box.innerHTML=xs.map(p=>{
    const open=!!PINS.open[p.id], txt=String(p.text||''), long=txt.length>320||txt.split('\n').length>6;
    const meta=[p.label&&p.label!==p.chat?p.label:p.chat,p.platform,p.who,pinWhen(p.t||p.created)].filter(Boolean).map(esc).join(' &middot; ');
    return '<div class="panel pin-card" data-pin-id="'+esc(p.id)+'">'+
      '<div class="pin-top"><span class="pin-ic" aria-hidden="true">\u{1F4CC}</span><input class="pin-ti" data-pin-ti="'+esc(p.id)+'" value="'+esc(p.title)+'" maxlength="'+PINS.max+'" aria-label="Pin title" title="Edit the title (Enter saves)"></div>'+
      '<div class="small pin-meta">'+meta+(p.label&&p.label!==p.chat?' <span class="small">('+esc(p.chat)+')</span>':'')+'</div>'+
      (open?'<div class="pin-tx md">'+md(txt)+(p.truncated?'<p class="small">(cut at 20,000 characters)</p>':'')+'</div>':
        '<div class="pin-tx">'+esc(plain(txt).slice(0,320))+(long?'\u2026':'')+'</div>')+
      '<div class="pin-acts">'+(long||p.truncated?'<button type="button" class="btn sm ghost" data-pin-x="'+esc(p.id)+'">'+(open?'Show less':'Show all')+'</button>':'')+
      '<button type="button" class="btn sm" data-pin-open="'+esc(p.id)+'">Open chat</button>'+
      '<button type="button" class="btn sm ghost" data-pin-ed="'+esc(p.id)+'">Edit title</button>'+
      '<button type="button" class="btn sm ghost" data-pin-cp="'+esc(p.id)+'">Copy</button>'+
      '<button type="button" class="btn sm warn" data-pin-un="'+esc(p.id)+'">Unpin</button></div></div>';}).join('');
}
function pinById(id){return PINS.list.find(p=>p.id===id)||null;}
function pinJump(p){
  let n=0;
  const tryIt=()=>{
    const body=$('chpBody'); if(!body||CH.name!==p.chat){return;}
    const sel='[data-pin="'+CSS.escape(p.mid)+'"],[data-del="'+CSS.escape(p.mid)+'"],[data-mid="'+CSS.escape(p.mid)+'"]';
    const el=body.querySelector(sel), bb=el&&el.closest('.bb');
    if(bb){CH.stick=false;bb.scrollIntoView({block:'center'});bb.classList.add('pin-flash');setTimeout(()=>bb.classList.remove('pin-flash'),2200);return;}
    if(++n<25)setTimeout(tryIt,320); else toast('The message is not in the loaded part of the chat');
  };
  setTimeout(tryIt,400);
}
document.addEventListener('click',async ev=>{
  const t=ev.target.closest('[data-pin-x],[data-pin-open],[data-pin-ed],[data-pin-un],[data-pin-cp]'); if(!t)return;
  const p=pinById(t.dataset.pinX||t.dataset.pinOpen||t.dataset.pinEd||t.dataset.pinUn||t.dataset.pinCp); if(!p)return;
  ev.preventDefault();
  if(t.dataset.pinX){PINS.open[p.id]=!PINS.open[p.id];pinsRender();return;}
  if(t.dataset.pinOpen){chatOpen(p.chat,p.host||'');pinJump(p);return;}
  if(t.dataset.pinEd){const i=document.querySelector('[data-pin-ti="'+CSS.escape(p.id)+'"]');if(i){i.focus();i.select();}return;}
  if(t.dataset.pinCp){try{if(navigator.clipboard&&window.isSecureContext)await navigator.clipboard.writeText(p.text||'');
      else{const a=document.createElement('textarea');a.value=p.text||'';document.body.appendChild(a);a.select();try{document.execCommand('copy');}finally{a.remove();}}
      toast('Copied');}catch(_){toast('Copy failed');}return;}
  if(t.dataset.pinUn){if(!t.classList.contains('sure')){t.classList.add('sure');t.textContent='Tap again to unpin';
      setTimeout(()=>{if(t.isConnected){t.classList.remove('sure');t.textContent='Unpin';}},4000);return;}
    pinUnpin(p);}
});
document.addEventListener('keydown',ev=>{const i=ev.target.closest&&ev.target.closest('[data-pin-ti]'); if(!i)return;
  if(ev.key==='Enter'){ev.preventDefault();i.blur();}
  else if(ev.key==='Escape'){const p=pinById(i.dataset.pinTi);if(p)i.value=p.title;i.blur();}});
document.addEventListener('change',ev=>{const i=ev.target.closest&&ev.target.closest('[data-pin-ti]'); if(!i)return;
  const p=pinById(i.dataset.pinTi); if(p&&i.value.trim()!==p.title)pinRetitle(p,i.value);});
if($('pinQ'))$('pinQ').oninput=()=>pinsRender();
setTimeout(()=>pinsLoad(false),1200);
"""
