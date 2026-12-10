"""Eye-friendly themes (2026-12-07).

Themes (localStorage 'theme', per device):
  dimmed  Soft dark grey in the style of GitHub Dark Dimmed: no glow, no scanlines, no corner brackets,
          one calm blue accent, green / amber / red only for status, sans for prose, mono only for code and ids.
  light   warm off-white for daytime, same structure and the same single accent (darker).
  neon    the dark terminal skin (neon.py) exactly as before.
  auto    DEFAULT (2026-12-10). light from 07:00 to 18:00 on this device's clock, dimmed otherwise.
Old stored values: '' and 'dark' -> auto (2026-12-10; was dimmed), 'light' stays light. Every browser is moved to auto once (thAutoV1).

Home (2026-12-10): light when the effective theme is light (home.py light layer), otherwise neon exactly as before.

How: <html> gets ONE class th-dimmed | th-light | th-neon (the effective theme) and data-theme dark | light (so the
older layers pick their dark / light base). The neon skin sits in its own <style id="skNeon"> (ui.page splits neon.CSS
at NEON_TAIL_MARK; the tail = bot names + bot groups always applies) and is switched off with media="not all" unless
the effective theme is neon, so nothing of it has to be overridden rule by rule. This layer is loaded last and every
rule in it is scoped to .th-dimmed / .th-light, so neon and Home are untouched.

HEAD_JS runs in <head> right after the styles (no flash of the wrong theme); JS replaces the old theme block in ui.py.
Multiview panes are the same page in iframes: they run the same code and follow the 'storage' event.
"""

NEON_TAIL_MARK = "/* ===== 2026-12-07 friendly bot names"

HEAD_JS = r"""
(function(){var D=document.documentElement,W=window;
W.thNorm=function(v){return v==='light'||v==='neon'||v==='auto'||v==='dimmed'?v:'auto';};
/* 2026-12-10: Auto is the default (light by day, neon Home / dimmed pages at night); one-time move to Auto */
try{if(!localStorage.getItem('thAutoV1')){localStorage.setItem('thAutoV1','1');localStorage.setItem('theme','auto');}}catch(e){}
W.thEff=function(v,home){v=W.thNorm(v);if(v==='auto'){var h=new Date().getHours();v=h>=7&&h<18?'light':'dimmed';}if(home)return v==='light'?'light':'neon';return v;};
W.thSet=function(v,home){var e=W.thEff(v,home);if(D.getAttribute('data-th')===e)return e;
  D.classList.remove('th-dimmed','th-light','th-neon');D.classList.add('th-'+e);D.setAttribute('data-th',e);
  D.setAttribute('data-theme',e==='light'?'light':'dark');
  var n=document.getElementById('skNeon');if(n)n.media=e==='neon'?'all':'not all';return e;};
var v='';try{v=localStorage.getItem('theme')||'';}catch(e){}
var pane=/[?&]pane=/.test(location.search),h=(location.hash||'#home').slice(1).split('/')[0];
W.thSet(v,!pane&&(h==='home'||h===''));})();
"""

JS = r"""/* theme (2026-12-07, themes.py): auto (default, light 07:00-18:00, else dimmed) | light | neon | dimmed. Home: light if light, else neon. */
const TH_ORDER=['auto','light','neon','dimmed'], TH_NAME={dimmed:'Dimmed',light:'Light',neon:'Neon',auto:'Auto (light by day, dark at night) · default'};
let theme='auto';try{theme=thNorm(localStorage.getItem('theme')||'');}catch(e){}
function thUi(){const b=$('themeBtn');if(b)b.title='Theme: '+TH_NAME[theme]+' (click to change)';
  document.querySelectorAll('#thOpts input').forEach(i=>i.checked=i.value===theme);}
function applyTheme(){let home=false;try{home=!PANE&&sec==='home';}catch(e){} thSet(theme,home);thUi();}
function setTheme(v){theme=thNorm(v);try{localStorage.setItem('theme',theme);}catch(e){}applyTheme();
  let home=false;try{home=sec==='home';}catch(e){} toast('Theme: '+TH_NAME[theme]+(home&&thEff(theme,false)!=='light'?' (Home: dark terminal)':''));}
thUi();
$('themeBtn').onclick=()=>setTheme(TH_ORDER[(TH_ORDER.indexOf(theme)+1)%TH_ORDER.length]);
if($('thOpts'))$('thOpts').addEventListener('change',e=>{if(e.target&&e.target.name==='thm')setTheme(e.target.value);});
addEventListener('storage',e=>{if(e.key==='theme'){theme=thNorm(e.newValue||'');applyTheme();}});
setInterval(()=>{if(theme==='auto')applyTheme();},60000);
document.addEventListener('visibilitychange',()=>{if(theme==='auto'&&document.visibilityState==='visible')applyTheme();});"""

