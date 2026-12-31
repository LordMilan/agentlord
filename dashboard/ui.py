"""Shared page for both bot dashboards: the AgentLord command center (2026-12-04 revamp, 2026-12-05 brand pass).

laptop_server.py (host "laptop") and the phone's server.py (host "phone") both serve page(host): one template,
one stylesheet, one script, so the two look identical and stay in sync. Plain HTML/CSS/vanilla JS, no build
step, no CDN or web fonts (works offline on the phone). The endpoints are unchanged:
  GET /api/status, /api/logs?name=, /api/activity[/detail|/pane]; POST /api/action {action, ...}
The script adapts to the two /api/status shapes (laptop: units/tmux/lease-with-chat; phone: services/system/
quiet/lease-from-cache). Auth: the laptop needs the X-Dash header on POST, the phone a token (?t= once, then a
cookie); api() appends ?t= when the page was opened with it.

Layout: left sidebar (>= 760 px) with Needs you / Conversations / Bots & services / Lease / Reply settings /
Logs and live badges; under 760 px a bottom tab bar (Needs you, Chats, Bots, Settings). Default view = Needs
you; when it is empty the Conversations follow below it. Theme follows prefers-color-scheme, with a toggle.
"""
import html
import activity
import chatui
import home
import multiview
import neon
import themes
import ui2
import brand
import safetyui  # Settings > Safety
import workdirsui  # Settings > Projects (where workers start)
import claudecfg  # Configure with Claude: one box per settings page
import settingsui  # settings nav, access matrix, group cards
import statsui  # autonomy stats: Home panel + Settings > Stats
import updatesui  # Settings > About > Updates (core/updates.py)
import pinsui  # pinned messages: chat pin button + Pinned page (core/pins.py)
import json as _json_mod

TITLE = "AgentLord"

# Brand (2026-12-05): the title comes from config (brand.py). Monogram = an "M" stroke in a rounded square, iris/indigo gradient.
# One SVG, used for the rail, the brand bar, the empty state and (as a data URI) the favicon.
# Brand mark (2026-12-07, hacker look): neon hexagon, circuit-trace "M" with glowing nodes, prompt cursor.
def _mark(idp):
    return ('<svg class="mk" viewBox="0 0 32 32" aria-hidden="true"><defs><linearGradient id="@@ID@@g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#3dffc0"/><stop offset=".55" stop-color="#22d3ee"/><stop offset="1" stop-color="#7c6cff"/></linearGradient><filter id="@@ID@@f" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation=".7" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs><rect width="32" height="32" rx="8" fill="#05090e"/><path d="M16 2.8 27.4 9.4v13.2L16 29.2 4.6 22.6V9.4z" fill="none" stroke="url(#@@ID@@g)" stroke-width="1.3" stroke-linejoin="round" opacity=".9"/><g filter="url(#@@ID@@f)" fill="none" stroke="url(#@@ID@@g)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 21.5V11l6 6.2 6-6.2v10.5"/></g><g fill="#3dffc0"><circle cx="10" cy="11" r="1.35"/><circle cx="22" cy="11" r="1.35"/><circle cx="16" cy="17.2" r="1.2"/></g><path d="M13.6 24.6h4.8" stroke="#3dffc0" stroke-width="1.6" stroke-linecap="round" opacity=".85"/></svg>').replace("@@ID@@", idp)
BRAND_MARK = '<svg class="mk" viewBox="0 0 32 32" aria-hidden="true"><defs><linearGradient id="@@ID@@g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#3dffc0"/><stop offset=".55" stop-color="#22d3ee"/><stop offset="1" stop-color="#7c6cff"/></linearGradient><filter id="@@ID@@f" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation=".7" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs><rect width="32" height="32" rx="8" fill="#05090e"/><path d="M16 2.8 27.4 9.4v13.2L16 29.2 4.6 22.6V9.4z" fill="none" stroke="url(#@@ID@@g)" stroke-width="1.3" stroke-linejoin="round" opacity=".9"/><g filter="url(#@@ID@@f)" fill="none" stroke="url(#@@ID@@g)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 21.5V11l6 6.2 6-6.2v10.5"/></g><g fill="#3dffc0"><circle cx="10" cy="11" r="1.35"/><circle cx="22" cy="11" r="1.35"/><circle cx="16" cy="17.2" r="1.2"/></g><path d="M13.6 24.6h4.8" stroke="#3dffc0" stroke-width="1.6" stroke-linecap="round" opacity=".85"/></svg>'
FAVICON = "data:image/svg+xml," + "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Cdefs%3E%3ClinearGradient id='fg' x1='0' y1='0' x2='1' y2='1'%3E%3Cstop offset='0' stop-color='%233dffc0'/%3E%3Cstop offset='.55' stop-color='%2322d3ee'/%3E%3Cstop offset='1' stop-color='%237c6cff'/%3E%3C/linearGradient%3E%3Cfilter id='ff' x='-30%25' y='-30%25' width='160%25' height='160%25'%3E%3CfeGaussianBlur stdDeviation='.7' result='b'/%3E%3CfeMerge%3E%3CfeMergeNode in='b'/%3E%3CfeMergeNode in='SourceGraphic'/%3E%3C/feMerge%3E%3C/filter%3E%3C/defs%3E%3Crect width='32' height='32' rx='8' fill='%2305090e'/%3E%3Cpath d='M16 2.8 27.4 9.4v13.2L16 29.2 4.6 22.6V9.4z' fill='none' stroke='url(%23fg)' stroke-width='1.3' stroke-linejoin='round' opacity='.9'/%3E%3Cg filter='url(%23ff)' fill='none' stroke='url(%23fg)' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M10 21.5V11l6 6.2 6-6.2v10.5'/%3E%3C/g%3E%3Cg fill='%233dffc0'%3E%3Ccircle cx='10' cy='11' r='1.35'/%3E%3Ccircle cx='22' cy='11' r='1.35'/%3E%3Ccircle cx='16' cy='17.2' r='1.2'/%3E%3C/g%3E%3Cpath d='M13.6 24.6h4.8' stroke='%233dffc0' stroke-width='1.6' stroke-linecap='round' opacity='.85'/%3E%3C/svg%3E"

CSS = r"""
:root{
  --bg:#f5f6fa;--surface:#ffffff;--surface-2:#f0f2f7;--border:#dfe3ec;--text:#141824;--muted:#475066;--faint:#5f687d;
  --accent:#2453c9;--accent-weak:#e6edff;--run:#0d7340;--run-weak:#e1f4ea;--stop:#555e72;--stop-weak:#eceff4;
  --warn:#9a5200;--danger:#c42323;--danger-weak:#fdeaea;--shadow:0 1px 2px rgba(16,24,40,.06),0 1px 3px rgba(16,24,40,.08);
  --mono:ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace;
  --font:system-ui,-apple-system,"Segoe UI",Roboto,"Noto Sans",Ubuntu,Cantarell,"Helvetica Neue",Arial,sans-serif;
  color-scheme:light;
}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){
  --bg:#0c0f16;--surface:#141923;--surface-2:#1b2130;--border:#2a3243;--text:#e9edf5;--muted:#b0b9cb;--faint:#949eb3;
  --accent:#86a8ff;--accent-weak:#1e2a4a;--run:#4ade80;--run-weak:#11301f;--stop:#a3acbf;--stop-weak:#242b3a;
  --warn:#f6b24e;--danger:#ff7070;--danger-weak:#3b1b1f;--shadow:none;color-scheme:dark}}
:root[data-theme=dark]{
  --bg:#0c0f16;--surface:#141923;--surface-2:#1b2130;--border:#2a3243;--text:#e9edf5;--muted:#b0b9cb;--faint:#949eb3;
  --accent:#86a8ff;--accent-weak:#1e2a4a;--run:#4ade80;--run-weak:#11301f;--stop:#a3acbf;--stop-weak:#242b3a;
  --warn:#f6b24e;--danger:#ff7070;--danger-weak:#3b1b1f;--shadow:none;color-scheme:dark}
*{box-sizing:border-box}
html,body{margin:0;background:var(--bg);color:var(--text);font:14.5px/1.45 var(--font);-webkit-text-size-adjust:100%}
body{overflow-x:hidden}
a{color:var(--accent)}
button,input,select{font:inherit;color:inherit}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.app{display:flex;min-height:100vh}
/* sidebar */
.side{position:sticky;top:0;height:100vh;width:272px;flex:0 0 272px;background:var(--surface);border-right:1px solid var(--border);
  display:flex;flex-direction:column;padding:16px 12px;gap:14px;overflow-y:auto}
.brand{display:flex;gap:10px;align-items:flex-start;padding:2px 6px 8px}
.logo{width:34px;height:34px;flex:0 0 34px;border-radius:10px;background:linear-gradient(135deg,#2453c9,#7c4dff);display:grid;place-items:center}
.logo svg{width:20px;height:20px}
.bname{font-weight:750;font-size:14px;line-height:1.25;letter-spacing:-.01em}
.htag{display:inline-block;margin-top:4px;font-size:10.5px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;
  padding:1px 8px;border-radius:99px;background:var(--accent-weak);color:var(--accent)}
.nav{display:flex;flex-direction:column;gap:2px}
.nav a{display:flex;align-items:center;gap:10px;padding:9px 10px;white-space:nowrap;border-radius:9px;color:var(--muted);text-decoration:none;
  font-weight:600;cursor:pointer;min-height:40px}
.nav a svg{width:18px;height:18px;flex:0 0 18px}
.nav .badge{font-size:10.5px;padding:1px 6px}
.nav a:hover{background:var(--surface-2);color:var(--text)}
.nav a.on{background:var(--accent-weak);color:var(--accent)}
.badge{margin-left:auto;flex:none;min-width:22px;padding:1px 7px;border-radius:99px;font-size:11.5px;font-weight:700;text-align:center;
  background:var(--stop-weak);color:var(--stop)}
.badge:empty{display:none}
.badge.red{background:var(--danger);color:#fff}
.badge.red.zero{background:var(--stop-weak);color:var(--stop)}
.side-foot{margin-top:auto;font-size:12px;color:var(--faint);padding:0 6px}
/* main column */
.mainwrap{flex:1;min-width:0;display:flex;flex-direction:column}
.top{position:sticky;top:0;z-index:5;display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:10px 20px;
  background:color-mix(in srgb,var(--bg) 88%,transparent);backdrop-filter:blur(8px);border-bottom:1px solid var(--border)}
.tbrand{display:none;font-weight:750;font-size:15px}
.tbrand .htag{margin:0 0 0 6px;vertical-align:middle}
.vtitle{font-size:18px;font-weight:750;margin:0;letter-spacing:-.01em}
.stamp{color:var(--faint);font-size:12px}
.tsp{margin-left:auto}
.tact{display:flex;gap:6px}
main{padding:18px 24px 40px;width:100%;max-width:none;min-width:0;box-sizing:border-box}
.view{display:none}
.view.show{display:block}
.vhead{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:0 0 8px}
.vhead h2{margin:0;font-size:16px;font-weight:750}
.vhead .sp{margin-left:auto}
.desc{color:var(--muted);font-size:13px;margin:0 0 12px;max-width:820px}
.kopts{display:flex;flex-direction:column;gap:10px;margin:4px 0 14px}.kopts label{display:flex;gap:8px;align-items:baseline;cursor:pointer;font-size:13.5px}
.panel{background:var(--surface);border:1px solid var(--border);border-radius:14px;padding:14px 16px;margin:0 0 16px;box-shadow:var(--shadow)}
.panel.none{border-color:var(--border)}
#needs{border:2px solid var(--danger)}
#needs.none{border:1px solid var(--border)}
/* buttons */
.btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;min-height:36px;padding:6px 13px;border-radius:9px;
  border:1px solid var(--border);background:var(--surface-2);font-weight:600;font-size:13px;cursor:pointer;white-space:nowrap}
.btn:hover{border-color:var(--faint)}
.btn.primary{background:var(--accent);border-color:transparent;color:#fff}
:root[data-theme=dark] .btn.primary{color:#0c0f16}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]) .btn.primary{color:#0c0f16}}
.btn.danger{color:var(--danger);border-color:color-mix(in srgb,var(--danger) 40%,var(--border))}
.btn.sm{min-height:32px;padding:4px 10px;font-size:12.5px}
.btn:disabled{opacity:.45;cursor:not-allowed}
.btn svg{width:14px;height:14px}
.icon{width:38px;height:38px;display:grid;place-items:center;border-radius:10px;border:1px solid var(--border);background:var(--surface);cursor:pointer}
.icon svg{width:18px;height:18px}
/* pills, chips, dots */
.pill{display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:700;padding:3px 10px;border-radius:99px;
  background:var(--stop-weak);color:var(--stop);white-space:nowrap}
.pill .dot{width:7px;height:7px;border-radius:50%;background:currentColor}
.pill.run{background:var(--run-weak);color:var(--run)}
.pill.idle{background:color-mix(in srgb,var(--warn) 15%,transparent);color:var(--warn)}
.pill.bad{background:var(--danger-weak);color:var(--danger)}
.sdot{display:inline-block;width:10px;height:10px;border-radius:50%;background:var(--stop);opacity:.6}
.sdot.run{background:var(--run);opacity:1;box-shadow:0 0 0 3px var(--run-weak)}
.sdot.bad{background:var(--danger);opacity:1;box-shadow:0 0 0 3px var(--danger-weak)}
.chip{display:inline-block;font-size:11px;font-weight:700;padding:1px 8px;border-radius:99px;background:var(--stop-weak);color:var(--stop);white-space:nowrap}
.chip.run{background:var(--run-weak);color:var(--run)}
.chip.idle{background:color-mix(in srgb,var(--warn) 15%,transparent);color:var(--warn)}
.chip.bad{background:var(--danger-weak);color:var(--danger)}
.small{font-size:12px;color:var(--faint)}
/* tiles + metrics */
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:0 0 16px}
.tile{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:10px 12px}
.tile .k{font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.05em;color:var(--faint)}
.tile .v{font-size:20px;font-weight:750;margin-top:2px}
.tile .v small{font-size:12px;font-weight:600;color:var(--muted)}
.meter{height:5px;border-radius:9px;background:var(--surface-2);margin-top:6px;overflow:hidden}
.meter i{display:block;height:100%;background:var(--run)}
.meter.warn i{background:var(--warn)} .meter.hot i{background:var(--danger)}
.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:8px;margin:8px 0}
.metric{background:var(--surface-2);border-radius:10px;padding:8px 10px}
.mk{font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.05em;color:var(--faint)}
.mv{font-size:15px;font-weight:650;margin-top:2px;overflow-wrap:anywhere}
.mv small{color:var(--muted);font-weight:500}
.lease-big{font-size:22px;font-weight:800;text-transform:uppercase;letter-spacing:.02em}
.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.jobline{font-size:12.5px;color:var(--muted)}
/* bots table */
table.bots{width:100%;border-collapse:collapse;font-size:13.5px}
table.bots th{text-align:left;font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.05em;color:var(--faint);
  padding:6px 8px;border-bottom:1px solid var(--border)}
table.bots td{padding:9px 8px;border-bottom:1px solid var(--border);vertical-align:middle}
table.bots tr:last-child td{border-bottom:0}
table.bots .nm{font-weight:700}
table.bots .ds{font-size:12px;color:var(--faint);display:-webkit-box;-webkit-line-clamp:1;-webkit-box-orient:vertical;overflow:hidden;
  max-width:520px;cursor:pointer}
table.bots .ds.full{-webkit-line-clamp:unset}
table.bots .acts{display:flex;gap:5px;justify-content:flex-end;flex-wrap:nowrap}
table.bots td.num{font-variant-numeric:tabular-nums;white-space:nowrap;color:var(--muted)}
/* settings list */
.slist{display:flex;flex-direction:column}
.srow{display:flex;align-items:center;gap:12px;padding:9px 2px;border-bottom:1px solid var(--border);min-height:48px}
.srow:last-child{border-bottom:0}
.srow .who{flex:1;min-width:0;font-weight:600}
.srow .who small{display:block;font-weight:500;color:var(--faint)}
.scol{display:flex;flex-direction:column;align-items:center;gap:2px;font-size:10.5px;color:var(--faint);font-weight:700;text-transform:uppercase;min-width:64px}
.shead{display:flex;gap:12px;padding:0 2px 4px;font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.05em;color:var(--faint)}
.shead span:first-child{flex:1;text-align:left;min-width:0}
.shead span{min-width:64px;text-align:center}
.sw{position:relative;width:44px;height:26px;border-radius:99px;border:0;background:var(--stop-weak);cursor:pointer;flex:none;padding:0;
  box-shadow:inset 0 0 0 1px var(--border)}
.sw::after{content:"";position:absolute;top:3px;left:3px;width:20px;height:20px;border-radius:50%;background:#fff;box-shadow:0 1px 2px rgba(0,0,0,.3);transition:left .15s}
.sw.on{background:var(--run)}
.sw.on::after{left:21px}
.sw:disabled{opacity:.45;cursor:not-allowed}
.sub-h{font-size:12px;font-weight:750;text-transform:uppercase;letter-spacing:.05em;color:var(--faint);margin:14px 0 4px}
input[type=time],select{padding:6px 9px;border-radius:9px;border:1px solid var(--border);background:var(--surface);min-height:36px}
/* new task */
#newtask textarea{width:100%;min-height:76px;resize:vertical;font:15px/1.45 var(--font);padding:9px 11px;border-radius:10px;
  border:1px solid var(--border);background:var(--surface);color:var(--text)}
.nt-row{margin-top:8px}
.nt-row select{max-width:340px}
.nav a.newtask{color:var(--accent)}
/* logs */
pre.log{margin:8px 0 0;max-height:62vh;overflow:auto;white-space:pre-wrap;font:12px/1.45 var(--mono);background:var(--surface-2);
  border:1px solid var(--border);border-radius:10px;padding:10px;overflow-wrap:anywhere}
.lchips{display:flex;gap:6px;flex-wrap:wrap}
.lchips button{border:1px solid var(--border);background:var(--surface);border-radius:99px;padding:5px 12px;font-size:12.5px;font-weight:600;cursor:pointer;min-height:34px}
.lchips button.on{background:var(--accent-weak);color:var(--accent);border-color:transparent}
/* empty state */
.empty-ok{display:flex;gap:14px;align-items:center;padding:8px 2px}
.empty-ok .big{width:44px;height:44px;flex:0 0 44px;border-radius:50%;display:grid;place-items:center;background:var(--run-weak);color:var(--run);font-size:22px;font-weight:800}
.empty-ok b{font-size:16px}
.fall{margin:18px 0 6px;font-size:12px;font-weight:750;text-transform:uppercase;letter-spacing:.05em;color:var(--faint)}
.cdesc{color:var(--muted);font-size:13px}
.foot{color:var(--faint);font-size:12px;padding:6px 0 0}
/* toast */
.toast{position:fixed;left:50%;bottom:22px;transform:translateX(-50%) translateY(20px);opacity:0;pointer-events:none;z-index:50;
  background:var(--text);color:var(--bg);padding:10px 16px;border-radius:10px;font-weight:600;font-size:13.5px;max-width:92vw;transition:all .2s}
.toast.show{opacity:1;transform:translateX(-50%)}
/* bottom tabs (phone width) */
.tabs{display:none}
@media (max-width:759px){
  .side{display:none}
  .top{padding:8px 12px;gap:8px}
  .tbrand{display:block}
  .vtitle,.tact,.stamp{display:none}
  main{padding:12px 12px 96px}
  .panel{padding:12px;border-radius:12px}
  .btn{min-height:44px;padding:8px 14px;font-size:14px}
  .btn.sm{min-height:44px;padding:6px 12px;font-size:13.5px}
  .icon{width:44px;height:44px}
  .tabs{display:flex;position:fixed;left:0;right:0;bottom:0;z-index:20;background:var(--surface);border-top:1px solid var(--border);
    padding:4px 4px calc(4px + env(safe-area-inset-bottom))}
  .tabs button{flex:1;display:flex;flex-direction:column;align-items:center;gap:2px;border:0;background:none;color:var(--muted);
    font-size:11.5px;font-weight:650;min-height:54px;padding:6px 0;position:relative;cursor:pointer;border-radius:10px}
  .tabs button svg{width:22px;height:22px}
  .tabs button.on{color:var(--accent);background:var(--accent-weak)}
  .nt-row label:first-child{flex:1 1 100%;display:flex;flex-direction:column;gap:2px;min-width:0}
  .nt-row select{width:100%;max-width:100%;min-width:0}
  .tabs .badge{position:absolute;top:2px;left:calc(50% + 6px);margin:0;font-size:10.5px;min-width:18px;padding:0 5px}
  .toast{bottom:84px}
  table.bots thead{display:none}
  table.bots,table.bots tbody,table.bots tr,table.bots td{display:block;width:100%}
  table.bots tr{border-bottom:1px solid var(--border);padding:8px 0;display:grid;grid-template-columns:20px 1fr auto;gap:2px 8px;align-items:center}
  table.bots tr:last-child{border-bottom:0}
  table.bots td{border:0;padding:2px 0}
  table.bots td.c-dot{grid-row:1}
  table.bots td.c-name{grid-column:2/4}
  table.bots td.c-role{grid-column:2}
  table.bots td.num{grid-column:3;text-align:right}
  table.bots td.c-mem{display:none}
  table.bots td.c-acts{grid-column:1/4}
  table.bots .acts{justify-content:flex-start;flex-wrap:wrap}
  table.bots .ds{max-width:none}
  .nd-form button,.nd-form input{min-height:44px}
  .cv-h a{display:inline-block;padding:8px 4px}
  .metrics{grid-template-columns:1fr 1fr}
}
"""

ICONS = {
    "needs": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.7 21a2 2 0 0 1-3.4 0"/></svg>',
    "chats": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>',
    "sched": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>',
    "bots": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 7.5h.01M7 16.5h.01"/></svg>',
    "lease": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M7 7h10l-3-3M17 17H7l3 3"/></svg>',
    "settings": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/></svg>',
    "plus": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>',
    "home": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2.5"/><path d="M7 9.5l3 2.5-3 2.5M12.5 15H17"/></svg>',
    "logs": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 5h16M4 10h16M4 15h10M4 20h7"/></svg>',
    "pin": pinsui.ICON,
}

