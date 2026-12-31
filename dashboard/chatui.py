"""Chat panel for the Command Center (2026-12-04, phase 4): "use Claude from the dashboard".

One group-chat timeline per Claude session, merging in time order:
  - the teammate's Google Chat messages and what the bot/worker posted there as the owner (GET /api/chat/thread,
    one Chat API read on open and every 30 s while the panel is open; never in the background),
  - the session transcript (GET /api/chat, deltas after the last id the browser has, every 3 s while the panel
    is open and the page visible): the owner's messages (dashboard / Telegram / typed), Claude's replies, tool calls
    folded into grey "worked: ..." rows, task hand-overs from chat-orders.
Composer: To Claude (types into the session like session_send) or Post in Chat as the owner (confirmed).
Also md() (markdown-ish renderer) and replyBlock() used by the cards (Reply section).
Needs from the page: api(), esc(), $(), toast(), actPost(), hostQ(), loadActivity().
"""

HTML = r"""
<div class="chp-scrim" id="chpScrim" hidden></div>
<aside class="chp" id="chp" role="region" aria-labelledby="chpTitle" hidden>
  <header class="chp-h">
    <button class="chp-ib chp-back" id="chpClose" aria-label="Back to chats" title="Back">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 18l-6-6 6-6"/></svg></button>
    <div class="chp-av" id="chpAv">C</div>
    <div class="chp-ti">
      <div class="chp-t" id="chpTitle">Chat</div>
      <div class="chp-s" id="chpSub"></div>
    </div>
    <div class="chp-acts" id="chpActs"></div>
    <button class="chp-ib" id="chpInfoBtn" aria-label="Details" title="Details">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/></svg></button>
    <button class="chp-ib" id="chpMenuBtn" aria-label="More" title="More" aria-haspopup="menu">
      <svg viewBox="0 0 24 24" fill="currentColor"><circle cx="12" cy="5" r="1.8"/><circle cx="12" cy="12" r="1.8"/><circle cx="12" cy="19" r="1.8"/></svg></button>
    <div class="menu" id="chpMenu" role="menu" hidden></div>
  </header>
  <div class="chp-tabs" id="chpTabs" role="tablist" hidden></div>
  <div class="chp-info" id="chpInfo" hidden></div>
  <div class="chp-tasks" id="chpTasks" hidden></div>
  <div class="chp-ask" id="chpAsk" hidden></div>
  <div class="chp-body" id="chpBody" aria-live="polite"><div class="chp-empty">Loading...</div></div>
  <button class="chp-jump" id="chpJump" hidden>New messages &darr;</button>
  <div class="chp-dlg" id="chpDlg" hidden></div>
  <footer class="chp-f">
    <div class="chp-sched" id="chpSched" hidden></div>
    <div class="chp-work" id="chpWork" hidden><span class="chp-dots"><i></i><i></i><i></i></span><span id="chpWorkT">Working</span></div>
    <div class="chp-ended" id="chpEnded" hidden></div>
    <div class="chp-tgt" id="chpTgt" role="radiogroup" aria-label="Send to"></div>
    <div class="chp-pick" id="chpPick" hidden></div>
    <div class="chp-row" id="chpRow">
      <textarea id="chpIn" rows="1" maxlength="8000" placeholder="Message" aria-label="Message"></textarea>
      <button class="chp-send" id="chpSend" aria-label="Send" title="Send (Enter)">
        <svg viewBox="0 0 24 24" fill="currentColor"><path d="M3.4 20.4l17.45-7.48a1 1 0 000-1.84L3.4 3.6a.99.99 0 00-1.39.91L2 9.12c0 .5.37.93.87.99L17 12 2.87 13.88c-.5.07-.87.5-.87 1l.01 4.61c0 .71.73 1.2 1.39.91z"/></svg></button>
    </div>
    <div class="chp-rh" id="chpRH" hidden></div>
  </footer>
</aside>
"""

CSS = r"""
.mic-wrap{position:relative;display:flex;flex:1;min-width:0;align-self:stretch}
.mic-wrap.big{display:block;width:100%}
.mic-wrap>textarea{flex:1;min-width:0;width:100%;padding-right:40px!important;box-sizing:border-box}
button.mic-btn,button.mic-btn:hover,button.mic-btn:focus{position:absolute;right:5px;bottom:5px;width:30px;height:30px;padding:0;margin:0;border:0!important;outline:0;border-radius:50%!important;
 background:transparent!important;box-shadow:none!important;color:var(--muted);display:grid;place-items:center;cursor:pointer;clip-path:none;z-index:2}
button.mic-btn svg{width:17px;height:17px}
body.pane .mic-wrap>textarea{padding-right:26px!important}
body.pane button.mic-btn{width:22px;height:22px;right:2px;bottom:2px}
body.pane button.mic-btn svg{width:14px;height:14px}
@media (max-width:759px){body.pane .mic-wrap>textarea{padding-right:34px!important}body.pane button.mic-btn{width:30px;height:30px;right:3px;bottom:3px}body.pane button.mic-btn svg{width:17px;height:17px}}
button.mic-btn::before,button.mic-btn::after{display:none!important}
button.mic-btn:hover{color:var(--text);background:color-mix(in srgb,var(--text) 8%,transparent)!important}
button.mic-btn:focus-visible{outline:2px solid var(--accent)!important;outline-offset:1px}
button.mic-btn.on{color:#fff;background:#d33!important;animation:micp 1.2s infinite}
@keyframes micp{0%{box-shadow:0 0 0 0 rgba(221,51,51,.6)}100%{box-shadow:0 0 0 10px rgba(221,51,51,0)}}
@media (prefers-reduced-motion:reduce){.mic-btn.on{animation:none}}

/* ---- chat panel ---- */
.chp-work[hidden],.chp-dlg[hidden],.chp-jump[hidden],.chp-ask[hidden],.chp-scrim[hidden]{display:none!important}
:root{--p-owner:#2453c9;--p-claude:#7a3fe0;--p-team:#0f7a6c;--p-bot:#a15c00;--p-sys:#5f687d;--bub-me:#2453c9;--bub-me-t:#fff;
  --bub:#ffffff;--chp-bg:#eef1f7}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--p-owner:#8fb0ff;--p-claude:#c4a3ff;--p-team:#4fd1bf;--p-bot:#f6b24e;
  --p-sys:#949eb3;--bub-me:#2c4fae;--bub-me-t:#f3f6ff;--bub:#1b2130;--chp-bg:#0f131c}}
:root[data-theme=dark]{--p-owner:#8fb0ff;--p-claude:#c4a3ff;--p-team:#4fd1bf;--p-bot:#f6b24e;--p-sys:#949eb3;--bub-me:#2c4fae;
  --bub-me-t:#f3f6ff;--bub:#1b2130;--chp-bg:#0f131c}
.chp{position:fixed;top:0;right:0;bottom:0;overscroll-behavior:contain;width:min(620px,46vw);z-index:60;display:flex;flex-direction:column;
  background:var(--chp-bg);border-left:1px solid var(--border);box-shadow:-8px 0 28px rgba(16,24,40,.16);
  transform:translateX(0);transition:transform .22s ease-out}
.chp[hidden]{display:flex!important;transform:translateX(105%);visibility:hidden;transition:transform .16s ease-in,visibility 0s .16s}
.chp-scrim{position:fixed;inset:0;z-index:59;background:rgba(10,14,22,.32)}
@media (min-width:1100px){.chp-scrim{display:none}}
@media (max-width:759px){.chp{width:100vw;height:100dvh;border-left:0;box-shadow:none}.chp-scrim{display:none}}
@media (prefers-reduced-motion:reduce){.chp,.chp[hidden]{transition:none}.chp-dots i{animation:none!important}}
.chp-h{display:flex;align-items:center;gap:10px;padding:10px 12px;padding-top:max(10px,env(safe-area-inset-top));
  background:var(--surface);border-bottom:1px solid var(--border);position:sticky;top:0;z-index:2}
.chp-ib{display:grid;place-items:center;width:40px;height:40px;flex:0 0 40px;border-radius:10px;border:0;background:transparent;cursor:pointer;color:var(--muted)}
.chp-ib:hover{background:var(--surface-2);color:var(--text)}
.chp-ib svg{width:22px;height:22px}
.chp-av,.bb-av{display:grid;place-items:center;border-radius:50%;color:#fff;font-weight:750;flex:none;user-select:none}
.chp-av{width:38px;height:38px;font-size:15px;background:var(--p-claude)}
.chp-ti{min-width:0;flex:1}
.chp-t{font-weight:750;font-size:15.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.chp-s{font-size:12.5px;color:var(--muted);display:flex;gap:6px;align-items:center;flex-wrap:wrap}
.chp-acts{display:flex;gap:6px;align-items:center;flex:none}
.chp-btn{display:inline-flex;align-items:center;gap:6px;min-height:36px;padding:0 12px;border-radius:9px;border:1px solid var(--border);
  background:var(--surface);font-size:13px;font-weight:650;cursor:pointer;text-decoration:none;color:var(--text);white-space:nowrap}
.chp-btn:hover{background:var(--surface-2)}
.chp-btn.stop{color:var(--danger);border-color:color-mix(in srgb,var(--danger) 45%,var(--border))}
.chp-btn svg{width:15px;height:15px}
@media (max-width:520px){.chp-btn .lb{display:none}.chp-btn{padding:0 10px}}
.chp-ask{padding:8px 14px;font-size:13px;color:var(--muted);background:var(--surface);border-bottom:1px solid var(--border);
  overflow-wrap:anywhere;max-height:4.5em;overflow:hidden}
.chp-ask b{color:var(--text)}
.chp-body{flex:1;overflow-y:scroll;scrollbar-gutter:stable;padding:12px 12px 18px;overscroll-behavior:contain;scroll-behavior:auto}
.chp-empty{color:var(--muted);text-align:center;padding:40px 10px;font-size:14px}
.chp-more{display:block;margin:0 auto 10px;font-size:12.5px;color:var(--muted);text-align:center}
.dsep{display:flex;align-items:center;gap:10px;margin:14px 0 8px;font-size:11.5px;font-weight:700;color:var(--faint);
  text-transform:uppercase;letter-spacing:.05em}
.dsep:before,.dsep:after{content:"";flex:1;height:1px;background:var(--border)}
.dsep.new{color:var(--danger)}.dsep.new:before,.dsep.new:after{background:color-mix(in srgb,var(--danger) 55%,transparent)}
.bb{display:flex;gap:8px;margin:10px 0;align-items:flex-end;max-width:100%}
.bb.me{flex-direction:row-reverse}
.bb-av{width:30px;height:30px;font-size:12.5px}
.bb-w{max-width:85%;min-width:0;display:flex;flex-direction:column}
.bb.me .bb-w{align-items:flex-end}
.bb-n{font-size:12px;font-weight:700;margin:0 4px 3px;display:flex;gap:6px;align-items:baseline;flex-wrap:wrap}
.bb-n .tm{font-weight:500;color:var(--faint);font-variant-numeric:tabular-nums}
.tag{font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.04em;padding:1px 6px;border-radius:99px;
  background:var(--surface-2);color:var(--muted);border:1px solid var(--border)}
.bb-b{background:var(--bub);border:1px solid var(--border);border-radius:16px 16px 16px 5px;padding:9px 12px;font-size:14.5px;line-height:1.5;
  overflow-wrap:anywhere;min-width:0;max-width:100%;box-shadow:var(--shadow)}
.bb.me .bb-b{background:var(--bub-me);color:var(--bub-me-t);border-color:transparent;border-radius:16px 16px 5px 16px}
.bb.me .bb-b a{color:inherit;text-decoration:underline}
.bb.me .bb-b code,.bb.me .bb-b .path{background:rgba(255,255,255,.16);color:inherit}
.bb.claude .bb-b{border-left:3px solid var(--p-claude)}
.bb.team .bb-b{border-left:3px solid var(--p-team)}
.bb.bot .bb-b{border-left:3px solid var(--p-bot)}
.chp-oid{margin-left:6px;padding:0 5px;border:1px solid var(--border,#444c56);border-radius:4px;background:transparent;color:var(--muted);font:11px/16px ui-monospace,monospace;cursor:pointer;vertical-align:1px}.chp-oid:hover{color:var(--text)}
.bb-b.fold{max-height:13.5em;overflow:hidden;-webkit-mask-image:linear-gradient(#000 70%,transparent);mask-image:linear-gradient(#000 70%,transparent)}
.bb-x{font-size:12.5px;font-weight:650;color:var(--accent);cursor:pointer;margin:4px 6px 0;background:none;border:0;padding:4px 0;min-height:28px}
.sysrow{margin:10px auto;max-width:92%;text-align:center}
.sysrow>summary,.sysrow>.st{display:inline-flex;gap:6px;align-items:center;font-size:12.5px;color:var(--p-sys);background:var(--surface);
  border:1px solid var(--border);border-radius:99px;padding:4px 12px;cursor:pointer;list-style:none;min-height:30px}
.sysrow>summary::-webkit-details-marker{display:none}
.sysrow>summary:before{content:"\25B8";font-size:10px}
.sysrow[open]>summary:before{content:"\25BE"}
.sysrow .sb{text-align:left;margin-top:6px;background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:8px 10px;
  font-size:13px;max-height:340px;overflow:auto}
.tlist{list-style:none;margin:0;padding:0}
.tlist li{padding:4px 0;border-bottom:1px solid var(--border);font-size:12.5px}
.tlist li:last-child{border-bottom:0}
.tlist b{font-family:var(--mono);font-size:12px}
.tlist pre{margin:4px 0 0;max-height:180px;overflow:auto;white-space:pre-wrap;font:11.5px/1.4 var(--mono);background:var(--surface-2);
  border-radius:6px;padding:6px}
.md p{margin:0 0 .55em}.md p:last-child{margin-bottom:0}
.md ul,.md ol{margin:.2em 0 .55em;padding-left:1.3em}.md li{margin:.15em 0}
.md h5{margin:.5em 0 .3em;font-size:1em;font-weight:750}
.md code,.md .path{font-family:var(--mono);font-size:.88em;background:var(--surface-2);border-radius:5px;padding:.05em .35em}
.md pre{margin:.4em 0;padding:8px 10px;border-radius:8px;background:var(--surface-2);overflow:auto;font:12px/1.45 var(--mono);white-space:pre}
.bb.me .md pre{background:rgba(255,255,255,.14)}
.md a{word-break:break-all}
.chp-jump{position:absolute;right:18px;bottom:150px;z-index:3;border:0;border-radius:99px;padding:8px 14px;font-weight:700;font-size:13px;
  background:var(--accent);color:#fff;box-shadow:var(--shadow);cursor:pointer;min-height:36px}
.chp-dlg{padding:10px 12px;background:color-mix(in srgb,var(--warn) 12%,var(--surface));border-top:1px solid var(--border)}
/* 2026-12-10 login bar (Teams keeper): live step */
.lgb{padding:12px;border-top:1px solid var(--border);background:var(--surface);display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.lgb .btn .spin{margin-right:6px}
.lgb-st{display:inline-flex;align-items:center;gap:8px;font-size:14px;font-weight:600}
.lgb-st.signed_in{color:#16a34a}.lgb-st.failed{color:#dc2626}
.lgb-num{font:800 18px/1 var(--mono,monospace);padding:4px 8px;border-radius:6px;background:var(--accent);color:#fff}
.lgb-ok{font-size:18px}.lgb-bad{font:800 13px/18px var(--mono,monospace);width:18px;text-align:center;border-radius:50%;background:#dc2626;color:#fff}
/* 2026-12-10 start progress: Start/Send -> first reply, one row per step (dashboard/startprog.py) */
.stp{margin:10px auto 6px;max-width:520px;width:100%;box-sizing:border-box;border:1px solid var(--border);border-radius:10px;padding:10px 12px;background:var(--surface);font-size:13.5px}
.stp-h{display:flex;align-items:center;gap:8px;font-weight:650;margin-bottom:6px}
.stp-h .stp-tot{margin-left:auto;font:600 12px/1 var(--mono,monospace);color:var(--muted)}
.stp ol{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:5px}
.stp li{display:grid;grid-template-columns:18px 1fr auto;gap:8px;align-items:center;color:var(--muted)}
.stp li.run,.stp li.stuck,.stp li.fail{color:var(--text);font-weight:600}
.stp li.done{color:var(--text)}
.stp .ic{width:16px;height:16px;display:grid;place-items:center;font-size:12px}
.stp li.done .ic{color:#16a34a}.stp li.fail .ic{color:#dc2626}.stp li.stuck .ic{color:var(--warn,#f59e0b)}
.stp li.wait .ic::before{content:'';width:7px;height:7px;border-radius:50%;border:1.5px solid currentColor;opacity:.6}
.stp .sec{font:600 11.5px/1 var(--mono,monospace);color:var(--muted);font-variant-numeric:tabular-nums}
.stp .det{grid-column:2/4;font-weight:400;font-size:12px;color:var(--muted);margin-top:-3px}
.stp-f{margin-top:8px;padding:7px 9px;border-radius:6px;border-left:3px solid #ef4444;background:color-mix(in srgb,#ef4444 8%,transparent);font-size:12.5px;line-height:1.45}
.stp-f b{display:block;margin-bottom:2px}
.stp-n{margin-top:7px;font-size:12px;color:var(--muted)}
.stp-fun{margin-top:10px;padding-top:8px;border-top:1px dashed var(--border);display:flex;flex-direction:column;gap:5px}
.stp-line{font-weight:600;font-size:13px;color:var(--accent);transition:opacity .25s}
.stp-tip{font-size:12.5px;line-height:1.45;color:var(--muted);min-height:2.9em;transition:opacity .25s}
.stp-tip b{color:var(--text)}
.stp-line.out,.stp-tip.out{opacity:0}
@media (prefers-reduced-motion:reduce){.stp-line,.stp-tip{transition:none}}
/* 2026-12-10 shared loader (ldrHtml): spinner + label + a rotating tip while a view fetches its data */
.ldr{display:flex;flex-direction:column;align-items:flex-start;gap:6px;margin:14px 12px;padding:12px 14px;border:1px solid var(--border);border-radius:12px;background:var(--panel,transparent)}
.ldr-h{display:flex;align-items:center;gap:8px;font-weight:600;font-size:13px;color:var(--accent)}
.ldr-tip{font-size:12.5px;line-height:1.45;color:var(--muted);min-height:2.9em;transition:opacity .25s}
.ldr-tip b{color:var(--text)}
.ldr-tip.out{opacity:0}
@media (prefers-reduced-motion:reduce){.ldr-tip{transition:none}}
.pvc-again{margin-left:auto}
.rc-more{margin-left:4px;border:0;background:transparent;color:var(--muted);font-size:18px;line-height:1;padding:2px 6px;border-radius:6px;cursor:pointer;opacity:.55}
.rc:hover .rc-more,.rc-more:focus-visible{opacity:1}
.rc{position:relative}
.rc-pop{position:absolute;right:8px;top:36px;z-index:30;min-width:150px}
.menu .danger,.btn.danger{color:#ef4444}
.cl-arc>summary{cursor:pointer;list-style:none}
.cl-arc .rc.arc{opacity:.8}
.dlg-scrim{position:fixed;inset:0;z-index:200;background:rgba(0,0,0,.45);display:flex;align-items:center;justify-content:center;padding:16px}
.dlg{max-width:440px;width:100%;background:var(--bg,#111);color:var(--text);border:1px solid var(--border);border-radius:12px;padding:16px 18px;box-shadow:0 12px 40px rgba(0,0,0,.4)}
.dlg h3{margin:0 0 8px;font-size:16px}.dlg p{margin:0 0 10px;font-size:13px;line-height:1.5;color:var(--muted)}
.dlg-b{display:flex;justify-content:flex-end;gap:8px;margin-top:12px}
.pv-st .spin{width:9px;height:9px;border-width:1.5px;margin-right:4px;vertical-align:-1px}
body.pane .stp{margin:6px auto 4px;padding:7px 9px;font-size:12.5px}
/* 2026-12-10 stuck-screen card: Claude waits on an interactive screen in its terminal */
.stk{display:flex;flex-direction:column;gap:7px;max-height:46vh;overflow:auto}
.stk-h{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:13.5px;line-height:1.35}
.stk-h b{font-weight:700}
.stk-dot{width:9px;height:9px;border-radius:50%;background:var(--warn,#f59e0b);box-shadow:0 0 0 3px color-mix(in srgb,var(--warn,#f59e0b) 30%,transparent);flex:none;animation:stkp 1.8s ease-in-out infinite}
@keyframes stkp{50%{box-shadow:0 0 0 6px color-mix(in srgb,var(--warn,#f59e0b) 8%,transparent)}}
@media (prefers-reduced-motion:reduce){.stk-dot{animation:none}}
.stk-k{font:600 10.5px/1 var(--mono,monospace);text-transform:uppercase;letter-spacing:.04em;padding:3px 6px;border-radius:5px;border:1px solid var(--border);color:var(--muted)}
.stk-k.login{color:#b91c1c;border-color:#ef4444}
.stk-t{margin:0;font:12px/1.45 var(--mono,monospace);white-space:pre-wrap;word-break:break-word;max-height:9.5em;overflow:auto;padding:6px 8px;border-radius:6px;background:color-mix(in srgb,var(--text) 5%,transparent)}
.stk-how{font-size:12.5px;line-height:1.45;padding:7px 9px;border-radius:6px;border-left:3px solid #ef4444;background:color-mix(in srgb,#ef4444 8%,transparent)}
.stk-o{display:flex;flex-wrap:wrap;gap:6px}
.stk-o .btn{display:inline-flex;align-items:center;gap:7px;max-width:100%;text-align:left;white-space:normal}
.stk-o .btn .kh{font:600 10.5px/1 var(--mono,monospace);opacity:.7;padding:2px 5px;border-radius:4px;background:color-mix(in srgb,var(--text) 9%,transparent);flex:none}
.stk-o .btn.on{outline:2px solid var(--accent)}
.stk-f{display:flex;gap:6px}
.stk-f input{flex:1;min-width:0;font:inherit;font-size:13px;padding:6px 9px;border-radius:7px;border:1px solid var(--border);background:var(--surface);color:var(--text)}
.stk-bp{display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding-top:6px;border-top:1px dashed var(--border)}
.stk-rules{font-size:12.5px;color:var(--accent);text-decoration:underline;cursor:pointer}
.stk-st{font-size:12px;color:var(--muted);min-height:0}
.stk-st:empty{display:none}
.stk-st.ok{color:#16a34a}.stk-st.bad{color:#dc2626}
.spin{display:inline-block;width:12px;height:12px;border-radius:50%;border:2px solid currentColor;border-right-color:transparent;animation:spin .8s linear infinite;vertical-align:-2px}
@keyframes spin{to{transform:rotate(360deg)}}
.iv{outline:none}
.iv-tabs{display:flex;gap:4px;flex-wrap:wrap;margin-bottom:8px}
.iv-tab{font:inherit;font-size:12px;padding:3px 10px;border-radius:999px;border:1px solid var(--border);background:transparent;color:var(--muted);cursor:pointer}
.iv-tab.on{border-color:var(--accent);color:var(--text);background:color-mix(in srgb,var(--accent) 18%,transparent)}
.iv-tab .ok{color:var(--ok,#3fb950)}
.iv-q{font-weight:650;font-size:14px;margin:2px 0 8px;overflow-wrap:anywhere}
.iv-os{display:flex;flex-direction:column;gap:2px;max-height:42vh;overflow:auto}
.iv-o{display:flex;gap:8px;align-items:flex-start;padding:6px 8px;border-radius:8px;cursor:pointer;border:1px solid transparent}
.iv-o.cur{border-color:var(--accent);background:color-mix(in srgb,var(--accent) 12%,transparent)}
.iv-o.cur::before{content:'\276F';color:var(--accent);margin-right:-2px}
.iv-o.sel .iv-l{color:var(--accent);font-weight:650}
.iv-n{color:var(--muted);min-width:1.6em;font-variant-numeric:tabular-nums}
.iv-cb{display:inline-flex;width:16px;height:16px;border:1px solid var(--muted);border-radius:4px;align-items:center;justify-content:center;font-size:11px;flex:none;margin-top:2px}
.iv-o.sel .iv-cb{border-color:var(--accent);color:var(--accent)}
.iv-d{font-size:12px;color:var(--muted);margin-top:1px}
.iv-in{flex:1;min-width:0;font:inherit;padding:4px 8px;border-radius:6px;border:1px solid var(--border);background:var(--surface);color:var(--text)}
.iv-next{color:var(--muted);padding-left:34px}
.iv-h{font-size:11.5px;color:var(--muted);margin-top:8px}
.iv-rev{display:flex;flex-direction:column;gap:3px;margin-bottom:8px;font-size:13.5px}
.iv-miss{color:var(--warn)}
.chp-dlg .q{font-weight:650;font-size:14px;margin-bottom:8px;overflow-wrap:anywhere}
.chp-dlg .o{display:flex;flex-wrap:wrap;gap:8px}
.chp-dlg button{min-height:40px;min-width:44px;padding:0 14px;border-radius:9px;border:1px solid var(--border);background:var(--surface);
  font-weight:700;cursor:pointer}
.chp-f{background:var(--surface);border-top:1px solid var(--border);padding:8px 10px;padding-bottom:max(8px,env(safe-area-inset-bottom))}
.chp-sched{font-size:12px;margin:0 4px 6px;padding:5px 9px;border:1px solid color-mix(in srgb,var(--warn,#d6a400) 45%,transparent);border-radius:8px;color:var(--text);background:color-mix(in srgb,var(--warn,#d6a400) 10%,transparent);line-height:1.5}
.chp-sched[hidden]{display:none!important}
.sysrow.sched{border-radius:10px!important;max-width:min(760px,100%)}
.sysrow.sched>summary{display:block!important;text-align:left;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--text);padding:5px 10px}
.sysrow.sched>summary .pill-st{display:inline-block;vertical-align:1px;margin:0 2px}.sysrow.sched.st-done>summary{opacity:.85}
.sysrow.sched .sb pre{max-height:260px;overflow:auto}
.chp-work{display:flex;gap:8px;align-items:center;font-size:12.5px;color:var(--p-claude);font-weight:650;margin:0 4px 6px}
.chp-dots{display:inline-flex;gap:3px}.chp-dots i{width:6px;height:6px;border-radius:50%;background:currentColor;animation:chpd 1.2s infinite ease-in-out}
.chp-dots i:nth-child(2){animation-delay:.15s}.chp-dots i:nth-child(3){animation-delay:.3s}
@keyframes chpd{0%,80%,100%{opacity:.25;transform:translateY(0)}40%{opacity:1;transform:translateY(-3px)}}
.chp-tgt{display:flex;gap:6px;margin:0 0 6px;flex-wrap:wrap}
.chp-tgt button{font-size:12.5px;font-weight:650;min-height:32px;padding:0 12px;border-radius:99px;border:1px solid var(--border);
  background:var(--surface);color:var(--muted);cursor:pointer}
.chp-tgt button[aria-checked=true]{background:var(--accent-weak);color:var(--accent);border-color:color-mix(in srgb,var(--accent) 45%,var(--border))}
.chp-tgt button.chat[aria-checked=true]{background:color-mix(in srgb,var(--p-team) 16%,var(--surface));color:var(--p-team);border-color:var(--p-team)}
.chp-row{display:flex;gap:8px;align-items:flex-end}
.chp-row textarea{flex:1;min-width:0;resize:none;max-height:40vh;min-height:38px;padding:8px 10px;border-radius:10px;border:1px solid var(--border);
  background:var(--surface-2);font:15px/1.4 var(--font);color:var(--text)}
.chp-row textarea:focus{outline:2px solid var(--accent);outline-offset:0;background:var(--surface)}
.chp-send{width:38px;height:38px;flex:0 0 38px;border-radius:50%;border:0;background:var(--accent);color:#fff;display:grid;place-items:center;cursor:pointer}
.chp-send:disabled{opacity:.45;cursor:not-allowed}
.chp-send svg{width:18px;height:18px}
.chp-hint{font-size:11.5px;color:var(--faint);margin:4px 4px 0}
@media (max-width:759px){.chp-hint{display:none}}
@media (max-width:759px){body.chp-open{overflow:hidden}}  /* only the full-screen phone panel locks the page */
@media (min-width:1100px){body.chp-open .mainwrap{margin-right:min(620px,46vw)}}
/* card reply section */
.rp{margin-top:8px;border:1px solid var(--border);border-radius:10px;background:var(--surface-2);padding:8px 10px;font-size:14px}
.rp-h{display:flex;gap:6px;align-items:center;font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.04em;color:var(--p-claude);margin-bottom:4px}
.rp-h .tm{color:var(--faint);font-weight:600;text-transform:none;letter-spacing:0}
.rp-h .new{background:var(--danger);color:#fff;border-radius:99px;padding:0 7px;font-size:10px}
.rp .md.fold{max-height:10.5em;overflow:hidden;-webkit-mask-image:linear-gradient(#000 65%,transparent);mask-image:linear-gradient(#000 65%,transparent)}
.rp-x{font-size:12.5px;font-weight:650;color:var(--accent);cursor:pointer;background:none;border:0;padding:4px 0;margin-right:12px;min-height:28px}
.cv-h .open-chat{font-weight:700}
.cv{cursor:default}
.sess-chats{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}
.sess-chats button{display:inline-flex;gap:6px;align-items:center;min-height:38px;padding:0 12px;border-radius:10px;border:1px solid var(--border);
  background:var(--surface);font-weight:650;font-size:13px;cursor:pointer}
.sess-chats button .sdot{width:8px;height:8px}
.sess-chats .hs{font-size:10.5px;color:var(--faint);text-transform:uppercase;font-weight:700}

/* ---- people grouping ---- */
.grp-bar{display:flex;gap:8px;align-items:center;margin:4px 0 10px;flex-wrap:wrap}
.seg{display:inline-flex;border:1px solid var(--border);border-radius:10px;overflow:hidden;background:var(--surface)}
.seg button{border:0;background:transparent;padding:0 14px;min-height:36px;font-weight:650;font-size:13px;color:var(--muted);cursor:pointer}
.seg button[aria-checked=true]{background:var(--accent-weak);color:var(--accent)}
.ppf{display:inline-flex;gap:6px;align-items:center;font-size:13px;font-weight:650;padding:0 6px 0 12px;min-height:34px;border-radius:99px;
  background:var(--accent-weak);color:var(--accent)}
.ppf button{border:0;background:transparent;color:inherit;font-size:18px;width:30px;height:30px;cursor:pointer;border-radius:50%}
.pp{margin:0 0 14px;border:1px solid var(--border);border-radius:14px;background:var(--surface);box-shadow:var(--shadow)}
.pp>summary{display:flex;gap:10px;align-items:center;padding:10px 12px;cursor:pointer;list-style:none;min-height:56px}
.pp>summary::-webkit-details-marker{display:none}
.pp>summary .chev{margin-left:4px;color:var(--faint);transition:transform .18s}
.pp[open]>summary .chev{transform:rotate(90deg)}
.pp-av{width:36px;height:36px;border-radius:50%;display:grid;place-items:center;color:#fff;font-weight:750;flex:none}
.pp-n{font-weight:750;font-size:15px}
.pp-c{font-size:12.5px;color:var(--muted)}
.pp-c .w{color:var(--danger);font-weight:700}.pp-c .k{color:var(--run);font-weight:650}
.pp-tl{margin-left:auto;flex:none}
.pp-body{padding:0 12px 6px}
@media (min-width:1100px){.pp-body{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;align-items:start}
  .pp-body>.cv{margin:0}.pp-body>:not(.cv){grid-column:1/-1}}
.pp-done>summary{font-size:12.5px;font-weight:650;color:var(--muted);cursor:pointer;padding:6px 0;min-height:32px}
.pp-done[open]>summary{margin-bottom:8px}
.ppnav{display:flex;flex-direction:column;gap:1px;margin:0 0 4px 22px;padding-left:8px;border-left:1px solid var(--border)}
.ppnav:empty{display:none}
.ppnav button{display:flex;align-items:center;gap:8px;border:0;background:transparent;padding:5px 8px;border-radius:8px;cursor:pointer;
  font-size:13px;font-weight:600;color:var(--muted);text-align:left;min-height:34px}
.ppnav button:hover{background:var(--surface-2);color:var(--text)}
.ppnav button.on{background:var(--accent-weak);color:var(--accent)}
.ppnav .pa{width:20px;height:20px;border-radius:50%;display:grid;place-items:center;color:#fff;font-size:10.5px;font-weight:750;flex:none}
.ppnav .nm{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ppnav .badge{font-size:10.5px;padding:0 6px}
.badge.red{background:var(--danger);color:#fff}
/* ---- threads (person Timeline, 2026-12-05) ---- */
.thr{margin:12px 0 16px;border:1px solid var(--border);border-radius:14px;background:var(--surface);box-shadow:var(--shadow);overflow:hidden}
.thr.needs{border-color:color-mix(in srgb,var(--warn,#d97706) 60%,var(--border))}
.thr-h{display:flex;gap:10px;align-items:flex-start;padding:10px 12px;border-bottom:1px solid var(--border);background:var(--surface-2)}
.thr-host{font-size:16px;line-height:1.3;flex:none}
.thr-tm{min-width:0;flex:1}
.thr-topic[data-thr-open]{cursor:pointer}.thr-topic[data-thr-open]:hover{text-decoration:underline}
/* 2026-12-10: make it obvious a thread card opens: an "Open chat" button, a hint on the topic, separate expand/reply */
.thr-h{position:relative}.thr-h .thr-tm{flex:1;min-width:0}
.thr-openbtn{margin-left:auto;align-self:flex-start;white-space:nowrap;flex:none}
.thr-topic[data-thr-open]::after{content:" \2197";opacity:.45;font-size:.85em}
.thr-acts{display:flex;gap:8px;flex-wrap:wrap}
.thr{transition:border-color .15s}.thr:hover{border-color:var(--acc,#5b8cff)}
@media (max-width:759px){.thr-openbtn{padding:4px 8px}}
.thr-topic{font-weight:700;font-size:14px;line-height:1.35;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow-wrap:anywhere}
.thr-meta{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:4px}
.thr-meta .tag.ord{margin-left:auto}
.thr-new{background:var(--danger);color:#fff;border-radius:99px;padding:0 7px;font-size:10px;font-weight:700}
.thr-b{padding:2px 10px 4px}
.thr-b .bb{margin:8px 0}
.gchat-ic{display:inline-flex;align-items:center;gap:3px;vertical-align:-2px;margin-right:6px;padding:0 6px 0 4px;border-radius:99px;background:rgba(0,172,71,.12)}
.gchat-ic b{font-size:10px;font-weight:700;color:#00832d;letter-spacing:.3px}
.bb.gchat .bb-b{border-left:3px solid #00ac47}
.thr-peek{position:relative}
.thr-peek .bb-b.pk{white-space:normal}
.thr-peek .pkt{display:-webkit-box;-webkit-line-clamp:2;line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}
.thr-peek .bb{margin:4px 0}
.thr-peek .bt,.thr-peek .btext,.thr-peek p{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.thr-more{display:block;margin:6px 0 6px 38px;border:0;background:none;color:var(--accent);font-weight:700;font-size:12.5px;cursor:pointer;padding:4px 0;min-height:28px}
#chp.alarm .chp-f{display:none!important}
.thr-r{display:flex;gap:8px;align-items:flex-end;padding:8px 10px;border-top:1px solid var(--border)}
.thr-r textarea{flex:1;min-width:0;resize:none;min-height:38px;max-height:35vh;padding:8px 10px;border-radius:10px;border:1px solid var(--border);
  background:var(--surface-2);font:15px/1.4 var(--font);color:var(--text)}
.thr-r textarea:focus{outline:2px solid var(--accent);outline-offset:0;background:var(--surface)}
.thr-send{width:38px;height:38px;flex:0 0 38px;border-radius:50%;border:0;background:var(--accent);color:#fff;display:grid;place-items:center;cursor:pointer}
.thr-send:disabled,.thr-r textarea:disabled{opacity:.45;cursor:not-allowed}
.thr-send svg{width:18px;height:18px}
/* 2026-12-07 person view: per-thread reply target (Claude | Chat as owner -> person) */
.thr-r{flex-wrap:wrap}
.thr-tg{flex-basis:100%;display:flex;gap:6px;flex-wrap:wrap;margin:0 0 2px}
.thr-tg button,.chp-tgt button{display:inline-flex;align-items:center;gap:5px}
.thr-tg button{font-size:12px;font-weight:650;min-height:28px;padding:0 10px;border-radius:99px;border:1px solid var(--border);
  background:var(--surface-2);color:var(--muted);cursor:pointer}
.thr-tg button[aria-checked=true]{background:var(--accent-weak);color:var(--accent);border-color:color-mix(in srgb,var(--accent) 45%,var(--border))}
.thr-tg button.chat[aria-checked=true]{background:color-mix(in srgb,var(--p-team) 16%,var(--surface));color:var(--p-team);border-color:var(--p-team)}
.thr-tg svg,.chp-tgt svg{flex:none}
.thr-r.chat textarea,.chp-row.chat textarea{border-color:var(--p-team)!important}
.thr-send.chat,.chp-send.chat{background:var(--p-team)!important;box-shadow:0 2px 8px -2px color-mix(in srgb,var(--p-team) 60%,transparent)!important}
.sysrow.sm{margin:6px auto}
.sysrow.sm>.st{cursor:default;font-size:11.5px;min-height:24px;padding:2px 10px;opacity:.85}
.chp-hint2{font-size:12px;color:var(--faint)}
.tg-ic{display:none}
.tag.ord{cursor:pointer;color:var(--accent);border-color:color-mix(in srgb,var(--accent) 35%,var(--border))}
/* ---- 2026-12-10 tl2: person view = one list of conversation cards (whole card opens it) ---- */
.pvc-head{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:10px 2px 2px;font-size:12.5px;font-weight:650;color:var(--muted)}
.pvc-head .pvc-hw{color:#111;background:var(--dot-needs,#f59e0b);border-radius:99px;padding:1px 8px;font-size:11px;font-weight:750}
.pvc-head .pvc-tip{margin-left:auto;font-weight:500;color:var(--faint,var(--muted));font-size:11.5px}
#chpBody section.thr.pvc{margin:10px 0!important;padding:11px 12px 8px;cursor:pointer;position:relative;overflow:visible;
  transition:border-color .12s,box-shadow .12s,transform .06s,background .12s}
#chpBody section.thr.pvc:hover{border-color:color-mix(in srgb,var(--accent) 60%,var(--border))!important;background:color-mix(in srgb,var(--accent) 4%,var(--surface))!important}
#chpBody section.thr.pvc:active{transform:translateY(1px)}
#chpBody section.thr.pvc:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
#chpBody section.thr.pvc.needs{border:1.5px solid var(--dot-needs,#f59e0b)!important;background:color-mix(in srgb,var(--dot-needs,#f59e0b) 7%,var(--surface))!important}
#chpBody section.thr.pvc.end{opacity:.68}
#chpBody section.thr.pvc.end:hover,#chpBody section.thr.pvc.end:focus-within{opacity:1}
.pvc-top{display:flex;align-items:center;gap:8px;min-width:0}
.pvc-sd{width:9px;height:9px;border-radius:50%;flex:none;background:var(--faint,#999)}
.pvc-sd.work{background:var(--run,#16a34a);box-shadow:0 0 0 3px color-mix(in srgb,var(--run,#16a34a) 22%,transparent)}
.pvc-sd.needs{background:var(--dot-needs,#f59e0b);box-shadow:0 0 0 3px color-mix(in srgb,var(--dot-needs,#f59e0b) 25%,transparent)}
.pvc-sd.idle{background:var(--accent)}
.pvc-t{flex:1;min-width:0;font-weight:700;font-size:14.5px;line-height:1.3;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pvc.unread .pvc-t{font-weight:800}
.pvc-new{flex:none;background:var(--danger,#dc2626);color:#fff;border-radius:99px;padding:0 7px;font-size:10px;font-weight:750;line-height:17px}
.pvc-tm{flex:none;font-size:12px;color:var(--muted)}
.pvc-chev{flex:none;font-size:22px;line-height:1;color:var(--muted);margin:-2px 0 0 2px;transition:transform .12s,color .12s}
.pvc:hover .pvc-chev{color:var(--accent);transform:translateX(2px)}
.pvc-meta{display:flex;align-items:center;gap:6px 8px;flex-wrap:wrap;margin:6px 0 0 17px;font-size:12px}
.pvc-n{color:var(--muted)}
.pvc-id{margin-left:auto;font:11px var(--mono,monospace);color:var(--faint,var(--muted))}
.pvc-src{display:inline-flex;align-items:center;gap:4px;font-size:11px;font-weight:700;border-radius:99px;padding:1px 8px 1px 6px}
.pvc-src.gchat{background:rgba(0,172,71,.12);color:#00832d}
:root[data-theme=dark] .pvc-src.gchat{color:#3ddc84}
.pvc-src.teams{background:rgba(91,95,199,.14);color:#5b5fc7}
:root[data-theme=dark] .pvc-src.teams{color:#9ea2ff}
.pvc-src.dash{background:var(--accent-weak,rgba(99,102,241,.12));color:var(--accent)}
.pvc-pv{margin:6px 0 0 17px;font-size:13px;line-height:1.4;color:var(--text);opacity:.85;display:-webkit-box;-webkit-line-clamp:2;line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}
.pvc-pv b{font-weight:700}
.pvc-pv.muted{color:var(--muted)}
.pvc-acts{display:flex;align-items:center;gap:6px;margin:6px 0 0 11px}
.pvc-acts .btn.sm{min-height:28px;font-size:12px}
.pvc-open{margin-left:auto;font-size:12px;font-weight:650;color:var(--accent);opacity:0;transition:opacity .12s}
.pvc:hover .pvc-open,.pvc:focus-visible .pvc-open{opacity:1}
#chpBody section.thr.pvc .thr-r{margin:8px -12px -8px;cursor:auto}
@media (max-width:759px){.pvc-head .pvc-tip{display:none}.pvc-open{display:none}.pvc-meta,.pvc-pv{margin-left:0}.pvc-acts{margin-left:-6px}
  .pvc-id{margin-left:0}.pvc-acts .btn.sm{min-height:34px}}
@media (hover:none){.pvc-open{display:none}}
body.pane #chpBody section.thr.pvc{margin:4px 0!important;padding:6px 8px 4px}
body.pane .pvc-t{font-size:12.5px}body.pane .pvc-meta,body.pane .pvc-pv{margin-left:0;font-size:11px}
body.pane .pvc-head{margin:4px 2px 0;font-size:11px}body.pane .pvc-head .pvc-tip,body.pane .pvc-open{display:none}
/* 2026-12-10 tl2: a bot-typed prompt shows as the sender's real message; the wrapper is folded under it */
details.instr{margin:6px 0 0;font-size:12px}
details.instr>summary{cursor:pointer;color:var(--muted);font-weight:650;list-style:none;display:inline-flex;align-items:center;gap:5px;min-height:24px;
  padding:1px 9px;border:1px dashed var(--border);border-radius:99px;user-select:none}
details.instr>summary::-webkit-details-marker{display:none}
details.instr>summary::before{content:"\25b8";font-size:10px}
details.instr[open]>summary::before{content:"\25be"}
details.instr>summary:hover{color:var(--text);border-color:var(--accent)}
details.instr pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:50vh;overflow:auto;margin:6px 0 0;padding:8px 10px;border-radius:8px;
  background:var(--surface-2);border:1px solid var(--border);font:11.5px/1.45 var(--mono,monospace);color:var(--text)}
/* 2026-12-10: chats started from a settings page ("Configure with Claude") */
.cfgback{display:inline-flex!important;align-items:center;gap:6px;font-weight:700;white-space:nowrap}
.cfgdone{margin:14px auto 6px;max-width:560px;display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:10px 14px;border-radius:12px;
  border:1px solid color-mix(in srgb,var(--run,#16a34a) 50%,var(--border));background:color-mix(in srgb,var(--run,#16a34a) 9%,var(--surface));font-size:13px}
.cfgdone b{color:var(--run,#16a34a)}
.cfgback .lbs{display:none}
@media (max-width:759px){.cfgback .lbx,.cfgback .lbp{display:none}.cfgback .lbs{display:inline}.cfgback{padding:0 9px!important;min-height:32px}}
"""

