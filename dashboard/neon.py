"""Neon terminal skin for every view (2026-12-07), in the visual language of Home (home.py).

CSS only, loaded after every other layer: tokens + type + surfaces. No ids, data attributes, endpoints or behaviour change.
Theme: dark terminal is the default (theme "auto" and "dark"); "light" is a light-terminal variant (same structure,
paper background, no glow/scanlines). Animations are compositor-only (transform/opacity) and off for
prefers-reduced-motion. One shared, static scanline overlay; no extra canvas (the code rain stays on Home only).
"""

CSS = r"""
/* ===== tokens: dark terminal (default) ===== */
:root:not([data-theme=light]){
  --bg:#04080d;--surface:#060c13;--surface-2:#0a141c;--surface-3:#0f1e27;--border:#12312d;--border-strong:#1d4a43;
  --text:#d9f6ec;--muted:#93b9b0;--faint:#6e928b;
  --accent:#4ff5c6;--accent-hover:#7dffd9;--accent-weak:rgba(61,255,192,.10);--accent-ring:rgba(61,255,192,.35);--accent-fill:#5b54e8;
  --run:#3dffc0;--run-weak:rgba(61,255,192,.12);--stop:#7d9b96;--stop-weak:rgba(125,155,150,.12);--warn:#ffbf3d;--warn-weak:rgba(255,191,61,.12);
  --danger:#ff5c7a;--danger-weak:rgba(255,77,109,.14);
  --shadow:0 0 0 1px rgba(0,0,0,.4);--shadow-md:0 0 0 1px rgba(0,0,0,.35),0 10px 30px -18px rgba(61,255,192,.30);
  --shadow-lg:0 16px 48px -12px rgba(0,0,0,.8),0 0 0 1px rgba(61,255,192,.18);
  --p-owner:#9b9cff;--p-claude:#c9a8ff;--p-team:#4fe3c8;--p-bot:#ffbf3d;--p-sys:#6e928b;
  --bub-me:#3f38cf;--bub-me-t:#f3f3ff;--bub:#0a141c;--chp-bg:#04080d;
  --dot-needs:#ffbf3d;--dot-work:#3dffc0;--dot-idle:#4b6a66;--dot-end:#1f3533;
  --st-work-bg:rgba(61,255,192,.12);--st-work:#7dffd4;--st-needs-bg:rgba(255,191,61,.14);--st-needs:#ffd27a;
  --nx-head:#0c3b33;--nx-head-t:#eafff6;--nx-glow:0 0 10px rgba(61,255,192,.35);--nx-c:#38e1ff;--nx-i:#8b8cff;
  --nx-term-bg:#020507;--nx-term-t:#a6ffdf;
  color-scheme:dark}
/* ===== tokens: light terminal ===== */
:root[data-theme=light]{
  --bg:#eef3f1;--surface:#fbfdfc;--surface-2:#eef4f2;--surface-3:#e2ebe8;--border:#cfdfda;--border-strong:#a9c4bd;
  --text:#0b1c18;--muted:#35514b;--faint:#58716b;
  --accent:#047a5e;--accent-hover:#03644d;--accent-weak:#dff3ec;--accent-ring:rgba(4,122,94,.28);--accent-fill:#4f46e5;
  --run:#047a5e;--run-weak:#dff3ec;--stop:#58716b;--stop-weak:#e6eeeb;--warn:#a15c00;--warn-weak:#fbf0dc;--danger:#c81e45;--danger-weak:#fde8ed;
  --shadow:0 1px 2px rgba(11,28,24,.06);--shadow-md:0 1px 2px rgba(11,28,24,.05),0 6px 18px -10px rgba(4,122,94,.25);
  --p-owner:#4f46e5;--p-claude:#7c3aed;--p-team:#0f766e;--p-bot:#a15c00;--p-sys:#58716b;
  --bub-me:#4f46e5;--bub-me-t:#fff;--bub:#ffffff;--chp-bg:#eef3f1;
  --dot-needs:#e09400;--dot-work:#0aa57a;--dot-idle:#9bb3ad;--dot-end:#cfdcd8;
  --st-work-bg:#dff3ec;--st-work:#03644d;--st-needs-bg:#fbf0dc;--st-needs:#8a4b00;
  --nx-head:#dff3ec;--nx-head-t:#03644d;--nx-glow:none;--nx-c:#0369a1;--nx-i:#4f46e5;
  --nx-term-bg:#0b1512;--nx-term-t:#a6ffdf;
  color-scheme:light}
:root{--mono:ui-monospace,"JetBrains Mono","Cascadia Code","Fira Code",SFMono-Regular,Menlo,Consolas,"DejaVu Sans Mono","Liberation Mono",monospace}

/* ===== shared background: faint grid glow + static scanlines (dark only) ===== */
:root:not([data-theme=light]) body{background:radial-gradient(900px 500px at 85% -10%,rgba(79,70,229,.16),transparent 60%),radial-gradient(700px 400px at -10% 110%,rgba(61,255,192,.07),transparent 60%),var(--bg)}
body[data-sec=home]::after{display:none}
.cl,.cvp,.pg:not(.hx),.chp-body{background:transparent}
.chp{background:var(--chp-bg)}
:root:not([data-theme=light]) .chp{background:radial-gradient(800px 400px at 90% 0,rgba(79,70,229,.10),transparent 60%),var(--bg)}
:root:not([data-theme=light]) .cl{background:rgba(4,9,14,.72)}

/* ===== terminal headings: "> chats --live_" ===== */
.cl-h h1,.pg:not(.hx) h1,.pg-h h1{font-family:var(--mono);font-weight:700;letter-spacing:.01em;text-transform:lowercase}
.cl-h h1::before,.pg:not(.hx) h1::before{content:"> ";color:var(--accent)}
.cl-h h1::after,.pg:not(.hx) .pg-h h1::after,.pg:not(.hx) .pg-in>h1::after{content:" --live";color:var(--faint);font-weight:500;font-size:.62em;letter-spacing:.04em}
.pg:not(.hx) .pg-in>h1::after{content:" --worker"}
.cl-h h1{text-shadow:var(--nx-glow)}
.vhead h2,.pg h2,.sub-h,.act-grp,.cl-div{font-family:var(--mono);letter-spacing:.04em}
.vhead h2::before{content:none}
.cl-div{color:var(--accent)!important;font-size:11px!important}
.cl-div.needs{color:var(--warn)!important}
.cl-div::before{content:"## "}
.desc,.cdesc{color:var(--muted)}

/* brand bar + rail */
.bword b{font-family:var(--mono);letter-spacing:.04em}
.bword small{font-family:var(--mono);letter-spacing:.08em;text-transform:uppercase;font-size:10px}
.hosttag{font-family:var(--mono);text-transform:uppercase;letter-spacing:.06em;font-size:10.5px}
:root:not([data-theme=light]) .rail{background:#03060b;border-right-color:var(--border)}
.rail .rb{color:var(--faint)}
.rail .rb .rl{font-family:var(--mono);font-size:10px;letter-spacing:.05em;text-transform:lowercase}
.rail .rb.on,.rail .rb:hover{color:var(--accent);background:var(--accent-weak)}
.rail .rb.on::before{background:var(--accent)!important;box-shadow:var(--nx-glow)}
:root:not([data-theme=light]) .rlogo{box-shadow:0 0 0 1px rgba(139,140,255,.5),0 0 16px rgba(99,102,241,.45)}

/* ===== chat list ===== */
.cl-search{font-family:var(--mono)}
.cl-search input{font-family:var(--mono);font-size:13.5px}
.cl-search{border:1px solid var(--border);background:var(--surface-2)!important}
.cl-search:focus-within{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-ring)}
.cl-chips button{font-family:var(--mono);text-transform:lowercase;letter-spacing:.03em;border:1px solid var(--border)!important;border-radius:6px!important}
.cl-chips button[aria-selected=true]{background:var(--accent-weak)!important;color:var(--accent)!important;border-color:var(--accent)!important;box-shadow:var(--nx-glow)}
.cl-chips button[aria-selected=true]::before{content:"[";margin-right:2px}.cl-chips button[aria-selected=true]::after{content:"]";margin-left:2px}
.cl-note{font-family:var(--mono);font-size:11.5px}
.rc{border:1px solid transparent;border-radius:8px!important}
.rc:hover{background:var(--accent-weak)!important;border-color:var(--border)}
.rc.sel{background:var(--accent-weak)!important;border-color:var(--accent);box-shadow:inset 3px 0 0 var(--accent),var(--nx-glow)}
.rc-time,.rc-sub{font-family:var(--mono);font-size:11px!important}
.rc-av{box-shadow:0 0 0 1px rgba(255,255,255,.08),0 0 12px -2px rgba(0,0,0,.6)}
:root:not([data-theme=light]) .rc-dot{border-color:#04080d}
.rc-dot.work::after,.rc-dot.needs::after{content:"";position:absolute;inset:-4px;border-radius:50%;border:2px solid currentColor;opacity:0;animation:nxping 1.8s ease-out infinite}
.rc-dot.work{color:var(--dot-work)}.rc-dot.needs{color:var(--dot-needs)}
@keyframes nxping{0%{transform:scale(.6);opacity:.9}100%{transform:scale(1.7);opacity:0}}
.rc-cnt{font-family:var(--mono)}
.rc-clr{flex:none;font:700 11.5px var(--mono);letter-spacing:.03em;border:1px solid var(--warn);color:var(--warn);background:var(--warn-weak);
  border-radius:6px;padding:0 10px;min-height:30px;cursor:pointer;margin-left:4px}
.rc-clr:hover{filter:brightness(1.2)}
@media (max-width:759px){.rc-clr{min-height:36px;padding:0 12px}.rc-bot:has(.rc-clr) .pill-st.needs{display:none}}

/* status pills / chips / badges: mono, squared */
.pill,.pill-st,.chip,.act-st,.tag{font-family:var(--mono)!important;letter-spacing:.03em;border-radius:5px!important}
.pill-st,.chip,.act-st{text-transform:lowercase}
.pill-st.work,.pill.run,.chip.run{box-shadow:0 0 0 1px color-mix(in srgb,var(--run) 45%,transparent)}
.pill-st.needs{box-shadow:0 0 0 1px color-mix(in srgb,var(--warn) 50%,transparent)}
.pill .dot{position:relative}
.pill.run .dot::after{content:"";position:absolute;inset:-3px;border-radius:50%;border:1.5px solid var(--run);animation:nxping 1.8s ease-out infinite}
.badge{font-family:var(--mono)}
.badge.red:not(.zero){box-shadow:0 0 10px rgba(255,77,109,.6)}
.gchat-ic b{font-family:var(--mono)}
:root:not([data-theme=light]) .gchat-ic{background:rgba(0,172,71,.14)}
:root:not([data-theme=light]) .gchat-ic b{color:#6dffa8}

/* ===== conversation ===== */
.chp-h{border-bottom:1px solid var(--border)!important}
:root:not([data-theme=light]) .chp-h{background:rgba(5,11,17,.92)!important;box-shadow:none}
.chp-ti{font-family:var(--mono);letter-spacing:.01em}
.chp-s{font-family:var(--mono);font-size:11.5px}
.chp-tabs button{font-family:var(--mono);text-transform:lowercase;letter-spacing:.03em}
.chp-tabs button[aria-selected=true]{text-shadow:none}
.cv-empty .cv-e-k{font-family:var(--mono);letter-spacing:.1em;text-transform:uppercase;color:var(--accent)}
.cv-empty h2{font-family:var(--mono)}
.cv-empty h2::before{content:"> ";color:var(--accent)}
.cv-empty h2::after{content:"_";color:var(--accent);animation:nxblink 1s steps(1) infinite}
@keyframes nxblink{50%{opacity:0}}
/* bubbles stay sans for reading; names/times mono */
.bb-b{font-family:var(--font)}
.bb-n,.bb-n .tm,.bb-n .tag{font-family:var(--mono)!important;font-size:11.5px}
:root:not([data-theme=light]) .bb-b{border-color:var(--border);box-shadow:0 0 0 1px rgba(0,0,0,.3)}
:root:not([data-theme=light]) .bb.me .bb-b{box-shadow:0 0 18px -6px rgba(91,84,232,.75)}
.bb-b pre,.bb-b code{font-family:var(--mono)}
:root:not([data-theme=light]) .bb-b pre{background:var(--nx-term-bg);color:var(--nx-term-t);border:1px solid var(--border)}
:root:not([data-theme=light]) .bb-b code{background:rgba(61,255,192,.08);color:#a6ffdf}
.sysrow,.sysrow summary,.sysrow .st{font-family:var(--mono)!important;font-size:11.5px}
:root:not([data-theme=light]) .sysrow summary,:root:not([data-theme=light]) .sysrow .st{background:rgba(61,255,192,.05);border-color:var(--border)!important;color:var(--muted)}
.chp-f{border-top:1px solid var(--border)!important}
:root:not([data-theme=light]) .chp-f{background:rgba(5,11,17,.94)!important}
.chp-row textarea,.thr-r textarea{font-family:var(--font)}
.chp-row textarea:focus,.thr-r textarea:focus{border-color:var(--accent)!important;box-shadow:0 0 0 3px var(--accent-ring)!important}
.chp-ended,.chp-hint,.chp-hint2,.chp-rh{font-family:var(--mono)}

/* thread cards + every panel: Home-style frame with neon corner brackets */
.thr{background:var(--surface)!important;border:1px solid var(--border)!important;border-radius:10px!important;box-shadow:var(--shadow-md)!important}
.panel,.tile,.cv,.cn-card,.metric,.nt-more{
  background:linear-gradient(var(--accent),var(--accent)) top left/14px 2px no-repeat,linear-gradient(var(--accent),var(--accent)) top left/2px 14px no-repeat,
    linear-gradient(var(--nx-c),var(--nx-c)) bottom right/14px 2px no-repeat,linear-gradient(var(--nx-c),var(--nx-c)) bottom right/2px 14px no-repeat,var(--surface)!important;
  border:1px solid var(--border)!important;border-radius:10px!important;box-shadow:var(--shadow-md)!important}
.metric{background:var(--surface-2)!important}
.thr.needs{border-color:color-mix(in srgb,var(--warn) 60%,var(--border))!important;box-shadow:var(--shadow-md),0 0 0 2px var(--warn-weak),0 0 22px -8px var(--warn)!important}
.thr-h{background:transparent!important;border-bottom:1px solid var(--border)!important}
.thr-topic{letter-spacing:0}
.thr-more{font-family:var(--mono);text-transform:lowercase;letter-spacing:.03em}

.thr-r{background:transparent!important;border-top:1px solid var(--border)!important}

/* ===== settings: subtabs, tiles, bots (htop), lease, replies ===== */
.subtabs{border-bottom-color:var(--border)!important}
.subtabs button{font-family:var(--mono);text-transform:lowercase;letter-spacing:.03em;font-weight:600}
.subtabs button[aria-selected=true]{color:var(--accent)!important;border-bottom-color:var(--accent)!important;text-shadow:var(--nx-glow)}
.subtabs button[aria-selected=true]::before{content:"> "}
.pg-h .stamp,.stamp,.foot,.small,.gx-stamp{font-family:var(--mono)}
.tile .k,.metric .mk{font-family:var(--mono);text-transform:uppercase;letter-spacing:.12em;font-size:10.5px;color:var(--faint)}
.tile .v,.metric .mv{font-family:var(--mono);font-weight:700;text-shadow:var(--nx-glow);font-variant-numeric:tabular-nums}
.tile .v small{text-shadow:none}
.meter{background:var(--surface-3)!important;border-radius:2px!important}
.meter i{background:var(--run)!important;box-shadow:var(--nx-glow)}
.meter.warn i{background:var(--warn)!important}.meter.hot i{background:var(--danger)!important}
table.bots{font-family:var(--mono);font-size:12.5px}
table.bots thead th{background:var(--nx-head);color:var(--nx-head-t);text-transform:uppercase;letter-spacing:.08em;font-size:10.5px;font-weight:700}
table.bots thead th:first-child{border-radius:6px 0 0 6px}table.bots thead th:last-child{border-radius:0 6px 6px 0}
table.bots tbody tr{transition:none}
table.bots tbody tr:hover{background:var(--accent-weak)}
table.bots .nm{font-family:var(--mono);font-weight:700;color:var(--text)}
table.bots .ds{font-family:var(--font)}
.sdot{position:relative}
.sdot.run{background:var(--run)!important;box-shadow:0 0 8px var(--run)!important}
.sdot.run::after{content:"";position:absolute;inset:-4px;border-radius:50%;border:2px solid var(--run);animation:nxping 1.6s ease-out infinite}
.sdot.bad{background:var(--danger)!important;box-shadow:0 0 8px var(--danger)!important}
.btn{font-family:var(--mono);letter-spacing:.02em;border-radius:7px!important}
.btn.sm{text-transform:lowercase}
:root:not([data-theme=light]) .btn:not(.primary):not(.danger){background:var(--surface-2);border-color:var(--border-strong);color:var(--text)}
:root:not([data-theme=light]) .btn:not(.primary):not(.danger):hover:not(:disabled){border-color:var(--accent);color:var(--accent);box-shadow:var(--nx-glow)}
.btn.primary{box-shadow:0 0 16px -4px rgba(91,84,232,.8)}
.lease-big{font-family:var(--mono);text-shadow:var(--nx-glow);text-transform:uppercase}
.srow .who{font-family:var(--font)}
.shead{font-family:var(--mono);text-transform:uppercase;letter-spacing:.1em;font-size:10.5px}
.sw.on{box-shadow:var(--nx-glow)}

/* logs: a real terminal */
.lchips button{font-family:var(--mono);border-radius:5px!important}
.lchips button.on{box-shadow:var(--nx-glow)}
pre.log{position:relative;background:var(--nx-term-bg)!important;color:var(--nx-term-t)!important;border:1px solid var(--border-strong)!important;border-radius:8px!important;
  font:12.5px/1.55 var(--mono)!important;padding:12px 14px 14px!important;border-top:3px solid var(--accent)!important;
  box-shadow:inset 0 0 40px rgba(61,255,192,.06),0 0 0 1px rgba(0,0,0,.4)!important;
  text-shadow:none}
pre.log::after{content:"\2588";color:var(--accent);animation:nxblink 1s steps(1) infinite}

/* connections + groups: security console */
.cn-h,.cn-t{font-family:var(--mono)}
.cn-t{letter-spacing:.02em}
.gx-head,.gx-tabs button,.gx-sub,.gx-rt,.gx-ak{font-family:var(--mono)}
.gx-tabs button{text-transform:lowercase;letter-spacing:.03em}
.gx-sub{text-transform:uppercase;letter-spacing:.12em;font-size:10.5px!important;color:var(--accent)!important}
.gx-sub::before{content:"[+] ";color:var(--faint)}
.gx-kv span{font-family:var(--mono);text-transform:uppercase;letter-spacing:.08em;font-size:10.5px;color:var(--faint)}
.gx-kv b{font-family:var(--mono);font-weight:600}
.gx-tag{font-family:var(--mono);border-radius:5px!important}
.gx-pre,.gx-rule{font-family:var(--mono)}
:root:not([data-theme=light]) .gx-pre{background:var(--nx-term-bg);color:var(--nx-term-t)}
#grpView::before{content:"SECURITY CONSOLE";display:block;font:700 10.5px var(--mono);letter-spacing:.2em;color:var(--warn);margin:0 0 10px;
  padding:6px 10px;border:1px dashed color-mix(in srgb,var(--warn) 55%,transparent);border-radius:6px;background:var(--warn-weak)}

/* new task */
#newtask textarea{font-family:var(--mono)!important;font-size:14px!important;background:var(--nx-term-bg)!important;color:var(--nx-term-t)!important;
  border:1px solid var(--border-strong)!important;caret-color:var(--accent)}
:root[data-theme=light] #newtask textarea{background:#0b1512!important}
#newtask textarea::placeholder{color:#3f6d64}
#ntCount{font-family:var(--mono)}
.nt-more summary{font-family:var(--mono);text-transform:lowercase}

/* bottom tab bar + toast */
:root:not([data-theme=light]) .tabs{background:rgba(3,6,11,.94)!important;border-top-color:var(--border)!important}
.tabs button{font-family:var(--mono);text-transform:lowercase;letter-spacing:.02em}
.tabs button.on{color:var(--accent)!important;text-shadow:var(--nx-glow)}
.toast{font-family:var(--mono);border:1px solid var(--accent)!important;box-shadow:var(--shadow-lg),var(--nx-glow)!important}
:root:not([data-theme=light]) .toast{background:#06100d!important;color:#c6f7e6!important}

/* light terminal: no glow, no scanlines */
:root[data-theme=light] .rail{background:var(--surface)}
:root[data-theme=light] pre.log{text-shadow:none}

@media (prefers-reduced-motion:reduce){
  .rc-dot::after,.sdot::after,.pill .dot::after,pre.log::after,.cv-empty h2::after{animation:none!important;opacity:0}
}

/* ===== 2026-12-07 friendly bot names: label on top, technical id under it in small mono ===== */
.bn{display:inline-flex;flex-direction:column;line-height:1.2;min-width:0;vertical-align:top}
table.bots .nm .bn-l,.bn .bn-l,.lchips .bn-l,.gx-tag.bt .bn-l{font-family:var(--font);font-weight:700;color:var(--text)}
.bn-id{font-family:var(--mono);font-size:10.5px;font-weight:500;color:var(--faint);letter-spacing:0}
.lchips button.lc{display:inline-flex;flex-direction:column;align-items:flex-start;line-height:1.15;padding:4px 11px}
.lchips button.lc .bn-l{font-size:12.5px}.lchips button.lc .bn-id{font-size:10px}
.lchips button.on .bn-l,.lchips button.on .bn-id{color:inherit}
.gx-tag.bt{display:inline-flex;flex-direction:column;line-height:1.15;padding:3px 8px}
.gx-tag.bt .bn-l{font-size:12px}.gx-tag.bt .bn-id{font-size:10px}

/* ===== 2026-12-07 bot groups: work (green, like the Chat chip) / client (amber) / Core (slim, neutral) ===== */
:root:not([data-theme=light]){--g-work:#6dffa8;--g-work-w:rgba(0,172,71,.13);--g-client:#ffb547;--g-client-w:rgba(255,166,0,.12);--g-core:#8fb3ad;--g-core-w:rgba(143,179,173,.08)}
:root[data-theme=light]{--g-work:#00832d;--g-work-w:#e3f5e9;--g-client:#a15c00;--g-client-w:#fbf0dc;--g-core:#35514b;--g-core-w:#eef4f2}
.g-work{--g:var(--g-work);--gw:var(--g-work-w)}.g-client{--g:var(--g-client);--gw:var(--g-client-w)}.g-core{--g:var(--g-core);--gw:var(--g-core-w)}
.bgrp{border:1px solid var(--border);border-left:4px solid var(--g);border-radius:8px;margin:0 0 14px;padding:0 0 4px;background:linear-gradient(90deg,var(--gw),transparent 60%)}
.bgrp-h{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:9px 12px 7px}
.bgrp-n{font-family:var(--mono);font-weight:800;letter-spacing:.1em;text-transform:uppercase;color:var(--g);font-size:13px}
.bgrp-d{color:var(--muted);font-size:12px}
.bgrp-c{font-family:var(--mono);font-size:11px;padding:1px 8px;border-radius:99px;border:1px solid var(--border);color:var(--text);background:var(--surface)}
.bgrp-c.run{color:var(--run);border-color:var(--run)}.bgrp-c.bad{color:var(--danger);border-color:var(--danger)}
.bgrp table.bots{margin:0}
.bgrp.g-core{border-left-width:3px}
.bgrp.g-core .bgrp-h{padding:6px 12px 4px}.bgrp.g-core .bgrp-n{font-size:11.5px}
.bgrp.g-core table.bots{font-size:12px}.bgrp.g-core table.bots td{padding-top:5px;padding-bottom:5px}
.lchips{flex-direction:column;align-items:stretch;gap:8px}
.lgrp{display:flex;gap:6px;flex-wrap:wrap;align-items:center;border-left:3px solid var(--g);padding-left:8px}
.lgrp-n{font-family:var(--mono);font-size:10.5px;font-weight:800;letter-spacing:.1em;text-transform:uppercase;color:var(--g);min-width:72px}
@media (max-width:760px){.bgrp-d{flex-basis:100%;order:3}.lgrp-n{min-width:0;flex-basis:100%}}
"""