BODY = r"""
<body data-host="@@HOST@@" data-single="@@SINGLE@@" data-hostname="@@HOSTNAME@@">
<div class="ms" id="ms">
<nav class="rail" aria-label="Sections">
  <div class="rlogo" data-go="home" role="button" tabindex="0" title="Home: @@TITLE@@ (@@HOSTLABEL@@)" aria-label="Home">@@MARK_rail@@</div>
  <button class="rb" data-go="home" title="Home" aria-label="Home">@@I_home@@<span class="rl">Home</span></button>
  <button class="rb" data-go="chats" title="Chats" aria-label="Chats">@@I_chats@@<span class="badge" id="b-chats"></span><span class="rl">Chats</span></button>
  <button class="rb" id="mvBtn" title="Multiview: several chats side by side" aria-label="Multiview" aria-pressed="false">@@I_multi@@<span class="rl">Multi</span></button>
  <button class="rb" data-go="needs" title="Waiting for you" aria-label="Waiting for you">@@I_needs@@<span class="badge red zero" id="b-needs">0</span><span class="rl">For you</span></button>
  <button class="rb" data-go="new" title="New task" aria-label="New task">@@I_plus@@<span class="rl">New</span></button>
  <button class="rb" data-go="pinned" title="Pinned messages" aria-label="Pinned messages">@@I_pin@@<span class="rl">Pinned</span></button>
  <span class="rsp"></span>
  <button class="rb" data-go="sched" title="Schedules: tasks Claude runs by itself on a timer" aria-label="Schedules">@@I_sched@@<span class="rl">Schedules</span></button>
  <button class="rb" data-go="bots" title="Bots" aria-label="Bots">@@I_bots@@<span class="badge" id="b-bots"></span><span class="rl">Bots</span></button>
  <button class="rb" data-go="settings" title="Settings" aria-label="Settings">@@I_settings@@<span class="badge" id="b-upd"></span><span class="rl">Settings</span></button>
  <button class="rb" id="themeBtn" title="Theme" aria-label="Theme"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.8A9 9 0 1 1 11.2 3 7 7 0 0 0 21 12.8z"/></svg></button>
</nav>
<section class="cl" aria-label="Chats">
  @@BRANDBAR@@
  <header class="cl-h">
    <h1 id="clTitle">Chats</h1><span class="sp"></span>
    <button class="chp-ib" id="mvBtn2" title="Multiview: several chats side by side" aria-label="Multiview" aria-pressed="false">@@I_multi@@</button>
    <button class="chp-ib" id="refreshBtn" title="Refresh" aria-label="Refresh"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.64-6.36M21 3v6h-6"/></svg></button>
    <button class="chp-ib" id="clMenuBtn" title="More" aria-label="More" aria-haspopup="menu"><svg viewBox="0 0 24 24" fill="currentColor"><circle cx="12" cy="5" r="1.8"/><circle cx="12" cy="12" r="1.8"/><circle cx="12" cy="19" r="1.8"/></svg></button>
    <div class="menu" id="clMenu" role="menu" hidden>
      <button role="menuitemradio" data-grp="person">One chat per person</button>
      <button role="menuitemradio" data-grp="order">One chat per task</button>
    </div>
  </header>
  <div class="cl-search"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>
    <input id="clQ" type="search" placeholder="Search" aria-label="Search chats" autocomplete="off"></div>
  <div class="cl-chips" role="tablist" aria-label="Filter">
    <button role="tab" data-f="all">All</button><button role="tab" data-f="needs">Waiting for you</button><button role="tab" data-f="working">Working</button><button role="tab" data-f="done">Done</button>
  </div>
  <div class="cl-note" id="clNote"></div>
  <div class="cl-list" id="clist"><div class="cl-empty">Loading...</div></div>
</section>
<section class="cvp" id="cvPane" aria-label="Conversation">
  <div class="cv-empty" id="cvEmpty"><div class="cv-e-ic">@@MARK_empty@@</div><h2>Pick a chat</h2><p>Choose a conversation on the left, or start a <a data-go="new">new task</a>.</p></div>
  @@CHATHTML@@
</section>
@@MVHTML@@
@@HOMEHTML@@
@@PINSHTML@@
<section class="pg" data-pg="new" aria-label="New task">
  <div class="pg-in narrow">
    @@BRANDBAR@@
    <h1>New task</h1>
    <p class="desc">A new Claude worker starts on the active computer and opens here as a chat.</p>
    <div class="panel" id="newtask">
      <label class="small nt-l nt-name">Name (optional)<input type="text" id="ntName" maxlength="40" autocomplete="off" placeholder="e.g. Weekly report: the chat then shows as Owner (Weekly report)"></label>
      <textarea id="ntText" maxlength="8000" rows="6" placeholder="What should Claude do?"></textarea>
      <details class="nt-more"><summary>Options</summary>
        <label class="small nt-l">About an earlier chat (optional)<select id="ntTarget"><option value="">nothing (new topic)</option></select></label>
        <label class="row small"><input type="checkbox" id="ntChat"> it may reply in Google Chat</label>
      </details>
      <div class="row nt-row"><span class="small" id="ntCount">0 / 8000</span><span class="sp"></span><button class="btn primary big" id="ntGo">Start</button></div>
    </div>
  </div>
</section>
<section class="pg" data-pg="settings" aria-label="Settings">
  <div class="pg-in">
    @@BRANDBAR@@
    <div class="pg-h"><h1>Settings</h1><span class="pill" id="hostpill" title="Which computer runs the bots"><span class="dot"></span>&mdash;</span><span class="stamp" id="stamp"></span></div>
    <div class="set-wrap">@@SETNAV@@<div class="set-main">
    <div class="subp" data-sub="bots">
      <div class="cfg-slot" data-cfg="bots"></div>
      <div class="tiles" id="tiles"></div>
      <div class="panel">
        <div class="vhead"><h2>Bots &amp; services</h2><span class="small" id="botsum"></span><span class="sp"></span><span class="row" id="botbulk"></span></div>
        <div id="bots"><div class="cdesc">loading...</div></div>
      </div>
      <div class="panel" hidden>
        <div class="vhead"><h2 id="sessT">Claude sessions</h2><span class="sp"></span><span class="pill" id="opill"><span class="dot"></span>0</span></div>
        <div id="sess"></div>
        <div id="sessChats"></div>
      </div>
      <details class="fold panel" id="aother"><summary id="aothers">Other bot events</summary><div id="aotherlist"></div></details>
    </div>
    <div class="subp" data-sub="conn">
      <div class="cfg-slot" data-cfg="conn"></div>
      <p class="desc">Chat apps the bots use, and the remote machine.<br>Alias is the short label on chats; "Check every" is how often a bot looks for messages.</p>
      <div class="cn-grid" id="connList"><div class="cdesc">loading...</div></div>
      <div class="small gx-stamp" id="connStamp"></div>
    </div>
    <div class="subp" data-sub="groups">
      <div class="cfg-slot" data-cfg="groups"></div>
      <div id="grpView"><div class="cdesc">loading...</div></div>
      <div id="grpOverview"><div class="panel"><div class="vhead"><h2>Who has what access</h2></div><div id="axGroups"><div class="cdesc">loading...</div></div></div></div>
      <div class="small gx-stamp" id="grpStamp"></div>
    </div>
    <div class="subp" data-sub="lease">
      <div class="cfg-slot" data-cfg="lease"></div>
      <div class="panel" id="lease">
        <div class="vhead"><h2>Which computer runs the bots</h2><span class="sp"></span><span class="pill" id="lpill"><span class="dot"></span>&mdash;</span></div>
        <p class="desc" id="leasedesc"></p>
        <div class="metrics" id="lmetrics"></div>
        <div class="row"><button class="btn" id="takeBtn"></button><button class="btn" id="releaseBtn"></button><span class="jobline" id="ljob"></span></div>
        <label class="row" id="autoTakeRow" style="gap:8px;align-items:center;cursor:pointer"><input type="checkbox" id="autoTake">
          <span><b>Weekdays: laptop takes the bots back automatically</b><br><small class="desc">Mon-Fri, 3 min after the laptop starts, once a day. A manual switch to the phone is kept for the rest of that day.</small></span></label>
        <div class="row" style="display:none"><button class="btn sm" id="hLaptop"></button><button class="btn sm" id="hPhone"></button></div>
        <pre class="log" id="ltext" style="display:none"></pre>
      </div>
      <div class="panel" id="syncP">
        <div class="vhead"><h2>Order + transcript sync</h2><span class="sp"></span><span class="pill" id="spill"><span class="dot"></span>&mdash;</span></div>
        <p class="desc">Chats are copied to the other computer, so it can show and resume them.<br>Wi-Fi: live chats every minute, the rest every 5 min. Mobile data: live chats only, within a daily cap.</p>
        <div class="metrics" id="smetrics"></div>
      </div>
    </div>
    <div class="subp" data-sub="keys">
      <div class="cfg-slot" data-cfg="keys"></div>
      <div class="panel" id="themeP">
        <div class="vhead"><h2>Appearance</h2></div>
        <p class="desc">Colours for every view, stored on this device.<br>Home stays dark with Dimmed or Neon.</p>
        <div class="kopts" id="thOpts" role="radiogroup" aria-label="Theme">
          <label><input type="radio" name="thm" value="auto"> <span><b>Auto</b> <span class="hx-dim">(default)</span> Light from 07:00 to 18:00 (this device's clock), dark at night (Home neon, other pages Dimmed)</span></label>
          <label><input type="radio" name="thm" value="light"> <span><b>Light</b> warm off-white, for daytime</span></label>
          <label><input type="radio" name="thm" value="neon"> <span><b>Neon</b> the dark terminal look</span></label>
          <label><input type="radio" name="thm" value="dimmed"> <span><b>Dimmed</b> soft dark grey, calm colours, easy on the eyes</span></label>
        </div>
      </div>
      <div class="panel" id="keysP">
        <div class="vhead"><h2>Multiview: switch between chats</h2></div>
        <p class="desc">Moves the cursor to the next chat's message box. Stored on this device.</p>
        <div class="kopts" id="kOpts" role="radiogroup" aria-label="Pane switching keys">
          <label><input type="radio" name="mvk" value="alt"> <b>Alt + 1-6</b> jump to a chat, <b>Alt + ]</b> / <b>Alt + [</b> next / previous <span class="hx-dim">(default; like browser and terminal tabs)</span></label>
          <label><input type="radio" name="mvk" value="tab"> <b>Tab</b> / <b>Shift + Tab</b> next / previous <span class="hx-dim">(Tab no longer moves between buttons in multiview)</span></label>
          <label><input type="radio" name="mvk" value="ctrl"> <b>Ctrl + Shift + &rarr;</b> / <b>&larr;</b> next / previous, <b>Ctrl + Shift + 1-6</b> jump</label>
          <label><input type="radio" name="mvk" value="off"> Off</label>
        </div>
        <p class="desc">Always on in multiview: <b>Esc</b> restores a maximized chat.</p>
      </div>
      <div class="panel" id="keysP2">
        <div class="vhead"><h2>Chats and multiview: keys</h2></div>
        <p class="desc">Work with any of the schemes above (not with Off). Stored on this device.</p>
        <div class="kopts">
          <div><b>Ctrl + K</b> find a chat: in multiview it opens in a new pane, elsewhere it opens normally</div>
          <div><b>Alt + N</b> new task (in multiview: in a new pane)</div>
          <div><b>Alt + M</b> multiview on / off</div>
          <div><b>Alt + +</b> add a chat to multiview (from any page)</div>
          <div><b>Alt + &minus;</b> close the active chat pane</div>
          <div><b>Alt + 0</b> replace the active chat pane</div>
          <div><b>Alt + &larr; &rarr; &uarr; &darr;</b> move the active chat pane across the split (swaps it with its neighbour)</div>
          <div><b>Page Up</b> / <b>Page Down</b> scroll the messages (the active pane in multiview), also while typing; <b>Ctrl + Home</b> / <b>Ctrl + End</b> top / bottom</div>
          <div>In the chat list: <b>&uarr;</b> / <b>&darr;</b> move, <b>Enter</b> open, <b>Esc</b> close</div>
        </div>
      </div>
      <div class="panel" id="keysP3">
        <div class="vhead"><h2>Chat: sending to Claude</h2></div>
        <p class="desc">Like the Claude terminal. Always on.</p>
        <div class="kopts">
          <div><b>Enter</b> send &middot; <b>Shift + Enter</b> new line</div>
          <div><b>Ctrl + Enter</b> stop what Claude is doing and send this instead</div>
          <div><b>Esc</b> within 10 s of sending: take the message back: Claude stops, the message is removed from the chat, your text returns to the box</div>
          <div><b>Esc</b> with an empty box: close the chat</div>
          <div><b>1</b> &ndash; <b>9</b> when Claude asks &ldquo;Do you want to proceed?&rdquo; (and you are not typing): pick that option</div>
          <div>Right-click / long-press a message (or &#x1F5D1;): copy or delete it</div>
          <div>Tables and code blocks: <b>Copy</b> buttons (Copy = Google Chat ready, Copy for Sheets = cells)</div>
        </div>
      </div>
    </div>
    <div class="subp" data-sub="sched">
      <div class="cfg-slot" data-cfg="sched"></div>
      <div class="panel" id="schedP">
        <div class="vhead"><h2>Scheduled tasks</h2><span class="sp"></span><span class="small" id="schedTz"></span></div>
        <p class="desc">Each schedule starts a worker at its time; it shows in Chats.<br>It runs on the active computer, and a missed run starts once when one is back (within 6 h).</p>
        <div id="schedList"><div class="small">loading&hellip;</div></div>
      </div>
    </div>
    <div class="subp" data-sub="know">
      <div class="cfg-slot" data-cfg="know"></div>
      <div class="panel" id="knowP">
        <div class="vhead"><h2>Knowledge (learned lessons)</h2><span class="sp"></span><span class="small" id="knowCnt"></span></div>
        <p class="desc">Short rules workers learned when someone corrected them.<br>Each workspace only gets its own lessons; General is about the bots.<br>Lessons about permissions, prod or secrets wait as <b>proposed</b> until you approve them.</p>
        <p class="desc">Every worker gets the newest lessons of its workspace and can search the rest.<br>They never override the rules or the permission switches.</p>
        <div class="row" style="gap:6px;margin:6px 0"><input id="knowQ" placeholder="Search lessons" style="flex:1"><span class="small" id="knowNew"></span></div>
        <details id="knowAdd" style="margin:8px 0"><summary class="small">+ Add a lesson</summary>
          <div style="display:grid;gap:6px;margin-top:6px">
            <textarea id="knowText" rows="2" placeholder="What to do next time (one rule)"></textarea>
            <input id="knowWhy" placeholder="Why (what went wrong), optional">
            <div class="row"><select id="knowScope"></select><button class="btn primary sm" id="knowSave">Add</button></div>
          </div></details>
        <div class="row" style="gap:6px;margin:10px 0 4px;align-items:center" id="knowOrgs"></div>
        <div class="row" style="gap:6px;margin:6px 0" id="knowFilt"></div>
        <div id="knowList"><div class="small">loading&hellip;</div></div>
      </div>
    </div>
    <div class="subp" data-sub="notif">
      <div class="cfg-slot" data-cfg="notif"></div>
      <div class="panel" id="notifP">
        <div class="vhead"><h2>Notifications</h2><span class="sp"></span><span class="pill" id="npill"><span class="dot"></span>&mdash;</span></div>
        <p class="desc">A push on this device when something needs you.<br>Several asks within a minute become one push; seen items never push.</p>
        <div class="row"><button class="btn primary" id="nOn">Allow notifications</button><button class="btn" id="nTest">Send test</button><button class="btn" id="nLocal" title="Shows a notification straight from this page: if this one does not appear, the browser or the OS (Windows notification settings, Focus / Do not disturb) blocks it">Test notification (local)</button><button class="btn danger" id="nOff">Turn off</button></div>
        <div class="small" id="nInfo" style="margin-top:8px"></div>
      </div>
    </div>
    <div class="subp" data-sub="replies">
      <div class="cfg-slot" data-cfg="replies"></div>
      <div class="panel"><div class="vhead"><h2>Who has what access</h2></div><div id="axPeople"><div class="cdesc">loading...</div></div></div>
      <details class="man-fold" id="repFold"><summary>Reply switches (Google Chat) <small>(or ask Claude above)</small></summary>
      <div class="panel" id="replies">
        <div class="vhead"><h2>Who the Google Chat bot answers</h2></div>
        <p class="desc">DM: the bot answers that person in their DM with you. Spaces: only messages that @mention you. Applies at once.</p>
        <div id="rlist"></div>
      </div>
      </details>
      <div class="panel" id="quietP" style="display:none">
        <div class="vhead"><h2>Night pause (phone)</h2><span class="sp"></span><span class="pill" id="qpill"><span class="dot"></span>off</span></div>
        <p class="desc">Stops phone services and idle Claude sessions in this window (your timezone) and brings them back after.</p>
        <div class="row"><label>from <input type="time" id="qstart"></label><label>to <input type="time" id="qend"></label>
          <span class="sp"></span><label class="row">enabled <button class="sw" id="qsw" role="switch" aria-label="Night pause enabled"></button></label></div>
      </div>
    </div>
    <div class="subp" data-sub="workdirs"><div class="cfg-slot" data-cfg="workdirs"></div>@@WDHTML@@</div>
    <div class="subp" data-sub="safety"><div class="cfg-slot" data-cfg="safety"></div>@@SAFETYHTML@@</div>
    <div class="subp" data-sub="stats"><div class="cfg-slot" data-cfg="stats"></div>@@STATSHTML@@</div>
    <div class="subp" data-sub="logs">
      <div class="cfg-slot" data-cfg="logs"></div>
      <div class="panel">
        <div class="vhead"><h2>Logs</h2><span class="small" id="logwhat">last 100 lines</span><span class="sp"></span><button class="btn sm" id="logReload">Reload</button></div>
        <div class="lchips" id="logchips"></div>
        <pre class="log" id="logPre">Pick a service above.</pre>
      </div>
    </div>
    <div class="subp" data-sub="about">
      <div class="cfg-slot" data-cfg="about"></div>@@UPDHTML@@
      <details class="man-fold" id="brFold"><summary>Dashboard title <small>(or ask Claude above)</small></summary>
      <div class="panel">
        <div class="vhead"><h2>Dashboard title</h2></div>
        <p class="small">Shown top left, in the browser tab and as the installed app's name. Saved on both computers.</p>
        <div style="display:grid;grid-template-columns:max-content minmax(0,340px);gap:8px 12px;align-items:center;max-width:520px">
          <label for="brT">Title</label><input id="brT" maxlength="48" value="@@BR_T@@">
          <label for="brS">Subtitle</label><input id="brS" maxlength="40" value="@@BR_S@@">
          <label for="brA">App name (short)</label><input id="brA" maxlength="16" value="@@BR_A@@">
        </div>
        <div style="margin-top:10px;display:flex;gap:8px"><button class="btn primary sm" id="brSave">Save</button><button class="btn ghost sm" id="brReset">Reset to default</button><span class="small" id="brMsg"></span></div>
      </div>
      </details>
      <div class="panel">
        <div class="vhead"><h2>About AgentLord</h2></div>
        <p><b>AgentLord</b>: one dashboard for Claude workers that answer Google Chat, Teams and Telegram, with knowledge base, schedules, multiview and push.</p>
        <p>Developed by <a href="https://github.com/LordMilan" target="_blank" rel="noopener">@LordMilan</a>.</p>
        <p class="small">Open source (Apache-2.0). Roadmap: docs/ROADMAP.md.</p>
      </div>
    </div>
    </div></div>
    <div class="foot" id="foot"></div>
  </div>
</section>
</div>
<nav class="tabs" aria-label="Sections">
  <button data-go="home">@@I_home@@Home</button>
  <button data-go="chats">@@I_chats@@Chats<span class="badge" id="t-chats"></span></button>
  <button data-go="new">@@I_plus@@New</button>
  <button data-go="needs">@@I_needs@@For you<span class="badge red zero" id="t-needs">0</span></button>
  <button data-go="pinned">@@I_pin@@Pinned</button>
  <button data-go="settings">@@I_settings@@Settings<span class="badge" id="t-upd"></span></button>
</nav>
<div class="toast" id="toast" role="status" aria-live="polite"></div>
<script>
const HOST=document.body.dataset.host, OTHER=HOST==='laptop'?'phone':'laptop';
@@OPTJS@@
/* single-computer install (no phone peer, or the phone marked Not needed): nothing about the lease / the other host is
   shown; the host is "This computer" (hostname in tooltips) and nothing is ever "standby" */
const SINGLE=document.body.dataset.single==='1', HOSTNAME=document.body.dataset.hostname||'';
if(SINGLE)document.body.classList.add('single');
function hostName(h){return SINGLE?'This computer':(h||HOST);}
const Q=new URLSearchParams(location.search), T=Q.get('t')||'';
/* 2026-12-07 multiview: ?pane=<id> = this page inside a multiview iframe (only the chat panel); mvOn = the grid is shown */
const PANE=Q.get('pane')||''; if(PANE)document.body.classList.add('pane');
var mvOn=false, mvReady=false;
const api=p=>T?p+(p.includes('?')?'&':'?')+'t='+encodeURIComponent(T):p;
const esc=s=>(s==null?'':''+s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const $=id=>document.getElementById(id);
/* 2026-12-07 friendly bot names: ONE map shared by ui.py and home.py. Display only: units, files and service keys
   keep their technical ids (shown underneath as small mono text). */
/* 2026-12-07 split: every bot belongs to ONE group: work | client | core (shared plumbing, a slim strip).
   [label, description, group] */
const BOT_NAMES={
  // [label, what it does (1-2 plain sentences), group, connects (sources -> targets)]
  'chat-orders':['Task Runner',"The dashboard's task runner: starts every New task / Continue / scheduled run as an ORDER worker (Claude) on the active computer and tracks it on the board. Needed on every install. When Google Chat is set up it also turns teammates' asks in the people.json DMs and spaces into workers.",'work','Dashboard (New task, Continue, schedules) + Google Chat asks if set up → ORDER workers → replies'],
  'alert-watcher':['Alarm Triage',"Reads alarm cards posted in Chat, has Claude look into each one and posts a short verdict (urgent or not, and why).",'work','Chat alarm spaces → verdict in the alarm thread'],
  'teams-mediator':['Teams Requests',"Reads teammates' Microsoft Teams chats, hands each ask to that person's Claude session (on this computer by default, or on a remote machine if you set one up; their permission switches apply) and posts the replies back in Teams as you. Questions for you go to Telegram and Needs you.",'client','Microsoft Teams (DMs, group chats) → Claude worker → Teams'],
  'teams-keeper':['Teams Login Keeper',"Keeps the Microsoft Teams login signed in (msteams CLI). When Microsoft wants a real sign-in it opens the sign-in page and sends you the Authenticator number on Telegram and in Needs you.",'client','Microsoft Teams login → Telegram + Needs you'],
  'telegram':['Telegram Remote',"Your main Telegram bot: talk to the Claude sessions, see screens, send keys, switch the active computer.",'core','Telegram (your chat) ↔ Claude sessions (named sessions, ORDER-*)'],
  'gchat-bridge':['Notes → Claude',"Messages you write in your own Chat notes space that start with \"cc \" or \"/\" are handed to a Claude session, and its answer is posted back.",'core','Google Chat notes space → Claude session → notes space'],
  'scheduler':['Scheduler',"Starts recurring and one-time scheduled tasks, each in its own chat.",'core','config/schedules.json → Claude workers'],
  'bot-host':['Host Lease',"Decides which computer runs the bots: a heartbeat, failover when the active one goes quiet, and the hand-over of cursors and order state.",'core','lease ↔ hosts; order sync between them'],
  'bot-tmux':['Session Keeper',"Keeps the tmux server alive so Claude sessions and ORDER workers survive restarts of the bots.",'core','tmux server → every Claude session'],
  'tmux-keeper':['Session Keeper',"Keeps the tmux server alive (it owns every Claude session on the phone).",'core','tmux server → every Claude session'],
  'dashboard':['Dashboard',"This dashboard: chats, workers, bots and settings; also sends the Needs-you push notifications.",'core','browser ↔ this computer; push service → your browsers'],
  'push':['Push sender',"Runs inside the dashboard: every 30 s it checks Needs you and sends one Web Push (batched, quiet hours, daily reds only for things that need you).",'core','Needs you + radar reds → Web Push → your browsers'],
  'order-sync':['Order sync',"Runs inside Host Lease: copies ended orders, task files and transcripts to the other computer, so chats open without a round trip.",'core','orders/ ↔ other computer (orders/sync/peer/)'],
  'cred-sync':['Login Sync',"Keeps the Claude logins the same on both computers (every 60 s; the newer token wins).",'core','Claude login files ↔ other computer'],
  'claude-cred-push':['Login Sync (push)',"The other side of Login Sync: pushes fresh Claude logins when the peer cannot pull them.",'core','Claude logins → other computer']};
const BOT_ALIAS={'bot-chat-orders':'chat-orders','bot-gchat':'gchat-bridge','bot-alert':'alert-watcher',
  'bot-teams':'teams-keeper','bot-teams-requests':'teams-mediator','bot-scheduler':'scheduler',
  'bot-telegram':'telegram','telegram-bridge':'telegram','bridge':'telegram','bot-dashboard':'dashboard',
  'bot-tmux':'bot-tmux'};
const BOT_GROUPS=[['work',CONN_ALIAS.gchat||'Work','Team work from Google Chat: teammates\' asks become workers, alarms get triaged.'],
  ['client',CONN_ALIAS.teams||'Client','Client work from Teams: each person gets a worker, on this computer (or a remote machine if you set one up).'],
  ['core','Core','Shared plumbing for both groups: your remote controls, the host lease, sessions, logins and this dashboard.']];
function botInfo(id){
  id=(id||'')+''; let k=id.replace(/\.(py|service|log)$/,'');
  const par=k.match(/\(([\w-]+)\)\s*$/); if(par)k=par[1];  // "label (unit-id)"
  k=BOT_ALIAS[k]||k;
  const cs=k.match(/^claude-cred-sync(?:-acct(\d+))?$/);
  if(cs)return {id,label:'Login Sync'+(cs[1]?' · acct '+cs[1]:''),desc:'Keeps the Claude account '+(cs[1]||'')+' login the same on phone and laptop (every 60 s; the newer token wins).',group:'core',conn:'Claude login (acct '+(cs[1]||'')+') ↔ other computer'};
  const v=BOT_NAMES[k]; return v?{id,label:v[0],desc:v[1],group:v[2]||'core',conn:v[3]||''}:null;
}
function botGroup(id){const b=botInfo(id);return b?b.group:'core';}
/* rows grouped work / client / core; each section gets its colour, an on/off count and its own table */
function grpSplit(rows){const by={work:[],client:[],core:[]};rows.forEach(r=>by[botGroup(r.name)].push(r));return by;}
function botGroupsHtml(rows){
  const by=grpSplit(rows);
  return BOT_GROUPS.filter(g=>by[g[0]].length).map(([k,lab,ds])=>{const r=by[k],on=r.filter(b=>b.running).length,
      srv=r.filter(b=>b.role==='serving').length,sb=r.filter(b=>b.role==='idling'||b.role==='standby').length,bad=r.filter(b=>b.bad).length;
    return '<section class="bgrp g-'+k+'"><div class="bgrp-h"><span class="bgrp-n">'+lab+'</span><span class="bgrp-d">'+esc(ds)+'</span><span class="sp"></span>'+
      '<span class="bgrp-c" title="units running / total">'+on+'/'+r.length+' on</span>'+(srv?'<span class="bgrp-c run">'+srv+' serving</span>':'')+
      (sb?'<span class="bgrp-c">'+sb+(SINGLE?' idle':' standby')+'</span>':'')+(bad?'<span class="bgrp-c bad">'+bad+' failed</span>':'')+'</div>'+botTable(r)+'</section>';}).join('');
}
function botLabel(id){const b=botInfo(id);return b?b.label:(id||'');}
function botDesc(id){const b=botInfo(id);return b?b.desc:'';}
/* label + id under it (small mono); tooltip = description (+ extra) */
function botNameHtml(id,extra){const b=botInfo(id);if(!b)return '<span class="bn"><span class="bn-l">'+esc(id)+'</span></span>';
  return '<span class="bn" title="'+esc(b.desc+(extra?'\n'+extra:''))+'"><span class="bn-l">'+esc(b.label)+'</span><span class="bn-id">'+esc(id)+'</span></span>';}
let toastT;
function toast(m){const t=$('toast');t.textContent=m;t.classList.add('show');clearTimeout(toastT);toastT=setTimeout(()=>t.classList.remove('show'),4500);}
/* 2026-12-07 ui2: the button that started a request is disabled (aria-busy) until the request finishes */
let uiClickBtn=null;
document.addEventListener('click',e=>{uiClickBtn=e.target.closest&&e.target.closest('button,[role=button]');setTimeout(()=>{uiClickBtn=null;},0);},true);
async function uiBusy(fn){
  const b=uiClickBtn&&uiClickBtn.isConnected&&!uiClickBtn.disabled&&uiClickBtn.tagName==='BUTTON'&&!uiClickBtn.classList.contains('tsw')?uiClickBtn:null;
  if(b){b.disabled=true;b.setAttribute('aria-busy','true');}
  try{return await fn();}finally{if(b&&b.getAttribute('aria-busy')==='true'){b.removeAttribute('aria-busy');b.disabled=false;}}
}
async function post(body){
  return uiBusy(async()=>{const r=await fetch(api('/api/action'),{method:'POST',headers:{'Content-Type':'application/json','X-Dash':'1'},body:JSON.stringify(body)});
    return r.json();});
}
function age(s){if(s==null)return '&mdash;';s=Math.max(0,Math.floor(+s));return s<60?s+'s':s<3600?Math.floor(s/60)+'m '+(s%60)+'s':s<86400?Math.floor(s/3600)+'h '+Math.floor(s%3600/60)+'m':Math.floor(s/86400)+'d';}
function metric(k,v){return '<div class="metric"><div class="mk">'+k+'</div><div class="mv">'+v+'</div></div>';}
function tile(k,v,pct){const b=pct!=null?'<div class="meter '+(pct>=90?'hot':pct>=70?'warn':'')+'"><i style="width:'+Math.min(100,pct)+'%"></i></div>':'';
  return '<div class="tile"><div class="k">'+k+'</div><div class="v">'+v+'</div>'+b+'</div>';}
const BI={play:'<svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>',
  stop:'<svg viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="6" width="12" height="12" rx="2"/></svg>',
  restart:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.64-6.36M21 3v6h-6"/></svg>',
  log:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 5h16M4 10h16M4 15h10M4 20h7"/></svg>'};

@@THEMEJS@@

/* navigation (messenger layout): sec = chats | new | settings; "needs" = chats filtered; bots/lease/replies/logs = settings tabs */
const narrow=matchMedia('(max-width:759px)');
let sec='chats', sub='bots', view='chats', needsN=0;
/* 2026-12-07: a tab tap on a phone parks the open chat (chatui.chatPark); Chats brings it back as it was */
function go(v,keepChat){
  const prevSec=sec, prevNeeds=clFilter==='needs';
  const back=v==='chats'&&!keepChat&&narrow.matches&&$('chp').hidden&&CH.parked&&(prevSec!=='chats'||prevNeeds);
  if(back){clFilter='all';}
  if(v==='needs'){sec='chats';clFilter='needs';}
  else if(v==='chats'){sec='chats';if(clFilter==='needs')clFilter='all';}
  else if(['bots','conn','groups','lease','sched','know','notif','replies','workdirs','safety','stats','logs','keys','about'].includes(v)){sec='settings';sub=v;}
  else if(v==='settings'){sec='settings';}
  else sec=v;
  view=sec==='settings'?sub:sec;
  document.body.dataset.sec=sec;
  applyTheme();
  document.querySelectorAll('[data-go]').forEach(b=>{const g=b.dataset.go;
    b.classList.toggle('on',g===v||(g==='chats'&&sec==='chats'&&clFilter!=='needs'&&v!=='needs')||(g==='needs'&&sec==='chats'&&clFilter==='needs')||
      (g==='settings'&&sec==='settings'&&(narrow.matches||(sub!=='bots'&&sub!=='sched')))||(g==='bots'&&sec==='settings'&&sub==='bots'&&!narrow.matches)||(g==='sched'&&sec==='settings'&&sub==='sched'&&!narrow.matches));});
  document.querySelectorAll('.subtabs [data-sub]').forEach(b=>{b.setAttribute('aria-selected',String(b.dataset.sub===sub));});
  document.querySelectorAll('.subp').forEach(p=>p.classList.toggle('show',p.dataset.sub===sub));
  /* 2026-12-07: the bottom bar stays visible over an open chat on phones; Chats / For you there go back to the list */
  if(back&&chatUnpark())return;
  if(!keepChat&&narrow.matches&&!$('chp').hidden&&(sec!=='chats'||v==='chats'||v==='needs')){
    if(v==='chats'){CH.parked=null;chatClose(true);}else chatPark();}
  else if(v==='chats'&&!keepChat&&prevSec==='chats'&&!prevNeeds)CH.parked=null;  /* Chats on the list itself: forget */
  if(!keepChat)try{history.replaceState(history.state,'','#'+v);}catch(e){}
  if(sec==='chats'&&lastAct)renderList(lastAct);
  if(sec==='new')setTimeout(()=>$('ntText').focus(),60);
  if(sec==='pinned'&&typeof pinsLoad==='function')pinsLoad(true);  // pinned messages
  if(sub==='logs'&&sec==='settings'&&!logSel&&logNames.length)loadLog(logDefault());
  if(sec==='settings'&&(sub==='conn'||sub==='groups'))loadGroups();
  if(sec==='settings'&&sub==='notif')pushRender();
  if(sec==='settings'&&sub==='sched')schedLoad();
  if(sec==='settings'&&sub==='know')knowLoad();
  if(sec==='settings'&&sub==='safety')safetyLoad();
  if(sec==='settings'&&sub==='workdirs')workdirsLoad();
  if(sec==='settings'&&sub==='about')updLoad(false);
  if(sec==='settings'&&typeof setNavSync==='function')setNavSync();
  if(sec==='settings'&&(sub==='replies'||sub==='groups')&&typeof axLoad==='function')axLoad();
  if(sec==='settings'&&sub==='stats'&&typeof statsLoad==='function')statsLoad();
  if(sec==='settings'&&typeof cfgBanner==='function')cfgBanner();
  if(typeof homeVis==='function')homeVis(sec==='home');
  if(typeof mvShow==='function')mvShow(sec==='multi');
}
document.addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ')&&e.target.matches&&e.target.matches('.rlogo[data-go],.brandbar[data-go]')){e.preventDefault();go(e.target.dataset.go);}});
document.addEventListener('click',e=>{const b=e.target.closest('[data-go]');if(!b)return;e.preventDefault();go(b.dataset.go);});
document.querySelectorAll('.subtabs [data-sub]').forEach(b=>b.onclick=()=>go(b.dataset.sub));
function setBadge(id,txt,red){const b=$(id);if(!b)return;b.textContent=txt==null?'':txt;if(red!==undefined)b.classList.toggle('zero',!red);}
@@ACTJS@@
@@CHATJS@@
@@SAFETYJS@@
@@WDJS@@
@@UPDJS@@
/* New task: a request file that chat-orders picks up on the active host; the new chat opens at once */
$('ntText').oninput=()=>{$('ntCount').textContent=$('ntText').value.length+' / 8000';};
$('ntText').onkeydown=e=>{if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();$('ntGo').click();}};
let ntHosts={};
function fillTargets(ws){
  const sel=$('ntTarget'), cur=sel.value;
  const opts=(ws||[]).filter(w=>w.kind==='order'&&w.status!=='starting').slice(0,40);
  ntHosts={}; opts.forEach(w=>ntHosts[w.name]=w.host);
  sel.innerHTML='<option value="">nothing (new topic)</option>'+opts.map(w=>'<option value="'+esc(w.name)+'">'+esc(personOf(w)+': '+(typeof shortTitle==='function'?shortTitle(w):(w.ask||'').slice(0,60)))+'</option>').join('');
  if(cur&&ntHosts[cur]!==undefined)sel.value=cur;
}
$('ntGo').onclick=async()=>{
  const text=$('ntText').value.trim(), tgt=$('ntTarget').value, chat=$('ntChat').checked, label=$('ntName').value.trim();
  if(!text){toast('Type what Claude should do first');$('ntText').focus();return;}
  $('ntGo').disabled=true; $('ntGo').textContent='Starting...';
  try{const j=await post({action:'worker_request',text,from:tgt,chat_reply:chat,label,host:tgt?(ntHosts[tgt]||''):''});
    if(j.ok){$('ntText').value='';$('ntName').value='';$('ntCount').textContent='0 / 8000';$('ntChat').checked=false;$('ntTarget').value='';toast('Started');
      if(j.name)chatOpen(j.name,j.host||'',{starting:true});
      if(j.name&&typeof window.mvPaneStarted==='function')window.mvPaneStarted(j.name,j.host||'');}
    else toast(j.msg||'Could not start');}
  catch(e){toast(''+e);}
  $('ntGo').disabled=false; $('ntGo').textContent='Start'; setTimeout(loadActivity,800);
};
/* called after every activity render */
function onActivity(d,nNeeds){
  fillTargets(d.workers); renderSessChats(d);
  needsN=nNeeds;
  setBadge('b-needs',nNeeds,nNeeds>0); setBadge('t-needs',nNeeds,nNeeds>0);
  const work=d.workers.filter(w=>w.status==='working').length;
  setBadge('b-chats',work||''); setBadge('t-chats',work||'');
  if(typeof homeActivity==='function')homeActivity(d);
}

/* lease (both status shapes) */
function leaseNorm(L){
  if(!L)return {};
  if(HOST==='laptop')return {active:L.chat?L.chat.active:L.cache_active,beat:L.chat?L.chat.beat_age_s:null,seq:L.seq,job:L.job,
    releasing:L.releasing,failover:L.failover_s,text:L.status_text||'',
    m:metric('Active (laptop cache)','<span class="lease-big">'+esc(L.cache_active||'?')+'</span>')+metric('Seq',esc(L.seq))+
      metric('Laptop cache confirmed',age(L.confirmed_age_s)+' <small>ago</small>')+
      (L.chat?metric('Chat lease: last beat',age(L.chat.beat_age_s)+' <small>ago (failover '+esc(L.failover_s)+' s)</small>'):metric('Chat lease','<small>reading...</small>'))+
      (Object.keys(L.pins||{}).length?metric('Pins','<small>'+esc(JSON.stringify(L.pins))+'</small>'):'')};
  return {active:L.active,beat:L.beat_age_s,seq:L.seq,job:L.job,releasing:L.releasing,failover:L.failover_s,text:'',
    m:metric('Active','<span class="lease-big">'+esc(L.active||'?')+'</span>')+metric('Seq',esc(L.seq))+
      metric('Last beat',age(L.beat_age_s)+' <small>ago (failover '+esc(L.failover_s)+' s)</small>')+
      metric('Lease read',age(L.read_ago_s)+' <small>ago (every '+esc(L.poll_s)+' s on standby)</small>')};
}
const LEASE_ACT={laptop:HOST==='laptop'?'take':'release',phone:HOST==='phone'?'take':'release'};
const LEASE_MSG={laptop:'Make the LAPTOP active? The phone hands over its cursors first (can take a few minutes); phone services then go idle.',
  phone:'Make the PHONE active? Laptop services go idle and the phone runs the bots on battery until the laptop is made active again.'};
async function makeActive(h){
  if(!confirm(LEASE_MSG[h]))return;
  try{const j=await post({action:LEASE_ACT[h]});toast(j.msg||(j.ok?'ok':'failed'));}catch(e){toast(''+e);}
  refresh();
}
if(SINGLE){const lp=$('lease');lp.innerHTML='<div class="vhead"><h2>Single computer</h2><span class="sp"></span><span class="pill run"><span class="dot"></span>This computer</span></div>'+
  '<p class="desc">Nothing to switch: every bot runs on this computer'+(HOSTNAME?' (<code>'+esc(HOSTNAME)+'</code>)':'')+'. A second computer (the optional phone module) is not set up.</p>'+
  '<div style="display:none"><span id="lpill"></span><span id="leasedesc"></span><span id="lmetrics"></span><button id="takeBtn"></button><button id="releaseBtn"></button><span id="ljob"></span><input type="checkbox" id="autoTake"><button id="hLaptop"></button><button id="hPhone"></button><pre id="ltext"></pre></div>';}
$('takeBtn').textContent='Make '+HOST+' active'; $('releaseBtn').textContent='Make '+OTHER+' active';
$('takeBtn').className='btn primary'; $('releaseBtn').className='btn';
$('takeBtn').onclick=()=>makeActive(HOST); $('releaseBtn').onclick=()=>makeActive(OTHER);

$('leasedesc').textContent='One Chat message edited every 60 s by the active host; the standby host idles its services. The phone takes over after the failover time without a laptop beat.'+
  (HOST==='phone'?' Read from the phone\'s bot-host cache (no network call).':'');
$('autoTake').onchange=async e=>{const on=e.target.checked;
  try{const j=await post({action:'auto_take',on:on});toast(j.msg||(j.ok?'saved':'failed'));if(!j.ok)e.target.checked=!on;}
  catch(err){toast(''+err);e.target.checked=!on;}};
function renderLease(L){
  if(SINGLE){
    $('hostpill').className='pill run'; $('hostpill').innerHTML='<span class="dot"></span>This computer';
    $('hostpill').title='Single computer'+(HOSTNAME?' ('+HOSTNAME+')':'')+': every bot runs here';
    return;}
  const n=leaseNorm(L), a=n.active, j=n.job||{};
  if(L&&L.auto_take_weekdays!=null&&document.activeElement!==$('autoTake'))$('autoTake').checked=!!L.auto_take_weekdays;
  const cls=a===HOST?'run':'idle';
  $('lpill').className='pill '+cls; $('lpill').innerHTML='<span class="dot"></span>'+esc(a||'?')+' active'+(n.releasing?' (handing over)':'');
  $('hostpill').className='pill '+(a?'run':'bad');
  $('hostpill').innerHTML='<span class="dot"></span>'+esc((a||'?').toUpperCase())+(n.beat!=null?' &middot; beat '+age(n.beat):'');
  setBadge('b-lease',(a||'?').toUpperCase());
  $('lmetrics').innerHTML=n.m||'';
  let jt=''; if(j.what)jt=j.running?('running bot-host '+j.what+' ('+age(j.age_s)+')...'):('last: bot-host '+j.what+' rc='+j.rc);
  $('ljob').innerHTML=jt;
  const out=(n.text||((j&&!j.running&&j.out)?j.out:''));
  $('ltext').textContent=out; $('ltext').style.display=out?'':'none';
  const busy=!!(j&&j.running);
  $('takeBtn').disabled=busy||a===HOST; $('releaseBtn').disabled=busy||a===OTHER;
  $('hLaptop').disabled=busy||a==='laptop'; $('hPhone').disabled=busy||a==='phone';
}

/* bots & services */
function botsNorm(d){
  if(HOST==='laptop')return d.units.map(u=>({name:u.name,desc:u.desc,running:u.running,q:u.running?null:(u.quiet||null),
    bad:!u.quiet&&(u.active==='failed'||(!u.running&&u.result&&u.result!=='success')),
    state:u.running?'running':(u.active+(u.sub?' ('+u.sub+')':'')),
    role:u.lease_role,uptime:u.uptime,mem:u.mem_mb!=null?u.mem_mb+' MB':'',ctl:u.control==='full',log:true,enabled:u.enabled,result:u.result,
    extra:'pid '+(u.pid||'-')+' · cpu '+(u.cpu_s==null?'-':u.cpu_s)+' s · restarts '+u.restarts+' · '+u.enabled+(u.marker&&u.marker.age?' · marker '+u.marker.what+' '+u.marker.age+' ago':'')}));
  return d.services.filter(s=>!s.is_session).map(s=>({name:s.name,desc:s.desc,running:s.running,bad:false,q:s.running?null:(s.quiet||null),
    state:s.running?'running':'stopped',role:s.running?'serving':(s.off_at_boot?'standby':null),uptime:s.uptime,
    mem:s.running?s.mem_mb+' MB':'',ctl:!s.protected,log:s.has_log,toggle:s.has_off_flag,offb:s.off_at_boot,
    extra:s.running?'pid '+s.pid+' · cpu '+s.cpu+'%':''}));
}
/* 2026-12-10: a stopped bot with a quiet reason (Not needed / its connector Not set up / no service unit here) is
   grey, never red, and left out of every "not running" / Needs attention count. */
const Q_LAB={not_needed:'not needed',not_set_up:'not set up',not_installed:'not installed',optional:'Optional · off'};
function bQuiet(b){return !!(b&&b.q&&!b.running);}
function nnKey(n){n=(n||'')+'';return {'teams-requests':'teams-mediator','bot-teams-requests':'teams-mediator','telegram-bridge':'telegram'}[n]||BOT_ALIAS[n]||n;}
function roleChip(r){if(!r)return '';const c={serving:'run',idling:'idle',standby:'idle',down:'',unknown:'bad'}[r];
  return '<span class="chip '+(c||'')+'">'+esc(r==='idling'||r==='standby'?(SINGLE?'idle':'standby'):r)+'</span>';}
function botRow(b,endWord){
  const acts=(b.ctl?'<button class="btn sm" data-a="start" '+(b.running?'disabled':'')+' title="Start">'+BI.play+'Start</button>'+
    '<button class="btn sm danger" data-a="stop" '+(b.running?'':'disabled')+' title="Stop">'+BI.stop+(endWord||'Stop')+'</button>'+
    '<button class="btn sm" data-a="restart" title="Restart">'+BI.restart+'Restart</button>':'<span class="chip">view only</span>')+
    (b.log?'<button class="btn sm ghost" data-a="log" title="Last 100 log lines">'+BI.log+'Logs</button>':'')+
    (b.toggle?'<button type="button" class="tsw sm'+(b.offb?' on':'')+'" role="switch" aria-checked="'+(b.offb?'true':'false')+'" data-a="toggle" title="Keep this service off at boot"><span class="tk" aria-hidden="true"></span><span class="tl">keep off</span><span class="ts">'+(b.offb?'on':'off')+'</span></button>':'');
  return '<tr data-name="'+esc(b.name)+'"><td class="c-dot"><span class="sdot '+(b.bad?'bad':b.running?'run':'')+'" title="'+esc(bQuiet(b)?Q_LAB[b.q]:b.state)+'"></span></td>'+
    '<td class="c-name"><div class="nm">'+botNameHtml(b.name,b.desc)+'</div>'+((botDesc(b.name)||b.desc)?'<div class="ds full">'+esc(botDesc(b.name)||b.desc)+'</div>':'')+
      (botInfo(b.name)&&botInfo(b.name).conn?'<div class="bconn"><span>connects</span> '+esc(botInfo(b.name).conn)+'</div>':'')+hostLine(b)+
      (b.name==='chat-orders'||b.name==='bot-chat-orders'?'<div class="bptr">Its workers appear under Chats. <button type="button" class="btn sm ghost" data-go="chats">Open Chats &rsaquo;</button></div>':'')+
      (b.extra?'<div class="small">'+esc(b.extra)+'</div>':'')+'</td>'+
    '<td class="c-role">'+(bQuiet(b)?'<span class="chip nn">'+esc(Q_LAB[b.q])+'</span>':roleChip(b.role)+(b.running?'':' <span class="small">'+esc(b.state)+'</span>'))+'</td>'+
    '<td class="num">'+(b.uptime?esc(b.uptime):'')+'</td><td class="num c-mem">'+esc(b.mem||'')+'</td>'+
    '<td class="c-acts"><div class="acts">'+acts+'</div></td></tr>';
}
/* per-host status: lease-gated bots serve on the active computer and stand by on the other; the rest run on both */
function hostLine(b){
  const act=(typeof hxS==='function'&&(hxS()||{}).active)||'', other=HOST==='laptop'?'phone':'laptop';
  const me=b.bad?'failed':bQuiet(b)?Q_LAB[b.q]:!b.running?'off':b.role==='serving'?'serving':b.role==='idling'||b.role==='standby'?(SINGLE?'idle':'standby'):b.inside?'in '+b.inside:'running';
  const gated=b.role==='serving'||b.role==='idling'||b.role==='standby';
  const ot=gated?(act===other?'serving':'standby'):b.inside?'in '+b.inside:b.onboth?'running (own copy)':'';
  const ch=(h,v)=>'<span class="hchip '+(/serving|running|in /.test(v)?'run':v==='failed'?'bad':'')+'">'+h+': '+esc(v)+'</span>';
  return '<div class="bhosts">'+ch(HOST,me)+(ot?ch(other,ot+(gated?' (per lease)':'')):'')+'</div>';
}
function botTable(rows,endWord){
  return '<table class="bots"><thead><tr><th></th><th>Name</th><th>Role</th><th>Uptime</th><th class="c-mem">Memory</th><th></th></tr></thead><tbody>'+
    rows.map(b=>botRow(b,endWord)).join('')+'</tbody></table>';
}
async function act(action,name){
  try{const j=await post({action,name});toast((name?name+': ':'')+(j.msg||(j.ok?'ok':'failed')));}catch(e){toast(''+e);}
  refresh();
}
function wireBots(root){
  root.querySelectorAll('[data-name]').forEach(tr=>{const name=tr.dataset.name;
    tr.querySelectorAll('[data-nn]').forEach(b=>b.onclick=()=>neededSet(b.dataset.nn,b.dataset.on==='1'));
    tr.querySelectorAll('[data-a]').forEach(b=>b.onclick=()=>{const a=b.dataset.a;
      if(a==='log'){go('logs');return loadLog(name);}
      if(a==='toggle')return act('toggle_off',name);
      if(confirm(a.charAt(0).toUpperCase()+a.slice(1)+' '+(botInfo(name)?botLabel(name)+' ('+name+')':name)+'?'))act(a,name);});
    const ds=tr.querySelector('.ds'); if(ds)ds.onclick=()=>ds.classList.toggle('full');
    // cards: description clamp + Details disclosure keep their state across the 30 s re-render
    const cd=tr.querySelector('.bc-ds'); if(cd)cd.onclick=()=>{const f=cd.classList.toggle('full');BC.full[f?'add':'delete'](name);};
    const dt=tr.querySelector('details.bc-more'); if(dt)dt.addEventListener('toggle',()=>BC.open[dt.open?'add':'delete'](name));});
}
/* ===== Settings > Bots as cards.
   Summary strip, a "Needs attention" block with only the units that are not running, filter chips (localStorage
   botFilter), then one card grid per group. Same data (/api/status), same actions and confirms (wireBots). ===== */
const BC={open:new Set(),full:new Set(),last:null,f:(()=>{try{return localStorage.getItem('botFilter')||'all';}catch(e){return 'all';}})()};
function bcStatus(b){
  if(bQuiet(b))return ['nn',Q_LAB[b.q]];
  if(b.bad)return ['bad','failed'];
  if(!b.running)return ['off',b.offb?'kept off':'stopped'];
  if(b.role==='serving')return ['run','serving'];
  if(b.role==='idling'||b.role==='standby')return ['idle',SINGLE?'idle':'standby'];
  if(b.inside)return ['run','inside '+b.inside];
  return ['run','running'];
}
function bcWhy(b){
  if(b.bad)return (b.result&&b.result!=='success'?'exited with '+b.result+': ':'')+'check the log, then Start';
  if(b.offb)return 'kept off at boot (your switch)';
  if(b.enabled==='disabled')return 'disabled: stopped by you, stays off after a reboot';
  return 'stopped'+(b.state&&!/^(stopped|inactive \(dead\))$/.test(b.state)?' ('+b.state+')':'');
}
const BCI={chev:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M9 6l6 6-6 6"/></svg>'};
function bcActs(b,endWord){
  const L=botInfo(b.name)?botLabel(b.name):b.name, ib=(a,cls,ic,t)=>'<button type="button" class="btn sm ic'+cls+'" data-a="'+a+'" title="'+t+'" aria-label="'+esc(t+' '+L)+'">'+ic+'</button>';
  let h='';
  const nk=nnKey(b.name), canNN=NN_BOTS.includes(nk);
  if(b.q==='not_needed')return '<button type="button" class="btn sm go" data-nn="'+esc(nk)+'" data-on="1" title="Mark it needed again and start it">Enable</button>'+(b.log?ib('log',' ghost',BI.log,'Logs'):'');
  if(b.q==='optional')return '<button type="button" class="btn sm primary" data-opt="'+esc(optKey(b.name))+'" title="Claude explains it, asks what it needs, then installs and starts it">Set up with Claude</button>';
  if(b.ctl&&!bQuiet(b))h+=ib('restart','',BI.restart,'Restart')+(b.running?ib('stop',' danger',BI.stop,endWord||'Stop'):ib('start',' go',BI.play,'Start'));
  if(canNN&&!b.running)h+='<button type="button" class="btn sm ghost" data-nn="'+esc(nk)+'" data-on="0" title="Stops it for good and never shows it as a problem; Enable undoes it">Not needed</button>';
  if(b.log)h+=ib('log',' ghost',BI.log,'Logs');
  return h;
}
/* optional bots (core/needed.py OPTIONAL): off on a first setup, "Set up with Claude" opens a chat that installs one */
function optKey(n){const k=BOT_ALIAS[n]||n;return k==='bot-alert'?'alert-watcher':k;}
async function optSetup(btn,k){const o=OPT_BOTS[k];if(!o)return;btn.disabled=true;btn.textContent='Starting\u2026';
  try{const j=await post({action:'worker_request',label:'Set up: '+(botLabel(k)||k),cwd:'app',text:'My request: "Set up '+(botLabel(k)||k)+'"\n\n'+o.prompt});
    if(j.ok&&j.name){toast('Started');chatOpen(j.name,j.host||'',{starting:true});}else toast(j.msg||'Could not start');}
  catch(e){toast(''+e);} btn.disabled=false;btn.textContent='Set up with Claude';}
document.addEventListener('click',ev=>{const b=ev.target.closest&&ev.target.closest('[data-opt]');if(b){ev.preventDefault();ev.stopPropagation();optSetup(b,b.dataset.opt);}},true);
const NN_BOTS=[  // chat-orders is the task runner: never Not needed (core/needed.py CORE_BOTS)
  'gchat-bridge','alert-watcher','teams-mediator','teams-keeper','telegram','scheduler','claude-cred-push'];
function bcCard(b){
  const [cls,lab]=bcStatus(b), I=botInfo(b.name), name=I?I.label:b.name, ds=botDesc(b.name)||b.desc||'', conn=I&&I.conn;
  const ob=b.q==='optional'&&OPT_BOTS[optKey(b.name)];
  const chips='<span class="chip bst '+cls+'">'+esc(lab)+'</span>'+(ob&&ob.unbuilt?'<span class="chip" title="AgentLord ships no script for it yet: Set up with Claude writes it, then installs and starts it">Claude writes it for you</span>':'')+(b.running&&b.uptime?'<span class="chip" title="uptime">up '+esc(b.uptime)+'</span>':'')+
    (b.running&&b.mem?'<span class="chip" title="memory">'+esc(b.mem)+'</span>':'')+(!b.ctl&&!b.inside?'<span class="chip" title="Start/Stop not offered for this unit">view only</span>':'');
  const det=(b.desc&&b.desc!==ds?'<div class="bc-kv"><span>unit</span>'+esc(b.desc)+'</div>':'')+
    (conn?'<div class="bc-kv"><span>connects</span>'+esc(conn)+'</div>':'')+
    '<div class="bc-kv"><span>hosts</span>'+hostLine(b)+'</div>'+
    (b.extra?'<div class="bc-kv"><span>process</span><code>'+esc(b.extra)+'</code></div>':'')+
    (b.name==='chat-orders'||b.name==='bot-chat-orders'?'<div class="bptr">Its workers appear under Chats. <button type="button" class="btn sm ghost" data-go="chats">Open Chats &rsaquo;</button></div>':'')+
    (b.toggle?'<div class="bc-kv"><span>boot</span><button type="button" class="tsw sm'+(b.offb?' on':'')+'" role="switch" aria-checked="'+(b.offb?'true':'false')+'" data-a="toggle" title="Keep this service off at boot"><span class="tk" aria-hidden="true"></span><span class="tl">keep off</span><span class="ts">'+(b.offb?'on':'off')+'</span></button></div>':'');
  return '<article class="bcard st-'+cls+'" data-name="'+esc(b.name)+'">'+
    '<div class="bc-top"><span class="sdot '+(cls==='bad'?'bad':b.running?'run':'')+'" title="'+esc(bQuiet(b)?Q_LAB[b.q]:b.state)+'"></span>'+
      '<div class="bc-nm"><span class="bc-l">'+esc(name)+'</span><span class="bn-id">'+esc(b.name)+'</span></div></div>'+
    (ds?'<div class="bc-ds'+(BC.full.has(b.name)?' full':'')+'" title="tap to show all">'+esc(ds)+'</div>':'')+
    '<div class="bc-foot"><div class="bc-chips">'+chips+'</div><div class="bc-acts">'+bcActs(b)+'</div></div>'+
    '<details class="bc-more"'+(BC.open.has(b.name)?' open':'')+'><summary>'+BCI.chev+'Details</summary><div class="bc-det">'+det+'</div></details>'+
  '</article>';
}
function bcGroups(rows){
  const known=BOT_GROUPS.map(g=>g[0]), by={};
  rows.forEach(r=>{const g=botGroup(r.name);(by[g]=by[g]||[]).push(r);});
  const extra=Object.keys(by).filter(k=>!known.includes(k)).map(k=>[k,k.charAt(0).toUpperCase()+k.slice(1),'']);
  return BOT_GROUPS.concat(extra).filter(g=>by[g[0]]).map(g=>[g[0],g[1],g[2],by[g[0]]]);
}
function renderBotsView(){
  const L=BC.last; if(!L)return; const bots=L.bots;
  const isOff=b=>(!b.running||b.bad)&&!bQuiet(b), up=bots.filter(b=>b.running&&!b.bad).length, down=bots.filter(isOff).length,
    quiet=bots.filter(bQuiet).length;
  const it=(k,v,cls,t)=>'<div class="bs-i'+(cls?' '+cls:'')+'"'+(t?' title="'+esc(t)+'"':'')+'><span class="bs-k">'+k+'</span><span class="bs-v">'+v+'</span></div>';
  let h='<div class="bstrip">'+it('Running',up+'<small> / '+(bots.length-quiet)+'</small>','ok')+it('Not running',''+down,down?'bad':'quiet')+
    (quiet?it('Not in use',''+quiet,'quiet','grey: you do not use these, never counted as a problem'):'')+
    (SINGLE?'':(L.host?it('Active host',esc(L.host.toUpperCase())):'')+
    it('Serving / standby',L.srv+'<small> / '+L.sb+'</small>','','lease-gated bots: serving on this computer / standing by'))+(L.extra||[]).map(x=>it(x[0],x[1],x[2]||'',x[3])).join('')+'</div>';
  const att=bots.filter(b=>isOff(b)&&!b.inside);
  if(att.length)h+='<div class="battn" role="region" aria-label="Needs attention"><div class="battn-h"><span class="sdot bad"></span>Needs attention <span class="chip bad">'+att.length+'</span><span class="small">not running right now</span></div>'+
    att.map(b=>'<div class="battn-r" data-name="'+esc(b.name)+'"><div class="bc-nm"><span class="bc-l">'+esc(botLabel(b.name))+'</span><span class="bn-id">'+esc(b.name)+'</span></div>'+
      '<div class="battn-w"><span class="chip bst '+bcStatus(b)[0]+'">'+esc(bcStatus(b)[1])+'</span> '+esc(bcWhy(b))+'</div>'+
      '<div class="battn-a">'+(b.ctl?'<button type="button" class="btn sm primary" data-a="start">'+BI.play+'Start</button>':'<span class="chip">view only</span>')+
      (b.log?'<button type="button" class="btn sm ghost" data-a="log">'+BI.log+'Logs</button>':'')+'</div></div>').join('')+'</div>';
  const G=bcGroups(bots), F=[['all','All',bots.length],['run','Running',up],['off','Stopped',down]].concat(quiet?[['nn','Not in use',quiet]]:[]).concat(G.map(g=>['g:'+g[0],g[1],g[3].length]));
  if(!F.some(x=>x[0]===BC.f))BC.f='all';
  h+='<div class="bfilt" role="toolbar" aria-label="Filter bots">'+F.map(x=>'<button type="button" class="bf'+(x[0]===BC.f?' on':'')+'" data-bf="'+x[0]+'" aria-pressed="'+(x[0]===BC.f)+'">'+esc(x[1])+' <span>'+x[2]+'</span></button>').join('')+'</div>';
  const pass=b=>BC.f==='all'||(BC.f==='run'&&b.running&&!b.bad)||(BC.f==='off'&&isOff(b))||(BC.f==='nn'&&bQuiet(b))||BC.f==='g:'+botGroup(b.name);
  let any=0;
  h+=G.map(([k,lab,ds,r])=>{const rr=r.filter(pass); if(!rr.length)return ''; any+=rr.length;
    const on=r.filter(b=>b.running&&!b.bad).length, rq=r.filter(bQuiet).length, off=r.length-on-rq;
    return '<section class="bgrp bsec g-'+(BOT_GROUPS.some(g=>g[0]===k)?k:'core')+'"><div class="bgrp-h"><span class="bgrp-n">'+esc(lab)+'</span>'+
      '<span class="bgrp-c'+(off?' bad':' run')+'" title="units running / total (not needed ones left out)">'+on+'/'+(r.length-rq)+' on</span>'+(rq?'<span class="bgrp-c nn">'+rq+' not in use</span>':'')+'<span class="sp"></span>'+
      (ds?'<span class="bgrp-d">'+esc(ds)+'</span>':'')+'</div><div class="bgrid">'+rr.map(bcCard).join('')+'</div></section>';}).join('');
  if(!any)h+='<div class="cdesc">Nothing matches this filter.</div>';
  $('bots').innerHTML=h; wireBots($('bots'));
  $('bots').querySelectorAll('[data-bf]').forEach(b=>b.onclick=()=>{BC.f=b.dataset.bf;try{localStorage.setItem('botFilter',BC.f);}catch(e){}renderBotsView();});
}
let logNames=[], logSel='';
function renderLogChips(){
  const chip=n=>'<button data-n="'+esc(n)+'" class="lc'+(n===logSel?' on':'')+'" title="'+esc(botDesc(n)||n)+'">'+
    (botInfo(n)?'<span class="bn-l">'+esc(botLabel(n))+'</span><span class="bn-id">'+esc(n)+'</span>':esc(n))+'</button>';
  const by={work:[],client:[],core:[]}; logNames.forEach(n=>by[botGroup(n)].push(n));
  $('logchips').innerHTML=BOT_GROUPS.filter(g=>by[g[0]].length).map(([k,lab])=>'<div class="lgrp g-'+k+'"><span class="lgrp-n">'+lab+'</span>'+by[k].map(chip).join('')+'</div>').join('');
  $('logchips').querySelectorAll('button').forEach(b=>b.onclick=()=>loadLog(b.dataset.n));
}
/* 2026-12-07 ui2: default log = the last one picked, else Task Runner (chat-orders), else the first */
function logDefault(){let m='';try{m=localStorage.getItem('logSel')||'';}catch(e){}
  if(m&&logNames.includes(m))return m;
  return logNames.find(n=>(BOT_ALIAS[n]||n)==='chat-orders')||logNames[0];}
async function loadLog(name){
  logSel=name; try{localStorage.setItem('logSel',name);}catch(e){} renderLogChips(); $('logwhat').textContent=(botInfo(name)?botLabel(name)+' ('+name+')':name)+': last 100 lines'; $('logPre').textContent='Loading...';
  try{const r=await fetch(api('/api/logs?name='+encodeURIComponent(name)));$('logPre').textContent=await r.text();const p=$('logPre');p.scrollTop=p.scrollHeight;
    if(p.scrollHeight<=p.clientHeight+2&&sec==='settings'&&sub==='logs')requestAnimationFrame(()=>p.scrollIntoView({block:'end'}));}
  catch(e){$('logPre').textContent=''+e;}
}
$('logReload').onclick=()=>logSel&&loadLog(logSel);

@@GROUPSJS@@
@@HOMEJS@@
/* reply settings (2026-12-07 ui2): labelled toggle switches (DM / Spaces), All on / All off. Same reply_set calls as before. */
function sw(on,attrs,locked,label){return '<button class="sw'+(on?' on':'')+'" role="switch" aria-checked="'+(on?'true':'false')+'" aria-label="'+esc(label)+'" '+
  (locked?'disabled title="DM reply is on, so group @mentions stay on" ':'')+attrs+'></button>';}
/* labelled switch: [o-- DM on] green / [--o DM off] grey */
function tsw(on,lab,attrs,locked,aria){return '<button type="button" class="tsw'+(on?' on':'')+'" role="switch" aria-checked="'+(on?'true':'false')+'" aria-label="'+esc(aria||lab)+'" '+
  (locked?'disabled title="DM reply is on, so @mentions in spaces stay on" ':'title="'+esc((aria||lab)+': '+(on?'on, tap to turn off':'off, tap to turn on'))+'" ')+attrs+
  '><span class="tk" aria-hidden="true"></span><span class="tl">'+esc(lab)+'</span><span class="ts">'+(on?'on':'off')+'</span></button>';}
let lastReplies=null, repBusy=false;
function repSwitches(d){  // every switch of the page as {kind, who, on, locked}
  const L=[]; if(!d)return L;
  (d.people||[]).forEach(p=>{L.push({kind:'dm',who:p.name,on:!!p.dm});L.push({kind:'group',who:p.name,on:!!p.group,locked:!!p.locked});});
  L.push({kind:'others',who:'others',on:!!d.others_group});
  (d.groups||[]).forEach(g=>L.push({kind:'space',who:g.id,on:!!g.on}));
  return L;
}
async function brandSave(reset){const m=document.getElementById('brMsg');
  const body=reset?{action:'brand_set',reset:true}:{action:'brand_set',title:document.getElementById('brT').value,sub:document.getElementById('brS').value,short:document.getElementById('brA').value};
  if(reset&&!confirm('Reset the title to the default?'))return;
  const j=await post(body);m.textContent=j.msg||'';if(j.ok)setTimeout(()=>location.reload(),600);}
(function(){const s=document.getElementById('brSave'),r=document.getElementById('brReset');if(s)s.onclick=()=>brandSave(false);if(r)r.onclick=()=>brandSave(true);})();
async function repSet(kind,who,on){const j=await post({action:'reply_set',kind,who,on});return j;}
async function repAll(on){
  if(repBusy)return;
  if(!on&&!confirm('Turn OFF every Chat reply (all DMs, all @mentions, all spaces)? The bot then answers nobody until you turn them back on.'))return;
  repBusy=true; document.querySelectorAll('[data-rbulk]').forEach(b=>{b.disabled=true;b.setAttribute('aria-busy','true');});
  let n=0,bad=0;
  // off: DMs first (a group switch stays locked while the DM is on); on: spaces/groups first, then DMs
  const L=repSwitches(lastReplies).filter(x=>x.on!==on).sort((a,b)=>on?(a.kind==='dm')-(b.kind==='dm'):(b.kind==='dm')-(a.kind==='dm'));
  for(const x of L){try{const j=await repSet(x.kind,x.who,on);if(j.ok)n++;else bad++;}catch(e){bad++;}}
  repBusy=false; toast((on?'All on: ':'All off: ')+n+' changed'+(bad?', '+bad+' refused':''));
  refresh(); if(grpData)loadGroups(true);
}
function renderReplies(d){
  if(!d||!d.people)return;
  if(repBusy)return;
  lastReplies=d;
  const L=repSwitches(d), nOn=L.filter(x=>x.on).length;
  let h='<div class="rbulk"><span class="small"><b>'+nOn+'</b> of '+L.length+' switches on</span><span class="sp"></span>'+
    '<button type="button" class="btn sm" data-rbulk="on"'+(nOn===L.length?' disabled':'')+'>All on</button>'+
    '<button type="button" class="btn sm danger" data-rbulk="off"'+(nOn===0?' disabled':'')+'>All off</button></div>';
  h+='<div class="sub-h">People</div><div class="slist">';
  h+=d.people.map(p=>'<div class="srow"><div class="who">'+esc(p.name)+'<small>'+(p.has_dm?'DM with you + @mentions in spaces':'@mentions in spaces (DM not watched)')+'</small></div>'+
    '<div class="tsws">'+tsw(p.dm,'DM','data-kind="dm" data-who="'+esc(p.name)+'"',false,p.name+' DM')+
    tsw(p.group,'Spaces','data-kind="group" data-who="'+esc(p.name)+'"',p.locked,p.name+' @mentions in spaces')+'</div></div>').join('');
  h+='<div class="srow"><div class="who">Other teammates<small>@mentions in spaces from anyone not listed</small></div><div class="tsws">'+
    tsw(d.others_group,'Spaces','data-kind="others" data-who="others"',false,'Other teammates')+'</div></div></div>';
  h+='<div class="sub-h">Spaces (only when you are @mentioned)</div><div class="slist">';
  h+=d.groups.map(g=>'<div class="srow"><div class="who">'+esc(g.name)+'</div><div class="tsws">'+tsw(g.on,'Replies','data-kind="space" data-who="'+esc(g.id)+'"',false,g.name)+'</div></div>').join('');
  h+='</div>';
  $('rlist').innerHTML=h;
  repWire($('rlist'));
}
function repWire(root){
  root.querySelectorAll('[data-rbulk]').forEach(b=>b.onclick=()=>repAll(b.dataset.rbulk==='on'));
  root.querySelectorAll('.tsw[data-kind]').forEach(el=>el.onclick=async()=>{
    if(el.disabled)return;
    const on=!el.classList.contains('on');
    el.disabled=true; el.setAttribute('aria-busy','true');
    try{const j=await repSet(el.dataset.kind,el.dataset.who,on);toast(j.msg||(j.ok?'saved':'failed'));
      if(j.ok){el.classList.toggle('on',on);el.setAttribute('aria-checked',String(on));el.querySelector('.ts').textContent=on?'on':'off';}}
    catch(e){toast(''+e);}
    el.disabled=false; el.removeAttribute('aria-busy');
    refresh(); if(grpData&&root.closest('#grpView'))loadGroups(true);});
}

/* phone-only: night pause */
function renderQuiet(q){
  if(!q)return; $('quietP').style.display='';
  $('qsw').classList.toggle('on',!!q.enabled); $('qsw').setAttribute('aria-checked',q.enabled?'true':'false');
  if(document.activeElement!==$('qstart'))$('qstart').value=q.start;
  if(document.activeElement!==$('qend'))$('qend').value=q.end;
  $('qpill').className='pill '+(q.active?'run':'');
  $('qpill').innerHTML='<span class="dot"></span>'+(!q.enabled?'disabled':q.active?'pausing now':'scheduled');
}
async function quietSet(body){
  try{const j=await post(Object.assign({action:'quiet_set'},body));toast(j.ok?'Night pause saved':(j.msg||'failed'));}catch(e){toast(''+e);}
  refresh();
}
$('qsw').onclick=()=>quietSet({enabled:!$('qsw').classList.contains('on')});
$('qstart').onchange=e=>quietSet({start:e.target.value});
$('qend').onchange=e=>quietSet({end:e.target.value});

let first=true;
function render(d){
  renderLease(d.lease); renderReplies(d.replies); renderSync(d.sync);
  const bots=botsNorm(d), up=bots.filter(b=>b.running).length, bad=bots.filter(b=>b.bad).length;
  // 2026-12-07 ui2: parts that run INSIDE another unit get their own (view-only) row, so nothing is left out
  const par=n=>bots.find(b=>(BOT_ALIAS[b.name]||b.name)===n);
  const dsh=par('dashboard'), bh=par('bot-host');
  bots.forEach(b=>{if(/^(dashboard|bot-host|bot-tmux|tmux-keeper|claude-cred-sync|cred-sync)/.test(BOT_ALIAS[b.name]||b.name))b.onboth=true;});
  const OPT_OFF=new Set(((d.needed||{}).optional_off)||[]);
  if(dsh)bots.push({name:'push',running:dsh.running,bad:dsh.bad,q:dsh.q,state:dsh.state,role:null,inside:'Dashboard',ctl:false,log:false,onboth:true});
  if(bh)bots.push({name:'order-sync',running:bh.running,bad:bh.bad,q:bh.q,state:bh.state,role:null,inside:'Host Lease',ctl:false,log:false,onboth:true});
  bots.forEach(b=>{if(OPT_OFF.has(optKey(b.name))&&(!b.running||b.inside)){b.q='optional';b.running=false;b.bad=false;}});
  logNames=bots.filter(b=>b.log).map(b=>b.name); if(view==='logs'&&!logSel&&logNames.length)loadLog(logDefault()); else renderLogChips();
  $('botsum').textContent='';
  setBadge('b-bots',bad?bad:''); $('b-bots').className='badge'+(bad?' red':'');
  // the KPI tiles are merged into the summary strip of the card view (renderBotsView)
  $('tiles').innerHTML=''; $('tiles').hidden=true;
  const srvN=bots.filter(b=>b.role==='serving').length, sbN=bots.filter(b=>b.role==='idling'||b.role==='standby').length;
  if(HOST==='laptop'){
    const L=d.lease, s=L.chat?L.chat.active:L.cache_active;
    BC.last={bots,host:s||'?',srv:srvN,sb:sbN,extra:[['ORDER-* live',''+d.tmux.orders.length,'','Claude worker sessions running now'],['Load',esc(d.load),'quiet']]};
    $('sessT').textContent='Claude worker sessions (tmux ORDER-*)';
    $('opill').className='pill '+(d.tmux.orders.length?'run':''); $('opill').innerHTML='<span class="dot"></span>'+d.tmux.orders.length+' live';
    let h=d.tmux.orders.length?'<table class="bots"><thead><tr><th></th><th>Session</th><th>Age</th><th>Last activity</th><th class="c-mem"></th><th></th></tr></thead><tbody>'+
      d.tmux.orders.map(o=>'<tr><td class="c-dot"><span class="sdot '+(o.idle_s<600?'run':'')+'"></span></td><td class="c-name"><div class="nm">'+esc(o.name)+'</div></td><td class="c-role small">age '+esc(o.age)+'</td><td class="num">'+esc(o.idle)+' ago</td><td class="c-mem"></td><td class="c-acts"><div class="acts">'+(o.idle_s<600?'<span class="chip run">busy</span>':'')+(o.attached?'<span class="chip">attached</span>':'')+'</div></td></tr>').join('')+'</tbody></table>'
      :'<div class="cdesc">No ORDER-* sessions running.</div>';
    $('sess').innerHTML=h+'<div class="small" style="margin-top:8px">Read only: this dashboard never ends a Claude session. Other tmux sessions: '+esc(d.tmux.others.join(', ')||'none')+'</div>';
    const q=d.quiet_phone||{}; $('foot').textContent='load '+d.load+(SINGLE?'':' · phone night pause '+(q.enabled?q.start+'-'+q.end+' '+TZ_LABEL:'off'))+' · X-Dash protected, 127.0.0.1 only';
  }else{
    const s=d.system, m=s.mem, k=s.disk;
    BC.last={bots,host:(typeof hxS==='function'&&(hxS()||{}).active)||'',srv:srvN,sb:sbN,extra:[['Memory',m.used_mb+'<small> / '+m.total_mb+' MB</small>',m.pct>=90?'bad':''],
      ['Disk free',k.free_gb+'<small> GB</small>',k.pct>=90?'bad':''],['Tmux',s.tmux.length+'<small> session'+(s.tmux.length==1?'':'s')+'</small>'],['Load',esc(s.load),'quiet']]};
    $('botbulk').innerHTML='<button class="btn sm" id="startAll">'+BI.play+'Start all</button><button class="btn sm danger" id="stopAll">'+BI.stop+'Stop all</button>';
    $('startAll').onclick=()=>confirm('Start all services?')&&act('start_all');
    $('stopAll').onclick=()=>confirm('Stop all services? They stay off until you start them here (Claude sessions are not touched).')&&act('stop_all');
    const ss=d.services.filter(x=>x.is_session).map(x=>({name:x.name,desc:'',running:x.running,bad:false,state:x.running?'running':'ended',
      role:null,uptime:'',mem:'',ctl:!x.protected,log:false}));
    $('sessT').textContent='Claude sessions (tmux)';
    $('opill').className='pill '+(ss.filter(x=>x.running).length?'run':''); $('opill').innerHTML='<span class="dot"></span>'+ss.filter(x=>x.running).length+' live';
    $('sess').innerHTML=ss.length?botTable(ss,'End'):'<div class="cdesc">No Claude sessions.</div>'; wireBots($('sess'));
    renderQuiet(d.quiet); $('foot').textContent='token-gated · phone services watchdog';
  }
  renderBotsView();
  $('stamp').textContent='updated '+new Date().toLocaleTimeString([],{hour:'2-digit',minute:'2-digit',second:'2-digit'});
  first=false;
  if(typeof homeStatus==='function')homeStatus(d);
}
async function refresh(){
  try{const r=await fetch(api('/api/status'));
    if(r.status===403){$('bots').innerHTML='<div class="cdesc"><b>Access denied.</b> Open this dashboard with ?t=&lt;token&gt;.</div>';$('clist').innerHTML=$('bots').innerHTML;return;}
    render(await r.json());}
  catch(e){if(first)$('bots').innerHTML='<div class="cdesc">Offline: '+esc(''+e)+'</div>';else toast(''+e);}
}
$('refreshBtn').onclick=()=>{refresh();loadActivity();};
@@SETJS@@
(function(){const h=(location.hash||'#home').slice(1).split('/')[0];go(PANE?'chats':['home','chats','needs','new','pinned','settings','bots','conn','groups','lease','sched','know','notif','replies','workdirs','safety','stats','logs','keys','about','multi'].includes(h)?h:'home',true);})();
if(!PANE){  // a multiview pane gets its activity from the parent page and needs no status (multiview.py)
refresh(); loadActivity(); setTimeout(()=>loadGroups(),1500);
// 30 s, only while the page is visible; catch up at once when it becomes visible again
setInterval(()=>{if(document.visibilityState==='visible'){refresh();loadActivity();}},30000);
document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible'){refresh();loadActivity();}});
}
if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js',{scope:'/'}).catch(()=>{});  // PWA on both hosts (2026-12-07)
/* 2026-12-07 order sync counters (Settings > Active computer) */
function fmtB(n){n=n||0;return n<1024?n+' B':n<1048576?(n/1024).toFixed(1)+' KB':(n/1048576).toFixed(2)+' MB';}
function renderSync(S){
  if(!S||!$('smetrics'))return;
  const d=S.today||{}, mob=(d.mobile_up||0)+(d.mobile_down||0), L=S.last||{}, ok=S.last_ok||{};
  $('spill').className='pill '+(L.ok===false?'bad':S.capped?'idle':'run');
  $('spill').innerHTML='<span class="dot"></span>'+(L.ok===false?'last sync failed':S.capped?'mobile cap reached':'ok');
  const ag=t=>t?age(Date.now()/1000-t)+' <small>ago</small>':'&mdash;';
  $('smetrics').innerHTML=metric('Today, sent',fmtB(d.up))+metric('Today, received',fmtB(d.down))+
    metric('Mobile data today',fmtB(mob)+' <small>of '+esc(S.cap_mb)+' MB</small>')+
    metric('Last sync',ag(L.t)+(L.net?' <small>'+esc(L.net)+(L.mode?' / '+esc(L.mode):'')+'</small>':''))+
    metric('Last good sync',ag(ok.t)+(ok.t?' <small>sent '+fmtB(ok.up)+', got '+fmtB(ok.down)+'</small>':''))+
    metric('From the other computer',esc(S.received_files||0)+' files <small>('+esc(S.received_transcripts||0)+' transcripts)</small>')+
    (L.err?metric('Error','<small>'+esc(L.err)+'</small>'):'');
}
/* 2026-12-07 Web Push: Settings > Notifications, one-time prompt in the installed app, SW messages */
function b64uBytes(s){s=s.replace(/-/g,'+').replace(/_/g,'/');s+='='.repeat((4-s.length%4)%4);const r=atob(s);return Uint8Array.from(r,c=>c.charCodeAt(0));}
const pushOk=()=>('serviceWorker' in navigator)&&('PushManager' in window)&&('Notification' in window);
/* 2026-12-07 Scheduled tasks (core/schedules.py; GET /api/schedules, actions schedule_set / schedule_run) */
function schedWhen(e){if(!e)return '&mdash;';const d=new Date(e*1000);return d.toLocaleString('en-GB',{timeZone:OWNER_TZ,weekday:'short',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'})+' '+TZ_LABEL;}
function schedEsc(t){return String(t==null?'':t).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));}
async function schedLoad(){
  let d;try{const r=await fetch(api('/api/schedules'),{headers:{'X-Dash':'1'}});d=await r.json();}catch(e){$('schedList').innerHTML='<div class="small">could not load the scheduled tasks</div>';return;}
  $('schedTz').textContent='times in '+(d.tz||TZ_LABEL);
  const L=d.schedules||[];
  if(!L.length){$('schedList').innerHTML='<div class="small">No scheduled tasks. Add one in config/schedules.json.</div>';return;}
  /* active first (next run soonest, then most recent run), paused next, completed one-shots last under a collapsed
     "Completed (N)" (open state kept across reloads) */
  const lf=s=>s.last_fire||0,nx=s=>s.next||Infinity;
  const top=L.filter(s=>!s.done&&s.enabled).sort((a,b)=>(nx(a)-nx(b))||(lf(b)-lf(a)))
    .concat(L.filter(s=>!s.done&&!s.enabled).sort((a,b)=>lf(b)-lf(a)));
  const comp=L.filter(s=>s.done).sort((a,b)=>lf(b)-lf(a));
  $('schedList').innerHTML=top.map(schedCard).join('')+(comp.length?'<details class="sched-done" id="schedDone"'+(window.SCHED_DONE_OPEN?' open':'')+
    ' style="margin-top:14px"><summary style="cursor:pointer"><b>Completed ('+comp.length+')</b> <span class="small">one-time tasks that already ran</span></summary>'+
    comp.map(schedCard).join('')+'</details>':'');
  const dd=$('schedDone');if(dd)dd.addEventListener('toggle',()=>{window.SCHED_DONE_OPEN=dd.open;});
}
function schedCard(s){
    const days=s.once?'once on '+schedEsc(s.date):s.days.length===7?'every day':s.days.join(', ');
    if(s.once&&!s.desc)s.desc='One-time schedule'+(s.teams?' for Teams ask '+s.teams+' (sent into its Teams session, revived if it ended)':'')+(s.source?', set from '+s.source:'')+'. Survives restarts and handovers.';
    const hist=(s.history||[]).slice().reverse().map(h=>'<li>'+schedWhen(h[0])+' &rarr; <a href="#" data-sched-open="'+schedEsc(h[1])+'">'+schedEsc(h[1])+'</a> <span class="small">('+schedEsc(h[2])+')</span></li>').join('');
    return '<div class="panel" style="margin:10px 0"><div class="vhead"><h3 style="margin:0">'+schedEsc(s.title)+'</h3><span class="sp"></span>'+
      '<span class="pill"><span class="dot" style="background:'+(s.enabled&&!s.done?'var(--ok,#3fb950)':'var(--muted,#888)')+'"></span>'+(s.done?'completed':s.enabled?'active':'paused')+'</span></div>'+
      (s.group?'<div class="small">'+schedEsc(s.group)+' &middot; runs on '+(s.host==='active'?'the active computer (laptop, phone when the laptop is down)':'the '+schedEsc(s.host))+'</div>':'')+
      '<p class="desc">'+schedEsc(s.desc)+'</p>'+
      '<div class="small">When: <b>'+schedEsc(s.time)+' '+TZ_LABEL+', '+days+'</b> &middot; next: <b>'+(s.enabled?schedWhen(s.next):'paused')+'</b> &middot; last: '+schedWhen(s.last_fire)+
      (s.last_order?' &rarr; <a href="#" data-sched-open="'+schedEsc(s.last_order)+'">'+schedEsc(s.last_order)+'</a>':'')+'</div>'+
      (s.last_result?'<div class="small">last result: '+schedEsc(s.last_result)+'</div>':'')+
      '<div class="row" style="margin-top:8px"><button class="btn primary sm" data-sched-run="'+schedEsc(s.id)+'">Run now</button>'+
      '<button class="btn sm'+(s.enabled?' warn':'')+'" data-sched-tog="'+schedEsc(s.id)+'" data-on="'+(s.enabled?0:1)+'">'+(s.enabled?'Pause':'Resume')+'</button></div>'+
      '<details style="margin-top:8px"><summary class="small">Task text the worker gets</summary><pre class="small" style="white-space:pre-wrap">'+schedEsc(s.text)+'</pre></details>'+
      (hist?'<details><summary class="small">Recent runs</summary><ul class="small">'+hist+'</ul></details>':'')+'</div>';
}
document.addEventListener('click',async ev=>{
  const r=ev.target.closest('[data-sched-run]'),t=ev.target.closest('[data-sched-tog]'),o=ev.target.closest('[data-sched-open]');
  if(o){ev.preventDefault();if(typeof chatOpen==='function'){go('chats');chatOpen(o.dataset.schedOpen,'laptop');}return;}
  if(r){if(!confirm('Start this scheduled task now?'))return;const d=await post({action:'schedule_run',id:r.dataset.schedRun});alert(d.msg||(d.ok?'queued':'failed'));schedLoad();}
  if(t){const d=await post({action:'schedule_set',id:t.dataset.schedTog,on:t.dataset.on==='1'});if(!d.ok)alert(d.msg||'failed');schedLoad();}
});
/* 2026-12-08 Knowledge: self-learning lessons (core/lessons.py; GET /api/lessons, action lesson {op:add|set}) */
const KNOW={d:null,f:'all'};
async function knowLoad(){
  try{const r=await fetch(api('/api/lessons'),{headers:{'X-Dash':'1'}});KNOW.d=await r.json();}catch(e){$('knowList').innerHTML='<div class="small">could not load the lessons</div>';return;}
  if(!$('knowScope').options.length)$('knowScope').innerHTML='<option value="">this org</option>'+(KNOW.d.orgs||[]).map(o=>'<optgroup label="'+schedEsc(o.title)+'">'+o.scopes.map(x=>'<option value="'+x+'">'+x+'</option>').join('')+'</optgroup>').join('');
  knowRender();
}
function knowRender(){
  const L=(KNOW.d||{}).lessons||[], c=s=>L.filter(x=>x.status===s).length;
  $('knowCnt').textContent=c('active')+' active'+(c('proposed')?' · '+c('proposed')+' waiting for you':'')+(c('retired')?' · '+c('retired')+' retired':'');
  const OR=KNOW.d.orgs||[]; if(!KNOW.o)KNOW.o=localStorage.getItem('knowOrg')||((KNOW.d.orgs||[])[0]||{}).id||'work';
  $('knowOrgs').innerHTML=OR.map(o=>{const n=L.filter(x=>x.org===o.id&&x.status!=='retired').length;return '<button class="btn'+(KNOW.o===o.id?' primary':' ghost')+'" data-know-o="'+o.id+'">'+schedEsc(o.title)+' <span class="chip">'+n+'</span></button>';}).join('')+
    '<span class="small" style="margin-left:6px">skill: <code>'+schedEsc((OR.find(o=>o.id===KNOW.o)||{}).skill||'')+'</code></span>';
  const fs=[['all','All'],['proposed','Waiting for you'],['active','Active'],['retired','Retired']];
  $('knowFilt').innerHTML=fs.map(([k,l])=>'<button class="btn sm'+(KNOW.f===k?' primary':' ghost')+'" data-know-f="'+k+'">'+schedEsc(l)+'</button>').join('');
  const q=(($('knowQ')||{}).value||'').trim().toLowerCase(), seen=+(localStorage.getItem('knowSeen')||0);
  const TT=KNOW.d.topics||{}, tt=t=>TT[t]||String(t||'general').replace(/-/g,' ');
  const xs=L.filter(x=>x.org===KNOW.o).filter(x=>KNOW.f==='all'?x.status!=='retired':KNOW.f==='new'?x.created>seen:KNOW.f.startsWith('s:')?x.scope===KNOW.f.slice(2):KNOW.f.startsWith('t:')?x.topic===KNOW.f.slice(2):x.status===KNOW.f)
    .filter(x=>!q||(x.text+' '+(x.why||'')+' '+x.topic+' '+x.scope).toLowerCase().includes(q));
  const nNew=L.filter(x=>x.created>seen&&x.status!=='retired').length;
  $('knowNew').innerHTML=nNew?'<span class="chip" style="background:var(--ok,#3fb950);color:#000">'+nNew+' new</span> <button class="btn sm ghost" id="knowMark">mark seen</button>':'';
  const tops=[...new Set(L.filter(x=>x.org===KNOW.o&&x.status!=='retired').map(x=>x.topic))].sort();
  $('knowFilt').innerHTML+=(nNew?'<button class="btn sm'+(KNOW.f==='new'?' primary':' ghost')+'" data-know-f="new">New</button>':'')+
    tops.map(t=>'<button class="btn sm'+(KNOW.f==='t:'+t?' primary':' ghost')+'" data-know-f="t:'+schedEsc(t)+'">#'+schedEsc(tt(t))+'</button>').join('');
  if(!xs.length){$('knowList').innerHTML='<div class="small">No '+schedEsc((OR.find(o=>o.id===KNOW.o)||{}).title||'')+' lessons here yet.</div>';return;}
  xs.sort((a,b)=>(a.status==='proposed'?0:1)-(b.status==='proposed'?0:1)||String(a.topic).localeCompare(String(b.topic))||(b.updated||0)-(a.updated||0));
  let lastTop=null;
  const when=e=>e?new Date(e*1000).toLocaleString('en-GB',{timeZone:OWNER_TZ,day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'}):'';
  $('knowList').innerHTML=xs.map(x=>{
    const pc=x.status==='active'?'run':x.status==='proposed'?'warn':'idle';
    const src=(x.sources||[]).map(s=>'<a href="#" data-know-open="'+schedEsc(s)+'">'+schedEsc(s.replace(/^TEAMS-/,'Teams '))+'</a>').join(', ');
    const hd=(x.status!=='proposed'&&x.topic!==lastTop)?'<h3 style="margin:14px 0 4px">'+schedEsc(tt(x.topic))+'</h3>':''; if(x.status!=='proposed')lastTop=x.topic;
    return hd+'<div class="panel" style="margin:8px 0;padding:10px 12px" data-know-id="'+schedEsc(x.id)+'">'+
      '<div class="row" style="gap:6px;align-items:center"><span class="pill '+pc+'"><span class="dot"></span>'+schedEsc(x.status==='proposed'?'waiting for you':x.status)+'</span>'+
      (x.created>seen?'<span class="chip" style="background:var(--ok,#3fb950);color:#000">new</span>':'')+'<span class="chip">'+schedEsc(x.scope)+'</span><span class="chip">#'+schedEsc(x.topic)+'</span><span class="small">'+schedEsc(when(x.created))+' · by '+schedEsc(String(x.by||'').replace(/^executor:/,'Teams Claude · '))+(x.seen>1?' · learned '+x.seen+'×':'')+'</span></div>'+
      '<div class="kn-text" style="margin:6px 0;font-weight:600">'+schedEsc(x.text)+'</div>'+
      (x.why?'<div class="small">Why: '+schedEsc(x.why)+'</div>':'')+(src?'<div class="small">From: '+src+'</div>':'')+
      '<div class="row" style="margin-top:6px;gap:6px">'+
      (x.status==='proposed'?'<button class="btn primary sm" data-know-st="active">Approve</button>':'')+
      (x.status!=='retired'?'<button class="btn sm ghost" data-know-edit="1">Edit</button><button class="btn sm warn" data-know-st="retired">Retire</button>':'<button class="btn sm" data-know-st="active">Restore</button>')+
      '</div></div>';}).join('');
}
async function knowSet(id,f){const d=await post(Object.assign({action:'lesson',op:'set',id},f));if(!d.ok)alert(d.msg||'failed');await knowLoad();}
document.addEventListener('click',async ev=>{
  const f=ev.target.closest('[data-know-f]'),st=ev.target.closest('[data-know-st]'),ed=ev.target.closest('[data-know-edit]'),o=ev.target.closest('[data-know-open]');
  if(f){KNOW.f=f.dataset.knowF;knowRender();return;}
  const og=ev.target.closest('[data-know-o]'); if(og){KNOW.o=og.dataset.knowO;KNOW.f='all';localStorage.setItem('knowOrg',KNOW.o);knowRender();return;}
  if(o){ev.preventDefault();if(typeof chatOpen==='function'){go('chats');chatOpen(o.dataset.knowOpen,'laptop');}return;}
  const card=ev.target.closest('[data-know-id]'); if(!card)return; const id=card.dataset.knowId, x=((KNOW.d||{}).lessons||[]).find(y=>y.id===id); if(!x)return;
  if(st){if(st.dataset.knowSt==='retired'&&!confirm('Retire this lesson? Workers stop getting it (you can restore it later).'))return;knowSet(id,{status:st.dataset.knowSt});}
  if(ed){const t=prompt('Lesson (one rule):',x.text);if(t==null)return;const w=prompt('Why (optional):',x.why||'');const tp=prompt('Topic (short slug, e.g. '+Object.keys(KNOW.d.topics||{}).join(', ')+'):',x.topic||'');knowSet(id,{text:t,why:w==null?x.why:w,topic:tp||x.topic});}
});
document.addEventListener('input',ev=>{if(ev.target&&ev.target.id==='knowQ')knowRender();});
document.addEventListener('click',ev=>{if(!ev.target.closest('#knowMark'))return;localStorage.setItem('knowSeen',String(Math.floor(Date.now()/1000)));if(KNOW.f==='new')KNOW.f='all';knowRender();});
document.addEventListener('click',async ev=>{if(!ev.target.closest('#knowSave'))return;
  const t=$('knowText').value.trim(); if(t.length<12){alert('Write the lesson as one full rule (12+ characters).');return;}
  const d=await post({action:'lesson',op:'add',text:t,why:$('knowWhy').value.trim(),scope:$('knowScope').value||(((KNOW.d.orgs||[]).some(o=>o.id===KNOW.o))?KNOW.o:'dashboard')});
  if(!d.ok){alert(d.msg||'failed');return;} $('knowText').value='';$('knowWhy').value='';$('knowAdd').open=false; await knowLoad();});
async function pushInfo(){try{const r=await fetch(api('/api/push'),{headers:{'X-Dash':'1'}});return await r.json();}catch(e){return {};}}
async function pushSub(){if(!pushOk())return null;const reg=await navigator.serviceWorker.ready;return reg.pushManager.getSubscription();}
async function pushRender(){
  const info=await pushInfo(); let sub=null; try{sub=await pushSub();}catch(e){}
  const perm=pushOk()?Notification.permission:'not supported here';
  $('npill').className='pill '+(sub?'run':'idle'); $('npill').innerHTML='<span class="dot"></span>'+(sub?'on':'off');
  $('nInfo').textContent='This device: '+(sub?'subscribed':'not subscribed')+' · permission: '+perm+' · devices subscribed: '+(info.subs==null?'?':info.subs)+
    ' · sends now: '+(info.sender||'?')+(info.quiet?' · quiet hours '+info.quiet+' '+TZ_LABEL:'')+(info.public_key?'':' · server has no VAPID key');
  if(info.last_ack)$('nInfo').textContent+=' · last service-worker receipt: '+info.last_ack.replace(/^SW ack on \w+: /,'')+' ('+age(Date.now()/1000-info.last_ack_t)+' ago)';
  $('nOn').disabled=!pushOk()||(!!sub&&perm==='granted'); $('nTest').disabled=!sub; $('nOff').disabled=!sub;
}
async function pushOn(){
  if(!pushOk()){toast('This browser has no Web Push');return;}
  try{
    const p=await Notification.requestPermission(); if(p!=='granted'){toast('Notifications not allowed ('+p+')');return pushRender();}
    const info=await pushInfo(); if(!info.public_key){toast('Push is not set up on the server');return;}
    const reg=await navigator.serviceWorker.ready; let sub=await reg.pushManager.getSubscription();
    if(!sub)sub=await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:b64uBytes(info.public_key)});
    let old='';try{old=localStorage.getItem('pushEp')||'';}catch(e){}
    const j=await post({action:'push_subscribe',sub:sub.toJSON(),ua:navigator.userAgent.slice(0,80),old});
    try{localStorage.setItem('pushEp',sub.endpoint);}catch(e){}
    toast(j.msg||(j.ok?'subscribed':'failed'));
  }catch(e){toast('Subscribe failed: '+e);}
  pushRender();
}
async function pushOff(){try{const sub=await pushSub();if(sub){const ep=sub.endpoint;await sub.unsubscribe();const j=await post({action:'push_unsubscribe',endpoint:ep});toast(j.msg||'off');}}catch(e){toast(''+e);}pushRender();}
async function pushTest(){try{const sub=await pushSub();if(!sub)return;const j=await post({action:'push_test',endpoint:sub.endpoint});toast(j.msg||(j.ok?'sent':'failed'));}catch(e){toast(''+e);}}
async function pushLocal(){
  if(!pushOk()){toast('No notifications in this browser');return;}
  if(Notification.permission!=='granted'){toast('Permission is '+Notification.permission+': press Allow first');return;}
  try{const reg=await navigator.serviceWorker.ready;
    await reg.showNotification(OWNER+' · Local test',{body:'Shown by this page, no server involved. If you do not see it, the browser or Windows blocks notifications.',tag:'local',renotify:true,icon:'/icons/icon-192.png'});
    toast('Local notification shown ('+(await reg.getNotifications()).length+' open)');}catch(e){toast('showNotification failed: '+e);}
}
$('nOn').onclick=pushOn; $('nOff').onclick=pushOff; $('nTest').onclick=pushTest; $('nLocal').onclick=pushLocal;
function openHash(h){
  const m=/#chats\/chat\/([^@]+)(?:@(\w+))?/.exec(h||'');
  if(m){const name=decodeURIComponent(m[1]);go('chats');
    if(!/^person:/.test(name))return chatOpen(name,m[2]||'');
    const p=lastAct&&people(lastAct.workers||[]).find(x=>x.name===name.slice(7)); if(p)return chatOpenPerson(p);}
  const v=((h||'#chats').slice(1).split('/')[0])||'chats'; go(v);
}
if('serviceWorker' in navigator){
  navigator.serviceWorker.ready.then(r=>{if(T&&r.active)r.active.postMessage({type:'token',t:T});}).catch(()=>{});
  navigator.serviceWorker.addEventListener('message',e=>{const d=e.data||{};
    if(d.type==='open'&&!PANE)openHash(d.hash);
    if(d.type==='push'){window.__lastPush=d.data;window.__lastPushShown={shown:d.shown,n:d.n};}});
}
(function(){try{  // one-time question in the installed app
  const inst=matchMedia('(display-mode: standalone)').matches||navigator.standalone;
  if(PANE||!inst||!pushOk()||Notification.permission!=='default'||localStorage.getItem('pushAsked'))return;
  setTimeout(()=>{
    const b=document.createElement('div'); b.className='panel'; b.id='pushAsk';
    b.style.cssText='position:fixed;left:12px;right:12px;bottom:calc(76px + env(safe-area-inset-bottom));z-index:60;max-width:520px;margin:auto';
    b.innerHTML='<div class="row" style="gap:10px;align-items:center;flex-wrap:wrap"><b style="flex:1;min-width:180px">Get a push when something needs you?</b>'+
      '<button class="btn primary" id="paYes">Yes</button><button class="btn" id="paNo">Not now</button></div>';
    document.body.appendChild(b);
    const done=()=>{try{localStorage.setItem('pushAsked','1');}catch(e){}b.remove();};
    $('paYes').onclick=()=>{done();pushOn();}; $('paNo').onclick=done;
  },2500);
}catch(e){}})();
@@UI2JS@@
@@MVJS@@
</script>
</body>
</html>
"""