JS = r"""
/* Voice. A mic button beside every message box (chat, thread replies, New task): speak, the
   words are typed into the box (browser speech recognition: Chrome/Edge on the laptop, the installed app on the
   phone), you check and press Send. Nothing is sent by voice alone. Plus "Read aloud" on Claude's replies. */
(function(){
  const SR=window.SpeechRecognition||window.webkitSpeechRecognition;
  let rec=null, cur=null, base='';
  function stop(){try{rec&&rec.stop();}catch(e){} }
  function start(ta,btn){
    if(rec){const same=cur===ta;stop();if(same)return;}
    rec=new SR(); rec.lang=localStorage.getItem('voiceLang')||navigator.language||'en-US';
    rec.continuous=true; rec.interimResults=true; cur=ta; base=ta.value?ta.value.replace(/\s*$/,' '):'';
    btn.classList.add('on'); btn.title='Listening... tap to stop';
    rec.onresult=ev=>{let fin='',tmp='';for(let i=0;i<ev.results.length;i++){const r=ev.results[i];(r.isFinal?(fin+=r[0].transcript):(tmp+=r[0].transcript));}
      ta.value=base+fin+tmp; ta.dispatchEvent(new Event('input',{bubbles:true}));};
    rec.onerror=ev=>{if(ev.error==='not-allowed')toast('Microphone blocked: allow it in the browser');else if(ev.error!=='no-speech'&&ev.error!=='aborted')toast('Voice: '+ev.error);};
    rec.onend=()=>{btn.classList.remove('on');btn.title='Speak (voice to text)';rec=null;cur=null;ta.focus();};
    try{rec.start();}catch(e){toast('Voice: '+e.message);}
  }
  function attach(ta){
    if(!SR||ta.dataset.mic)return; ta.dataset.mic='1';
    const b=document.createElement('button'); b.type='button'; b.className='mic-btn'; b.title='Speak (voice to text)';
    b.setAttribute('aria-label','Speak'); b.innerHTML='<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>';
    b.onclick=e=>{e.preventDefault();start(ta,b);};
    const w=document.createElement('span'); w.className='mic-wrap'+(ta.id==='ntText'?' big':'');
    ta.parentNode.insertBefore(w,ta); w.appendChild(ta); w.appendChild(b);
  }
  const SEL='#chpIn,[data-thr-in],#ntText,.cfg-in';
  const scan=()=>document.querySelectorAll(SEL).forEach(attach);
  new MutationObserver(scan).observe(document.body,{childList:true,subtree:true}); scan();
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&rec)stop();});
  window.voiceSpeak=function(t){if(!window.speechSynthesis)return toast('No speech on this browser');
    if(speechSynthesis.speaking){speechSynthesis.cancel();return;}
    const u=new SpeechSynthesisUtterance(String(t||'').replace(/[`*_#>]/g,'').slice(0,6000));u.lang=localStorage.getItem('voiceLang')||navigator.language||'en-US';speechSynthesis.speak(u);};
})();

/* ---------- markdown-ish renderer (escape first, then a safe subset) ---------- */
function mdInline(s){
  // s is already HTML-escaped
  const keep=[]; const K=x=>{keep.push(x);return '\u0000'+(keep.length-1)+'\u0000';};
  s=s.replace(/`([^`\n]+)`/g,(m,c)=>K('<code>'+c+'</code>'));
  s=s.replace(/\[([^\]\n]{1,200})\]\((https?:\/\/[^\s)]+)\)/g,(m,t,u)=>K('<a href="'+u+'" target="_blank" rel="noopener noreferrer">'+t+'</a>'));
  s=s.replace(/\bhttps?:\/\/[^\s<>()"']+[^\s<>()"'.,;:!?]/g,u=>K('<a href="'+u+'" target="_blank" rel="noopener noreferrer">'+u+'</a>'));
  /* 2026-12-29: a /shots/<file>.mp3 or .mp4 path anywhere in the text (e.g. a list item) becomes an inline player */
  s=s.replace(/!?\[([^\]\n]{0,200})\]\((\/shots\/[A-Za-z0-9._-]+\.(?:mp3|wav|ogg|oga|opus|m4a|aac|flac|webm|mp4|m4v|mov))\)|\(?(\/shots\/[A-Za-z0-9._-]+\.(?:mp3|wav|ogg|oga|opus|m4a|aac|flac|webm|mp4|m4v|mov))\b\)?/gi,(m,t,u1,u2)=>{
    const p=u1||u2, u=(typeof api==='function'?api(p):p);
    return (t?t+' ':'')+K(/\.(mp4|m4v|mov|webm)$/i.test(p)?'<video class="md-vin" controls playsinline preload="metadata" src="'+u+'"></video>':'<audio class="md-ain" controls preload="none" src="'+u+'"></audio>');});
  s=s.replace(/(^|[\s(])((?:~|\/)(?:[\w.@+-]+\/)+[\w.@+-]*)/g,(m,p,f)=>p+K('<span class="path">'+f+'</span>'));
  s=s.replace(/\*\*([^*\n]+)\*\*/g,'<b>$1</b>').replace(/(^|[\s(])\*([^*\n]+)\*(?=[\s).,;:!?]|$)/g,'$1<i>$2</i>');
  return s.replace(/\u0000(\d+)\u0000/g,(m,i)=>keep[+i]);
}
function md(text){
  const L=esc(text||'').replace(/\r/g,'').split('\n'); let h='', i=0, para=[];
  const flush=()=>{if(para.length){h+='<p>'+para.map(mdInline).join('<br>')+'</p>';para=[];}};
  while(i<L.length){
    const l=L[i];
    if(/^\s*```\s*mermaid\s*$/i.test(l)){flush();const b=[];i++;while(i<L.length&&!/^\s*```/.test(L[i]))b.push(L[i++]);i++;
      h+=mmdBlock(b.join('\n'));continue;}  /* mermaid blocks render as flow diagrams */
    if(/^\s*```/.test(l)){const isj=/^\s*```\s*json\s*$/i.test(l);flush();const b=[];i++;while(i<L.length&&!/^\s*```/.test(L[i]))b.push(L[i++]);i++;
      const bt=b.join('\n'), looks=isj||/^\s*[\[{][\s\S]*[\]}]\s*$/.test(bt);
      if(looks&&jsonOk(bt)){  /* 2026-12-29: any block that is valid JSON shows formatted; Copy keeps the exact original */
        h+='<div class="md-cb"><span class="md-cbb"><button type="button" class="md-jt" title="Switch between formatted and original">Original</button><button type="button" class="md-copy" data-copy="pre" title="Copy the original text">Copy</button></span><pre class="json-raw" hidden>'+bt+'</pre><pre class="json">'+jsonHtml(bt,true)+'</pre></div>';continue;}
      h+='<div class="md-cb"><button type="button" class="md-copy" data-copy="pre" title="Copy">Copy</button><pre'+(isj?' class="json"':'')+'>'+(isj?jsonHtml(bt,true):bt)+'</pre></div>';continue;}
    if(/^\s*\|.*\|\s*$/.test(l)){flush();const b=[];while(i<L.length&&/^\s*\|.*\|\s*$/.test(L[i]))b.push(L[i++].trim());
      // 2026-12-08: real table + copy buttons (Chat-ready text, or tab-separated for Sheets)
      const rows=b.filter(x=>!/^\|[\s:|-]+\|$/.test(x)).map(x=>x.replace(/^\|/,'').replace(/\|$/,'').split('|').map(c=>c.trim()));
      const hasHead=b.length>1&&/^\|[\s:|-]+\|$/.test(b[1])||rows.length>1;
      h+='<div class="md-tbl"><div class="md-tb-bar"><button type="button" class="md-copy" data-copy="chat" title="Copy as text for Google Chat / email">Copy</button>'+
        '<button type="button" class="md-copy" data-copy="tsv" title="Copy for Google Sheets / Excel">Copy for Sheets</button></div><div class="md-tw"><table>'+
        rows.map((r,ri)=>'<tr>'+r.map(c=>ri===0&&hasHead?'<th>'+mdInline(c)+'</th>':'<td>'+mdInline(c)+'</td>').join('')+'</tr>').join('')+'</table></div></div>';continue;}
    if(/^\s*([-*•]|\d+[.)])\s+/.test(l)){flush();const ord=/^\s*\d/.test(l);const b=[];
      while(i<L.length&&/^\s*([-*•]|\d+[.)])\s+/.test(L[i])){let it=L[i++].replace(/^\s*([-*•]|\d+[.)])\s+/,'');
        while(i<L.length&&/^\s{2,}\S/.test(L[i])&&!/^\s*([-*•]|\d+[.)])\s+/.test(L[i]))it+=' '+L[i++].trim();b.push(it);}
      h+=(ord?'<ol>':'<ul>')+b.map(x=>'<li>'+mdInline(x)+'</li>').join('')+(ord?'</ol>':'</ul>');continue;}
    {const im=l.match(/^\s*!\[([^\]]*)\]\((\/shots\/[A-Za-z0-9._-]+\.(jpg|jpeg|png|gif|webp|mp3|wav|ogg|oga|opus|m4a|aac|flac|webm|mp4|m4v|mov|json))\)\s*$/i);  /* 2026-12-07: worker screenshots; 2026-12-29: audio, video, JSON */
     if(im){flush();const src=(typeof api==='function'?api(im[2]):im[2]), ext=im[3].toLowerCase(), cap=im[1], nm=im[2].split('/').pop();
       if(/^(mp4|m4v|mov|webm)$/.test(ext))
         h+='<figure class="md-video"><video controls playsinline preload="metadata" src="'+src+'"></video><figcaption class="small">'+(cap?cap+' &middot; ':'')+'<a href="'+src+'" download="'+nm+'">Download</a> &middot; <a href="'+src+'" target="_blank" rel="noopener">Open</a></figcaption></figure>';
       else if(/^(mp3|wav|ogg|oga|opus|m4a|aac|flac)$/.test(ext))
         h+='<figure class="md-audio"><audio controls preload="metadata" src="'+src+'"></audio><figcaption class="small">'+(cap?cap+' &middot; ':'')+'<a href="'+src+'" download="'+nm+'">Download</a></figcaption></figure>';
       else if(ext==='json')
         h+='<details class="md-json" data-src="'+src+'"><summary>'+(cap||nm)+' <span class="small">(JSON)</span></summary><div class="md-cb"><button type="button" class="md-copy" data-copy="pre" title="Copy">Copy</button><pre class="json">Loading&hellip;</pre></div><div class="small"><a href="'+src+'" target="_blank" rel="noopener">Open raw</a></div></details>';
       else
         h+='<figure class="md-shot"><a href="'+src+'" target="_blank" rel="noopener"><img src="'+src+'" alt="'+cap+'" loading="lazy" style="max-width:min(100%,360px);border-radius:10px;border:1px solid var(--line,#333);display:block"></a>'+(cap?'<figcaption class="small">'+cap+'</figcaption>':'')+'</figure>';
       i++;continue;}}
    if(/^\s*#{1,6}\s+/.test(l)){flush();h+='<h5>'+mdInline(l.replace(/^\s*#{1,6}\s+/,''))+'</h5>';i++;continue;}
    if(!l.trim()){flush();i++;continue;}
    para.push(l);i++;
  }
  flush(); return h;
}
/* 2026-12-29: JSON pretty-printed + coloured. `escaped`: text arrives HTML-escaped. */
function jsonHtml(t,escaped){
  let raw=escaped?t.replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&quot;/g,'"').replace(/&#39;/g,"'").replace(/&amp;/g,'&'):t, out=raw;
  try{out=JSON.stringify(JSON.parse(raw),null,2);}catch(e){}
  const e=x=>x.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
  return e(out).replace(/("(?:\\.|[^"\\])*")(\s*:)?|\b(true|false|null)\b|(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)/g,(m,str,col,kw,num)=>
    str?(col?'<span class="j-k">'+str+'</span>'+col:'<span class="j-s">'+str+'</span>'):kw?'<span class="j-b">'+kw+'</span>':'<span class="j-n">'+num+'</span>');
}
function jsonOk(t){try{JSON.parse(t.replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&quot;/g,'"').replace(/&#39;/g,"'").replace(/&amp;/g,'&'));return true;}catch(e){return false;}}
document.addEventListener('click',ev=>{const b=ev.target.closest&&ev.target.closest('.md-jt');if(!b)return;ev.preventDefault();ev.stopPropagation();
  const box=b.closest('.md-cb'),r=box.querySelector('pre.json-raw'),f=box.querySelector('pre.json'),toRaw=r.hidden;
  r.hidden=!toRaw;f.hidden=toRaw;b.textContent=toRaw?'Formatted':'Original';},true);
document.addEventListener('toggle',async ev=>{const d=ev.target;
  if(!d||!d.classList||!d.classList.contains('md-json')||!d.open||d.dataset.done)return;d.dataset.done='1';
  const pre=d.querySelector('pre');
  try{const r=await fetch(d.dataset.src,{headers:{'X-Dash':'1'}});if(!r.ok)throw new Error('HTTP '+r.status);
    const t=await r.text();pre.innerHTML=t.length>2e6?jsonHtml(t.slice(0,2e6)+'\n... (cut, open raw for the rest)',false):jsonHtml(t,false);}
  catch(e){pre.textContent='Could not load: '+e.message;delete d.dataset.done;}},true);
/* ```mermaid blocks render as diagrams.
   Source arrives HTML-escaped (md escapes first). Rendered SVGs are cached by source, so the chat's re-renders
   reuse them without flicker; mermaid.js (vendored, /vendor/mermaid.min.js) loads only when a diagram appears. */
const MMD_SVG=new Map(); let MMD_LOAD=null, MMD_N=0;
function mmdUnesc(x){return x.replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&quot;/g,'"').replace(/&#39;/g,"'").replace(/&amp;/g,'&');}
function mmdBlock(escSrc){
  const src=mmdUnesc(escSrc), svg=MMD_SVG.get(src);
  const bar='<div class="md-tb-bar"><button type="button" class="md-copy" data-copy="pre" title="Copy the diagram source">Copy source</button>'+
    '<button type="button" class="md-copy-x mmd-full" title="Open full size">Full size</button></div><pre class="mmd-src" hidden>'+escSrc+'</pre>';
  if(svg)return '<div class="md-mmd done">'+bar+'<div class="mmd-svg">'+svg+'</div></div>';
  setTimeout(mmdScan,0);
  return '<div class="md-mmd" data-mmd="1">'+bar+'<div class="mmd-svg"><div class="small">Drawing diagram…</div></div></div>';
}
function mmdLoad(){
  if(MMD_LOAD)return MMD_LOAD;
  MMD_LOAD=new Promise((ok,no)=>{const sc=document.createElement('script');sc.src='/vendor/mermaid.min.js';sc.onload=()=>{
    const bg=getComputedStyle(document.body).backgroundColor.match(/\d+/g)||[255,255,255];
    const dark=(+bg[0]*0.3+ +bg[1]*0.59+ +bg[2]*0.11)<128;
    window.mermaid.initialize({startOnLoad:false,securityLevel:'strict',theme:dark?'dark':'default',flowchart:{htmlLabels:true,curve:'basis'}});ok(window.mermaid);};
    sc.onerror=no;document.head.appendChild(sc);});
  return MMD_LOAD;
}
async function mmdScan(){
  const els=[...document.querySelectorAll('.md-mmd[data-mmd]')]; if(!els.length)return;
  let m; try{m=await mmdLoad();}catch(e){els.forEach(el=>{el.querySelector('.mmd-svg').innerHTML='<div class="small">Diagram library did not load.</div>';el.querySelector('.mmd-src').hidden=false;});return;}
  for(const el of els){
    if(!el.isConnected||!el.dataset.mmd)continue; el.removeAttribute('data-mmd');
    const src=el.querySelector('.mmd-src').textContent;
    try{let svg=MMD_SVG.get(src); if(!svg){svg=(await m.render('mmd'+(++MMD_N),src)).svg; MMD_SVG.set(src,svg);}
      el.querySelector('.mmd-svg').innerHTML=svg; el.classList.add('done');}
    catch(e){el.querySelector('.mmd-svg').innerHTML='<div class="small">Could not draw this diagram: '+esc(String(e&&e.message||e).slice(0,200))+'</div>';el.querySelector('.mmd-src').hidden=false;}
  }
}
document.addEventListener('click',ev=>{const b=ev.target.closest&&ev.target.closest('.mmd-full'); if(!b)return;
  const svg=b.closest('.md-mmd').querySelector('.mmd-svg svg'); if(!svg)return;
  const w=window.open('','_blank'); if(w){w.document.write('<!doctype html><title>Diagram</title><body style="margin:0;background:#fff">'+svg.outerHTML.replace(/max-width:[^;"]*;?/,'')+'</body>');w.document.close();}});
(function(){const st=document.createElement('style');st.textContent='.md-mmd{margin:8px 0;border:1px solid var(--line,#333);border-radius:10px;padding:6px;overflow:auto;background:var(--card,transparent)}'+
  '.md-mmd .mmd-svg{overflow:auto}.md-copy-x{font:600 11px/1 inherit;padding:4px 8px;border-radius:6px;border:1px solid var(--line,#2a3340);background:var(--bg2,rgba(127,127,127,.12));color:inherit;cursor:pointer;opacity:.85;margin-left:4px}.md-mmd .mmd-svg svg{max-width:100%;height:auto;display:block;margin:0 auto}';document.head.appendChild(st);})();
/* copy buttons inside rendered markdown (tables, code blocks) */
function mdCopyText(t){
  if(navigator.clipboard&&window.isSecureContext)return navigator.clipboard.writeText(t);
  const a=document.createElement('textarea');a.value=t;a.style.position='fixed';a.style.opacity='0';document.body.appendChild(a);a.select();
  try{document.execCommand('copy');}finally{a.remove();} return Promise.resolve();
}
document.addEventListener('click',async ev=>{
  const b=ev.target.closest&&ev.target.closest('.md-copy'); if(!b)return; ev.preventDefault(); ev.stopPropagation();
  let t='';
  if(b.dataset.copy==='pre'){const box=(b.closest('.md-cb,.md-mmd')||b.parentNode), raw=box.querySelector('pre.json-raw'), pr=raw||box.querySelector('pre');t=pr.hidden||raw?pr.textContent:pr.innerText;}
  else{const rows=[...b.closest('.md-tbl').querySelectorAll('tr')].map(tr=>[...tr.children].map(c=>c.innerText.trim()));
    if(b.dataset.copy==='tsv')t=rows.map(r=>r.join('\t')).join('\n');
    else{const w=[];rows.forEach(r=>r.forEach((c,j)=>w[j]=Math.max(w[j]||0,c.length)));
      const line=r=>r.map((c,j)=>j<r.length-1?c.padEnd(w[j]):c).join('   ').trimEnd();
      const out=rows.map(line); if(rows.length>1&&b.closest('.md-tbl').querySelector('th'))out.splice(1,0,w.map(n=>'-'.repeat(n)).join('   '));
      t='```\n'+out.join('\n')+'\n```';}}  // monospace block: lines up in Google Chat
  try{await mdCopyText(t);const o=b.textContent;b.textContent='Copied \u2713';b.classList.add('ok');setTimeout(()=>{b.textContent=o;b.classList.remove('ok');},1400);}
  catch(e){toast('Copy failed');}
},true);
(()=>{const st=document.createElement('style');st.textContent=`
.md-tbl{margin:6px 0;border:1px solid var(--line,#2a3340);border-radius:8px;overflow:hidden;max-width:100%}
.md-tb-bar{display:flex;gap:6px;justify-content:flex-end;padding:4px 6px;border-bottom:1px solid var(--line,#2a3340);background:rgba(127,127,127,.06)}
.md-tw{overflow-x:auto}
.md-tbl table{border-collapse:collapse;width:100%;font-size:13px}
.md-tbl th,.md-tbl td{padding:5px 10px;text-align:left;border-bottom:1px solid var(--line,#2a3340);vertical-align:top;white-space:nowrap}
.md-tbl tr:last-child td{border-bottom:0}
.md-tbl th{font-weight:600;background:rgba(127,127,127,.08)}
.md-tbl code{user-select:all}
.md-cb{position:relative}
.md-cb>.md-copy{position:absolute;top:4px;right:4px;z-index:1}
.md-copy{font:600 11px/1 inherit;padding:4px 8px;border-radius:6px;border:1px solid var(--line,#2a3340);background:var(--bg2,rgba(127,127,127,.12));color:inherit;cursor:pointer;opacity:.85}
.md-copy:hover{opacity:1}.md-copy.ok{color:#3fb950;border-color:#3fb950}
.md-cbb{position:absolute;top:4px;right:4px;z-index:1;display:flex;gap:4px}
.md-jt{font:600 11px/1 inherit;padding:4px 8px;border-radius:6px;border:1px solid var(--line,#2a3340);background:var(--bg2,rgba(127,127,127,.12));color:inherit;cursor:pointer}
pre.json-raw{white-space:pre-wrap;overflow-wrap:anywhere}
.md-audio{margin:6px 0}.md-audio audio{width:min(100%,420px);display:block}
.md-video{margin:6px 0}.md-video video,.md-vin{display:block;max-width:min(100%,480px);max-height:70vh;border-radius:10px;background:#000;margin:4px 0}
.md-ain{display:block;width:min(100%,360px);height:36px;margin:4px 0}
.lb-ov{position:fixed;inset:0;z-index:9999;background:rgba(0,0,0,.92);display:flex;flex-direction:column}.lb-bar{display:flex;justify-content:flex-end;gap:6px;padding:calc(8px + env(safe-area-inset-top)) 10px 8px}.lb-a,.lb-x{color:#fff;background:rgba(255,255,255,.14);border:0;border-radius:50%;width:42px;height:42px;display:inline-flex;align-items:center;justify-content:center;font-size:22px;text-decoration:none;cursor:pointer}.lb-wrap{flex:1;overflow:auto;display:flex;align-items:center;justify-content:center;touch-action:pinch-zoom pan-x pan-y;position:relative}.lb-wrap img{max-width:100%;max-height:100%;object-fit:contain}.lb-wrap video{max-width:100%;max-height:100%;background:#000}.lb-cap{color:#ddd;text-align:center;padding:8px 12px calc(10px + env(safe-area-inset-bottom));font-size:14px}body.lb-open{overflow:hidden}.lb-n{color:#ddd;margin-right:auto;align-self:center;font-size:14px}.lb-nv{position:absolute;top:50%;transform:translateY(-50%);width:44px;height:64px;border:0;border-radius:10px;background:rgba(255,255,255,.12);color:#fff;font-size:34px;cursor:pointer}.lb-pv{left:6px}.lb-nx{right:6px}
.gal-ov{position:fixed;inset:0;z-index:9990;background:var(--bg,#fff);color:var(--text,inherit);display:flex;flex-direction:column}.gal-hd{display:flex;align-items:center;gap:10px;padding:calc(8px + env(safe-area-inset-top)) 12px 8px;border-bottom:1px solid var(--border,#ddd)}.gal-x{border:0;background:none;font-size:24px;width:40px;height:40px;cursor:pointer;color:inherit}.gal-t{display:flex;flex-direction:column;min-width:0}.gal-t b{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.gal-tabs{display:flex;border-bottom:1px solid var(--border,#ddd)}.gal-tabs button{flex:1;border:0;background:none;padding:11px 4px;cursor:pointer;color:inherit;font:inherit;border-bottom:2px solid transparent}.gal-tabs button[aria-selected="true"]{border-bottom-color:var(--accent,#0a7);font-weight:600}.gal-tabs span{opacity:.6;font-size:.85em}.gal-b{flex:1;overflow:auto;padding:0 2px calc(12px + env(safe-area-inset-bottom))}.gal-day{padding:12px 10px 6px;font-size:13px;opacity:.7}.gal-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(110px,1fr));gap:2px}.gal-c{position:relative;aspect-ratio:1;border:0;padding:0;background:#222;cursor:pointer;overflow:hidden}.gal-c img,.gal-c video{width:100%;height:100%;object-fit:cover;display:block}.gal-play{position:absolute;inset:auto auto 6px 6px;color:#fff;font-size:14px;text-shadow:0 1px 3px #000}.gal-row{display:flex;align-items:center;gap:10px;padding:10px 12px;border-bottom:1px solid var(--border,#eee);text-decoration:none;color:inherit;flex-wrap:wrap}.gal-row audio{width:100%;max-width:420px}.gal-rn{flex:1;min-width:0;overflow-wrap:anywhere}.gal-ext{min-width:46px;padding:8px 4px;border-radius:8px;background:var(--accent,#0a7);color:#fff;font-size:11px;font-weight:700;text-align:center}.gal-l .gal-rn{color:var(--accent,#0a7)}
.md-json{margin:6px 0;border:1px solid var(--line,#2a3340);border-radius:8px;padding:6px 8px}.md-json summary{cursor:pointer;font-weight:600}
pre.json{max-height:420px;overflow:auto;white-space:pre}.j-k{color:#79c0ff}.j-s{color:#a5d6ff}.j-n{color:#f2cc60}.j-b{color:#ff7b72}
@media (prefers-color-scheme:light){.j-k{color:#0550ae}.j-s{color:#0a3069}.j-n{color:#953800}.j-b{color:#cf222e}}
`;document.head.appendChild(st);})();
const TZO=TZ_OPT;
function nptTime(t){return t?new Date(t*1000).toLocaleTimeString([],Object.assign({hour:'2-digit',minute:'2-digit',hourCycle:'h23'},TZO)):'';}
function nptDay(t){return t?new Date(t*1000).toLocaleDateString([],Object.assign({weekday:'short',day:'numeric',month:'short'},TZO)):'';}
function replyBlock(w){
  const r=w.reply; if(!r||!r.text)return '';
  const long=r.text.split('\n').length>8||r.text.length>650, open=rpOpen[w.name];
  return '<div class="rp"><div class="rp-h">Claude&rsquo;s reply'+(r.new?'<span class="new">new</span>':'')+'<span class="tm">'+(r.t?nptTime(r.t)+' '+TZ_LABEL:'')+
    (r.src&&r.src!=='transcript'?' &middot; from '+esc(r.src):'')+'</span></div><div class="md'+(long&&!open?' fold':'')+'">'+md(r.text)+'</div>'+
    (long?'<button class="rp-x btn sm ghost" data-a="rpfold">'+(open?'Show less':'Show all')+'</button>':'')+
    '<button class="rp-x btn sm" data-a="chat">Open chat</button></div>';
}
const rpOpen={};

/* ---------- chat panel ---------- */
const CH={name:null,host:'',items:[],chat:[],order:null,live:false,busy:false,dialog:null,timer:null,ctimer:null,lastChat:0,
  target:'claude',fold:{},seen:0,loading:false,stick:true,gen:0};
function partyOf(it){
  if(it.party==='teammate')return 'team'; if(it.party==='bot')return 'bot'; if(it.party==='owner')return 'me';
  return it.party||'claude';
}
function avatar(p,who){
  const c={me:'var(--p-owner)',claude:'var(--p-claude)',team:'var(--p-team)',bot:'var(--p-bot)'}[p]||'var(--p-sys)';
  const ch=p==='claude'?'C':p==='bot'?'B':p==='me'?'M':((who||'?').trim()[0]||'?').toUpperCase();
  return '<div class="bb-av" style="background:'+c+'" aria-hidden="true">'+esc(ch)+'</div>';
}
function seenKey(){return 'chseen:'+CH.host+':'+CH.name;}
/* 2026-12-07 chat cache: leaving a chat (another chat, Back, a tab) keeps its rendered body + state for 30 min (8 chats);
   opening it again shows it at once, where it was scrolled, and fetches only what is new. */
const CHC=new Map(), CHC_MAX=8, CHC_TTL=30*60*1000;
function chCacheSave(){
  if(!CH.name||CH.starting||CH.newWorker)return;
  const b=$('chpBody'), vis=!!b.clientHeight, f=document.createDocumentFragment();
  while(b.firstChild)f.appendChild(b.firstChild);
  const st=Object.assign({},CH); delete st.timer; delete st.ctimer; st.loading=false; st.parked=null;
  CHC.delete(CH.name+'@'+CH.host);
  // the position comes from the scroll listener: by the time we get here the body may already be re-rendered
  CHC.set(CH.name+'@'+CH.host,{st,frag:f,at:Date.now(),scroll:CH.lastScroll||0,bottom:CH.lastBottom!==false});
  while(CHC.size>CHC_MAX)CHC.delete(CHC.keys().next().value);
}
function chCacheTake(name,host){
  const k=name+'@'+(host||''), c=CHC.get(k); if(!c)return null; CHC.delete(k);
  return Date.now()-c.at<CHC_TTL?c:null;
}
/* 2026-12-07: the task opened inside a person view is remembered per person (sessionStorage), so switching
   to another chat and back reopens that task (with its scroll), not the person's main view. Back arrow forgets it. */
const DRILL=(()=>{try{return JSON.parse(sessionStorage.getItem('chDrill')||'{}');}catch(e){return {};}})();
/* 2026-12-07 multiview: several panes (iframes) share this sessionStorage key, so a save merges into what is stored
   (only the changed person is written) instead of overwriting the other panes' entries. */
function drillSave(k){try{let d=DRILL;
  if(k){d={};try{d=JSON.parse(sessionStorage.getItem('chDrill')||'{}');}catch(e){} if(DRILL[k])d[k]=DRILL[k];else delete d[k];}
  sessionStorage.setItem('chDrill',JSON.stringify(d));}catch(e){}}
/* polls run only while this chat can be seen: the full page while multiview is off, a pane while it is on */
function chLive(){return document.visibilityState==='visible'&&!$('chp').hidden&&(PANE&&parent!==window?parent.mvOn===true:!mvOn);}
/* 2026-12-10: a chat started from a settings page ("Configure with Claude": worker_request + chatOpen(...,{starting:true}))
   remembers that page (localStorage cfgback:<name>, kept 14 days, so a reload keeps it): its header gets
   "<- Back to <page> settings", browser back returns there, and a "Done. Check <page> settings" banner shows once Claude
   has answered and is idle. Callers may also pass {back:{settings:'notif'}}. */
const CFG_LABELS={bots:'Bots & services',conn:'Chat apps',replies:'People & spaces',groups:'Groups & access',lease:'Active computer',
  sched:'Scheduled',know:'Knowledge',notif:'Notifications',safety:'Safety',logs:'Logs',keys:'Look & keys',workdirs:'Projects',stats:'Stats',about:'About'};
function cfgLabel(pg){const b=document.querySelector('.setnav [data-sub="'+pg+'"]');const t=b&&b.textContent.replace(/\s+/g,' ').trim();return t&&t.length<30?t:(CFG_LABELS[pg]||pg);}
function cfgBackOf(name){try{const v=JSON.parse(localStorage.getItem('cfgback:'+name)||'null');
  if(v&&v.page&&Date.now()-(v.t||0)<14*864e5)return v;}catch(e){}return null;}
function cfgBackSet(name,page){if(!name||!page)return;try{localStorage.setItem('cfgback:'+name,JSON.stringify({page,label:cfgLabel(page),t:Date.now()}));}catch(e){}}
let CFGB_GO=null;
function cfgRefresh(pg){try{if((pg==='conn'||pg==='groups'||pg==='remote')&&typeof loadGroups==='function')loadGroups(true);}catch(e){}}
/* 2026-12-11: back on the page, the "Claude is changing this now" banner reads FRESH chat states at once (it kept the
   start-time "starting" for up to 20 s after the chat said Done) */
function cfgShow(pg){try{go(pg);}catch(e){} cfgRefresh(pg);
  try{if(typeof loadActivity==='function'&&typeof cfgBanner==='function')Promise.resolve(loadActivity()).then(cfgBanner,()=>{});}catch(e){}}
function cfgGoBack(){
  const b=CH.cfgBack; if(!b)return;
  if(!PANE&&history.state&&history.state.chat){CFGB_GO=b.page;history.back();return;}  // the popstate handler finishes it
  chatClose(true); cfgShow(b.page);
}
document.addEventListener('click',e=>{const b=e.target.closest&&e.target.closest('[data-cfgback]');if(!b)return;e.preventDefault();cfgGoBack();});
/* 2026-12-10 start progress: from Start/Send until Claude's first reply the chat shows the steps (server
   dashboard/startprog.py, field "start" of /api/chat): a spinner + seconds on the running step, polled every 1.5 s
   ONLY while it starts (max 3 min), a plain failure line with the next step, the stuck card when a screen waits. */
const STP_SEEN={};
/*@@TIPS@@*/
/* game-loading feel (2026-12-10): a friendly line every ~3 s, a tip every ~6 s (random order, no repeat until all shown) */
const STPF={line:0,tip:'',bag:[],n:0};
function stpNextTip(){if(!STPF.bag.length){STPF.bag=STP_TIPS.slice();for(let i=STPF.bag.length-1;i>0;i--){const j=Math.floor(Math.random()*(i+1));[STPF.bag[i],STPF.bag[j]]=[STPF.bag[j],STPF.bag[i]];}}
  STPF.tip=STPF.bag.pop();}
if(typeof STP_TIPS!=='undefined'&&STP_TIPS.length)stpNextTip();
/* 2026-12-10 ONE shared loader for every view that fetches before it can show anything (chat open, person view,
   multiview pane, Stats, Configure-with-Claude): ldrHtml(label) = spinner + label + a tip from dashboard/tips.py, the
   tip rotates every ~6 s with the same fade as the start strip (none under prefers-reduced-motion). Function
   declarations (hoisted) + try/catch around the tip list, so a caller that runs before this script part is safe. */
function ldrTip(){try{if(!STPF.tip&&STP_TIPS.length)stpNextTip();return STPF.tip||'';}catch(e){return '';}}
function ldrHtml(label){const t=ldrTip();
  return '<div class="ldr" role="status" aria-live="polite"><div class="ldr-h"><span class="spin" aria-hidden="true"></span>'+esc(label||'Loading\u2026')+'</div>'+
    (t?'<div class="ldr-tip"><b>Tip:</b> '+esc(t)+'</div>':'')+'</div>';}
function ldrRotate(){const els=[...document.querySelectorAll('.ldr-tip')].filter(e=>e.offsetParent!==null); if(!els.length)return;
  try{stpNextTip();}catch(e){return;}
  const html='<b>Tip:</b> '+esc(STPF.tip), rm=matchMedia('(prefers-reduced-motion: reduce)').matches;
  els.forEach(el=>{if(rm){el.innerHTML=html;return;} el.classList.add('out');setTimeout(()=>{el.innerHTML=html;el.classList.remove('out');},250);});}
setInterval(()=>{if(document.visibilityState==='visible')ldrRotate();},6000);
function stpFunHtml(){return '<div class="stp-fun"><div class="stp-line" id="stpLine">'+esc(STP_LINES[STPF.line%STP_LINES.length])+'</div>'+
  '<div class="stp-tip" id="stpTip"><b>Tip:</b> '+esc(STPF.tip)+'</div></div>';}
function stpSwap(id,html){const el=document.getElementById(id);if(!el)return;
  if(matchMedia('(prefers-reduced-motion: reduce)').matches){el.innerHTML=html;return;}
  el.classList.add('out');setTimeout(()=>{el.innerHTML=html;el.classList.remove('out');},250);}
function stpFunTick(){STPF.n++;
  if(STPF.n%3===0){STPF.line++;stpSwap('stpLine',esc(STP_LINES[STPF.line%STP_LINES.length]));}
  if(STPF.n%6===0){stpNextTip();stpSwap('stpTip','<b>Tip:</b> '+esc(STPF.tip));}}
function stpLocal(){const n=Math.floor(Date.now()/1000);return {active:true,local:true,t:n,elapsed:0,steps:[
  {key:'saved',label:'Request saved',state:'done',secs:0},{key:'worker',label:'Starting worker',state:'run',secs:0,detail:'waiting for the Team Requests bot'},
  {key:'claude',label:'Claude starting',state:'wait',secs:0},{key:'reading',label:'Reading your setup',state:'wait',secs:0}]};}
function stpAge(p){return p&&p.at?Math.max(0,Math.floor((Date.now()-p.at)/1000)):0;}
function stpShort(p){
  if(!p||!(p.active||p.fail))return '';
  if(p.fail)return 'Start failed: '+p.fail.title;
  const c=(p.steps||[]).find(x=>['run','stuck','fail'].includes(x.state)); if(!c)return '';
  return c.state==='stuck'?'Waiting on a screen':c.label+' \u00b7 '+(c.secs+stpAge(p))+'s';
}
function stpHtml(p){
  if(!p||!(p.active||p.fail))return '';
  const a=stpAge(p), ic={done:'\u2713',fail:'\u2715',stuck:'!',run:'<span class="spin" aria-hidden="true"></span>',wait:''};
  let h='<div class="stp" id="stp" role="status" aria-live="polite"><div class="stp-h">'+(p.fail?'Could not start':p.stuck?'Claude is waiting on a screen':'Starting your chat\u2026')+
    '<span class="stp-tot" data-stpt="'+(p.elapsed||0)+'">'+((p.elapsed||0)+(p.fail?0:a))+'s</span></div><ol>';
  (p.steps||[]).forEach(x=>{const run=x.state==='run';
    h+='<li class="'+x.state+'"><span class="ic">'+(ic[x.state]||'')+'</span><span>'+esc(x.label)+'</span><span class="sec"'+(run?' data-stps="'+x.secs+'"':'')+'>'+
      (x.state==='wait'?'':(x.secs+(run?a:0))+'s')+'</span>'+(x.detail&&x.state!=='done'&&!(x.state==='fail'&&p.fail&&x.detail===p.fail.title)?'<span class="det">'+esc(x.detail)+'</span>':'')+'</li>';});
  h+='</ol>';
  if(p.fail)h+='<div class="stp-f"><b>'+esc(p.fail.title)+'</b>'+esc(p.fail.next||'')+
    (p.fail.again&&CH.name?'<div><button type="button" class="btn sm" data-stp-again="1">Start again</button></div>':'')+'</div>';
  else if(p.stuck)h+='<div class="stp-n">Answer the card below and it goes on.</div>';
  else if((p.elapsed||0)+a>180)h+='<div class="stp-n">Taking longer than usual. It keeps going; this view refreshes every few seconds.</div>';
  if(!p.fail&&!p.stuck)h+=stpFunHtml();
  return h+'</div>';
}
document.addEventListener('click',e=>{const b=e.target.closest&&e.target.closest('[data-stp-again]');if(!b)return;
  e.preventDefault();e.stopPropagation();startAgain(CH.name,CH.host||'',b);});
/* tick the seconds once a second without re-rendering the chat; fast poll while starting */
let STP_TICK=null;
function stpTick(){
  const live=CH.start&&CH.start.active&&!CH.start.fail&&CH.mode!=='person';
  if(!live){clearInterval(STP_TICK);STP_TICK=null;return;}
  if(!STP_TICK)STP_TICK=setInterval(()=>{const p=CH.start,el=document.getElementById('stp');if(!p||!el){stpTick();return;}
    const a=stpAge(p);el.querySelectorAll('[data-stps]').forEach(x=>x.textContent=(+x.dataset.stps+a)+'s');
    const t=el.querySelector('[data-stpt]');if(t)t.textContent=(+t.dataset.stpt+a)+'s';stpFunTick();stpRow();},1000);
}
function stpRow(){  // the open chat's row in the chat list follows the strip
  const w=wsOf(CH.name,CH.host)[0]; if(!w)return; const v=stpShort(CH.start);
  if(!v&&!w.startp)return;
  const r=document.querySelector('.rc[data-k="o:'+CSS.escape((CH.host||'')+':'+CH.name)+'"] .rc-pv');
  w.startp=v; if(r)r.innerHTML=preview(w);
}
function stpFast(){  // poll every 1.5 s while a chat starts, max 3 min from when this page first saw it
  const p=CH.start; if(!p||!p.active||p.fail||CH.mode==='person')return;
  const k=CH.name+'@'+CH.host; STP_SEEN[k]=STP_SEEN[k]||Date.now(); if(Date.now()-STP_SEEN[k]>180000)return;
  clearTimeout(CH.stpT); const g=CH.gen; CH.stpT=setTimeout(()=>{if(g===CH.gen&&chLive())chPoll(false);},1500);
}
function chatOpen(name,host,opts){
  if(!name)return;
  // 2026-12-10: started from a settings page -> remember the page for the way back
  let cfgFrom=opts&&opts.back&&opts.back.settings||'';
  if(cfgFrom)opts=Object.assign({},opts,{back:null});
  else if(opts&&opts.starting&&typeof sec!=='undefined'&&sec==='settings'&&typeof sub!=='undefined')cfgFrom=sub;
  if(cfgFrom)cfgBackSet(name,cfgFrom);
  if(opts&&opts.back&&opts.back.person){DRILL[opts.back.person.name]={name,host:host||''};drillSave(opts.back.person.name);}
  CH.parked=null;
  const same=CH.name===name&&CH.host===(host||'');
  let hit=null;
  if(!same){chCacheSave(); if(!(opts&&(opts.starting||opts.fresh)))hit=chCacheTake(name,host);}
  if(typeof go==='function'&&sec!=='chats')go('chats',true);
  if(!same&&!(opts&&opts.person))try{seenOnOpen(name,host||'');markSeenWs(wsOf(name,host||''));}catch(e){}
  if(hit){const st=hit.st;
    Object.assign(CH,st,{gen:CH.gen+1,timer:CH.timer,ctimer:CH.ctimer,loading:false,back:opts&&opts.back||null});
    if(opts&&opts.person){CH.person=opts.person;CH.tasks=opts.tasks||CH.tasks;CH.ptab=opts.ptab||CH.ptab;
      const have=new Set(CH.srcs.map(x=>x.name+'@'+x.host));(opts.srcs||[]).forEach(x=>{if(!have.has(x.name+'@'+x.host))CH.srcs.push(x);});}
    $('chpInfo').hidden=true; $('chpMenu').hidden=true;
    $('chpBody').replaceChildren(hit.frag); $('chpIn').value=(chDraft[name]||'');}
  else if(!same){Object.assign(CH,{name,host:host||'',label:null,lastScroll:0,lastBottom:true,items:[],chat:[],order:null,lim:80,live:false,busy:false,dialog:null,lastChat:0,fold:{},
      target:'claude',stick:true,gen:CH.gen+1,mode:opts&&opts.person?'person':'single',person:opts&&opts.person||null,srcs:opts&&opts.srcs||[],
      ri:opts&&opts.ri||0,resumable:false,resumed:null,newWorker:false,info:false,starting:!!(opts&&opts.starting),
      stop:'',older:[],back:opts&&opts.back||null,ptab:opts&&opts.ptab||'timeline',tasks:opts&&opts.tasks||[]});
    $('chpInfo').hidden=true; $('chpMenu').hidden=true;
    try{CH.seen=+localStorage.getItem(seenKey())||0;}catch(e){CH.seen=0;}
    CH.start=null; if(opts&&opts.starting){CH.start=Object.assign(stpLocal(),{at:Date.now()});$('chpBody').innerHTML=stpHtml(CH.start);stpTick();} else chSkeleton();
    $('chpIn').value=(chDraft[name]||'');}
  CH.cfgBack=CH.mode==='person'?null:cfgBackOf(name);
  $('chp').hidden=false; $('chp').classList.toggle('hasback',!!CH.back); document.body.classList.add('chp-open');  // side panel: no scrim, the list stays scrollable
  if(hit){const b=$('chpBody'), put=()=>{b.scrollTop=hit.bottom?b.scrollHeight:hit.scroll;};
    CH.stick=hit.bottom; put(); requestAnimationFrame(put);
    chHeader(); chTargets();
    if(CH.mode==='person'&&CH.srcs.some(x=>!x.loaded))chPoll(true); else chPoll(false);
    if(Date.now()-(CH.chatAt||0)>30000)chThread();}
  else{chHeader(); chTargets(); chPoll(true); if(!same)chThread();}
  clearInterval(CH.timer); CH.timer=setInterval(()=>{if(chLive())chPoll(false);},3000);
  clearInterval(CH.ctimer); CH.ctimer=setInterval(()=>{if(chLive())chThread();},30000);
  const h='#chats/chat/'+encodeURIComponent(name)+(host?'@'+host:'');
  // a multiview pane never pushes history: the entries of several iframes share one back stack
  try{if(cfgFrom&&!PANE&&!(history.state&&history.state.chat))history.pushState({chat:1,cfg:1},'',h);  // back = the settings page
    else if(narrow.matches&&!PANE&&opts&&opts.back&&!(history.state&&history.state.task))history.pushState({chat:1,task:1},'',h);
    else if(narrow.matches&&!PANE&&!(history.state&&history.state.chat))history.pushState({chat:1},'',h);else history.replaceState(history.state,'',h);}catch(e){}
  document.body.classList.add('conv-open'); markSel();
  setTimeout(()=>{if(!narrow.matches&&!$('chpIn').disabled)$('chpIn').focus();},250);
}
const chDraft={};
/* 2026-12-07: a tab tap on a phone PARKS the open chat (hidden, DOM + messages kept, polls pause because the panel is
   hidden); Chats un-parks it at once and fetches only what is new (chPoll deltas), no reload/skeleton. */
function chatPark(){
  if($('chp').hidden||!CH.name)return;
  chMarkSeen(); const b=$('chpBody');
  CH.parked={hash:location.hash,scroll:CH.lastScroll||0,bottom:CH.lastBottom!==false};
  $('chp').hidden=true; document.body.classList.remove('chp-open','conv-open'); markSel();
}
function chatUnpark(){
  const p=CH.parked; if(!p||!CH.name)return false; CH.parked=null;
  $('chp').hidden=false; document.body.classList.add('chp-open','conv-open');
  try{history.replaceState(history.state,'',p.hash);}catch(e){}
  const b=$('chpBody'), put=()=>{b.scrollTop=p.bottom?b.scrollHeight:p.scroll;};
  CH.stick=p.bottom; put(); requestAnimationFrame(put); markSel(); chHeader(); chPoll(false);
  if(Date.now()-(CH.chatAt||0)>30000)chThread();
  return true;
}
function chatClose(fromPop){
  if($('chp').hidden||PANE)return;  // a multiview pane is closed by its x (parent page), never from inside
  if(!fromPop&&history.state&&history.state.chat){history.back();return;}  // phone: the browser back closes it too
  chMarkSeen(); clearInterval(CH.timer); clearInterval(CH.ctimer); CH.timer=CH.ctimer=null;
  chCacheSave();
  $('chp').hidden=true; document.body.classList.remove('chp-open','conv-open');
  try{history.replaceState(null,'','#'+(sec||'chats'));}catch(e){}
  CH.name=null; markSel(); if(lastAct)renderList(lastAct);
}
/* 2026-12-30: photos open in an in-app viewer; back (or tap / Esc / x) closes it and stays in the chat
   (in the installed phone app, leaving for the image and pressing back quit the app).
   2026-12-31: the viewer also plays videos and steps through a list (the chat's Media view): < > buttons, arrow keys, swipe. */
let PHV=null, PHL=null;
function lbIsVid(u){return /\.(mp4|m4v|mov|webm)(\?|#|$)/i.test(u||'');}
function lbFill(src,cap){
  const q=s=>String(s||'').replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;'), nav=PHL&&PHL.list.length>1;
  PHV.setAttribute('aria-label',cap||(lbIsVid(src)?'Video':'Photo'));
  PHV.innerHTML='<div class="lb-bar">'+(nav?'<span class="lb-n">'+(PHL.i+1)+' / '+PHL.list.length+'</span>':'')+'<a class="lb-a" href="'+q(src)+'" download title="Download">\u2913</a><a class="lb-a" href="'+q(src)+'" target="_blank" rel="noopener" title="Open full size">\u2197</a><button type="button" class="lb-x" title="Close (Esc)" aria-label="Close">\u00d7</button></div>'+
    '<div class="lb-wrap">'+(lbIsVid(src)?'<video src="'+q(src)+'" controls autoplay playsinline></video>':'<img src="'+q(src)+'" alt="'+q(cap)+'">')+
    (nav?'<button type="button" class="lb-nv lb-pv" aria-label="Previous">\u2039</button><button type="button" class="lb-nv lb-nx" aria-label="Next">\u203a</button>':'')+'</div>'+
    (cap?'<div class="lb-cap">'+q(cap)+'</div>':'');}
function lbStep(d){if(!PHV||!PHL||PHL.list.length<2)return; PHL.i=(PHL.i+d+PHL.list.length)%PHL.list.length; const it=PHL.list[PHL.i]; lbFill(it.src,it.cap);}
function lbOpen(src,cap,list,idx){
  if(PHV)lbClose();
  PHL=list&&list.length?{list,i:Math.max(0,idx||0)}:null;
  PHV=document.createElement('div'); PHV.className='lb-ov'; PHV.setAttribute('role','dialog');
  lbFill(src,cap);
  document.body.appendChild(PHV); document.body.classList.add('lb-open');
  PHV.addEventListener('click',e=>{if(e.target.closest('.lb-a'))return; if(e.target.closest('.lb-pv')){lbStep(-1);return;} if(e.target.closest('.lb-nx')){lbStep(1);return;}
    if(e.target.closest('.lb-x')||!e.target.closest('img,video')){e.preventDefault();lbBack();}});
  let sx=null,sy=0; PHV.addEventListener('touchstart',e=>{if(e.touches.length===1){sx=e.touches[0].clientX;sy=e.touches[0].clientY;}else sx=null;},{passive:true});
  PHV.addEventListener('touchend',e=>{if(sx===null)return;const t=e.changedTouches[0],dx=t.clientX-sx,dy=t.clientY-sy;sx=null;
    if(Math.abs(dx)>60&&Math.abs(dx)>2*Math.abs(dy)&&(!window.visualViewport||visualViewport.scale<=1.01))lbStep(dx<0?1:-1);},{passive:true});
  try{history.pushState(Object.assign({},history.state||{},{lb:1}),'');}catch(e){}
}
function lbClose(){if(!PHV)return; PHV.remove(); PHV=null; PHL=null; if(!GAL)document.body.classList.remove('lb-open');}
function lbBack(){if(!PHV)return; if(history.state&&history.state.lb)history.back(); else lbClose();}
document.addEventListener('keydown',e=>{if(PHV){if(e.key==='Escape'){e.preventDefault();lbBack();}else if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();lbStep(e.key==='ArrowLeft'?-1:1);}}
  else if(GAL&&e.key==='Escape'){e.preventDefault();galBack();}},true);
/* 2026-12-31: Media view of a chat (like a messenger app): chat menu "Media, files and links" -> full-screen page with
   tabs Media (photos + videos grid, newest first), Audio, Files, Links. Read from the whole transcript (GET /api/chat
   limit 3000; a person view = all its tasks): /shots/<file> paths and http(s) links. Tap a photo / video = the viewer,
   stepping through all of them. */
let GAL=null;
const GAL_IMG=/^(png|jpe?g|gif|webp|bmp|svg)$/i, GAL_VID=/^(mp4|m4v|mov|webm)$/i, GAL_AUD=/^(mp3|wav|ogg|oga|opus|m4a|aac|flac)$/i;
function galScan(items){
  const seen=new Set(), out=[];
  const add=(path,src,cap,x)=>{if(seen.has(src))return;seen.add(src);const nm=path.split('/').pop(), ext=(nm.split('.').pop()||'').toLowerCase();
    out.push({src,nm,ext,cap:cap||'',t:x.t||0,who:x.party||'',kind:GAL_IMG.test(ext)?'img':GAL_VID.test(ext)?'vid':GAL_AUD.test(ext)?'aud':'file'});};
  items.forEach(x=>{const tx=String(x.text||''); let m;
    const r1=/(?:!?\[([^\]\n]{0,200})\]\()?(\/shots\/[A-Za-z0-9._-]+\.[A-Za-z0-9]{2,5})\b/g;
    while((m=r1.exec(tx)))add(m[2],api(m[2]),m[1],x);
    const r3=/\bhttps?:\/\/[^\s<>()"'`]+[^\s<>()"'`.,;:!?*_]/g;
    while((m=r3.exec(tx))){const u=m[0];if(seen.has(u))continue;seen.add(u);out.push({src:u,nm:u.replace(/^https?:\/\//,''),ext:'',cap:'',t:x.t||0,who:x.party||'',kind:'link'});}});
  return out.sort((a,b)=>b.t-a.t);}
async function galOpen(){
  if(GAL)galClose();
  const srcs=CH.mode==='person'?(CH.srcs||[]).map(x=>({name:x.name,host:x.host||''})):[{name:CH.name,host:CH.host||''}];
  const title=CH.mode==='person'?((CH.person&&CH.person.name)||'Person'):(chLabel()||CH.name);
  GAL={tab:'media',list:[],title};
  const el=document.createElement('div'); el.className='gal-ov'; el.setAttribute('role','dialog'); el.setAttribute('aria-label','Media, files and links');
  el.innerHTML='<div class="gal-hd"><button type="button" class="gal-x" aria-label="Back">\u2190</button><div class="gal-t"><b></b><span class="small">Media, files and links</span></div></div>'+
    '<div class="gal-tabs" role="tablist"></div><div class="gal-b"><div class="chp-empty">Reading the whole chat\u2026</div></div>';
  el.querySelector('.gal-t b').textContent=title;
  GAL.el=el; document.body.appendChild(el); document.body.classList.add('lb-open');
  el.querySelector('.gal-x').onclick=()=>galBack();
  try{history.pushState(Object.assign({},history.state||{},{gal:1}),'');}catch(e){}
  let items=[], err='';
  for(const c of srcs.filter(c=>c.name)){
    try{const r=await fetch(api('/api/chat?name='+encodeURIComponent(c.name)+'&after=&limit=3000'+hostQ(c.host)));const d=await r.json();
      if(d.error)err=d.error; else items=items.concat(d.items||[]);}catch(e){err=''+e;}}
  if(!GAL||GAL.el!==el)return;
  if(!items.length)items=CH.items||[];
  GAL.list=galScan(items); GAL.err=err; galRender();}
function galRender(){
  if(!GAL)return; const L=GAL.list, el=GAL.el, q=s=>String(s||'').replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;');
  const by={media:L.filter(i=>i.kind==='img'||i.kind==='vid'),aud:L.filter(i=>i.kind==='aud'),file:L.filter(i=>i.kind==='file'),link:L.filter(i=>i.kind==='link')};
  const T=[['media','Media'],['aud','Audio'],['file','Files'],['link','Links']];
  el.querySelector('.gal-tabs').innerHTML=T.map(([k,n])=>'<button role="tab" data-g="'+k+'" aria-selected="'+(GAL.tab===k)+'">'+n+' <span>'+by[k].length+'</span></button>').join('');
  el.querySelectorAll('[data-g]').forEach(b=>b.onclick=()=>{GAL.tab=b.dataset.g;galRender();});
  const cur=by[GAL.tab], day=t=>t?new Date(t*1000).toLocaleDateString([],{day:'numeric',month:'short',year:'numeric'}):'';
  let h='';
  if(!cur.length)h='<div class="chp-empty">'+(GAL.err&&!L.length?q(GAL.err):'Nothing here yet in this chat.')+'</div>';
  else if(GAL.tab==='media'){let last=null;
    cur.forEach((it,i)=>{const d=day(it.t);if(d!==last){if(last!==null)h+='</div>';h+='<div class="gal-day">'+q(d)+'</div><div class="gal-grid">';last=d;}
      h+='<button type="button" class="gal-c" data-i="'+i+'" title="'+q(it.cap||it.nm)+'">'+(it.kind==='vid'?'<video src="'+q(it.src)+'#t=0.5" preload="metadata" muted playsinline></video><span class="gal-play">\u25b6</span>':'<img src="'+q(it.src)+'" alt="'+q(it.cap||it.nm)+'" loading="lazy">')+'</button>';});
    h+='</div>';}
  else if(GAL.tab==='aud')h=cur.map(it=>'<div class="gal-row"><div class="gal-rn">'+q(it.cap||it.nm)+'<span class="small"> \u00b7 '+q(day(it.t))+'</span></div><audio controls preload="none" src="'+q(it.src)+'"></audio></div>').join('');
  else if(GAL.tab==='file')h=cur.map(it=>'<a class="gal-row gal-f" href="'+q(it.src)+'" target="_blank" rel="noopener" download="'+q(it.nm)+'"><span class="gal-ext">'+q(it.ext.toUpperCase())+'</span><span class="gal-rn">'+q(it.cap||it.nm)+'<span class="small"> \u00b7 '+q(day(it.t))+'</span></span></a>').join('');
  else h=cur.map(it=>'<a class="gal-row gal-l" href="'+q(it.src)+'" target="_blank" rel="noopener noreferrer"><span class="gal-rn">'+q(it.nm)+'</span><span class="small">'+q(day(it.t))+'</span></a>').join('');
  const b=el.querySelector('.gal-b'); b.innerHTML=h;
  b.querySelectorAll('.gal-c').forEach(c=>c.onclick=()=>{const i=+c.dataset.i, list=by.media.map(x=>({src:x.src,cap:x.cap||x.nm}));lbOpen(list[i].src,list[i].cap,list,i);});}
function galClose(){if(!GAL)return; GAL.el.remove(); GAL=null; if(!PHV)document.body.classList.remove('lb-open');}
function galBack(){if(!GAL)return; if(history.state&&history.state.gal&&!history.state.lb)history.back(); else galClose();}
document.addEventListener('click',e=>{
  if(e.defaultPrevented||e.button||e.ctrlKey||e.metaKey||e.shiftKey)return;
  const a=e.target.closest&&e.target.closest('a[href]'); if(!a||PHV&&PHV.contains(a))return;
  const img=a.querySelector('img'), href=a.getAttribute('href')||'';
  if(!img&&!/\.(png|jpe?g|gif|webp|bmp|svg)(\?|#|$)/i.test(href))return;
  if(img&&/\.(mp4|m4v|mov|webm|pdf|json|mp3|wav|m4a|ogg)(\?|#|$)/i.test(href))return;
  e.preventDefault(); lbOpen(href,(img&&img.getAttribute('alt'))||a.getAttribute('title')||'');
},true);
addEventListener('popstate',()=>{
  if(PHV){lbClose();return;}
  if(GAL){galClose();return;}
  if(CFGB_GO){const pg=CFGB_GO;CFGB_GO=null;if(!$('chp').hidden)chatClose(true);cfgShow(pg);return;}
  if($('chp').hidden)return; if(CH.back)backToPerson();
  else if(CH.cfgBack&&!PANE){const pg=CH.cfgBack.page;chatClose(true);cfgShow(pg);}  // 2026-12-10: back to the settings page
  else chatClose(true);});
function backToPerson(){const b=CH.back; if(!b)return; chMarkSeen(); delete DRILL[b.person.name]; drillSave(b.person.name); chatOpenPerson(b.person,{ptab:'tasks',top:true});}
function chBack(){if(CH.back){if(history.state&&history.state.task)history.back();else backToPerson();}else chatClose();}
function chMarkSeen(){
  try{if(CH.mode==='person')markSeenWs([].concat(...(CH.srcs||[]).map(x=>wsOf(x.name,x.host))));else if(CH.name)markSeenWs(wsOf(CH.name,CH.host));}catch(e){}
  const all=CH.items.concat(CH.chat); const t=Math.max(0,...all.map(x=>x.t||0));
  if(t>CH.seen){CH.seen=t;try{localStorage.setItem(seenKey(),String(t));}catch(e){}}
}
const WORD={'needs you':'Waiting for you',working:'Working',starting:'Starting',idle:'Ready',done:'Done',ended:'Stopped',stopped:'Stopped'};
function tgt(){
  if(CH.mode==='person'){const x=CH.srcs[CH.ri]||CH.srcs[0]||{};
    return {name:x.name,host:x.host||'',order:x.order||{},live:!!x.live,dialog:x.dialog,stuck:x.stuck,ask:x.ask,resumable:x.resumable,busy:x.busy,status:x.status,stop:x.stop||''};}
  return {name:CH.name,host:CH.host,order:CH.order||{},live:CH.live,dialog:CH.dialog,stuck:CH.stuck,ask:CH.ask,resumable:CH.resumable,busy:CH.busy,status:(CH.order||{}).status,stop:CH.stop||''};
}
/* 2026-12-07 names2: a task the owner named shows as "<owner> (Name)" ("Alex (Name)" for a teammate's): label = the
   server's orders/<ORDER>-name.txt (card field "label"); CH.label = the open chat's, fresh from /api/chat. */
function dashPfxRx(){return new RegExp(ownerRx().source+' \\(from the dashboard\\):\\s*');}
function dashAnsRx(){return new RegExp(ownerRx().source+"'s answer \\(sent from the dashboard\\):\\s*");}
function nmLab(who,label){const w=(who||'').trim();return (!w||ownerRx().test(w)||/^you$/i.test(w)?OWNER:firstName(w))+' ('+label+')';}
/* Home's USER column / topology: "<owner> (Name)" stays whole, everything else is the first name as before */
function userOf(who){who=who||'';return /^\S+ \(.+\)$/.test(who)&&!/\((dashboard|sessions)\)$/.test(who)?who:firstName(who);}
function labOf(name,host){
  if(!lastAct)return '';
  const w=(lastAct.workers||[]).find(x=>x.name===name&&(x.host||'')===(host||''))||(lastAct.sessions||[]).find(x=>x.name===name&&(x.host||'')===(host||''));
  return w&&w.label||'';}
function canRename(name){return /^ORDER-/.test(name||'')||!!(lastAct&&(lastAct.sessions||[]).some(x=>x.name===name));}
function chLabel(){return CH.label!=null?CH.label:labOf(CH.name,CH.host);}
function chatWho(o,name){const lab=CH.mode==='person'?'':chLabel(); if(lab)return nmLab(o&&o.who,lab);
  return o&&o.who?(ownerRx().test(o.who)?OWNER+' (dashboard)':o.who):name;}
/* Rename… (chat header menu, Tasks rows): empty = remove the name. Goes to the host that owns each order. */
async function renameAsk(list,cur){
  list=(list||[]).filter(x=>x&&canRename(x.name)); if(!list.length)return;
  const v=prompt('Name for this chat. It shows as "'+OWNER+' (Name)".\nLeave empty to remove the name.',cur||'');
  if(v===null)return;
  let ok=0,msg='';
  for(const x of list){
    try{const j=await actPost({action:'order_rename',name:x.name,host:x.host||'',title:v});
      if(j.ok){ok++;const lab=j.label||'';
        if(lastAct)(lastAct.workers||[]).concat(lastAct.sessions||[]).forEach(w=>{if(w.name===x.name&&(w.host||'')===(x.host||''))w.label=lab;});
        if(CH.mode!=='person'&&CH.name===x.name&&(CH.host||'')===(x.host||''))CH.label=lab;}
      msg=j.msg||msg;}
    catch(e){msg=''+e;}
  }
  toast(ok?(v.trim()?'Renamed':'Name removed'):(msg||'Rename failed'));
  if(!ok||!lastAct)return;
  try{renderActivity(lastAct);}catch(e){}
  if(CH.mode==='person'){  // the group this order belongs to changed: reopen the person view it is in now
    const p=people((lastAct.workers||[]).filter(w=>w.kind==='order')).find(p=>p.ws.some(w=>w.name===list[0].name&&(w.host||'')===(list[0].host||'')));
    if(p)chatOpenPerson(p,{ptab:CH.ptab,top:true}); else chatClose();}
  else if(CH.name)chHeader();
}
function chHeader(){
  const t=tgt(), o=t.order||{};
  let title, sub, av, avc, tip='';
  if(CH.mode==='person'){const p=CH.person; title=p.name; av=(p.name[0]||'?').toUpperCase(); avc=ppColor(p.name);
    const n=CH.tasks.length||CH.srcs.length; sub=grpBadge(p.name,'')+n+' conversation'+(n>1?'s':'');}
  else{title=chatWho(o,CH.name); av=(title[0]||'C').toUpperCase(); avc=o.who?ppColor(title):'var(--p-claude)';
    const st=t.busy?'working':!t.live?(CH.starting?'starting':t.stop==='finished'||o.status==='done'?'done':'stopped'):t.dialog?'needs you':'idle';
    const pc={working:'work',starting:'work','needs you':'needs',idle:'idle'}[st]||'end';
    sub='<span class="pill-st '+pc+'">'+esc(WORD[st]||st)+'</span>'+(t.live&&CH.hint?' <span class="chp-hint2">'+esc(CH.hint)+'</span>':'')+(o.where?' · '+esc(o.where.replace(/^dashboard, re /,'about ')):'')+
      '';
    /* 2026-12-07 dense: a multiview pane has ONE slim header row: name, group dot, tiny state pill, live hint; the rest is the tooltip */
    if(PANE){tip=[WORD[st]||st,!t.live&&t.stop==='crash'?'stopped by a computer restart':'',t.live&&CH.hint||'',o.where||'',CH.name,CH.host||HOST,CH.resumed?'restarted '+nptTime(CH.resumed):''].filter(Boolean).join(' \u00b7 ');
      if(!chLabel()&&o.who)title=firstName(o.who)+': '+shortTitle((lastAct&&lastAct.workers||[]).find(w=>w.name===CH.name&&(w.host||'')===(CH.host||''))||{ask:o.ask,name:CH.name});
      sub='<span class="pill-st '+pc+'">'+esc(st==='needs you'?'waiting':st==='idle'?'ready':st)+'</span>'+(t.live&&CH.hint?'<span class="chp-hint2">'+esc(CH.hint)+'</span>':'');}}
  if(CH.mode!=='person')sub=schedIcon(((lastAct&&lastAct.workers||[]).find(w=>w.name===CH.name&&(w.host||'')===(CH.host||''))||{}).sched)+grpBadge(o.who||title,o.where)+sub;
  if(CH.resumed&&CH.mode!=='person'&&!PANE)sub+=' · restarted '+nptTime(CH.resumed);
  // 2026-12-07: the order / session id always, small; click copies it
  if(CH.mode!=='person'&&CH.name&&title!==CH.name)sub+='<button type="button" class="chp-oid" data-oid="'+esc(CH.name)+'" title="Copy '+esc(CH.name)+'">'+esc(CH.name.replace(/^TEAMS-/,'Teams '))+'</button>';
  if(PANE&&CH.mode==='person')sub=grpBadge(CH.person.name,'');
  $('chpTitle').title=PANE?(CH.mode==='person'?title:title+' \u00b7 '+tip):''; $('chpSub').title=PANE?tip:'';
  $('chpTitle').textContent=title; $('chpAv').textContent=av; $('chpAv').style.background=avc; $('chpSub').innerHTML=sub;
  $('chpActs').innerHTML=t.live&&t.busy?'<button class="chp-btn stop" data-ca="stop" title="Interrupt Claude"><svg viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="6" width="12" height="12" rx="2"/></svg><span class="lb">Stop</span></button>':'';
  if(CH.cfgBack&&CH.mode!=='person'&&!PANE)$('chpActs').insertAdjacentHTML('afterbegin','<button type="button" class="btn sm primary cfgback" data-cfgback title="Back to the '+esc(CH.cfgBack.label||cfgLabel(CH.cfgBack.page))+' settings page">\u2190 <span class="lbx">Back to </span><span class="lbp">'+esc(CH.cfgBack.label||cfgLabel(CH.cfgBack.page))+'</span><span class="lbx"> settings</span><span class="lbs">Settings</span></button>');
  $('chpActs').querySelectorAll('[data-ca]').forEach(b=>b.onclick=()=>chKey('Escape'));
  // details (info icon): ids, host, where, sources
  $('chpInfo').innerHTML=CH.mode==='person'?CH.srcs.map(x=>'<div><b>'+esc(x.name)+'</b> · '+esc(x.host||HOST)+' · '+esc(WORD[x.status]||x.status||'')+'<br><span>'+esc(x.ask||'')+'</span></div>').join(''):
    '<div><b>'+esc(CH.name)+'</b> on the '+esc(CH.host||HOST)+'</div>'+(o.where?'<div>Where: '+esc(o.where)+'</div>':'')+(o.ask?'<div>Ask: '+esc(o.ask)+'</div>':'')+
    '<label class="row small" style="margin-top:6px"><input type="checkbox" id="chpTags"'+(CH.info?' checked':'')+'> show message sources</label>';
  const tg=$('chpTags'); if(tg)tg.onchange=()=>{CH.info=tg.checked;$('chp').classList.toggle('tags',CH.info);};
  // menu (secondary actions)
  const m=[]; if(o.link)m.push('<a role="menuitem" href="'+esc(o.link)+'" target="_blank" rel="noopener noreferrer">Open in Google Chat</a>');
  if(t.live&&t.dialog)m.push('<button role="menuitem" data-m="clear">Remove from Waiting for you</button>');
  if(t.live)m.push('<button role="menuitem" data-m="esc">Send Esc (interrupt)</button>');
  if(/^ORDER-/.test(t.name||''))m.push('<button role="menuitem" data-m="new">Start fresh instead (new worker)</button>');
  // names2: Rename… = "<owner> (Name)". A person view: only when it is ONE named group or a single task
  let rn=null;
  if(CH.mode==='person'){const ts=(CH.tasks||[]).filter(w=>canRename(w.name)), l0=ts.length&&ts[0].label||'';
    if(ts.length&&(ts.length===1||(l0&&ts.every(w=>(w.label||'')===l0))))rn={list:ts.map(w=>({name:w.name,host:w.host||''})),cur:l0};}
  else if(canRename(CH.name))rn={list:[{name:CH.name,host:CH.host||''}],cur:chLabel()};
  if(rn)m.push('<button role="menuitem" data-m="rename">Rename\u2026</button>');
  if(CH.mode!=='person'&&canRemove(CH.name)){m.push('<button role="menuitem" data-m="archive">Archive</button>');
    m.push('<button role="menuitem" class="danger" data-m="delete">Delete\u2026</button>');}
  if(CH.name||CH.mode==='person')m.push('<button role="menuitem" data-m="media">Media, files and links</button>');  // 2026-12-31
  if(PANE){m.push('<button role="menuitem" data-m="info">Details</button>');m.push('<button role="menuitem" data-m="max">Maximize / restore pane</button>');}
  else m.push('<button role="menuitem" data-m="close">Close chat</button>');
  $('chpMenu').innerHTML=m.join('');
  $('chpMenu').querySelectorAll('[data-m]').forEach(b=>b.onclick=()=>{$('chpMenu').hidden=true;const k=b.dataset.m;
    if(k==='media')galOpen(); else if(k==='clear')chClear(); else if(k==='esc')chKey('Escape'); else if(k==='close')chatClose(); else if(k==='info')$('chpInfo').hidden=!$('chpInfo').hidden;
    else if(k==='max'){try{parent.mvMaxToggle(PANE);}catch(e){}} else if(k==='rename')renameAsk(rn.list,rn.cur);
    else if(k==='new'){CH.newWorker=true;chHeader();chIn.focus();}
    else if(k==='archive')orderArchive(CH.name,CH.host||'',true); else if(k==='delete')orderDelete(CH.name,CH.host||'');});
  $('chpAsk').hidden=true;
  chTabs();
  $('chpWork').hidden=!t.busy||!!(CH.start&&CH.start.active&&CH.mode!=='person'); $('chpWorkT').textContent='Claude is working...';
  const d=t.dialog;
  if(t.live&&t.ask&&(t.ask.questions||[]).length&&!IV_DONE.has(t.ask.id)){ivInit(t.ask);ivRender();}
  else if(stuckOf(t)){IV=null;const sk=stuckOf(t);stuckRender(sk.s,sk.t);}
  else if(t.live&&d&&(d.options||[]).length){IV=null;$('chpDlg').hidden=false;
    $('chpDlg').innerHTML='<div class="q">'+esc(d.question)+'</div><div class="o">'+d.options.map(k=>'<button class="btn sm" data-k="'+esc(k)+'">'+esc(k)+'</button>').join('')+
      '<button class="btn sm ghost" data-k="Escape">Cancel</button><span class="small" style="margin-left:8px">or press the number key</span></div>';
    $('chpDlg').querySelectorAll('[data-k]').forEach(b=>b.onclick=()=>chKey(b.dataset.k));}
  else{$('chpDlg').hidden=true;IV=null;STK=null;}
  chComposer();
}
function chTabs(){
  // 2026-12-10 tl2: the person view is ONE conversations list (cards); the Timeline | Tasks tabs are gone
  const person=CH.mode==='person', tasks=false;
  $('chpTabs').hidden=true;
  if(person){const n=CH.tasks.length;
    $('chpTabs').innerHTML='<button role="tab" data-pt="timeline" aria-selected="'+(!tasks)+'">Timeline</button><button role="tab" data-pt="tasks" aria-selected="'+tasks+'">Tasks ('+n+')</button>';
    $('chpTabs').querySelectorAll('[data-pt]').forEach(b=>b.onclick=()=>{CH.ptab=b.dataset.pt;chTabs();chComposer();});}
  $('chpTasks').hidden=!tasks; $('chpBody').hidden=tasks; $('chp').classList.toggle('tasksv',tasks);
  if(tasks)$('chpTasks').innerHTML=CH.tasks.map((w,i)=>{const c=stCls(w), word=c==='work'?'Working':c==='needs'?(w.crashed?'Stopped by restart':'Waiting for you'):w.live?'Ready':(w.stop==='finished'||w.status==='done'?'Finished':'Stopped');
    return '<div class="tk" role="button" tabindex="0" data-ti="'+i+'"><div class="tk-m"><div class="tk-t" title="'+esc(plain(w.ask||''))+'">'+esc(shortTitle(w))+'</div>'+
      '<div class="tk-s"><span class="pill-st '+c+'">'+esc(word)+'</span> <span class="small">'+rowTime(lastMsg(w).t)+'</span></div></div>'+
      (canRename(w.name)?'<button class="btn sm ghost tk-rn" data-rn="'+i+'" title="Name this task: it then shows as its own chat, '+esc(OWNER)+' (Name)">Rename</button>':'')+'<span class="tk-go" aria-hidden="true">&rsaquo;</span></div>';}).join('')||'<div class="chp-empty">No tasks.</div>';
  $('chpTasks').querySelectorAll('[data-rn]').forEach(b=>b.onclick=e=>{e.stopPropagation();const w=CH.tasks[+b.dataset.rn];renameAsk([{name:w.name,host:w.host||''}],w.label||'');});
  $('chpTasks').querySelectorAll('[data-ti]').forEach(r=>{r.onclick=()=>{const w=CH.tasks[+r.dataset.ti];chMarkSeen();
    chatOpen(w.name,w.host||'',{back:{person:CH.person}});};
    r.onkeydown=e=>{if(e.target!==r)return;if(e.key==='Enter'||e.key===' '){e.preventDefault();r.click();}};});
}
function chComposer(){
  const t=tgt(), o=t.order||{}, ended=!t.live&&!CH.starting&&!CH.newWorker;
  // 2026-12-05: a person view has no global composer: every thread card has its own "Reply in thread" box
  const footer=document.querySelector('#chp .chp-f'); footer.hidden=CH.mode==='person';
  $('chpPick').hidden=true;
  // To Claude / Chat as owner: 2026-12-07 also for an ended order (chat_post needs no live session), when it has a thread
  let h='';
  if(o.has_thread&&!CH.newWorker){const who=chatPeer(o);
    h='<button role="radio" data-t="claude" aria-checked="'+(CH.target==='claude')+'" title="Send to Claude">'+TG_C+'<span class="lb">Claude</span></button>'+
      (o.platform==='teams'?'<button role="radio" class="chat" data-t="chat" aria-checked="'+(CH.target==='chat')+'" title="Post in Microsoft Teams as '+esc(OWNER)+' \u2192 '+esc(firstName(who))+'">'+TG_T+'<span class="lb">Teams as '+esc(OWNER)+' \u2192 '+esc(firstName(who))+'</span></button>':
      '<button role="radio" class="chat" data-t="chat" aria-checked="'+(CH.target==='chat')+'" title="Post in Google Chat as '+esc(OWNER)+' \u2192 '+esc(firstName(who))+'">'+GCHAT_SVG+'<span class="lb">Chat as '+esc(OWNER)+' \u2192 '+esc(firstName(who))+'</span></button>');}
  else if(CH.target==='chat')CH.target='claude';
  $('chpTgt').innerHTML=h; $('chpTgt').hidden=!h;
  $('chpTgt').querySelectorAll('[data-t]').forEach(b=>b.onclick=()=>{CH.target=b.dataset.t;chComposer();chIn.focus();});
  // ended: one plain status line + a normal composer; Send restarts the chat
  const canRestart=t.resumable||/^ORDER-/.test(t.name||''), toChat=CH.target==='chat'&&!!o.has_thread;
  // 2026-12-07 dense: no "Finished" line (the header pill says done),
  // no "Sending will restart..." / "Posts into ... as you" hints: the placeholder carries the state. A pane shows no status line at all.
  const fin=t.stop==='finished'||o.status==='done';
  if(ended&&!fin&&!PANE){$('chpEnded').hidden=false;
    $('chpEnded').textContent=t.stop==='crash'?'Stopped by a computer restart':'Stopped before finishing';}
  else $('chpEnded').hidden=true;
  $('chpRow').hidden=false;
  const ok=CH.newWorker||(CH.target==='chat'?!!o.has_thread:(t.live||(ended&&canRestart)));
  $('chpSend').disabled=!ok; chIn.disabled=!ok;
  chIn.placeholder=CH.newWorker?'What should the new worker do?':CH.starting?'Starting...':toChat?'Reply to '+firstName(chatPeer(o))+(o.platform==='teams'?' in Teams':' in Google Chat'):!ok?'This session has ended':
    ended&&canRestart?(t.resumable?(PANE?'Message Claude (restarts)':'Message Claude (restarts this chat)'):(PANE?'Message Claude (new worker)':'Message Claude (starts a new worker)')):'Message Claude';
  $('chpSend').classList.toggle('chat',toChat); $('chpRow').classList.toggle('chat',toChat);
  $('chpSend').title=toChat?(o.platform==='teams'?'Post in Teams as '+OWNER:'Post in Google Chat as '+OWNER):'Send to Claude';
  const rh=CH.newWorker?(PANE?'new worker':'Starts a new worker with this chat\'s context.')+' <button type="button" class="btn sm ghost" id="chpNwX">Cancel</button>':'';
  $('chpRH').hidden=!rh; $('chpRH').innerHTML=rh;
  const x=$('chpNwX'); if(x)x.onclick=e=>{e.preventDefault();CH.newWorker=false;chHeader();};
}
function chTargets(){chComposer();}
// 2026-12-07: the person on the other side of an order's Chat thread/DM ("Alex Example"), for the Chat-as-owner target
function chatPeer(o){o=o||{};const w=(o.where||'');
  const m=/(?:^|re )DM with ([^,]+)/.exec(w); if(m)return m[1].trim();
  if(o.about)return o.about; if(o.who&&!ownerRx().test(o.who))return o.who;
  return w.replace(/^dashboard, re /,'')||'the thread';}
// the id the server continues from: never an optimistic (tmp*) or still-queued (q*) bubble, the server does not know those
function afterId(items){const r=(items||[]).filter(x=>!/^(tmp|q\d)/.test(x.id));return r.length?r[Math.max(0,r.length-4)].id:'';}
// 2026-12-08: a login item gets one big button instead of a composer
function chLoginBar(d){
  // 2026-12-10 ("clicked it and nothing happened"): the button turns into a spinner, then the bar shows the live
  // keeper step from run/teams-login.json (login_state, polled with the chat): Starting / page open / Approve NN /
  // Signed in ✓ / Didn't stick (+ Try again).
  let bar=$('chpAct');
  const ls=d.login_state||null, a=d.login_action;
  if(!a&&!(ls&&ls.phase&&ls.phase!=='old')){if(bar)bar.remove();LB=null;return;}
  if(!bar){bar=document.createElement('div');bar.id='chpAct';bar.className='lgb';
    const f=document.querySelector('#chp .chp-f'); f.parentNode.insertBefore(bar,f);}
  const h=CH.host||d.host||'', ph=(ls&&ls.phase)||'waiting';
  if(LB&&LB.name!==CH.name)LB=null;
  // after a click: keep the spinner until the keeper reacts (phase leaves "waiting"/"failed") or 60 s pass
  if(LB&&LB.pending&&(ph!=='waiting'&&ph!=='failed'||Date.now()-LB.at>60000)){
    if(ph==='waiting'||ph==='failed')LB.note='The keeper did not react in 60 s: is the Teams keeper (bot-teams) running?';
    LB.pending=false;}
  const pend=LB&&LB.pending;
  const icon={starting:'<span class="spin"></span>',page:'<span class="spin"></span>',checking:'<span class="spin"></span>',
    approve:'<span class="lgb-num">'+esc((ls&&ls.number)||'')+'</span>',failed:'<span class="lgb-bad">!</span>'}[ph]||'';
  let html='';
  if(pend)html+='<button class="btn primary" disabled><span class="spin"></span> Starting sign-in…</button>';
  else if(a&&ph!=='signed_in')html+='<button class="btn primary" id="chpActGo">'+esc(ph==='failed'?'Try again':a.label)+'</button>';
  if(ls&&ls.label&&!(pend&&ph==='waiting'))html+='<span class="lgb-st '+esc(ph)+'">'+icon+esc(ls.label)+'</span>';
  else if(!pend&&a&&a.hint)html+='<span class="small">'+esc(a.hint)+'</span>';
  if(LB&&LB.note)html+='<span class="small lgb-note">'+esc(LB.note)+'</span>';
  bar.innerHTML=html;
  const go=$('chpActGo'); if(go)go.onclick=async()=>{
    LB={name:CH.name,pending:true,at:Date.now(),note:''}; chLoginBar(d);
    let r=null; try{r=await post({action:'session_send',name:CH.name,host:h,text:'OK'});}catch(e){r={ok:false,msg:''+e};}
    if(!(r&&r.ok)){LB={name:CH.name,pending:false,note:(r&&r.msg)||'failed'};chLoginBar(d);}
    [1500,4000,8000].forEach(t=>setTimeout(()=>chPoll(true),t));};
  if((pend||['starting','page','checking','approve'].includes(ph))&&!LB_T)LB_T=setTimeout(()=>{LB_T=null;if(/^LOGIN-/.test(CH.name||''))chPoll(true);},3000);
}
let LB=null, LB_T=null;
// 2026-12-08: delete one of my messages. Chat posts are deleted in Google Chat; a message already typed into
// Claude is hidden here and Claude is told to ignore it.
const DELMAP={};
function delBtn(e,me,o){
  // 2026-12-09: every message gets the right-click / long-press menu
  // (Copy); only my own messages also get Delete and the trash button.
  if(!e.id)return '';
  const pb=typeof pinBtn==='function'?pinBtn(e,o):'';  // pinned messages (dashboard/pinsui.py)
  const canDel=!(o.peek||/(^|:)ask$/.test(e.id||'')||/^(tmp|q\d)/.test(e.id||''))&&!!(e.msg||(me&&e.party==='owner'&&e.src!=='Chat'));
  DELMAP[e.id]=Object.assign(e,{canDel});
  if(!canDel)return pb+'<span hidden data-mid="'+esc(e.id)+'"></span>';
  return pb+'<button type="button" class="tag del" data-del="'+esc(e.id)+'" title="'+(e.msg?'Delete in Google Chat (the teammate stops seeing it)':'Remove (Claude already got it: it is told to ignore it)')+'" style="cursor:pointer;margin-left:6px">\u{1F5D1}</button>';
}
// right-click (desktop) or long-press (phone) on one of my messages: a small menu (Copy / Delete), not a browser popup
const mid=bb=>{const d=bb&&bb.querySelector('[data-del],[data-mid]');return d?(d.dataset.del||d.dataset.mid):null;};
document.addEventListener('contextmenu',ev=>{const bb=ev.target.closest('.bb'), id=mid(bb);
  if(!id||ev.target.closest('a,input,textarea'))return; ev.preventDefault(); msgMenu(id,ev.clientX,ev.clientY);});
let lpT=null;
document.addEventListener('touchstart',ev=>{const bb=ev.target.closest('.bb'), id=mid(bb); if(!id)return;
  const t=ev.touches[0], x=t.clientX, y=t.clientY; lpT=setTimeout(()=>{lpT=null;msgMenu(id,x,y);},550);},{passive:true});
['touchend','touchmove','touchcancel'].forEach(t=>document.addEventListener(t,()=>{if(lpT){clearTimeout(lpT);lpT=null;}},{passive:true}));
document.addEventListener('click',ev=>{
  const b=ev.target.closest('[data-del]'); if(b){ev.preventDefault();ev.stopPropagation();const r=b.getBoundingClientRect();msgMenu(b.dataset.del,r.left,r.bottom+4);return;}
  if(!ev.target.closest('#msgMenu'))msgMenuClose();});
document.addEventListener('keydown',ev=>{if(ev.key==='Escape'&&$('msgMenu')){ev.stopPropagation();msgMenuClose();}},true);
window.addEventListener('scroll',()=>msgMenuClose(),true);
if(!document.getElementById('msgMenuCss')){const st=document.createElement('style');st.id='msgMenuCss';st.textContent=
  '#msgMenu{position:fixed;z-index:9999;min-width:240px;max-width:320px;background:var(--surface,#0d141b);color:var(--text,#e6edf3);'+
  'border:1px solid var(--border,#2a3a48);border-radius:12px;box-shadow:0 12px 32px rgba(0,0,0,.45);padding:6px;font:14px system-ui,sans-serif;animation:mmIn .12s ease-out}'+
  '@keyframes mmIn{from{opacity:0;transform:scale(.96)}to{opacity:1;transform:none}}'+
  '#msgMenu .mm-pv{padding:6px 10px 8px;color:var(--muted,#8b98a5);font-size:12px;border-bottom:1px solid var(--border,#2a3a48);margin-bottom:4px;'+
  'white-space:nowrap;overflow:hidden;text-overflow:ellipsis}'+
  '#msgMenu button{display:flex;gap:10px;align-items:flex-start;width:100%;background:none;border:0;color:inherit;text-align:left;padding:9px 10px;border-radius:8px;cursor:pointer;font:inherit}'+
  '#msgMenu button:hover,#msgMenu button:focus-visible{background:var(--hover,rgba(255,255,255,.07));outline:none}'+
  '#msgMenu button.dng{color:#ff6b6b}#msgMenu button.dng.sure{background:#ff6b6b;color:#fff}'+
  '#msgMenu small{display:block;color:var(--muted,#8b98a5);font-size:11.5px;margin-top:2px}#msgMenu button.dng.sure small{color:#ffe3e3}'+
  '#msgMenu .ic{width:18px;flex:none;text-align:center}';
  document.head.appendChild(st);}
function msgMenuClose(){const m=$('msgMenu'); if(m)m.remove();}
function msgMenu(id,x,y){
  const e=DELMAP[id]; if(!e)return; msgMenuClose();
  const m=document.createElement('div'); m.id='msgMenu'; m.setAttribute('role','menu');
  const sub=e.msg?'Removes it from Google Chat for everyone':'Claude already read it: hidden here, Claude told to ignore it';
  const sel=String(window.getSelection?window.getSelection():'').trim();
  m.innerHTML='<div class="mm-pv">'+esc(plain(e.text||'').slice(0,120))+'</div>'+
    (sel?'<button type="button" data-mm="csel" role="menuitem"><span class="ic">\u2702</span><span>Copy selection</span></button>':'')+
    '<button type="button" data-mm="copy" role="menuitem"><span class="ic">\u{1F4CB}</span><span>Copy text</span></button>'+
    (window.speechSynthesis?'<button type="button" data-mm="speak" role="menuitem"><span class="ic">\u{1F50A}</span><span>Read aloud</span></button>':'')+
    (typeof pinMenuHtml==='function'?pinMenuHtml(e):'')+
    (e.canDel===false?'':'<button type="button" data-mm="del" class="dng" role="menuitem"><span class="ic">\u{1F5D1}</span><span><span class="lb">'+
    (e.msg?'Delete for everyone':'Delete message')+'</span><small>'+esc(sub)+'</small></span></button>');
  document.body.appendChild(m);
  const W=innerWidth,H=innerHeight,r=m.getBoundingClientRect();
  m.style.left=Math.max(8,Math.min(x,W-r.width-8))+'px'; m.style.top=Math.max(8,Math.min(y,H-r.height-8))+'px';
  const cp=async t=>{try{if(navigator.clipboard&&window.isSecureContext)await navigator.clipboard.writeText(t);else{const a=document.createElement('textarea');a.value=t;document.body.appendChild(a);a.select();try{document.execCommand('copy');}finally{a.remove();}}toast('Copied');}catch(_){toast('Copy failed');}msgMenuClose();};
  if(m.querySelector('[data-mm="speak"]'))m.querySelector('[data-mm="speak"]').onclick=()=>{window.voiceSpeak(e.text);m.remove&&m.remove();};
  m.querySelector('[data-mm="copy"]').onclick=()=>cp(String(e.text||'').replace(/\*\*([^*\n]+)\*\*/g,'$1').replace(/(^|[^`])`([^`\n]+)`/g,'$1$2').replace(/^#{1,6}\s+/gm,''));  // clean text, line breaks kept
  const cs=m.querySelector('[data-mm="csel"]'); if(cs)cs.onclick=()=>cp(sel);
  if(typeof pinMenuWire==='function')pinMenuWire(m,e,id);
  const del=m.querySelector('[data-mm="del"]');
  if(del)del.onclick=async()=>{
    if(!del.classList.contains('sure')){del.classList.add('sure');del.querySelector('.lb').textContent='Tap again to delete';return;}  // 2-step, no popup
    del.disabled=true; del.querySelector('.lb').textContent='Deleting\u2026';
    const nm=e.ord||CH.name, rid=(e.ord&&String(e.id).startsWith(e.ord+':'))?String(e.id).slice(e.ord.length+1):e.id;  // person view prefixes ids with the order
    const r=await post({action:'msg_delete',name:nm,host:e.ordHost||CH.host||'',id:rid,msg:e.msg||'',text:e.text||''});
    msgMenuClose();
    if(!r||!r.ok){toast('Not deleted: '+((r&&r.msg)||'error'));return;}
    toast(r.msg||'Deleted');
    CH.items=CH.items.filter(x=>x.id!==e.id); CH.chat=CH.chat.filter(x=>x.id!==e.id);
    (CH.srcs||[]).forEach(sr=>{sr.items=(sr.items||[]).filter(x=>x.id!==e.id);sr.chat=(sr.chat||[]).filter(x=>x.id!==e.id);});
    chRender();};
  m.querySelector('button').focus();
}
async function chPoll(full){
  if(CH.mode==='person')return chPollPerson(full);
  if(CH.loading||!CH.name)return; CH.loading=true; const g=CH.gen;
  const after=!full?afterId(CH.items):'';
  try{const r=await fetch(api('/api/chat?name='+encodeURIComponent(CH.name)+'&after='+encodeURIComponent(after)+'&limit='+(CH.lim||80)+hostQ(CH.host)));
    const d=await r.json(); if(g!==CH.gen)return;
    $('chp').classList.toggle('alarm',!!d.alarm);
    chLoginBar(d);
    if(d.error){if(!CH.items.length)$('chpBody').innerHTML='<div class="chp-empty">'+esc(d.error)+'</div>';return;}
    const before=CH.items.length+'|'+(CH.items.length?CH.items[CH.items.length-1].id:'')+'|'+CH.busy+'|'+JSON.stringify(CH.dialog)+'|'+((CH.ask||{}).id||'')+'|'+((CH.stuck||{}).sig||'');
    // 2026-12-07 lostmsgs: a reset keeps the bubbles just sent (not in the transcript yet); queued (q*) rows go once the server drops them
    if(d.reset)CH.items=d.items.concat(CH.items.filter(x=>/^tmp/.test(x.id))); else{const ix={};CH.items.forEach((x,i)=>ix[x.id]=i);d.items.forEach(x=>{if(x.id in ix)CH.items[ix[x.id]]=x;else CH.items.push(x);});}
    if(d.queued)CH.items=CH.items.filter(x=>!/^q\d/.test(x.id)||d.queued.includes(x.id));
    const real=CH.items.filter(x=>x.party==='owner'&&!/^tmp/.test(x.id));
    CH.items=CH.items.filter(x=>!(/^tmp/.test(x.id)&&real.some(r=>msgNorm(r.text)===msgNorm(x.text)&&Math.abs((r.t||0)-(x.t||0))<=120)));
    CH.more=d.reset?d.more:CH.more; CH.live=d.live; CH.busy=d.busy; CH.dialog=d.dialog; CH.stuck=d.stuck||null; CH.ask=d.ask; CH.screen=d.screen;
    CH.resumable=!!d.resumable; CH.hint=d.hint||''; CH.stop=d.stop||''; if(d.resumed)CH.resumed=d.resumed; if(d.live)CH.starting=false;
    const stp0=JSON.stringify(CH.start&&!CH.start.local?Object.assign({},CH.start,{at:0,t:0,elapsed:0,steps:(CH.start.steps||[]).map(x=>[x.state,x.detail])}):null);
    CH.start=d.start?Object.assign(d.start,{at:Date.now()}):(CH.starting&&CH.start&&CH.start.local?CH.start:null);
    if(d.start&&d.start.active&&!d.start.fail&&!d.live)CH.starting=true; else if(d.start&&d.start.fail&&!d.live)CH.starting=false;
    const stpCh=stp0!==JSON.stringify(CH.start?Object.assign({},CH.start,{at:0,t:0,elapsed:0,steps:(CH.start.steps||[]).map(x=>[x.state,x.detail])}):null);
    const hadOrder=!!CH.order; if(d.order)CH.order=d.order; if(typeof d.label==='string')CH.label=d.label;
    chHeader();
    const now=CH.items.length+'|'+(CH.items.length?CH.items[CH.items.length-1].id:'')+'|'+CH.busy+'|'+JSON.stringify(CH.dialog)+'|'+((CH.ask||{}).id||'')+'|'+((CH.stuck||{}).sig||'');
    if(full||now!==before||d.items.length||stpCh||CH.start)chRender();
    stpTick(); stpFast(); stpRow();
    // 2026-12-10: the list / Needs-you cards come from a cached activity copy (other host: 20-60 s); the chat poll is
    // fresh, so a stuck card answered (from any device) or gone from the pane leaves the list at the same poll
    try{const w=wsOf(CH.name,CH.host)[0];
      if(w&&w.live&&(((w.stuck||{}).sig||'')!==((d.stuck||{}).sig||''))){w.stuck=d.stuck||null;
        if(!d.stuck&&!d.dialog&&w.status==='needs you'&&w.src==='dialog'){w.status=d.busy?'working':'idle';w.question='';}
        if(lastAct)renderList(lastAct);}}catch(e){}
  }catch(e){if(!CH.items.length)$('chpBody').innerHTML='<div class="chp-empty">'+esc(''+e)+'</div>';}
  finally{CH.loading=false;}
}
async function chThread(){
  if(CH.mode==='person')return chThreadPerson();
  if(!CH.name||!/^ORDER-/.test(CH.name))return; const g=CH.gen;
  try{const r=await fetch(api('/api/chat/thread?name='+encodeURIComponent(CH.name)+'&since=0'+hostQ(CH.host)));
    const d=await r.json(); if(g!==CH.gen)return;
    if(d.error){CH.chatErr=d.error;}else{CH.chatErr=null;const nw=d.items||[];
      const tmp=CH.chat.filter(y=>/^tmp/.test(y.id)&&y.src!=='NOT SENT'&&!nw.some(r=>msgNorm(r.text)===msgNorm(y.text)&&Math.abs((r.t||0)-(y.t||0))<=300));
      CH.chat=nw.concat(tmp);CH.chatAt=Date.now();chRender();}
  }catch(e){CH.chatErr=''+e;}
}
function normT(s){return (s||'').toLowerCase().replace(/[^a-z0-9]+/g,'');}
function chMerge(){return chMergeFrom(CH.items,CH.chat);}
function chMergeFrom(items,chat){
  // dedupe: the worker's message that is also posted in Chat shows once (the Chat copy, tagged both)
  const chatNorm=chat.filter(c=>c.party!=='teammate').map(c=>normT(c.text));
  const out=[];
  chat.forEach(c=>out.push(Object.assign({},c,{kind:'msg'})));
  let tools=null; const scheds=[], dels=new Set();
  items.forEach(it=>{
    // 2026-12-08
    if((it.party==='tool'||it.role==='tool')&&/^(CronCreate|CronDelete)$/.test(it.name||'')){
      if(it.name==='CronDelete'){const m=/"id"\s*:\s*"([^"]+)"/.exec(it.input||'');if(m)dels.add(m[1]);return;}
      scheds.push(it);return;}
    if(it.party==='tool'||it.role==='tool'){if(!tools||tools.ord!==it.ord){tools={kind:'tools',t:it.t,id:'w'+it.id,ord:it.ord,list:[]};out.push(tools);}tools.list.push(it);return;}
    tools=null;
    if(it.party==='claude'){const n=normT(it.text).slice(0,80);
      const hit=n.length>=24&&chatNorm.findIndex(c=>c.includes(n.slice(0,60)));
      if(hit!==false&&hit>=0){const c=out.find(x=>x.kind==='msg'&&x.src==='Chat'&&normT(x.text)===chatNorm[hit]);if(c){c.both=true;return;}}}
    out.push(Object.assign({},it,{kind:it.party==='system'?'sys':'msg'}));
  });
  scheds.forEach(it=>out.push(schedEv(it,dels,items)));
  out.sort((a,b)=>(a.t||0)-(b.t||0));
  return dedupeMsgs(out);
}
// One message, two sources (dashboard send + transcript, Chat + session, the optimistic bubble + the real one):
// same side (owner / bot-as-owner), same normalised text, within 2 min -> one bubble with both source tags.
function msgNorm(t){
  t=(t||'').replace(dashPfxRx(),'').replace(dashAnsRx(),'');
  return t.replace(/\s+/g,' ').trim().toLowerCase();
}
function dedupeMsgs(list){
  const out=[], side=e=>e.party==='owner'||e.party==='bot'?'me':e.party==='claude'?'claude':null;
  // 2026-12-07 ui2: the order's ask bubble (src 'ask', full text from the task file) and its Chat copy are one message
  const askN=e=>msgNorm(e.text).slice(0,160);
  const ask=list.find(e=>e.src==='ask');
  if(ask)list=list.filter(e=>e===ask||!(e.kind==='msg'&&e.party===ask.party&&Math.abs((e.t||0)-(ask.t||0))<=3600&&askN(e)===askN(ask)));
  list.forEach(e=>{
    // 2026-12-10 tl2: a teammate's follow-up handed to Claude (session, wrapper folded) and its Google Chat copy = one bubble
    if(e.kind==='msg'&&e.party==='teammate'){const n=msgNorm(e.text), ec=e.src==='Chat';
      const k=n&&out.findIndex(x=>x.kind==='msg'&&x.party==='teammate'&&(x.src==='Chat')!==ec&&Math.abs((x.t||0)-(e.t||0))<=900&&msgNorm(x.text)===n);
      if(k!==''&&k>=0){const x=out[k], c=ec?e:x, o2=ec?x:e;
        out[k]=Object.assign({},c,{instr:c.instr||o2.instr,srcs:['Chat',o2.src||'session'],both:true});return;}}
    const sd=e.kind==='msg'&&side(e);
    if(sd){const n=msgNorm(e.text);
      const k=out.findIndex(x=>x.kind==='msg'&&side(x)===sd&&Math.abs((x.t||0)-(e.t||0))<=120&&msgNorm(x.text)===n);
      if(k>=0){const x=out[k], tmp=/^tmp/.test(x.id)||/sending|NOT SENT/.test(x.src||'');
        const srcs=[...new Set([].concat(x.srcs||[x.src],[e.src]).filter(s=>s&&!/sending|NOT SENT/.test(s)))];
        const keep=tmp||(e.src==='Chat'&&x.src!=='Chat')?Object.assign({},e):x;
        keep.srcs=srcs.length?srcs:[keep.src]; if(keep.srcs.length>1)keep.both=true; out[k]=keep; return;}}
    out.push(e);
  });
  return out;
}
function toolSum(list){
  const c={}; list.forEach(t=>{const k=/^(Bash)$/.test(t.name)?'cmd':/^(Edit|Write|MultiEdit|NotebookEdit)$/.test(t.name)?'edit':
    /^(Read|Grep|Glob)$/.test(t.name)?'read':/^(Agent|Task)$/.test(t.name)?'agent':'other'; c[k]=(c[k]||0)+1;});
  const p=[]; if(c.cmd)p.push('ran '+c.cmd+' command'+(c.cmd>1?'s':'')); if(c.edit)p.push('edited '+c.edit+' file'+(c.edit>1?'s':''));
  if(c.read)p.push('read '+c.read+' file'+(c.read>1?'s':'')); if(c.agent)p.push(c.agent+' sub-agent'+(c.agent>1?'s':''));
  if(c.other)p.push(c.other+' other tool'+(c.other>1?'s':''));
  return 'worked: '+p.join(', ');
}
// 2026-12-08: opened outputs stay open across the 3 s re-renders
const OPEN_OUT=new Set();
document.addEventListener('toggle',ev=>{const d=ev.target; if(!d||!d.dataset||!d.dataset.oid)return;
  if(d.open)OPEN_OUT.add(d.dataset.oid); else OPEN_OUT.delete(d.dataset.oid);},true);
// 2026-12-08: Claude asks "Do you want to proceed? 1 / 2": press the number instead of clicking (not while typing)
document.addEventListener('keydown',ev=>{
  if(ev.ctrlKey||ev.metaKey||ev.altKey||!/^[1-9]$/.test(ev.key)||IV)return;
  const a=document.activeElement, typing=a&&(a.tagName==='TEXTAREA'||a.tagName==='INPUT'||a.isContentEditable)&&(a.value||a.textContent||'').trim();
  if(typing||$('chpDlg').hidden)return;
  const b=$('chpDlg').querySelector('[data-k="'+ev.key+'"]'); if(!b)return;
  ev.preventDefault(); ev.stopPropagation(); b.classList.add('on'); b.click();
},true);
/* 2026-12-10 stuck screens: ANY interactive screen a worker waits on (permission, trust, login, usage /
   context limit, pickers, plan approval, Press Enter, y/n ...) shows here as one card with a button per option. The
   server (dashboard/stuck.py) reads the pane; a click sends {stuck:{label}} and the server presses the keys it reads
   from a FRESH capture, so a stale card can only fail, never press into a different screen. The card goes once the
   pane changes (next chat poll). Login: no credentials here, the card explains the /login flow. */
let STK=null;  // {sig, name, pending: label|'_text', at}
const STK_KIND={permission:'permission',trust:'trust folder',bypass:'bypass mode',api_key:'API key',login:'login',usage:'usage limit',
  context:'context full',compact:'compacted',question:'question',plan:'plan approval',resume:'resume',model:'model',enter:'press Enter',yesno:'yes / no',menu:'menu'};
const STK_PH={question:'Type your own answer',plan:'Tell Claude what to change',permission:'No, and tell Claude what to do instead',
  usage:'Message Claude',context:'Message Claude',compact:'Message Claude'};
function stuckOf(t){
  if(CH.mode==='person'){const xs=(CH.srcs||[]).filter(x=>x.live&&x.stuck);const x=xs.find(y=>y.name===t.name)||xs[0];
    return x?{s:x.stuck,t:{name:x.name,host:x.host||''}}:null;}
  return t.live&&t.stuck?{s:t.stuck,t:{name:t.name,host:t.host}}:null;
}
function stkKeyHint(o){
  if(o.text)return o.text;
  const k=String(o.key||'');if(k==='Escape')return 'Esc';if(/^[1-9yn]$/.test(k))return k;if(k==='Enter')return '\u23CE';
  return k.split(' ').map(x=>({Down:'\u2193',Up:'\u2191',Enter:'\u23CE',Space:'\u2423',Left:'\u2190',Right:'\u2192'}[x]||x)).join('');
}
function stuckRender(s,T){
  const el=$('chpDlg'), same=STK&&STK.sig===s.sig&&STK.name===T.name;
  if(same&&el.contains(document.activeElement)&&document.activeElement.id==='stkIn')return;  // typing: never redraw under the cursor
  if(!same)STK={sig:s.sig,name:T.name,pending:null,at:0};
  const pend=STK.pending&&Date.now()-STK.at<9000;
  let h='<div class="stk" data-kind="'+esc(s.kind)+'"><div class="stk-h"><span class="stk-dot" aria-hidden="true"></span><span>Claude is waiting: <b>'+esc(s.title)+'</b></span>'+
    '<span class="stk-k'+(s.kind==='login'?' login':'')+'">'+esc(STK_KIND[s.kind]||s.kind)+'</span>'+(CH.mode==='person'?'<span class="stk-k">'+esc(T.name)+'</span>':'')+'</div>';
  if(s.text)h+='<pre class="stk-t">'+esc(s.text)+'</pre>';
  if(s.login)h+='<div class="stk-how">'+esc(s.login.how)+'</div>';
  // the highlighted button: the way forward for errors/limits, a "Yes" on permission/plan/trust, none for neutral menus
  const first=['login','usage','context','compact','enter'].includes(s.kind)?0:(s.options||[]).findIndex(o=>/^Yes\b/.test(o.label));
  h+='<div class="stk-o" role="group" aria-label="Answers">'+(s.options||[]).map((o,i)=>{const k=String(o.key||''), dig=/^[1-9]$/.test(k)?' data-k="'+k+'"':'';
    const cls=o.key==='Escape'?' ghost':i===first?' primary':'', busy=pend&&STK.pending===o.label;
    return '<button type="button" class="btn sm'+cls+(o.on?' on':'')+'" data-si="'+i+'"'+dig+' title="'+esc((o.desc||'')+(o.desc?' · ':'')+'sends '+stkKeyHint(o))+'"'+(pend?' disabled':'')+'>'+
      (busy?'<span class="spin" aria-hidden="true"></span>'+esc(s.kind==='login'&&o.label==='Retry'?'Retrying\u2026':'Sending\u2026'):esc(o.label)+'<span class="kh">'+esc(stkKeyHint(o))+'</span>')+'</button>';}).join('')+'</div>';
  if(s.free_text)h+='<div class="stk-f"><input id="stkIn" maxlength="3000" placeholder="'+esc(STK_PH[s.kind]||'Type an answer')+'" aria-label="Typed answer" value="'+esc(STK.draft||'')+'"'+(pend?' disabled':'')+'>'+
    '<button type="button" class="btn sm primary" id="stkGo"'+(pend?' disabled':'')+'>'+(pend&&STK.pending==='_text'?'<span class="spin" aria-hidden="true"></span> Sending\u2026':'Send')+'</button></div>';
  // 2026-12-10: the owner's OWN chats (server: bypass_ok) can drop permission prompts for this chat altogether
  if(s.kind==='permission'&&s.bypass)h+='<div class="stk-bp"><button type="button" class="btn sm warn" id="stkBp"'+(pend?' disabled':'')+
    ' title="Restarts this same conversation with --dangerously-skip-permissions">Allow everything for this chat</button>'+
    '<a href="#safety" class="stk-rules" id="stkRules">Change permission rules\u2026</a></div>';
  h+='<div class="stk-st" id="stkSt">'+esc(STK.note||'')+'</div></div>';
  el.innerHTML=h; el.hidden=false;
  const bp=$('stkBp'); if(bp)bp.onclick=()=>stuckBypass(s,T);
  const rl=$('stkRules'); if(rl)rl.onclick=e=>{e.preventDefault();stuckRules();};
  el.querySelectorAll('[data-si]').forEach(b=>b.onclick=()=>stuckSend(s,T,{label:s.options[+b.dataset.si].label}));
  const inp=$('stkIn'); if(inp){inp.oninput=()=>{STK.draft=inp.value;};
    inp.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();e.stopPropagation();$('stkGo').click();}};
    $('stkGo').onclick=()=>{const v=inp.value.trim();if(!v){inp.focus();return;}stuckSend(s,T,{text:v});};}
}
const BYPASS_CONFIRM='Allow everything for this chat?\n\nThis restarts the same conversation in bypass mode '+
  '(claude --dangerously-skip-permissions): Claude will run every command, edit and web request in this chat WITHOUT '+
  'asking you first, until the chat ends. Your Settings > Safety hard limits (if any) still apply. Other chats are not '+
  'changed.\n\nThe command it was asking about is not run now; Claude is told to run it again if it still needs it.';
async function stuckBypass(s,T){
  if(!confirm(BYPASS_CONFIRM))return;
  STK=Object.assign(STK||{},{sig:s.sig,name:T.name,pending:'_bypass',at:Date.now(),note:'Restarting in bypass mode\u2026'});
  const b=$('stkBp'); if(b){b.disabled=true;b.innerHTML='<span class="spin" aria-hidden="true"></span> Restarting\u2026';}
  let j=null;
  try{j=await actPost({action:'session_resume',name:T.name,host:T.host,bypass:true});}catch(e){j={ok:false,msg:''+e};}
  toast(j&&j.ok?'Restarting '+T.name+' with every permission allowed':'Not restarted: '+((j&&j.msg)||'error'));
  if(j&&j.ok){CH.start=Object.assign({active:true,local:true,elapsed:0,steps:[{key:'saved',label:'Restart requested',state:'done',secs:0},
    {key:'worker',label:'Starting worker',state:'run',secs:0},{key:'claude',label:'Claude starting',state:'wait',secs:0},
    {key:'reading',label:'Reading your setup',state:'wait',secs:0}]},{at:Date.now()});CH.starting=true;
    $('chpDlg').hidden=true; chRender(); stpTick(); setTimeout(()=>chPoll(false),1500);}
  else{STK.pending=null;STK.note=(j&&j.msg)||'failed';stuckRender(s,T);}
}
function stuckRules(){  // Settings > Safety, where "Configure with Claude" changes the permission rules
  try{if(PANE&&parent!==window&&typeof parent.go==='function'){parent.go('safety');return;}}catch(e){}
  try{if(typeof go==='function'){go('safety');return;}}catch(e){}
  location.hash='#safety';
}
async function stuckSend(s,T,c){
  if(STK&&STK.pending&&Date.now()-STK.at<9000)return;
  STK=Object.assign(STK||{},{sig:s.sig,name:T.name,pending:c.label||'_text',at:Date.now(),note:''});
  stuckRender(s,T);
  let j=null;
  try{j=await actPost({action:'session_send',name:T.name,host:T.host,stuck:Object.assign({sig:s.sig,kind:s.kind},c)});}catch(e){j={ok:false,msg:''+e};}
  if(!STK||STK.sig!==s.sig){return;}
  if(j&&j.ok){STK.note=j.msg||'sent';if(c.text)STK.draft='';toast(j.msg||'Sent');}
  else{STK.pending=null;STK.note=(j&&j.msg)||'failed';toast(STK.note);}
  const st=$('stkSt'); if(st){st.textContent=STK.note;st.className='stk-st '+(j&&j.ok?'ok':'bad');}
  if(!(j&&j.ok))stuckRender(s,T);
  setTimeout(()=>chPoll(false),400); setTimeout(()=>chPoll(false),1800);
  setTimeout(()=>{if(STK&&STK.sig===s.sig&&STK.pending){STK.pending=null;STK.note='Still showing the same screen: pick again or open the session.';
    const t=tgt(),sk=stuckOf(t);if(sk&&sk.s.sig===s.sig)stuckRender(sk.s,sk.t);}},9500);
}
/* 2026-12-10 interview mode: Claude's AskUserQuestion picker, same keys as the terminal.
   Up/Down move, Left/Right switch question, Enter picks (single) / ticks (multi), Space ticks, 1-9 jump, Esc cancels. */
let IV=null; const IV_DONE=new Set();  // answered question ids (a cached poll may still carry them)
/* 2026-12-11 (fresh-install test): an option that only means "let me type something" ("Use another name", "Other",
   "Something else") duplicates the picker's own "Type something else" row: it is not shown (the typed row covers it) */
const IV_OTHER=/^(other|others|something else|custom|(use|type|enter|pick|choose|give|write) (an? ?other|a different|my own|something else|a custom|own)\b.*)\W*$/i;
function ivOpts(q){const o=(q.options||[]).filter(x=>!IV_OTHER.test(String(x.label||'').trim()));return Object.assign({},q,{options:o.length?o:(q.options||[])});}
function ivInit(a){if(IV&&IV.id===a.id)return;a=Object.assign({},a,{questions:(a.questions||[]).map(ivOpts)});IV={id:a.id,qs:a.questions,q:0,cur:a.questions.map(()=>0),sel:a.questions.map(()=>new Set()),other:a.questions.map(()=>''),busy:false};}
function ivDone(i){return IV.sel[i].size>0||!!IV.other[i].trim();}
function ivRows(i){const q=IV.qs[i];return (q.options||[]).length+(q.multiSelect?2:1);}  // options + "Type something else" (+ Next)
function ivRender(){
  const el=$('chpDlg'), qs=IV.qs, sub=IV.q>=qs.length;
  let h='<div class="iv" id="ivBox" tabindex="0" role="listbox" aria-label="Claude is asking"><div class="iv-tabs">'+qs.map((q,i)=>'<button class="iv-tab'+(i===IV.q?' on':'')+'" data-ivt="'+i+'">'+esc(q.header||('Q'+(i+1)))+(ivDone(i)?' <span class="ok">✔</span>':'')+'</button>').join('')+
    '<button class="iv-tab'+(sub?' on':'')+'" data-ivt="'+qs.length+'">Submit</button></div>';
  if(!sub){const q=qs[IV.q], o=q.options||[], c=IV.cur[IV.q], multi=!!q.multiSelect;
    h+='<div class="iv-q">'+esc(q.question)+'</div><div class="iv-os">'+o.map((x,i)=>{const on=IV.sel[IV.q].has(x.label);
      return '<div class="iv-o'+(i===c?' cur':'')+(on?' sel':'')+'" data-ivo="'+i+'"><span class="iv-n">'+(i+1)+'.</span>'+(multi?'<span class="iv-cb">'+(on?'✔':'')+'</span>':'')+
        '<div><div class="iv-l">'+esc(x.label)+(!multi&&on?' ✔':'')+'</div>'+(x.description?'<div class="iv-d">'+esc(x.description)+'</div>':'')+'</div></div>';}).join('')+
      '<div class="iv-o'+(c===o.length?' cur':'')+(IV.other[IV.q].trim()?' sel':'')+'" data-ivo="'+o.length+'"><span class="iv-n">'+(o.length+1)+'.</span>'+(multi?'<span class="iv-cb">'+(IV.other[IV.q].trim()?'✔':'')+'</span>':'')+
        '<input class="iv-in" id="ivIn" placeholder="Type something else" value="'+esc(IV.other[IV.q])+'"></div>'+
      (multi?'<div class="iv-o iv-next'+(c===o.length+1?' cur':'')+'" data-ivo="'+(o.length+1)+'">Next →</div>':'')+'</div>'+
      '<div class="iv-h">↑/↓ move · ←/→ switch · '+(multi?'space/enter tick':'enter pick')+' · 1-9 jump · esc cancel</div>';}
  else{h+='<div class="iv-rev">'+qs.map((q,i)=>'<div><b>'+esc(q.header||q.question)+':</b> '+(ivDone(i)?esc([...IV.sel[i]].concat(IV.other[i].trim()?[IV.other[i].trim()]:[]).join(', ')):'<span class="iv-miss">not answered</span>')+'</div>').join('')+'</div>'+
    '<div class="iv-os"><div class="iv-o'+(IV.cur.sub!==1?' cur':'')+'" data-ivs="0"><span class="iv-n">1.</span><div class="iv-l">Submit answers</div></div><div class="iv-o'+(IV.cur.sub===1?' cur':'')+'" data-ivs="1"><span class="iv-n">2.</span><div class="iv-l">Cancel</div></div></div>'+
    '<div class="iv-h">'+(IV.busy?'sending to Claude…':'enter to select · ← back · esc cancel')+'</div>';}
  h+='</div>';
  const had=document.activeElement&&el.contains(document.activeElement), inF=document.activeElement&&document.activeElement.id==='ivIn';
  el.innerHTML=h; el.hidden=false;
  el.querySelectorAll('[data-ivt]').forEach(b=>b.onclick=()=>{IV.q=+b.dataset.ivt;ivRender();ivFocus();});
  el.querySelectorAll('[data-ivo]').forEach(r=>r.onclick=e=>{if(e.target.id==='ivIn')return;IV.cur[IV.q]=+r.dataset.ivo;ivAct('Enter');});
  el.querySelectorAll('[data-ivs]').forEach(r=>r.onclick=()=>{IV.cur.sub=+r.dataset.ivs;ivAct('Enter');});
  const inp=$('ivIn'); if(inp){inp.oninput=()=>{IV.other[IV.q]=inp.value;const q=IV.qs[IV.q];if(!q.multiSelect&&inp.value.trim())IV.sel[IV.q].clear();
      inp.closest('.iv-o').classList.toggle('sel',!!inp.value.trim());};
    inp.onfocus=()=>{IV.cur[IV.q]=(IV.qs[IV.q].options||[]).length;el.querySelectorAll('.iv-o').forEach(x=>x.classList.toggle('cur',x.contains(inp)));};}
  if(inF&&inp&&IV.cur[IV.q]===(IV.qs[IV.q].options||[]).length){inp.focus();inp.setSelectionRange(inp.value.length,inp.value.length);} else if(had||!IV.focused){IV.focused=true;ivFocus();}
}
function ivFocus(){const q=IV.qs[IV.q];if(q&&IV.cur[IV.q]===(q.options||[]).length&&$('ivIn'))$('ivIn').focus();else{const b=$('ivBox');if(b)b.focus({preventScroll:true});}}
function ivNextQ(){IV.q=Math.min(IV.qs.length,IV.q+1);ivRender();ivFocus();}
async function ivAct(k){
  if(!IV||IV.busy)return;
  const qs=IV.qs, sub=IV.q>=qs.length;
  if(k==='Escape'){chKey('Escape');return;}
  if(k==='ArrowLeft'){IV.q=Math.max(0,IV.q-1);ivRender();ivFocus();return;}
  if(k==='ArrowRight'){ivNextQ();return;}
  if(sub){if(k==='ArrowUp'||k==='ArrowDown'){IV.cur.sub=IV.cur.sub===1?0:1;ivRender();return;}
    if(k==='1'||k==='2'){IV.cur.sub=+k-1;k='Enter';}
    if(k==='Enter'){if(IV.cur.sub===1){chKey('Escape');return;}
      const miss=qs.findIndex((q,i)=>!ivDone(i)); if(miss>=0){toast('Answer "'+(qs[miss].header||'question '+(miss+1))+'" first');IV.q=miss;ivRender();ivFocus();return;}
      IV.busy=true;ivRender();const T=tgt();
      try{const j=await actPost({action:'session_send',name:T.name,host:T.host,ask:{id:IV.id,answers:qs.map((q,i)=>({sel:[...IV.sel[i]],other:IV.other[i].trim()}))}});
        toast(j.ok?'Answered':(j.msg||'failed'));if(j.ok){IV_DONE.add(IV.id);IV=null;CH.ask=null;(CH.srcs||[]).forEach(x=>{if(x.name===T.name)x.ask=null;});$('chpDlg').hidden=true;}else{IV.busy=false;ivRender();}}
      catch(e){IV.busy=false;toast(''+e);ivRender();}
      setTimeout(()=>chPoll(false),800);}
    return;}
  const q=qs[IV.q], n=(q.options||[]).length, rows=ivRows(IV.q);
  if(k==='ArrowUp'||k==='ArrowDown'){IV.cur[IV.q]=(IV.cur[IV.q]+(k==='ArrowUp'?rows-1:1))%rows;ivRender();ivFocus();return;}
  if(/^[1-9]$/.test(k)){const i=+k-1;if(i>n)return;IV.cur[IV.q]=i;if(i===n){ivRender();ivFocus();return;}k=q.multiSelect?' ':'Enter';}
  const c=IV.cur[IV.q];
  if(c===n){if(k==='Enter'||k===' '){if(!IV.other[IV.q].trim()){ivRender();ivFocus();return;}if(!q.multiSelect)ivNextQ();}return;}
  if(q.multiSelect&&c===n+1){if(k==='Enter')ivNextQ();return;}
  if(k===' '||k==='Enter'){const lab=q.options[c].label, s=IV.sel[IV.q];
    if(q.multiSelect){s.has(lab)?s.delete(lab):s.add(lab);ivRender();ivFocus();}
    else{s.clear();s.add(lab);IV.other[IV.q]='';ivNextQ();}}
}
document.addEventListener('keydown',ev=>{
  if(!IV||$('chpDlg').hidden||!$('ivBox')||ev.ctrlKey||ev.metaKey||ev.altKey)return;
  const a=document.activeElement, inIv=a&&$('chpDlg').contains(a), inText=a&&a.id==='ivIn';
  const other=a&&(a.tagName==='TEXTAREA'||a.tagName==='INPUT'||a.isContentEditable)&&!inIv;
  if(other&&(a.value||a.textContent||'').trim())return;   // typing a message elsewhere: leave the keys alone
  const k=ev.key;
  if(inText){if(k==='ArrowUp'||k==='ArrowDown'||k==='Escape'||k==='Enter'){ev.preventDefault();ev.stopPropagation();if(k!=='Escape'||!a.value)ivAct(k);else{a.value='';IV.other[IV.q]='';ivRender();}}return;}
  if(['ArrowUp','ArrowDown','ArrowLeft','ArrowRight','Enter',' ','Escape'].includes(k)||/^[1-9]$/.test(k)){ev.preventDefault();ev.stopPropagation();ivAct(k);}
},true);
/* 2026-12-08: a schedule a worker set (Claude Code CronCreate): when it runs, what it does, and whether it ran */
function schedRun(cron,t0){  // one-shot "m h dom mon *" in the owner's timezone (hosts and the remote executor use it)
  const f=String(cron||'').trim().split(/\s+/); if(f.length<5||!/^\d+$/.test(f[0])||!/^\d+$/.test(f[1])||!/^\d+$/.test(f[2])||!/^\d+$/.test(f[3]))return 0;
  const y0=new Date((t0||Date.now()/1000)*1000).getUTCFullYear();
  for(const y of [y0,y0+1]){const e=Date.UTC(y,+f[3]-1,+f[2],+f[1],+f[0])/1000-(5*3600+45*60); if(e>=(t0||0)-60)return e;}
  return 0;
}
function schedEv(it,dels,items){
  const raw=it.input||'', g=k=>{const m=new RegExp('"'+k+'"\\s*:\\s*"((?:[^"\\\\]|\\\\.)*)').exec(raw);try{return m?JSON.parse('"'+m[1]+'"'):'';}catch(e){return m?m[1]:'';}};
  const cron=g('cron'), prompt=g('prompt'), rec=/"recurring"\s*:\s*true/.test(raw);
  const idm=/task ([0-9a-f]{6,})/i.exec(it.output||''), id=idm?idm[1]:'';
  const at=rec?0:schedRun(cron,it.t), now=Date.now()/1000;
  const after=at?items.filter(x=>(x.t||0)>=at-5):[];
  let st='scheduled';
  if(id&&dels.has(id))st='cancelled';
  else if(rec)st='repeats';
  else if(at&&now>=at&&after.length)st='done';
  else if(at&&now>at+900)st=CH.live===false?'missed':'due';
  const title=(prompt.split(/\n/).find(l=>l.trim())||'scheduled task').replace(/\s+/g,' ').trim();
  const durable=/^Durable/.test(it.output||'');
  return {kind:'sched',id:'s'+it.id,t:it.t,at,cron,rec,prompt,durable,title:title.length>110?title.slice(0,109)+'\u2026':title,st,
    ranAt:after.length?after[0].t:0,ord:it.ord};
}
function schedWhenNpt(e){return new Date(e*1000).toLocaleString('en-GB',{timeZone:OWNER_TZ,weekday:'short',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'})+' '+TZ_LABEL;}
function evHtml(e,openSys,o){
  o=o||{};
  if(e.kind==='sched'){
    const lab={scheduled:'scheduled',done:'completed',cancelled:'cancelled',repeats:'repeats',due:'due now',missed:'did not run'}[e.st]||e.st;
    const pc=e.st==='done'?'run':e.st==='scheduled'||e.st==='repeats'?'warn':e.st==='cancelled'?'idle':'err';
    const when=e.rec?'repeats ('+esc(e.cron)+')':e.at?schedWhenNpt(e.at):esc(e.cron);
    return '<details class="sysrow sched st-'+e.st+'" data-id="'+esc(e.id)+'"'+(openSys.has(e.id)?' open':'')+'><summary>\u23F0'+(e.durable?' <b>durable</b>':'')+' <span class="pill-st '+pc+'">'+lab+'</span> '+(e.st==='done'?'ran':'for')+' <b>'+
      (e.st==='done'&&e.ranAt?schedWhenNpt(e.ranAt):when)+'</b> &middot; set '+nptTime(e.t)+' &middot; '+esc(e.title)+'</summary>'+
      '<div class="sb"><div class="small">'+(e.rec?'Repeats':'One time')+' &middot; cron <code>'+esc(e.cron)+'</code> &middot; '+(e.durable?'durable: kept by the scheduler on the active computer, survives restarts.':'session-only: it runs inside this Claude session and is lost if the session ends.')+'</div>'+
      '<pre style="white-space:pre-wrap">'+esc(e.prompt)+'</pre></div></details>';}
  if(e.kind==='tools'){
    return '<details class="sysrow" data-id="'+esc(e.id)+'"'+(openSys.has(e.id)?' open':'')+'><summary>'+esc(toolSum(e.list))+(e.list[0].ord&&!o.noOrd?' &middot; '+esc(e.list[0].ord):'')+' &middot; '+nptTime(e.t)+'</summary><div class="sb"><ul class="tlist">'+
      e.list.map((t,ti)=>{const oid=e.id+':'+ti;return '<li><b>'+esc(t.name)+'</b> '+esc(t.summary)+(t.output?'<details data-oid="'+esc(oid)+'"'+(OPEN_OUT.has(oid)?' open':'')+'><summary class="small">output</summary><pre>'+esc(t.output)+'</pre></details>':'')+'</li>';}).join('')+'</ul></div></details>';}
  if(e.kind==='need')  // 2026-12-07: a worker's question for the owner (Teams .need): highlighted callout
    return '<div class="needrow"><div class="nh">\u26A0 Needs you &middot; '+nptTime(e.t)+'</div><div class="nq">'+esc(e.text||'')+'</div><div class="nf">Reply below with <b>Claude</b> selected to answer the remote Claude.</div></div>';
  if(e.kind==='sys'&&e.small)  // background job finished, conversation compacted: one quiet line
    return '<div class="sysrow sm"><span class="st" title="'+esc((e.text||'').slice(0,400))+'">'+esc(e.label||'System')+' &middot; '+nptTime(e.t)+'</span></div>';
  if(e.kind==='sys'&&e.instr_only)  // 2026-12-10 tl2: a prompt that is only instructions: one folded row, raw text inside
    return '<details class="sysrow" data-id="'+esc(e.id)+'"'+(openSys.has(e.id)?' open':'')+'><summary>\u{1F4CB} '+esc(e.label||'Instructions sent to Claude')+' &middot; '+nptTime(e.t)+'</summary><div class="sb"><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'+esc(e.text||'')+'</pre></div></details>';
  if(e.kind==='sys')
    return '<details class="sysrow" data-id="'+esc(e.id)+'"'+(openSys.has(e.id)?' open':'')+'><summary>'+esc(e.label||'System')+(o.noOrd?'':' &middot; '+esc(e.ord||e.src||''))+' &middot; '+nptTime(e.t)+'</summary><div class="sb md">'+md(e.text)+
      (e.instr?instrHtml(e,openSys):'')+'</div></details>';
  const p=partyOf(e), me=p==='me';
  const hst=e.host||(p==='claude'?(e.ordHost||CH.host||HOST):''), hic=SINGLE?'':hst==='phone'?' \u{1F4F1}':hst==='laptop'?' \u{1F4BB}':'';
  const name=(p==='claude'?'Claude':p==='bot'?'Bot as '+OWNER:me?OWNER:(e.who||'Teammate'))+(o.noOrd?'':hic);
  const src=e.srcs&&e.srcs.length>1?e.srcs.join(' + '):e.both?'Chat + session':e.src==='Chat'?(p==='bot'?'posted in Chat':'Chat'):(e.src||'session');
  const long=(e.text||'').split('\n').length>200||(e.text||'').length>20000, open=CH.fold[e.id];
  const inChat=e.src==='Chat'||e.both||(e.srcs||[]).includes('Chat');
  const gs=inChat?(typeof grpShort==='function'&&grpShort())||CONN_ALIAS.gchat:'', gn=inChat&&typeof grpIndex==='function'&&grpIndex()&&grpIndex().def?grpIndex().def.name:CONN_ALIAS.gchat+' group';
  const isT=e.src==='teams'||/^TEAMS-/.test(CH.name||'')||/^TEAMS-/.test(e.ord||'');  // 2026-12-07: Teams chat (client workspace)
  const gci=isT?'<span class="gchat-ic grp g-client" title="Microsoft Teams \u00b7 '+esc(CONN_ALIAS.teams)+' group"><b>'+esc(CONN_ALIAS.teams)+' \u00b7 Teams</b></span>':
    inChat?'<span class="gchat-ic" title="Google Chat \u00b7 '+esc(gn)+' group">'+GCHAT_SVG+'<b>'+esc(gs)+'</b></span>':'';
  return '<div class="bb '+(me?'me':p)+(inChat?' gchat':'')+(typeof pinOf==='function'&&pinOf(e)?' pinned':'')+'">'+avatar(p,e.who)+'<div class="bb-w"><div class="bb-n" style="color:var(--p-'+(me?'owner':p)+')">'+gci+esc(name)+
    '<span class="tag">'+esc(src)+'</span>'+(e.ord&&!o.noOrd?'<button type="button" class="tag ord" data-open-chat="'+esc(e.ord)+'" data-host="'+esc(e.ordHost||'')+'" title="Open this thread">'+esc(e.ord)+'</button>':'')+
    '<span class="tm">'+(o.day?esc(nptDay(e.t).replace(/,.*$/,''))+' ':'')+nptTime(e.t)+'</span>'+delBtn(e,me,o)+'</div>'+
    (o.peek?'<div class="bb-b pk"><span class="pkt">'+esc(plain(e.text).slice(0,600))+'</span></div>':
    (e.quote?'<div class="tq"><b>\u21A9 '+esc(e.quote.who===OWNER?'You ('+OWNER+')':e.quote.who||'')+'</b> '+esc((e.quote.text||'').slice(0,220))+'</div>':'')+
    '<div class="bb-b md'+(long&&!open?' fold':'')+'">'+md(e.text)+'</div>'+(e.instr?instrHtml(e,openSys):''))+
    (long&&!o.peek?'<button class="bb-x" data-fold="'+esc(e.id)+'">'+(open?'Show less':'Show all')+'</button>':'')+'</div></div>';
}
/* 2026-12-10 tl2: the wrapper of a bot-typed prompt (rules, how to answer, thread hints), collapsed by default */
function instrHtml(e,openSys){const id='i:'+e.id;
  return '<details class="instr" data-id="'+esc(id)+'"'+(openSys&&openSys.has(id)?' open':'')+'><summary title="What the bot sent to Claude around this message">Instructions sent to Claude</summary><pre>'+esc(e.instr||'')+'</pre></details>';}
/* dense: icon-only target buttons in a multiview pane (.tg-ic shown, .lb hidden there; the reverse in the normal view) */
const TG_C='<span class="tg-ic c" aria-hidden="true">C</span>', TG_T='<span class="tg-ic t" aria-hidden="true">T</span>';
const GCHAT_SVG='<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true"><path fill="#00832d" d="M4 3h16a2 2 0 012 2v11a2 2 0 01-2 2H9l-5 4v-4a2 2 0 01-2-2V5a2 2 0 012-2z"/><path fill="#00ac47" d="M4 3h8v15H9l-5 4v-4a2 2 0 01-2-2V5a2 2 0 012-2z"/><path fill="#ffba00" d="M7 8h10v2H7zM7 12h7v2H7z"/></svg>';
/* 2026-12-09: a poll rebuilt the whole message list,
   losing the place you were reading, sideways scroll of tables / code and any text you had selected. Now: identical
   HTML = nothing is touched; text selected in the chat = the update waits until it is cleared; otherwise the message
   at the top of the view stays at the same spot and inner sideways scroll is kept. */
function chAnchorKey(n){if(n.matches('section.thr'))return 't:'+(n.dataset.thr||'');if(n.dataset&&n.dataset.id)return 'd:'+n.dataset.id;
  const d=n.querySelector&&n.querySelector('[data-del],[data-mid]');return d?'m:'+(d.dataset.del||d.dataset.mid):null;}
function chFindKey(body,k){const v=k.slice(2);if(k[0]==='t')return body.querySelector('section.thr[data-thr="'+CSS.escape(v)+'"]');
  if(k[0]==='d')return body.querySelector('[data-id="'+CSS.escape(v)+'"]');
  const m=body.querySelector('[data-del="'+CSS.escape(v)+'"],[data-mid="'+CSS.escape(v)+'"]');return m&&m.closest('.bb');}
function chSetBody(body,h){
  if(body.__h===h&&body.__fc===body.firstChild)return false;  // unchanged and nobody else rewrote the list
  const sel=window.getSelection&&getSelection();
  if(sel&&!sel.isCollapsed&&body.contains(sel.anchorNode)){clearTimeout(body.__def);body.__def=setTimeout(()=>chRender(),2000);return false;}
  /* 2026-12-29: a refresh rebuilt the list and with it the players (a playing video jumped back to 0:00).
     A playing audio/video (or one in fullscreen) holds the refresh off; a paused one that was started keeps its node. */
  const media=[...body.querySelectorAll('video,audio')];
  if(media.some(m=>!m.paused&&!m.ended)||(document.fullscreenElement&&body.contains(document.fullscreenElement))){
    clearTimeout(body.__def);body.__def=setTimeout(()=>chRender(),2000);return false;}
  const keepM=media.filter(m=>m.currentTime>0||m.readyState>0);
  const br=body.getBoundingClientRect(); let anc=null;
  for(const n of body.querySelectorAll('.bb,details[data-id],section.thr')){const r=n.getBoundingClientRect();
    if(r.bottom>br.top+4){const k=chAnchorKey(n);if(k){anc={k,off:r.top-br.top};break;}}}
  const hx={};
  body.querySelectorAll('pre,.md-tw,.sb').forEach(n=>{if(n.scrollLeft>0){const o=n.closest('.bb,details[data-id],section.thr'),k=o&&chAnchorKey(o);
    if(k){(hx[k]=hx[k]||[]).push([[...o.querySelectorAll('pre,.md-tw,.sb')].indexOf(n),n.scrollLeft]);}}});
  body.innerHTML=h; body.__h=h; body.__fc=body.firstChild; body.__anc=anc;
  if(keepM.length){const used=new Set();body.querySelectorAll('video,audio').forEach(n=>{const src=n.getAttribute('src');
    const o=keepM.find(m=>!used.has(m)&&m.getAttribute('src')===src&&m.tagName===n.tagName);if(o){used.add(o);n.replaceWith(o);}});}
  for(const k in hx){const o=chFindKey(body,k);if(!o)continue;const L=[...o.querySelectorAll('pre,.md-tw,.sb')];hx[k].forEach(([i,x])=>{if(L[i])L[i].scrollLeft=x;});}
  return true;
}
function chRender(){
  if(CH.mode==='person')return chRenderThreads();
  const body=$('chpBody'); const atBottom=body.scrollHeight-body.scrollTop-body.clientHeight<80;
  const ev=chMerge(), stp=CH.mode!=='person'?stpHtml(CH.start):'';
  if(stp&&!ev.some(e=>e.kind==='msg'&&e.party==='claude')&&ev.length<=1){body.innerHTML=ev.map(e=>evHtml(e,new Set())).join('')+stp;return;}  // no transcript yet: the strip, never an empty pane
  if(!ev.length&&(CH.starting||(CH.live&&!CH.screen))){  // 2026-12-10: a live / starting chat with no transcript yet: the loading strip
    body.innerHTML=stp||stpHtml(Object.assign({active:true,local:true,elapsed:0,steps:[]},{at:Date.now()}));stpTick();return;}
  if(!ev.length){body.innerHTML='<div class="chp-empty">'+(CH.screen?'No transcript found for this session. The screen:<pre style="text-align:left;white-space:pre-wrap;font:11.5px var(--mono)">'+esc(CH.screen)+'</pre>':
    CH.live?'No messages yet.':'Nothing recorded for this session.')+'</div>';return;}
  let h=CH.more?(CH.mode==='person'?'<div class="chp-more">Earlier messages are not shown.</div>':
    '<div class="chp-more"><button type="button" class="btn sm ghost chp-older">Show earlier messages</button></div>'):'', day='', newShown=false;
  const openSys=new Set([...body.querySelectorAll('details[open][data-id]')].map(d=>d.dataset.id));
  ev.forEach(e=>{
    const d=nptDay(e.t); if(d&&d!==day){day=d;h+='<div class="dsep">'+esc(d)+'</div>';}
    if(!newShown&&CH.seen&&e.t>CH.seen&&e.party!=='owner'){newShown=true;h+='<div class="dsep new" id="chNew">new</div>';}
    h+=evHtml(e,openSys);
  });
  if(CH.chatErr&&CH.order&&CH.order.has_thread)h+='<div class="chp-more">Chat thread: '+esc(CH.chatErr)+'</div>';
  h+=stp;
  // 2026-12-10: a settings-page chat whose worker answered and is idle: the way back to that page
  const lastM=ev.filter(e=>e.kind==='msg').pop();
  if(CH.cfgBack&&!CH.busy&&!CH.starting&&!CH.dialog&&lastM&&lastM.party==='claude'){const L=esc(CH.cfgBack.label||cfgLabel(CH.cfgBack.page));
    h+='<div class="cfgdone" role="status"><b>\u2713 Done.</b><span>Check the '+L+' settings.</span><button type="button" class="btn sm primary" data-cfgback>Open '+L+' settings \u2192</button></div>';}
  const changed=chSetBody(body,h);
  const pend=ev.filter(e=>e.kind==='sched'&&/scheduled|repeats|due/.test(e.st));
  $('chpSched').hidden=!pend.length;
  if(pend.length)$('chpSched').innerHTML=pend.map(e=>'\u23F0 <b>'+(e.st==='due'?'Due now':e.rec?'Repeats':schedWhenNpt(e.at))+'</b> &middot; '+esc(e.title)).join('<br>');
  chBodyWire(body,atBottom);
}
/* 2026-12-08: the message that put a chat in "Waiting for you" is highlighted (single chat and person threads) */
function waitingFor(name,host,dialog){
  if(dialog)return true;
  const w=((lastAct&&lastAct.workers)||[]).find(x=>x.name===name&&(x.host||'')===(host||''));
  return !!(w&&stCls(w)==='needs');
}
function markAsk(scope){
  scope.querySelectorAll('.bb.ask').forEach(b=>{b.classList.remove('ask');const t=b.querySelector('.ask-tag');if(t)t.remove();});
  const last=[...scope.querySelectorAll('.bb')].pop(); let b=null;
  // the newest Claude message, as long as nothing from the owner came after it
  for(const x of [...scope.querySelectorAll('.bb')].reverse()){if(x.classList.contains('me'))break; if(x.classList.contains('claude')){b=x;break;}}
  if(!b)return; b.classList.add('ask');
  const n=b.querySelector('.bb-n'); if(n&&!n.querySelector('.ask-tag'))n.insertAdjacentHTML('beforeend','<span class="ask-tag">\u26A0 needs you</span>');
}
function markAsks(body){
  if(CH.mode==='person'){
    body.querySelectorAll('section.thr').forEach(sec=>{const k=sec.dataset.thr||'', i=k.lastIndexOf('@'), nm=k.slice(0,i), hs=k.slice(i+1);
      const s=(CH.tasks||[]).find(x=>x.name===nm&&(x.host||'')===hs)||{};
      if(sec.classList.contains('needs')||waitingFor(nm,hs,s.live&&s.dialog))markAsk(sec);});
  }else if(CH.live&&waitingFor(CH.name,CH.host,CH.dialog))markAsk(body);
}
(()=>{const st=document.createElement('style');st.textContent=`
.bb.ask .bb-b{outline:2px solid var(--dot-needs,#f59e0b)!important;outline-offset:0;box-shadow:0 0 16px rgba(245,158,11,.35)!important;background:color-mix(in srgb,var(--dot-needs,#f59e0b) 9%,transparent)!important}
.bb.ask .bb-av{box-shadow:0 0 0 2px var(--dot-needs,#f59e0b)}
.ask-tag{margin-left:8px;font:700 10.5px/1 var(--mono,monospace);letter-spacing:.03em;color:#111;background:var(--dot-needs,#f59e0b);padding:3px 6px;border-radius:5px;vertical-align:1px;animation:askp 2.4s ease-in-out infinite}
@keyframes askp{50%{opacity:.6}}
@media (prefers-reduced-motion:reduce){.ask-tag{animation:none}}
`;document.head.appendChild(st);})();
function chBodyWire(body,atBottom){
  try{markAsks(body);}catch(e){}
  body.querySelectorAll('[data-fold]').forEach(b=>b.onclick=()=>{CH.fold[b.dataset.fold]=!CH.fold[b.dataset.fold];const y=body.scrollTop;chRender();body.scrollTop=y;});
  if(CH.stick||atBottom){body.scrollTop=body.scrollHeight;CH.stick=false;$('chpJump').hidden=true;chMarkSeen();}
  else{$('chpJump').hidden=false;
    const a=body.__anc; body.__anc=null;  // keep the message you were reading at the same spot
    if(a){const n=chFindKey(body,a.k);if(n){const br=body.getBoundingClientRect();body.scrollTop+=n.getBoundingClientRect().top-br.top-a.off;}}}
}
/* 2026-12-05: a person's Timeline as Google-Chat-style threads: one card per ORDER (topic, status, host, last
   activity), the first message + "N more replies" + the last 3, click to expand, its own "Reply in thread" box.
   Threads sorted by last activity, newest at the bottom (as in Google Chat). No extra requests: the same
   /api/person batch fills every thread. */
const THR={open:{},draft:{},tgt:{}};
function thrKey(s){return s.name+'@'+(s.host||'');}
function thrState(s){
  const o=s.order||{};
  if(s.busy)return {c:'work',w:'Working'};
  if(s.live&&s.dialog)return {c:'needs',w:'Waiting for you'};
  if(s.live&&((s.order||{}).status==='done'||s.status==='done'))return {c:'end',w:'Done'};  // finished, session still open
  if(s.live)return {c:'idle',w:'Ready'};
  if(!s.loaded)return {c:'idle',w:'...'};
  return {c:'end',w:s.stop==='finished'||o.status==='done'||s.status==='done'?'Done':'Stopped'};
}
function chRenderThreads(){
  const body=$('chpBody'); const atBottom=body.scrollHeight-body.scrollTop-body.clientHeight<80;
  const openSys=new Set([...body.querySelectorAll('details[open][data-id]')].map(d=>d.dataset.id));
  const ae=document.activeElement, focusK=ae&&ae.dataset&&ae.dataset.thrIn, selS=ae&&ae.selectionStart, selE=ae&&ae.selectionEnd;
  // 2026-12-10: while a thread reply box has focus, do not rebuild the cards (replacing the focused textarea closes
  // the phone keyboard); render once when the box loses focus. Sends/clicks pass THR.force.
  if(focusK&&!THR.force&&body.contains(ae)){
    if(!THR.pend){THR.pend=1;ae.addEventListener('blur',()=>setTimeout(()=>{THR.pend=0;
      const a2=document.activeElement;if(!(a2&&a2.dataset&&a2.dataset.thrIn))chRender();},150),{once:true});}
    return;}
  THR.force=0;
  // a DM is shared by every order of that person: each Chat message goes to ONE thread, the order that had
  // started most recently before it (else the earliest order), so threads do not repeat each other's messages
  const own={};
  CH.srcs.forEach((s,i)=>(s.chat||[]).forEach(x=>{const k=x.t+'|'+normT(x.text).slice(0,60);(own[k]=own[k]||[]).push(i);}));
  const pick={};
  Object.entries(own).forEach(([k,ix])=>{if(ix.length<2)return;const t=+k.split('|')[0];
    const before=ix.filter(i=>(CH.srcs[i].t0||0)<=t+5).sort((a,b)=>(CH.srcs[b].t0||0)-(CH.srcs[a].t0||0));
    pick[k]=before.length?before[0]:ix.slice().sort((a,b)=>(CH.srcs[a].t0||0)-(CH.srcs[b].t0||0))[0];});
  const th=CH.srcs.map((s,i)=>{
    const chat=(s.chat||[]).filter(x=>{const k=x.t+'|'+normT(x.text).slice(0,60);return !(k in pick)||pick[k]===i;});
    const ev=chMergeFrom(s.items.map(x=>Object.assign({},x,{ordHost:s.host})),chat);
    const last=Math.max(0,...ev.filter(e=>!(e.kind==='sys'&&e.small)).map(e=>e.t||0));
    return {s,i,ev,last:last||(s.t||0)};
  }).sort((a,b)=>a.last-b.last);
  // 2026-12-10 tl2 (owner feedback: "the timeline can be confusing"): ONE list of this person's conversations, newest
  // activity first, waiting-for-you pinned on top, done ones dimmed. The whole card opens the conversation full size
  // (back arrow returns here); a small Reply opens a quick-reply box inside the card. Older orders (not loaded yet)
  // show as cards from the activity data; "Load older" fetches their messages.
  const wOf=(n,hs)=>((lastAct&&lastAct.workers)||[]).find(w=>w.name===n&&(w.host||'')===(hs||''))||(CH.tasks||[]).find(w=>w.name===n&&(w.host||'')===(hs||''))||null;
  const cards=th.map(({s,i,ev,last})=>{
    const w=wOf(s.name,s.host), msgs=ev.filter(e=>e.kind==='msg');
    let st=thrState(s); if(w&&stCls(w)==='needs')st={c:'needs',w:w.crashed&&w.resumable&&!w.live?'Stopped':'Waiting for you'};
    const lm=msgs[msgs.length-1], p=lm&&partyOf(lm);
    return {k:thrKey(s),s,i,w,st,last,n:s.loaded?msgs.length:null,
      who:lm?(p==='claude'?'Claude':p==='me'?'You':p==='bot'?'Bot as '+OWNER:firstName(lm.who||'Teammate')):'',
      text:lm?plain(lm.text):'',unread:!!(CH.seen&&ev.some(e=>e.t>CH.seen&&e.party!=='owner'))};});
  (CH.older||[]).forEach(o=>{const w=wOf(o.name,o.host)||o, c=stCls(w), lm=lastMsg(w);
    cards.push({k:thrKey(o),s:o,i:-1,w,st:{c,w:c==='work'?'Working':c==='needs'?(w.crashed?'Stopped':'Waiting for you'):w.live?'Ready':(w.stop==='finished'||w.status==='done'?'Done':'Stopped')},
      last:lm.t||o.t||0,n:null,who:lm.who,text:plain(lm.text),unread:unreadOf(w)>0,older:true});});
  const rk=c=>c.st.c==='needs'?0:1;
  cards.sort((a,b)=>(rk(a)-rk(b))||(b.last-a.last));
  const nW=cards.filter(c=>c.st.c==='needs').length;
  let h=!cards.length?'':'<div class="pvc-head"><span>'+cards.length+' conversation'+(cards.length===1?'':'s')+'</span>'+(nW?'<span class="pvc-hw">'+nW+' waiting for you</span>':'')+
    '<span class="pvc-tip">Tap a conversation to open it</span></div>';
  if(!cards.length)h+=CH.loading||CH.srcs.some(s=>!s.loaded)?ldrHtml('Loading conversations\u2026'):'<div class="chp-empty">No conversations.</div>';
  cards.forEach(c=>{
    if(pvNoStart(c)){h+=pvStartRow(c);return;}
    const {k,s,i,w,st}=c, o=s.order||{}, where=o.where||s.where||(w&&w.where)||'';
    const topic=s.title||shortTitle({ask:s.ask||o.ask,name:s.name,title:w&&w.title}), full=plain(s.ask||o.ask||(w&&w.ask)||'');
    const src=pvSrc(s.name,where,!!(o.has_thread||s.has_thread));
    const hic=s.host==='phone'?'\u{1F4F1}':'\u{1F4BB}', cls=st.c==='needs'?'needs':st.c==='end'?'end':st.c==='work'?'work':'idle';
    const sched=schedIcon((w||{}).sched);
    h+='<section class="thr pvc '+cls+(c.unread?' unread':'')+'" data-thr="'+esc(k)+'" data-pv-open="'+esc(k)+'" role="button" tabindex="0" aria-label="Open conversation: '+esc(topic)+'" title="'+esc(full.slice(0,300))+'">'+
      '<div class="pvc-top"><span class="pvc-sd '+cls+'" aria-hidden="true"></span><div class="pvc-t">'+esc(topic)+'</div>'+
      (c.unread?'<span class="pvc-new" title="New messages">new</span>':'')+'<span class="pvc-tm">'+esc(rowTime(c.last))+'</span><span class="pvc-chev" aria-hidden="true">›</span></div>'+
      '<div class="pvc-meta"><span class="pill-st '+st.c+'">'+esc(st.w)+'</span>'+src+sched+
      (c.n!=null?'<span class="pvc-n">'+c.n+' message'+(c.n===1?'':'s')+'</span>':'')+
      (s.hint&&s.live&&st.c==='work'?'<span class="pvc-n">'+esc(s.hint)+'</span>':'')+
      '<span class="pvc-id" title="'+esc((s.host||HOST)+' · '+s.name)+'">'+hic+' '+esc(s.name)+'</span></div>'+
      (c.text?'<div class="pvc-pv">'+(c.who?'<b>'+esc(c.who)+':</b> ':'')+esc(c.text.slice(0,400))+'</div>':(!s.loaded&&!c.older?'<div class="pvc-pv muted">Loading…</div>':''));
    const ended=!s.live, canRestart=s.resumable||/^ORDER-/.test(s.name), rOpen=!!(THR.open[k]||THR.draft[k]);
    h+='<div class="pvc-acts">'+(/^ALARM-/.test(s.name)?'':'<button type="button" class="btn sm ghost pvc-rb" '+(c.older?'data-pv-load="'+esc(k)+'"':'data-thr-x="'+esc(k)+'"')+' aria-expanded="'+rOpen+'">↩ Reply</button>')+
      (canRename(s.name)?'<button type="button" class="btn sm ghost" data-pv-rn="'+esc(k)+'" title="Name this task: it then shows as its own chat">Rename</button>':'')+
      (canRemove(s.name)?'<button type="button" class="btn sm ghost" data-pv-arc="'+esc(k)+'">Archive</button><button type="button" class="btn sm ghost danger" data-pv-del="'+esc(k)+'">Delete</button>':'')+
      '<span class="pvc-open">Open conversation ›</span></div>';
    // the quick-reply box: Claude (default) | Chat as owner -> <person>, only when the order has a Chat thread/DM
    const hasThr=!!(o.has_thread||s.has_thread), toChat=hasThr&&THR.tgt[k]==='chat';
    const peer=chatPeer(Object.assign({about:(CH.person||{}).name},o,{where:o.where||s.where}));
    const dis=!toChat&&ended&&!canRestart;
    const ph=toChat?'Reply to '+firstName(peer)+' in Google Chat':ended?(canRestart?(PANE?'Message Claude (restarts)':'Message Claude (restarts this chat)'):'This session has ended'):'Message Claude';
    if(i>=0&&rOpen&&!/^ALARM-/.test(s.name))h+='<div class="thr-r'+(toChat?' chat':'')+'">'+
      (hasThr?'<div class="thr-tg" role="radiogroup" aria-label="Send to"><button role="radio" data-thr-t="claude" data-k="'+esc(k)+'" aria-checked="'+(!toChat)+'" title="Send to Claude">'+TG_C+'<span class="lb">Claude</span></button>'+
        '<button role="radio" class="chat" data-thr-t="chat" data-k="'+esc(k)+'" aria-checked="'+toChat+'" title="Post in Google Chat as '+esc(OWNER)+' → '+esc(firstName(peer))+'">'+GCHAT_SVG+'<span class="lb">Chat as '+esc(OWNER)+' → '+esc(firstName(peer))+'</span></button></div>':'')+
      '<textarea rows="1" maxlength="'+(toChat?4000:8000)+'" data-thr-in="'+esc(k)+'" data-i="'+i+'" placeholder="'+esc(ph)+'"'+(dis?' disabled':'')+'>'+
      esc(THR.draft[k]||'')+'</textarea><button class="thr-send'+(toChat?' chat':'')+'" data-thr-send="'+i+'" aria-label="'+(toChat?'Post in Google Chat':'Send to Claude')+'" title="'+(toChat?'Post in Google Chat as '+esc(OWNER):'Send to Claude')+'"'+(dis?' disabled':'')+'>'+
      '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M3.4 20.4l17.45-7.48a1 1 0 000-1.84L3.4 3.6a.99.99 0 00-1.39.91L2 9.12c0 .5.37.93.87.99L17 12 2.87 13.88c-.5.07-.87.5-.87 1l.01 4.61c0 .71.73 1.2 1.39.91z"/></svg></button></div>';
    h+='</section>';
  });
  if((CH.older||[]).length)h+='<div class="chp-more"><button class="btn sm ghost" id="chOlder">Load older messages ('+CH.older.length+')</button></div>';
  const first=CH.stick; CH.stick=false;
  if(!chSetBody(body,h)){pvWire(body,first,focusK);return;}
  const ob=$('chOlder'); if(ob)ob.onclick=loadOlder;
  const byK=k=>cards.find(c=>c.k===k);
  body.querySelectorAll('[data-thr-x]').forEach(b=>b.onclick=e=>{e.stopPropagation();const k=b.dataset.thrX;THR.open[k]=!THR.open[k];const y=body.scrollTop;THR.force=1;chRender();body.scrollTop=y;
    if(THR.open[k]){const t=body.querySelector('[data-thr-in="'+CSS.escape(k)+'"]');if(t)t.focus();}});
  body.querySelectorAll('[data-pv-load]').forEach(b=>b.onclick=e=>{e.stopPropagation();const k=b.dataset.pvLoad, ix=(CH.older||[]).findIndex(o=>thrKey(o)===k);
    if(ix<0)return; CH.srcs.push(CH.older.splice(ix,1)[0]); THR.open[k]=1; THR.force=1; CH.loading=false; chPollPerson(true).then(()=>{const t=body.querySelector('[data-thr-in="'+CSS.escape(k)+'"]');if(t)t.focus();});});
  body.querySelectorAll('[data-pv-arc]').forEach(b=>b.onclick=e=>{e.stopPropagation();const c=byK(b.dataset.pvArc);if(c)orderArchive(c.s.name,c.s.host||'',true,b);});
  body.querySelectorAll('[data-pv-del]').forEach(b=>b.onclick=e=>{e.stopPropagation();const c=byK(b.dataset.pvDel);if(c)orderDelete(c.s.name,c.s.host||'');});
  body.querySelectorAll('[data-pv-again]').forEach(b=>b.onclick=e=>{e.stopPropagation();const c=byK(b.dataset.pvAgain);if(c)startAgain(c.s.name,c.s.host||'',b);});
  body.querySelectorAll('[data-pv-rn]').forEach(b=>b.onclick=e=>{e.stopPropagation();const c=byK(b.dataset.pvRn);if(c)renameAsk([{name:c.s.name,host:c.s.host||''}],(c.w&&c.w.label)||'');});
  body.querySelectorAll('[data-pv-open]').forEach(sec=>{
    const open=()=>{const c=byK(sec.dataset.pvOpen);if(!c)return;chMarkSeen();chatOpen(c.s.name,c.s.host||'',{back:{person:CH.person}});};
    sec.onclick=e=>{if(e.target.closest('button,textarea,input,a,select,label,.thr-r,.att-chips'))return;
      const sl=getSelection&&getSelection(); if(sl&&!sl.isCollapsed&&sec.contains(sl.anchorNode))return; open();};
    sec.onkeydown=e=>{if(e.target!==sec)return;if(e.key==='Enter'||e.key===' '){e.preventDefault();open();}};});
  body.querySelectorAll('[data-thr-in]').forEach(t=>{
    const grow=()=>{t.style.height='auto';t.style.height=Math.min(t.scrollHeight,innerHeight*0.35)+'px';};
    t.oninput=()=>{THR.draft[t.dataset.thrIn]=t.value;grow();};
    t.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();thrSend(+t.dataset.i,t);}
      else if(e.key==='Escape'&&!t.value){e.preventDefault();THR.open[t.dataset.thrIn]=0;THR.force=1;chRender();}};
    if(t.value)grow();
    if(focusK&&t.dataset.thrIn===focusK){t.focus();try{t.setSelectionRange(selS,selE);}catch(x){}}
  });
  body.querySelectorAll('[data-thr-t]').forEach(b=>b.onclick=e=>{e.stopPropagation();THR.tgt[b.dataset.k]=b.dataset.thrT;const y=body.scrollTop;THR.force=1;chRender();body.scrollTop=y;
    const t=body.querySelector('[data-thr-in="'+CSS.escape(b.dataset.k)+'"]');if(t)t.focus();});
  body.querySelectorAll('[data-thr-send]').forEach(b=>b.onclick=e=>{e.stopPropagation();const i=+b.dataset.thrSend;
    thrSend(i,body.querySelector('[data-thr-in][data-i="'+i+'"]'));});
  pvWire(body,first,focusK);
}
/* 2026-12-10: an order that never got going (Claude exited before it wrote anything: no transcript) or is still
   starting is ONE row: its request text + the state (the start strip's short line, or "Could not start" with a
   Start again button). pvNoStart() decides; it is pure on the card data (dashboard/tests/test_nostart.py). */
function pvNoStart(c){const s=c.s||{}, w=c.w||{};
  if(/^(ALARM|TEAMS)-/.test(s.name||''))return false;
  if(w.nostart||w.status==='starting'||(w.startp&&!s.live))return true;
  return !!(s.loaded&&!s.live&&!s.resumable&&!(s.items||[]).length&&!(s.chat||[]).length);}
function pvStartRow(c){const s=c.s, w=c.w||{}, starting=w.status==='starting'&&!/^Start failed/.test(w.startp||'');
  const ask=plain(s.ask||(s.order||{}).ask||w.ask||'')||s.name, k=c.k;
  return '<section class="thr pvc '+(starting?'work':'end')+'" data-thr="'+esc(k)+'" data-pv-open="'+esc(k)+'" role="button" tabindex="0" aria-label="Open: '+esc(ask.slice(0,80))+'">'+
    '<div class="pvc-top"><span class="pvc-sd '+(starting?'work':'end')+'" aria-hidden="true"></span><div class="pvc-t">'+esc(ask.slice(0,160))+'</div><span class="pvc-tm">'+esc(rowTime(c.last))+'</span></div>'+
    '<div class="pvc-meta"><span class="pill-st '+(starting?'work':'end')+'">'+(starting?'Starting':'Could not start')+'</span>'+
    '<span class="pvc-n">'+esc(starting?(w.startp||'starting a worker\u2026'):(w.startp||'Claude had not saved anything yet'))+'</span>'+
    '<span class="pvc-id">'+esc(s.name)+'</span>'+(starting?'':'<button type="button" class="btn sm pvc-again" data-pv-again="'+esc(k)+'">Start again</button>')+
    (canRemove(s.name)?'<button type="button" class="btn sm ghost" data-pv-arc="'+esc(k)+'">Archive</button><button type="button" class="btn sm ghost danger" data-pv-del="'+esc(k)+'">Delete</button>':'')+'</div></section>';}
/* 2026-12-10 Archive / Delete (server: activity.archive_order / delete_order; forwarded to the host that owns it).
   Only ORDER chats; never the owner's main sessions. */
let ARC_OPEN=false;
function canRemove(n){return /^ORDER-/.test(n||'')&&!/^(GLOBAL\d*|LAPTOP|KEEPER|MAIN)$/.test(n||'');}
function rowMenu(btn,name,host){
  document.querySelectorAll('.rc-pop').forEach(x=>x.remove());
  const m=document.createElement('div'); m.className='menu rc-pop'; m.setAttribute('role','menu');
  m.innerHTML='<button role="menuitem" data-a="arc">Archive</button><button role="menuitem" class="danger" data-a="del">Delete\u2026</button>';
  btn.closest('.rc').appendChild(m);
  m.onclick=e=>{e.stopPropagation();const a=e.target.closest('[data-a]');if(!a)return;m.remove();
    if(a.dataset.a==='arc')orderArchive(name,host,true);else orderDelete(name,host);};
  setTimeout(()=>document.addEventListener('click',()=>m.remove(),{once:true}),0);
}
function afterRemove(name,host){
  if(lastAct){lastAct.workers=(lastAct.workers||[]).filter(w=>!(w.name===name&&(w.host||'')===(host||'')));lastAct.needs=(lastAct.needs||[]).filter(n=>n!==name);}
  if(CH.mode==='person'){CH.srcs=CH.srcs.filter(x=>!(x.name===name&&(x.host||'')===(host||'')));CH.older=(CH.older||[]).filter(x=>!(x.name===name&&(x.host||'')===(host||'')));THR.force=1;try{chRender();}catch(e){}}
  else if(CH.name===name&&(CH.host||'')===(host||''))chatClose();
  try{renderList(lastAct);}catch(e){} setTimeout(()=>{try{loadActivity();}catch(e){}},800);
}
async function orderArchive(name,host,on,btn){
  if(btn)btn.disabled=true;
  let j; try{j=await actPost({action:'order_archive',name,host,on});}catch(e){j={ok:false,msg:''+e};}
  toast(j.msg||(j.ok?(on?'Archived':'Restored'):'failed'));
  if(j.ok){if(on)afterRemove(name,host);else setTimeout(()=>{try{loadActivity();}catch(e){}},300);} else if(btn)btn.disabled=false;
}
function delDialog(name){
  return new Promise(res=>{const d=document.createElement('div'); d.className='dlg-scrim';
    d.innerHTML='<div class="dlg" role="dialog" aria-modal="true" aria-labelledby="dlgT"><h3 id="dlgT">Delete '+esc(name)+'?</h3>'+
      '<p>This closes its session and removes it from the dashboard; the Claude transcript stays on disk unless you tick \u201calso delete the transcript\u201d. '+
      'Its order files go to orders/trash/ and can be restored for 7 days.</p>'+
      '<label class="row small"><input type="checkbox" id="dlgTx"> also delete the transcript</label>'+
      '<div class="dlg-b"><button class="btn sm ghost" data-r="0">Cancel</button><button class="btn sm danger" data-r="1">Delete</button></div></div>';
    document.body.appendChild(d);
    const done=v=>{const tx=!!(d.querySelector('#dlgTx')||{}).checked;d.remove();res(v?{tx}:null);};
    d.onclick=e=>{if(e.target===d)done(false);const b=e.target.closest('[data-r]');if(b)done(b.dataset.r==='1');};
    d.onkeydown=e=>{if(e.key==='Escape')done(false);};
    setTimeout(()=>{const b=d.querySelector('[data-r="0"]');if(b)b.focus();},20);});
}
async function orderDelete(name,host){
  const c=await delDialog(name); if(!c)return;
  let j; try{j=await actPost({action:'order_delete',name,host,transcript:c.tx});}catch(e){j={ok:false,msg:''+e};}
  if(!j.ok&&j.confirm==='working'){
    if(!confirm(name+' is working right now. Stop it and delete it anyway?'))return;
    try{j=await actPost({action:'order_delete',name,host,transcript:c.tx,force:true});}catch(e){j={ok:false,msg:''+e};}}
  toast(j.msg||(j.ok?'Deleted':'failed'));
  if(j.ok)afterRemove(name,host);
}
async function startAgain(name,host,btn){
  if(btn){btn.disabled=true;btn.textContent='Starting\u2026';}
  let j; try{j=await actPost({action:'session_resume',name,host,again:true});}catch(e){j={ok:false,msg:''+e};}
  toast(j.msg||(j.ok?'Started again':'failed'));
  if(j.ok){STP_SEEN[name+'@'+(host||'')]=Date.now(); setTimeout(()=>{try{loadActivity();}catch(e){}},1500); chatOpen(name,host||'',{starting:true});}
  else if(btn){btn.disabled=false;btn.textContent='Start again';}
}
// person view: newest first, so it opens at the TOP (not the bottom like a chat); no "New messages" jump button
function pvWire(body,first,focusK){
  try{chBodyWire(body,false);}catch(e){}
  if(first)CH.pvTop=true;  // stays at the top while the cards load / re-sort, until the owner scrolls
  if(CH.pvTop&&!focusK)body.scrollTop=0;
  $('chpJump').hidden=true;
}
['wheel','touchmove','keydown'].forEach(ev=>$('chpBody').addEventListener(ev,()=>{CH.pvTop=false;},{passive:true}));
// 2026-12-10 tl2: where a conversation comes from (chip on the person-view card)
function pvSrc(name,where,hasThr){
  if(/^TEAMS-/.test(name||'')||/teams/i.test(where||''))return '<span class="pvc-src teams" title="Microsoft Teams">Teams</span>';
  if(/^dashboard/i.test(where||'')||(!hasThr&&!where))return '<span class="pvc-src dash" title="Started from this dashboard">Dashboard</span>';
  return '<span class="pvc-src gchat" title="Google Chat'+(where?' · '+esc(where):'')+'">'+GCHAT_SVG+'Google Chat</span>';
}
async function thrSend(i,el){
  if(!el)return; const s=CH.srcs[i]; if(!s)return;
  const text=el.value.trim(); if(!text)return;
  const k=thrKey(s), toChat=!!((s.order||{}).has_thread||s.has_thread)&&THR.tgt[k]==='chat';
  CH.ri=i; CH.target=toChat?'chat':'claude';
  await chSend({text,el,key:k,peer:toChat?chatPeer(Object.assign({about:(CH.person||{}).name},s.order||{},{where:(s.order||{}).where||s.where})):''});
  CH.target='claude';
}
$('chpBody').addEventListener('scroll',()=>{const b=$('chpBody');if(!$('chp').hidden&&b.clientHeight){CH.lastScroll=b.scrollTop;CH.lastBottom=b.scrollHeight-b.scrollTop-b.clientHeight<80;}if(b.scrollHeight-b.scrollTop-b.clientHeight<80){$('chpJump').hidden=true;chMarkSeen();}});
$('chpJump').onclick=()=>{const b=$('chpBody');b.scrollTop=b.scrollHeight;$('chpJump').hidden=true;};
// a wheel over the panel never scrolls the page behind it (header, footer, short timelines)
$('chp').addEventListener('wheel',e=>{
  // 2026-12-09: a horizontal wheel (Shift + wheel, trackpad) is left to
  // the browser when something under the cursor can scroll sideways (tables, code blocks, wide screens).
  if(e.shiftKey||Math.abs(e.deltaX)>Math.abs(e.deltaY)){
    const d=e.deltaX||e.deltaY;
    for(let n=e.target;n&&n!==document.body;n=n.parentElement){
      if(n.scrollWidth>n.clientWidth+1&&/(auto|scroll)/.test(getComputedStyle(n).overflowX)){
        if(!e.deltaX){n.scrollLeft+=d;e.preventDefault();}  // Shift + wheel: scroll it ourselves (works on every OS)
        return;}
    }
    e.preventDefault(); return;
  }
  const el=e.target.closest('.chp-body,textarea,.sb,pre,.chp-ask');
  if(!el){e.preventDefault();return;}
  const up=e.deltaY<0, atEnd=up?el.scrollTop<=0:el.scrollTop+el.clientHeight>=el.scrollHeight-1;
  if(atEnd)e.preventDefault();
},{passive:false});
$('chpClose').onclick=()=>chBack();
$('chpInfoBtn').onclick=()=>{$('chpInfo').hidden=!$('chpInfo').hidden;$('chpMenu').hidden=true;};
$('chpMenuBtn').onclick=e=>{e.stopPropagation();$('chpMenu').hidden=!$('chpMenu').hidden;};
document.addEventListener('click',e=>{if(!e.target.closest('#chpMenu,#chpMenuBtn'))$('chpMenu').hidden=true;if(!e.target.closest('#clMenu,#clMenuBtn')&&$('clMenu'))$('clMenu').hidden=true;}); $('chpScrim').onclick=chatClose;
const chIn=$('chpIn');
function chGrow(){chIn.style.height='auto';chIn.style.height=Math.min(chIn.scrollHeight,innerHeight*0.4)+'px';}
chIn.addEventListener('input',()=>{chDraft[CH.name]=chIn.value;chGrow();});
chIn.addEventListener('keydown',e=>{
  // 2026-12-08: Ctrl + Enter = stop what Claude is doing and send this instead (like Esc + Enter in the terminal)
  if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)&&!e.isComposing){e.preventDefault();chInterruptSend();}
  else if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();chSend();}
  else if(e.key==='Escape'&&!chIn.value){e.preventDefault();chatClose();}
});
$('chpSend').onclick=chSend;
async function chSend(opt){
  // opt (2026-12-05 threads): {text, el, key} = a thread's own reply box in the person view (CH.ri = that thread)
  const box=opt&&opt.el||chIn, text=(opt&&opt.text!=null?opt.text:chIn.value).trim(); if(!text||!CH.name)return;
  const T=tgt(), src=CH.mode==='person'?CH.srcs[CH.ri]:null;
  const clr=()=>{box.value='';if(opt&&opt.key)delete THR.draft[opt.key];else{delete chDraft[CH.name];chGrow();}};
  // 2026-12-07: restore the text when a send fails (the box is emptied at once, before the POST returns)
  const back=()=>{const el=opt&&opt.key?document.querySelector('[data-thr-in="'+CSS.escape(opt.key)+'"]'):chIn;
    if(opt&&opt.key)THR.draft[opt.key]=text;else chDraft[CH.name]=text; if(el&&!el.value){el.value=text;if(el===chIn)chGrow();}};
  const addTmp=tmp=>{if(src){src.items.push(Object.assign({},tmp));personMerge();}else CH.items.push(tmp);};
  const toChat=CH.target==='chat'&&!CH.newWorker;
  if(CH.newWorker||(!toChat&&src&&!T.live&&!T.resumable&&!CH.starting)){
    $('chpSend').disabled=true;
    try{const j=await actPost({action:'worker_request',from:T.name,text,host:T.host});toast(j.msg||(j.ok?'starting':'failed'));
      if(j.ok){clr();CH.newWorker=false;if(j.name)chatOpen(j.name,j.host||'',{starting:true});}}
    catch(e){toast(''+e);}
    $('chpSend').disabled=false; setTimeout(loadActivity,800); return;}
  if(!T.live&&!CH.starting&&CH.target!=='chat'){
    if(!T.resumable){CH.newWorker=true;return chSend(opt);}
    const tmp={id:'tmp'+Date.now(),t:Date.now()/1000,party:'owner',src:'dashboard (restarting)',text};
    if(CH.mode==='person'&&!src){tmp.ord=T.name;tmp.ordHost=T.host;}
    clr(); addTmp(tmp); CH.stick=!src; THR.force=1; chRender(); $('chpSend').disabled=true;
    const setSrc=v=>{tmp.src=v;if(src){const x=src.items.find(y=>y.id===tmp.id);if(x)x.src=v;personMerge();}};
    try{const j=await actPost({action:'session_resume',name:T.name,host:T.host,text});
      if(j.ok){CH.starting=true;CH.resumed=Date.now()/1000;setSrc('dashboard');
        if(src)src.live=true; toast('Restarting the chat...');}
      else{setSrc('NOT SENT');back();toast('Not sent: '+(j.msg||'failed'));}}
    catch(e){setSrc('NOT SENT');back();toast(''+e);}
    chHeader(); chRender(); setTimeout(()=>{CH.starting=false;chPoll(true);loadActivity();},6000); return;}
  if(toChat){const who=(opt&&opt.peer)||chatPeer(T.order);
    if(!confirm('Post this in '+((T.order||{}).platform==='teams'?'Microsoft Teams':'Google Chat')+' to '+who+' as '+OWNER+'?\n\n'+text.slice(0,500)))return;}
  $('chpSend').disabled=true; clr();
  // optimistic bubble (the box is already empty, so the text never sits there while the POST runs)
  const tmp={id:'tmp'+Date.now(),t:Date.now()/1000,party:'owner',src:toChat?'Chat (sending)':'dashboard (sending)',text};
  if(CH.mode==='person'&&!src){tmp.ord=T.name;tmp.ordHost=T.host;}
  if(toChat&&src){src.chat=(src.chat||[]).concat([Object.assign({},tmp,{who:OWNER,ord:src.name,ordHost:src.host,id:src.name+':'+tmp.id})]);personMerge();}
  else if(toChat)CH.chat.push(Object.assign({},tmp,{who:OWNER})); else addTmp(tmp);
  CH.stick=!src; chRender();
  const setSrc=v=>{tmp.src=v;if(src){const x=src.items.find(y=>y.id===tmp.id)||(src.chat||[]).find(y=>y.id===src.name+':'+tmp.id);if(x)x.src=v;personMerge();}
    else if(toChat){const x=CH.chat.find(y=>y.id===tmp.id);if(x)x.src=v;}};
  try{const j=await actPost(toChat?{action:'chat_post',name:T.name,text,host:T.host}:{action:'session_send',name:T.name,text,host:T.host});
    if(j.ok&&/^screen:\n/.test(j.msg||'')){setSrc('command');cmdScreen(text,j.msg.slice(8));}
    else if(j.ok){setSrc(toChat?'Chat':'dashboard'); if(!toChat)undoOffer(T,text,box);}
    else{setSrc('NOT SENT');back();toast('Not sent: '+(j.msg||'failed'));}}
  catch(e){setSrc('NOT SENT');back();toast(''+e);}
  $('chpSend').disabled=false; chRender();
  setTimeout(()=>toChat?(src?personFetch([src],true,false).then(()=>{personMerge();chRender();}).catch(()=>{}):chThread()):chPoll(false),1500);
}
/* 2026-12-08: cancel a message right after sending, like Esc in the Claude terminal: for 10 s an
   "Undo" bar (or Esc) interrupts Claude (Esc key to the session) and puts the text back in the box. */
let UNDO=null;
/* 2026-12-09: scroll the messages with the standard keys, also while typing in the box:
   Page Up / Page Down = one screen, Ctrl + Home / Ctrl + End = top / bottom (multiview: the active pane). */
window.chScrollKey=k=>{const b=$('chpBody'); if(!b||!b.offsetParent)return false;
  const h=Math.max(80,b.clientHeight*0.85);
  if(k==='PageUp')b.scrollBy({top:-h,behavior:'smooth'}); else if(k==='PageDown')b.scrollBy({top:h,behavior:'smooth'});
  else if(k==='Home')b.scrollTo({top:0,behavior:'smooth'}); else if(k==='End')b.scrollTo({top:b.scrollHeight,behavior:'smooth'});
  else return false; return true;};
document.addEventListener('keydown',e=>{
  const pg=(e.key==='PageUp'||e.key==='PageDown')&&!e.altKey&&!e.ctrlKey&&!e.metaKey&&!e.shiftKey,
        he=(e.key==='Home'||e.key==='End')&&(e.ctrlKey||e.metaKey)&&!e.altKey&&!e.shiftKey;
  if(!(pg||he)||document.body.classList.contains('mvx'))return;  // multiview parent: mvKey forwards to the active pane
  if(document.getElementById('cmdScr')||document.getElementById('msgMenu'))return;
  if(window.chScrollKey(e.key)){e.preventDefault();e.stopPropagation();}},true);
/* 2026-12-09: the screen a /command showed (/usage, /status, /context ...), in a closable overlay */
function cmdScreen(cmd,txt){
  let o=document.getElementById('cmdScr'); if(o)o.remove();
  o=document.createElement('div'); o.id='cmdScr';
  o.style.cssText='position:fixed;inset:0;z-index:9998;background:rgba(0,0,0,.55);display:flex;align-items:center;justify-content:center;padding:12px';
  o.innerHTML='<div style="background:var(--surface,#0d141b);color:var(--text,#e6edf3);border:1px solid var(--border,#2a3a48);border-radius:12px;max-width:min(960px,96vw);max-height:88vh;display:flex;flex-direction:column;box-shadow:0 12px 32px rgba(0,0,0,.5)">'+
    '<div style="display:flex;gap:8px;align-items:center;padding:10px 12px;border-bottom:1px solid var(--border,#2a3a48)"><b>'+esc(cmd)+'</b><span class="small" style="flex:1">what the session showed</span>'+
    '<button class="btn sm ghost" data-cs="copy">Copy</button><button class="btn sm" data-cs="x">Close</button></div>'+
    '<pre style="margin:0;padding:12px;overflow:auto;font:12px/1.35 ui-monospace,monospace;white-space:pre">'+esc(txt)+'</pre></div>';
  document.body.appendChild(o);
  o.onclick=ev=>{const b=ev.target.closest('[data-cs]'); if(ev.target===o||(b&&b.dataset.cs==='x'))o.remove();
    else if(b&&b.dataset.cs==='copy'){navigator.clipboard&&navigator.clipboard.writeText(txt).then(()=>toast('Copied'),()=>toast('Copy failed'));}};
}
document.addEventListener('keydown',ev=>{const o=document.getElementById('cmdScr'); if(o&&ev.key==='Escape'){ev.stopPropagation();o.remove();}},true);
async function chInterruptSend(){
  const T=tgt(); if(!chIn.value.trim()||!CH.name)return;
  if(T.live&&(T.busy||UNDO)&&!/^TEAMS-/.test(T.name)&&CH.target!=='chat'){
    undoClose();
    try{await actPost({action:'session_send',name:T.name,key:'Interrupt',host:T.host});toast('Interrupted, sending the new message');}catch(e){}
  }
  return chSend();
}
function undoOffer(T,text,box){
  undoClose(); let el=$('undoBar');
  if(!el){el=document.createElement('div');el.id='undoBar';el.className='undo-bar';document.body.appendChild(el);}
  el.innerHTML='<span>Sent to Claude</span><button type="button" class="btn sm" id="undoGo">Undo (Esc)</button><i class="undo-t"></i>';
  el.hidden=true;  // 2026-12-08: no bar; Esc within 10 s still takes the message back
  UNDO={T,text,box,until:Date.now()+10000,timer:setTimeout(undoClose,10000)};
  $('undoGo').onclick=undoNow;
}
function undoClose(){if(UNDO){clearTimeout(UNDO.timer);UNDO=null;} const el=$('undoBar'); if(el)el.hidden=true;}
async function undoNow(){
  const u=UNDO; if(!u||Date.now()>u.until)return false; undoClose();
  const b=u.box||chIn; if(b&&!b.value.trim()){b.value=u.text;b.dispatchEvent(new Event('input'));b.focus();}
  CH.items=(CH.items||[]).filter(x=>!(x.party==='owner'&&(x.text||'').replace(dashPfxRx(),'').trim()===u.text.trim()&&(x.t||0)>=Date.now()/1000-180)); chRender();
  try{const j=await actPost({action:'session_send',name:u.T.name,key:'Undo',text:u.text,host:u.T.host});
    if(j.ok)toast('Cancelled: Claude stopped, the message is removed, your text is back in the box');
    else toast('Could not cancel: '+(j.msg||'failed'));}
  catch(e){toast(''+e);}
  setTimeout(()=>chPoll(false),800); return true;
}
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&UNDO&&Date.now()<=UNDO.until&&!e.ctrlKey&&!e.altKey){e.preventDefault();e.stopPropagation();undoNow();}},true);
(()=>{const st=document.createElement('style');st.textContent=`
.undo-bar{position:fixed;left:50%;bottom:84px;transform:translateX(-50%);z-index:80;display:flex;align-items:center;gap:10px;padding:8px 10px 8px 14px;
 border-radius:10px;background:var(--bg2,#1b222c);border:1px solid var(--line,#2a3340);box-shadow:0 8px 24px rgba(0,0,0,.35);font-size:13px;overflow:hidden}
.undo-bar[hidden]{display:none}
.undo-bar .undo-t{position:absolute;left:0;bottom:0;height:2px;width:100%;background:var(--dot-needs,#f59e0b);transform-origin:left}
.undo-bar.run .undo-t{animation:undoT 10s linear forwards}
@keyframes undoT{to{transform:scaleX(0)}}
`;document.head.appendChild(st);})();
async function chKey(k){
  const T=tgt();
  if(k==='Escape'&&!T.dialog&&!confirm('Stop what Claude is doing right now?'))return;
  try{const j=await actPost({action:'session_send',name:T.name,key:k,host:T.host});toast(j.ok?(k==='Escape'?'Stopped':'Sent'):(j.msg||'failed'));}
  catch(e){toast(''+e);}
  setTimeout(()=>chPoll(false),800);
}
async function chClear(){
  const T=tgt();try{const j=await actPost({action:'needs_clear',name:T.name,host:T.host});toast(j.ok?'Removed from Waiting for you':(j.msg||'failed'));}catch(e){toast(''+e);}
  setTimeout(loadActivity,300);
}
document.addEventListener('keydown',e=>{if(e.key!=='Escape'||$('chp').hidden||document.activeElement===chIn)return;e.preventDefault();e.stopImmediatePropagation();
  if(!$('chpMenu').hidden){$('chpMenu').hidden=true;return;} if(!$('chpInfo').hidden){$('chpInfo').hidden=true;return;} chatClose();},true);
document.addEventListener('visibilitychange',()=>{if(chLive()){chPoll(false);if(Date.now()-(CH.chatAt||0)>30000)chThread();}});
document.addEventListener('click',e=>{const b=e.target.closest('.chp-oid');if(!b)return;e.stopPropagation();
  try{navigator.clipboard.writeText(b.dataset.oid);toast('Copied '+b.dataset.oid);}catch(x){toast(b.dataset.oid);}},true);
document.addEventListener('click',e=>{const b=e.target.closest('[data-open-chat]');if(!b)return;e.preventDefault();chatOpen(b.dataset.openChat,b.dataset.host||'');});
/* the Claude sessions list (Bots & services) */
function renderSessChats(d){
  const el=$('sessChats'); if(!el)return;
  const ss=(d&&d.sessions)||[];
  el.innerHTML=ss.length?'<div class="small">Open a chat with a session (both hosts):</div><div class="sess-chats">'+ss.map(s=>
    '<button class="btn sm" data-open-chat="'+esc(s.name)+'" data-host="'+esc(s.host||'')+'"><span class="sdot '+(s.working?'run':'')+'"></span>'+esc(s.name)+
    ' <span class="hs">'+esc(s.host||'')+'</span></button>').join('')+'</div>':'';
}
/* ---------- people grouping (Conversations + sidebar) ---------- */
const PP_COL=['#0f7a6c','#a15c00','#b4237a','#5b6b00','#00708f','#b33c1f','#6b5d00','#9c2f5c'];
function ppColor(n){if(ownerRx().test(n))return 'var(--p-owner)';let h=0;for(const c of n)h=(h*31+c.charCodeAt(0))>>>0;return PP_COL[h%PP_COL.length];}
function personOf(w){
  const who=(w.who||'').trim().replace(/^you$/i,OWNER);  // older hosts sent who='you' for owner sessions
  if(w.label&&(w.kind==='order'||w.kind==='session'))return nmLab(w.kind==='order'?who:OWNER,w.label);  // names2: its own chat
  if(w.kind!=='order')return ownerRx().test(who)?OWNER+' (sessions)':(who||'Claude sessions');
  if(ownerRx().test(who)&&w.about&&!ownerRx().test(w.about))return w.about;  // 2026-12-07: "dashboard, re DM with <person>"
  if(ownerRx().test(who))return /dashboard/i.test(w.where||'')?OWNER+' (dashboard)':OWNER;
  return who||'Unknown';
}
function nptDate(t){return new Date(t*1000).toLocaleDateString('en-CA',TZO);}
function people(ws){
  const P={}, today=nptDate(Date.now()/1000);
  ws.forEach(w=>{const n=personOf(w);const p=P[n]||(P[n]={name:n,ws:[],wait:0,work:0,doneToday:0,last:0});
    p.ws.push(w); if(w.status==='needs you')p.wait++; else if(w.status==='working'||w.status==='starting')p.work++;
    else if(w.status==='done'&&w.t&&nptDate(w.t)===today)p.doneToday++;
    p.last=Math.max(p.last,w.t||0);});
  return Object.values(P).sort((a,b)=>(b.wait-a.wait)||(b.work-a.work)||(b.last-a.last));
}
function ppAv(n,cls){return '<span class="'+cls+'" style="background:'+ppColor(n)+'" aria-hidden="true">'+esc((n[0]||'?').toUpperCase())+'</span>';}
let lastAct=null;

/* ---------- chat list (messenger home) ---------- */
let clFilter='all', clQuery='', grpMode='person';
try{grpMode=localStorage.getItem('grpMode2')||'person';}catch(e){}
function stWord(w){return w.crashed&&w.resumable&&!w.live?'Stopped':WORD[w.status]||w.status;}
function stCls(w){return w.status==='needs you'?'needs':(w.crashed&&w.resumable&&!w.live)?'needs':w.status==='working'||w.status==='starting'?'work':w.live?'idle':'end';}
/* 2026-12-11: markdown markers only (paired **x** / __x__ / *x* / `x`, heading #, quote >, table pipes): a bare "6*7" or
   "snake_case" in a preview stays as written (it showed "67") */
function plain(t){return (t||'').replace(/```[\s\S]*?```/g,' ').replace(/(\*\*|__)(?=\S)([\s\S]*?\S)\1/g,'$2')
  .replace(/(^|[\s(])[*_](?=\S)([^*_\n]*?\S)[*_](?=[\s).,!?:;]|$)/g,'$1$2').replace(/`([^`]*)`/g,'$1')
  .replace(/^\s{0,3}#{1,6}\s+/gm,'').replace(/^\s{0,3}>\s?/gm,'').replace(/^\s*\|?[-:| ]+\|[-:| ]*$/gm,' ')
  .replace(/^\s*\|\s*|\s*\|\s*$/gm,'').replace(/\s*\|\s*/g,' · ').replace(/\s+/g,' ').trim();}
function firstName(n){return (n||'').replace(/\s*\(.*$/,'').split(/[\s·]/)[0]||n;}
/* 2026-12-07: short title of an ask (server field "title" = activity.short_title; this is the fallback for cards
   from a host that has not got that field yet: the first sentence, cut at " -- ", max ~60 chars). */
function shortTitle(w){
  if(w&&w.title)return w.title;
  let t=plain((w&&w.ask)||'').replace(/https?:\/\/github\.com\/[^\/\s]+\/([^\/\s]+)\/pull\/(\d+)\S*/g,'$1#$2');
  t=t.replace(/^(?:(?:@[A-Z][\w.]*(?: [A-Z][\w.]*)?|@all)[\s,:]*)+/i,'').replace(/^(?:hi|hello|hey|dear)\b[^,.!?:]{0,24}[,.!:]\s*/i,'').trim();
  const m=/[.!?](\s|$)/.exec(t); if(m&&m.index>=8)t=t.slice(0,m.index+(t[m.index]==='?'?1:0));
  for(const sep of [' -- ',' — ',' – ',' - ']){const i=t.indexOf(sep);if(i>=12){t=t.slice(0,i);break;}}
  t=t.replace(/[\s,;:-]+$/,'');
  if(t.length>60){const c=t.slice(0,59),sp=c.lastIndexOf(' ');t=(sp>=30?c.slice(0,sp):c).replace(/[\s,;:-]+$/,'')+'…';}
  return t||(w&&w.name)||'';
}
function lastMsg(w){
  const c=[];
  if(w.reply&&w.reply.text)c.push({t:w.reply.t||0,who:'Claude',text:w.reply.text});
  if(w.followup)c.push({t:w.followup.t||0,who:firstName(w.followup.from),text:w.followup.text});
  (w.mine||[]).forEach(m=>c.push({t:m.t||0,who:'You',text:m.text}));
  if(w.ask)c.push({t:(w.t||0)-1,who:ownerRx().test(w.who||'')?'You':firstName(w.who),text:w.ask});
  c.sort((a,b)=>b.t-a.t); return c[0]||{t:w.t||0,who:'',text:''};
}
function seenOf(host,name){let a=0;try{a=+localStorage.getItem('chseen:'+(host||'')+':'+name)||0;}catch(e){}
  const b=lastAct&&lastAct.seen&&lastAct.seen[name+'@'+(host||'')]||0; return Math.max(a,b);}
/* 2026-12-07 ui2: opening a chat / person / thread marks those orders read up to now: localStorage at once, the list
   re-renders at once, and one small POST (seen_mark) stores it on this host, which mirrors it to the other host. */
let seenQ={}, seenT=null;
function markSeenWs(ws){
  const now=Math.floor(Date.now()/1000); let ch=false;
  (ws||[]).forEach(w=>{if(!w||!w.name)return; const k=w.name+'@'+(w.host||''), last=Math.max(lastMsg(w).t||0,(w.reply&&w.reply.t)||0), t=Math.max(now,last);
    if(seenOf(w.host,w.name)>=Math.max(last,1))return;  // 2026-12-07: already read up to its last message: no POST per poll
    try{localStorage.setItem('chseen:'+(w.host||'')+':'+w.name,String(t));}catch(e){}
    if(lastAct){lastAct.seen=lastAct.seen||{};lastAct.seen[k]=t;} seenQ[k]=t; ch=true;});
  if(!ch)return;
  if(lastAct)try{renderList(lastAct);}catch(e){}
  clearTimeout(seenT); seenT=setTimeout(()=>{const items=seenQ; seenQ={};
    fetch(api('/api/action'),{method:'POST',headers:{'Content-Type':'application/json','X-Dash':'1'},body:JSON.stringify({action:'seen_mark',items})}).catch(()=>{});},400);
}
function wsOf(name,host){return lastAct?(lastAct.workers||[]).filter(w=>w.name===name&&(w.host||'')===(host||'')):[];}
function unreadOf(w){const s=seenOf(w.host,w.name);let n=0;
  if(w.reply&&w.reply.t&&w.reply.t>s&&(s||w.reply.new))n++; if(w.followup&&w.followup.t>s&&s)n++; return n;}
function rowTime(t){if(!t)return '';const d=nptDate(t);return d===nptDate(Date.now()/1000)?nptTime(t):nptDay(t).replace(/,.*$/,'');}
function preview(w){
  if(w.startp)return /^Start failed/.test(w.startp)?'<span class="pv-st needs">'+esc(w.startp)+'</span>':  // 2026-12-10 start progress
    '<span class="pv-st work"><span class="spin" aria-hidden="true"></span>'+esc(w.startp)+'</span>';
  if(w.crashed&&w.resumable&&!w.live)return '<span class="pv-st needs">Stopped by a computer restart.</span> Type to continue.';
  if(w.status==='needs you')return '<span class="pv-st needs">Waiting for you:</span> '+esc(plain(w.question||lastMsg(w).text));
  const m=lastMsg(w), hint=w.status==='working'&&w.hint?'<span class="pv-st work">'+esc(w.hint)+'</span> ':'';
  return hint+(m.who?'<b>'+esc(m.who)+':</b> ':'')+esc(plain(m.text));
}
function rowHtml(r){
  // 2026-12-07: a person row is selected while its person view OR a task opened from it is shown
  const pn=r.person&&(r.person.name||r.title);
  const sel=!$('chp').hidden&&CH.name&&((r.person&&(CH.name==='person:'+pn||(CH.back&&CH.back.person&&CH.back.person.name===pn)||(r.person.ws||[]).some(w=>w.name===CH.name&&(w.host||'')===(CH.host||''))))||
    (!r.person&&CH.name===r.name&&(CH.host||'')===(r.host||'')));
  return '<div class="rc'+(sel?' sel':'')+'" role="button" tabindex="0" data-k="'+esc(r.key)+'">'+
    '<div class="rc-av" style="background:'+r.color+'">'+esc(r.initial)+'<span class="rc-dot '+r.cls+'" title="'+esc(r.word)+'"></span></div>'+
    '<div class="rc-m"><div class="rc-top"><span class="rc-name">'+esc(r.title)+'</span>'+(r.grp||'')+(r.sub?'<span class="rc-sub">'+esc(r.sub)+'</span>':'')+
    '<span class="rc-time'+(r.unread?' un':'')+'">'+rowTime(r.t)+'</span></div>'+
    '<div class="rc-bot"><span class="rc-pv">'+r.preview+'</span>'+(r.cls==='work'?'<span class="pill-st work">Working</span>':r.cls==='needs'?'<span class="pill-st needs">'+esc(r.word)+'</span>':'')+
    (r.cls==='needs'&&r.clr&&r.clr.length?'<button class="rc-clr btn sm warn" data-nclear="'+esc(r.key)+'" title="Remove from Waiting for you" aria-label="Clear: remove from Waiting for you">Clear \u2713</button>':'')+
    (r.resume?'<button class="rc-act" data-resume="'+esc(r.name)+'" data-host="'+esc(r.host||'')+'">Resume</button>':'')+
    (r.unread?'<span class="rc-cnt">'+r.unread+'</span>':'')+
    (!r.person&&canRemove(r.name)?'<button class="rc-more" data-rmore="'+esc(r.key)+'" aria-label="More for this chat" title="Archive / Delete" aria-haspopup="menu">\u22ef</button>':'')+'</div></div></div>';
}
const ROWS={};
let STL_T=null; const STL_SEEN={};
function renderList(d){
  if(!d)return;
  const ws=d.workers||[], q=clQuery.toLowerCase();
  // 2026-12-10: a chat that is starting refreshes the list every 3 s (max 3 min per chat), so its row shows the step
  try{const st=ws.filter(w=>w.startp||w.status==='starting').filter(w=>{const k=w.name+'@'+(w.host||'');STL_SEEN[k]=STL_SEEN[k]||Date.now();return Date.now()-STL_SEEN[k]<180000;});
    if(st.length&&!STL_T&&typeof loadActivity==='function')STL_T=setTimeout(()=>{STL_T=null;if(document.visibilityState==='visible')loadActivity();},3000);}catch(e){}
  /* 2026-12-10 (a "waiting" was missed on a scheduled order): a scheduled run moved the order phone -> laptop while its
     chat was open on the old host's (ended) copy, so the panel never showed "Waiting for you" and replies failed.
     When the open single chat is not live on its host but the same order is live on the other one, follow it. */
  try{if(CH.name&&CH.mode==='single'&&!$('chp').hidden){
    const mine=ws.find(w=>w.name===CH.name&&(w.host||'')===CH.host), moved=ws.find(w=>w.name===CH.name&&(w.host||'')!==CH.host&&w.live);
    if(moved&&!(mine&&mine.live)){toast(CH.name+' moved to the '+(moved.host||'other host')+': opening it there');chatOpen(CH.name,moved.host||'');}}}catch(e){}
  const pass=w=>clFilter==='all'?true:clFilter==='needs'?(w.status==='needs you'||(w.crashed&&w.resumable&&!w.live)):
    clFilter==='working'?(w.status==='working'||w.status==='starting'):(w.status==='done'||w.status==='ended');
  let rows=[];
  if(grpMode==='person'){
    people(ws).forEach(p=>{
      const sel=p.ws.filter(pass); if(!sel.length)return;
      const top=sel.slice().sort((a,b)=>(stCls(a)==='needs'?-1:0)-(stCls(b)==='needs'?-1:0)||lastMsg(b).t-lastMsg(a).t)[0];
      const cls=sel.some(w=>stCls(w)==='needs')?'needs':sel.some(w=>stCls(w)==='work')?'work':sel.some(w=>w.live)?'idle':'end';
      rows.push({key:'p:'+p.name,person:p,title:p.name,initial:(p.name[0]||'?').toUpperCase(),color:ppColor(p.name),
        cls,word:{needs:'Waiting for you',work:'Working',idle:'Ready',end:'Done'}[cls],t:Math.max(...sel.map(w=>lastMsg(w).t)),
        sub:sel.length>1?sel.length+' tasks':'',preview:preview(top),unread:sel.reduce((n,w)=>n+unreadOf(w),0),
        resume:sel.length===1&&top.crashed&&top.resumable&&!top.live,name:top.name,host:top.host,grp:schedIcon((sel.find(w=>w.sched)||{}).sched)+grpBadge(p.name,top.where),clr:needsOf(sel),
        search:(p.name+' '+sel.map(w=>(w.ask||'')+' '+w.name).join(' ')).toLowerCase()});
    });
  }else{
    ws.filter(pass).forEach(w=>{const who=personOf(w);
      rows.push({key:'o:'+(w.host||'')+':'+w.name,name:w.name,host:w.host,title:who,initial:(who[0]||'?').toUpperCase(),color:ppColor(who),
        cls:stCls(w),word:stWord(w),t:lastMsg(w).t,sub:shortTitle(w),preview:preview(w),unread:unreadOf(w),
        resume:w.crashed&&w.resumable&&!w.live,grp:schedIcon(w.sched)+grpBadge(who,w.where),clr:needsOf([w]),search:(who+' '+(w.ask||'')+' '+w.name).toLowerCase()});});
  }
  if(q)rows=rows.filter(r=>r.search.includes(q));
  const pin=rows.filter(r=>r.cls==='needs').sort((a,b)=>b.t-a.t), rest=rows.filter(r=>r.cls!=='needs').sort((a,b)=>
    ((a.cls==='work'?0:a.cls==='idle'?1:2)-(b.cls==='work'?0:b.cls==='idle'?1:2))||(b.t-a.t));
  // main Claude sessions (the owner's named sessions, phone sessions)
  const ss=(clFilter==='all'||clFilter==='working')?(d.sessions||[]).filter(x=>!/^ORDER-/.test(x.name)&&(!q||(x.name+' '+(x.label||'')).toLowerCase().includes(q))&&(clFilter==='all'||x.working)):[];
  const srows=ss.map(x=>({key:'s:'+x.host+':'+x.name,name:x.name,host:x.host,title:x.label?nmLab(OWNER,x.label):x.name,initial:x.name[0],color:'var(--p-claude)',
    cls:x.working?'work':'idle',word:x.working?'Working':'Ready',t:x.act,sub:(x.label?x.name+' ':'')+(x.host!==HOST?'on '+x.host:''),
    preview:x.working&&x.hint?'<span class="pv-st work">'+esc(x.hint)+'</span>':'Claude session',unread:0}));
  Object.keys(ROWS).forEach(k=>delete ROWS[k]); rows.concat(srows).forEach(r=>ROWS[r.key]=r);
  let h='';
  if(pin.length)h+='<div class="cl-div needs">Waiting for you</div>'+pin.map(rowHtml).join('');
  if(rest.length)h+=(pin.length?'<div class="cl-div">Chats</div>':'')+rest.map(rowHtml).join('');
  if(srows.length)h+='<div class="cl-div">Sessions</div>'+srows.map(rowHtml).join('');
  const arc=(d.archived||[]).filter(w=>!q||((w.ask||'')+' '+w.name+' '+personOf(w)).toLowerCase().includes(q));
  if(arc.length)h+='<details class="cl-arc"'+(ARC_OPEN?' open':'')+'><summary class="cl-div">Archived ('+arc.length+')</summary>'+
    arc.slice().sort((a,b)=>(b.archived_at||0)-(a.archived_at||0)).map(w=>'<div class="rc arc"><div class="rc-m"><div class="rc-top"><span class="rc-name">'+esc(personOf(w))+'</span>'+
      '<span class="rc-sub">'+esc(shortTitle(w))+'</span><span class="rc-time">'+rowTime(lastMsg(w).t)+'</span></div><div class="rc-bot"><span class="rc-pv">'+esc(w.name)+'</span>'+
      '<button class="btn sm ghost" data-unarc="'+esc(w.name)+'" data-host="'+esc(w.host||'')+'">Unarchive</button></div></div></div>').join('')+'</details>';
  if(!h)h='<div class="cl-empty">'+(clFilter==='needs'?'<b>Nothing is waiting for you.</b><br>All caught up.':q?'No chats match.':'No chats yet.')+'</div>';
  $('clist').innerHTML=h;
  $('clNote').innerHTML=remoteNote(d);
  $('clTitle').textContent=clFilter==='needs'?'Waiting for you':'Chats';
  document.querySelectorAll('.cl-chips [data-f]').forEach(b=>b.setAttribute('aria-selected',String(b.dataset.f===clFilter)));
  document.querySelectorAll('#clMenu [data-grp]').forEach(b=>b.setAttribute('aria-checked',String(b.dataset.grp===grpMode)));
}
function markSel(){if(lastAct&&$('clist'))renderList(lastAct);}
$('clist').addEventListener('click',e=>{
  const ua=e.target.closest('[data-unarc]');
  if(ua){e.stopPropagation();orderArchive(ua.dataset.unarc,ua.dataset.host||'',false,ua);return;}
  const rm=e.target.closest('[data-rmore]');
  if(rm){e.stopPropagation();const r=ROWS[rm.dataset.rmore];if(r)rowMenu(rm,r.name,r.host||'');return;}
  const nc=e.target.closest('[data-nclear]');
  if(nc){e.stopPropagation();const r=ROWS[nc.dataset.nclear];if(r){needsClearLocal(r.clr);toast('Removed from Waiting for you');}return;}
  const rb=e.target.closest('[data-resume]');
  if(rb){e.stopPropagation();resumeRow(rb.dataset.resume,rb.dataset.host,rb);return;}
  const el=e.target.closest('.rc'); if(!el)return; const r=ROWS[el.dataset.k]; if(!r)return;
  if(r.person)chatOpenPerson(r.person); else chatOpen(r.name,r.host||'');
});
$('clist').addEventListener('toggle',e=>{if(e.target.classList&&e.target.classList.contains('cl-arc'))ARC_OPEN=e.target.open;},true);
$('clist').addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ')&&e.target.classList.contains('rc')){e.preventDefault();e.target.click();}});
async function resumeRow(name,host,btn){
  btn.disabled=true; btn.textContent='Resuming...';
  try{const j=await actPost({action:'session_resume',name,host});toast(j.msg||(j.ok?'Resumed':'failed'));if(j.ok)chatOpen(name,host);}
  catch(e){toast(''+e);}
  setTimeout(loadActivity,3000);
}
$('clQ').addEventListener('input',()=>{clQuery=$('clQ').value.trim();renderList(lastAct);});
document.querySelectorAll('.cl-chips [data-f]').forEach(b=>b.onclick=()=>{clFilter=b.dataset.f;go(clFilter==='needs'?'needs':'chats');renderList(lastAct);});
$('clMenuBtn').onclick=e=>{e.stopPropagation();$('clMenu').hidden=!$('clMenu').hidden;};
document.querySelectorAll('#clMenu [data-grp]').forEach(b=>b.onclick=()=>{grpMode=b.dataset.grp;try{localStorage.setItem('grpMode2',grpMode);}catch(e){}$('clMenu').hidden=true;renderList(lastAct);});

/* ---------- person timeline: every thread/order of one person in one view ---------- */
/* 2026-12-07: Clear on Waiting-for-you rows + opening a waiting chat counts as seen. Optimistic: the row leaves the
   list and the badges at once, then needs_clear goes to the host that owns the session (it comes back only after new
   activity + a new ask, the server's dismissed-stamp logic). */
function needsOf(ws){return (ws||[]).filter(w=>w.status==='needs you').map(w=>({name:w.name,host:w.host||''}));}
function needsClearLocal(list){
  if(!list||!list.length||!lastAct)return;
  const K=x=>x.name+'@'+(x.host||''), keys=new Set(list.map(K));
  lastAct.workers=(lastAct.workers||[]).filter(w=>!(keys.has(K(w))&&w.status==='needs you'&&w.kind==='session'));
  lastAct.workers.forEach(w=>{if(keys.has(K(w))&&w.status==='needs you')w.status=w.live?'idle':'ended';});
  lastAct.needs=(lastAct.needs||[]).filter(n=>!list.some(x=>x.name===n));
  renderActivity(lastAct);
  list.forEach(x=>actPost({action:'needs_clear',name:x.name,host:x.host||''})
    .then(j=>{if(!j.ok)toast(x.name+': '+(j.msg||'clear failed'));}).catch(e=>toast(''+e)));
}
/* 2026-12-07: opening a chat no longer clears it; only the
   Clear button or an answer does. Unread badges still clear on open (markSeenWs). */
function seenOnOpen(name,host){}
function chatOpenPerson(p,o){
  try{markSeenWs(p.ws);}catch(e){}
  const d=!(o&&o.top)&&DRILL[p.name];
  if(d&&p.ws.some(w=>w.name===d.name&&(w.host||'')===d.host)){chatOpen(d.name,d.host,{back:{person:p}});return;}
  const rank=w=>w.status==='needs you'?0:w.live?1:2;
  // 2026-12-08: bot items (Teams login, alarms) are not a person with tasks: open the newest one directly
  if(p.ws.length&&p.ws.every(w=>w.kind==='alarm')){const w=p.ws.slice().sort((a,b)=>(rank(a)-rank(b))||((b.t||0)-(a.t||0)))[0];
    chatOpen(w.name,w.host||'');return;}
  // 2026-12-10: orders that are starting (or never got going: no transcript) are cards too, never "0 conversations"
  const all=p.ws.slice().sort((a,b)=>(rank(a)-rank(b))||(lastMsg(b).t-lastMsg(a).t));
  // 2026-12-07: a teammate always opens the person view (threads + Tasks), even with one order
  // 2026-12-04 speed: only live orders and those of the last 48 h load at first; the rest behind "Load older"
  const cut=Date.now()/1000-48*3600;
  let recent=all.filter(w=>w.live||w.status==='needs you'||lastMsg(w).t>cut).slice(0,6);
  if(recent.length<3)recent=recent.concat(all.filter(w=>!recent.includes(w)).slice(0,3-recent.length));  // at least 3 threads
  const mk=w=>({name:w.name,host:w.host||'',items:[],chat:[],live:w.live,status:w.status,ask:w.ask,title:shortTitle(w),loaded:false,t:lastMsg(w).t,t0:w.t||0,
    has_thread:!!w.has_thread,where:w.where||'',resumable:!!w.resumable,stop:w.stop||''});
  chatOpen('person:'+p.name,'',{person:p,srcs:recent.map(mk),ri:0,tasks:all,ptab:o&&o.ptab||'timeline'});
  CH.older=all.filter(w=>!recent.includes(w)).map(mk);
}
function chSkeleton(){
  $('chpBody').innerHTML=ldrHtml(CH.mode==='person'?'Loading conversations\u2026':'Loading the chat\u2026')+'<div class="skel">'+[62,40,75,52,30].map((w,i)=>'<div class="sk'+(i%2?' me':'')+'"><i style="width:'+w+'%"></i></div>').join('')+'</div>';
}
function pItems(list,withAfter){
  return list.map(s=>s.name+'@'+(s.host||'')+':'+(withAfter?afterId(s.items):'')).join(',');
}
async function personFetch(list,thread,withAfter){
  if(!list.length)return;
  const r=await fetch(api('/api/person?thread='+(thread?1:0)+'&items='+encodeURIComponent(pItems(list,withAfter))));
  const d=await r.json(); const it=d.items||{};
  list.forEach(s=>{
    const x=it[s.name]||it[s.name+'@'+s.host]; if(!x)return;
    const c=x.chat||{};
    if(!c.error){
      if(c.reset||!withAfter)s.items=(c.items||[]).concat(s.items.filter(y=>/^tmp/.test(y.id))); else{const ix={};s.items.forEach((y,i)=>ix[y.id]=i);(c.items||[]).forEach(y=>{if(y.id in ix)s.items[ix[y.id]]=y;else s.items.push(y);});}
      const real=s.items.filter(y=>y.party==='owner'&&!/^tmp/.test(y.id));  // optimistic bubbles go once the real one is in
      s.items=s.items.filter(y=>!(/^tmp/.test(y.id)&&real.some(r=>msgNorm(r.text)===msgNorm(y.text)&&Math.abs((r.t||0)-(y.t||0))<=120)));
      s.live=c.live; s.busy=c.busy; s.loaded=true; s.order=c.order; s.dialog=c.dialog; s.stuck=c.stuck||null; s.ask=c.ask; s.resumable=!!c.resumable; s.stop=c.stop||''; s.hint=c.hint||'';}
    if(x.thread&&!x.thread.error){const nw=(x.thread.items||[]).map(y=>Object.assign({},y,{ord:s.name,ordHost:s.host,id:s.name+':'+y.id}));
      const tmp=(s.chat||[]).filter(y=>/:tmp/.test(y.id)&&y.src!=='NOT SENT'&&!nw.some(r=>msgNorm(r.text)===msgNorm(y.text)&&Math.abs((r.t||0)-(y.t||0))<=300));
      s.chat=nw.concat(tmp);}
  });
}
function personMerge(){
  CH.items=[].concat(...CH.srcs.map(s=>s.items.map(x=>Object.assign({},x,{ord:s.name,ordHost:s.host,id:s.name+':'+x.id}))));
  const seen=new Set(); CH.chat=[];
  CH.srcs.forEach(s=>s.chat.forEach(x=>{const k=x.t+'|'+normT(x.text).slice(0,60);if(!seen.has(k)){seen.add(k);CH.chat.push(x);}}));
  CH.busy=CH.srcs.some(s=>s.busy); CH.live=false;
}
async function chPollPerson(full){
  if(CH.loading)return; CH.loading=true; const g=CH.gen;
  try{
    // first open: every loaded order + its Chat thread in ONE call; then only the live ones, deltas only
    const list=full?CH.srcs.filter(s=>!s.loaded):CH.srcs.filter(s=>s.live);
    if(full&&!CH.srcs.some(s=>s.loaded))chSkeleton();
    if(!full){await personFetch(list,false,true); if(g!==CH.gen)return; personMerge(); chHeader(); chRender(); return;}
    // 2026-12-07 ui2 progressive: this host's orders and the other host's arrive as two requests, each rendered as
    // soon as it lands; the Chat threads (one Google GET each) come last, merged without blocking the bubbles.
    const show=()=>{if(g===CH.gen){personMerge();chHeader();chRender();}};
    const loc=list.filter(s=>(s.host||HOST)===HOST), rem=list.filter(s=>(s.host||HOST)!==HOST);
    await Promise.all([loc,rem].filter(x=>x.length).map(x=>personFetch(x,false,false).then(show).catch(()=>{})));
    const thr=list.filter(s=>s.loaded&&s.has_thread);
    if(thr.length)personFetch(thr,true,true).then(()=>{CH.chatAt=Date.now();show();}).catch(()=>{});
  }catch(e){}finally{CH.loading=false;}
}
async function chThreadPerson(){
  if(!CH.srcs.some(s=>s.loaded))return;  // the first full load brings the threads already
  const g=CH.gen; const list=CH.srcs.filter(s=>s.live);
  try{await personFetch(list,true,true);}catch(e){}
  if(g!==CH.gen)return; personMerge(); CH.chatAt=Date.now(); chRender();
}
async function loadOlder(){
  const more=(CH.older||[]).splice(0,6); if(!more.length)return;
  CH.srcs=CH.srcs.concat(more); toast('Loading older...');
  CH.loading=false; await chPollPerson(true);
}

/* deep link / reload: #chats/chat/<name>[@host]; a person key opens the person view (2026-12-07: it opened as a session) */
(function(){const m=/#chats\/chat\/([^@]+)(?:@(\w+))?/.exec(location.hash);if(!m)return;
  const name=decodeURIComponent(m[1]), host=m[2]||''; let n=0;
  const run=()=>{
    if(!/^person:/.test(name))return chatOpen(name,host);
    if(!lastAct){if(n++<60)setTimeout(run,250);return;}
    const p=people(lastAct.workers||[]).find(x=>x.name===name.slice(7));
    if(p)chatOpenPerson(p); else{try{history.replaceState(null,'','#chats');}catch(e){}toast('That chat is no longer in the list');}
  };
  setTimeout(run,300);})();
/* 2026-12-07: "Show earlier messages" in a single chat: fetch again with a bigger window, keep the reading position */
document.addEventListener('click',async e=>{const b=e.target.closest&&e.target.closest('.chp-older');if(!b||!CH.name)return;
  b.disabled=true;b.setAttribute('aria-busy','true');const body=$('chpBody'),h0=body.scrollHeight,t0=body.scrollTop;
  CH.lim=(CH.lim||80)+400;await chPoll(true);requestAnimationFrame(()=>{body.scrollTop=body.scrollHeight-h0+t0;});});
"""

try:  # 2026-12-10: start-screen lines + tips (dashboard/tips.py, one editable list)
    import tips as _tips
    JS = JS.replace("/*@@TIPS@@*/", _tips.js())
except Exception:
    JS = JS.replace("/*@@TIPS@@*/", "const STP_LINES=['Getting things ready…'], STP_TIPS=[];")
