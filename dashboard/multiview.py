"""Multiview (2026-12-07): several chats open side by side.

Each pane is an <iframe> of this same dashboard opened as  /?pane=<id>#chats/chat/<name>[@host] . With ?pane the page
shows ONLY the chat panel (body.pane: no rail, no list, no tab bar) and reuses all of chatui unchanged, so a pane is a
complete chat: live updates, composer + Claude / Chat / Teams targets, dialogs, person views, back arrow.

Parent side (this file's JS, PANE == ''): the rail / list-header button toggles sec 'multi' (#multi). The pane list is
kept in localStorage 'mvPanes1' ({panes:[{id,name,host,label}],active,seq}); iframes are created on first use and stay
alive (hidden, polls paused through `mvOn`) when multiview is toggled off, so toggling on again is instant and keeps
scroll + drafts. Activity: only the parent polls /api/activity (30 s); every render is handed to the panes.
Phones (< 760 px): one pane at a time, tabs in the bar, only the shown pane has an iframe.

Injected by ui.page(): HTML (inside .ms), CSS (last layer), JS (end of the page script).
"""

ICON = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round">'
        '<rect x="3" y="3" width="8" height="8" rx="1.5"/><rect x="13" y="3" width="8" height="8" rx="1.5"/>'
        '<rect x="3" y="13" width="8" height="8" rx="1.5"/><rect x="13" y="13" width="8" height="8" rx="1.5"/></svg>')

HTML = r"""
<section class="mvw" id="mv" aria-label="Multiview">
  <header class="mv-bar">
    <span class="mv-ico" aria-hidden="true"><svg viewBox="0 0 16 16"><rect x="1.5" y="2" width="5.6" height="5.6" rx="1"/><rect x="8.9" y="2" width="5.6" height="5.6" rx="1"/><rect x="1.5" y="9.4" width="5.6" height="5.6" rx="1"/><rect x="8.9" y="9.4" width="5.6" height="5.6" rx="1"/></svg></span><h1 class="mv-t">Multiview</h1><span class="mv-n" id="mvN"></span>
    <div class="mv-boards" id="mvBoards" role="tablist" aria-label="Multiviews"></div>
    <div class="mv-tabs" id="mvTabs" role="tablist" aria-label="Panes"></div>
    <span class="sp"></span>
    <div class="mv-lay" id="mvLay" role="radiogroup" aria-label="Layout">
      <button role="radio" data-l="auto" title="Layout: auto">A</button>
      <button role="radio" data-l="cols" title="Layout: columns" aria-label="Columns"><svg viewBox="0 0 16 16"><rect x="1.5" y="2" width="3.4" height="12" rx=".8"/><rect x="6.3" y="2" width="3.4" height="12" rx=".8"/><rect x="11.1" y="2" width="3.4" height="12" rx=".8"/></svg></button>
      <button role="radio" data-l="rows" title="Layout: rows" aria-label="Rows"><svg viewBox="0 0 16 16"><rect x="2" y="1.5" width="12" height="3.4" rx=".8"/><rect x="2" y="6.3" width="12" height="3.4" rx=".8"/><rect x="2" y="11.1" width="12" height="3.4" rx=".8"/></svg></button>
      <button role="radio" data-l="main" title="Layout: 1 large + the rest stacked" aria-label="One large, rest stacked"><svg viewBox="0 0 16 16"><rect x="1.5" y="2" width="7.6" height="12" rx=".8"/><rect x="10.5" y="2" width="4" height="5.3" rx=".8"/><rect x="10.5" y="8.7" width="4" height="5.3" rx=".8"/></svg></button>
      <button role="radio" data-l="grid" title="Layout: grid" aria-label="Grid"><svg viewBox="0 0 16 16"><rect x="2" y="2" width="5.3" height="5.3" rx=".8"/><rect x="8.7" y="2" width="5.3" height="5.3" rx=".8"/><rect x="2" y="8.7" width="5.3" height="5.3" rx=".8"/><rect x="8.7" y="8.7" width="5.3" height="5.3" rx=".8"/></svg></button>
    </div>
    <button class="mv-bb" id="mvWide" aria-pressed="false" title="Full width: hide the left rail while in multiview" aria-label="Full width">
      <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M6 4L2 8l4 4M10 4l4 4-4 4"/></svg></button>
    <button class="mv-bb primary" id="mvAddBtn" title="Open another chat in a new pane">+ add</button>
    <button class="mv-bb" id="mvNewBtn" title="Start a new task in a new pane (Alt + N)">+ new task</button>
    <button class="mv-bb" id="mvExit" title="Back to the normal view (the panes are remembered)">exit</button>
  </header>
  <div class="mv-grid" id="mvGrid" data-n="0"></div>
  <div class="mv-pick" id="mvPick" hidden>
    <div class="mv-pk" role="dialog" aria-modal="true" aria-labelledby="mvPkT">
      <div class="mv-pk-h"><h2 id="mvPkT">add chat</h2><span class="sp"></span><button class="chp-ib" id="mvPkX" aria-label="Close" title="Close (Esc)">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>
      <div class="cl-search"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>
        <input id="mvQ" type="search" placeholder="Search people, tasks, sessions, Teams" aria-label="Search chats" autocomplete="off"></div>
      <div class="mv-pk-l" id="mvPkL"></div>
    </div>
  </div>
</section>
"""