def owner_js():
    """Owner name, timezone and connection aliases from the user's config, as JS constants for every page script.
    OWNER is also the label the server writes for the owner's own messages, so JS matching uses the same value."""
    import json as _json
    import config as _config
    try:
        import conns as _conns
        al = _conns.aliases()
    except Exception:
        al = {}
    o = _config.owner()
    v = {"OWNER": o["name"], "OWNER_TZ": _config.tz_name(), "TZ_LABEL": _config.tz_abbr(), "CONN_ALIAS": al}
    return "".join("const %s=%s;" % (k, _json.dumps(x).replace("</", "<\\/")) for k, x in v.items()) + \
        "const TZ_OPT={timeZone:OWNER_TZ};function ownerRx(){return new RegExp('^'+OWNER.replace(/[.*+?^${}()|[\\]\\\\]/g,'\\\\$&'));}\n"


def single_host(host):
    """True on a single-computer install: no peer configured for the other host, or the phone marked Not needed.
    The page then hides everything about the lease / the other host (body data-single)."""
    try:
        import lease as _lease
        import needed as _needed
        if _needed.off("phone"):
            return True
        return not _lease.has_peer("phone" if host == "laptop" else "laptop")
    except Exception:
        return False


def _opt_js():
    import json as _json
    try:
        import needed as _needed
        nb = set(_needed.unbuilt())  # 2026-12-11: no script yet -> the card says "Claude writes it for you"
        d = {k: {"purpose": v["purpose"], "prompt": v["prompt"], "unbuilt": k in nb} for k, v in _needed.OPTIONAL.items()}
    except Exception:
        d = {}
    return "const OPT_BOTS=%s;" % _json.dumps(d).replace("</", "<\\/")


