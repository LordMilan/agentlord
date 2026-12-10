"""UI pass 2 (2026-12-07, "ui2"): one button system, labelled toggle switches, phone declutter.

CSS only (+ a tiny JS hook), loaded after every other layer (ui.CSS ... neon.CSS, home.CSS). No endpoint, id or behaviour
change: it restyles the existing controls and the few action links that became <button>s in ui.py / chatui.py /
activity.py / home.py.

Button system (neon terminal: mono, squared, subtle glow on hover, focus ring, disabled + aria-busy states):
  .btn                 secondary (default)
  .btn.primary         the main action of a block
  .btn.ghost           low-emphasis (show more, collapse, logs view, cancel)
  .btn.danger          destructive (Stop, All off, Turn off); keeps its confirm()
  .btn.warn            amber (Clear on a waiting item)
  .btn.sm              small size (>= 30 px desktop, >= 40 px on phones)
Segmented switches (.chp-tgt, .thr-tg) and filter chips (.cl-chips, .lchips) share the same tokens.
Labelled switch .tsw: [o-- DM on] green when on, grey when off, the state text inside.
"""

CSS = r"""
/* ===================== ui2: button system ===================== */
:root{--b-r:6px;--b-h:36px;--b-hs:30px}
.btn,.thr-more,.rp-x,.rc-clr,.nd-form button,.chp-dlg button,.sess-chats button,.hx-btn,.gx-back,button.tag.ord{
  display:inline-flex;align-items:center;justify-content:center;gap:6px;min-height:var(--b-h);padding:6px 14px;margin:0;
  border-radius:var(--b-r)!important;border:1px solid var(--border-strong,var(--border));background:var(--surface-2);color:var(--text);
  font:600 12.5px/1.2 var(--mono)!important;letter-spacing:.02em;text-transform:none;text-decoration:none;white-space:nowrap;cursor:pointer;
  box-shadow:none;transition:border-color .12s,box-shadow .12s,color .12s,background-color .12s;-webkit-tap-highlight-color:transparent}
.btn:hover:not(:disabled),.thr-more:hover,.rp-x:hover,.nd-form button:hover:not(:disabled),.chp-dlg button:hover,.sess-chats button:hover,.gx-back:hover,button.tag.ord:hover{
  border-color:var(--accent);color:var(--accent);box-shadow:0 0 0 1px var(--accent-ring),0 0 14px -5px var(--accent)}
.btn:active:not(:disabled){transform:translateY(1px)}
.btn:focus-visible,.thr-more:focus-visible,.rp-x:focus-visible,.nd-form button:focus-visible,.tsw:focus-visible,.hx-tile:focus-visible,
.cl-chips button:focus-visible,.lchips button:focus-visible,.subtabs button:focus-visible,.chp-tgt button:focus-visible,.thr-tg button:focus-visible,button.tag.ord:focus-visible{
  outline:2px solid var(--accent)!important;outline-offset:2px}
.btn.sm,.thr-more,.rp-x,.nd-form button,.chp-dlg button,.sess-chats button,button.tag.ord{min-height:var(--b-hs);padding:4px 11px;font-size:12px!important}
/* primary */
.btn.primary,.nd-form button.send{background:var(--accent)!important;border-color:var(--accent)!important;color:var(--bg)!important;font-weight:700!important;
  box-shadow:0 0 16px -6px var(--accent)!important}
.btn.primary:hover:not(:disabled),.nd-form button.send:hover:not(:disabled){background:var(--accent-hover)!important;color:var(--bg)!important;box-shadow:0 0 0 1px var(--accent-ring),0 0 20px -4px var(--accent)!important}
:root[data-theme=light] .btn.primary,:root[data-theme=light] .nd-form button.send{color:#fff!important}
/* ghost */
.btn.ghost,.thr-more,.rp-x.ghost{background:transparent!important;border-color:var(--border)!important;color:var(--muted)!important}
.btn.ghost:hover:not(:disabled),.thr-more:hover{color:var(--accent)!important;border-color:var(--accent)!important}
/* danger */
.btn.danger{background:var(--danger-weak)!important;border-color:color-mix(in srgb,var(--danger) 60%,transparent)!important;color:var(--danger)!important}
.btn.danger:hover:not(:disabled){border-color:var(--danger)!important;color:var(--danger)!important;box-shadow:0 0 0 1px color-mix(in srgb,var(--danger) 35%,transparent),0 0 16px -5px var(--danger)!important}
/* warn (Clear on a waiting item) */
.btn.warn,.rc-clr{background:var(--warn-weak)!important;border-color:color-mix(in srgb,var(--warn) 65%,transparent)!important;color:var(--warn)!important}
.btn.warn:hover:not(:disabled),.rc-clr:hover{border-color:var(--warn)!important;color:var(--warn)!important;box-shadow:0 0 14px -5px var(--warn)!important}
/* disabled + busy */
.btn:disabled,.nd-form button:disabled,.thr-more:disabled,.tsw:disabled{opacity:.42;cursor:not-allowed;box-shadow:none!important;transform:none}
[aria-busy=true]{cursor:progress!important}
.btn[aria-busy=true]::after,.nd-form button[aria-busy=true]::after,.tsw[aria-busy=true] .ts::after{content:"";display:inline-block;width:9px;height:9px;margin-left:4px;
  border:2px solid currentColor;border-right-color:transparent;border-radius:50%;animation:ui2spin .7s linear infinite;vertical-align:-1px}
@keyframes ui2spin{to{transform:rotate(360deg)}}
.btn svg{width:14px;height:14px;flex:none}
/* placement fixes for elements that used to be text links */
.thr-more{display:inline-flex;margin:6px 0 8px 38px}
.thr-more+.thr-more{margin-left:8px}
.rp-x{margin:6px 8px 0 0}
.cv-h .btn{margin-left:6px}.cv-h .btn.sp{margin-left:auto}
.chp-more{display:flex;justify-content:center}
#chpRH .btn{margin-left:6px;vertical-align:middle}
button.tag.ord{min-height:24px;padding:1px 8px;font-size:11px!important;border-color:color-mix(in srgb,var(--accent) 45%,var(--border))!important;color:var(--accent);background:var(--accent-weak)}
.bb-n button.tag.ord{min-height:22px;padding:0 7px;font-size:10.5px!important}
.sess-chats{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}
.sess-chats button .hs{color:var(--faint);font-weight:500}
.hx-btn{min-height:34px}

/* ===================== segmented switch: Claude | Chat as owner ===================== */
.chp-tgt,.thr-tg{display:inline-flex!important;flex-wrap:nowrap;gap:2px!important;padding:2px;border:1px solid var(--border-strong,var(--border));border-radius:8px;
  background:var(--surface-2);max-width:100%;flex-basis:auto!important;align-self:flex-start}
.chp-tgt[hidden]{display:none!important}
.chp-tgt button,.thr-tg button{display:inline-flex;align-items:center;gap:6px;min-height:30px!important;padding:2px 11px!important;border:0!important;border-radius:6px!important;
  background:transparent!important;color:var(--muted)!important;font:600 12px/1.2 var(--mono)!important;cursor:pointer;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.chp-tgt button:hover,.thr-tg button:hover{color:var(--text)!important}
.chp-tgt button[aria-checked=true],.thr-tg button[aria-checked=true]{background:var(--accent-weak)!important;color:var(--accent)!important;box-shadow:inset 0 0 0 1px var(--accent)}
.chp-tgt button.chat[aria-checked=true],.thr-tg button.chat[aria-checked=true]{background:color-mix(in srgb,var(--p-team) 18%,transparent)!important;color:var(--p-team)!important;box-shadow:inset 0 0 0 1px var(--p-team)}
.thr-tg{margin:0 0 6px!important}

/* ===================== filter chips + tabs: toggle buttons ===================== */
.cl-chips button,.lchips button{min-height:32px;border-radius:var(--b-r)!important;font:600 12.5px/1.2 var(--mono)!important;border:1px solid var(--border)!important;
  background:var(--surface-2)!important;color:var(--muted)!important;cursor:pointer;transition:border-color .12s,color .12s}
.cl-chips button:hover,.lchips button:hover{border-color:var(--accent)!important;color:var(--text)!important}
.cl-chips button[aria-selected=true],.lchips button.on{background:var(--accent-weak)!important;color:var(--accent)!important;border-color:var(--accent)!important}
.cl-chips button[aria-selected=true]::before,.cl-chips button[aria-selected=true]::after{content:none}
.lchips button.on .bn-id{color:var(--accent)}

/* ===================== labelled switch (.tsw) ===================== */
.tsws{display:flex;gap:8px;flex:none;flex-wrap:wrap;justify-content:flex-end}
.tsw{display:inline-flex;align-items:center;gap:7px;min-height:34px;padding:3px 11px 3px 4px;border-radius:99px;cursor:pointer;
  border:1px solid var(--border-strong,var(--border));background:var(--stop-weak);color:var(--muted);font:600 12px/1 var(--mono);white-space:nowrap;
  transition:background-color .15s,border-color .15s,color .15s,box-shadow .15s}
.tsw .tk{position:relative;width:34px;height:20px;flex:none;border-radius:99px;background:color-mix(in srgb,var(--stop) 45%,transparent)}
.tsw .tk::after{content:"";position:absolute;top:2px;left:2px;width:16px;height:16px;border-radius:50%;background:#cfd8d6;box-shadow:0 1px 2px rgba(0,0,0,.4);transition:left .15s}
.tsw .tl{color:var(--text)}
.tsw .ts{min-width:22px;text-transform:uppercase;letter-spacing:.06em;font-size:10.5px;color:var(--faint)}
.tsw.on{background:var(--run-weak);border-color:color-mix(in srgb,var(--run) 70%,transparent);color:var(--run)}
.tsw.on .tk{background:var(--run)}
.tsw.on .tk::after{left:16px;background:#fff}
.tsw.on .ts{color:var(--run)}
:root:not([data-theme=light]) .tsw.on{box-shadow:0 0 14px -6px var(--run)}
.tsw:hover:not(:disabled){border-color:var(--accent)}
.tsw.sm{min-height:30px}.tsw.sm .tk{width:28px;height:16px}.tsw.sm .tk::after{width:12px;height:12px}.tsw.sm.on .tk::after{left:14px}
.tsw.on:disabled{opacity:.72}
.tsw:disabled .tl::before{content:"\1F512";font-size:10px;margin-right:4px;filter:grayscale(1)}
.rbulk{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:0 0 6px;padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface-2)}
.rbulk .sp{flex:1}
#rlist .srow,#grpView .srow{gap:10px}
#rlist .sub-h:first-of-type{margin-top:10px}

/* ===================== details summaries that expand/collapse: button look ===================== */
.nt-more>summary,#aother>summary,details.fold.dbg>summary{display:inline-flex;align-items:center;gap:6px;min-height:var(--b-hs);padding:4px 11px;border:1px solid var(--border);
  border-radius:var(--b-r);font:600 12px/1.2 var(--mono);color:var(--muted);cursor:pointer;list-style:none;background:transparent}
.nt-more>summary::-webkit-details-marker,#aother>summary::-webkit-details-marker{display:none}
.nt-more>summary::before,#aother>summary::before{content:"\25B8";color:var(--accent);transition:transform .12s}
.nt-more[open]>summary::before,#aother[open]>summary::before{transform:rotate(90deg)}
.nt-more>summary:hover,#aother>summary:hover{border-color:var(--accent);color:var(--accent)}
#aother{padding:10px 12px}

/* Settings > Bots: description, connects, per-host status (2026-12-07) */
table.bots .ds.full{color:var(--muted,#9fb7b1);font-size:12.5px;line-height:1.45;margin-top:3px;max-width:62ch}
.bconn{font-size:12px;color:var(--faint);margin-top:4px;line-height:1.4}.bconn span{font-family:var(--mono,monospace);font-size:10.5px;letter-spacing:.08em;text-transform:uppercase;color:var(--g,#3dffc0);margin-right:4px}
.bhosts{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px}
.hchip{font-family:var(--mono,monospace);font-size:11px;padding:2px 8px;border-radius:999px;border:1px solid var(--line,#2a3a3a);color:var(--faint)}
.hchip.run{border-color:rgba(61,255,192,.5);color:#8ff5d2}.hchip.bad{border-color:rgba(255,77,109,.6);color:#ff9aac}
.bptr{margin-top:6px;font-size:12.5px;display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.bgrp-d{white-space:normal!important}
/* login row highlighted after a tap on the radar / verdict (Groups > Access) */
#grpView .gx-ar.hl{outline:2px solid var(--warn);outline-offset:3px;border-radius:8px;background:var(--warn-weak);transition:background-color .3s}
/* ===================== Settings: bots table actions ===================== */
table.bots .acts{gap:6px;align-items:center}

/* ===================== phone declutter (<= 759 px) ===================== */
@media (max-width:759px){
  :root{--b-h:44px;--b-hs:40px}
  html,body{font-size:15px}
  body,.pg,.cl,.cvp,.chp{max-width:100vw}
  .pg{padding:12px 10px 24px}
  .pg-in,.pg-in.narrow{max-width:100%}
  .pg h1{font-size:19px}
  .pg-h{gap:8px;margin-bottom:8px}
  .pg-h .stamp{display:none}
  .panel{padding:10px!important;margin:0 0 10px!important}
  .desc,.cdesc{font-size:13px}
  .small{font-size:12.5px}
  /* settings tabs: sticky, wrap into rows of buttons (no sideways scroll) */
  .subtabs{flex-wrap:wrap!important;overflow:visible!important;position:sticky;top:-12px;z-index:6;background:var(--bg);margin:0 -10px 10px;padding:8px 10px;gap:6px;border-bottom:1px solid var(--border)!important}
  .subtabs button{min-height:40px;padding:6px 11px;font-size:12.5px;border:1px solid var(--border)!important;border-radius:var(--b-r);margin:0}
  .subtabs button[aria-selected=true]{border-color:var(--accent)!important;background:var(--accent-weak)}
  .subtabs button[aria-selected=true]::before{content:none}
  .gx-tabs{position:static;margin:0 0 10px;padding:0;border:0!important}
  /* tiles + metrics: two columns */
  .tiles{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin-bottom:10px}
  .tile{padding:8px 10px}.tile .v{font-size:17px}
  .metrics{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}
  /* bots: one item per row, actions in a row under it */
  .bgrp{margin-bottom:10px}
  .bgrp-h{padding:8px 10px 6px}
  table.bots tr{padding:10px 8px;gap:4px 8px}
  table.bots .acts{gap:6px}
  table.bots .acts .btn{flex:1 1 auto;min-width:0}
  table.bots .small{font-size:12px;overflow-wrap:anywhere}
  .vhead{gap:6px 8px}
  #botbulk .btn{min-height:40px}
  /* reply switches: name on top, switches under it, full width */
  #rlist .srow,#grpView .srow{flex-wrap:wrap;align-items:flex-start;padding:10px 2px}
  #rlist .srow .who,#grpView .srow .who{flex:1 1 60%}
  .tsws{flex:1 1 100%;justify-content:flex-start}
  .tsw{min-height:40px;padding:4px 14px 4px 5px;font-size:13px}
  .rbulk .small{flex:1 1 100%}.rbulk .sp{display:none}.rbulk .btn{flex:1 1 40%}
  /* notifications / lease rows: full-width buttons */
  #notifP .row .btn,#lease>.row .btn{flex:1 1 100%}
  #nInfo,#ljob{overflow-wrap:anywhere}
  /* logs */
  .lgrp{gap:6px}.lchips button.lc{flex:1 1 calc(50% - 6px);min-width:0;min-height:44px}
  .lchips button.lc .bn-l,.lchips button.lc .bn-id{max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  pre.log{max-height:55vh;font-size:12px!important;padding:10px!important}
  /* connections + groups */
  .cn-grid{grid-template-columns:minmax(0,1fr)!important}
  .gx-kv{flex-wrap:wrap}.gx-kv b{overflow-wrap:anywhere;min-width:0}
  .gx-pre{white-space:pre-wrap!important;overflow-wrap:anywhere}
  .gx-tags{flex-wrap:wrap}
  /* chat list: tighter rows, chips wrap (no sideways scroll), sticky top */
  .cl-h{padding:10px 10px 6px 14px}
  .cl-search{margin:2px 10px 6px}
  .cl-chips{flex-wrap:wrap;overflow:visible;padding:0 10px 8px;gap:6px}
  .cl-chips button{min-height:40px;padding:0 12px;flex:1 1 auto}
  .rc{padding:9px 10px 9px 12px;gap:10px}
  .rc-av{width:42px;height:42px;font-size:16px}
  .rc:after{left:64px}
  .rc-name{font-size:15px}.rc-pv{font-size:13.5px}
  .rc-clr{min-height:40px!important}
  /* conversation + person/thread views */
  .chp-h{padding:8px 8px;padding-top:max(8px,env(safe-area-inset-top));gap:8px}
  .chp-t{font-size:15px}
  .chp-body{padding-left:8px!important;padding-right:8px!important}
  .thr{margin:0 0 10px!important;max-width:100%}
  .thr-h{padding:8px 10px!important}
  .thr-meta{flex-wrap:wrap;gap:4px 6px}
  .thr-meta .tag.ord{margin-left:0}
  .thr-topic{overflow-wrap:anywhere}
  .thr-more{margin:6px 0 8px 8px}
  .thr-r{padding:8px!important;flex-wrap:wrap}
  .thr-tg,.chp-tgt{width:100%}
  .thr-tg button,.chp-tgt button{flex:1 1 0;justify-content:center;min-height:38px!important}
  .bb,.bb-b,.bb-m{max-width:100%;min-width:0}
  .bb-b{overflow-wrap:anywhere}
  .bb-b pre{max-width:100%;overflow-x:auto}
  .chp-f{padding-bottom:calc(8px + env(safe-area-inset-bottom))!important}
  .chp-tabs button{flex:1 1 0}
  .tk{padding:12px 14px}
  .cv{padding:10px 12px!important}
  .cv-h{flex-wrap:wrap;gap:6px}
  .cv-h .btn.sp{margin-left:0}
  .nd-form{flex-wrap:wrap;gap:6px}
  .nd-form input{flex:1 1 100%;min-width:0}
  /* new task */
  #newtask textarea{min-height:130px}
  .nt-row .btn.primary{flex:1 1 auto}
  /* keep the bottom tab bar clear of content */
  .tabs{padding-bottom:calc(4px + env(safe-area-inset-bottom))}
  .tabs button{min-height:52px;font-size:12px}
  .pg{padding-bottom:calc(28px + env(safe-area-inset-bottom))}
  .toast{bottom:calc(76px + env(safe-area-inset-bottom))}
}
@media (prefers-reduced-motion:reduce){
  .btn[aria-busy=true]::after,.nd-form button[aria-busy=true]::after,.tsw[aria-busy=true] .ts::after{animation:none}
  .tsw,.tsw .tk::after,.btn{transition:none}
}
/* 2026-12-07: phones keep the bottom bar on every screen, also over an open chat (no back-back to navigate) */
@media (max-width:759px){
  :root{--tabh:calc(70px + env(safe-area-inset-bottom))}
  .tabs{z-index:70!important}
  .chp{bottom:var(--tabh)!important;height:auto!important;max-height:calc(100dvh - var(--tabh))}
}
/* 2026-12-07: one top bar on phones: Chats / For you / New / Settings use the Home navbar's exact metrics
   (52 px + safe area, 10 px side padding, 30 px logo, 16 px name, 9.5 px subtitle), flush with the top edge */
@media (max-width:759px){
  .brandbar{box-sizing:border-box;min-height:0!important;height:calc(52px + env(safe-area-inset-top))!important;
    padding:env(safe-area-inset-top) 10px 0 10px!important;gap:8px!important;border-bottom:1px solid var(--border)}
  .brandbar svg.mk{width:30px!important;height:30px!important;flex:0 0 30px!important}
  .brandbar .bword{gap:1px}
  .brandbar .bword b{font-size:16px!important;line-height:1.1}
  .brandbar .bword small{font-size:9.5px!important;letter-spacing:.12em!important;margin-top:0!important}
  .pg .brandbar{margin:-12px -10px 12px!important;padding-bottom:0!important}
  .brandbar .hosttag{height:34px;box-sizing:border-box;padding:0 12px 0 10px;gap:7px;font-size:12px;letter-spacing:.04em;font-weight:700}
  .brandbar .hosttag .hd{width:8px;height:8px}
}
/* 2026-12-07 Permissions tab (Settings > Groups > <group> > Permissions) */
.pm-row,.pm-grp{flex-wrap:wrap;row-gap:8px}
.pm-row .who,.pm-grp .who{min-width:200px;flex:1 1 200px}
.pm-sw{display:flex;flex-wrap:wrap;gap:8px;justify-content:flex-end}
.pm-cell{display:inline-flex;flex-direction:column;align-items:flex-start;gap:2px}
.pm-src{font-size:10.5px;color:var(--faint);padding-left:4px;white-space:nowrap}
.pm-src.own{color:var(--accent)}
.pm-reset,.pm-x{border:0;background:none;color:inherit;cursor:pointer;font:inherit;padding:0 2px}
.pm-mem{margin-top:6px;align-items:center}
.pm-add{font:inherit;font-size:12px;padding:3px 6px;border-radius:8px;border:1px solid var(--border);background:var(--surface-2);color:var(--text)}
@media (max-width:759px){.pm-sw{justify-content:flex-start;width:100%;gap:6px}
  .pm-cell{flex:0 0 calc(50% - 3px);min-width:0}
  .pm-cell .tsw{width:100%;min-width:0;padding-left:6px!important;padding-right:8px!important;gap:6px!important}
  .pm-cell .tsw .tl{font-size:11px!important;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0;flex:1 1 auto}
  .pm-cell .tsw .ts{display:none!important}}
/* ===== 2026-12-07 calm Settings: plain readable look on the
   Settings page only; Home and chats keep the terminal skin. Logs stay a terminal. ===== */
.pg[data-pg=settings]{--S:var(--font)}
.pg[data-pg=settings] :is(h1,h2,h3,b,small,span,div,p,li,button,select,td,th,summary,label,.who,.tl,.ts,.chip,.pill,.btn,.gx-kv span,.gx-kv b,.gx-tag,.cn-t,.cn-h,.gx-rt,.gx-ak,.gx-head,.shead,.tile .k,.tile .v,.metric .mk,.metric .mv,.lease-big,.stamp,.small,.gx-stamp,table.bots,table.bots .nm,.bgrp-n,.lgrp-n){
  font-family:var(--font)!important;text-transform:none!important;letter-spacing:normal!important;text-shadow:none!important}
.pg[data-pg=settings] :is(code,pre.log,pre.log *,.bn-id){font-family:var(--mono)!important}
.pg[data-pg=settings] :is(h1,.subtabs button,.gx-sub,.cv-empty h2)::before,.pg[data-pg=settings] .pg-h h1::before{content:none!important}
.pg[data-pg=settings] .pg-h h1{font-size:24px;font-weight:700}
#grpView::before{content:none!important;display:none!important}
/* panels: plain cards, no neon corners or glow */
.pg[data-pg=settings] :is(.panel,.tile,.cn-card,.metric,.nt-more){background:var(--surface)!important;box-shadow:0 1px 3px rgba(0,0,0,.18)!important;border-radius:12px!important}
.pg[data-pg=settings] :is(.sw.on,.lchips button.on,.btn,.btn.primary,.meter i,.sdot.run,.sdot.bad,.tsw.on){box-shadow:none!important}
.pg[data-pg=settings] .sdot.run::after{content:none!important}
/* tabs: clear pills with normal words */
.pg[data-pg=settings] .subtabs button{font-weight:600!important;font-size:14px!important}
.pg[data-pg=settings] .subtabs button[aria-selected=true]{text-shadow:none!important}
/* readable sizes */
.pg[data-pg=settings] :is(.desc,.cdesc,p){font-size:14px;line-height:1.55}
.pg[data-pg=settings] .vhead h2{font-size:16px;font-weight:700}
.pg[data-pg=settings] .srow .who{font-size:14.5px;font-weight:600}
.pg[data-pg=settings] .srow .who small{font-size:12.5px;font-weight:400;color:var(--muted,var(--faint))}
.pg[data-pg=settings] :is(.gx-kv span,.tile .k,.metric .mk,.shead,table.bots thead th){font-size:12.5px!important;font-weight:600;color:var(--faint)}
.pg[data-pg=settings] .gx-sub{font-size:13px!important;font-weight:700;color:var(--text)!important}
.pg[data-pg=settings] table.bots thead th{background:transparent!important;color:var(--faint)!important;border-bottom:1px solid var(--border)}
.pg[data-pg=settings] .tsw .tl{font-size:13px;font-weight:600}
.pg[data-pg=settings] .tsw .ts{font-size:11.5px}
.pg[data-pg=settings] .gx-pre{font-family:var(--font)!important;white-space:pre-wrap;font-size:13.5px;line-height:1.55;background:var(--surface-2)!important;color:var(--text)!important}
.pg[data-pg=settings] .pm-src{font-size:11.5px}
/* 2026-12-07: a divider between the chat list rows (people / chats), inset past the avatar like WhatsApp */
.rc+.rc::before{content:"";position:absolute;left:66px;right:10px;top:-2px;height:1px;background:var(--border);pointer-events:none}
.rc:hover::before,.rc:hover+.rc::before,.rc.sel::before,.rc.sel+.rc::before{background:transparent}
/* 2026-12-07: "Needs you" callout inside a chat (Teams worker questions) */
.needrow{margin:10px 8px;padding:10px 12px;border-radius:10px;border:1px solid rgba(255,176,32,.55);border-left:4px solid #ffb020;
  background:linear-gradient(90deg,rgba(255,176,32,.16),rgba(255,176,32,.05));box-shadow:0 0 0 1px rgba(255,176,32,.08),0 0 18px rgba(255,176,32,.12)}
.needrow .nh{font:600 11.5px ui-monospace,monospace;letter-spacing:.06em;text-transform:uppercase;color:#ffb020;margin-bottom:4px}
.needrow .nq{font-size:14px;line-height:1.45;white-space:pre-wrap}
.needrow .nf{font-size:11.5px;opacity:.7;margin-top:6px}
[data-theme=light] .needrow .nh{color:#a76a00}
.bb .tq{margin:2px 0 6px;padding:5px 9px;border-left:3px solid rgba(91,140,255,.7);background:rgba(91,140,255,.08);border-radius:6px;
  font-size:12.5px;opacity:.85;white-space:pre-wrap}
.bb .tq b{font-weight:600;margin-right:4px}
/* ===================== Settings > Bots: summary strip, needs attention, filters, card grid ===================== */
#tiles[hidden]{display:none!important}
.bstrip{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 14px}
.bs-i{display:flex;flex-direction:column;gap:1px;padding:8px 14px;border:1px solid var(--border);border-radius:10px;background:var(--surface-2,var(--surface));min-width:96px}
.bs-k{font-size:11.5px;font-weight:600;color:var(--faint)}
.bs-v{font-size:19px;font-weight:700;font-variant-numeric:tabular-nums;color:var(--text);line-height:1.25}
.bs-v small{font-size:12px;font-weight:600;color:var(--muted)}
.bs-i.ok .bs-v{color:var(--run)}
.bs-i.bad{border-color:color-mix(in srgb,var(--danger) 55%,transparent);background:var(--danger-weak)}.bs-i.bad .bs-v{color:var(--danger)}
.bs-i.quiet .bs-v{color:var(--muted)}
.battn{border:1px solid color-mix(in srgb,var(--danger) 45%,transparent);border-left:4px solid var(--danger);border-radius:10px;background:var(--danger-weak);padding:10px 12px 6px;margin:0 0 14px}
.battn-h{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-weight:700;font-size:14.5px;color:var(--text);margin-bottom:4px}
.battn-h .small{font-weight:400;color:var(--muted)}
.battn-r{display:grid;grid-template-columns:minmax(150px,220px) 1fr auto;gap:6px 14px;align-items:center;padding:8px 0;border-top:1px solid color-mix(in srgb,var(--danger) 22%,transparent)}
.battn-w{font-size:13px;color:var(--muted)}
.battn-a{display:flex;gap:6px;justify-content:flex-end}
.bfilt{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 12px}
.bfilt .bf{min-height:34px;padding:4px 12px;border:1px solid var(--border);border-radius:999px;background:transparent;color:var(--muted);font-size:13px;font-weight:600;cursor:pointer}
.bfilt .bf span{font-variant-numeric:tabular-nums;color:var(--faint);font-weight:500;margin-left:2px}
.bfilt .bf:hover{border-color:var(--accent);color:var(--text)}
.bfilt .bf.on{background:var(--accent-weak);border-color:var(--accent);color:var(--accent)}.bfilt .bf.on span{color:inherit}
.bsec{padding:0 0 12px;background:var(--gw)!important}
.bsec .bgrp-h{padding:10px 12px 8px;gap:6px 10px}
.bsec .bgrp-n{font-size:14px!important;font-weight:800;color:var(--g)!important}
.bsec .bgrp-d{flex-basis:100%;order:3;font-size:12.5px;color:var(--muted)}
.bsec .bgrp-h .sp{display:none}
.bgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:10px;padding:0 12px;align-items:start}
.bcard{display:flex;flex-direction:column;gap:8px;min-width:0;padding:11px 12px 6px;border:1px solid var(--border);border-radius:10px;background:var(--surface);
  box-shadow:0 1px 2px rgba(0,0,0,.12);transition:border-color .12s}
.bcard:hover{border-color:color-mix(in srgb,var(--g,var(--accent)) 55%,var(--border))}
.bcard.st-bad{border-color:color-mix(in srgb,var(--danger) 60%,transparent)}
.bcard.st-off{border-style:dashed;opacity:.92}
.bc-top{display:flex;align-items:flex-start;gap:9px;min-width:0}
.bc-top .sdot{flex:0 0 auto;margin-top:5px}
.bc-nm{display:flex;flex-direction:column;min-width:0;line-height:1.25}
.bc-l{font-weight:700;font-size:14.5px;color:var(--text);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.bc-nm .bn-id{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.bc-ds{font-size:12.5px;line-height:1.45;color:var(--muted);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;cursor:pointer}
.bc-ds.full{-webkit-line-clamp:unset;display:block}
.bc-foot{display:flex;align-items:center;gap:8px;flex-wrap:nowrap}
.bc-chips{display:flex;gap:5px;flex-wrap:wrap;flex:1 1 auto;min-width:0}
.bc-chips .chip{font-weight:600;font-variant-numeric:tabular-nums}
.chip.bst.run{background:var(--run-weak);color:var(--run)}
.chip.bst.idle{background:var(--warn-weak,rgba(200,140,0,.14));color:var(--warn)}
.chip.bst.bad,.chip.bad{background:var(--danger-weak);color:var(--danger)}
.chip.bst.off{background:var(--stop-weak);color:var(--stop)}
/* 2026-12-10 Not needed / Not set up: always grey, never red or amber */
.chip.bst.nn,.chip.nn,.pill.nn,.bgrp-c.nn{background:color-mix(in srgb,var(--muted) 14%,transparent);color:var(--muted);border-color:color-mix(in srgb,var(--muted) 30%,transparent);box-shadow:none}
.pill.nn .dot{background:var(--muted)}.pill.nn .dot::after{display:none}
.bcard.st-nn{border-style:dashed;opacity:.72}
.cn-card.soon{opacity:.9}
.bc-acts{display:flex;gap:5px;flex:0 0 auto;margin-left:auto}
.bc-acts .btn.ic{width:36px;min-width:36px;height:36px;min-height:36px;padding:0!important;border-radius:9px}
.bc-acts .btn.ic svg{width:15px;height:15px}
.bc-acts .btn.go{color:var(--run);border-color:color-mix(in srgb,var(--run) 50%,transparent)}
.bc-more{border-top:1px solid var(--border);margin:2px -12px 0;padding:0 12px}
.bc-more>summary{list-style:none;display:flex;align-items:center;gap:5px;min-height:34px;font-size:12.5px;font-weight:600;color:var(--faint);cursor:pointer;user-select:none}
.bc-more>summary::-webkit-details-marker{display:none}
.bc-more>summary svg{width:13px;height:13px;transition:transform .12s}
.bc-more[open]>summary svg{transform:rotate(90deg)}
.bc-more>summary:hover{color:var(--accent)}
.bc-det{display:flex;flex-direction:column;gap:7px;padding:2px 0 10px;font-size:12.5px;color:var(--muted);line-height:1.45}
.bc-kv{display:grid;grid-template-columns:68px minmax(0,1fr);gap:2px 8px;align-items:baseline}
.bc-kv>span:first-child{font-size:11px;font-weight:700;color:var(--g,var(--faint));text-transform:uppercase!important;letter-spacing:.05em!important}
.bc-kv .bhosts{margin:0}
.bc-kv code{font-size:11.5px;overflow-wrap:anywhere}
.bc-det .bptr{margin:0}
@media (max-width:759px){
  .bstrip{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px}
  .bs-i{min-width:0;padding:7px 10px}.bs-v{font-size:17px}
  .battn-r{grid-template-columns:1fr;gap:4px}
  .battn-a{justify-content:flex-start}.battn-a .btn{flex:1 1 0;min-height:40px}
  .bfilt .bf{min-height:38px}
  .bgrid{grid-template-columns:minmax(0,1fr);padding:0 8px}
  .bsec .bgrp-h{padding:9px 10px 7px}
  .bc-acts .btn.ic{width:40px;min-width:40px;height:40px;min-height:40px}
  .bc-kv{grid-template-columns:minmax(0,1fr)}
}
"""

JS = r"""
/* ui2 (2026-12-07): nothing here changes behaviour; the button busy-state lives in post() (ui.py). */
"""