CSS = r"""
/* ===== multiview (2026-12-07) ===== */
.ms{position:relative}
.mvw{position:absolute;left:76px;top:0;right:0;bottom:0;display:flex;flex-direction:column;min-width:0;background:var(--bg);
  visibility:hidden;pointer-events:none;z-index:-1}
body.mvx .mvw{visibility:visible;pointer-events:auto;z-index:30}
body.mvx .cl,body.mvx .cvp,body.mvx .chp{visibility:hidden!important}  /* kept laid out (scroll position survives), just not shown */
.mv-bar{display:flex;align-items:center;gap:6px;padding:0 6px 0 10px;height:30px;flex:none;border-bottom:1px solid var(--border);background:var(--surface)}
.mv-bar .sp{flex:1}
.mv-t{margin:0;font:700 12px/1 var(--mono);letter-spacing:.02em;color:var(--text)}
.mv-t::before{content:"> ";color:var(--accent)}
.mv-n{font:500 10.5px/1 var(--mono);color:var(--faint)}
/* 2026-12-10: the page header must read as THE header, clearly apart from the pane headers below it */
.mv-bar{height:44px;padding:0 10px 0 12px;gap:8px;background:linear-gradient(180deg,color-mix(in srgb,var(--accent) 16%,var(--surface)),color-mix(in srgb,var(--accent) 7%,var(--surface)));
  border-bottom:2px solid color-mix(in srgb,var(--accent) 55%,transparent);box-shadow:0 2px 10px rgba(0,0,0,.25);position:relative;z-index:2}
.mv-ico{display:inline-flex;width:22px;height:22px;border-radius:6px;align-items:center;justify-content:center;background:var(--accent);flex:none}
.mv-ico svg{width:13px;height:13px;fill:#fff}
.mv-t{font:700 14px/1 var(--sans,inherit);letter-spacing:.01em}
.mv-t::before{content:none}
.mv-n{font:600 11px/1 var(--mono);color:var(--text);padding:3px 7px;border-radius:999px;background:color-mix(in srgb,var(--accent) 22%,transparent)}
.mv-bar .mv-bb{height:28px}
.mv-grid{padding-top:6px}
.mv-bb{display:inline-flex;align-items:center;justify-content:center;gap:4px;height:22px;min-width:24px;padding:0 8px;border:1px solid var(--border);border-radius:5px;background:none;
  color:var(--muted);font:600 11px/1 var(--mono);cursor:pointer}
.mv-bb:hover:not(:disabled),.mv-bb:focus-visible{color:var(--accent);border-color:var(--accent);outline:none}
.mv-bb.primary{color:var(--accent);border-color:color-mix(in srgb,var(--accent) 50%,var(--border));background:var(--accent-weak)}
.mv-bb:disabled{opacity:.4;cursor:not-allowed}
.mv-bb[aria-pressed=true]{color:var(--accent);border-color:var(--accent);background:var(--accent-weak)}
.mv-bb svg{width:13px;height:13px}
.mv-boards{display:inline-flex;gap:3px;margin:0 6px 0 2px}.mv-bd{min-width:22px;height:22px;padding:0 6px;border:1px solid var(--border);border-radius:5px;background:transparent;color:var(--muted);font:600 11px/1 inherit;cursor:pointer}.mv-bd.on{background:var(--accent,#2f6feb);border-color:var(--accent,#2f6feb);color:#fff}.mv-bd.add{border-style:dashed}
.mv-lay{display:inline-flex;border:1px solid var(--border);border-radius:5px;overflow:hidden;height:22px}
.mv-lay button{display:grid;place-items:center;width:24px;border:0;background:none;color:var(--faint);font:700 10.5px/1 var(--mono);cursor:pointer;padding:0}
.mv-lay button+button{border-left:1px solid var(--border)}
.mv-lay button:hover,.mv-lay button:focus-visible{color:var(--text);outline:none}
.mv-lay button[aria-checked=true]{background:var(--accent-weak);color:var(--accent)}
.mv-lay svg{width:13px;height:13px;fill:currentColor}
body.mvx.mvwide .mvw{left:0}
.mv-tabs{display:none}
.mv-grid{position:relative;flex:1;min-height:0;display:grid;gap:3px;padding:3px;grid-template-columns:1fr;grid-template-rows:minmax(0,1fr)}
.mv-grid[data-n="2"]{grid-template-columns:repeat(2,minmax(0,1fr))}
.mv-grid[data-n="3"],.mv-grid[data-n="4"]{grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:repeat(2,minmax(0,1fr))}
.mv-grid[data-n="5"],.mv-grid[data-n="6"]{grid-template-columns:repeat(3,minmax(0,1fr));grid-template-rows:repeat(2,minmax(0,1fr))}
.mv-pane{position:relative;min-width:0;min-height:0;border:1px solid var(--border);border-radius:4px;overflow:hidden;background:var(--chp-bg,var(--bg));
  transition:border-color .15s}
.mv-pane.max{position:absolute;inset:3px;z-index:4}
.mv-grid.maxed .mv-pane:not(.max){visibility:hidden}
.mv-pane.on{border-color:var(--accent)}
.mv-pane iframe{display:block;width:100%;height:100%;border:0;background:transparent}
.mv-add{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;min-height:0;border:1px dashed var(--border);border-radius:4px;
  background:none;color:var(--muted);font:600 13px/1.3 var(--mono);cursor:pointer;transition:border-color .15s,color .15s,background .15s}
.mv-add:hover,.mv-add:focus-visible{border-color:var(--accent);color:var(--accent);background:var(--accent-weak);outline:none}
.mv-add svg{width:30px;height:30px}
.mv-add small{font:500 11.5px/1.3 var(--mono);color:var(--faint)}
/* picker */
.mv-pick{position:fixed;inset:0;z-index:60;display:flex;align-items:flex-start;justify-content:center;padding:56px 14px 14px;background:rgba(3,6,11,.62)}
.mv-pick[hidden]{display:none}
.mv-pk{width:min(560px,100%);max-height:100%;display:flex;flex-direction:column;background:var(--surface);border:1px solid var(--accent);border-radius:12px;
  box-shadow:0 0 0 1px color-mix(in srgb,var(--accent) 35%,transparent),0 18px 60px rgba(0,0,0,.55);overflow:hidden}
.mv-pk-h{display:flex;align-items:center;padding:10px 8px 4px 16px}
.mv-pk-h h2{margin:0;font:700 14px/1 var(--mono)}
.mv-pk-h h2::before{content:"> ";color:var(--accent)}
.mv-pk-h .sp{flex:1}
.mv-pk-l{overflow-y:auto;min-height:0;padding-bottom:6px}
.mv-pk-l .rc.open{opacity:.5}
.mv-pk-l .mv-k{font:600 10.5px/1 var(--mono);letter-spacing:.05em;text-transform:uppercase;color:var(--faint);border:1px solid var(--border);border-radius:99px;padding:3px 7px;margin-left:6px;flex:none}
.mv-pk-l .mv-k.t{color:#8b9cff;border-color:#4b55a8}
/* toggle buttons */
.rb.mvon{background:var(--accent-weak);color:var(--accent)}
#mvBtn2[aria-pressed=true]{color:var(--accent)}
#mvBtn2 svg{width:19px;height:19px}
@media (max-width:759px){
  .mvw{left:0}
  .mv-bar{padding:0 8px;gap:6px;height:46px}
  .mv-t,.mv-n,.mv-lay,#mvWide{display:none}
  .mv-bb{height:30px;padding:0 10px}
  .mv-tabs{display:flex;gap:6px;overflow-x:auto;min-width:0;flex:1;scrollbar-width:none}
  .mv-bar .sp{display:none}
  .mv-tab{display:flex;align-items:center;gap:4px;flex:none;max-width:44vw;border:1px solid var(--border);border-radius:99px;background:none;color:var(--muted);
    font:600 12px/1 var(--mono);padding:0 2px 0 10px;min-height:30px;cursor:pointer}
  .mv-tab span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .mv-tab.on{border-color:var(--accent);color:var(--accent);background:var(--accent-weak)}
  .mv-tab i{font-style:normal;display:grid;place-items:center;width:24px;height:24px;border-radius:99px;font-size:15px}
  .mv-grid,.mv-grid[data-n]{grid-template-columns:1fr;grid-template-rows:minmax(0,1fr);padding:2px;gap:0}
  .mv-grid .mv-add:not(:only-child){display:none}
  .mv-pick{padding:10px 8px}
}
@media (prefers-reduced-motion:reduce){.mv-pane,.mv-add{transition:none}}

/* ----- inside a pane (iframe, /?pane=<id>): only the chat panel, full size ----- */
body.pane .rail,body.pane .cl,body.pane .tabs,body.pane .pg,body.pane .mvw,body.pane .chp-scrim,body.pane #pushAsk{display:none!important}
body.pane .ms{display:block!important;height:100vh!important;height:100dvh!important}
body.pane .cvp{display:block!important;position:absolute!important;inset:0}
body.pane .cv-empty{display:flex!important}
body.pane.pane-new .pg[data-pg="new"]{display:block!important;position:absolute;inset:0;z-index:3;overflow:auto;background:var(--bg)}
body.pane.pane-new .cvp{display:none!important}
body.pane.pane-new .pg[data-pg="new"] .brandbar{display:none!important}
.mv-nx{display:none}
body.pane.pane-new .mv-nx{display:grid;place-items:center;position:fixed;top:12px;right:10px;z-index:5;width:30px;height:30px;padding:0;border:0;border-radius:50%;
 background:color-mix(in srgb,var(--text) 10%,transparent);color:var(--text);cursor:pointer}
body.pane.pane-new .mv-nx:hover{background:color-mix(in srgb,#d33 70%,transparent);color:#fff}
body.pane .chp{position:absolute!important;inset:0!important;width:auto!important;height:auto!important;max-height:none!important;animation:none!important;z-index:1;border:0}
body.pane .chp .chp-back{display:none}
body.pane .chp.hasback .chp-back{display:grid}
body.pane .toast{bottom:44px;font-size:12px;padding:6px 10px}
.mv-pb svg{width:18px;height:18px}
#mvPX:hover{color:var(--bad,#ff5d6c)}

/* ===== dense panes (2026-12-07): one 30 px header row, no helper text,
   13 px messages without avatars, one-row composer with the target switch inside it. Only under body.pane. ===== */
body.pane .chp-h{padding:0 2px 0 6px!important;gap:4px!important;height:30px;min-height:30px!important;flex:none;flex-wrap:nowrap;backdrop-filter:none!important;-webkit-backdrop-filter:none!important}
body.pane .chp-h .chp-ib{width:24px!important;height:24px!important;flex:0 0 24px!important;border-radius:5px}
body.pane .chp-h .chp-ib svg{width:15px!important;height:15px!important}
body.pane #chpInfoBtn{display:none!important}
body.pane .chp-av{width:18px;height:18px;font-size:10px}
body.pane .chp-ti{display:flex;align-items:center;gap:6px;min-width:0;flex:1 1 0}
body.pane .chp-t{font-size:12.5px;font-weight:700;flex:0 1 auto;min-width:24px;cursor:default}
body.pane .chp-s{flex:0 0 auto;max-width:48%;min-width:0;flex-wrap:nowrap!important;overflow:hidden;white-space:nowrap;font-size:10.5px!important;gap:5px}
body.pane .chp-s .pill-st{font-size:9.5px;padding:0 5px;line-height:15px}
body.pane .chp-s .chp-hint2{font-size:10.5px;overflow:hidden;text-overflow:ellipsis;min-width:0}
/* group chip -> a colour dot (the tooltip keeps the name) */
body.pane .chp-s .gchat-ic.grp,body.pane .thr-meta .gchat-ic.grp{width:7px!important;height:7px!important;min-width:7px;padding:0!important;margin:0!important;border:0!important;border-radius:50%!important;
  background:#00ac47!important;overflow:hidden;flex:none;display:inline-block;vertical-align:middle}
body.pane .chp-s .gchat-ic.grp.g-client,body.pane .thr-meta .gchat-ic.grp.g-client{background:#3d8bfd!important}
body.pane .bb-n .gchat-ic.grp{display:none!important}
body.pane .chp-s .gchat-ic.grp>*,body.pane .thr-meta .gchat-ic.grp>*{display:none!important}
body.pane .chp-acts{gap:2px}
body.pane .chp-btn.stop{min-height:22px!important;height:22px;padding:0 5px!important;border-radius:5px}
body.pane .chp-btn.stop .lb{display:none}
body.pane .chp-btn.stop svg{width:12px;height:12px}
body.pane .menu{right:4px;top:28px;min-width:190px;padding:3px;border-radius:6px;max-height:calc(100vh - 34px);overflow:auto}
body.pane .menu button,body.pane .menu a{min-height:26px!important;padding:4px 9px!important;font-size:12px!important;border-radius:4px}
/* person view: Timeline | Tasks live in the header row */
body.pane .chp-h .chp-tabs{flex:none;padding:0!important;gap:0!important;border:1px solid var(--border);border-radius:5px;background:none!important;overflow:hidden;height:20px}
body.pane .chp-h .chp-tabs button{flex:none!important;min-height:0!important;height:18px;padding:0 7px!important;font-size:10.5px!important;border:0!important;margin:0!important}
body.pane .chp-h .chp-tabs button[aria-selected=true]{background:var(--accent-weak);color:var(--accent)!important}
body.pane .chp-info{padding:5px 8px!important;font-size:11.5px!important;gap:2px!important;max-height:40%;overflow:auto}
/* no helper text */
body.pane .chp-ended,body.pane .needrow .nf,body.pane .chp-hint{display:none!important}
/* 2026-12-08: panes showed no 'Claude is working...' row, so a busy pane looked idle; keep it, compact */
body.pane .chp-work{font-size:11px;margin:0 4px 3px;gap:6px}body.pane .chp-work .chp-dots i{width:5px;height:5px}
body.pane .chp-rh{padding:2px 2px 0!important;font-size:10.5px!important}
body.pane #chpRH .btn{min-height:18px!important;padding:0 6px!important;font-size:10.5px!important}
body.pane .chp-empty{padding:10px 6px!important;font-size:12px!important}
body.pane .cv-empty{padding:8px}
body.pane .cv-empty .cv-e-ic,body.pane .cv-empty .cv-e-k{display:none}
body.pane .cv-empty h2{font-size:13px;margin:0 0 6px}
/* messages */
body.pane .chp-body{padding:2px 4px 6px 6px!important;scrollbar-width:thin}
body.pane .chp-body::-webkit-scrollbar{width:6px}
body.pane .bb{margin:5px 0!important;gap:0}
body.pane .bb-av{display:none!important}
body.pane .bb-w{max-width:95%}
body.pane .bb-n{font-size:10.5px!important;margin:0 2px 1px!important;gap:5px;line-height:1.25;flex-wrap:nowrap;white-space:nowrap;overflow:hidden;max-width:100%}
body.pane .bb-n .tm,body.pane .bb-n .tag{font-size:10px!important}
body.pane .bb-n .tag{padding:0 4px}
body.pane .bb-n button.tag.ord{min-height:15px!important;padding:0 4px!important;font-size:9.5px!important}
body.pane .bb-n .gchat-ic{margin-right:0;padding:0 4px 0 2px}
body.pane .bb-n .gchat-ic b{font-size:9px}
body.pane .bb-n .gchat-ic svg{width:10px;height:10px}
body.pane .bb-b{font-size:13px!important;line-height:1.4!important;padding:4px 8px!important;border-radius:7px!important;box-shadow:none!important}
body.pane .bb.me .bb-b{border-radius:7px!important}
body.pane .bb.claude .bb-b,body.pane .bb.team .bb-b,body.pane .bb.bot .bb-b,body.pane .bb.gchat .bb-b{border-left-width:2px}
body.pane .md p{margin:0 0 .35em}
body.pane .md ul,body.pane .md ol{margin:.1em 0 .35em;padding-left:1.15em}
body.pane .md li{margin:.05em 0}
body.pane .md pre{padding:5px 7px;font-size:11px;margin:.3em 0}
body.pane .bb .tq{margin:0 0 3px;padding:2px 6px;font-size:11.5px}
body.pane .bb-x{font-size:10.5px;min-height:18px;padding:0;margin:1px 4px 0}
body.pane .dsep{margin:5px 0 3px;font-size:9.5px;gap:6px}
body.pane .sysrow{margin:3px auto!important;max-width:98%}
body.pane .sysrow>summary,body.pane .sysrow>.st{font-size:10.5px!important;min-height:0!important;padding:0 7px!important;line-height:16px;border-radius:4px;max-width:100%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;display:inline-block}
body.pane .sysrow.sm{margin:2px auto!important}
body.pane .sysrow .sb{margin-top:3px;padding:5px 7px;font-size:11.5px;border-radius:6px;max-height:220px}
body.pane .needrow{margin:4px 2px;padding:5px 8px;border-radius:6px;border-left-width:3px}
body.pane .needrow .nh{font-size:10px;margin-bottom:2px}
body.pane .needrow .nq{font-size:13px;line-height:1.4}
body.pane .chp-more{margin:2px auto 4px;font-size:10.5px}
body.pane .chp-more .btn{min-height:18px!important;padding:0 7px!important;font-size:10.5px!important}
body.pane .chp-jump{right:10px;bottom:42px;padding:2px 9px;min-height:22px;font-size:10.5px}
/* dialog (permission menus) */
body.pane .chp-dlg{padding:4px 6px}
body.pane .chp-dlg .q{font-size:12px;margin-bottom:4px;max-height:5.6em;overflow:auto;line-height:1.4}
body.pane .chp-dlg .o{gap:4px}
body.pane .chp-dlg button{min-height:24px!important;min-width:30px;padding:1px 9px!important;font-size:11.5px!important;border-radius:5px}
/* 2026-12-10 stuck-screen card, dense */
body.pane .stk{gap:4px;max-height:55%;max-height:40vh}
body.pane .stk-h{font-size:12px;gap:5px}
body.pane .stk-k{font-size:9.5px;padding:2px 4px}
body.pane .stk-t{font-size:11px;max-height:6.2em;padding:3px 6px}
body.pane .stk-how{font-size:11.5px;padding:4px 7px}
body.pane .stk-o{gap:4px}
body.pane .stk-o .btn{gap:5px}
body.pane .stk-o .btn .kh{font-size:9.5px;padding:1px 4px}
body.pane .stk-f input{font-size:12px;padding:3px 7px;border-radius:5px}
body.pane .stk-st{font-size:11px}
/* composer: one row = target switch + auto-growing textarea + send */
body.pane .chp-f{padding:3px 4px!important;flex:none}
body.pane .chp-row{gap:4px;align-items:flex-end}
body.pane .chp-row textarea,body.pane .thr-r textarea{min-height:26px;height:26px;padding:3px 7px;font-size:13px;line-height:18px;border-radius:6px}
body.pane .chp-row textarea:focus,body.pane .thr-r textarea:focus{outline-width:1px;box-shadow:none!important}
body.pane .chp-send,body.pane .thr-send{width:26px;height:26px;flex:0 0 26px;border-radius:6px;box-shadow:none!important}
body.pane .chp-send svg,body.pane .thr-send svg{width:13px;height:13px}
body.pane .chp-tgt,body.pane .thr-tg{flex:none!important;flex-basis:auto!important;width:auto!important;margin:0!important;padding:1px!important;gap:1px!important;border-radius:6px!important;height:26px;align-items:stretch}
body.pane .chp-tgt button,body.pane .thr-tg button{flex:none!important;min-height:0!important;padding:0 5px!important;border-radius:4px!important;min-width:24px;justify-content:center}
body.pane .chp-tgt .lb,body.pane .thr-tg .lb{display:none}
body.pane .tg-ic{display:inline-grid;place-items:center;width:14px;height:14px;border-radius:3px;font:800 9.5px/1 var(--mono);color:#fff;background:var(--p-claude)}
body.pane .tg-ic.t{background:#4b55a8}
body.pane [aria-checked=false] .tg-ic,body.pane [aria-checked=false] svg{opacity:.55}
/* person view: thread cards */
body.pane .thr{margin:3px 0 5px!important;border-radius:6px!important;box-shadow:none!important}
body.pane .thr-h{padding:3px 6px!important;gap:5px;align-items:center}
body.pane .thr-host{font-size:11px;line-height:1}
body.pane .thr-tm{display:flex;align-items:center;gap:6px;min-width:0}
body.pane .thr-topic{display:block!important;flex:1 1 0;min-width:60px;font-size:12px;line-height:1.3;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
body.pane .thr-meta{margin:0;flex:0 1 auto;flex-wrap:nowrap!important;gap:5px!important;white-space:nowrap;overflow:hidden;min-width:0}
body.pane .thr-meta .small{font-size:10px}
body.pane .thr-meta .pill-st{font-size:9.5px;padding:0 5px;line-height:15px}
body.pane .thr-meta .tag.ord{margin-left:0!important;min-height:15px!important;padding:0 4px!important;font-size:9.5px!important;flex:none}
body.pane .thr-new{font-size:9px;padding:0 5px}
body.pane .thr-b{padding:0 5px 1px}
body.pane .thr-b .bb,body.pane .thr-peek .bb{margin:3px 0!important}
body.pane .thr-more{margin:1px 0 3px 0!important;min-height:17px!important;padding:0 6px!important;font-size:10px!important;border-radius:4px}
body.pane .thr-more+.thr-more{margin-left:4px!important}
body.pane .thr-r{padding:3px 5px!important;gap:4px;flex-wrap:nowrap!important}
/* Tasks tab */
body.pane .chp-tasks{padding:0}
body.pane .tk{padding:3px 8px;gap:8px}
body.pane .tk-m{display:flex;align-items:center;gap:8px;min-width:0}
body.pane .tk-t{display:block;flex:1 1 0;min-width:0;font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
body.pane .tk-s{margin:0;flex:none;gap:5px}
body.pane .tk-s .pill-st{font-size:9.5px;padding:0 5px;line-height:15px}
body.pane .tk-s .small{font-size:10px}
body.pane .tk-rn{min-height:18px!important;padding:0 6px!important;font-size:10px!important}
body.pane .tk-go{font-size:15px;line-height:1}
/* touch (the phone shows one pane): keep tap targets usable */
@media (pointer:coarse){
  body.pane #mvPMax{display:none!important}
  body.pane .chp-h{height:40px;min-height:40px!important}
  body.pane .chp-h .chp-ib{width:34px!important;height:34px!important;flex-basis:34px!important}
  body.pane .chp-h .chp-ib svg{width:18px!important;height:18px!important}
  body.pane .chp-t{font-size:14px}
  body.pane .chp-btn.stop{height:30px;padding:0 9px!important}
  body.pane .chp-h .chp-tabs{height:28px}body.pane .chp-h .chp-tabs button{height:26px;font-size:12px!important}
  body.pane .chp-row textarea,body.pane .thr-r textarea{min-height:36px;height:36px;font-size:16px;line-height:22px;padding:6px 9px}
  body.pane .chp-send,body.pane .thr-send{width:36px;height:36px;flex-basis:36px}
  body.pane .chp-tgt,body.pane .thr-tg{height:36px}
  body.pane .chp-tgt button,body.pane .thr-tg button{min-width:34px}
  body.pane .bb-b{font-size:14px!important}
  body.pane .thr-more{min-height:28px!important;font-size:11.5px!important}
  body.pane .menu button,body.pane .menu a{min-height:38px!important;font-size:14px!important}
  body.pane .chp-dlg button{min-height:36px!important}
}
"""