def page(host, head_extra=""):
    single = single_host(host)
    import socket as _socket
    label = "This computer" if single else ("Laptop" if host == "laptop" else "Phone")
    _b = brand.load()
    _bw = brand.word_html(_b)
    TITLE = _b["title"]
    _bv = {"@@BR_T@@": html.escape(_b["title"], quote=True), "@@BR_S@@": html.escape(_b["sub"], quote=True), "@@BR_A@@": html.escape(_b["short"], quote=True)}
    _cfg_css, _cfg_js = claudecfg.assets()
    _home = home.HTML.replace('<section class="hx-p hx-procs">', statsui.HOME_HTML.strip() + '\n      <section class="hx-p hx-procs">', 1)
    body = BODY.replace("@@HOMEHTML@@", _home.replace("@@BWORD@@", _bw).replace("@@HXMARK@@", BRAND_MARK.replace("@@ID@@", "bm-hx"))).replace("@@HOMEJS@@", home.JS).replace("@@GROUPSJS@@", GROUPS_JS).replace("@@ACTJS@@", activity.JS).replace("@@CHATJS@@", chatui.JS + "\n" + pinsui.JS).replace("@@PINSHTML@@", pinsui.HTML).replace("@@CHATHTML@@", chatui.HTML).replace("@@THEMEJS@@", themes.JS).replace("@@UI2JS@@", ui2.JS).replace("@@MVJS@@", multiview.JS).replace("@@MVHTML@@", multiview.HTML).replace("@@I_multi@@", multiview.ICON).replace("@@HOST@@", host).replace("@@HOSTLABEL@@", label) \
        .replace("@@OPTJS@@", _opt_js()).replace("@@SINGLE@@", "1" if single else "").replace("@@HOSTNAME@@", html.escape(_socket.gethostname(), quote=True)) \
        .replace("@@TITLE@@", html.escape(TITLE)).replace("@@SAFETYHTML@@", safetyui.HTML).replace("@@SAFETYJS@@", safetyui.JS) \
        .replace("@@WDHTML@@", workdirsui.HTML).replace("@@WDJS@@", workdirsui.JS) \
        .replace("@@UPDHTML@@", updatesui.HTML).replace("@@UPDJS@@", updatesui.JS) \
        .replace("@@SETNAV@@", settingsui.nav_html()).replace("@@STATSHTML@@", statsui.PAGE_HTML) \
        .replace("@@SETJS@@", "const SUB_GRP=" + _json_mod.dumps(settingsui.sub_groups()) + ";\n" + _cfg_js + settingsui.JS + statsui.JS)
    bar = ('<div class="brandbar" data-go="home" role="button" tabindex="0" title="Home: @@TITLE@@">' + BRAND_MARK.replace("@@ID@@", "bm-%s") +
           '<span class="bword">' + _bw + '</span>'
           '<span class="hosttag"><span class="hd"></span>@@HOSTLABEL@@</span></div>')
    n = [0]

    def _bar(_m):
        n[0] += 1
        return bar.replace("bm-%s", "bm-%d" % n[0])
    import re as _re
    body = _re.sub("@@BRANDBAR@@", _bar, body)
    body = body.replace("@@MARK_rail@@", BRAND_MARK.replace("@@ID@@", "bm-rail")) \
        .replace("@@MARK_empty@@", BRAND_MARK.replace("@@ID@@", "bm-empty")) \
        .replace("@@MARK_home@@", BRAND_MARK.replace("@@ID@@", "bm-home")) \
        .replace("@@HOSTLABEL@@", label).replace("@@TITLE@@", html.escape(TITLE))
    for k, v in _bv.items():
        body = body.replace(k, v)
    for k, v in ICONS.items():
        body = body.replace("@@I_%s@@" % k, v)
    # 2026-12-07 themes: the neon skin (first part of neon.CSS) can be switched off; its tail (bot names, groups) always applies
    _cut = neon.CSS.find(themes.NEON_TAIL_MARK)
    _nskin, _ntail = (neon.CSS[:_cut], neon.CSS[_cut:]) if _cut > 0 else (neon.CSS, '')
    if 'rel="icon"' not in head_extra:
        head_extra = '<link rel="icon" href="%s" type="image/svg+xml">\n' % FAVICON + head_extra
    return ('<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
            + head_extra +
            '<title>%s &middot; %s</title>\n<style>' % (html.escape(TITLE), label)
            + CSS + activity.CSS + CSS_AFTER + chatui.CSS + MS_CSS + BRAND_CSS + GROUPS_CSS + '</style>\n<style id="skNeon">' + _nskin
            + '</style>\n<style>' + _ntail + home.CSS + ui2.CSS + multiview.CSS + safetyui.CSS + workdirsui.CSS + updatesui.CSS + pinsui.CSS + _cfg_css + settingsui.CSS + statsui.CSS + themes.CSS + '</style>\n<script>' + owner_js() + themes.HEAD_JS + '</script>\n</head>' + body)