# T = both calm themes; D = dimmed only; L = light only (expanded below, keeps the CSS readable)
_CSS = r"""
/* ===================== tokens: dimmed ===================== */
D{
  --bg:#22272e;--surface:#2d333b;--surface-2:#323941;--surface-3:#373e47;--border:#3d444d;--border-strong:#444c56;
  --text:#adbac7;--muted:#9eabb8;--faint:#909dab;--th-strong:#c5d1de;
  --accent:#6cb0f7;--accent-hover:#84bdf9;--accent-weak:rgba(83,155,245,.13);--accent-ring:rgba(83,155,245,.30);--accent-line:#539bf5;
  --accent-fill:#2f5f9f;--accent-fill-h:#366bb0;--accent-fill-t:#dbe7f5;
  --run:#6bc46d;--run-weak:rgba(87,171,90,.14);--stop:#909dab;--stop-weak:rgba(144,157,171,.12);
  --warn:#daaa3f;--warn-weak:rgba(198,144,38,.15);--danger:#f5786f;--danger-weak:rgba(229,83,75,.14);
  --shadow:none;--shadow-md:0 1px 2px rgba(0,0,0,.18);--shadow-lg:0 12px 32px -10px rgba(0,0,0,.5);
  --p-owner:#6cb0f7;--p-claude:#b69ae6;--p-team:#5fb3a8;--p-bot:#d1a04a;--p-sys:#909dab;
  --bub-me:#2e4a6b;--bub-me-t:#cdd9e5;--bub-me-m:#a9bbcd;--bub:#2d333b;--chp-bg:#22272e;
  --dot-needs:#c69026;--dot-work:#57ab5a;--dot-idle:#768390;--dot-end:#545d68;
  --st-work-bg:rgba(87,171,90,.15);--st-work:#6bc46d;--st-needs-bg:rgba(198,144,38,.17);--st-needs:#daaa3f;
  --nx-head:transparent;--nx-head-t:#909dab;--nx-glow:none;--nx-c:#6cb0f7;--nx-i:#b69ae6;--nx-term-bg:#1c2128;--nx-term-t:#adbac7;
  --g-work:#6bc46d;--g-work-w:rgba(87,171,90,.09);--g-client:#daaa3f;--g-client-w:rgba(198,144,38,.09);--g-core:#909dab;--g-core-w:rgba(144,157,171,.06);
  --th-rail:#1c2128;--th-list:#262c33;--th-code-bg:#1c2128;--th-code-t:#adbac7;--th-scrim:rgba(18,21,26,.6);
  color-scheme:dark}
/* ===================== tokens: light (warm, soft) ===================== */
L{
  --bg:#f6f5f1;--surface:#ffffff;--surface-2:#efeee9;--surface-3:#e6e4dd;--border:#dddbd3;--border-strong:#c6c3b9;
  --text:#2b2b2b;--muted:#5f6368;--faint:#666a70;--th-strong:#1f1f1f;
  --accent:#2a5d9f;--accent-hover:#234f88;--accent-weak:#e4ecf6;--accent-ring:rgba(42,93,159,.26);--accent-line:#2a5d9f;
  --accent-fill:#2a5d9f;--accent-fill-h:#234f88;--accent-fill-t:#ffffff;
  --run:#2d7a36;--run-weak:#e3f0e3;--stop:#666a70;--stop-weak:#ecebe6;
  --warn:#7a4f00;--warn-weak:#f6ecd6;--danger:#a8322b;--danger-weak:#f8e4e2;
  --shadow:0 1px 2px rgba(60,55,40,.06);--shadow-md:0 1px 2px rgba(60,55,40,.07),0 4px 14px -8px rgba(60,55,40,.18);--shadow-lg:0 14px 36px -12px rgba(60,55,40,.3);
  --p-owner:#2a5d9f;--p-claude:#6b3fa0;--p-team:#0f6b60;--p-bot:#7a4f00;--p-sys:#666a70;
  --bub-me:#dfe8f3;--bub-me-t:#1f2a37;--bub-me-m:#4f5b68;--bub:#ffffff;--chp-bg:#f6f5f1;
  --dot-needs:#c48a14;--dot-work:#3d9a47;--dot-idle:#a5a39a;--dot-end:#cfcdc4;
  --st-work-bg:#e3f0e3;--st-work:#1f6b2a;--st-needs-bg:#f6ecd6;--st-needs:#7a4f00;
  --nx-head:transparent;--nx-head-t:#666a70;--nx-glow:none;--nx-c:#2a5d9f;--nx-i:#6b3fa0;--nx-term-bg:#efeee9;--nx-term-t:#2b2b2b;
  --g-work:#2d7a36;--g-work-w:#eef5ee;--g-client:#7a4f00;--g-client-w:#f8f1e1;--g-core:#5f6368;--g-core-w:#f1f0ec;
  --th-rail:#efeee9;--th-list:#fbfaf7;--th-code-bg:#efeee9;--th-code-t:#2b2b2b;--th-scrim:rgba(60,55,40,.32);
  color-scheme:light}

/* ===================== type: sans for everything people read; mono only for code and ids ===================== */
T{--code:ui-monospace,"JetBrains Mono","Cascadia Code",SFMono-Regular,Menlo,Consolas,"DejaVu Sans Mono","Liberation Mono",monospace;--mono:var(--font)}
T :is(code,pre,kbd,samp,.bn-id,pre.log,.md .path,.bb-b .path,button.tag.ord,.tag.ord,.gx-pre code){font-family:var(--code)!important}
T *,T *::before,T *::after{text-shadow:none!important}
T body{background:var(--bg);color:var(--text)}
T ::selection{background:color-mix(in srgb,var(--accent-line) 32%,transparent)}
T :focus-visible{outline-color:var(--accent-line)}
T a{color:var(--accent)}
T :is(h1,h2,h3,.rc-name,.chp-t,.thr-topic,.cn-t,table.bots .nm,.bn .bn-l,.srow .who,b,strong){color:var(--th-strong)}
T .bb.me .bb-b :is(b,strong,h1,h2,h3){color:inherit}
T :is(.cl-h h1,.pg h1,.pg-h h1,.mv-t,.mv-pk-h h2,.cv-empty h2){font-family:var(--font);letter-spacing:-.01em;text-transform:none}
T :is(.mv-t,.mv-pk-h h2,.cv-empty h2,.cl-h h1,.pg h1)::before,T :is(.cv-empty h2,.cl-h h1,.pg h1)::after{content:none!important}

/* ===================== layout surfaces ===================== */
T .rail{background:var(--th-rail);border-right:1px solid var(--border)}
T .rail .rb{color:var(--faint)}
T .rail .rb.on,T .rail .rb:hover,T .rb.mvon{color:var(--accent);background:var(--accent-weak)}
T .rail .rb.on::before{background:var(--accent-line)!important;box-shadow:none!important}
T .rlogo,T .rlogo:hover{box-shadow:none}
T .cl{background:var(--th-list);border-right:1px solid var(--border)}
T :is(.cvp,.chp,.chp-body){background:var(--chp-bg)}
T :is(.chp-h,.chp-f){background:var(--surface)!important;box-shadow:none!important;backdrop-filter:none!important;-webkit-backdrop-filter:none!important}
T .chp-h{border-bottom:1px solid var(--border)!important}
T .chp-f{border-top:1px solid var(--border)!important}
T .tabs{background:var(--surface)!important;border-top:1px solid var(--border)!important}
T .tabs button.on{color:var(--accent)!important}
T .brandbar{background:var(--surface)}

/* ===================== chat list ===================== */
T .cl-search{border:1px solid var(--border);background:var(--surface-2)!important;box-shadow:none}
T .cl-search:focus-within{border-color:var(--accent-line);box-shadow:0 0 0 3px var(--accent-ring)}
T .rc{border:1px solid transparent;border-radius:8px}
T .rc:hover{background:var(--surface-2)!important}
T .rc.sel{background:var(--accent-weak)!important;box-shadow:inset 3px 0 0 var(--accent-line)}
T .rc-name{font-weight:600}
T .rc-pv{color:var(--faint);line-height:1.5}
T .rc-pv b{color:var(--muted)}
T .rc-av,T .chp-av,T .bb-av{box-shadow:none!important;filter:saturate(.62)}
D :is(.rc-av,.chp-av,.bb-av){filter:saturate(.55) brightness(.92)}
T .rc-dot{border-color:var(--th-list)}
T .rc-dot::after,T .sdot::after,T .pill .dot::after{content:none!important;animation:none!important}
T .cl-div{color:var(--faint)!important;font-weight:600;letter-spacing:.04em}
T .cl-div.needs{color:var(--warn)!important}
T :is(.rc-cnt,.rc-act,.chp-jump){background:var(--accent-fill);color:var(--accent-fill-t)}
T .badge.red:not(.zero){box-shadow:none}

/* ===================== pills / chips: tinted background + coloured text, never solid ===================== */
T :is(.pill,.pill-st,.chip,.act-st,.tag){box-shadow:none!important;font-weight:600;letter-spacing:0}
T .pill-st.work,T .pill.run,T .chip.run{background:var(--st-work-bg)!important;color:var(--st-work)!important}
T .pill-st.needs{background:var(--st-needs-bg)!important;color:var(--st-needs)!important}
T .pv-st.work{color:var(--st-work)}T .pv-st.needs{color:var(--st-needs)}
T .gchat-ic{background:var(--run-weak)}T .gchat-ic b{color:var(--run)}
T .pv-st{font-weight:500}
T .gchat-ic svg{filter:saturate(.55)}
T .gchat-ic.grp.g-client{background:var(--accent-weak)!important;color:var(--accent)!important;border-color:color-mix(in srgb,var(--accent-line) 40%,transparent)!important}
T .gchat-ic.grp.g-client b{color:var(--accent)!important}
T .hchip{border-color:var(--border-strong);color:var(--faint)}
T .hchip.run{border-color:color-mix(in srgb,var(--run) 45%,transparent);color:var(--run)}
T .hchip.bad{border-color:color-mix(in srgb,var(--danger) 50%,transparent);color:var(--danger)}
T .bconn span{color:var(--faint)}
T .bgrp{background:var(--surface);border-left-width:3px}
T .bgrp-n{letter-spacing:.05em}
T .mv-pk-l .mv-k.t{color:var(--nx-i);border-color:color-mix(in srgb,var(--nx-i) 45%,transparent)}

/* ===================== conversation: bubbles ===================== */
T .bb-b{background:var(--bub);color:var(--text);border:1px solid var(--border);box-shadow:none!important;font-family:var(--font);line-height:1.5}
T .bb.me .bb-b{background:var(--bub-me)!important;color:var(--bub-me-t)!important;border-color:transparent;box-shadow:none!important}
T .bb.me .bb-n,T .bb.me .bb-n .tm{color:var(--faint)}
T :is(.bb.claude,.bb.team,.bb.bot,.bb.gchat) .bb-b{border-left-width:2px}
T .bb.gchat .bb-b{border-left-color:var(--run)}
T .bb-b :is(pre,code),T .md :is(pre,code,.path){background:var(--th-code-bg);color:var(--th-code-t);border:1px solid var(--border)}
T .bb-b pre code,T .md pre code{border:0;background:none}
D .bb.me :is(.bb-b,.md) :is(pre,code,.path){background:rgba(18,24,32,.38)!important;color:inherit;border-color:rgba(205,217,229,.12)!important}
L .bb.me :is(.bb-b,.md) :is(pre,code,.path){background:rgba(255,255,255,.62)!important;color:inherit;border-color:rgba(31,42,55,.12)!important}
T .bb .tq{border-left-color:var(--accent-line);background:var(--accent-weak)}
T .sysrow summary,T .sysrow .st{background:var(--surface-2);border-color:var(--border)!important;color:var(--faint)}
T :is(.chp-row,.thr-r) textarea{font-family:var(--font);background:var(--surface-2);color:var(--text);border-color:var(--border-strong)}
T :is(.chp-row,.thr-r) textarea:focus{border-color:var(--accent-line)!important;box-shadow:0 0 0 3px var(--accent-ring)!important}
T :is(.chp-send,.thr-send){background:var(--accent-fill);color:var(--accent-fill-t);box-shadow:none!important}
T :is(.chp-send,.thr-send):hover:not(:disabled){background:var(--accent-fill-h)!important}
T :is(.thr-send,.chp-send).chat{box-shadow:none!important;color:var(--bg)}
L :is(.thr-send,.chp-send).chat{color:#fff}
T .needrow{border:1px solid color-mix(in srgb,var(--dot-needs) 45%,transparent);border-left:3px solid var(--dot-needs);background:var(--warn-weak);box-shadow:none}
T .needrow .nh{font-family:var(--font);color:var(--warn)}

/* ===================== cards and panels: flat, one border, no brackets ===================== */
T :is(.panel,.tile,.cv,.cn-card,.metric,.nt-more,.thr){background:var(--surface)!important;border:1px solid var(--border)!important;border-radius:10px!important;box-shadow:var(--shadow)!important}
T .metric{background:var(--surface-2)!important}
T .thr.needs{border-color:color-mix(in srgb,var(--dot-needs) 55%,var(--border))!important;box-shadow:none!important}
T .thr-h,T .thr-r{background:transparent!important}
T :is(.desc,.cdesc,table.bots .ds){color:var(--muted);line-height:1.5}
T .tile .v,T .metric .mv,T .lease-big{color:var(--th-strong)}
T .meter{background:var(--surface-3)!important}
T .meter i{background:var(--dot-work)!important;box-shadow:none}
T .meter.warn i{background:var(--dot-needs)!important}T .meter.hot i{background:var(--danger)!important}
T .sdot.run{background:var(--dot-work)!important;box-shadow:none!important}
T .sdot.bad{background:var(--danger)!important;box-shadow:none!important}
T table.bots tbody tr:hover{background:var(--surface-2)}
T pre.log{background:var(--th-code-bg)!important;color:var(--th-code-t)!important;border:1px solid var(--border)!important;border-radius:8px!important;
  font:12.5px/1.55 var(--code)!important;padding:12px 14px!important;box-shadow:none!important}
T pre.log::after{content:none}
T .gx-pre{background:var(--surface-2);color:var(--text)}
T #newtask textarea{font-family:var(--font)!important;font-size:14.5px!important;line-height:1.5;background:var(--surface-2)!important;color:var(--text)!important;border:1px solid var(--border-strong)!important}
T #newtask textarea::placeholder,T textarea::placeholder,T input::placeholder{color:var(--faint);opacity:1}
T .toast{background:var(--surface-3)!important;color:var(--th-strong)!important;border:1px solid var(--border-strong)!important;box-shadow:var(--shadow-lg)!important;font-family:var(--font)}
T .subtabs button[aria-selected=true]{color:var(--accent)!important;border-bottom-color:var(--accent-line)!important}
T .kopts label{line-height:1.5}
T .kopts input{accent-color:var(--accent-line)}

/* ===================== buttons (ui2 system, without the glow) ===================== */
T :is(.btn,.thr-more,.rp-x,.rc-clr,.nd-form button,.chp-dlg button,.sess-chats button,.gx-back,button.tag.ord,.tsw,.sw,.lchips button,.cl-chips button){box-shadow:none!important}
T :is(.btn,.thr-more,.rp-x,.nd-form button,.chp-dlg button,.sess-chats button,.gx-back){letter-spacing:0}
T .btn:not(.primary):not(.danger):not(.warn):not(.ghost):hover:not(:disabled),T :is(.thr-more,.rp-x,.chp-dlg button,.sess-chats button,.gx-back):hover{
  border-color:var(--accent-line);color:var(--accent);background:var(--surface-3)}
T .btn.primary,T .nd-form button.send{background:var(--accent-fill)!important;border-color:var(--accent-fill)!important;color:var(--accent-fill-t)!important;font-weight:600!important}
T .btn.primary:hover:not(:disabled),T .nd-form button.send:hover:not(:disabled){background:var(--accent-fill-h)!important;border-color:var(--accent-fill-h)!important;color:var(--accent-fill-t)!important}
T :is(.chp-tgt,.thr-tg) button[aria-checked=true]{box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--accent-line) 55%,transparent)!important}
T :is(.chp-tgt,.thr-tg) button.chat[aria-checked=true]{box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--p-team) 55%,transparent)!important}
T .cl-chips button[aria-selected=true],T .lchips button.on{border-color:color-mix(in srgb,var(--accent-line) 60%,transparent)!important}
T .tsw .tk::after{background:#cdd3da}
T .tsw.on .tk{background:var(--dot-work)}
L .tsw .tk::after{background:#fff}

/* ===================== multiview ===================== */
T .mvw{background:var(--bg)}
T .mv-bar{background:var(--surface)}
T .mv-pane{border-color:var(--border);background:var(--chp-bg)}
T .mv-pane.on{border-color:var(--accent-line)}
T .mv-pick{background:var(--th-scrim)}
T .mv-pk{border-color:var(--border-strong);box-shadow:var(--shadow-lg)}
T #mvPX:hover{color:var(--danger)}
T body.pane .bb-b{line-height:1.5}
"""


def _expand(css):
    return (css.replace("\nT ", "\n:root:is(.th-dimmed,.th-light) ").replace("}T ", "}:root:is(.th-dimmed,.th-light) ").replace(",T ", ",:root:is(.th-dimmed,.th-light) ")
            .replace("\nT{", "\n:root:is(.th-dimmed,.th-light){")
            .replace("\nD ", "\n:root.th-dimmed ").replace("\nD{", "\n:root.th-dimmed{")
            .replace("\nL ", "\n:root.th-light ").replace("\nL{", "\n:root.th-light{"))


CSS = _expand(_CSS)