JS = r"""
/* ===== multiview (2026-12-07): parent side; see dashboard/multiview.py ===== */
const MV={panes:[],active:'',seq:0,prev:'chats',rep:'',rows:[],layout:'auto',max:'',wide:false,board:1}, MV_KEY='mvPanes1', MV_BOARDS=4;
/* 2026-12-29: up to 4 separate multiviews, each with its own panes + layout (another set of tasks one tap away).
   View 1 keeps the old key; view N uses 'mvPanes1:N'. Ctrl + Alt + 1..4 switches. */
function mvStoreKey(b){b=b||MV.board;return b===1?MV_KEY:MV_KEY+':'+b;}
function mvPid(){return (MV.board===1?'p':'b'+MV.board+'p')+(++MV.seq);}
function mvBoardCount(b){try{return ((JSON.parse(localStorage.getItem(mvStoreKey(b))||'{}').panes)||[]).length;}catch(e){return 0;}}
function mvBoardsRender(){const el=$('mvBoards');if(!el)return;let top=2;for(let b=3;b<=MV_BOARDS;b++)if(mvBoardCount(b)||MV.board>=b)top=b;
  let h='';for(let b=1;b<=top;b++){const n=b===MV.board?MV.panes.length:mvBoardCount(b);
    h+='<button class="mv-bd'+(b===MV.board?' on':'')+'" role="tab" aria-selected="'+(b===MV.board)+'" data-b="'+b+'" title="Multiview '+b+(n?' ('+n+' pane'+(n>1?'s':'')+')':' (empty)')+' \u00b7 Ctrl + Alt + '+b+'">'+b+'</button>';}
  if(top<MV_BOARDS)h+='<button class="mv-bd add" data-b="'+(top+1)+'" title="Another multiview">+</button>';
  el.innerHTML=h;}
function mvBoard(b){b=Math.max(1,Math.min(MV_BOARDS,+b||1));if(b===MV.board)return;mvSave();
  $('mvGrid').querySelectorAll('.mv-pane').forEach(e=>e.remove());MV.max='';MV.board=b;
  try{localStorage.setItem('mvBoard',String(b));}catch(e){}
  MV.panes=[];MV.active='';MV.seq=0;mvLoad();mvRender();toast('Multiview '+b+(MV.panes.length?'':': empty, add chats with + add'));}
function mvLoad(){try{const j=JSON.parse(localStorage.getItem(mvStoreKey())||'{}');
  MV.panes=(j.panes||[]).filter(p=>p&&p.id&&p.name).slice(0,6);MV.active=j.active||'';MV.seq=+j.seq||MV.panes.length;
  MV.layout=['auto','cols','rows','main','grid'].includes(j.layout)?j.layout:'auto';MV.wide=!!j.wide;}catch(e){}}
function mvSave(){try{localStorage.setItem(mvStoreKey(),JSON.stringify({panes:MV.panes,active:MV.active,seq:MV.seq,layout:MV.layout,wide:MV.wide}));}catch(e){}}
function mvMax(){return narrow.matches||innerWidth>=1800?6:4;}
function mvSrc(p){if(p.name==='__new')return '/?pane='+encodeURIComponent(p.id)+(T?'&t='+encodeURIComponent(T):'')+'#new';
  return '/?pane='+encodeURIComponent(p.id)+(T?'&t='+encodeURIComponent(T):'')+'#chats/chat/'+encodeURIComponent(p.name)+(p.host?'@'+p.host:'');}
function mvEl(id){return $('mvGrid').querySelector('.mv-pane[data-id="'+id+'"]');}
function mvWin(id){const e=mvEl(id), f=e&&e.querySelector('iframe');try{return f&&f.contentWindow||null;}catch(e2){return null;}}
function mvRender(){
  const g=$('mvGrid'), nar=narrow.matches, n=MV.panes.length;
  if(n&&!MV.panes.some(p=>p.id===MV.active))MV.active=MV.panes[0].id;
  const want=nar?MV.panes.filter(p=>p.id===MV.active):MV.panes, ids=new Set(want.map(p=>p.id));
  g.querySelectorAll('.mv-pane').forEach(e=>{if(!ids.has(e.dataset.id))e.remove();});
  want.forEach(p=>{let e=mvEl(p.id);
    if(!e){e=document.createElement('div');e.className='mv-pane';e.dataset.id=p.id;
      const f=document.createElement('iframe');f.title=p.label||p.name;f.name='mv-'+p.id;f.src=mvSrc(p);e.appendChild(f);g.appendChild(e);}
    e.style.order=String(MV.panes.indexOf(p));  // never move an iframe in the DOM (it would reload): order only
    e.classList.toggle('on',p.id===MV.active);});
  let add=g.querySelector('.mv-add'); const need=n===0;  // dense: no empty "add chat" cell next to open panes (the bar has + add)
  if(need&&!add){add=document.createElement('button');add.className='mv-add';add.type='button';add.style.order='99';add.onclick=()=>mvPick('');
    add.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg><span>add chat</span><small>people, tasks, sessions, Teams</small>';
    g.appendChild(add);}
  else if(!need&&add)add.remove();
  g.dataset.n=String(Math.max(1,n+(need?1:0)));
  if(MV.max&&!ids.has(MV.max))MV.max='';
  g.classList.toggle('maxed',!!MV.max&&!nar); g.querySelectorAll('.mv-pane').forEach(e=>e.classList.toggle('max',!nar&&e.dataset.id===MV.max));
  mvLay();
  $('mvLay').querySelectorAll('[data-l]').forEach(b=>b.setAttribute('aria-checked',String(b.dataset.l===MV.layout)));
  $('mvWide').setAttribute('aria-pressed',String(MV.wide)); document.body.classList.toggle('mvwide',MV.wide);
  $('mvN').textContent=n+' of '+mvMax()+' panes';
  $('mvAddBtn').disabled=n>=mvMax();
  $('mvTabs').innerHTML=MV.panes.map(p=>'<button class="mv-tab'+(p.id===MV.active?' on':'')+'" role="tab" aria-selected="'+(p.id===MV.active)+'" data-id="'+esc(p.id)+'"><span>'+esc(p.label||p.name)+
    '</span><i data-x="'+esc(p.id)+'" role="button" aria-label="Close pane">&times;</i></button>').join('');
  try{mvBoardsRender();}catch(e){}
}
/* dense: the grid always fills the whole area. auto = 1-2 side by side, 3 = one large + two stacked (three columns on a
   wide screen), 4+ = two rows where a short row's panes stretch (5 = 3 + 2). The picker forces columns / rows / 1+rest / grid. */
function mvLay(){
  const g=$('mvGrid'), n=MV.panes.length, els=MV.panes.map(p=>mvEl(p.id));
  g.querySelectorAll('.mv-pane').forEach(e=>{e.style.gridColumn='';e.style.gridRow='';});
  g.style.gridTemplateColumns=g.style.gridTemplateRows='';
  if(narrow.matches||n<1||els.some(e=>!e))return;
  let L=MV.layout||'auto'; if(L==='auto')L=n<=2?'cols':n===3?(innerWidth>=1700?'cols':'main'):'grid';
  if(n<3&&(L==='main'||L==='grid'))L='cols';
  MV.lay=L; MV.top=L==='grid'?Math.ceil(n/2):0;  // for Alt + arrows (move a pane)
  const fr=k=>'repeat('+k+',minmax(0,1fr))';
  if(L==='cols'){g.style.gridTemplateColumns=fr(n);g.style.gridTemplateRows=fr(1);}
  else if(L==='rows'){g.style.gridTemplateColumns=fr(1);g.style.gridTemplateRows=fr(n);}
  else if(L==='main'){g.style.gridTemplateColumns='minmax(0,1.2fr) minmax(0,1fr)';g.style.gridTemplateRows=fr(n-1);
    els.forEach((e,i)=>{e.style.gridColumn=i?'2':'1';if(!i)e.style.gridRow='1 / -1';});}
  else{const top=Math.ceil(n/2), bot=n-top; let k=top*bot; for(let d=top;d>1;d--)if(top%d===0&&bot%d===0){k=top*bot/d;break;}
    g.style.gridTemplateColumns=fr(k);g.style.gridTemplateRows=fr(2);
    els.forEach((e,i)=>{e.style.gridColumn='span '+(i<top?k/top:k/bot);});}
}
function mvMaxToggle(id){MV.max=MV.max===id?'':id; if(MV.max)MV.active=id; mvRender(); return MV.max===id;}
/* called by the panes (same origin) */
function mvFocus(id){if(MV.active===id)return;MV.active=id;$('mvGrid').querySelectorAll('.mv-pane').forEach(e=>e.classList.toggle('on',e.dataset.id===id));mvSave();}
function mvClosePane(id){const i=MV.panes.findIndex(p=>p.id===id);if(i<0)return;MV.panes.splice(i,1);
  if(MV.active===id)MV.active=(MV.panes[Math.min(i,MV.panes.length-1)]||{}).id||'';mvSave();mvRender();}
function mvActData(){return lastAct;}
function mvRows(){
  const d=lastAct||{}, ws=d.workers||[], out=[];
  const st=l=>l.some(w=>stCls(w)==='needs')?'needs':l.some(w=>stCls(w)==='work')?'work':l.some(w=>w.live)?'idle':'end';
  people(ws).forEach(p=>out.push({name:'person:'+p.name,host:'',label:p.name,sub:p.ws.length+(p.ws.length>1?' tasks':' task'),kind:'person',
    t:Math.max(0,...p.ws.map(w=>lastMsg(w).t||0)),color:ppColor(p.name),cls:st(p.ws),search:(p.name+' '+p.ws.map(w=>(w.ask||'')+' '+w.name).join(' ')).toLowerCase()}));
  ws.filter(w=>w.status!=='starting').forEach(w=>{const who=personOf(w), tm=/^TEAMS-/.test(w.name);
    out.push({name:w.name,host:w.host||'',label:firstName(who)+': '+shortTitle(w),title:who,sub:shortTitle(w),kind:tm?'teams':'task',t:lastMsg(w).t||0,color:ppColor(who),cls:stCls(w),
      search:(who+' '+(w.ask||'')+' '+w.name+(tm?' teams':'')).toLowerCase()});});
  (d.sessions||[]).filter(x=>!/^ORDER-/.test(x.name)).forEach(x=>out.push({name:x.name,host:x.host||'',label:x.label?nmLab(OWNER,x.label):x.name,
    sub:(x.label?x.name+' ':'')+(x.host&&x.host!==HOST?'on '+x.host:''),kind:'session',t:x.act||0,color:'var(--p-claude)',cls:x.working?'work':'idle',
    search:(x.name+' '+(x.label||'')+' session').toLowerCase()}));
  return out;
}
function mvPickRender(){
  const fa=document.activeElement, fi=fa&&fa.classList&&fa.classList.contains('rc')?[...$('mvPkL').querySelectorAll('.rc')].indexOf(fa):-1;
  mvPickRender0(); if(fi>=0){const L=$('mvPkL').querySelectorAll('.rc'); if(L[fi])L[fi].focus({preventScroll:true});}  // keep the keyboard place on refresh
}
function mvPickRender0(){
  const q=$('mvQ').value.trim().toLowerCase(), open=new Set(MV.panes.map(p=>p.name+'@'+(p.host||'')));
  const all=mvRows().filter(r=>!q||r.search.includes(q)); MV.rows=[];
  const sec=(k,title,lim)=>{const l=all.filter(r=>k.includes(r.kind)).sort((a,b)=>b.t-a.t).slice(0,lim); if(!l.length)return '';
    return '<div class="cl-div">'+title+'</div>'+l.map(r=>{const i=MV.rows.push(r)-1, op=open.has(r.name+'@'+r.host), ttl=r.title||r.label;
      return '<div class="rc'+(op?' open':'')+'" role="button" tabindex="0" data-i="'+i+'" data-kind="'+r.kind+'"><div class="rc-av" style="background:'+r.color+'">'+esc((ttl[0]||'?').toUpperCase())+
        '<span class="rc-dot '+r.cls+'"></span></div><div class="rc-m"><div class="rc-top"><span class="rc-name">'+esc(ttl)+'</span>'+
        (r.kind==='teams'?'<span class="mv-k t">Teams</span>':'')+(op?'<span class="mv-k">open</span>':'')+'<span class="rc-time">'+rowTime(r.t)+'</span></div>'+
        '<div class="rc-bot"><span class="rc-pv">'+esc(r.sub||'')+'</span></div></div></div>';}).join('');};
  $('mvPkL').innerHTML='<div class="rc rc-new" role="button" tabindex="0" data-new="1"><div class="rc-av" style="background:var(--accent,#5b8cff)">+</div><div class="rc-m"><div class="rc-top"><span class="rc-name">New task</span><span class="rc-time">Alt + N</span></div><div class="rc-bot"><span class="rc-pv">Start a new Claude worker in this pane</span></div></div></div>'+((sec(['person'],'People',40)+sec(['task','teams'],'Tasks',q?80:30)+sec(['session'],'Sessions',30))||
    (lastAct?'<div class="cl-empty">No chats match.</div>':ldrHtml('Loading chats\u2026')));
}
function mvPick(rep){
  if(!rep&&MV.panes.length>=mvMax()){toast('All '+mvMax()+' panes are in use: close one first');return;}
  MV.rep=rep||''; $('mvPkT').textContent=rep?'change chat':'add chat'; $('mvQ').value=''; mvPickRender(); $('mvPick').hidden=false;
  setTimeout(()=>{try{$('mvQ').focus();}catch(e){}},30);
}
function mvPickClose(){$('mvPick').hidden=true;MV.rep='';MV.openMode=false;}
// 2026-12-08: a pane that shows the New task form; after Start it becomes that task's chat (mvSetPane from the pane)
function mvNewPane(){
  if(!mvOn){mvToggle();setTimeout(mvNewPane,80);return;}
  mvPickClose();
  if(MV.panes.length>=mvMax()){toast('All '+mvMax()+' panes are in use: close one first (Alt + -)');return;}
  const p={id:mvPid(),name:'__new',host:'',label:'New task'}; MV.panes.push(p); MV.active=p.id; mvSave(); mvRender();
  setTimeout(()=>{const w=mvWin(p.id);try{w.focus();w.document.getElementById('ntText').focus();}catch(e){}},700);
}
window.mvSetPane=a=>{const p=MV.panes.find(x=>x.id===a.id); if(!p)return; p.name=a.name; p.host=a.host||''; p.label=a.label||a.name; mvSave();
  const t=$('mvTabs'); if(t)mvRender();};
function mvPickKeys(e){
  const L=[...$('mvPkL').querySelectorAll('.rc')]; if(!L.length)return;
  const i=L.indexOf(document.activeElement);
  if(e.key==='ArrowDown'){e.preventDefault();(i<0?(L[1]||L[0]):(L[i+1]||L[0])).focus();}
  else if(e.key==='ArrowUp'){e.preventDefault();if(i<=0)$('mvQ').focus();else L[i-1].focus();}
}
function mvAdd(r){
  const dup=MV.panes.find(p=>p.name===r.name&&(p.host||'')===(r.host||''));
  if(dup){MV.active=dup.id;mvSave();mvRender();toast('Already open: '+(dup.label||dup.name));return;}
  const p={id:mvPid(),name:r.name,host:r.host||'',label:r.label||r.name}, i=MV.rep?MV.panes.findIndex(x=>x.id===MV.rep):-1;
  if(i>=0)MV.panes[i]=p; else{if(MV.panes.length>=mvMax())return;MV.panes.push(p);}
  MV.active=p.id; mvSave(); mvRender();
}
function mvWakeAll(){MV.panes.forEach(p=>{const w=mvWin(p.id);try{if(w&&w.mvWake)w.mvWake();}catch(e){}});}
/* go() calls this on every navigation: sec === 'multi' shows the grid */
function mvShow(on){
  if(!mvReady||PANE||on===mvOn)return;
  mvOn=on; document.body.classList.toggle('mvx',on);
  $('mvBtn').classList.toggle('mvon',on); ['mvBtn','mvBtn2'].forEach(i=>$(i).setAttribute('aria-pressed',String(on)));
  if(on){
    if(MV.board===1&&!MV.panes.length&&!MV.seq&&CH.name&&(!$('chp').hidden||CH.parked)){  // first time: start with the chat that is open
      const per=CH.mode==='person'?CH.person:(CH.back&&CH.back.person)||null;
      MV.panes.push(per?{id:mvPid(),name:'person:'+per.name,host:'',label:per.name}:{id:mvPid(),name:CH.name,host:CH.host||'',label:chLabel()||CH.name});
      MV.active=MV.panes[0].id; mvSave();}
    mvRender(); mvWakeAll(); if(!MV.panes.length)mvPick('');
  }else{mvPickClose(); if(CH.name&&!$('chp').hidden)chPoll(false);}
}
function mvToggle(){
  if(sec!=='multi'){MV.prev=sec==='chats'&&clFilter==='needs'?'needs':view; go('multi'); return;}
  go(MV.prev&&MV.prev!=='multi'?MV.prev:'chats');
  if(sec==='chats'&&CH.name&&!$('chp').hidden)try{history.replaceState(history.state,'','#chats/chat/'+encodeURIComponent(CH.name)+(CH.host?'@'+CH.host:''));}catch(e){}
}
if(!PANE){
  try{MV.board=Math.max(1,Math.min(MV_BOARDS,+localStorage.getItem('mvBoard')||1));}catch(e){}
  mvLoad();
  $('mvBoards').addEventListener('click',e=>{const b=e.target.closest('[data-b]');if(b)mvBoard(b.dataset.b);});
  addEventListener('keydown',e=>{if(mvOn&&e.ctrlKey&&e.altKey&&/^Digit[1-4]$/.test(e.code)){e.preventDefault();mvBoard(+e.code.slice(5));}});
  $('mvBtn').onclick=mvToggle; $('mvBtn2').onclick=mvToggle; $('mvExit').onclick=mvToggle;
  document.body.appendChild($('mvPick'));  // 2026-12-08: the chat list must show on every page (Ctrl + K), not only inside multiview
  $('mvAddBtn').onclick=()=>mvPick(''); $('mvNewBtn').onclick=mvNewPane; $('mvPkX').onclick=mvPickClose;
  $('mvLay').addEventListener('click',e=>{const b=e.target.closest('[data-l]');if(!b)return;MV.layout=b.dataset.l;MV.max='';mvSave();mvRender();});
  $('mvWide').onclick=()=>{MV.wide=!MV.wide;mvSave();mvRender();};
  addEventListener('keydown',e=>{if(e.key==='Escape'&&mvOn&&MV.max&&$('mvPick').hidden){MV.max='';mvRender();}});
  /* 2026-12-07: keys to switch panes; scheme in Settings > Shortcuts (localStorage mvKeys) */
  const kSel=()=>{const v=localStorage.getItem('mvKeys')||'alt';document.querySelectorAll('#kOpts input').forEach(i=>i.checked=i.value===v);};
  kSel(); $('kOpts').addEventListener('change',e=>{try{localStorage.setItem('mvKeys',e.target.value);}catch(x){}toast('Saved');});
  window.mvKey=k=>{
    // 2026-12-08: Alt + "+" add a chat, Alt + "-" close the active chat, Alt + 0 replace it (any key scheme, not Off)
    if(!$('mvPick').hidden&&!$('mvPick').contains(document.activeElement)&&/^(ArrowDown|ArrowUp)$/.test(k.key)){
      mvPickKeys({key:k.key,preventDefault(){}});return true;}  // list open but focus elsewhere: arrows still move in it
    if((localStorage.getItem('mvKeys')||'alt')!=='off'&&$('mvPick').hidden){
      // Ctrl + K: find a chat (in multiview: add it as a pane; elsewhere: open it). Alt + N: new task. Alt + M: multiview on/off
      if(k.ctrl&&!k.alt&&!k.shift&&(k.key==='k'||k.key==='K')){if(mvOn)mvPick('');else{MV.openMode=true;MV.rep='';$('mvPkT').textContent='open chat';$('mvQ').value='';mvPickRender();$('mvPick').hidden=false;setTimeout(()=>$('mvQ').focus(),30);}return true;}
      if(k.alt&&!k.ctrl&&k.code==='KeyN'){if(mvOn)mvNewPane();else go('new');return true;}
      if(k.alt&&!k.ctrl&&k.code==='KeyM'){mvToggle();return true;}
    }
    if(k.alt&&!k.ctrl&&(localStorage.getItem('mvKeys')||'alt')!=='off'&&$('mvPick').hidden){
      const add=k.code==='Equal'||k.code==='NumpadAdd'||k.key==='+', rm=k.code==='Minus'||k.code==='NumpadSubtract'||k.key==='-',
            rep=k.code==='Digit0'||k.code==='Numpad0';
      if(add){if(!mvOn){mvToggle();setTimeout(()=>{if(MV.panes.length&&$('mvPick').hidden)mvPick('');},80);}else mvPick('');return true;}
      if(rm&&mvOn&&MV.panes.length){const a=MV.panes.find(p=>p.id===MV.active)||MV.panes[MV.panes.length-1];
        mvClosePane(a.id);toast('Closed '+(a.label||a.name));return true;}
      if(rep&&mvOn&&MV.panes.length){mvPick(MV.active||MV.panes[0].id);return true;}
      // 2026-12-09: Alt + arrow keys move the active pane across the split (swap with its neighbour)
      if(/^Arrow(Left|Right|Up|Down)$/.test(k.key)&&!k.shift&&mvOn&&MV.panes.length>1&&!narrow.matches){
        const n=MV.panes.length, i=Math.max(0,MV.panes.findIndex(p=>p.id===MV.active)), d=k.key.slice(5), L=MV.lay||'cols';
        let j=-1;
        if(L==='grid'&&(d==='Up'||d==='Down')){const t=MV.top||Math.ceil(n/2);
          j=d==='Up'?(i>=t?Math.min(i-t,t-1):-1):(i<t?Math.min(i+t,n-1):-1);}
        else if(L==='main'&&(d==='Left'||d==='Right'))j=d==='Left'?(i>0?0:-1):(i===0?1:-1);
        else j=(d==='Left'||d==='Up')?i-1:i+1;
        if(j<0||j>=n||j===i){toast('Already at the edge');return true;}
        const a=MV.panes[i]; MV.panes[i]=MV.panes[j]; MV.panes[j]=a;
        if(MV.max)MV.max=''; mvSave(); mvRender(); return true;}
    }
    if(!mvOn||!MV.panes.length||!$('mvPick').hidden)return false;
    // 2026-12-09: Page Up / Page Down, Ctrl + Home / End scroll the ACTIVE pane's messages (also when typing in a pane)
    if(((k.key==='PageUp'||k.key==='PageDown')&&!k.alt&&!k.ctrl&&!k.shift)||((k.key==='Home'||k.key==='End')&&k.ctrl&&!k.alt&&!k.shift)){
      const w=mvWin(MV.active);try{if(w&&w.chScrollKey)return !!w.chScrollKey(k.key);}catch(x){}return false;}
    const sc=localStorage.getItem('mvKeys')||'alt', n=MV.panes.length, i=Math.max(0,MV.panes.findIndex(p=>p.id===MV.active));
    let to=-1; const dig=/^Digit([1-6])$/.exec(k.code||'');
    if(sc==='alt'&&k.alt&&!k.ctrl){if(dig)to=+dig[1]-1;else if(k.code==='BracketRight')to=(i+1)%n;else if(k.code==='BracketLeft')to=(i-1+n)%n;}
    else if(sc==='tab'&&k.key==='Tab'&&!k.alt&&!k.ctrl)to=k.shift?(i-1+n)%n:(i+1)%n;
    else if(sc==='ctrl'&&k.ctrl&&k.shift&&!k.alt){if(dig)to=+dig[1]-1;else if(k.key==='ArrowRight')to=(i+1)%n;else if(k.key==='ArrowLeft')to=(i-1+n)%n;}
    if(to<0||to>=n)return false;
    const p=MV.panes[to]; if(MV.max&&MV.max!==p.id){MV.max='';mvRender();}
    mvFocus(p.id); mvSave(); if(innerWidth<760)mvRender();
    setTimeout(()=>{const w=mvWin(p.id);try{w.focus();const b=w.document.querySelector('#chpIn:not([disabled])')||w.document.querySelector('.thr-reply textarea,textarea');if(b)b.focus();}catch(x){}},innerWidth<760?250:0);
    return true;};
  addEventListener('keydown',e=>{if(mvKey({key:e.key,code:e.code,alt:e.altKey,ctrl:e.ctrlKey||e.metaKey,shift:e.shiftKey})){e.preventDefault();e.stopPropagation();}},true);
  $('mvPick').addEventListener('click',e=>{if(e.target===$('mvPick')){mvPickClose();return;}
    const el=e.target.closest('.rc'); if(!el)return;
    if(el.dataset.new){const rep=MV.rep; mvPickClose(); if(rep){const i=MV.panes.findIndex(x=>x.id===rep); if(i>=0)MV.panes.splice(i,1);} mvNewPane(); return;}
    const r=MV.rows[+el.dataset.i]; if(!r)return;
    if(MV.openMode){mvPickClose(); if(/^person:/.test(r.name)){const pp=people((lastAct||{}).workers||[]).find(x=>'person:'+x.name===r.name); if(pp)chatOpenPerson(pp);} else chatOpen(r.name,r.host||''); return;}
    mvAdd(r); mvPickClose();});
  $('mvPick').addEventListener('keydown',e=>{if(e.key==='Escape'){e.preventDefault();e.stopPropagation();mvPickClose();}
    else if((e.key==='Enter'||e.key===' ')&&e.target.classList.contains('rc')){e.preventDefault();e.target.click();}
    else if(e.key==='Enter'&&e.target===$('mvQ')){const f=$('mvPkL').querySelector('.rc:not(.open):not(.rc-new)')||$('mvPkL').querySelector('.rc');if(f)f.click();}
    else mvPickKeys(e);});
  $('mvQ').addEventListener('input',mvPickRender);
  $('mvTabs').addEventListener('click',e=>{const x=e.target.closest('[data-x]');if(x){e.stopPropagation();mvClosePane(x.dataset.x);return;}
    const b=e.target.closest('.mv-tab');if(b){MV.active=b.dataset.id;mvSave();mvRender();}});
  let mvRT=null; addEventListener('resize',()=>{if(!mvOn)return;clearTimeout(mvRT);mvRT=setTimeout(mvRender,150);});
  /* one activity poll (this page, 30 s) feeds every pane */
  const mvAct0=onActivity;
  onActivity=function(d,n){mvAct0(d,n);
    if(!$('mvPick').hidden)mvPickRender();
    if(mvOn)MV.panes.forEach(p=>{const w=mvWin(p.id);try{if(w&&w.mvActivity)w.mvActivity(d);}catch(e){}});};
  mvReady=true; if(sec==='multi')mvShow(true);
}
/* ----- pane side: this page inside an iframe of the multiview grid ----- */
if(PANE){
  const P=parent!==window?parent:null, call=(f,a)=>{try{if(P&&P[f])return P[f](a);}catch(e){}};
  const hd=document.querySelector('.chp-h'), mk=(id,title,svg,fn)=>{const b=document.createElement('button');b.className='chp-ib mv-pb';b.id=id;b.title=title;
    b.setAttribute('aria-label',title);b.innerHTML=svg;b.onclick=e=>{e.stopPropagation();fn();};hd.insertBefore(b,$('chpMenu'));};
  mk('mvPMax','Maximize / restore this pane (or double-click the header)','<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 4H4v5M15 4h5v5M9 20H4v-5M15 20h5v-5"/></svg>',()=>call('mvMaxToggle',PANE));
  hd.addEventListener('dblclick',e=>{if(e.target.closest('button,a,.menu,.chp-tabs'))return;e.preventDefault();try{getSelection().removeAllRanges();}catch(x){}call('mvMaxToggle',PANE);});
  /* dense: Timeline | Tasks sit in the header row, the Claude / Chat / Teams switch inside the composer row */
  hd.insertBefore($('chpTabs'),$('chpActs')); {const ti=$('chpIn'),tw=ti.closest('.mic-wrap')||ti;$('chpRow').insertBefore($('chpTgt'),tw);}
  mk('mvPSwap','Change the chat in this pane','<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M7 7h11l-3-3M17 17H6l3 3"/></svg>',()=>call('mvPick',PANE));
  mk('mvPX','Close this pane','<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>',()=>call('mvClosePane',PANE));
  $('cvEmpty').innerHTML='<h2>opening</h2><p><button class="btn sm primary" id="mvPE1" title="This chat may no longer be in the list">Pick another chat</button> <button class="btn sm" id="mvPE2">Close pane</button></p>';
  $('mvPE1').onclick=()=>call('mvPick',PANE); $('mvPE2').onclick=()=>call('mvClosePane',PANE);
  const foc=()=>call('mvFocus',PANE);
  addEventListener('keydown',e=>{if(call('mvKey',{key:e.key,code:e.code,alt:e.altKey,ctrl:e.ctrlKey||e.metaKey,shift:e.shiftKey})){e.preventDefault();e.stopPropagation();}},true);
  addEventListener('focus',foc); document.addEventListener('pointerdown',foc,true); document.addEventListener('focusin',foc);
  if(location.hash==='#new'){const pg=document.querySelector('.pg[data-pg="new"]');
    if(pg&&!$('mvNX')){const x=document.createElement('button');x.id='mvNX';x.className='mv-nx';x.title='Close this pane';x.setAttribute('aria-label','Close this pane');
      x.innerHTML='<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>';
      x.onclick=e=>{e.stopPropagation();call('mvClosePane',PANE);};pg.appendChild(x);}
    document.body.classList.add('pane-new');setTimeout(()=>{try{$('ntText').focus();}catch(e){}},300);}
  window.mvPaneStarted=(name,host)=>{document.body.classList.remove('pane-new');call('mvSetPane',{id:PANE,name,host,label:name});};
  window.mvWake=()=>{if(!CH.name||$('chp').hidden)return;chPoll(false);if(Date.now()-(CH.chatAt||0)>30000)chThread();};
  window.mvActivity=d=>{try{renderActivity(JSON.parse(JSON.stringify(d)));if(CH.name&&!$('chp').hidden)chHeader();}catch(e){}};
  /* theme sync from the parent: themes.py listens for the 'storage' event on every page */
  const d0=call('mvActData'); if(d0)window.mvActivity(d0); else loadActivity();
  if(!P)setInterval(()=>{if(document.visibilityState==='visible')loadActivity();},30000);  // opened on its own: poll like the full page
  setTimeout(()=>loadGroups(),1500);
}
"""