# overrides for activity.CSS (it is included after CSS): readable card text, hierarchy, big tap targets
CSS_AFTER = r"""
/* 2 columns of cards on wide screens, 1 on phones (owner 2026-12-04) */
@media (min-width:1100px){
  #nlist,#alist,#aolder>div,#aotherlist{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;align-items:start}
  #nlist>.cv,#alist>.cv,#aolder>div>.cv,#aotherlist>.cv{margin:0}
  #nlist>:not(.cv),#alist>:not(.cv){grid-column:1/-1}
}
.cv{border-radius:14px;padding:12px 14px;margin:0 0 12px;box-shadow:var(--shadow)}
.cv.needs{border:2px solid var(--danger)}
.cv-h{font-size:13.5px}
.cv-h b{font-size:15px}
.cv-l{font-size:14px}
.cv-l.q .v{font-size:15.5px;line-height:1.45}
.act-st{font-size:11px;padding:2px 9px}
.act-st.needs{background:var(--danger);color:#fff}
.act-st.done{background:var(--run-weak);color:var(--run)}
.act-st.starting{background:var(--accent-weak);color:var(--accent)}
.act-st.failed{background:var(--danger-weak);color:var(--danger)}
.nd-form{align-items:center}
.nd-form input{font-size:15px}
#needs .vhead .badge{font-size:13px}
details.fold.panel>summary{margin:0}
"""


MS_CSS = r"""
/* ===== messenger layout (2026-12-04): rail | chat list | conversation; each pane scrolls on its own ===== */
html,body{height:100%}
body{overflow:hidden}
.ms{display:grid;grid-template-columns:76px minmax(300px,380px) minmax(0,1fr);height:100vh;height:100dvh}
.ms>*{min-width:0}
body[data-sec=new] .ms,body[data-sec=settings] .ms{grid-template-columns:76px 1fr}
body[data-sec=new] .cl,body[data-sec=new] .cvp,body[data-sec=settings] .cl,body[data-sec=settings] .cvp{display:none}
.pg{display:none;overflow-y:auto;min-height:0;padding:28px 32px 60px}
body[data-sec=new] .pg[data-pg=new],body[data-sec=settings] .pg[data-pg=settings]{display:block}
.pg-in{max-width:1100px;margin:0 auto}.pg-in.narrow{max-width:720px}
/* settings use the whole width next to the rail (tables and card grids); long prose keeps a readable line length */
@media (min-width:760px){.pg[data-pg="settings"]{padding:22px 22px 60px 18px}.pg[data-pg="settings"] .pg-in{max-width:none;margin:0}
  .pg[data-pg="settings"] p.desc,.pg[data-pg="settings"] p.cdesc{max-width:900px}
  .pg[data-pg="settings"] .cn-grid{grid-template-columns:repeat(auto-fill,minmax(380px,1fr))}}
@media (min-width:1500px){.pg[data-pg="settings"] .cn-grid{grid-template-columns:repeat(3,minmax(0,1fr))}}
.pg h1{font-size:22px;margin:0 0 6px;letter-spacing:-.01em}
.pg-h{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:14px}.pg-h h1{margin:0}
.subtabs{display:flex;gap:6px;margin:0 0 16px;flex-wrap:wrap;border-bottom:1px solid var(--border)}
.subtabs button{border:0;background:none;padding:10px 14px;font-weight:650;font-size:14px;color:var(--muted);cursor:pointer;border-bottom:2px solid transparent;margin-bottom:-1px;min-height:44px}
.subtabs button[aria-selected=true]{color:var(--accent);border-bottom-color:var(--accent)}
.subp{display:none}.subp.show{display:block}
/* rail */
.rail{display:flex;flex-direction:column;align-items:center;gap:4px;padding:14px 0;background:var(--surface);border-right:1px solid var(--border);min-height:0}
.rlogo{width:40px;height:40px;border-radius:12px;background:linear-gradient(135deg,#2453c9,#7c4dff);display:grid;place-items:center;margin-bottom:10px}
.rlogo svg{width:22px;height:22px}
.rb{position:relative;width:60px;min-height:54px;border-radius:14px;border:0;background:none;color:var(--muted);cursor:pointer;
  display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;padding:6px 0;transition:background .15s,color .15s}
.rb svg{width:22px;height:22px}
.rb .rl{font-size:10.5px;font-weight:650}
.rb:hover{background:var(--surface-2);color:var(--text)}
.rb.on{background:var(--accent-weak);color:var(--accent)}
.rb .badge{position:absolute;top:3px;right:6px;margin:0;font-size:10.5px;min-width:18px;padding:0 5px}
.rsp{flex:1}
/* list */
.cl{display:flex;flex-direction:column;min-height:0;background:var(--surface);border-right:1px solid var(--border)}
.cl-h{display:flex;align-items:center;gap:8px;padding:14px 12px 8px 18px;position:relative}
.cl-h h1{font-size:21px;margin:0;font-weight:750;letter-spacing:-.01em}
.cl-h .sp{flex:1}
.cl-search{display:flex;align-items:center;gap:8px;margin:2px 14px 8px;padding:0 12px;border-radius:12px;background:var(--surface-2);min-height:40px}
.cl-search svg{width:17px;height:17px;color:var(--faint);flex:none}
.cl-search input{flex:1;border:0;background:transparent;font-size:15px;outline:none;min-height:40px;min-width:0}
.cl-chips{display:flex;gap:6px;padding:0 14px 8px;overflow-x:auto;scrollbar-width:none}
.cl-chips button{flex:none;border:0;border-radius:99px;padding:0 13px;min-height:32px;font-size:13px;font-weight:650;background:var(--surface-2);color:var(--muted);cursor:pointer}
.cl-chips button[aria-selected=true]{background:var(--accent-weak);color:var(--accent)}
.cl-note{padding:0 18px;font-size:12px}
.cl-note:empty{display:none}
.cl-list{flex:1;overflow-y:auto;overscroll-behavior:contain;padding-bottom:12px}
.cl-div{padding:14px 18px 6px;font-size:11.5px;font-weight:750;letter-spacing:.05em;text-transform:uppercase;color:var(--faint)}
.cl-div.needs{color:var(--danger)}
.cl-empty{padding:40px 24px;text-align:center;color:var(--muted);line-height:1.6}
.rc{display:flex;gap:12px;align-items:center;padding:10px 14px 10px 16px;cursor:pointer;position:relative;transition:background .12s}
.rc:hover{background:var(--surface-2)}
.rc.sel{background:var(--accent-weak)}
.rc:after{content:"";position:absolute;left:76px;right:0;bottom:0;height:1px;background:var(--border);opacity:.6}
.rc-av{position:relative;width:48px;height:48px;flex:none;border-radius:50%;display:grid;place-items:center;color:#fff;font-weight:750;font-size:18px}
.rc-dot{position:absolute;right:-1px;bottom:-1px;width:14px;height:14px;border-radius:50%;border:2.5px solid var(--surface);background:var(--stop)}
.rc-dot.needs{background:#e8a317}.rc-dot.work{background:#16a34a}.rc-dot.idle{background:#9aa3b5}.rc-dot.end{background:#c9ced8}
.rc-m{flex:1;min-width:0}
.rc-top{display:flex;align-items:baseline;gap:8px}
.rc-name{font-weight:650;font-size:15.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}
.rc-sub{font-size:12px;color:var(--faint);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0;flex:1}
.rc-time{margin-left:auto;font-size:12px;color:var(--faint);flex:none;font-variant-numeric:tabular-nums}
.rc-time.un{color:var(--accent);font-weight:700}
.rc-bot{display:flex;align-items:center;gap:8px;margin-top:2px}
.rc-pv{flex:1;min-width:0;font-size:14px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.rc-pv b{font-weight:600;color:var(--text)}
.pv-st{font-weight:650}.pv-st.needs{color:#b26a00}.pv-st.work{color:#15803d}
.pill-st{flex:none;font-size:11px;font-weight:700;padding:1px 8px;border-radius:99px}
.pill-st.work{background:#dcfce7;color:#166534}.pill-st.idle{background:var(--surface-2);color:var(--muted)}.pill-st.end{background:transparent;color:var(--faint);padding-left:0}.pill-st.needs{background:#fef3c7;color:#92400e}
.rc-cnt{flex:none;min-width:22px;height:22px;padding:0 6px;border-radius:11px;background:var(--accent);color:#fff;font-size:12px;font-weight:750;display:grid;place-items:center}
.rc-act{flex:none;border:0;border-radius:99px;padding:0 12px;min-height:30px;font-weight:700;font-size:12.5px;background:var(--accent);color:#fff;cursor:pointer}
:root[data-theme=dark] .pill-st.work{background:#123d24;color:#86efac}:root[data-theme=dark] .pill-st.needs{background:#3d2e0b;color:#fcd34d}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]) .pill-st.work{background:#123d24;color:#86efac}:root:not([data-theme=light]) .pill-st.needs{background:#3d2e0b;color:#fcd34d}
  :root:not([data-theme=light]) .pv-st.needs{color:#fcd34d}:root:not([data-theme=light]) .pv-st.work{color:#86efac}}
/* conversation pane */
.cvp{position:relative;min-width:0;min-height:0;background:var(--chp-bg)}
.cv-empty{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;color:var(--muted);padding:24px}
.cv-empty h2{margin:12px 0 4px;color:var(--text);font-size:20px}
.cv-empty p{margin:0;max-width:340px;line-height:1.55}
.cv-empty a{cursor:pointer;font-weight:650}
.cv-e-ic{width:72px;height:72px;border-radius:50%;background:var(--accent-weak);color:var(--accent);display:grid;place-items:center}
.cv-e-ic svg{width:34px;height:34px}
.chp{position:absolute;inset:0;width:auto;height:auto;border-left:0;box-shadow:none;transform:none;transition:none;visibility:visible}
.chp[hidden]{display:none!important}
.chp .chp-back{display:none}
.chp:not(.tags) .bb-n .tag:not(.ord){display:none}
.chp-h{position:relative}
.menu{position:absolute;right:10px;top:calc(100% - 4px);z-index:30;min-width:230px;background:var(--surface);border:1px solid var(--border);border-radius:12px;
  box-shadow:0 10px 30px rgba(16,24,40,.18);padding:6px;display:flex;flex-direction:column}
.menu[hidden]{display:none}
.menu button,.menu a{border:0;background:none;text-align:left;padding:10px 12px;border-radius:8px;font-size:14px;cursor:pointer;color:var(--text);text-decoration:none;min-height:40px}
.menu button:hover,.menu a:hover{background:var(--surface-2)}
.menu [aria-checked=true]{color:var(--accent);font-weight:700}
.menu [aria-checked=true]:before{content:"\2713  "}
.chp-info{padding:10px 16px;font-size:13px;color:var(--muted);background:var(--surface);border-bottom:1px solid var(--border);display:flex;flex-direction:column;gap:6px}
.chp-info[hidden]{display:none}
.chp-info b{color:var(--text)}
.chp-ended{display:flex;flex-direction:column;gap:8px;padding:4px 4px 6px}
.chp-ended[hidden]{display:none}
.chp-row[hidden],.chp-tgt[hidden]{display:none}
.chp-tgt .tl{align-self:center}
.chp-tgt .br{flex-basis:100%;height:0}
.btn.big{min-height:44px;padding:8px 22px;font-size:15px}
#newtask textarea{min-height:150px;font-size:16px}
.nt-more{margin-top:10px}.nt-more summary{cursor:pointer;font-weight:650;color:var(--muted);font-size:13.5px;min-height:32px}
.nt-l{display:flex;flex-direction:column;gap:4px;margin:8px 0}
.tabs{display:none}
/* phone: list is home; a chat slides in full screen; bottom bar */
@media (max-width:759px){
  .ms{grid-template-columns:minmax(0,1fr)!important;height:calc(100dvh - 62px - env(safe-area-inset-bottom))}
  .rail{display:none}
  .cvp{position:static;display:contents}
  .cv-empty{display:none}
  .chp{position:fixed;inset:0;z-index:60;height:100dvh;animation:chin .2s ease-out}
  .chp .chp-back{display:grid}
  @keyframes chin{from{transform:translateX(30%);opacity:.6}to{transform:none;opacity:1}}
  .pg{padding:18px 14px 30px}
  .cl{border-right:0}
  .tabs{display:flex;position:fixed;left:0;right:0;bottom:0;z-index:20;background:var(--surface);border-top:1px solid var(--border);
    padding:4px 4px calc(4px + env(safe-area-inset-bottom))}
  .tabs button{flex:1;display:flex;flex-direction:column;align-items:center;gap:2px;border:0;background:none;color:var(--muted);
    font-size:11.5px;font-weight:650;min-height:54px;padding:6px 0;position:relative;cursor:pointer;border-radius:12px}
  .tabs button svg{width:23px;height:23px}
  .tabs button.on{color:var(--accent)}
  .tabs .badge{position:absolute;top:2px;left:calc(50% + 6px);margin:0;font-size:10.5px;min-width:18px;padding:0 5px}
  .toast{bottom:84px}
  .chp-h .chp-ib{width:44px;height:44px}
}
@media (prefers-reduced-motion:reduce){.chp{animation:none!important}.rb,.rc{transition:none}}

/* 2026-12-04 easy pass: person tabs, task rows, plain ended line */
.chp.hasback .chp-back{display:grid}
.chp-tabs{display:flex;gap:4px;padding:0 12px;background:var(--surface);border-bottom:1px solid var(--border)}
.chp-tabs[hidden],.chp-tasks[hidden],.chp-body[hidden],.chp-f[hidden],.chp-pick[hidden],.chp-rh[hidden]{display:none!important}
.chp-tabs button{border:0;background:none;padding:10px 14px;min-height:44px;font-weight:650;font-size:14px;color:var(--muted);cursor:pointer;border-bottom:2px solid transparent;margin-bottom:-1px}
.chp-tabs button[aria-selected=true]{color:var(--accent);border-bottom-color:var(--accent)}
.chp-tasks{flex:1;overflow-y:auto;overscroll-behavior:contain;padding:8px 0}
.tk{display:flex;align-items:center;gap:12px;padding:12px 18px;cursor:pointer;border-bottom:1px solid var(--border)}
.tk:hover{background:var(--surface-2)}
.tk-m{flex:1;min-width:0}.tk-t{font-size:15px;font-weight:600;line-height:1.35;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
.tk-s{margin-top:4px;display:flex;align-items:center;gap:8px}
.tk-go{font-size:24px;color:var(--faint)}
.tk-rn{flex:none}
.nt-name{display:block;margin-bottom:10px}
.nt-name input{display:block;width:100%;box-sizing:border-box;margin-top:4px;padding:9px 11px;border:1px solid var(--border);border-radius:10px;background:var(--surface-2);color:inherit;font:inherit}
.chp-ended{display:block;padding:2px 4px 8px;font-size:13px;font-weight:650;color:var(--muted)}
.chp-pick{padding:0 2px 6px}.chp-pick select{margin-left:6px;max-width:70%;min-height:32px;border-radius:8px}
.chp-rh{padding:6px 4px 0;font-size:12.5px;color:var(--muted)}
.skel{padding:18px 16px;display:flex;flex-direction:column;gap:14px}
.sk{display:flex}.sk.me{justify-content:flex-end}
.sk i{display:block;height:44px;border-radius:14px;background:linear-gradient(90deg,var(--surface-2),var(--border),var(--surface-2));background-size:200% 100%;animation:skm 1.2s linear infinite}
@keyframes skm{from{background-position:200% 0}to{background-position:0 0}}
@media (prefers-reduced-motion:reduce){.sk i{animation:none}}
"""


# ===== Brand layer (2026-12-05): command-center look. Loaded LAST, so it only restyles: tokens, type, surfaces,
# controls. No layout/behaviour change; every id/data-attribute the scripts use is untouched. =====
BRAND_CSS = r"""
:root{
  --font:-apple-system,BlinkMacSystemFont,"Segoe UI Variable Text","Segoe UI",Inter,Roboto,"Helvetica Neue","Noto Sans",Ubuntu,Arial,sans-serif;
  --bg:#f6f6f9;--surface:#ffffff;--surface-2:#f1f2f6;--surface-3:#e9eaf0;--border:#e3e4ea;--border-strong:#cfd1da;
  --text:#14151a;--muted:#4a4f5c;--faint:#6a6f7d;
  --accent:#4f46e5;--accent-hover:#4338ca;--accent-weak:#eef0ff;--accent-ring:rgba(79,70,229,.28);--accent-fill:#4f46e5;
  --brand-grad:linear-gradient(135deg,#7c6cff,#4338ca);
  --run:#15803d;--run-weak:#e8f6ed;--stop:#5c6170;--stop-weak:#eef0f3;--warn:#b45309;--warn-weak:#fdf3e2;
  --danger:#dc2626;--danger-weak:#fdecec;
  --shadow:0 1px 2px rgba(20,21,26,.05);--shadow-md:0 1px 2px rgba(20,21,26,.04),0 4px 16px -6px rgba(20,21,26,.12);
  --shadow-lg:0 12px 40px -12px rgba(20,21,26,.28),0 2px 6px rgba(20,21,26,.06);
  --r-sm:8px;--r:10px;--r-lg:14px;
  --p-owner:#4f46e5;--p-claude:#7c3aed;--p-team:#0f766e;--p-bot:#b45309;--p-sys:#5c6170;
  --bub-me:#4f46e5;--bub-me-t:#fff;--bub:#ffffff;--chp-bg:#f6f6f9;
  --dot-needs:#f59e0b;--dot-work:#22c55e;--dot-idle:#a1a6b3;--dot-end:#d3d6dd;
  --st-work-bg:#e8f6ed;--st-work:#166534;--st-needs-bg:#fef3c7;--st-needs:#92400e;
}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){
  --bg:#0b0c10;--surface:#121318;--surface-2:#1a1b22;--surface-3:#23252e;--border:#25272f;--border-strong:#353844;
  --text:#ececf1;--muted:#a8acb8;--faint:#8a8e9b;
  --accent:#a5a8ff;--accent-hover:#bcbeff;--accent-weak:#1d1e3a;--accent-ring:rgba(140,140,255,.35);--accent-fill:#5b54e8;
  --run:#4ade80;--run-weak:#10261a;--stop:#a1a6b3;--stop-weak:#1e2028;--warn:#fbbf24;--warn-weak:#2a2110;
  --danger:#f87171;--danger-weak:#2c1517;
  --shadow:0 1px 0 rgba(0,0,0,.35);--shadow-md:0 1px 0 rgba(0,0,0,.3),0 6px 20px -8px rgba(0,0,0,.6);--shadow-lg:0 16px 48px -12px rgba(0,0,0,.7);
  --p-owner:#7476f5;--p-claude:#9d72f7;--p-team:#2bb3a3;--p-bot:#fbbf24;--p-sys:#8a8e9b;
  --bub-me:#4c46d6;--bub-me-t:#f5f5ff;--bub:#17181e;--chp-bg:#0b0c10;
  --dot-needs:#f59e0b;--dot-work:#22c55e;--dot-idle:#6b7080;--dot-end:#3a3d48;
  --st-work-bg:#10261a;--st-work:#86efac;--st-needs-bg:#2e230b;--st-needs:#fcd34d;color-scheme:dark}}
:root[data-theme=dark]{
  --bg:#0b0c10;--surface:#121318;--surface-2:#1a1b22;--surface-3:#23252e;--border:#25272f;--border-strong:#353844;
  --text:#ececf1;--muted:#a8acb8;--faint:#8a8e9b;
  --accent:#a5a8ff;--accent-hover:#bcbeff;--accent-weak:#1d1e3a;--accent-ring:rgba(140,140,255,.35);--accent-fill:#5b54e8;
  --run:#4ade80;--run-weak:#10261a;--stop:#a1a6b3;--stop-weak:#1e2028;--warn:#fbbf24;--warn-weak:#2a2110;
  --danger:#f87171;--danger-weak:#2c1517;
  --shadow:0 1px 0 rgba(0,0,0,.35);--shadow-md:0 1px 0 rgba(0,0,0,.3),0 6px 20px -8px rgba(0,0,0,.6);--shadow-lg:0 16px 48px -12px rgba(0,0,0,.7);
  --p-owner:#7476f5;--p-claude:#9d72f7;--p-team:#2bb3a3;--p-bot:#fbbf24;--p-sys:#8a8e9b;
  --bub-me:#4c46d6;--bub-me-t:#f5f5ff;--bub:#17181e;--chp-bg:#0b0c10;
  --dot-needs:#f59e0b;--dot-work:#22c55e;--dot-idle:#6b7080;--dot-end:#3a3d48;
  --st-work-bg:#10261a;--st-work:#86efac;--st-needs-bg:#2e230b;--st-needs:#fcd34d;color-scheme:dark}
:root[data-theme=light]{color-scheme:light}

/* type */
html,body{font-family:var(--font);font-size:14.5px;line-height:1.5;-webkit-font-smoothing:antialiased;-moz-osx-font-smoothing:grayscale;text-rendering:optimizeLegibility}
h1,h2,h3{letter-spacing:-.018em}
::selection{background:var(--accent-ring)}
*{scrollbar-width:thin;scrollbar-color:var(--border-strong) transparent}
::-webkit-scrollbar{width:10px;height:10px}::-webkit-scrollbar-thumb{background:var(--border-strong);border-radius:99px;border:3px solid transparent;background-clip:content-box}
::-webkit-scrollbar-track{background:transparent}
:focus-visible{outline:none;box-shadow:0 0 0 3px var(--accent-ring)!important;border-radius:var(--r-sm)}
a{color:var(--accent);text-underline-offset:2px}

/* brand mark + wordmark */
svg.mk{display:block;width:100%;height:100%}
.brandbar{display:flex;align-items:center;gap:10px;padding:14px 16px 6px 18px;min-height:56px}
.brandbar svg.mk{width:30px;height:30px;flex:0 0 30px;filter:drop-shadow(0 2px 6px rgba(79,70,229,.35))}
.bword{display:flex;flex-direction:column;line-height:1.1;min-width:0}
.bword b{font-size:16.5px;font-weight:800;letter-spacing:-.03em;color:var(--text)}
.bword small{font-size:11px;font-weight:600;letter-spacing:.02em;color:var(--faint);margin-top:2px;white-space:nowrap}
/* single-computer install: no lease / other-host UI anywhere */
body.single [data-sub="lease"][role="tab"],body.single #syncP,body.single .thr-host,body.single .hx-beatdot,body.single #hxBeat{display:none!important}
.hosttag{margin-left:auto;display:inline-flex;align-items:center;gap:6px;font-size:11.5px;font-weight:650;color:var(--muted);
  padding:3px 10px 3px 8px;border-radius:99px;background:var(--surface-2);border:1px solid var(--border);white-space:nowrap}
.hosttag .hd{width:6px;height:6px;border-radius:50%;background:var(--dot-work);box-shadow:0 0 0 3px color-mix(in srgb,var(--dot-work) 22%,transparent)}
.pg .brandbar{display:none}
.bword .nw-s{display:none}
@media (max-width:759px){.bword .nw-l{display:none}.bword .nw-s{display:inline}}  /* 2026-12-07: same words as Home on phones */
@media (min-width:760px){.cl .brandbar svg.mk{display:none}.cl .brandbar{padding-left:18px}}
.rlogo{width:40px;height:40px;background:none;border-radius:11px;margin:0 0 14px;box-shadow:0 4px 14px -4px rgba(79,70,229,.55)}
.rlogo svg.mk{width:40px;height:40px}

/* rail */
.rail{background:var(--surface);border-right:1px solid var(--border);padding:14px 0 12px;gap:2px}
.rb{width:58px;min-height:52px;border-radius:12px;color:var(--faint);transition:background .15s,color .15s}
.rb svg{width:21px;height:21px;stroke-width:1.9}
.rb .rl{font-size:10.5px;font-weight:600;letter-spacing:.01em}
.rb:hover{background:var(--surface-2);color:var(--text)}
.rb.on{background:var(--accent-weak);color:var(--accent)}
.rb.on:before{content:"";position:absolute;left:-9px;top:12px;bottom:12px;width:3px;border-radius:0 3px 3px 0;background:var(--accent-fill)}
.rb .badge{top:4px;right:7px;border:2px solid var(--surface);min-width:19px;line-height:15px}

/* badges, pills, chips */
.badge{border-radius:99px;font-weight:700;font-variant-numeric:tabular-nums;background:var(--surface-3);color:var(--muted)}
.badge.red{background:var(--danger);color:#fff}
.badge.red.zero{background:var(--surface-3);color:var(--faint)}
.pill{font-weight:650;font-size:12px;padding:3px 10px;background:var(--stop-weak);color:var(--stop);border:1px solid transparent;letter-spacing:.005em}
.pill .dot{width:6px;height:6px}
.pill.run{background:var(--run-weak);color:var(--run);border-color:color-mix(in srgb,var(--run) 22%,transparent)}
.pill.idle{background:var(--warn-weak);color:var(--warn);border-color:color-mix(in srgb,var(--warn) 22%,transparent)}
.pill.bad{background:var(--danger-weak);color:var(--danger);border-color:color-mix(in srgb,var(--danger) 22%,transparent)}
.chip{font-weight:650;letter-spacing:.01em;background:var(--stop-weak);color:var(--stop)}
.chip.run{background:var(--run-weak);color:var(--run)}.chip.idle{background:var(--warn-weak);color:var(--warn)}.chip.bad{background:var(--danger-weak);color:var(--danger)}
.pill-st{font-weight:650;letter-spacing:.01em;padding:1px 8px;border-radius:99px}
.pill-st.work{background:var(--st-work-bg);color:var(--st-work)}
.pill-st.needs{background:var(--st-needs-bg);color:var(--st-needs)}
.pill-st.idle{background:var(--surface-2);color:var(--muted)}
.pv-st.needs{color:var(--st-needs)}.pv-st.work{color:var(--st-work)}
:root[data-theme=dark] .pill-st.work,:root[data-theme=dark] .pill-st.needs{background:revert-layer}
.tag{font-weight:650;letter-spacing:.03em;background:var(--surface-2);color:var(--muted);border:1px solid var(--border)}
.tag.ord{color:var(--accent);background:var(--accent-weak);border-color:transparent}

/* buttons + inputs */
.btn{min-height:34px;padding:6px 12px;border-radius:var(--r-sm);border:1px solid var(--border);background:var(--surface);color:var(--text);
  font-weight:600;font-size:13px;box-shadow:var(--shadow);transition:background .12s,border-color .12s,box-shadow .12s,transform .05s}
.btn:hover{background:var(--surface-2);border-color:var(--border-strong)}
.btn:active:not(:disabled){transform:translateY(1px)}
.btn.primary,:root[data-theme] .btn.primary{background:var(--accent-fill);border-color:transparent;color:#fff;
  box-shadow:0 1px 2px rgba(20,21,26,.12),inset 0 1px 0 rgba(255,255,255,.14)}
.btn.primary:hover{background:var(--accent-hover)}
:root[data-theme=dark] .btn.primary:hover{background:#6a63f0}
.btn.danger{color:var(--danger);background:var(--surface);border-color:color-mix(in srgb,var(--danger) 30%,var(--border))}
.btn.danger:hover{background:var(--danger-weak)}
.btn.sm{min-height:30px;padding:3px 10px;font-size:12.5px}
.btn.big{min-height:42px;padding:8px 22px;font-size:14.5px;border-radius:var(--r)}
.chp-btn{border-radius:var(--r-sm);box-shadow:var(--shadow);font-weight:600}
.chp-ib{border-radius:var(--r-sm);color:var(--faint)}
.chp-ib:hover{background:var(--surface-2);color:var(--text)}
input[type=time],select,.nd-form input{border-radius:var(--r-sm);border:1px solid var(--border);background:var(--surface);
  transition:border-color .12s,box-shadow .12s}
input[type=time]:focus,select:focus,.nd-form input:focus{outline:none;border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-ring)}
.rc-cnt,.rc-act,.chp-send,.thr-send,.chp-jump,.nd-form button.send{background:var(--accent-fill);color:#fff}
.chp-send,.thr-send{box-shadow:0 2px 8px -2px color-mix(in srgb,var(--accent-fill) 60%,transparent);transition:background .12s,transform .05s}
.chp-send:hover:not(:disabled),.thr-send:hover:not(:disabled){background:var(--accent-hover)}
:root[data-theme=dark] .chp-send:hover:not(:disabled),:root[data-theme=dark] .thr-send:hover:not(:disabled){background:#6a63f0}
.chp-row textarea,.thr-r textarea,#newtask textarea{border:1px solid var(--border);background:var(--surface-2);border-radius:var(--r-lg);
  transition:border-color .12s,box-shadow .12s,background .12s}
.chp-row textarea:focus,.thr-r textarea:focus,#newtask textarea:focus{outline:none;background:var(--surface);border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-ring)}
.sw{background:var(--surface-3);box-shadow:inset 0 0 0 1px var(--border)}
.sw.on{background:var(--accent-fill);box-shadow:none}
input[type=checkbox]{accent-color:var(--accent-fill);width:16px;height:16px}

/* chat list */
.cl{background:var(--surface)}
.cl-h{padding:6px 12px 6px 18px}
.cl-h h1{font-size:19px;font-weight:750}
.cl-search{margin:4px 14px 10px;border-radius:var(--r);background:var(--surface-2);border:1px solid transparent;min-height:38px;transition:border-color .12s,box-shadow .12s,background .12s}
.cl-search:focus-within{background:var(--surface);border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-ring)}
.cl-search input{font-size:14.5px;min-height:36px}
.cl-search input:focus-visible{box-shadow:none!important}
.cl-chips{gap:6px;padding:0 14px 10px;border-bottom:1px solid var(--border)}
.cl-chips button{min-height:30px;padding:0 12px;font-size:12.5px;font-weight:600;border-radius:99px;background:transparent;color:var(--muted);
  border:1px solid var(--border);transition:background .12s,color .12s,border-color .12s}
.cl-chips button:hover{background:var(--surface-2);color:var(--text)}
.cl-chips button[aria-selected=true]{background:var(--text);color:var(--surface);border-color:var(--text)}
.cl-div{padding:16px 18px 6px;font-size:11px;font-weight:700;letter-spacing:.07em;color:var(--faint)}
.cl-div.needs{color:var(--warn)}
.cl-empty{color:var(--faint)}
.rc{margin:2px 8px;padding:10px 10px;border-radius:var(--r);gap:12px}
.rc:after{display:none}
.rc:hover{background:var(--surface-2)}
.rc.sel{background:var(--accent-weak)}
.rc.sel .rc-name{color:var(--text)}
.rc-av{width:44px;height:44px;font-size:16.5px;font-weight:700;box-shadow:inset 0 0 0 1px rgba(255,255,255,.12),inset 0 -8px 16px rgba(0,0,0,.08)}
.rc-dot{width:13px;height:13px;border:2.5px solid var(--surface);background:var(--dot-idle)}
.rc.sel .rc-dot{border-color:var(--accent-weak)}.rc:hover .rc-dot{border-color:var(--surface-2)}
.rc-dot.needs{background:var(--dot-needs)}.rc-dot.work{background:var(--dot-work)}.rc-dot.idle{background:var(--dot-idle)}.rc-dot.end{background:var(--dot-end)}
.rc-name{font-size:14.5px;font-weight:650;letter-spacing:-.005em}
.rc-sub{font-size:11.5px}
.rc-time{font-size:11.5px}
.rc-time.un{color:var(--accent);font-weight:650}
.rc-pv{font-size:13.5px;color:var(--faint)}
.rc-pv b{font-weight:600;color:var(--muted)}
.rc-cnt{min-width:20px;height:20px;border-radius:10px;font-size:11.5px;font-weight:700}

/* conversation pane + empty state */
.cvp{background:var(--chp-bg)}
.cv-empty{background:radial-gradient(600px 300px at 50% 42%,color-mix(in srgb,var(--accent-fill) 7%,transparent),transparent 70%)}
.cv-e-ic{width:64px;height:64px;background:none;border-radius:18px;box-shadow:0 10px 30px -8px rgba(79,70,229,.55)}
.cv-e-ic svg.mk{width:64px;height:64px}
.cv-e-k{margin-top:18px;font-size:11.5px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--accent)}
.cv-empty h2{margin:6px 0 6px;font-size:22px;font-weight:750}
.cv-empty p{color:var(--muted)}
.chp{background:var(--chp-bg)}
.chp-h{background:color-mix(in srgb,var(--surface) 92%,transparent);backdrop-filter:saturate(1.4) blur(10px);-webkit-backdrop-filter:saturate(1.4) blur(10px);
  border-bottom:1px solid var(--border);min-height:60px}
.chp-av{width:38px;height:38px;font-weight:700}
.chp-t{font-size:15.5px;font-weight:700;letter-spacing:-.01em}
.chp-tabs{background:var(--surface);gap:2px;padding:0 10px}
.chp-tabs button,.subtabs button{font-weight:600;color:var(--faint);transition:color .12s,border-color .12s}
.chp-tabs button:hover,.subtabs button:hover{color:var(--text)}
.chp-tabs button[aria-selected=true],.subtabs button[aria-selected=true]{color:var(--text);border-bottom-color:var(--accent-fill)}
.chp-body{padding:14px 16px 20px}
.chp-f{background:var(--surface);border-top:1px solid var(--border)}
.chp-info,.chp-ask{background:var(--surface)}
.menu{border-radius:var(--r);box-shadow:var(--shadow-lg);border:1px solid var(--border);padding:5px}
.menu button,.menu a{border-radius:7px;font-size:13.5px;min-height:38px}
.chp-tgt button{font-weight:600}
.chp-tgt button[aria-checked=true]{background:var(--accent-weak);color:var(--accent);border-color:color-mix(in srgb,var(--accent) 35%,var(--border))}

/* bubbles */
.bb-b{border-radius:14px 14px 14px 4px;border:1px solid var(--border);box-shadow:var(--shadow);font-size:14.5px;line-height:1.55}
.bb.me .bb-b{border-radius:14px 14px 4px 14px;background:var(--bub-me);box-shadow:0 1px 2px rgba(20,21,26,.1)}
.bb.claude .bb-b,.bb.team .bb-b,.bb.bot .bb-b{border-left-width:3px}
.bb-n{font-size:12px;font-weight:650}
.bb-av{font-weight:700}
.dsep{font-size:11px;letter-spacing:.07em}
.sysrow>summary,.sysrow>.st{background:var(--surface);border-color:var(--border);box-shadow:var(--shadow);font-weight:500}
.md code,.md .path{background:var(--surface-2);border:1px solid var(--border)}
.bb.me .md code,.bb.me .md .path{border-color:rgba(255,255,255,.18)}

/* thread cards (person Timeline; collapsed by default, untouched behaviour) */
.thr{border-radius:var(--r-lg);border:1px solid var(--border);box-shadow:var(--shadow-md);background:var(--surface);margin:14px 0 18px}
.thr.needs{border-color:color-mix(in srgb,var(--dot-needs) 55%,var(--border));box-shadow:var(--shadow-md),0 0 0 3px color-mix(in srgb,var(--dot-needs) 14%,transparent)}
.thr-h{background:transparent;border-bottom:1px solid var(--border);padding:12px 14px 10px}
.thr-topic{font-size:14.5px;font-weight:650;letter-spacing:-.005em}
.thr-b{padding:4px 14px 6px}
.thr-more{margin-left:40px;font-weight:650}
.thr-r{background:var(--surface);padding:10px 12px}
.thr-new{font-weight:700}

/* pages: settings + new task */
.pg{background:var(--bg)}
.pg h1{font-size:24px;font-weight:750;letter-spacing:-.025em}
.pg-h{margin-bottom:18px}
.subtabs{gap:4px;margin:0 0 20px}
.subtabs button{font-size:13.5px;padding:10px 12px}
.desc,.cdesc{color:var(--muted)}
.panel{border-radius:var(--r-lg);border:1px solid var(--border);box-shadow:var(--shadow-md);padding:16px 18px;background:var(--surface)}
.vhead{margin:0 0 12px}
.vhead h2{font-size:15px;font-weight:700;letter-spacing:-.01em}
.tiles{gap:12px;margin:0 0 18px}
.tile{border-radius:var(--r-lg);border:1px solid var(--border);background:var(--surface);box-shadow:var(--shadow-md);padding:12px 14px}
.tile .k,.mk,.sub-h,table.bots th,.shead{font-size:11px;font-weight:650;letter-spacing:.06em;color:var(--faint)}
.tile .v{font-size:22px;font-weight:700;letter-spacing:-.02em;font-variant-numeric:tabular-nums;margin-top:4px}
.meter{height:4px;background:var(--surface-3)}
.metric{background:var(--surface-2);border:1px solid var(--border);border-radius:var(--r);padding:10px 12px}
.mv{font-size:15px;font-weight:650;font-variant-numeric:tabular-nums}
.lease-big{font-size:20px;font-weight:750;letter-spacing:.01em}
table.bots th{padding:8px 10px;border-bottom:1px solid var(--border);background:transparent}
table.bots td{padding:11px 10px;border-bottom:1px solid var(--border)}
table.bots tbody tr{transition:background .1s}
table.bots tbody tr:hover{background:var(--surface-2)}
table.bots .nm{font-weight:650;font-family:var(--mono);font-size:13px;letter-spacing:-.01em}
.sdot{width:8px;height:8px;background:var(--dot-idle);opacity:1}
.sdot.run{background:var(--dot-work);box-shadow:0 0 0 3px color-mix(in srgb,var(--dot-work) 20%,transparent)}
.sdot.bad{background:var(--danger);box-shadow:0 0 0 3px var(--danger-weak)}
#lease .row{gap:10px}
#autoTakeRow{flex-wrap:nowrap;align-items:flex-start!important;gap:12px!important;margin-top:14px;padding:12px 14px;border:1px solid var(--border);border-radius:var(--r);background:var(--surface-2)}
#autoTakeRow .desc{margin:2px 0 0;display:inline-block}
#autoTakeRow input{margin-top:3px;flex:none}
pre.log{background:var(--surface-2);border:1px solid var(--border);border-radius:var(--r);font-size:12px;padding:12px}
.lchips button{border-radius:99px;font-weight:600;background:var(--surface);transition:background .12s}
.lchips button:hover{background:var(--surface-2)}
.lchips button.on{background:var(--text);color:var(--surface);border-color:var(--text)}
.srow{min-height:52px}
.foot{color:var(--faint);font-size:12px;padding:8px 2px 0}
#newtask{padding:18px}
.nt-row .sp{flex:1}
#newtask textarea{min-height:170px;padding:12px 14px;font-size:15.5px;background:var(--surface-2)}
.nt-more summary{color:var(--muted);font-weight:600}
details.fold.panel>summary{font-weight:650;color:var(--muted)}
.cv{border-radius:var(--r-lg);box-shadow:var(--shadow-md);border:1px solid var(--border)}

/* skeleton + toast */
.sk i{border-radius:14px;background:linear-gradient(90deg,var(--surface-2) 0%,var(--surface-3) 50%,var(--surface-2) 100%);background-size:200% 100%}
.toast{background:#17181d;color:#f5f5f7;border-radius:var(--r);box-shadow:var(--shadow-lg);font-weight:550;border:1px solid rgba(255,255,255,.08)}
:root[data-theme=dark] .toast{background:#f2f2f5;color:#14151a}

/* phone */
@media (max-width:759px){
  .pg .brandbar{display:flex;padding:4px 0 14px;margin:0 0 6px;border-bottom:1px solid var(--border)}
  .brandbar{padding:12px 14px 4px 16px;padding-top:max(12px,env(safe-area-inset-top))}
  .cl-h{padding:4px 8px 4px 16px}
  .cl-h h1{font-size:22px}
  .rc{margin:1px 6px;padding:10px 10px}
  .rc-av{width:46px;height:46px}
  .pg{padding:12px 14px 30px}
  .pg h1{font-size:22px}
  .panel{padding:14px;border-radius:var(--r-lg)}
  .btn{min-height:42px;font-size:14px}
  .btn.sm{min-height:40px;font-size:13px}
  .tabs{background:color-mix(in srgb,var(--surface) 88%,transparent);backdrop-filter:saturate(1.6) blur(14px);-webkit-backdrop-filter:saturate(1.6) blur(14px);
    border-top:1px solid var(--border);padding:4px 6px calc(4px + env(safe-area-inset-bottom))}
  .tabs button{font-size:11px;font-weight:600;color:var(--faint);min-height:54px;gap:3px}
  .tabs button svg{width:22px;height:22px}
  .tabs button.on{color:var(--accent);background:none}
  .tabs button.on svg{background:var(--accent-weak);border-radius:99px;padding:3px 14px;width:52px;height:28px;box-sizing:border-box}
  .tabs .badge{top:1px;left:calc(50% + 8px);border:2px solid var(--surface)}
  .subtabs{overflow-x:auto;flex-wrap:nowrap;scrollbar-width:none}
  .subtabs button{flex:none}
  .chp-h{min-height:58px}
  .tiles{grid-template-columns:1fr 1fr}
  .thr{margin:10px 0 14px}
  .chp-body{padding:10px 10px 16px}
  table.bots td{border:0;padding:2px 0}
  table.bots tbody tr{border-bottom:1px solid var(--border);padding:12px 2px}
  table.bots tbody tr:last-child{border-bottom:0}
  table.bots tbody tr:hover{background:none}
  table.bots td.c-acts{padding-top:8px}
}
@media (prefers-reduced-motion:reduce){.btn,.rb,.rc,.cl-chips button{transition:none}}
"""


# ===== Settings > Connections + Groups (2026-12-05): read only, from GET /api/groups (dashboard/groups.py) =====
GROUPS_JS = r"""
/* Connections + Groups (read only). One fetch, cached 60 s on the server; refetched when the tab is opened again after 60 s. */
let grpData=null, grpAt=0, grpSel=null, grpTab='people';
const CN_IC={
  gchat:'<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="#00832d" d="M4 4h12a2 2 0 0 1 2 2v3H8a2 2 0 0 0-2 2v6l-3 3V6a2 2 0 0 1 1-2z"/><path fill="#2684fc" d="M8 9h12a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2h-9l-3 3z"/><path fill="#fff" d="M11 13h8v1.6h-8zM11 16h5v1.6h-5z"/></svg>',
  teams:'<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="18" cy="6.5" r="2.5" fill="#7b83eb"/><rect x="14" y="10" width="8" height="8" rx="3" fill="#7b83eb"/><rect x="2" y="5" width="14" height="14" rx="3" fill="#5059c9"/><path fill="#fff" d="M5.5 8.5h7v1.8H10V16H8v-5.7H5.5z"/></svg>',
  telegram:'<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="10" fill="#229ed9"/><path fill="#fff" d="M6.2 11.6l9.9-3.9c.5-.2.9.1.8.8l-1.7 8c-.1.6-.5.7-1 .4l-2.6-1.9-1.3 1.2c-.1.1-.3.2-.5.2l.2-2.7 4.9-4.4c.2-.2 0-.3-.3-.1l-6 3.8-2.6-.8c-.6-.2-.6-.6.2-.6z"/></svg>'};
async function loadGroups(force){
  if(!force&&grpData&&Date.now()-grpAt<60000){renderConn();renderGroups();return;}
  try{const r=await fetch(api('/api/groups'),{headers:{'X-Dash':'1'}});
    if(!r.ok)throw new Error('HTTP '+r.status);
    grpData=await r.json(); grpAt=Date.now();
    if(grpData.error)throw new Error(grpData.error);}
  catch(e){const m='<div class="cdesc">Could not load: '+esc(''+e)+'</div>';$('connList').innerHTML=m;$('grpView').innerHTML=m;return;}
  GRPIX=null; renderConn(); renderGroups();
  if(typeof homeGroups==='function')homeGroups();
  if(typeof lastAct!=='undefined'&&lastAct&&typeof renderList==='function')renderList(lastAct);
  if(typeof CH!=='undefined'&&CH.name&&typeof chHeader==='function')try{chHeader();}catch(e){}
}
/* group badge (2026-12-05): which group a chat belongs to, from the same /api/groups data (members + spaces) */
let GRPIX=null;
function grpIndex(){
  if(GRPIX||!grpData)return GRPIX;
  GRPIX={people:{},first:{},spaces:[],def:(grpData.groups||[])[0]||null};
  (grpData.groups||[]).forEach(g=>{g.members.forEach(m=>{const n=m.name.toLowerCase(),f=n.split(/\s+/)[0];if(!GRPIX.people[n])GRPIX.people[n]=g;if(!GRPIX.first[f])GRPIX.first[f]=g;});
    g.spaces.forEach(sp=>GRPIX.spaces.push([sp.name.toLowerCase(),g]));});
  return GRPIX;
}
function groupOf(who,where){
  const ix=grpIndex(); if(!ix)return null;
  who=(who||'').trim(); if(!who||ownerRx().test(who)||/^Claude/.test(who))return null;  // owner-started tasks + own sessions: no group
  const w=who.toLowerCase(); let g=ix.people[w]||ix.first[w.split(/\s+/)[0]];
  if(!g&&where){const wh=where.toLowerCase();const hit=ix.spaces.find(x=>wh.includes(x[0]));g=hit&&hit[1];}
  return g||null;
}
function grpShort(){const ix=grpIndex();return ix&&ix.def?ix.def.short:'';}
/* 2026-12-07: clock icon on chats a scheduled task started (worker field sched = the schedule's title) */
function schedIcon(t){return t?'<span class="sched-ic" title="Scheduled: '+String(t).replace(/[&<>"]/g,'')+'" aria-label="Scheduled task" style="display:inline-flex;align-items:center;margin-right:4px;color:var(--accent,#7aa2ff)"><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg></span>':'';}
function grpBadge(who,where){const g=groupOf(who,where);if(!g)return '';
  return '<span class="gchat-ic grp g-'+esc(g.id)+'" title="'+esc(g.platform+' \u00b7 '+g.name+' group')+'">'+(g.id==='client'?'':GCHAT_SVG)+'<b>'+esc(g.short)+'</b></span>';}
function gxStamp(){return grpData?'Read live from the '+esc(grpData.host)+' at '+esc(grpData.built_local||grpData.built||'')+'. Read only.':'';}
function kv(k,v){return '<div class="gx-kv"><span>'+k+'</span><b>'+v+'</b></div>';}
/* 2026-12-10 "Not needed": a connector never set up is grey "Not set up", one the person does not want is grey
   "Not needed" (bots off, never counted as a problem); only a connector that was set up and now fails is red. */
function connStatus(c){return c.status||(c.not_needed?'not_needed':c.connected?'connected':c.soon?'not_set_up':'broken');}
function connPill(st){const m={connected:['run','Connected'],broken:['bad','Not connected'],not_set_up:['nn','Not set up'],not_needed:['nn','Not needed']}[st]||['','?'];
  return '<span class="pill '+m[0]+'"><span class="dot"></span>'+m[1]+'</span>';}
function nnBtn(id,isOff,lab){return isOff?'<button class="btn sm go" data-nn="'+esc(id)+'" data-on="1">Enable</button>':
  '<button class="btn sm ghost" data-nn="'+esc(id)+'" data-on="0" title="Turns its bots off and never shows it as a problem; Enable undoes it">'+(lab||'Not needed')+'</button>';}
/* plain connector names + what each one is for (never two look-alike subtitles) */
const CONN_NAME={gchat:'Google Chat',teams:'Teams',telegram:'Telegram'};
const CONN_SUB={gchat:"Teammates' asks in DMs and spaces",teams:'Asks in your Teams chats',telegram:'Your own alerts and controls'};
async function neededSet(id,on){
  const nm=CONN_NAME[id]||id;
  if(!on&&!confirm('Turn off '+nm+'? Its bots are stopped and it is never shown as a problem. You can Enable it again later.'))return;
  try{const j=await post({action:'needed_set',id,needed:on});toast(j.msg||(j.ok?'saved':'failed'));}catch(e){toast(''+e);}
  try{loadGroups(true);}catch(e){} try{refresh();}catch(e){}}
const CONN_AI={gchat:'Set up Google Chat for AgentLord on this computer: follow Round 3a of INSTALL_WITH_AI.md (OAuth Desktop client, sign-in, which spaces and people). Interview me first.',
  teams:'Set up Teams (Microsoft Teams) for AgentLord on this computer: follow Round 3b of INSTALL_WITH_AI.md (msteams sign-in, my Teams identity, where tasks run, which chats and people). Interview me first.',
  telegram:'Set up Telegram for AgentLord: follow Round 3c of INSTALL_WITH_AI.md. Interview me step by step with AskUserQuestion (one screen at a time: BotFather bot, token into config/env.secret by me, pair code, test message), the recommended option first.'};
async function connAi(b,id){b.disabled=true;b.textContent='Starting\u2026';
  const cn=(id==='gchat'?'Google Chat':id==='teams'?'Teams':'Telegram');
  try{const j=await post({action:'worker_request',label:cn+' setup',cwd:'app',text:'My request: "Set up '+cn+'"\n\n'+(CONN_AI[id]||CONN_AI.gchat)});
    if(j.ok&&j.name){toast('Started');chatOpen(j.name,j.host||'',{starting:true});}else toast(j.msg||'Could not start');}
  catch(e){toast(''+e);} b.disabled=false;b.textContent='Set it up with Claude';}
function stPill(on,txtOn,txtOff,soon){return '<span class="pill '+(soon?'':on?'run':'bad')+'"><span class="dot"></span>'+(soon?'Coming soon':on?txtOn:txtOff)+'</span>';}
function renderConn(){
  if(!grpData)return;
  $('connList').innerHTML=grpData.connections.map(c=>{
    let b='';
    if(c.id==='gchat'){
      b+=kv('Signed in as',esc(c.account||'?'))+kv('How','Google API, saved login on this computer')+
        kv('Login file',c.credential_file?'present':'missing')+kv('Login',esc(c.state))+
        (c.last_refresh?kv('Last renewed',esc(c.last_refresh)+' <small>('+esc(c.last_refresh_ago)+')</small>'):'')+
        kv('Watching',c.watching.spaces+' spaces + '+c.watching.dms+' DMs (asks)'+(c.watching.extra.length?'<br><small>also '+esc(c.watching.extra.join(', '))+'</small>':''));
      b+='<div class="gx-sub">Used by</div><div class="gx-tags">'+c.bots.map(x=>'<span class="gx-tag bt" title="'+esc(x.what+(botDesc(x.name)?' \u2014 '+botDesc(x.name):''))+'">'+(botInfo(x.name)?'<span class="bn-l">'+esc(botLabel(x.name))+'</span><span class="bn-id">'+esc(x.name)+'</span>':esc(x.name))+'</span>').join('')+'</div>';
    }else if(c.id==='telegram'){
      b+=kv('How','Telegram bot')+kv('Status',esc(c.state))+(c.details||[]).map(x=>'<div class="gx-li">'+esc(x)+'</div>').join('');
    }else{
      b+=c.connected?kv('How',esc(c.how||''))+kv('Status',esc(c.state||''))+(c.details||[]).map(x=>'<div class="gx-li">'+esc(x)+'</div>').join('')+
        '<div class="gx-sub">Add a person</div><div class="rm-act"><input id="tpAdd" placeholder="Name or email, looked up in Teams" style="flex:1;min-width:180px">'+
        '<button class="btn sm" id="tpAddB">Look up + add</button></div><p class="small" style="margin:4px 0 0">Saved with their Teams id and email, so a short or different name never breaks matching.</p>':
        '<p class="cdesc" style="margin:4px 0 0">Connect a Teams workspace so the bot can answer teammates there, with the same groups and rules.</p>';
    }
    const st=connStatus(c), nn=st==='not_needed', ns=st==='not_set_up';
    if(nn)b='<p class="cdesc" style="margin:4px 0 0">Marked <b>Not needed</b>: its bots stay off and it never shows as a problem. Enable it any time.</p>';
    else if(ns)b='<p class="cdesc" style="margin:4px 0 0">Not set up on this computer. Claude can walk you through it, or mark it Not needed if you do not use '+esc(c.name)+'.</p>';
    const btn=nn?nnBtn(c.id,true):
      (ns?'<button class="btn sm primary" data-cai="'+esc(c.id)+'">Set it up with Claude</button>':'')+nnBtn(c.id,false,c.connected?'Turn off':'Not needed');
    return '<div class="panel cn-card'+(nn||ns?' soon':'')+'"><div class="cn-h"><span class="cn-ic">'+(CN_IC[c.id]||'')+'</span>'+
      '<div class="cn-t"><b>'+esc(CONN_NAME[c.id]||c.name)+'</b><small>'+esc(CONN_SUB[c.id]||'')+'</small></div>'+
      connPill(st)+'</div><div class="cn-b">'+b+'</div>'+(nn||ns?'':connSettings(c))+(btn?'<div class="cn-f">'+btn+'</div>':'')+'</div>';
  }).join('')+rmCard();
  rmWire();
  $('connList').querySelectorAll('[data-nn]').forEach(b=>b.onclick=()=>neededSet(b.dataset.nn,b.dataset.on==='1'));
  $('connList').querySelectorAll('[data-cai]').forEach(b=>b.onclick=()=>connAi(b,b.dataset.cai));
  if($('tpAddB'))$('tpAddB').onclick=async()=>{const q=($('tpAdd').value||'').trim();if(!q)return;
    try{const j=await post({action:'teams_person_add',query:q});toast(j.msg||(j.ok?'added':'failed'));if(j.ok){$('tpAdd').value='';loadGroups(true);}}catch(e){toast(''+e);}};
  $('connStamp').innerHTML=gxStamp();
  $('connList').querySelectorAll('[data-cs]').forEach(b=>b.onclick=()=>connSave(b.dataset.cs,b.dataset.reset==='1'));
}
/* Remote machine where the client workspace's workers run: SSH / Tailscale, ssh alias or AWS SSM (core/remote.py) */
const RM_HELP={
 'ssh':'<p><b>No AWS SSM or open SSH port? Use Tailscale</b> (free, no open ports, works behind company networks):</p><ol><li>On the remote machine: install Tailscale from <a href="https://tailscale.com/download" target="_blank" rel="noopener">tailscale.com/download</a> and sign in.</li><li>Install Tailscale on <b>this</b> computer too and sign in with the <b>same</b> Tailscale account (or share the machine to it).</li><li>On the remote machine run <code>tailscale ip -4</code>: that <code>100.x.y.z</code> address goes into <b>Host</b>.</li><li>Make sure an SSH server runs there (Linux: <code>sudo apt install openssh-server</code>; or Tailscale SSH: <code>sudo tailscale up --ssh</code>).</li><li>Create a key on this computer: <code>ssh-keygen -t ed25519 -f ~/.ssh/remote_agent</code>, then add the contents of <code>~/.ssh/remote_agent.pub</code> as one line to <code>~/.ssh/authorized_keys</code> on the remote machine.</li><li>Fill Host, User (your login on that machine), Key path <code>~/.ssh/remote_agent</code>, then <b>Test</b>.</li></ol><p class="small">Any other reachable host works the same way (hostname or IP + port).</p>',
 'ssh-alias':'<ol><li>You already have a <code>Host</code> entry for the machine in <code>~/.ssh/config</code> on this computer.</li><li>Put that alias name in <b>Host</b> and press <b>Test</b>.</li></ol>',
 'aws-ssm':'<ol><li>Needs the AWS CLI + the Session Manager plugin on this computer and an AWS login that may start SSM sessions to the machine.</li><li>The machine must be registered with SSM (instance id <code>mi-...</code> for a WorkSpace / on-prem, <code>i-...</code> for EC2) and run an SSH server.</li><li>On the machine: add your public key to <code>~/.ssh/authorized_keys</code> (create one here with <code>ssh-keygen -t ed25519 -f ~/.ssh/remote_agent</code>).</li><li>Fill instance id, user, key path, AWS profile + region, then <b>Test</b>.</li></ol>'};
let RM={};
function rmCard(){const c=grpData&&grpData.remote; if(!c)return '';
  const f=(id,lab,val,ph,t)=>'<label class="rm-f"><span>'+lab+'</span><input id="rm_'+id+'" '+(t?'type="'+t+'" ':'')+'value="'+esc(val==null?'':val)+'" placeholder="'+esc(ph||'')+'"></label>';
  const m=RM.m||c.method, set=!!c.host;
  const rnn=!!c.not_needed&&!set;
  const pill=rnn?['nn','Not needed']:RM.ok===true?['run','Reachable']:RM.ok===false?['bad','Not reachable']:set?['','Not tested']:['nn','Not set up'];
  const head='<div class="panel cn-card rm-card"><div class="cn-h"><span class="cn-ic">\uD83D\uDDA5\uFE0F</span><div class="cn-t"><b>Remote machine</b><small>Where client workers run (a cloud desktop, a VM, a spare PC)</small></div>'+
    '<span class="pill '+pill[0]+'"><span class="dot"></span>'+pill[1]+'</span></div><div class="cn-b">';
  if(!RM.edit){const how={'ssh-alias':'SSH alias <code>'+esc(c.host)+'</code>','aws-ssm':'AWS SSM <code>'+esc(c.host)+'</code>','ssh':'SSH to <code>'+esc(c.host)+'</code>'+(c.user?' as <code>'+esc(c.user)+'</code>':'')}[c.method]||esc(c.method);
    return head+(set?'<p style="margin:0 0 4px">Connected through '+how+(c.wake_workspace_id?' &middot; starts WorkSpace <code>'+esc(c.wake_workspace_id)+'</code> when it is off':'')+'.</p>':
      '<p style="margin:0 0 4px">'+(rnn?'Marked <b>Not needed</b>: client workers run on this computer.':'Not set up: client workers run on this computer.')+'</p>')+
    '<p class="small" style="margin:0 0 10px">New machine or a teammate setting this up? Let Claude do it: it asks a few questions (SSH, Tailscale or AWS SSM), installs what is missing, creates the key, tests it and saves it here.</p>'+
    '<div class="rm-act">'+(rnn?nnBtn('remote',true):'<button class="btn sm primary" id="rmAi">Set it up with Claude</button>'+(set?'<button class="btn sm" id="rmTest">Test connection</button>':'')+'<button class="btn sm ghost" id="rmEdit">Fill in myself</button>'+(set?'':nnBtn('remote',false)))+'<span class="small" id="rmMsg">'+esc(RM.msg||'')+'</span></div></div></div>';}
  return head+
    '<div class="rm-m" role="radiogroup">'+[['ssh','SSH / Tailscale'],['ssh-alias','SSH alias'],['aws-ssm','AWS SSM']].map(x=>'<button class="btn sm'+(m===x[0]?' primary':' ghost')+'" data-rmm="'+x[0]+'">'+x[1]+'</button>').join('')+'</div>'+
    '<div class="rm-help">'+RM_HELP[m]+'</div><div class="rm-grid">'+
    f('host',m==='aws-ssm'?'Instance id':m==='ssh'?'Host / Tailscale IP':'SSH alias',c.host,m==='aws-ssm'?'mi-0abc...':m==='ssh'?'devbox.example.com':'devbox')+
    (m!=='ssh-alias'?f('user','User',c.user,'your login on that machine')+f('key','Key path',c.key,'~/.ssh/remote_agent'):'')+
    (m==='ssh'?f('port','Port',c.port,'22','number'):'')+
    (m==='aws-ssm'?f('aws_profile','AWS profile',c.aws_profile,'default')+f('aws_region','AWS region',c.aws_region,'us-east-1'):'')+
    f('dir','Agent folder there',c.dir,'~/agentlord-remote')+
    '</div><details class="rm-wake"'+(c.wake_workspace_id?' open':'')+'><summary>Start an AWS WorkSpace first when it is stopped (optional)</summary><div class="rm-grid">'+
    f('wake_workspace_id','WorkSpace id',c.wake_workspace_id,'ws-...')+f('wake_profile','AWS profile',c.wake_profile,'')+f('wake_region','AWS region',c.wake_region,'')+
    '</div></details><div class="rm-act"><button class="btn sm" id="rmTest">Test connection</button><button class="btn sm primary" id="rmSave">Save</button><button class="btn sm ghost" id="rmBack">Cancel</button><span class="small" id="rmMsg">'+esc(RM.msg||'')+'</span></div>'+
    '<p class="small" style="margin:8px 0 0">Only the key <i>path</i> is stored (this computer only, never in git). Saved on both computers; each uses its own key file.</p></div></div>';}
const RM_AI='Set up the remote machine where client workers run, for the dashboard (Settings > Connections > Remote machine). '+
 'Interview me first with the AskUserQuestion tool (arrow-key options, a short description each): is it a machine I can already ssh to (an alias in ~/.ssh/config?), '+
 'one I can only reach with Tailscale, or an AWS WorkSpace / EC2 with SSM? Is it an AWS WorkSpace that may be stopped (then its WorkSpace id, AWS profile, region)? '+
 'Then do everything yourself, one step at a time, explaining each in one sentence: install what is missing on this computer (Tailscale, AWS CLI + Session Manager plugin; ask once before sudo), '+
 'create the key ~/.ssh/remote_agent (ed25519) if needed, show me the exact line to add to ~/.ssh/authorized_keys on the remote machine and the commands to run there '+
 '(install Tailscale and sign in, tailscale ip -4, openssh-server) and wait for me, find the Tailscale IP yourself with `tailscale status` when you can, then test with ssh '+
 '(echo ok; command -v claude tmux) and fix what fails (offer to install claude and tmux on the remote machine over ssh). '+
 'Finally save it with: python3 -c "import sys;sys.path.insert(0,\'core\');import remote;print(remote.save({...}))" run in the dashboard\'s repo folder '+
 '(keys: method ssh|ssh-alias|aws-ssm, host, user, key, port, dir, aws_profile, aws_region, wake_workspace_id, wake_profile, wake_region), '+
 'then print remote.test(). Never print private keys or tokens. Tell me when it is done; I will see it on the Remote machine card.';
function rmBody(){const g=id=>{const e=$('rm_'+id);return e?e.value:undefined;};const b={method:RM.m||(grpData.remote||{}).method};
  ['host','user','key','port','dir','aws_profile','aws_region','wake_workspace_id','wake_profile','wake_region'].forEach(k=>{const v=g(k);if(v!==undefined)b[k]=v;});return b;}
function rmWire(){const el=document.querySelector('.rm-card');if(!el)return;
  el.querySelectorAll('[data-rmm]').forEach(b=>b.onclick=()=>{RM.m=b.dataset.rmm;renderConn();});
  if($('rmEdit'))$('rmEdit').onclick=()=>{RM.edit=true;renderConn();};
  if($('rmBack'))$('rmBack').onclick=()=>{RM.edit=false;RM.m=null;renderConn();};
  if($('rmAi'))$('rmAi').onclick=async()=>{const b=$('rmAi');b.disabled=true;b.textContent='Starting\u2026';
    try{const j=await post({action:'worker_request',label:'Remote machine setup',cwd:'app',text:'My request: "Set up the remote machine"\n\n'+RM_AI});
      if(j.ok&&j.name){toast('Started');chatOpen(j.name,j.host||'',{starting:true});}else toast(j.msg||'Could not start');}
    catch(e){toast(''+e);} b.disabled=false;b.textContent='Set it up with Claude';};
  if($('rmTest'))$('rmTest').onclick=async()=>{RM.msg='testing\u2026';$('rmMsg').textContent=RM.msg;const j=await post(Object.assign({action:'remote_test'},RM.edit?rmBody():{}));RM.ok=!!j.ok;RM.msg=j.msg||'';renderConn();};
  if($('rmSave'))$('rmSave').onclick=async()=>{const j=await post(Object.assign({action:'remote_set'},rmBody()));RM.msg=j.msg||'';toast(j.ok?'Saved':(j.msg||'failed'));if(j.ok){RM.m=null;RM.edit=false;loadGroups(true);}else renderConn();};}
/* alias + poll interval per connection, saved on both computers */
function connSettings(c){if(!c.alias)return '';const d=c.defaults||{};
  return '<div class="cn-set"><label>Alias <input id="csA-'+esc(c.id)+'" maxlength="16" value="'+esc(c.alias)+'" title="Short label on chats, badges and Home (default '+esc(d.alias||'')+')"></label>'+
    (d.poll_s?'<label>Check every <input id="csP-'+esc(c.id)+'" type="number" min="5" max="600" value="'+esc(c.poll_s||d.poll_s)+'"> s</label>':'')+
    '<button class="btn sm primary" data-cs="'+esc(c.id)+'">Save</button><button class="btn sm ghost" data-cs="'+esc(c.id)+'" data-reset="1" title="Back to '+esc(d.alias||'')+(d.poll_s?', '+d.poll_s+' s':'')+'">Default</button></div>';}
async function connSave(id,reset){const a=$('csA-'+id),p=$('csP-'+id);
  const body=reset?{action:'conn_set',id,reset:true}:Object.assign({action:'conn_set',id,alias:a?a.value:''},p?{poll_s:+p.value}:{});
  const j=await post(body);toast(j.ok?(j.msg||'saved'):(j.msg||'failed'));
  if(j.ok&&typeof loadGroups==='function'){GRPIX=null;loadGroups(true);}}
function initials(n){return (n||'?').split(/\s+/).filter(Boolean).slice(0,2).map(w=>w[0]).join('').toUpperCase();}
function onOff(on){return '<span class="chip '+(on?'run':'')+'">'+(on?'replies on':'replies off')+'</span>';}
function renderGroups(){
  if(!grpData)return;
  const G=grpData.groups||[];
  $('grpStamp').innerHTML=gxStamp();
  if(!grpSel){
    $('grpView').innerHTML='<p class="desc">A group is a set of people and chat spaces the bot answers, with the rules its workers follow and what they can reach.</p>'+
      '<div class="panel gx-list">'+G.map(g=>'<button class="gx-row" data-g="'+esc(g.id)+'"><span class="gx-av">'+esc(initials(g.name))+'</span>'+
      '<span class="gx-rt"><b>'+esc(g.name)+'</b><small>'+esc(g.platform)+' · '+g.members.length+' people · '+g.spaces.length+' spaces</small></span><span class="gx-chev">›</span></button>').join('')+
      '</div><button class="btn" disabled title="Not available yet">+ New group (coming soon)</button>';
    $('grpView').querySelectorAll('[data-g]').forEach(b=>b.onclick=()=>{grpSel=b.dataset.g;grpTab='people';renderGroups();});
    return;
  }
  const g=G.find(x=>x.id===grpSel); if(!g){grpSel=null;return renderGroups();}
  const tabs=[['people','People &amp; spaces'],['perms','Permissions'],['rules','Rules'],['access','Access']];
  let h='<button class="gx-back" id="gxBack">‹ Groups</button><div class="gx-head"><span class="gx-av big">'+esc(initials(g.name))+'</span><div><h2>'+esc(g.name)+'</h2>'+
    '<small>'+esc(g.platform)+' · '+g.members.length+' people · '+g.spaces.length+' spaces</small></div></div>'+
    '<div class="subtabs gx-tabs" role="tablist">'+tabs.map(t=>'<button role="tab" data-t="'+t[0]+'" aria-selected="'+(grpTab===t[0])+'">'+t[1]+'</button>').join('')+'</div>';
  if(grpTab==='people')h+=gPeople(g); else if(grpTab==='perms')h+=gPerms(g); else if(grpTab==='rules')h+=gRules(g); else h+=gAccess(g);
  $('grpView').innerHTML=h;
  $('gxBack').onclick=()=>{grpSel=null;renderGroups();};
  repWire($('grpView'));
  $('grpView').querySelectorAll('[data-t]').forEach(b=>b.onclick=()=>{grpTab=b.dataset.t;renderGroups();});
  if(grpTab==='perms'){if(!permData||Date.now()-permAt>30000)loadPerms();else permWire();}
}
/* 2026-12-07 Permissions (core/perms.py, one block per workspace): what a worker may do for a
   teammate WITHOUT asking the owner. Off = the worker asks the owner (Needs you) and tells the teammate to wait. */
let permData=null, permAt=0;
async function loadPerms(){
  try{const r=await fetch(api('/api/perms'),{headers:{'X-Dash':'1'}});if(!r.ok)throw new Error('HTTP '+r.status);
    permData=await r.json();permAt=Date.now();}
  catch(e){const el=$('permBox');if(el)el.innerHTML='<div class="cdesc">Could not load: '+esc(''+e)+'</div>';return;}
  if(grpTab==='perms'&&$('permBox'))renderGroups();
}
function permOrg(g){const O=(permData&&permData.orgs)||[];return O.find(o=>o.name===g.name)||O.find(o=>o.id===g.id)||O[0]||null;}
function gPerms(g){
  if(!permData)return '<div id="permBox" class="cdesc">Loading permissions...</div>';
  const o=permOrg(g); if(!o)return '<div id="permBox" class="cdesc">No permissions set up for this group.</div>';
  const SH={nonprod:'Non-prod',nonprod_release:'Non-prod release',prod_read:'Prod read',prod_write:'Prod write',prod_release:'Prod release'};
  const P=o.perms.map(x=>Object.assign({},x,{label:SH[x.id]||x.label,long:x.label})), sw=(on,lab,attrs,aria)=>tsw(on,lab,attrs,false,aria);
  let h='<div id="permBox" data-org="'+esc(o.id)+'"><p class="desc">What a worker may do for each person <b>without asking you</b>. '+
    'Off = the worker asks you (it shows in <b>Waiting for you</b>) and tells them to please wait. Deletes and anything not undoable always come to you. '+
    'Workers read these when an ask starts; the same switches apply to @mentions in group spaces.</p>';
  h+='<div class="panel"><div class="vhead"><h2>Environments</h2></div><div class="slist">'+
    '<div class="srow"><div class="who">Non-prod<small>'+esc((o.envs.nonprod||[]).join(', ')||'not set yet')+'</small></div></div>'+
    '<div class="srow"><div class="who">Prod<small>'+esc((o.envs.prod||[]).join(', ')||'not set yet')+'</small></div></div></div></div>';
  h+='<div class="panel"><div class="vhead"><h2>People</h2><span class="sp"></span><small class="faint">switch = this person only; ↺ = back to the group setting</small></div><div class="slist">';
  const inG=new Set((g.members||[]).map(m=>m.name)), ppl=o.people.filter(p=>inG.has(p.name)||Object.values(p.perms).some(v=>v.src==='own'||(v.on&&v.src!=='default'&&!/^Non-prod/.test(v.src))));
  h+=ppl.map(p=>'<div class="srow pm-row"><span class="gx-av sm">'+esc(initials(p.name))+'</span><div class="who">'+esc(p.name)+
    '<small>'+esc(p.groups.join(', ')||'no permission group')+'</small></div><div class="tsws pm-sw">'+
    P.map(x=>{const v=p.perms[x.id];return '<span class="pm-cell">'+sw(v.on,x.label,'data-pk="person" data-pid="'+esc(p.key)+'" data-pp="'+x.id+'"',p.name+': '+x.label+' ('+x.desc+')')+
      '<small class="pm-src'+(v.src==='own'?' own':'')+'">'+(v.src==='own'?'own <button type="button" class="pm-reset" data-reset="'+esc(p.key)+'" data-pp="'+x.id+'" title="Back to the group setting">↺</button>':v.src==='default'?'default':'via '+esc(v.src))+'</small></span>';}).join('')+
    '</div></div>').join('')+'</div></div>';
  h+='<div class="panel"><div class="vhead"><h2>Permission groups</h2><span class="sp"></span><small class="faint">add people here to give them the group\'s switches</small></div><div class="slist">';
  h+=o.groups.map(gr=>{const out=o.people.filter(p=>!gr.members.some(m=>m.key===p.key));
    return '<div class="srow pm-grp"><div class="who"><b>'+esc(gr.name)+'</b><small>'+esc(gr.about)+'</small>'+
    '<div class="gx-chips pm-mem">'+gr.members.map(m=>'<span class="chip">'+esc(m.name)+' <button type="button" class="pm-x" data-mg="'+esc(gr.id)+'" data-mw="'+esc(m.key)+'" title="Remove '+esc(m.name)+'">×</button></span>').join('')+
    (out.length?'<select class="pm-add" data-mg="'+esc(gr.id)+'" aria-label="Add a person to '+esc(gr.name)+'"><option value="">+ add person</option>'+out.map(p=>'<option value="'+esc(p.key)+'">'+esc(p.name)+'</option>').join('')+'</select>':'')+
    '</div></div><div class="tsws pm-sw">'+P.map(x=>sw(gr.perms[x.id],x.label,'data-pk="group" data-pid="'+esc(gr.id)+'" data-pp="'+x.id+'"',gr.name+': '+x.label)).join('')+'</div></div>';}).join('');
  h+='</div></div>';
  const other=(permData.orgs||[]).filter(x=>x.id!==o.id);
  if(other.length)h+='<p class="cdesc">Same template, other orgs: '+other.map(x=>esc(x.name)+' ('+esc(x.platform)+(x.pending?', '+esc(x.pending):'')+')').join('; ')+'.</p>';
  return h+'</div>';
}
async function permPost(b){
  const box=$('permBox'); b.org=box&&box.dataset.org||'work'; b.action='perm_set';
  try{const j=await actPost(b);toast(j.msg||(j.ok?'saved':'failed'));if(j.ok){permAt=0;await loadPerms();}}
  catch(e){toast(''+e);}
}
function permWire(){
  const box=$('permBox'); if(!box)return;
  box.querySelectorAll('.tsw[data-pk]').forEach(el=>el.onclick=()=>{if(el.disabled)return;el.disabled=true;el.setAttribute('aria-busy','true');
    permPost({kind:el.dataset.pk,id:el.dataset.pid,perm:el.dataset.pp,on:!el.classList.contains('on')});});
  box.querySelectorAll('[data-reset]').forEach(el=>el.onclick=()=>permPost({kind:'reset',id:el.dataset.reset,perm:el.dataset.pp}));
  box.querySelectorAll('.pm-x').forEach(el=>el.onclick=()=>{if(confirm('Remove from this permission group?'))permPost({kind:'member',id:el.dataset.mg,who:el.dataset.mw,on:false});});
  box.querySelectorAll('select.pm-add').forEach(el=>el.onchange=()=>{if(el.value)permPost({kind:'member',id:el.dataset.mg,who:el.value,on:true});});
}
function gPeople(g){
  let h='<div class="panel"><div class="vhead"><h2>People</h2><span class="sp"></span><button type="button" class="btn sm ghost" data-go="replies">All reply switches &gt;</button></div><div class="slist">';
  const R=lastReplies, rp=n=>R&&(R.people||[]).find(x=>x.name===n), rsp=n=>R&&(R.groups||[]).find(x=>x.name===n);
  h+=g.members.map(m=>{const p=rp(m.name);
    if(m.note)return '<div class="srow"><span class="gx-av sm">'+esc(initials(m.name))+'</span><div class="who">'+esc(m.name)+'<small>'+esc(m.note)+'</small></div></div>';
    return '<div class="srow"><span class="gx-av sm">'+esc(initials(m.name))+'</span><div class="who">'+esc(m.name)+
    '<small>'+(m.dm_watched?'DM with you'+(m.sender?' + @mentions in spaces':''):'@mentions in spaces')+'</small></div>'+
    (p?'<div class="tsws">'+(m.dm_watched?tsw(p.dm,'DM','data-kind="dm" data-who="'+esc(p.name)+'"',false,p.name+' DM'):'')+
      tsw(p.group,'Spaces','data-kind="group" data-who="'+esc(p.name)+'"',p.locked,p.name+' @mentions in spaces')+'</div>':
    '<div class="gx-chips">'+(m.dm_watched?'<span class="chip '+(m.dm_reply?'run':'')+'">DM '+(m.dm_reply?'on':'off')+'</span>':'')+
    '<span class="chip '+(m.group_reply?'run':'')+'">Spaces '+(m.group_reply?'on':'off')+'</span></div>')+'</div>';}).join('');
  if(g.id==='work')h+='<div class="srow"><span class="gx-av sm muted">+</span><div class="who">Other teammates<small>anyone else who @mentions you in a space below</small></div>'+
    (R?'<div class="tsws">'+tsw(R.others_group,'Spaces','data-kind="others" data-who="others"',false,'Other teammates')+'</div>':'<div class="gx-chips">'+onOff(g.others_group)+'</div>')+'</div>';
  h+='</div></div>';
  if(g.spaces.length)h+='<div class="panel"><div class="vhead"><h2>Spaces</h2></div><div class="slist">'+g.spaces.map(s=>{if(s.note)return '<div class="srow"><span class="gx-av sm sp">#</span><div class="who">'+esc(s.name)+'<small>'+esc(s.note)+'</small></div></div>';const x=rsp(s.name);return '<div class="srow"><span class="gx-av sm sp">#</span><div class="who">'+esc(s.name)+
    '<small>only messages that @mention you</small></div>'+(x?'<div class="tsws">'+tsw(x.on,'Replies','data-kind="space" data-who="'+esc(x.id)+'"',false,s.name)+'</div>':'<div class="gx-chips">'+onOff(s.reply)+'</div>')+'</div>';}).join('')+'</div></div>';
  h+='<div class="panel"><div class="vhead"><h2>When the bot starts a worker</h2></div><ul class="gx-ul">'+g.triggers.map(t=>'<li>'+esc(t)+'</li>').join('')+'</ul></div>';
  return h;
}
function gRules(g){
  let h='<p class="desc">The instructions every worker in this group gets, exactly as written in chat-orders.py (Chat IDs shown as names; {braces} are filled in per ask).</p>';
  h+=g.rules.map((r,i)=>'<details class="panel gx-rule"'+(i===0?' open':'')+'><summary><b>'+esc(r.title)+'</b><small>'+esc(r.when)+'</small></summary><pre class="gx-pre">'+esc(r.text)+'</pre></details>').join('');
  return h;
}
/* Claude config folders the workers may use, each with its login state (core/claude_login.py) */
function cdirRows(a){return (a.claude.accounts||[]).map(x=>aRow(x.live?'✅':'⛔','Claude folder '+esc(x.slot),'<code>'+esc(x.dir||'')+'</code> '+
  (x.live?'<span class="chip run">logged in</span>':'<span class="chip bad">NOT logged in</span>'),
  x.live?esc(x.how||''):'run <code>'+(x.dir?'CLAUDE_CONFIG_DIR='+esc(x.dir)+' ':'')+'claude</code> and /login, or set the right folder in config/owner.json (claude_config_dirs). Workers do not start until it is logged in.')).join('');}
function aRow(ic,title,val,sub,attr){return '<div class="gx-ar"'+(attr||'')+'><span class="gx-ai">'+ic+'</span><div class="gx-at"><div class="gx-ak">'+title+'</div><div class="gx-av2">'+val+'</div>'+(sub?'<small>'+sub+'</small>':'')+'</div></div>';}
function gAccess(g){
  const a=g.access; if(a.scope)return gAccessScoped(g); let h='';
  h+='<div class="gx-call warn"><b>What a worker can reach</b><p>'+esc(a.summary)+'</p></div>';
  const cl=a.claude.accounts.find(x=>x.slot===a.claude.used);
  h+='<div class="panel"><div class="sub-h">How a worker starts</div>'+
    aRow('📁','Start folder','<code>'+esc(a.start_folder)+'</code>','where it opens; it can still go anywhere')+
    aRow('🔓','Permissions',esc(a.permission_mode))+
    aRow('🤖','Claude account',cl?'account '+esc(cl.slot)+(cl.login?' · '+esc(cl.login):''):'none logged in','tries accounts '+esc((a.claude.order||[]).join(', then '))+'; runs as '+esc(a.runs_as),' data-login="claude"')+cdirRows(a)+'</div>';
  h+='<div class="panel"><div class="sub-h">Repos and folders</div>'+
    aRow('📦',(a.repos.label||'Repos')+' in '+esc(a.repos.root),'<div class="gx-tags">'+a.repos.main.map(r=>'<span class="gx-tag">'+esc(r)+'</span>').join('')+'</div>',
      a.repos.copies?'plus '+a.repos.copies+' worktrees and extra copies':'')+
    ((a.other_folders||[]).length?aRow('🗂️',esc(a.other_label||'Other folders'),'<div class="gx-lines">'+a.other_folders.map(f=>'<div><code>'+esc(f.path)+'</code> <small>'+esc(f.what)+'</small></div>').join('')+'</div>',
      a.other_note!==undefined?a.other_note:'and the rest of your home folder'):'')+'</div>';
  h+='<div class="panel"><div class="sub-h">Cloud</div>'+a.aws.map(o=>{const k=o.key||o.login, P=typeof hxPeerOn==='function'&&hxPeerOn()&&HX.pg&&HX.pg.groups?(((HX.pg.groups[0]||{}).access||{}).aws||[]).find(x=>(x.key||x.login)===k):null;
      const st=P?'<b>'+esc((hxS()||{}).active)+' (active, the bots use this):</b> '+esc(P.state)+'<br>this '+HOST+' (standby): '+esc(o.state):esc(o.state);
      return aRow('☁️','AWS: '+esc(o.org),esc(o.what)+' <small>('+o.accounts+' account'+(o.accounts===1?'':'s')+')</small>',st,' data-login="'+esc(k)+'"');}).join('')+
    (a.aws_static_profiles?aRow('🔑','AWS static keys',a.aws_static_profiles+' saved key profiles','in ~/.aws/credentials (some may be expired)'):'')+
    (a.gcloud?aRow('🌐','Google Cloud',esc(a.gcloud),'gcloud on this computer (your personal sites)'):'')+'</div>';
  h+='<div class="panel"><div class="sub-h">GitHub and chat</div>'+
    aRow('🐙','GitHub',a.github.map(x=>esc(x.name)+(x.active?' <span class="chip run">active</span>':'')).join(', ')||'none','a worker can switch accounts (gh auth switch)')+
    aRow('💬','Google Chat',esc(a.chat))+aRow('✈️','Telegram',esc(a.telegram))+'</div>';
  const lim=k=>a.limits.filter(l=>l.kind===k).map(l=>'<li>'+esc(l.text)+' <span class="chip">'+esc(l.source)+'</span>'+(l.found?'':' <span class="chip bad">not found in the rule text any more</span>')+'</li>').join('');
  h+='<div class="panel"><div class="sub-h">Approvals needed (asks you first)</div><ul class="gx-ul">'+lim('approval')+'</ul>'+
    '<div class="sub-h">Other limits in the rules</div><ul class="gx-ul">'+lim('rule')+'</ul>'+
    '<div class="gx-call"><b>Honest note</b><p>'+esc(a.note)+'</p></div>'+
    (a.fast_path?'<div class="gx-call"><b>Fast path (urgent deploys)</b><p>'+esc(a.fast_path)+'</p></div>':'')+
    (a.conflicts||[]).map(c=>'<div class="gx-call warn"><b>Rules that disagree</b><p>'+esc(c)+'</p></div>').join('')+'</div>';
  return h;
}
/* 2026-12-07: scoped access = what the workspace rule allows, and what it puts off limits */
function gAccessScoped(g){
  const a=g.access, sc=a.scope; let h='';
  h+='<div class="gx-call"><b>What a worker in this workspace may use</b><p>'+esc(sc.summary)+'</p></div>';
  const cl=a.claude.accounts.find(x=>x.slot===a.claude.used);
  h+='<div class="panel"><div class="sub-h">How a worker starts</div>'+
    aRow('📁','Start folder','<code>'+esc(a.start_folder)+'</code>')+
    aRow('🤖','Claude account',cl?'account '+esc(cl.slot)+(cl.login?' · '+esc(cl.login):''):'none logged in','tries accounts '+esc((a.claude.order||[]).join(', then ')),' data-login="claude"')+cdirRows(a)+'</div>';
  const aws=a.aws.filter(o=>sc.allowed_aws.includes(o.key||o.login));
  h+='<div class="panel"><div class="sub-h">Allowed</div>'+
    aRow('📦',(a.repos.label||'Repos')+' in '+esc(a.repos.root),'<div class="gx-tags">'+a.repos.main.map(r=>'<span class="gx-tag">'+esc(r)+'</span>').join('')+'</div>','new repos of the allowed orgs may be cloned here')+
    aws.map(o=>aRow('☁️','AWS: '+esc(o.org),esc(o.what)+' <small>('+o.accounts+' account'+(o.accounts===1?'':'s')+')</small>',esc(o.state),' data-login="'+esc(o.key||o.login)+'"')).join('')+
    aRow('🐙','GitHub',esc(sc.allowed_github.join(', ')),'allowed GitHub orgs')+
    aRow('💬','Google Chat',esc(a.chat))+aRow('✈️','Telegram',esc(a.telegram))+'</div>';
  h+='<div class="panel gx-deny"><div class="sub-h">Off limits (hard rule)</div>'+
    sc.denied.map(d=>aRow('⛔',esc(d[0]),'<small>'+esc(d[1])+'</small>')).join('')+
    '<div class="gx-call warn"><b>Honest note</b><p>'+esc(sc.honest)+'</p></div></div>';
  const lim=k=>a.limits.filter(l=>l.kind===k).map(l=>'<li>'+esc(l.text)+(l.found?'':' <span class="chip bad">not found in the rule text any more</span>')+'</li>').join('');
  h+='<div class="panel"><div class="sub-h">Asks you first</div><ul class="gx-ul">'+lim('approval')+
    '<li>Prod reads, writes and releases: per person, see the Permissions tab</li></ul>'+
    '<div class="sub-h">Other rules</div><ul class="gx-ul">'+lim('rule')+'</ul></div>';
  return h;
}
"""

GROUPS_CSS = r"""
.rm-m{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px}
.rm-help{font-size:13px;line-height:1.5;background:color-mix(in srgb,var(--accent) 7%,transparent);border-radius:8px;padding:8px 12px;margin-bottom:10px}
.rm-help ol{margin:4px 0 0 18px;padding:0}.rm-help code{font-size:12px}
.rm-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:8px 12px}
.rm-f{display:flex;flex-direction:column;gap:3px;font-size:12px;color:var(--muted)}
.rm-f input{font:inherit;font-size:13px;padding:5px 8px;border-radius:6px;border:1px solid var(--border);background:var(--surface);color:var(--text)}
.rm-wake{margin-top:10px;font-size:13px}.rm-wake summary{cursor:pointer;margin-bottom:6px}
.rm-act{display:flex;gap:8px;align-items:center;margin-top:10px;flex-wrap:wrap}
.rm-card{grid-column:1/-1}
.cn-set{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;padding:10px 0 2px;border-top:1px solid var(--border);margin-top:8px;font-size:13px}
.cn-set input{font:inherit;padding:3px 7px;border-radius:6px;border:1px solid var(--border);background:var(--surface);color:var(--text);width:9em;margin-left:4px}
.cn-set input[type=number]{width:5em}
/* 2026-12-07: client-workspace chats carry a blue label */
.gchat-ic.grp.g-client{background:rgba(56,139,253,.14)!important;color:#3d8bfd!important;border-color:rgba(56,139,253,.45)!important}
.gchat-ic.grp.g-client b{color:#3d8bfd!important}
.gx-deny .gx-ar{opacity:.72}.gx-deny .gx-ak::after{content:" \00b7 off limits";color:var(--danger);font-weight:700}
/* ===== Connections + Groups (2026-12-05) ===== */
.cn-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:14px;align-items:start}
.cn-card{margin:0;display:flex;flex-direction:column;gap:10px}
.cn-card.soon{background:var(--surface-2)}
.cn-h{display:flex;align-items:center;gap:12px}
.cn-ic{width:44px;height:44px;flex:0 0 44px;border-radius:12px;background:var(--surface-2);border:1px solid var(--border);display:grid;place-items:center}
.cn-card.soon .cn-ic{background:var(--surface)}
.cn-ic svg{width:26px;height:26px}
.cn-t{flex:1;min-width:0;display:flex;flex-direction:column}
.cn-t b{font-size:15.5px;font-weight:700}
.cn-t small,.gx-kv small,.gx-ar small,.gx-head small,.gx-rt small{color:var(--faint);font-size:12px}
.cn-b{display:flex;flex-direction:column;gap:2px}
.cn-f{display:flex;justify-content:flex-end;border-top:1px solid var(--border);padding-top:10px}
.gx-kv{display:flex;gap:12px;padding:5px 0;font-size:13.5px;border-bottom:1px dashed var(--border)}
.gx-kv:last-of-type{border-bottom:0}
.gx-kv span{flex:0 0 108px;color:var(--faint)}
.gx-kv b{font-weight:550;min-width:0;overflow-wrap:break-word}
.gx-li{font-size:13.5px;color:var(--muted);padding:3px 0}
.gx-sub{font-size:11px;font-weight:650;letter-spacing:.06em;text-transform:uppercase;color:var(--faint);margin:8px 0 2px}
.gx-tags{display:flex;flex-wrap:wrap;gap:6px}
.gx-tag{font-size:12px;font-weight:600;padding:2px 9px;border-radius:99px;background:var(--surface-2);border:1px solid var(--border);color:var(--muted);font-family:var(--mono)}
.gx-stamp{margin-top:12px}
.gx-list{padding:6px;margin:0 0 14px}
.gx-row{display:flex;align-items:center;gap:12px;width:100%;border:0;background:none;padding:10px;border-radius:var(--r);cursor:pointer;text-align:left;min-height:60px}
.gx-row:hover{background:var(--surface-2)}
.gx-rt{flex:1;display:flex;flex-direction:column;min-width:0}
.gx-rt b{font-size:15px}
.gx-chev{font-size:22px;color:var(--faint)}
.gx-av{width:42px;height:42px;flex:0 0 42px;border-radius:12px;background:var(--brand-grad);color:#fff;display:grid;place-items:center;font-weight:750;font-size:15px}
.gx-av.big{width:52px;height:52px;flex-basis:52px;font-size:18px;border-radius:14px}
.gx-av.sm{width:34px;height:34px;flex-basis:34px;border-radius:50%;font-size:12.5px;background:var(--accent-weak);color:var(--accent)}
.gx-av.sm.muted,.gx-av.sm.sp{background:var(--surface-2);color:var(--faint);border:1px solid var(--border)}
.gx-back{border:0;background:none;color:var(--accent);font-weight:650;padding:6px 0;cursor:pointer;min-height:40px}
.gx-head{display:flex;align-items:center;gap:14px;margin:4px 0 14px}
.gx-head h2{margin:0;font-size:20px;font-weight:750}
.gx-tabs{margin-bottom:16px}
.gx-chips{display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end}
.gx-ul{margin:4px 0 8px;padding-left:20px;display:flex;flex-direction:column;gap:6px;font-size:13.5px}
.gx-ul .chip{vertical-align:1px}
.gx-rule{padding:0}
.gx-rule>summary{cursor:pointer;padding:14px 16px;display:flex;flex-direction:column;gap:2px;list-style:none}
.gx-rule>summary::-webkit-details-marker{display:none}
.gx-rule>summary b:before{content:"▸ ";color:var(--faint)}
.gx-rule[open]>summary b:before{content:"▾ "}
.gx-rule>summary small{color:var(--faint);font-size:12px;padding-left:16px}
.gx-pre{margin:0;padding:14px 16px 16px;border-top:1px solid var(--border);white-space:pre-wrap;overflow-wrap:anywhere;font:13.5px/1.6 var(--font);color:var(--text);
  background:var(--surface-2);border-radius:0 0 var(--r-lg) var(--r-lg);max-height:70vh;overflow:auto}
.gx-ar{display:flex;gap:12px;padding:10px 0;border-bottom:1px solid var(--border)}
.gx-ar:last-child{border-bottom:0}
.gx-ai{width:32px;height:32px;flex:0 0 32px;border-radius:9px;background:var(--surface-2);display:grid;place-items:center;font-size:16px}
.gx-at{flex:1;min-width:0}
.gx-ak{font-size:12px;font-weight:650;color:var(--faint)}
.gx-av2{font-size:14px;font-weight:550;overflow-wrap:anywhere}
.gx-av2 code,.gx-lines code{font:12.5px var(--mono);background:var(--surface-2);border:1px solid var(--border);border-radius:6px;padding:1px 6px}
.gx-lines{display:flex;flex-direction:column;gap:4px;margin-top:2px}
.gx-lines small{color:var(--faint)}
.gchat-ic.grp{margin:0 0 0 6px;flex:none;height:18px}
.rc-top .gchat-ic.grp{margin:0 2px 0 0}
.chp-s .gchat-ic.grp,.thr-meta .gchat-ic.grp{margin:0}
.gx-call{border:1px solid var(--border);background:var(--surface-2);border-radius:var(--r);padding:12px 14px;margin:12px 0}
.gx-call.warn{background:var(--warn-weak);border-color:color-mix(in srgb,var(--warn) 30%,transparent)}
.gx-call b{font-size:13.5px}
.gx-call p{margin:4px 0 0;font-size:13.5px;color:var(--muted)}
.gx-call.warn b{color:var(--warn)}
#grpView>.gx-call.warn,#grpView>div>.gx-call.warn:first-child{margin-top:0}
@media (max-width:759px){
  .cn-grid{grid-template-columns:1fr}
  .gx-kv span{flex-basis:92px}
  .gx-row{min-height:64px}
  .gx-rule>summary{min-height:56px}
}
"""
