"""Home view (2026-12-07): "hacker command center" built only from data the page already has.

Sources: /api/status (30 s refresh), /api/activity (30 s refresh), /api/groups (cached 60 s; loaded once at page start).
No extra polling. Every number and name on Home is real; the code rain, scanlines, packets and radar sweep only decorate.
Animations run only while Home is visible and the tab is visible; prefers-reduced-motion turns them off.
Injected by ui.page(): HTML (a .pg section), CSS (scoped to .hx / body[data-sec=home]) and JS (homeVis/homeStatus/
homeActivity/homeGroups hooks called from ui.py).
"""

HTML = r"""
<section class="pg hx" data-pg="home" aria-label="Home">
  <canvas class="hx-rain" id="hxRain" aria-hidden="true"></canvas>
  <div class="hx-crt" aria-hidden="true"></div>
  <header class="hx-nav" aria-label="Command Center status">
    <div class="hx-nb" role="button" tabindex="0" data-go="chats" title="@@TITLE@@ (chats)">@@HXMARK@@<span class="hx-nw">@@BWORD@@</span></div>
    <span class="sp"></span>
    <button type="button" class="hx-hchip" id="hxTHost" data-go="lease" title="Which computer runs the bots (Settings &gt; Active computer)"><span class="hx-beatdot"></span><b id="hxHost">----</b><span class="bt" id="hxBeat">beat --</span></button>
    <button type="button" class="hx-verdict ok" id="hxVerdict" title="Attention">ALL CLEAR</button>
    <span class="hx-clock" title="Your time (config/owner.json timezone)"><b id="hxClock">--:--:--</b><small id="hxDate">&nbsp;</small></span>
  </header>
  <div class="hx-in">
    <div class="hx-grid">
      <div class="hx-alert" id="hxAlert" hidden>
        <span class="hx-al-b"><span class="hx-siren"></span>WAITING ON YOU <b id="hxAlN">0</b></span>
        <div class="hx-tick"><div class="hx-tick-in" id="hxTick"></div></div>
        <button type="button" class="btn sm danger hx-alopen" data-go="needs">Open &gt;</button>
      </div>
      <section class="hx-p hx-topo">
        <div class="hx-ph"><i></i><i></i><i></i><span>Network topology</span><span class="sp"></span><span class="hx-live" id="hxTopoS">live</span></div>
        <div class="hx-pb"><svg id="hxTopo" role="img" aria-label="Bot network topology"></svg>
          <div class="hx-legend"><span class="l run">running</span><span class="l remote">on the other host</span><span class="l wait">waiting</span><span class="l idle">idle</span><span class="l down">down</span></div></div>
      </section>
      <section class="hx-p hx-rad">
        <div class="hx-ph"><i></i><i></i><i></i><span>Attention</span><span class="sp"></span><span class="hx-dim" id="hxRadS"></span></div>
        <div class="hx-pb hx-radwrap">
          <div class="hx-radcol">
            <div class="hx-radar" id="hxRadar">
              <div class="rd-sweep" aria-hidden="true"></div>
              <svg id="hxRadSvg" viewBox="-40 -5 280 210" role="img" aria-label="Attention radar: centre = act now, edge = fine"></svg>
            </div>
            <div class="hx-radwait" id="hxRadWait">longest wait: --</div>
            <div class="hx-radlist" id="hxRadList"></div>
            <div class="hx-kv" id="hxKV" aria-label="Who is running what"></div>
          </div>
          <div class="hx-gauges" id="hxGauges"></div>
        </div>
      </section>
      <section class="hx-p hx-procs">
        <div class="hx-ph"><i></i><i></i><i></i><span>Workers</span><span class="sp"></span><span class="hx-dim" id="hxProcS"></span></div>
        <div class="hx-pb"><div class="hx-top" id="hxTop"></div><div class="hx-tbl" id="hxProcs"></div></div>
      </section>
      <section class="hx-p hx-log">
        <div class="hx-ph"><i></i><i></i><i></i><span>Activity log</span><span class="sp"></span><span class="hx-live">stream</span></div>
        <div class="hx-pb"><div class="hx-logb" id="hxLog" aria-live="off"></div>
          <div class="hx-logft"><button type="button" class="btn sm ghost" id="hxLogMore">show more</button><span class="hx-dim" id="hxLogN"></span><span class="sp"></span><button type="button" class="btn sm ghost" data-go="logs">logs view &gt;</button></div></div>
      </section>
      <section class="hx-p hx-acc">
        <div class="hx-ph"><i></i><i></i><i></i><span>Logins and connections</span><span class="sp"></span><span class="hx-dim" id="hxAccS"></span></div>
        <div class="hx-pb"><div class="hx-acclist" id="hxAcc"><div class="hx-dim">reading /api/groups...</div></div></div>
      </section>
      <section class="hx-p hx-term" id="hxTerm">
        <div class="hx-ph"><i></i><i></i><i></i><span>Shell <small class="hx-dim">navigation only</small></span><span class="sp"></span><span class="hx-dim hx-th">type help</span>
          <button type="button" class="btn sm ghost hx-tgl" id="hxTermT" aria-expanded="true" aria-controls="hxTermB">hide</button></div>
        <div class="hx-pb" id="hxTermB">
          <div class="hx-out" id="hxOut"></div>
          <form class="hx-cli" id="hxCli" autocomplete="off"><label for="hxCmd"><span class="hx-g">you@command-center</span>:<span class="hx-c">~</span>$</label>
            <input id="hxCmd" spellcheck="false" autocapitalize="off" aria-label="Command" placeholder="help"></form>
        </div>
      </section>
    </div>
    <div class="hx-foot" id="hxFoot"></div>
  </div>
</section>
"""

CSS = r"""
/* ===== Home: hacker command center (2026-12-07). Dark by default; light variant at the end. ===== */
body[data-sec=home] .ms{grid-template-columns:76px 1fr}
body[data-sec=home] .cl,body[data-sec=home] .cvp{display:none}
body[data-sec=home] .pg[data-pg=home]{display:block}
body[data-sec=home] .rail{background:#03060b;border-right-color:#0f2a2a}
body[data-sec=home] .rail .rb{color:#5f8a86}
body[data-sec=home] .rail .rb.on,body[data-sec=home] .rail .rb:hover{color:#3dffc0;background:rgba(61,255,192,.08)}
body[data-sec=home] .rail .rb .rl{color:inherit}
.rlogo{cursor:pointer;transition:transform .15s,box-shadow .2s}
.rlogo:hover{transform:scale(1.05);box-shadow:0 0 0 3px rgba(99,102,241,.25),0 0 18px rgba(99,102,241,.45)}
.rlogo:focus-visible,.brandbar[data-go]:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
body[data-sec=home] .rlogo{box-shadow:0 0 0 2px rgba(61,255,192,.35),0 0 20px rgba(61,255,192,.35)}
.brandbar[data-go]{cursor:pointer}

.hx{--hx-bg:#03060b;--hx-p:rgba(4,10,16,.88);--hx-b:rgba(61,255,192,.16);--hx-t:#c6f7e6;--hx-d:#5f8a86;--hx-g:#3dffc0;--hx-c:#38e1ff;
  --hx-i:#8b8cff;--hx-a:#ffbf3d;--hx-r:#ff4d6d;--hx-m:#ff5cf0;
  position:relative;background:radial-gradient(1200px 600px at 70% -10%,rgba(79,70,229,.18),transparent 60%),var(--hx-bg);color:var(--hx-t);
  font-family:ui-monospace,"JetBrains Mono","Cascadia Code","Fira Code",Menlo,Consolas,"DejaVu Sans Mono","Liberation Mono",monospace;
  padding:0!important;color-scheme:dark}
.hx *{box-sizing:border-box}
.hx-rain{position:fixed;top:0;left:76px;right:0;bottom:0;width:calc(100% - 76px);height:100%;z-index:0;opacity:.5;pointer-events:none}
.hx-crt{position:fixed;top:0;left:76px;right:0;bottom:0;z-index:3;pointer-events:none;
  background:radial-gradient(ellipse at center,transparent 55%,rgba(0,0,0,.55) 100%)}
.hx-in{position:relative;z-index:1;max-width:1560px;margin:0 auto;padding:22px 26px 40px}
.hx-g{color:var(--hx-g)}.hx-c{color:var(--hx-c)}.hx-dim{color:var(--hx-d);font-size:11.5px}
.hx-cur{display:inline-block;color:var(--hx-g);animation:hxblink 1s steps(1) infinite;margin-left:2px}
@keyframes hxblink{50%{opacity:0}}

/* hero */
.hx-hero{display:flex;align-items:stretch;gap:18px;flex-wrap:wrap;margin-bottom:14px}
.hx-brand{display:flex;gap:16px;align-items:center;flex:1 1 440px;min-width:0}
.hx-mk{width:62px;height:62px;flex:0 0 62px;border-radius:16px;display:grid;place-items:center;background:#070b14;
  box-shadow:0 0 0 1px rgba(139,140,255,.45),0 0 26px rgba(99,102,241,.55),inset 0 0 18px rgba(61,255,192,.15);animation:hxmk 4s ease-in-out infinite}
.hx-mk svg{width:44px;height:44px}
@keyframes hxmk{50%{box-shadow:0 0 0 1px rgba(61,255,192,.55),0 0 34px rgba(61,255,192,.35),inset 0 0 18px rgba(139,140,255,.2)}}
.hx-tt{min-width:0}
.hx-kick{font-size:12px;color:var(--hx-d);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.hx-glitch{position:relative;margin:4px 0 4px;font-size:clamp(22px,2.6vw,38px);font-weight:800;letter-spacing:.06em;line-height:1.1;color:#eafff6;
  text-shadow:0 0 6px rgba(61,255,192,.65),0 0 24px rgba(56,225,255,.35);white-space:nowrap}
.hx-glitch.on::before,.hx-glitch.on::after{content:attr(data-text);position:absolute;left:0;top:0;width:100%;height:100%;overflow:hidden;pointer-events:none}
.hx-glitch.on::before{color:var(--hx-m);text-shadow:none;animation:hxg1 6s infinite steps(1)}
.hx-glitch.on::after{color:var(--hx-c);text-shadow:none;animation:hxg2 6s infinite steps(1)}
@keyframes hxg1{0%,86%,100%{clip-path:inset(0 0 100% 0);transform:none}87%{clip-path:inset(12% 0 58% 0);transform:translate(-4px,1px)}
  89%{clip-path:inset(62% 0 8% 0);transform:translate(3px,-1px)}91%{clip-path:inset(35% 0 38% 0);transform:translate(-2px,0)}93%{clip-path:inset(0 0 100% 0)}}
@keyframes hxg2{0%,86%,100%{clip-path:inset(100% 0 0 0);transform:none}88%{clip-path:inset(55% 0 20% 0);transform:translate(4px,0)}
  90%{clip-path:inset(5% 0 70% 0);transform:translate(-3px,1px)}92%{clip-path:inset(40% 0 30% 0);transform:translate(2px,-1px)}94%{clip-path:inset(100% 0 0 0)}}
.hx-tag{font-size:12.5px;color:var(--hx-d);line-height:1.5}
.hx-tag b{color:var(--hx-t);font-weight:600}
.hx-kpis{display:flex;gap:12px;flex:1 1 560px;justify-content:flex-end;flex-wrap:wrap}
.hx-k{flex:1 1 170px;max-width:290px;border:1px solid var(--hx-b);background:var(--hx-p);border-radius:10px;padding:10px 14px;display:flex;flex-direction:column;gap:2px;
  position:relative;overflow:hidden}
.hx-k::after{content:"";position:absolute;left:0;top:0;width:3px;height:100%;background:linear-gradient(var(--hx-g),var(--hx-c))}
.hx-k .k{font-size:10.5px;letter-spacing:.14em;color:var(--hx-d)}
.hx-k b{font-size:26px;font-weight:700;color:#eafff6;letter-spacing:.04em;text-shadow:0 0 10px rgba(61,255,192,.35);font-variant-numeric:tabular-nums}
.hx-k small{font-size:11.5px;color:var(--hx-d);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.hx-hostk{cursor:pointer}
.hx-hrow{display:flex;align-items:center;gap:9px}
.hx-beatdot{width:11px;height:11px;border-radius:50%;background:var(--hx-d);flex:none}
.hx-ecg{width:80px;height:26px;flex:0 1 80px;min-width:30px;margin-left:auto}
.hx-ecg path{fill:none;stroke:var(--hx-d);stroke-width:2;stroke-linejoin:round;stroke-dasharray:60 200;stroke-dashoffset:260;filter:drop-shadow(0 0 3px currentColor)}
.hx-hostk.ok .hx-beatdot{background:var(--hx-g);box-shadow:0 0 0 0 rgba(61,255,192,.7);animation:hxbeat 1.4s ease-out infinite}
.hx-hostk.ok .hx-ecg path{stroke:var(--hx-g);color:var(--hx-g);animation:hxecg 1.4s linear infinite}
.hx-hostk.warn .hx-beatdot{background:var(--hx-a);animation:hxbeatA 2.2s ease-out infinite}
.hx-hostk.warn .hx-ecg path{stroke:var(--hx-a);color:var(--hx-a);animation:hxecg 2.2s linear infinite}
.hx-hostk.bad .hx-beatdot{background:var(--hx-r)}
.hx-hostk.bad .hx-ecg path{stroke:var(--hx-r);stroke-dasharray:none;stroke-dashoffset:0;opacity:.5}
.hx-hostk.bad b{color:var(--hx-r)}
@keyframes hxbeat{0%{box-shadow:0 0 0 0 rgba(61,255,192,.7)}70%{box-shadow:0 0 0 12px rgba(61,255,192,0)}100%{box-shadow:0 0 0 0 rgba(61,255,192,0)}}
@keyframes hxbeatA{0%{box-shadow:0 0 0 0 rgba(255,191,61,.7)}70%{box-shadow:0 0 0 12px rgba(255,191,61,0)}100%{box-shadow:none}}
@keyframes hxecg{from{stroke-dashoffset:260}to{stroke-dashoffset:0}}

/* needs-you alert */
.hx-alert{display:flex;align-items:center;gap:12px;margin:0 0 14px;padding:8px 10px 8px 14px;border-radius:10px;border:1px solid rgba(255,77,109,.6);
  background:linear-gradient(90deg,rgba(255,77,109,.22),rgba(255,77,109,.06));box-shadow:0 0 24px -6px rgba(255,77,109,.6);animation:hxal 1.6s ease-in-out infinite}
.hx-alert[hidden]{display:none}
@keyframes hxal{50%{border-color:rgba(255,77,109,.25);box-shadow:0 0 6px -2px rgba(255,77,109,.3)}}
.hx-al-b{display:flex;align-items:center;gap:8px;font-weight:800;color:#ffd3dc;letter-spacing:.1em;font-size:12px;white-space:nowrap}
.hx-al-b b{background:var(--hx-r);color:#fff;border-radius:99px;padding:0 8px;font-size:12px}
.hx-siren{width:10px;height:10px;border-radius:50%;background:var(--hx-r);box-shadow:0 0 10px var(--hx-r);animation:hxblink .8s steps(1) infinite}
.hx-tick{flex:1;min-width:0;overflow:hidden;mask-image:linear-gradient(90deg,transparent,#000 4%,#000 96%,transparent);-webkit-mask-image:linear-gradient(90deg,transparent,#000 4%,#000 96%,transparent)}
.hx-tick-in{display:inline-flex;gap:46px;white-space:nowrap;animation:hxmarq var(--d,30s) linear infinite;padding-left:4%}
.hx-tick-in a{color:#ffe3e9;cursor:pointer;text-decoration:none;font-size:13px}
.hx-tick-in a b{color:#fff}.hx-tick-in a:hover{text-decoration:underline}
@keyframes hxmarq{from{transform:translateX(0)}to{transform:translateX(-50%)}}
.hx-btn{font:inherit;font-size:12px;font-weight:700;letter-spacing:.08em;border-radius:7px;padding:7px 12px;cursor:pointer;border:1px solid var(--hx-b);
  background:rgba(61,255,192,.08);color:var(--hx-g);min-height:34px}
.hx-btn.red{border-color:rgba(255,77,109,.7);background:rgba(255,77,109,.2);color:#ffd3dc}
.hx-btn:hover{filter:brightness(1.3)}

/* panels */
.hx-grid{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:14px}
.hx-p{border:1px solid var(--hx-b);background:var(--hx-p);border-radius:12px;min-width:0;position:relative;display:flex;flex-direction:column;
  box-shadow:0 0 0 1px rgba(0,0,0,.35),0 10px 30px -18px rgba(61,255,192,.35)}
.hx-p::before{content:"";position:absolute;inset:-1px;border-radius:12px;pointer-events:none;
  background:linear-gradient(var(--hx-g),var(--hx-g)) top left/14px 2px no-repeat,linear-gradient(var(--hx-g),var(--hx-g)) top left/2px 14px no-repeat,
    linear-gradient(var(--hx-c),var(--hx-c)) bottom right/14px 2px no-repeat,linear-gradient(var(--hx-c),var(--hx-c)) bottom right/2px 14px no-repeat;opacity:.8}
.hx-ph{display:flex;align-items:center;gap:6px;padding:8px 12px;border-bottom:1px solid var(--hx-b);font-size:12px;color:var(--hx-c);letter-spacing:.04em}
.hx-ph i{width:8px;height:8px;border-radius:50%;background:#1c2b30}.hx-ph i:first-child{background:#ff5f57aa}.hx-ph i:nth-child(2){background:#febc2eaa}.hx-ph i:nth-child(3){background:#28c840aa;margin-right:6px}
.hx-ph .sp{flex:1}
.hx-ph>span:not(.sp){white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}
.hx-live{font-size:10.5px;color:var(--hx-g);letter-spacing:.12em;text-transform:uppercase}
.hx-live::before{content:"";display:inline-block;width:6px;height:6px;border-radius:50%;background:var(--hx-g);margin-right:6px;vertical-align:1px;animation:hxblink 1.2s steps(1) infinite}
.hx-pb{padding:10px 12px 12px;min-width:0;flex:1;display:flex;flex-direction:column}
.hx-topo .hx-pb{justify-content:center}
#hxTopo.tall .nd text{font-size:10.5px}#hxTopo.tall .nd text.s{font-size:9px}
#hxTopo.tall .nd.bt text{font-size:9.5px}#hxTopo.tall .nd.bt text.s{font-size:8.5px}
.hx-topo{grid-column:span 8}.hx-rad{grid-column:span 4}
.hx-procs{grid-column:span 7}.hx-log{grid-column:span 5}
.hx-acc{grid-column:span 5}.hx-term{grid-column:span 7}

/* topology */
#hxTopo{width:100%;height:auto;display:block;overflow:visible}
#hxTopo .eg{fill:none;stroke-width:1.6}
#hxTopo .eg.on{stroke:rgba(61,255,192,.42)}
#hxTopo .eg.busy{stroke:rgba(61,255,192,.85);stroke-width:2;filter:drop-shadow(0 0 3px rgba(61,255,192,.6))}
#hxTopo .eg.rm{stroke:rgba(56,225,255,.45);stroke-dasharray:6 5}
#hxTopo .eg.wt{stroke:rgba(255,191,61,.7);stroke-dasharray:4 5}
#hxTopo .eg.idle{stroke:rgba(95,138,134,.28)}
#hxTopo .eg.down{stroke:rgba(255,77,109,.55);stroke-dasharray:3 5}
#hxTopo .eg.off{stroke:rgba(95,138,134,.2);stroke-dasharray:2 6}
@keyframes hxdash{to{stroke-dashoffset:-24}}
#hxTopo .pk{fill:#eafff6;filter:drop-shadow(0 0 3px #3dffc0)}
#hxTopo .pk.c{filter:drop-shadow(0 0 3px #38e1ff)}
#hxTopo .pk.a{fill:#ffe2a8;filter:drop-shadow(0 0 3px #ffbf3d)}
#hxTopo .nd rect{fill:#060d15;stroke:rgba(95,138,134,.45);stroke-width:1.2}
#hxTopo .nd text{font-family:inherit;fill:#c6f7e6;font-size:11.5px;font-weight:600}
#hxTopo .nd text.s{fill:#5f8a86;font-size:9.5px;font-weight:500}
#hxTopo .nd .led{fill:#5f8a86}
#hxTopo .nd.run rect{stroke:rgba(61,255,192,.75)}#hxTopo .nd.run .led{fill:#3dffc0}
#hxTopo .nd.remote rect{stroke:rgba(56,225,255,.6)}#hxTopo .nd.remote .led{fill:#38e1ff}
#hxTopo .nd.wait rect{stroke:rgba(255,191,61,.85)}#hxTopo .nd.wait .led{fill:#ffbf3d}
#hxTopo .nd.down rect{stroke:rgba(255,77,109,.8)}#hxTopo .nd.down .led{fill:#ff4d6d}#hxTopo .nd.down text{fill:#ffb3c1}
#hxTopo .nd.off rect{stroke-dasharray:3 4}#hxTopo .nd.off text{fill:#5f8a86}
#hxTopo .eg.rt{stroke:rgba(255,181,71,.55);stroke-dasharray:4 4}
#hxTopo .elb{font-size:9.5px;fill:#ffd88a;paint-order:stroke;stroke:#04080d;stroke-width:4px;letter-spacing:.02em;pointer-events:none}
#hxTopo .nd.shared rect{stroke:#ffb547;stroke-width:1.4;fill:rgba(8,22,20,.96);filter:drop-shadow(0 0 4px rgba(61,255,192,.35))}#hxTopo .nd.shared text.s{fill:#ffd88a}
#hxTopo .nd.hub rect{fill:#0a0f22;stroke:rgba(139,140,255,.85);stroke-width:1.6}
#hxTopo .nd.hub text{fill:#d9daff}
#hxTopo .nd.big rect{stroke-width:1.8}
#hxTopo .nd.act rect{filter:drop-shadow(0 0 6px rgba(61,255,192,.55))}

@keyframes hxled{50%{opacity:.25}}
#hxTopo .nd[data-k]{cursor:pointer}
#hxTopo .nd[data-k]:hover rect{fill:#0b1a24}
#hxTopo .ln rect{stroke-width:1.2;stroke-dasharray:none}
#hxTopo .ln.work rect{fill:rgba(0,172,71,.06);stroke:rgba(109,255,168,.30)}
#hxTopo .ln.client rect{fill:rgba(255,166,0,.06);stroke:rgba(255,181,71,.34)}
#hxTopo .ln.core rect{fill:rgba(143,179,173,.04);stroke:rgba(143,179,173,.22);stroke-dasharray:4 4}
#hxTopo .ln.ctl rect{fill:rgba(124,108,255,.08);stroke:rgba(124,108,255,.45)}
#hxTopo .lnl{font-family:inherit;font-size:10px;font-weight:800;letter-spacing:.16em}
#hxTopo .ln.work .lnl{fill:#6dffa8}#hxTopo .ln.client .lnl{fill:#ffb547}#hxTopo .ln.core .lnl{fill:#8fb3ad}#hxTopo .ln.ctl .lnl{fill:#a99dff}
#hxTopo .col{fill:#5f8a86;font-size:9.5px;letter-spacing:.18em;font-family:inherit}
body.single .hx-legend .remote{display:none}
.hx-legend{display:flex;gap:14px;flex-wrap:wrap;font-size:10.5px;color:var(--hx-d);margin-top:6px}
.hx-legend .l::before{content:"";display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:5px;vertical-align:0}
.hx-legend .run::before{background:var(--hx-g)}.hx-legend .remote::before{background:var(--hx-c)}.hx-legend .wait::before{background:var(--hx-a)}
.hx-legend .idle::before{background:var(--hx-d)}.hx-legend .down::before{background:var(--hx-r)}

/* radar + gauges */
.hx-radwrap{align-items:center;gap:10px}
.hx-radcol{display:flex;flex-direction:column;align-items:center;gap:6px;width:100%}
.hx-radar{position:relative;width:min(100%,380px);aspect-ratio:280/210}
.hx-radar svg{position:absolute;inset:0;width:100%;height:100%;overflow:visible}
.rd-sweep{position:absolute;left:21.43%;top:11.9%;width:57.14%;height:76.19%;border-radius:50%;pointer-events:none;z-index:2;
  --sw:61,255,192;mix-blend-mode:screen;will-change:transform;
  background:conic-gradient(from 0deg,transparent 0deg 300deg,rgba(var(--sw),.02) 305deg,rgba(var(--sw),.14) 335deg,rgba(var(--sw),.35) 360deg);
  filter:drop-shadow(0 0 6px rgba(var(--sw),.35));animation:hxsweep 7s linear infinite}
/* 2026-12-07 ui2: bright leading edge (centre -> rim at the 0 deg side, rotates with the trail) */
.rd-sweep::after{content:"";position:absolute;left:calc(50% - 1px);top:0;width:2px;height:50%;border-radius:2px;
  background:linear-gradient(to top,rgba(var(--sw),.15),rgba(var(--sw),.95));box-shadow:0 0 8px rgba(var(--sw),.8),0 0 2px rgba(255,255,255,.6)}
.hx-radar.hot .rd-sweep{--sw:255,77,109}
#hxRadSvg .bp circle.d{transform-box:fill-box;transform-origin:center;animation:hxblip 7s linear infinite;animation-delay:var(--d,0s)}
@keyframes hxblip{0%{transform:scale(1.9);filter:brightness(2.2) drop-shadow(0 0 3px #fff)}10%{transform:scale(1.15);filter:brightness(1.3)}22%,100%{transform:none;filter:none}}
@keyframes hxsweep{to{transform:rotate(360deg)}}
#hxRadSvg .rg{fill:none;stroke:rgba(61,255,192,.16);stroke-width:.6}
#hxRadSvg .rg.o{stroke:rgba(61,255,192,.4);stroke-width:.9}
#hxRadSvg .rx{stroke:rgba(61,255,192,.22);stroke-width:.6}
#hxRadSvg .bg{fill:rgba(3,6,11,.85)}
#hxRadSvg .core{fill:rgba(61,255,192,.12);stroke:rgba(61,255,192,.4);stroke-width:.6}
#hxRadSvg .core.a{fill:rgba(255,191,61,.15);stroke:rgba(255,191,61,.6)}
#hxRadSvg .core.r{fill:rgba(255,77,109,.18);stroke:rgba(255,77,109,.7)}
#hxRadSvg .sl{font-family:inherit;font-size:7.2px;font-weight:800;letter-spacing:.14em;fill:#5f8a86}
#hxRadSvg .sl.a{fill:#ffbf3d}#hxRadSvg .sl.r{fill:#ff6d86}
#hxRadSvg .clr{font-family:inherit;font-size:9px;font-weight:800;letter-spacing:.2em;fill:#3dffc0;text-anchor:middle;
  filter:drop-shadow(0 0 4px rgba(61,255,192,.6))}
#hxRadSvg .clr2{font-family:inherit;font-size:5.6px;fill:#5f8a86;text-anchor:middle;letter-spacing:.08em}
#hxRadSvg .bp{cursor:pointer}
#hxRadSvg .bp circle.d{stroke:#03060b;stroke-width:.8}
#hxRadSvg .bp.g circle.d{fill:#3dffc0}#hxRadSvg .bp.a circle.d{fill:#ffbf3d}#hxRadSvg .bp.r circle.d{fill:#ff4d6d}
#hxRadSvg .bp circle.h{fill:transparent}
#hxRadSvg .bp text{font-family:inherit;font-size:6.4px;fill:#c6f7e6;paint-order:stroke;stroke:#03060b;stroke-width:2px}
#hxRadSvg .bp.g text{fill:#6f9e98}
#hxRadSvg .bp.r text{fill:#ffd3dc}
#hxRadSvg .bp.r circle.p{fill:none;stroke:#ff4d6d;stroke-width:.8;transform-box:fill-box;transform-origin:center;animation:hxrp 2.4s ease-out infinite}
@keyframes hxrp{0%{transform:scale(1);opacity:.9}80%,100%{transform:scale(3.2);opacity:0}}
#hxRadSvg .bp:hover circle.d,#hxRadSvg .bp:focus circle.d{stroke:#eafff6;stroke-width:1.2}
.hx-kv{display:grid;grid-template-columns:auto 1fr;gap:3px 10px;margin:8px 2px 0;padding:8px 10px;border:1px solid var(--hx-line,rgba(0,255,170,.18));
  border-radius:8px;font:11.5px/1.4 ui-monospace,monospace;width:100%;box-sizing:border-box}
.hx-kv dt{color:var(--hx-d);text-transform:uppercase;letter-spacing:.05em;font-size:10.5px;white-space:nowrap;padding-top:1px}
.hx-kv dd{margin:0;overflow-wrap:anywhere}.hx-kv dd b{color:var(--hx-a,#3df5a6)}
.hx-kv{display:block}
.hx-kts{display:grid;grid-template-columns:repeat(4,1fr);gap:6px}
.hx-kt{display:flex;flex-direction:column;align-items:flex-start;gap:2px;padding:6px 8px;border:1px solid var(--hx-line,rgba(0,255,170,.18));border-radius:6px;background:none;color:inherit;cursor:pointer;text-align:left;font:inherit}
.hx-kt:hover{border-color:var(--hx-a,#3df5a6)}
.hx-kt b{font-size:18px;line-height:1;color:var(--hx-d)}.hx-kt span{font-size:10px;white-space:nowrap;color:var(--hx-d);text-transform:uppercase;letter-spacing:.04em}
.hx-kt.on b{color:var(--hx-a,#3df5a6)}.hx-kt.warn{border-color:#f5b83d}.hx-kt.warn b{color:#f5b83d}
.hx-kl{margin-top:6px;font-size:11px;color:var(--hx-d);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
@media (max-width:759px){.hx-kts{grid-template-columns:repeat(2,1fr)}}
.hx-radwait{font-size:12px;color:var(--hx-d);text-align:center;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:100%}
.hx-radwait b{color:var(--hx-t)}.hx-radwait b.a{color:var(--hx-a)}.hx-radwait b.r{color:var(--hx-r)}
.hx-gauges{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;width:100%}
.gg{display:flex;flex-direction:column;align-items:center;gap:2px;padding:6px 2px;border-radius:8px;background:rgba(61,255,192,.035);border:1px solid rgba(61,255,192,.08);cursor:default}
.gg[data-go]{cursor:pointer}.gg[data-go]:hover{border-color:var(--hx-b)}
.gg svg{width:54px;height:54px}
.gg circle{fill:none;stroke-width:5}
.gg .tr{stroke:rgba(95,138,134,.18)}
.gg .vl{stroke:var(--hx-g);stroke-linecap:round;transform:rotate(-90deg);transform-origin:50% 50%;transition:stroke-dashoffset .9s ease-out;filter:drop-shadow(0 0 3px currentColor)}
.gg.a .vl{stroke:var(--hx-a)}.gg.r .vl{stroke:var(--hx-r)}.gg.c .vl{stroke:var(--hx-c)}.gg.i .vl{stroke:var(--hx-i)}
.gg text{fill:#eafff6;font-size:15px;font-weight:700;font-family:inherit;text-anchor:middle;dominant-baseline:central}
.gg small{font-size:9.5px;letter-spacing:.1em;color:var(--hx-d);text-align:center;line-height:1.2}

/* process table */
.hx-top{font-size:12px;color:var(--hx-d);margin-bottom:8px;line-height:1.6}
.hx-top b{color:var(--hx-t);font-weight:600}.hx-top .g{color:var(--hx-g)}.hx-top .a{color:var(--hx-a)}
.hx-tbl{overflow-x:auto}
.hx-tr{display:grid;grid-template-columns:16px 92px 112px 48px 52px 62px minmax(0,1fr) 62px 44px;gap:8px;align-items:center;padding:6px 6px;border-radius:6px;font-size:12.5px;
  border-bottom:1px solid rgba(61,255,192,.06);cursor:pointer;min-width:688px}
.hx-tr.hd{cursor:default;background:#0c3b33;color:#eafff6;font-weight:700;font-size:11px;letter-spacing:.08em;border:0}
.hx-tr:not(.hd):hover{background:rgba(61,255,192,.07)}
.hx-tr>span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hx-tr .id{color:#eafff6;font-weight:600}
.hx-tr .u{color:var(--hx-c)}
.hx-tr .h{color:var(--hx-i);font-size:11px}
.hx-tr .hint{color:var(--hx-d)}
.hx-tr .ago{color:var(--hx-d);text-align:right;font-variant-numeric:tabular-nums}
.hx-tr .grp{font-size:10.5px;color:#7dffb0;border:1px solid rgba(0,172,71,.55);border-radius:4px;padding:0 4px;justify-self:start}
.hx-tr .stt{font-weight:700;font-size:11px;letter-spacing:.06em}
.hx-tr .led{width:9px;height:9px;border-radius:50%;background:var(--hx-d);display:block}
.hx-tr.work .led{background:var(--hx-g);box-shadow:0 0 8px var(--hx-g);animation:hxled 1s ease-in-out infinite}.hx-tr.work .stt{color:var(--hx-g)}
.hx-tr.work{background:linear-gradient(90deg,rgba(61,255,192,.09),transparent 60%)}
@keyframes hxrow{50%{background-color:rgba(61,255,192,.06)}}
.hx-tr.wait .led{background:var(--hx-a);box-shadow:0 0 8px var(--hx-a);animation:hxled .9s ease-in-out infinite}.hx-tr.wait .stt{color:var(--hx-a)}
.hx-tr.wait{background:linear-gradient(90deg,rgba(255,191,61,.12),transparent 60%)}
.hx-tr.ready .led{background:var(--hx-c)}.hx-tr.ready .stt{color:var(--hx-c)}
.hx-tr.done .stt{color:#2f9e7a}.hx-tr.exit .stt{color:#6c7f85}
.hx-tr.done,.hx-tr.exit{opacity:.62}
.hx-tr.ended{opacity:.45}.hx-tr.ended:hover{opacity:.8}
#hxTopo .nd.ended{opacity:.5}
.hx-bar{display:flex;gap:1px;height:10px}
.hx-bar i{flex:1;background:rgba(95,138,134,.18);border-radius:1px}
.hx-bar i.on{background:var(--hx-g)}.hx-bar i.on.y{background:var(--hx-a)}.hx-bar i.on.r{background:var(--hx-r)}
.hx-empty{color:var(--hx-d);font-size:12.5px;padding:14px 6px}

/* event log */
.hx-logb{max-height:330px;overflow-y:auto;font-size:12px;line-height:1.55;scrollbar-width:thin;scrollbar-color:#0f3b33 transparent;overscroll-behavior:contain}
.hx-ln{white-space:pre-wrap;word-break:break-word}
.hx-ln .t{color:#3b5b58}.hx-ln .tg{font-weight:700}
.hx-ln.order .tg{color:var(--hx-c)}.hx-ln.done .tg{color:var(--hx-g)}.hx-ln.wait .tg{color:var(--hx-a)}.hx-ln.alert .tg,.hx-ln.err .tg{color:var(--hx-r)}
.hx-ln.instr .tg{color:#6dffa8}.hx-ln.dtf .tg{color:#ffb547}.hx-ln.sys .tg{color:var(--hx-i)}.hx-ln.cc .tg{color:var(--hx-m)}.hx-ln.sess .tg{color:#9fd8ff}
.hx-ln.err .m{color:#ffb3c1}
.hx-logb.cmp .hx-ln{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.hx-ln.nw{animation:hxnew 1.4s ease-out 1}
@keyframes hxnew{0%{opacity:0;transform:translateY(5px);background:rgba(61,255,192,.18)}25%{opacity:1;transform:none}100%{background:transparent}}
.hx-logft{display:flex;align-items:center;gap:10px;margin-top:8px;padding-top:6px;border-top:1px solid rgba(61,255,192,.08);font-size:11.5px}
.hx-logft .sp{flex:1}
.hx-logft a{color:var(--hx-c);cursor:pointer;text-decoration:underline dotted;text-underline-offset:3px}
.hx-logft a:hover{color:#eafff6}

/* access */
.hx-acclist{font-size:12.5px;line-height:1.5;display:flex;flex-direction:column;gap:3px}
.hx-ac{display:grid;grid-template-columns:58px 124px minmax(0,1fr);gap:8px;align-items:baseline}
.hx-ac .s{font-weight:700;font-size:11.5px}
.hx-ac .s.ok{color:var(--hx-g)}.hx-ac .s.bad{color:var(--hx-r)}.hx-ac .s.na{color:var(--hx-d)}.hx-ac .s.warn{color:var(--hx-a)}
.hx-ac .n{color:var(--hx-c)}
.hx-ac .v{color:var(--hx-t);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hx-ac .v small{color:var(--hx-d)}
.hx-acsep{height:1px;background:rgba(61,255,192,.08);margin:5px 0}

/* terminal */
.hx-out{height:240px;overflow-y:auto;font-size:12.5px;line-height:1.55;white-space:pre-wrap;word-break:break-word;scrollbar-width:thin;scrollbar-color:#0f3b33 transparent}
.hx-out .p{color:var(--hx-d)}.hx-out .e{color:var(--hx-r)}.hx-out .ok{color:var(--hx-g)}.hx-out .c{color:var(--hx-c)}.hx-out .a{color:var(--hx-a)}
.hx-out a{color:var(--hx-c);cursor:pointer;text-decoration:underline dotted}
.hx-cli{display:flex;align-items:center;gap:8px;border-top:1px solid var(--hx-b);padding-top:8px;margin-top:6px;font-size:13px}
.hx-cli label{white-space:nowrap;color:var(--hx-t)}
.hx-cli input{flex:1;min-width:0;background:transparent;border:0;outline:0;color:#eafff6;font:inherit;font-size:14px;caret-color:var(--hx-g);padding:6px 0;min-height:36px}
.hx-cli input::placeholder{color:#2b4542}
.hx-foot{margin-top:14px;font-size:11px;color:#3b5b58;text-align:center;letter-spacing:.06em}

@media (max-width:1180px){
  .hx-topo,.hx-procs,.hx-term{grid-column:span 12}
  .hx-rad,.hx-log,.hx-acc{grid-column:span 6}
}
@media (max-width:759px){
  body[data-sec=home] .ms{grid-template-columns:minmax(0,1fr)!important}
  body[data-sec=home] .tabs{background:rgba(3,6,11,.94);border-top-color:#0f2a2a}
  body[data-sec=home] .tabs button{color:#5f8a86}body[data-sec=home] .tabs button.on{color:#3dffc0}
  body[data-sec=home] .tabs button.on svg{background:rgba(61,255,192,.12)}
  .hx-rain,.hx-crt{left:0;width:100%}
  .hx-in{padding:14px 12px 28px;padding-top:max(14px,env(safe-area-inset-top))}
  .hx-brand{gap:12px;flex-basis:100%}
  .hx-mk{width:48px;height:48px;flex-basis:48px;border-radius:13px}.hx-mk svg{width:34px;height:34px}
  .hx-glitch{font-size:clamp(17px,5.4vw,24px);letter-spacing:.03em;white-space:normal}
  .hx-kpis{gap:8px;flex-basis:100%}
  .hx-k{padding:8px 10px;max-width:none;flex:1 1 30%}
  .hx-k b{font-size:17px}.hx-ecg{width:44px}.hx-k .k{font-size:9px;letter-spacing:.1em}
  .hx-grid{gap:12px}
  .hx-grid>.hx-p{grid-column:span 12}
  .hx-alert{flex-wrap:wrap;gap:8px}.hx-tick{flex-basis:100%;order:3}
  .hx-tr{grid-template-columns:14px 96px minmax(0,1fr) 74px 44px;min-width:0;font-size:12px}
  .hx-tr .grp-c,.hx-tr .h,.hx-tr .hint,.hx-tr .bar{display:none}
  .hx-tr .hint.m{display:block}
  .hx-logb{max-height:260px}.hx-out{height:180px}
  .hx-ac{grid-template-columns:50px 104px minmax(0,1fr);font-size:12px}
  .hx-radwrap{flex-direction:column;align-items:center}
  .hx-radar{width:100%}.hx-gauges{grid-template-columns:repeat(3,minmax(0,1fr))}
  .gg svg{width:44px;height:44px}
}
/* ===== ui2: Home navbar (slim, sticky): logo + title | Active host pill, verdict pill, local clock ===== */
.hx-crt{display:none}
.hx-nav{position:sticky;top:0;z-index:8;display:flex;align-items:center;gap:12px;height:56px;padding:0 22px;
  background:rgba(4,9,14,.97);border-bottom:1px solid rgba(61,255,192,.28);box-shadow:0 1px 0 rgba(61,255,192,.08),0 8px 24px -14px rgba(61,255,192,.45)}
.hx-nav .sp{flex:1;min-width:0}
.hx-nb{display:flex;align-items:center;gap:10px;cursor:pointer;min-width:0;border-radius:8px}
.hx-nb svg.mk{width:34px;height:34px;flex:none;filter:drop-shadow(0 0 6px rgba(61,255,192,.45))}
.hx-nw{display:flex;flex-direction:row;align-items:baseline;gap:9px;line-height:1.1;min-width:0}
.hx-nw b{font-size:19px;font-weight:800;letter-spacing:.03em;color:#f2fffa;text-shadow:0 0 10px rgba(61,255,192,.45)}
.hx-nw small{font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:#93c9bd;white-space:nowrap}
.hx-nb:focus-visible{outline:2px solid var(--hx-g);outline-offset:3px}
.hx-nw .nw-s{display:none}
.hx-nb svg.mk{display:none}  /* 2026-12-07: logo only on phones (the rail shows it on desktop) */
.hx-hchip,.hx-verdict{font-family:inherit;cursor:pointer;display:inline-flex;align-items:center;gap:8px;height:36px;padding:0 13px;border-radius:99px;
  white-space:nowrap;min-width:0;transition:border-color .12s,box-shadow .12s}
.hx-hchip{border:1px solid rgba(61,255,192,.6);background:rgba(61,255,192,.10);color:#d8fff1;font-size:12.5px}
.hx-hchip b{font-size:13.5px;font-weight:800;letter-spacing:.08em;color:#f2fffa}
.hx-hchip .bt{color:#9fdccc;font-size:12px}
.hx-hchip .hx-beatdot{width:9px;height:9px;flex:none}
.hx-hchip.ok .hx-beatdot{background:var(--hx-g);animation:hxbeat 2.4s ease-out infinite}
.hx-hchip.warn{border-color:rgba(255,191,61,.85);background:rgba(255,191,61,.16)}.hx-hchip.warn .hx-beatdot{background:var(--hx-a)}
.hx-hchip.warn b,.hx-hchip.warn .bt{color:#ffd88a}
.hx-hchip.bad{border-color:rgba(255,77,109,.95);background:rgba(255,77,109,.22);box-shadow:0 0 16px -6px var(--hx-r)}.hx-hchip.bad .hx-beatdot{background:var(--hx-r)}
.hx-hchip.bad b,.hx-hchip.bad .bt{color:#ffd0da}
.hx-verdict{font-size:12px;font-weight:700;letter-spacing:.08em;max-width:380px;overflow:hidden;text-overflow:ellipsis;
  border:1px solid rgba(61,255,192,.4);background:rgba(61,255,192,.07);color:#8dffdb}
.hx-verdict.warn{border-color:rgba(255,191,61,.9);background:rgba(255,191,61,.18);color:#ffd88a;box-shadow:0 0 14px -6px var(--hx-a)}
.hx-verdict.bad{border-color:rgba(255,77,109,.95);background:rgba(255,77,109,.24);color:#ffd8e0;box-shadow:0 0 16px -5px var(--hx-r)}
.hx-hchip:hover,.hx-verdict:hover{box-shadow:0 0 16px -5px var(--hx-g)}
.hx-hchip:focus-visible,.hx-verdict:focus-visible{outline:2px solid var(--hx-g);outline-offset:2px}
.hx-clock{display:flex;flex-direction:column;align-items:flex-end;line-height:1.1;margin-left:4px}
.hx-clock b{font-size:17px;font-weight:700;color:#f2fffa;letter-spacing:.05em;font-variant-numeric:tabular-nums}
.hx-clock small{font-size:10.5px;color:#93c9bd;letter-spacing:.04em;white-space:nowrap}
.hx-ph{color:#cfeee6!important;font-size:12.5px!important;font-weight:700;letter-spacing:.04em!important}
.hx-ph small{font-weight:500}
.hx-ph>span:not(.sp):not([id]){flex:none}
.hx-today{margin-top:2px}
#hxRadSvg text.lb{font-family:inherit;font-size:6.4px;fill:#c6f7e6;paint-order:stroke;stroke:#03060b;stroke-width:2px;pointer-events:none}
#hxRadSvg text.lb.g{fill:#6f9e98}#hxRadSvg text.lb.a{fill:#ffd88a}#hxRadSvg text.lb.r{fill:#ffd3dc}
#hxRadSvg>.ldr{stroke-width:.9}
#hxRadSvg text.lbp{font-size:10.5px;stroke-width:3.2px;stroke:#02050a;stroke-linejoin:round}
#hxRadSvg text.lbp.g{fill:#9fd4c8}#hxRadSvg text.lbp.m{fill:#86bdb0}
#hxRadSvg text.slp{font-size:10px;letter-spacing:.1em}#hxRadSvg text.clrp{font-size:12px}
#hxRadSvg .ldr.g,#hxRadSvg .ldr.m{stroke:rgba(159,212,200,.28)}
#hxRadSvg text.lb.m{fill:#6fa59a}#hxRadSvg .bp.soft circle.d{fill:#5fae9f}#hxRadSvg .bp.y circle.d{fill:#e9df8c}#hxRadSvg text.lb.y{fill:#efe7a6}#hxRadSvg .ldr.y{stroke:rgba(233,223,140,.45)}
.hx-ri.y{border-color:rgba(233,223,140,.45)}.hx-ri.y i{background:#e9df8c}
.hx-verdict.soft{border-color:rgba(233,223,140,.6);background:rgba(233,223,140,.10);color:#f1e9a8}
#hxRadSvg .ldr{stroke:rgba(198,247,230,.35);stroke-width:.5;fill:none}#hxRadSvg .ldr.r{stroke:rgba(255,77,109,.55)}#hxRadSvg .ldr.a{stroke:rgba(255,191,61,.5)}
.hx-radlist{display:flex;flex-direction:column;gap:6px;width:100%}.hx-radlist:empty{display:none}
.hx-ri{font:inherit;display:flex;align-items:center;gap:8px;width:100%;min-height:42px;padding:6px 12px;border-radius:8px;cursor:pointer;text-align:left;
  border:1px solid var(--hx-b);background:rgba(61,255,192,.03);color:var(--hx-t);font-size:13px}
.hx-ri i{width:9px;height:9px;border-radius:50%;flex:none;background:var(--hx-a)}.hx-ri.r i{background:var(--hx-r);box-shadow:0 0 8px var(--hx-r)}
.hx-ri.a{border-color:rgba(255,191,61,.55)}.hx-ri.r{border-color:rgba(255,77,109,.65);background:rgba(255,77,109,.08)}
.hx-ri .s{flex:none;font-size:10.5px;letter-spacing:.1em;text-transform:uppercase;color:var(--hx-d);min-width:58px}
.hx-ri .t{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.hx-ri .go{color:var(--hx-d);font-size:18px}
.hx-ri:focus-visible{outline:2px solid var(--hx-g);outline-offset:2px}
.hx-sbn{flex-basis:100%;text-align:center;font-size:11.5px;color:#8aa9a3;margin-top:6px}
.hx-gauges{flex-wrap:wrap}.hx-today b{color:var(--hx-t);margin:0 2px}
.hx-gauges{display:flex!important;justify-content:center}
.hx-grid>.hx-alert{grid-column:1/-1;margin:0}
.hx-alopen{flex:none}
.hx-logft .btn{min-height:30px}
.hx-term.closed .hx-pb,.hx-term.closed .hx-th{display:none}
.hx-term .hx-ph{cursor:default}.hx-term.closed .hx-ph{cursor:pointer;border-bottom:0}
.hx-tgl{min-height:28px!important;padding:2px 10px!important}
/* phone worker cards */
.hx-wcs{display:flex;flex-direction:column;gap:8px}
.hx-wc{font:inherit;color:var(--hx-t);text-align:left;width:100%;display:flex;flex-direction:column;gap:5px;padding:10px 12px;border-radius:8px;cursor:pointer;
  min-height:58px;border:1px solid var(--hx-b);border-left:3px solid var(--hx-d);background:rgba(61,255,192,.03)}
.hx-wc .t{font-family:var(--font);font-size:14px;font-weight:600;color:#eafff6;line-height:1.3;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow-wrap:anywhere}
.hx-wc .m{display:flex;gap:8px;align-items:center;font-size:12px;color:var(--hx-d);min-width:0}
.hx-wc .u{color:var(--hx-c);flex:none;max-width:30%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hx-wc .stt{flex:none;font-weight:700;font-size:11px;padding:0 6px;border-radius:4px;border:1px solid currentColor;line-height:18px}
.hx-wc .id{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hx-wc .ago{flex:none;font-variant-numeric:tabular-nums}
.hx-wc.work{border-left-color:var(--hx-g)}.hx-wc.work .stt{color:var(--hx-g)}
.hx-wc.wait{border-left-color:var(--hx-a);background:rgba(255,191,61,.07)}.hx-wc.wait .stt{color:var(--hx-a)}
.hx-wc.ready{border-left-color:var(--hx-c)}.hx-wc.ready .stt{color:var(--hx-c)}
.hx-wc.done .stt{color:#2f9e7a}.hx-wc.exit .stt{color:#6c7f85}
.hx-wc.ended{opacity:.62}
.hx-wc:hover{border-color:rgba(61,255,192,.45)}.hx-wc:focus-visible{outline:2px solid var(--hx-g);outline-offset:2px}
@media (max-width:759px){
  .hx-rain{display:none!important}
  .hx-in{padding:10px 10px 24px}
  .hx-hrow1{gap:8px;margin-bottom:0}
  .hx-hrow1 .sp{display:none}
  .hx-nav{height:52px;padding:0 10px;gap:6px;padding-top:env(safe-area-inset-top);height:calc(52px + env(safe-area-inset-top))}
  .hx-nb{gap:8px;flex:none}.hx-nb svg.mk{display:block!important;width:30px;height:30px}
  /* phones show the title over the subtitle (two short lines fit next to the chips) */
  .hx-nw{flex-direction:column;align-items:flex-start;gap:1px}
  .hx-nw b{font-size:16px}.hx-nw small{display:block;font-size:9.5px;letter-spacing:.12em}
  .hx-nw .nw-l{display:none}.hx-nw .nw-s{display:inline}
  .hx-clock{display:none}
  .hx-nav{flex-wrap:nowrap;overflow:hidden}
  .hx-nb{flex:0 1 auto;min-width:0}.hx-nw{min-width:0}.hx-nw b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .hx-nav .sp{flex:1 1 0;min-width:0}
  .hx-hchip,.hx-verdict{height:34px;padding:0 9px;gap:5px;min-height:34px;white-space:nowrap}
  .hx-hchip{flex:0 0 auto;overflow:hidden}.hx-hchip b{font-size:12px;letter-spacing:.04em}.hx-hchip .bt{font-size:11px}
  .hx-verdict{flex:0 1 auto;min-width:44px;max-width:none;font-size:11px;letter-spacing:.03em;overflow:hidden;text-overflow:ellipsis;display:block;line-height:32px}
  .hx-grid{display:flex;flex-direction:column;gap:10px}
  .hx-grid>*{grid-column:auto!important;min-width:0}
  .hx-rad{order:1}.hx-topo{order:2}.hx-grid>.hx-alert{order:3}.hx-procs{order:4}.hx-log{order:5}.hx-acc{order:6}.hx-term{order:7}
  .hx-ph{padding:7px 10px}.hx-pb{padding:8px 10px 10px}
  .hx-p{border-radius:10px;box-shadow:none}
  .hx-top{font-size:12px}
  .hx-logb{font-size:12.5px;max-height:none}
  .hx-out{height:200px}
  .hx-alert{padding:8px 10px}
  .hx-alopen{min-height:40px}
  .hx-legend{font-size:11px}
  .hx-logft .btn,.hx-tgl{min-height:40px!important}
}
@media (prefers-reduced-motion:reduce){
  .hx *,.hx *::before,.hx *::after{animation:none!important;transition:none!important}
  .hx-rain{display:none}
  .rd-sweep{transform:rotate(330deg)}  /* static: trail shown at one angle */
}
"""

JS = r"""
/* ===== Home: hacker command center (2026-12-07). Data = what the page already fetched (status + activity every 30 s,
   /api/groups cached). Animations only while Home is on screen and the tab is visible. ===== */
const HX={on:false,st:null,stAt:0,act:null,ev:new Map(),wst:{},fresh:null,logMore:false,typed:false,prevBots:null,prevLease:null,
  hist:[],hi:-1,sw0:performance.now(),raf:0,last:0,clk:0,drops:null,words:[]};
const HXRM=matchMedia('(prefers-reduced-motion: reduce)');
const HX_T=new Intl.DateTimeFormat('en-GB',{timeZone:OWNER_TZ,hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'});
const HX_DM=new Intl.DateTimeFormat('en-GB',{timeZone:OWNER_TZ,day:'numeric',month:'short'});
const HX_D=new Intl.DateTimeFormat('en-GB',{timeZone:OWNER_TZ,weekday:'short',day:'2-digit',month:'short'});
/* [key, laptop unit, phone service, group]. The lease-gated bots (BOTS UP = these). */
const HX_BOTS=[['chat-orders','bot-chat-orders','chat-orders','work'],['scheduler','bot-scheduler','scheduler','work'],
  ['teams-mediator','bot-teams-requests','teams-requests','client'],
  ['teams-keeper','bot-teams','teams-keeper','client'],['telegram','bot-telegram','telegram-bridge','core'],
  ['gchat-bridge','bot-gchat','gchat-bridge','core']];
/* Core plumbing that is not lease-gated: running = up on this host */
const HX_INFRA=[['bot-tmux','bot-tmux','tmux-keeper']];
/* lane labels = the connection aliases from config/connections.json (injected as CONN_ALIAS) */
const LANE_W=(typeof CONN_ALIAS!=='undefined'&&CONN_ALIAS.gchat)||'WORK', LANE_C=(typeof CONN_ALIAS!=='undefined'&&CONN_ALIAS.teams)||'CLIENT';
function hxDur(s){if(s==null)return '--';s=Math.max(0,Math.floor(s));const d=Math.floor(s/86400),h=Math.floor(s%86400/3600),m=Math.floor(s%3600/60);
  return d?d+'d '+h+'h '+m+'m':h?h+'h '+m+'m':m+'m '+(s%60)+'s';}
function hxAgo(t){if(!t)return '--';const s=Math.max(0,Date.now()/1000-t);return s<60?Math.floor(s)+'s':s<3600?Math.floor(s/60)+'m':s<86400?Math.floor(s/3600)+'h':Math.floor(s/86400)+'d';}
function hxClock(t){return HX_T.format(t?new Date(t*1000):new Date());}
function hxToday(t){return t&&nptDate(t)===nptDate(Date.now()/1000);}

/* ---------- normalised state ---------- */
function hxS(){
  const d=HX.st; if(!d)return null;
  const n=leaseNorm(d.lease), el=(Date.now()-HX.stAt)/1000, by={};
  botsNorm(d).forEach(b=>by[b.name]=b);
  return {active:n.active||null,beat:n.beat==null?null:n.beat+el,failover:n.failover||600,seq:n.seq,releasing:n.releasing,
    load:HOST==='laptop'?d.load:(d.system||{}).load,up:d.host_uptime_s==null?null:d.host_uptime_s+el,by};
}
function hxInfra(b,S){const u=S.by[HOST==='laptop'?b[1]:b[2]];
  return !u?{c:'idle',t:'not installed here'}:bQuiet(u)?{c:'idle',t:Q_LAB[u.q]}:u.bad?{c:'down',t:'failed on '+HOST}:u.running?{c:'run',t:'up on '+HOST+(u.uptime?' · '+u.uptime:'')}:{c:'down',t:'stopped'};}
function hxBot(b,S){
  const u=S.by[HOST==='laptop'?b[1]:b[2]];
  if(!u)return {c:'idle',t:'not installed here'};
  if(bQuiet(u))return {c:'idle',t:Q_LAB[u.q]};  // 2026-12-10: Not needed / not set up: grey, never "down"
  if(u.bad)return {c:'down',t:'failed on '+HOST};
  if(S.active&&S.active!==HOST)return {c:'remote',t:'serving · '+S.active};
  if(u.running&&u.role!=='idling'&&u.role!=='standby')return {c:'run',t:'serving'+(u.uptime?' · up '+u.uptime:'')};
  return u.running?{c:'idle',t:SINGLE?'idle':'standby'}:{c:'down',t:'stopped'};
}
function hxSt(w){
  if(w.status==='needs you'||(w.crashed&&w.resumable&&!w.live))return 'wait';
  if(w.status==='working'||w.status==='starting')return 'work';
  if(w.status==='done')return 'done';   // 2026-12-07: a finished order is DONE even while its session stays open
  if(w.live)return 'ready';
  return 'exit';
}
const HX_W={work:'RUNNING',wait:'WAITING',ready:'READY',done:'DONE',exit:'EXITED'};
function hxT(w){let t=Math.max(w.t||0,w.act||w.upd||0);try{const m=lastMsg(w);if(m&&m.t)t=Math.max(t,m.t);}catch(e){}return t;}
function hxProcs(){
  const a=HX.act; if(!a)return [];
  const out=[], seen=new Set();
  (a.workers||[]).forEach(w=>{if(w.kind!=='order'&&w.kind!=='session')return;const k=w.name+'@'+(w.host||'');if(seen.has(k))return;seen.add(k);
    const who=w.kind==='session'&&!w.label?OWNER:personOf(w);
    const st=hxSt(w);
    out.push({name:w.name,host:w.host||'',session:w.session||'',who,where:w.where||'',st,hint:(w.live&&w.hint)||'',ask:plain(w.ask||w.question||''),
      title:w.kind==='session'&&!w.ask?(w.question?plain(w.question).slice(0,60):'Claude session'):shortTitle(w),t:hxT(w),kind:w.kind,live:!!w.live,
      ended:!w.live&&(st==='done'||st==='exit')});});
  (a.sessions||[]).forEach(x=>{const k=x.name+'@'+(x.host||'');if(seen.has(k))return;seen.add(k);
    out.push({name:x.name,host:x.host||'',who:x.label?nmLab(OWNER,x.label):OWNER,where:'',st:x.working?'work':'ready',hint:x.hint||'',ask:'Claude session',title:'Claude session',t:x.act||0,kind:'session',live:true});});
  const rk={wait:0,work:1,ready:2,done:3,exit:4};
  return out.sort((p,q)=>(rk[p.st]-rk[q.st])||(q.t-p.t));
}
/* 2026-12-07: the Home "workers" set = the most recent ORDER workers (live AND finished/stopped), newest real activity
   first (transcript eff_act / board updated / last message). Waiting session cards count too. Same set for the htop
   table, the radar and the topology column. ~10 on desktop, 6 on a phone. */
function hxRecent(){
  return hxProcs().filter(p=>p.kind==='order'||p.st==='wait').sort((p,q)=>q.t-p.t).slice(0,narrow.matches?6:10);
}
function hxWhen(p){
  if(!p.ended)return hxAgo(p.t);
  if(!p.t)return 'ended';
  const age=Date.now()/1000-p.t;
  if(age>86400)return HX_DM.format(new Date(p.t*1000));  // 2026-12-07: an old ended order shows its day ("1 Dec")
  return hxToday(p.t)&&age<6*3600?nptTime(p.t):hxAgo(p.t)+' ago';  // STATE already says DONE / EXITED
}

/* ---------- hero ---------- */
function hxHero(){
  const S=hxS();
  $('hxClock').textContent=hxClock(); $('hxDate').textContent=HX_D.format(new Date())+' '+TZ_LABEL;
  if(!S)return;
  const k=$('hxTHost');
  if(SINGLE){$('hxHost').textContent='THIS COMPUTER';$('hxBeat').textContent='';hxTileLv(k,'ok');
    k.title='Single computer'+(HOSTNAME?' ('+HOSTNAME+')':'')+': every bot runs here';return;}
  const a=(S.active||'?').toUpperCase(), b=S.beat;
  $('hxHost').textContent=a;
  hxTileLv(k,b==null?'warn':b<180?'ok':b<S.failover?'warn':'bad');
  $('hxBeat').textContent=S.releasing?'handover':(narrow.matches?'':'beat ')+(b==null?'--':hxDurS(b));
  k.title='Active computer: '+a+' · lease seq '+(S.seq==null?'-':S.seq)+', failover after '+S.failover+' s without a beat. Opens Settings > Active computer';
}
/* 2026-12-07 ui2: ONE verdict pill. "ALL CLEAR" when nothing needs attention, else only the problems
   ("2 need you · work login"); a tap opens the worst item (or the radar). Nothing here repeats the radar/htop numbers. */
function hxTileLv(el,lv){if(!el)return;el.classList.remove('ok','warn','bad','na','soft');el.classList.add(lv||'ok');}
function hxTag(){
  const P=hxProcs(), v=$('hxVerdict'); if(!v)return;
  const items=hxAttn(), hot=items.filter(i=>i.lv!=='g').sort((p,q)=>q.u-p.u);
  const nNeed=Math.max(P.filter(p=>p.st==='wait').length,typeof needsN==='number'?needsN:0);
  const parts=[]; if(nNeed)parts.push(nNeed+' need you');
  const other=hot.filter(i=>i.sec!=='PEOPLE'&&i.sec!=='WORKERS');
  other.slice(0,nNeed?1:2).forEach(i=>parts.push(i.sec==='ACCESS'?i.label.split(' · ')[0]+' login':i.label.split(' · ')[0]+(i.sec==='SYSTEM'&&/down/.test(i.label)?' down':'')));
  const rest=other.length-(nNeed?1:2); if(rest>0)parts.push('+'+rest);
  hxTileLv(v,!hot.length&&!nNeed?'ok':hot.some(i=>i.lv==='r')?'bad':(nNeed||hot.some(i=>i.lv==='a'))?'warn':'soft');
  v.textContent=parts.length?parts.join(' · '):'ALL CLEAR';
  // shrink to fit (phones): drop trailing parts into "+N", then just the first part, then a bare count
  const tot=nNeed+other.length;
  const fits=()=>!v.offsetParent||v.scrollWidth<=v.clientWidth+1;
  if(parts.length>1&&!fits()){v.textContent=parts[0]+' · +'+(tot-(nNeed?nNeed:1));}
  if(parts.length&&!fits())v.textContent=parts[0];
  if(parts.length&&!fits())v.textContent=tot+' !';
  const w=hot[0]; v.dataset.nav=nNeed?'needs':w?JSON.stringify(w.nav):'';
  v.title=parts.length?hot.slice(0,6).map(i=>i.tip).join('\n')+'\nTap: open '+(nNeed?'Waiting for you':'that item'):'Nothing needs you (radar all clear)';
}
function hxType(){
  const el=$('hxTitle'); if(!el)return; const full=el.dataset.text;
  if(HX.typed||HXRM.matches){el.textContent=full;el.classList.add('on');HX.typed=true;return;}
  HX.typed=true; el.classList.remove('on'); let i=0; el.textContent='';
  const glyph='#$%&@!<>/\\|=+*';
  const step=()=>{if(i>full.length){el.textContent=full;el.classList.add('on');return;}
    el.textContent=full.slice(0,i)+(i<full.length?glyph[Math.floor(Math.random()*glyph.length)]:'');i++;setTimeout(step,i<4?90:38);};
  step();
}

/* ---------- needs-you ticker ---------- */
function hxAlert(){
  const P=hxProcs().filter(p=>p.st==='wait'), box=$('hxAlert');
  if(!P.length){box.hidden=true;return;}
  box.hidden=false; $('hxAlN').textContent=P.length;
  const w=HX.act.workers||[];
  const one=p=>{const x=w.find(y=>y.name===p.name&&(y.host||'')===p.host)||{};const q=plain(x.question||x.ask||'').slice(0,140);
    return '<a data-hxo="'+esc(p.name)+'" data-h="'+esc(p.host)+'">&#9888; <b>'+esc(p.name)+'</b> ['+esc(p.who)+'] '+esc(q||'waiting for your answer')+'</a>';};
  const items=P.map(one).join('');
  $('hxTick').innerHTML=items+items;
  $('hxTick').style.setProperty('--d',Math.max(14,P.length*12)+'s');
}

/* Teams tasks run on this computer (executor local, the default) unless a remote machine is set up */
function hxTeamsLocal(){const t=(grpData&&grpData.connections||[]).find(c=>c.id==='teams');return !t||t.executor!=='remote';}
/* 2026-12-11 (a Teams-only install showed GOOGLE CHAT boxes): the topology draws only what is set up here. A connector
   is drawn when it is set up (connected, or set up once and now failing) or switched on in config/connections.json;
   never when it is Not needed or was never set up. Until /api/groups is read no connector is drawn. The DASHBOARD ->
   Task Runner (chat-orders) path is always drawn: every New task / Continue goes that way, with or without a chat app. */
function hxTopoShow(G){
  const c=id=>(G||[]).find(x=>x.id===id), on=x=>!!x&&x.status!=='not_needed'&&(x.status==='connected'||x.status==='broken'||!!x.enabled);
  return {gchat:on(c('gchat')),teams:on(c('teams')),telegram:on(c('telegram'))};
}
/* ---------- topology: workspace lanes (dashboard + Google Chat tasks / Teams client) + a slim Core strip ---------- */
function hxTopo(){
  const S=hxS(), svg=$('hxTopo'); if(!svg)return;
  const wide=svg.parentNode.clientWidth>=560;
  const G=grpData&&grpData.connections?grpData.connections:[], con=id=>G.find(c=>c.id===id), sh=hxTopoShow(G);
  const coreIds=[sh.telegram&&'c0',sh.gchat&&'c1','c2'].filter(Boolean);  // c0 Telegram, c1 Notes -> Claude, c2 tmux
  const PA=hxRecent(), A=HX.act||{};
  // Teams workers run on the client workspace's executor (local or remote): drawn under it in the client lane, never
  // in the work lane's workers column (which shows laptop/phone ORDER workers only)
  const isT=p=>/^TEAMS-/.test(p.name), P=PA.filter(p=>!isT(p)), PD=PA.filter(isT), dk=PD.slice(0,2);
  const nodes={}, edges=[], lanes=[];
  const N=(id,o)=>nodes[id]=Object.assign({id},o);
  const act=S&&S.active, st=k=>{const b=HX_BOTS.find(x=>x[0]===k);return S&&b?hxBot(b,S):{c:'idle',t:'...'};};
  const wk=P.slice(0,3), more=P.length-wk.length, nW=Math.max(1,wk.length+(more?1:0));
  const W=wide?860:380, nw=wide?150:112, nh=wide?40:38;
  let H;
  // ----- positions -----
  if(wide){
    // 2026-12-07 flow: SOURCES -> HOST LEASE -> LAPTOP/PHONE -> BOTS -> WORKERS, left to right
    const X=[72,246,392,560,752], gap=50, ys=(n,top,h)=>Array.from({length:n},(_,i)=>top+(h-(n-1)*gap)/2+i*gap);
    let y=26; const top=y;
    const hM=Math.max(3,nW)*gap+22; lanes.push(['work',sh.gchat?LANE_W:'TASKS',y,hM]);
    // sources of the work lane: Google Chat (only when set up) and the dashboard (always)
    const src=sh.gchat?['ms0','dash']:['dash'];
    ys(src.length,y+18,hM-18).forEach((yy,i)=>N(src[i],{x:X[0],y:yy,w:128,cw:6.2}));
    ys(3,y+18,hM-18).forEach((yy,i)=>N('mb'+i,{x:X[3],y:yy,w:150}));
    ys(nW,y+18,hM-18).forEach((yy,i)=>N('w'+i,{x:X[4],y:yy,w:150}));
    y+=hM+10;
    if(sh.teams){const hD=Math.max(3*gap+52,(1+Math.max(1,dk.length))*gap+70); lanes.push(['client',LANE_C,y,hD]);
      ys(3,y+18,hD-18).forEach((yy,i)=>N(['tm0','sx','ds0'][i],{x:X[0],y:yy,w:128,cw:6.2}));  // Teams (sx/ds0: spare source slots)
      ys(4,y+18,hD-18).forEach((yy,i)=>N('db'+i,{x:X[3],y:yy,w:150}));
      N('ws',{x:X[4],y:y+50,w:150});
      (dk.length?dk:[0]).forEach((_,i)=>N('dw'+i,{x:X[4],y:y+50+(i+1)*gap+4,w:150}));
      y+=hD+10;}
    const mid=(top+18+y-10)/2;
    N('lease',{x:X[1],y:mid,w:124,cw:6.2});
    N('laptop',{x:X[2],y:mid-46,w:124,cw:6.2}); N('phone',{x:X[2],y:mid+46,w:124,cw:6.2});
    const hC=64; lanes.push(['core','CORE',y,hC]);
    coreIds.forEach((id,i)=>N(id,{x:W/2+(i-(coreIds.length-1)/2)*240,y:y+38,w:150,cw:6.4}));
    H=y+hC+4;
  }else{
    const row=(n,y)=>Array.from({length:n},(_,i)=>[W/2+(i-(n-1)/2)*(W-124)/2,y]);  // 2026-12-07: centred, same spacing for 1-3 boxes
    let y=8;
    const hT=24+50; lanes.push(['ctl','CONTROL',y,hT]);
    row(3,y+46).forEach(([x,yy],i)=>N(['phone','lease','laptop'][i],{x,y:yy}));
    y+=hT+8;
    const wr=Math.ceil(nW/3), hM=20+3*58+(wr-1)*48+8; lanes.push(['work',sh.gchat?LANE_W:'TASKS',y,hM]);
    const src=sh.gchat?['ms0','dash']:['dash'];
    row(src.length,y+40).forEach(([x,yy],i)=>N(src[i],{x,y:yy,cw:5.7}));
    row(3,y+98).forEach(([x,yy],i)=>N('mb'+i,{x,y:yy,cw:5.7}));
    for(let r=0;r<wr;r++)row(Math.min(3,nW-r*3),y+156+r*48).forEach(([x,yy],i)=>N('w'+(r*3+i),{x,y:yy}));
    y+=hM+8;
    if(sh.teams){const hD=20+4*58+48; lanes.push(['client',LANE_C,y,hD]);
      row(3,y+40).forEach(([x,yy],i)=>N(['tm0','sx','ds0'][i],{x,y:yy,cw:5.7}));
      row(2,y+98).forEach(([x,yy],i)=>N('db'+i,{x,y:yy,cw:5.7}));
      row(2,y+156).forEach(([x,yy],i)=>N('db'+(i+2),{x,y:yy,cw:5.7}));
      N('ws',{x:W/2,y:y+214,w:150});
      row(Math.max(1,dk.length),y+262).forEach(([x,yy],i)=>N('dw'+i,{x,y:yy,cw:5.7}));
      y+=hD+8;}
    const hC=20+50; lanes.push(['core','CORE',y,hC]);
    row(coreIds.length,y+40).forEach(([x,yy],i)=>N(coreIds[i],{x,y:yy,cw:5.7}));
    H=y+hC+4;
  }
  // ----- work lane (the dashboard's own tasks + Google Chat when it is set up) -----
  const gc=con('gchat'), gOn=gc&&gc.connected, gQ=gc&&hxConnQ(gc);
  if(sh.gchat)Object.assign(nodes.ms0,{label:'GOOGLE CHAT',sub:gQ?gQ:gOn?LANE_W+' · '+((gc.watching||{}).spaces||0)+'sp '+((gc.watching||{}).dms||0)+'dm':'disconnected',c:gQ?'idle':gOn?'run':'down',k:'conn'});
  const tr0=st('chat-orders');
  Object.assign(nodes.dash,{label:'DASHBOARD',sub:'your own tasks',c:'run',
    tip:'Your own tasks from this dashboard (New task, Continue, schedules) go to the Task Runner (chat-orders), which starts a Claude worker for each'});
  // the owner's own notes space goes through gchat-bridge (Core); spare source slots (sx, ds0) stay undrawn
  // moving packets only on BUSY links (a running worker, a bot processing right now)
  const nowS=Date.now()/1000, wkBusy=P.some(p=>p.st==='work'&&p.kind==='order');
  const busyBot={'chat-orders':wkBusy};
  [['chat-orders',0],['scheduler',1]].forEach(([k,i])=>{const x=st(k);
    Object.assign(nodes['mb'+i],{label:botLabel(k),sub:k+' '+({run:'on',remote:'remote',idle:'idle',down:'down'}[x.c]||x.c),c:x.c,k:'bots',cls:'bt',tip:botLabel(k)+' ('+k+'): '+botDesc(k)+' — '+x.t});
    if(!wide){if(sh.gchat)edges.push(['ms0','mb'+i,!gOn?(gQ?'idle':'down'):x.c==='run'?(busyBot[k]?'busy':'on'):x.c==='remote'?'rm':x.c==='down'?'down':'idle']);}
    else edges.push([act||'laptop','mb'+i,(x.c==='run'||x.c==='remote')&&busyBot[k]?'busy':x.c==='run'||x.c==='remote'?'on':x.c==='down'?'down':'idle']);});
  if(wide&&sh.gchat)edges.push(['ms0','lease',gOn?'on':gQ?'idle':'down']);
  // dashboard -> Task Runner: always (wide: through the host that runs the bots, like every source)
  const dE=tr0.c==='down'?'down':tr0.c==='run'||tr0.c==='remote'?'on':'idle';
  edges.push(wide?['dash','lease',dE]:['dash','mb0',dE==='on'&&wkBusy?'busy':dE]);
  if(!wk.length)Object.assign(nodes.w0,{label:'no recent workers',sub:'idle · waiting for asks',c:'idle',cls:'off'});
  wk.forEach((p,i)=>{Object.assign(nodes['w'+i],{label:p.name+' · '+userOf(p.who),sub:p.st==='work'?(p.hint||'running'):p.title,
      tip:p.name+' ('+p.who+', '+p.host+') · '+HX_W[p.st].toLowerCase()+' · '+(p.ended?hxWhen(p):hxAgo(p.t)+' ago')+'\n'+p.ask,
      c:p.st==='work'?'run':p.st==='wait'?'wait':'idle',cls:p.st==='work'?'work':p.ended?'off ended':'',open:p});
    if(p.kind==='order')edges.push(['mb0','w'+i,p.st==='work'?'busy':p.st==='wait'?'wt':p.ended?'off':'idle']);});
  if(more)Object.assign(nodes['w'+wk.length],{label:'+'+more+' more',sub:'see htop panel',c:'idle',cls:'off'});
  // ----- client lane (Teams): only when Teams is set up here -----
  if(sh.teams){
  const tr=st('teams-mediator'), tk=st('teams-keeper');
  const tc=con('teams'), tOn=tc&&tc.connected, tQ=tc&&hxConnQ(tc);
  Object.assign(nodes.tm0,{label:'MS TEAMS',sub:!tc?'reading...':tQ?tQ:tOn?LANE_C+' · signed in':'signed out',c:!tc||tQ?'idle':tOn?'run':'down',k:'conn',
    tip:'Microsoft Teams on the laptop: Teams Requests reads the teammates\' chats; Teams Login Keeper keeps the login.'});
  if(wide)edges.push(['tm0','lease',tOn?'on':tQ?'idle':'down']);
  const tBusy=P.some(p=>p.st==='work'&&/^TEAMS-/.test(p.name));
  [['teams-mediator',0,tr],['teams-keeper',1,tk]].forEach(([k,i,x])=>{
    Object.assign(nodes['db'+i],{label:botLabel(k),sub:k+' '+({run:'on',remote:'remote',idle:'idle',down:'down'}[x.c]||x.c),c:x.c,k:'bots',cls:'bt',tip:botLabel(k)+' ('+k+'): '+botDesc(k)+' — '+x.t});
    if(!wide)edges.push(['tm0','db'+i,!tOn?(tQ?'idle':'down'):x.c==='run'?(i===0&&tBusy?'busy':'on'):x.c==='down'?'down':'idle']);
    else edges.push(['laptop','db'+i,x.c==='run'||x.c==='remote'?(i===0&&tBusy?'busy':'on'):x.c==='down'?'down':'idle']);});
  // the executor the client workspace's workers run on: REMOTE (ssh host) or LOCAL; state from /api/activity "ws" if any
  const w=A.ws||{}, ws=(w.state||'').toUpperCase();
  const wc=ws==='AVAILABLE'||ws==='UP'?'run':/STARTING|PENDING|REBOOTING/.test(ws)?'wait':ws==='STOPPED'?'idle':ws.startsWith('ERROR')||ws==='DOWN'?'down':'idle';
  Object.assign(nodes.ws,{label:hxTeamsLocal()?'ON THIS COMPUTER':'REMOTE',sub:ws?(ws.toLowerCase()+' · '+hxAgo(w.t)+' ago'):'executor · state not read',c:wc,cls:'hub',k:'bots',
    tip:'Executor of the '+LANE_C+' workspace (local tmux or a remote machine over ssh). State = the last one read.'});
  if(hxTeamsLocal()&&!ws)Object.assign(nodes.ws,{sub:'Claude workers here',c:'run',tip:'Teams tasks run on this computer (no remote machine needed)'});
  edges.push(['db0','ws',tr.c==='run'?(tBusy?'busy':wc==='run'?'on':'idle'):'idle']);  // Teams asks -> executor Claude
  if(!dk.length)Object.assign(nodes.dw0,{label:'no Teams asks',sub:'Claude on the executor',c:'idle',cls:'off'});
  dk.forEach((p,i)=>{Object.assign(nodes['dw'+i],{label:firstName(p.who)+' · Teams ask',sub:p.st==='work'?(p.hint||'running'):p.title,
      tip:p.name+' ('+p.who+', session '+(p.session||'TEAMS-*')+') · '+HX_W[p.st].toLowerCase()+'\n'+(p.ask||''),
      c:p.st==='work'?'run':p.st==='wait'?'wait':'idle',cls:p.st==='work'?'work':p.ended?'off ended':'',open:p});
    edges.push(['ws','dw'+i,p.st==='work'?'busy':p.st==='wait'?'wt':p.ended?'off':'idle']);});
  }
  // ----- Core strip (Telegram / Notes -> Claude only when their connector is set up) -----
  [['telegram','c0'],['gchat-bridge','c1']].filter(([k,id])=>nodes[id]).forEach(([k,id])=>{const x=st(k);
    Object.assign(nodes[id],{label:botLabel(k),sub:({run:'on',remote:'remote',idle:SINGLE?'idle':'standby',down:'down'}[x.c]||x.c),c:x.c,k:'bots',cls:'bt',tip:botLabel(k)+' ('+k+'): '+botDesc(k)+' — '+x.t});});
  const tm=S?hxInfra(HX_INFRA[0],S):{c:'idle',t:'...'};
  Object.assign(nodes.c2,{label:'Session Keeper',sub:'tmux '+({run:'up',down:'down'}[tm.c]||tm.c),c:tm.c,k:'bots',cls:'bt',tip:'Session Keeper: '+botDesc('bot-tmux')+' — '+tm.t});
  const bOk=S&&S.beat!=null&&S.beat<S.failover;
  Object.assign(nodes.lease,{label:'HOST LEASE',sub:S?'seq '+(S.seq==null?'-':S.seq)+' · '+(S.beat==null?'--':hxDur(S.beat)):'...',c:bOk?'run':'down',cls:'hub big',k:'lease',tip:'Host Lease: '+botDesc('bot-host')});
  ['laptop','phone'].forEach(h=>{const on=act===h;Object.assign(nodes[h],{label:h.toUpperCase()+(h===HOST?' *':''),sub:on?'ACTIVE · runs bots':'standby',c:on?'run':'idle',cls:'big'+(on?' act':''),k:'lease'});
    edges.push(['lease',h,on?'on':'idle']);});
  // single computer: no lease, no phone; the one host sits where LEASE/HOST were and every source feeds it
  if(SINGLE){const L=nodes.laptop; L.x=wide?319:W/2;
    for(let i=edges.length-1;i>=0;i--){const e=edges[i];if(e[0]==='lease')e[0]='laptop';if(e[1]==='lease')e[1]='laptop';
      if(e[0]===e[1]||e[0]==='phone'||e[1]==='phone')edges.splice(i,1);}
    delete nodes.lease; delete nodes.phone;
    Object.assign(L,{label:'THIS COMPUTER',sub:'runs every bot',c:'run',cls:'big act',k:'bots',tip:'Single computer'+(HOSTNAME?' ('+HOSTNAME+')':'')+': every bot runs here'});}
  // ----- geometry -----
  const box=n=>({w:n.w||nw,h:nh});
  const path=(a,b)=>{const P1=nodes[a],P2=nodes[b];if(!P1||!P2||P1.label==null||P2.label==null)return '';
    if(Math.abs(P1.y-P2.y)<4||wide){const dir=P2.x>=P1.x?1:-1,x1=P1.x+dir*box(P1).w/2,x2=P2.x-dir*box(P2).w/2,m=(x1+x2)/2;
      return 'M'+x1+' '+P1.y+'C'+m+' '+P1.y+' '+m+' '+P2.y+' '+x2+' '+P2.y;}
    const y1=P1.y+nh/2,y2=P2.y-nh/2,m=(y1+y2)/2;return 'M'+P1.x+' '+y1+'C'+P1.x+' '+m+' '+P2.x+' '+m+' '+P2.x+' '+y2;};
  const rm=HXRM.matches;
  let h='';
  lanes.forEach(([k,lab,y,hh])=>{h+='<g class="ln '+k+'"><rect x="2" y="'+y+'" width="'+(W-4)+'" height="'+hh+'" rx="10"/><text class="lnl" x="'+(k==='client'&&wide?W-14:14)+'" y="'+(y+15)+'"'+(k==='client'&&wide?' text-anchor="end"':'')+'>'+esc(lab)+
    (k==='ctl'?(SINGLE?' · this computer runs the bots':' · '+((act||'?').toUpperCase())+' runs the bots'):k==='core'?' · shared plumbing':k==='work'?(sh.gchat?' · Google Chat + dashboard':' · your dashboard tasks'):' · Teams')+'</text></g>';});
  if(wide)(SINGLE?['SOURCES','','COMPUTER','BOTS','WORKERS · TARGETS']:['SOURCES','LEASE','HOST','BOTS','WORKERS · TARGETS']).forEach((t,i)=>{h+='<text class="col" x="'+[72,246,392,560,752][i]+'" y="16" text-anchor="middle">'+t+'</text>';});
  let pi=0; HX.ne=0;
  // edge labels sit ON the line (placed after render with getPointAtLength), so they never cover a node
  let lbls='';
  edges.forEach(([a,b,c,t])=>{const d=path(a,b);if(!d)return;
    const ei=HX.ne++; h+='<path class="eg '+c+'"'+(c==='busy'||t?' id="hxE'+ei+'"':'')+' d="'+d+'"/>';
    if(t)lbls+='<text class="elb" data-e="'+ei+'" data-f="'+t[1]+'" data-dy="'+t[2]+'" text-anchor="middle" x="-99" y="-99">'+esc(t[0])+'</text>';
    if(!rm&&c==='busy'){const dur=4.6+((pi*0.37)%1.2);  // ONE slow packet per busy link; idle/on/standby stay static
      h+='<circle class="pk" r="'+(wide?2.6:2.2)+'" cx="-20" cy="-20" data-e="'+ei+'" data-dur="'+dur.toFixed(2)+'" data-off="'+((pi*0.29)%1).toFixed(3)+'"/>';pi++;}});
  Object.values(nodes).forEach(n=>{if(n.label==null)return;const b=box(n),mx=Math.floor((b.w-26)/(n.cw||(wide?7:6.5)));
    const cut=(s,m)=>s.length>m?s.slice(0,m-1)+'…':s;
    h+='<g class="nd '+(n.c||'idle')+' '+(n.cls||'')+'" transform="translate('+n.x+' '+n.y+')"'+(n.open?' data-k="o" data-n="'+esc(n.open.name)+'" data-h="'+esc(n.open.host)+'"':n.k?' data-k="'+n.k+'"':'')+'>'+
      '<title>'+esc(n.tip||(n.label+' — '+(n.sub||'')))+'</title>'+
      '<rect x="'+(-b.w/2)+'" y="'+(-b.h/2)+'" width="'+b.w+'" height="'+b.h+'" rx="7"/>'+
      '<circle class="led" cx="'+(-b.w/2+11)+'" cy="0" r="3.6"/>'+
      '<text x="'+(-b.w/2+21)+'" y="-3">'+esc(cut(n.label,mx))+'</text>'+
      '<text class="s" x="'+(-b.w/2+21)+'" y="11">'+esc(cut(n.sub||'',Math.floor(mx*1.2)))+'</text></g>';});
  svg.setAttribute('viewBox','0 0 '+W+' '+H); svg.classList.toggle('tall',!wide); svg.innerHTML=h+lbls;
  svg.querySelectorAll('.elb').forEach(el=>{const e=svg.querySelector('#hxE'+el.dataset.e);if(!e)return;
    const L=e.getTotalLength(), p=e.getPointAtLength(L*(+el.dataset.f||.5)); el.setAttribute('x',p.x); el.setAttribute('y',p.y+3+(+el.dataset.dy||0));});
  HX.pk=[...svg.querySelectorAll('.pk')].map(el=>{const e=svg.querySelector('#hxE'+el.dataset.e);return {el,e,len:e.getTotalLength(),dur:+el.dataset.dur,off:+el.dataset.off};});
  hxPackets(performance.now());
  $('hxTopoS').textContent=SINGLE?'live':act?'lease: '+act:'live';
}
function hxPackets(ts){(HX.pk||[]).forEach(p=>{const f=((ts/1000)/p.dur+p.off)%1, pt=p.e.getPointAtLength(f*p.len);
  p.el.setAttribute('cx',pt.x.toFixed(1));p.el.setAttribute('cy',pt.y.toFixed(1));});}

/* ---------- attention radar (2026-12-07): "does anything need me, and how soon?" ----------
   Centre = act now; the edge = fine. Four sectors: PEOPLE (teammate asks with no answer yet), WORKERS (a worker
   waiting for you / stopped by a crash), ACCESS (logins about to expire), SYSTEM (bots down, old lease beat, alarms).
   Only data the page already has: /api/status, /api/activity, /api/groups (cached). */
const HX_SEC=[['WORKERS',0],['SYSTEM',90],['ACCESS',180],['PEOPLE',270]];
function hxWaitU(w){return w<1800?0.5+0.29*w/1800:0.8+0.2*Math.min(1,(w-1800)/5400);}   // amber < 30 min, then red
function hxLeftU(l){return l<=0?1:l<900?0.85+0.15*(1-l/900):l<3600?0.55+0.25*(1-(l-900)/2700):l<8*3600?0.12+0.3*(1-(l-3600)/(7*3600)):0.04;}
function hxLv(u){return u>=0.8?'r':u>=0.5?'a':'g';}
function hxDurS(s){s=Math.max(0,s);return s<60?Math.floor(s)+'s':s<3600?Math.floor(s/60)+'m':s<86400?Math.floor(s/3600)+'h'+(s<36000?String(Math.floor(s%3600/60)).padStart(2,'0'):''):Math.floor(s/86400)+'d';}
/* 2026-12-07: ONE rule for AWS SSO (radar, uplinks panel, `sso`): the session ends at the last full aws-login + 8 h
   (groups.py "end"), not when the ~1 h cached token expires (the CLI renews that one by itself). */
function hxAwsLeft(x,now){now=now||Date.now()/1000;return x.end?x.end-now:(x.live?9*3600:-1);}
function hxAwsOk(x){return !x.rejected&&hxAwsLeft(x)>0;}
function hxAttn(){
  const now=Date.now()/1000, A=HX.act||{}, S=hxS(), out=[], seen=new Set();
  const add=(sec,u,label,tip,nav,wait,who,soft)=>out.push({sec,u:Math.max(0,Math.min(1,u)),lv:hxLv(u),label,tip,nav,wait,who,soft:!!soft});
  // PEOPLE + WORKERS
  (A.workers||[]).forEach(w=>{
    const k=w.name+'@'+(w.host||''); if(seen.has(k))return; seen.add(k);
    if(w.kind==='alarm')return;  // 2026-12-07: alarm items are drawn red in SYSTEM (below)
    const who=w.kind==='session'&&!w.label?OWNER:personOf(w), team=w.kind==='order'&&!ownerRx().test(who), nav={o:w.name,h:w.host||''};
    const mineT=Math.max(0,...(w.mine||[]).map(m=>m.t||0)), repT=(w.reply&&w.reply.t)||0;
    if(w.status==='needs you'){
      const wait=w.live_s!=null?w.live_s:Math.max(0,now-(w.act||w.t||now));
      add(team?'PEOPLE':'WORKERS',hxWaitU(wait),(team?firstName(who):w.name)+' · '+hxDurS(wait),
        w.name+' waits for you ('+who+'): '+plain(w.question||w.ask||'').slice(0,160),nav,wait,team?firstName(who):w.name);
    }else if(w.crashed&&w.resumable&&!w.live){
      const wait=Math.max(0,now-(w.act||w.t||now));
      add('WORKERS',Math.max(0.55,hxWaitU(wait)),w.name+' · crash','Stopped by a computer restart '+hxDurS(wait)+' ago: '+shortTitle(w)+'. Open it to resume.',nav,wait,w.name);
    }else if(team&&w.followup&&!w.live&&w.followup.t>Math.max(repT,mineT)&&now-w.followup.t<3*86400){
      const wait=now-w.followup.t;
      add('PEOPLE',hxWaitU(wait),firstName(w.followup.from||who)+' · '+hxDurS(wait),firstName(w.followup.from||who)+' wrote after the last answer: '+plain(w.followup.text||'').slice(0,160),nav,wait,firstName(w.followup.from||who));
    }else if(team&&w.status==='starting'&&now-(w.t||now)>180){
      const wait=now-w.t;
      add('PEOPLE',hxWaitU(wait),firstName(who)+' · '+hxDurS(wait),'No worker has picked up '+who+'\'s ask yet: '+shortTitle(w),nav,wait,firstName(who));
    }
  });
  // ACCESS: the logins of the ACTIVE host (the one the bots use); 2026-12-07 ui2
  const G=hxG()||{}, acc=((G.groups||[])[0]||{}).access||{}, gh=G===grpData?HOST:(hxS()||{}).active;
  // 2026-12-07 levels: red ONLY when a human is needed (rejected); expired or < 15 min = soft yellow, outer-middle ring
  // (aws-login renews it by itself); < 1 h = green with the time.
  (acc.aws||[]).forEach(x=>{const key=x.key||x.login, left=hxAwsLeft(x,now);
    // 2026-12-07 (owner): an expired / ending login renews by itself: green, outer edge, never counted, never pushed
    const soft=!x.rejected&&left<900, u=x.rejected?1:soft?0.02:0.04+Math.min(0.26,0.26*(1-Math.min(1,left/(8*3600))));
    if(soft)return add('ACCESS',u,key+' · '+(left<=0?'expired, auto-renews':hxDurS(left)+', auto-renews'),'AWS SSO '+x.org+' on the '+gh+': '+(left<=0?'login expired':'ends in '+hxDurS(left))+'. A worker or bot logs in again by itself (aws-login): nothing for you to do.',{login:key},null,null,true);
    add('ACCESS',u,key+' · '+(x.rejected?'rejected':left<=0?'expired':hxDurS(left)),
      'AWS SSO '+x.org+' on the '+gh+': '+(x.rejected?'password rejected, automatic login paused':left<=0?'login expired':'session ends in '+hxDurS(left))+' ('+(x.state||'')+')',{login:key});});
  const gc=(G.connections||[]).find(c=>c.id==='gchat');
  if(gc&&!['not_needed','not_set_up'].includes(gc.status))add('ACCESS',gc.revoked?0.95:!gc.connected?0.4:0.04,'chat · '+(gc.revoked?'revoked':gc.connected?'ok':'off'),'Google Chat credential: '+(gc.state||''),{go:'conn'});
  const cl=(acc.claude||{}).accounts||[];  // one dot for the worker accounts: the worst of them
  if(cl.length){const L=cl.map(a=>({a,left:a.live?(a.exp?a.exp-now:30*86400):-1})).sort((p,q)=>p.left-q.left), w=L[0], anyLive=L.some(x=>x.left>0);
    add('ACCESS',!anyLive?1:w.left<=0?0.4:Math.min(0.3,hxLeftU(w.left)),'claude · '+(w.left<=0?'out':hxDurS(w.left)),
      'Claude worker accounts: '+L.map(x=>'acct '+x.a.slot+' ('+(x.a.login||'?')+') '+(x.left<=0?'logged out: /login':'renews by itself for '+hxDurS(x.left))).join('; '),{login:'claude'});}
  // SYSTEM
  if(S){
    const down=[];
    HX_BOTS.forEach(b=>{const x=hxBot(b,S);if(x.c==='down')down.push([b[0],HOST==='laptop'?b[1]:b[2],x.t]);});
    HX_INFRA.forEach(b=>{const x=hxInfra(b,S);if(x.c==='down')down.push([b[0],HOST==='laptop'?b[1]:b[2],x.t]);});
    Object.values(S.by).forEach(u=>{if(u.bad&&!down.some(d=>d[1]===u.name))down.push([u.name,u.name,'failed']);});
    down.forEach(([k,unit,t])=>add('SYSTEM',0.92,botLabel(k).split(' ')[0].toLowerCase()+' · down',botLabel(k)+' ('+unit+'): '+t,{log:unit}));
    const used=HX_BOTS.filter(b=>{const u=S.by[HOST==='laptop'?b[1]:b[2]];return !(u&&bQuiet(u));}).length;
    if(!down.length)add('SYSTEM',0.04,'bots · ok','All '+used+' lease bots in use are serving or on standby',{go:'bots'});
    const b=S.beat, f=S.failover||600;
    if(SINGLE){}else if(b!=null)add('SYSTEM',b<180?0.08:b<f?0.5+0.3*(b-180)/Math.max(1,f-180):0.95,'lease · '+hxDurS(b),'Host lease: '+(S.active||'?')+' beat '+hxDur(b)+' ago (failover after '+f+' s)',{go:'lease'});
    else add('SYSTEM',0.5,'lease · ?','Host lease beat not read yet',{go:'lease'});
  }
  (A.alerts||[]).forEach(a=>{const age=now-(a.t||0); if(age>6*3600||/already handled|not urgent|resolved|\bOK\b/i.test(a.text||''))return;
    const an='ALARM-'+Math.floor(a.t||0), sv=/->\s*serious\b/i.test(a.text||'');
    if(sv&&!(A.workers||[]).some(w=>w.name===an))return;  // cleared (or older than 6 h): gone from the radar too
    const ser=sv;  // 2026-12-07: tagged "Needs attention" = red, opens its Needs-you chat
    add('SYSTEM',ser?0.97:0.5+0.25*(1-age/21600),(ser?'ALARM':'alarm')+' · '+hxDurS(age),'Alarm: '+(a.text||'')+(ser?' (needs you)':''),
      ser?{o:an,h:a.host||HOST}:{log:HOST==='laptop'?'bot-alert':'alert-watcher'});});
  (A.instr||[]).forEach(x=>{const age=now-(x.t||0); if(age>6*3600||!/FAILED|reject|error/i.test(x.text||''))return;
    // an aws-login failure that a later login already fixed (that org valid now, not rejected) is history
    const lo=/aws-login\s+(\w+)/i.exec(x.text||''); if(lo&&(acc.aws||[]).some(a=>[a.key,a.login,a.org].map(v=>String(v||'').toLowerCase()).includes(lo[1].toLowerCase())&&hxAwsOk(a)))return;
    const k=x.bot||x.name; add('SYSTEM',0.55,String(k||'bot').split('-')[0]+' · fail',botLabel(k)+': '+x.text,{log:HOST==='laptop'?'bot-'+k:k});});
  return out;
}
function hxRadar(){
  const items=hxAttn(), C=100, R=80, svg=$('hxRadSvg'); if(!svg)return;
  const nar=narrow.matches, labs=[], secs=[];
  // 2026-12-07 ui2: phones draw the radar in pixel space (viewBox = the box's own px) so labels are real 10.5 px text:
  // the 200-unit radar sits in a scaled group, labels sit in two columns left/right of the circle with leader lines.
  const rd0=$('hxRadar'), sw=rd0.querySelector('.rd-sweep');
  let W=0,H=0,Rp=0,k=1,ox=0,oy=0;
  if(nar){W=Math.round(rd0.clientWidth||330);Rp=Math.max(64,Math.min(125,W/2-94));k=Rp/80;ox=W/2-100*k;}  // H, oy: after the labels are known
  else{svg.setAttribute('viewBox','-40 -5 280 210');rd0.style.aspectRatio='';Object.assign(sw.style,{left:'',top:'',width:'',height:''});}
  const hot=items.filter(i=>i.lv==='a'||i.lv==='r'), soft=items.filter(i=>i.soft), worst=items.some(i=>i.lv==='r')?'r':hot.length?'a':'g';
  let h=(nar?'@@G@@':'')+'<circle class="bg" cx="100" cy="100" r="'+R+'"/>';
  [0.25,0.5,0.75].forEach(f=>h+='<circle class="rg" cx="100" cy="100" r="'+(R*(0.1+0.88*f)).toFixed(1)+'"/>');
  h+='<circle class="rg o" cx="100" cy="100" r="'+R+'"/>';
  [0,90].forEach(a=>{const r=a*Math.PI/180;h+='<line class="rx" x1="'+(C-Math.sin(r)*R)+'" y1="'+(C-Math.cos(r)*R)+'" x2="'+(C+Math.sin(r)*R)+'" y2="'+(C+Math.cos(r)*R)+'"/>';});
  h+='<circle class="core '+(worst==='g'?'':worst)+'" cx="100" cy="100" r="8"/>';
  const pos={WORKERS:[236,4,'end'],SYSTEM:[236,202,'end'],ACCESS:[-36,202,'start'],PEOPLE:[-36,4,'start']};
  HX_SEC.forEach(([sec,a0])=>{
    let L=items.filter(i=>i.sec===sec).sort((p,q)=>q.u-p.u);
    const more=L.length>6?L.length-6:0; L=L.slice(0,6);
    const lv=L.some(i=>i.lv==='r')?'r':L.some(i=>i.lv==='a')?'a':'';
    const nh=items.filter(i=>i.sec===sec&&i.lv!=='g').length;
    const [px,py,an]=pos[sec];
    secs.push({sec,lv,an,px,py,t:sec+(nh?' · '+nh:'')+(more?' (+'+more+')':'')});
    // spread the dots of a sector evenly over its 90 degrees
    const n=L.length;
    L.forEach((it,i)=>{const ang=(a0+90*(i+1)/(n+1))*Math.PI/180;
      const r=R*(0.1+0.88*(1-it.u)), x=C+Math.sin(ang)*r, y=C-Math.cos(ang)*r, right=x>=C;
      labs.push({x,y,right,lx:x+(right?5.5:-5.5),ly:y+2.2,txt:it.label,lv:it.soft?'m':it.lv,soft:it.soft});
      const nv=it.nav.o?' data-rk="o" data-n="'+esc(it.nav.o)+'" data-h="'+esc(it.nav.h)+'"':it.nav.log?' data-rk="log" data-n="'+esc(it.nav.log)+'"':it.nav.login?' data-rk="login" data-n="'+esc(it.nav.login)+'"':' data-rk="go" data-n="'+esc(it.nav.go)+'"';
      h+='<g class="bp '+it.lv+(it.soft?' soft':'')+'" data-th="'+(((a0+90*(i+1)/(n+1))%360+360)%360).toFixed(1)+'" tabindex="0" role="button"'+nv+'><title>'+esc(it.tip)+'</title>'+
        (it.lv==='r'?'<circle class="p" cx="'+x.toFixed(1)+'" cy="'+y.toFixed(1)+'" r="3.6"/>':'')+
        '<circle class="h" cx="'+x.toFixed(1)+'" cy="'+y.toFixed(1)+'" r="8"/>'+
        '<circle class="d" cx="'+x.toFixed(1)+'" cy="'+y.toFixed(1)+'" r="'+(it.lv==='g'?2.6:3.6)+'"/></g>';});
  });
  if(nar){
    h+='</g>';
    const per=Math.max(labs.filter(l=>l.right).length,labs.filter(l=>!l.right).length);
    H=Math.round(Math.max(2*Rp+48,per*13+52)); oy=H/2-100*k;  // taller box when a side has many labels; circle centred
    h=h.replace('@@G@@','<g transform="translate('+ox.toFixed(1)+' '+oy.toFixed(1)+') scale('+k.toFixed(4)+')">');
    svg.setAttribute('viewBox','0 0 '+W+' '+H);rd0.style.aspectRatio=W+'/'+H;
    Object.assign(sw.style,{left:((W/2-Rp)/W*100)+'%',top:((H/2-Rp)/H*100)+'%',width:(2*Rp/W*100)+'%',height:(2*Rp/H*100)+'%'});
    const top=26, bot=H-20, gap=13, maxc=Math.max(6,Math.floor((W/2-Rp-14)/6.3));
    const short=l=>{let t=l.txt.replace(', auto-renews','').replace(/ · /g,' ').replace('expired','exp').replace('rejected','REJ').replace('ORDER-','#').replace(/(\d+h)\d\d\b/,'$1');
      if(l.soft)t+=' ↻'; return t.length>maxc?t.slice(0,maxc-1)+'…':t;};
    secs.forEach(x=>{const L=x.sec==='PEOPLE'||x.sec==='ACCESS', T=x.sec==='PEOPLE'||x.sec==='WORKERS';
      h+='<text class="sl slp '+x.lv+'" x="'+(L?4:W-4)+'" y="'+(T?12:H-5)+'" text-anchor="'+(L?'start':'end')+'">'+x.t+'</text>';});
    [true,false].forEach(side=>{const colx=side?W/2+Rp+9:W/2-Rp-9;
      const Ls=labs.filter(l=>l.right===side).map(l=>Object.assign(l,{px:ox+l.x*k,py:oy+l.y*k})).sort((p,q)=>p.py-q.py);
      Ls.forEach(l=>l.ly=Math.max(top,l.py+3.5));
      for(let i=1;i<Ls.length;i++)if(Ls[i].ly<Ls[i-1].ly+gap)Ls[i].ly=Ls[i-1].ly+gap;
      const over=Ls.length?Ls[Ls.length-1].ly-bot:0; if(over>0)Ls.forEach(l=>l.ly=Math.max(top-6,l.ly-over));
      Ls.forEach(l=>{h+='<path class="ldr '+l.lv+'" d="M'+l.px.toFixed(1)+' '+l.py.toFixed(1)+'L'+(colx-(side?3:-3)).toFixed(1)+' '+(l.ly-3.5).toFixed(1)+'"/>'+
        '<text class="lb lbp '+l.lv+'" x="'+colx.toFixed(1)+'" y="'+l.ly.toFixed(1)+'" text-anchor="'+(side?'start':'end')+'"><title>'+esc(l.txt)+'</title>'+esc(short(l))+'</text>';});});
  }else{
  secs.forEach(x=>{h+='<text class="sl '+x.lv+'" x="'+x.px+'" y="'+x.py+'" text-anchor="'+x.an+'">'+x.t+'</text>';});
  // 2026-12-07 ui2: label collision pass. Per side, labels sorted by y keep >= 8.5 units apart; a moved label gets a leader line.
  [true,false].forEach(side=>{const Ls=labs.filter(l=>l.right===side).sort((p,q)=>p.ly-q.ly);
    for(let i=1;i<Ls.length;i++)if(Ls[i].ly<Ls[i-1].ly+8.5)Ls[i].ly=Ls[i-1].ly+8.5;
    const over=Ls.length?Ls[Ls.length-1].ly-204:0; if(over>0)Ls.forEach(l=>l.ly-=over);  // keep inside the box
    Ls.forEach(l=>{const moved=Math.abs(l.ly-2.2-l.y)>2.5;
      if(moved)h+='<path class="ldr '+l.lv+'" d="M'+l.x.toFixed(1)+' '+l.y.toFixed(1)+'L'+(l.lx-(side?1.5:-1.5)).toFixed(1)+' '+(l.ly-2.2).toFixed(1)+'"/>';
      h+='<text class="lb '+l.lv+'" x="'+l.lx.toFixed(1)+'" y="'+l.ly.toFixed(1)+'" text-anchor="'+(side?'start':'end')+'">'+esc(l.txt)+'</text>';});});
  }
  if(!hot.length)h+=nar?'<text class="clr clrp" x="'+(W/2)+'" y="'+(H/2+Rp*0.3).toFixed(1)+'">ALL CLEAR</text>'
    :'<text class="clr" x="100" y="'+(C+21)+'">ALL CLEAR</text><text class="clr2" x="100" y="'+(C+29)+'">nothing needs you</text>';
  svg.innerHTML=h;
  // dots light up as the sweep passes: delay = time until the sweep reaches the dot's angle (sweep phase read from its animation)
  try{const T=7000, an=sw.getAnimations&&sw.getAnimations()[0], ph=an&&an.currentTime!=null?(+an.currentTime%T):0;
    svg.querySelectorAll('.bp[data-th]').forEach(g=>{const x=((+g.dataset.th/360*T-ph)%T+T)%T;g.style.setProperty('--d',(x/1000).toFixed(2)+'s');});}catch(e){}
  // phones: amber/red items also as a tappable list under the radar (green dots carry no label there)
  const hl=items.filter(i=>i.lv!=='g').sort((p,q)=>q.u-p.u);
  $('hxRadList').innerHTML=nar&&hl.length?hl.map(it=>{const nv=it.nav.o?' data-rk="o" data-n="'+esc(it.nav.o)+'" data-h="'+esc(it.nav.h)+'"':it.nav.log?' data-rk="log" data-n="'+esc(it.nav.log)+'"':it.nav.login?' data-rk="login" data-n="'+esc(it.nav.login)+'"':' data-rk="go" data-n="'+esc(it.nav.go)+'"';
    return '<button type="button" class="hx-ri '+it.lv+'"'+nv+' title="'+esc(it.tip)+'"><i></i><span class="s">'+esc(it.sec.toLowerCase())+'</span><span class="t">'+esc(it.label)+'</span><span class="go">&rsaquo;</span></button>';}).join(''):'';
  const rd=$('hxRadar'); rd.classList.toggle('calm',!hot.length); rd.classList.toggle('hot',worst==='r');
  rd.setAttribute('aria-label','Attention radar: '+(hot.length?hot.length+' item(s) need you':'all clear'));
  $('hxRadS').textContent=(hot.length?hot.filter(i=>i.lv==='r').length+' now · '+hot.filter(i=>i.lv==='a').length+' soon':'all clear')+(soft.length?' · '+soft.length+' auto-renewing':'');
  const waits=items.filter(i=>i.wait!=null).sort((p,q)=>q.wait-p.wait);
  $('hxRadWait').innerHTML=waits.length?'longest wait: <b class="'+waits[0].lv+'">'+esc(waits[0].who)+' '+hxDurS(waits[0].wait)+'</b>':'longest wait: <b>nobody waiting</b>';
  hxGauges(); try{hxKV();}catch(e){}
}
/* key/value stats under the attention radar: whose orders run / wait, today per group, Teams asks,
   longest running worker, last ask. From the same /api/activity data (no new requests). */
function hxKV(){
  const a=HX.act, el=$('hxKV'); if(!a||!el)return;
  const ws=(a.workers||[]).filter(w=>w.kind==='order'), now=Date.now()/1000, today=nptDate(now);
  const fn=w=>firstName(personOf(w))||'?', grp=w=>/^TEAMS-/.test(w.name)?LANE_C:((typeof groupOf==='function'&&groupOf(personOf(w),w.where))||{}).short||'ME';
  const by=(list,key)=>{const m={};list.forEach(w=>{const k=key(w);m[k]=(m[k]||0)+1;});return Object.entries(m).sort((x,y)=>y[1]-x[1]);};
  const fmt=e=>e.length?e.map(([k,n])=>esc(k)+(n>1?' <b>'+n+'</b>':'')).join(', '):'<span class="hx-dim">none</span>';
  const run=ws.filter(w=>w.status==='working'||w.status==='starting'), wait=ws.filter(w=>w.status==='needs you');
  const live=ws.filter(w=>w.live), td=ws.filter(w=>w.t&&nptDate(w.t)===today), done=td.filter(w=>w.status==='done'||!w.live);
  const teams=ws.filter(w=>/^TEAMS-/.test(w.name)&&w.live);
  const longest=run.filter(w=>w.t).sort((x,y)=>x.t-y.t)[0];  // oldest start among running orders
  const last=ws.filter(w=>w.t).sort((x,y)=>y.t-x.t)[0];
  const busiest=by(td,fn)[0];
  // 4 compact tiles (number big, who in the tooltip, click = the list) + one line
  const tip=e=>e.length?e.map(([k,n])=>k+(n>1?' '+n:'')).join(', '):'';
  const tile=(n,label,go,cls,t)=>'<button type="button" class="hx-kt'+(cls?' '+cls:'')+'" data-go="'+go+'" title="'+esc(t||'')+'"><b>'+n+'</b><span>'+label+'</span></button>';
  const tiles=tile(run.length,'running','chats',run.length?'on':'',tip(by(run,fn)))+
    tile(wait.length,'need you','needs',wait.length?'warn':'',tip(by(wait,fn)))+
    tile(td.length,'today · '+done.length+' done','chats','',tip(by(td,grp)))+
    tile(teams.length,'Teams open','chats','',tip(by(teams,fn)));
  const line=[longest?'longest: '+esc(fn(longest))+' '+hxDurS(now-longest.t):'', last?'last ask: '+esc(fn(last))+' '+hxAgo(last.t)+' ago':'']
    .filter(Boolean).join(' · ');
  el.innerHTML='<div class="hx-kts">'+tiles+'</div>'+(line?'<div class="hx-kl">'+line+'</div>':'');
  el.querySelectorAll('[data-go]').forEach(b=>b.onclick=()=>{if(typeof go==='function')go(b.dataset.go);});
}
function hxGauges(){
  const ord=(HX.act&&HX.act.workers||[]).filter(w=>w.kind==='order');
  const today=ord.filter(w=>hxToday(w.t)).length, doneT=ord.filter(w=>w.status==='done'&&hxToday(w.t)).length;
  const st=hxOwnStale();
  $('hxGauges').innerHTML='<button type="button" class="btn sm ghost hx-today" data-go="chats" title="Orders started today ('+esc(TZ_LABEL)+') / finished">orders today <b>'+today+'</b> · done <b>'+doneT+'</b></button>'+
    (st.length?'<div class="hx-sbn" title="Logins on this '+HOST+' itself. The bots run on the '+esc((hxS()||{}).active||'?')+', so these do not matter until this '+HOST+' becomes active (a worker logs in again by itself).">'+HOST+' (standby): '+esc(st.join(', '))+' expired</div>':'');
}
/* ---------- htop ---------- */
function hxHtop(){
  const P=hxProcs(), S=hxS();
  const live=P.filter(p=>p.live), work=P.filter(p=>p.st==='work').length, wait=P.filter(p=>p.st==='wait').length;
  $('hxTop').innerHTML='Tasks: <b>'+P.length+'</b> listed, <b class="g">'+work+'</b> running, <b class="a">'+wait+'</b> waiting, <b>'+live.length+'</b> live &nbsp; '+
    'Load average: <b>'+esc(S&&S.load||'--')+'</b> &nbsp; Uptime: <b>'+hxDur(S&&S.up)+'</b>';
  const show=hxRecent();
  $('hxProcS').textContent=show.length+' most recent'+(show.filter(p=>p.ended).length?' · '+show.filter(p=>p.ended).length+' ended':'');
  if(!show.length){$('hxProcs').innerHTML='<div class="hx-empty">No workers in the last 24 h. Type <b>new</b> in the shell to start one.</div>';return;}
  if(narrow.matches){  // 2026-12-07 ui2: phones get one card per worker (title, person, state, time), no wide table
    $('hxProcs').innerHTML='<div class="hx-wcs">'+show.map(p=>'<button type="button" class="hx-wc '+p.st+(p.ended?' ended':'')+'" data-hxo="'+esc(p.name)+'" data-h="'+esc(p.host)+'" title="Open '+esc(p.name)+'">'+
      '<span class="t">'+esc(p.title||p.name)+'</span><span class="m"><span class="u">'+esc(userOf(p.who))+'</span><span class="stt">'+HX_W[p.st].toLowerCase()+'</span>'+
      '<span class="id">'+esc(p.name)+(p.host==='phone'&&!SINGLE?' · phone':'')+'</span><span class="ago">'+hxWhen(p)+'</span></span></button>').join('')+'</div>';
    return;}
  const bar=p=>{const age=Date.now()/1000-p.t, n=Math.max(0,Math.round(10*(1-Math.min(1,age/7200))));
    return '<span class="hx-bar bar">'+Array.from({length:10},(_,i)=>'<i class="'+(i<n?'on'+(i>=8?' r':i>=6?' y':''):'')+'"></i>').join('')+'</span>';};
  let h='<div class="hx-tr hd"><span></span><span>ID</span><span>USER</span><span class="grp-c">GRP</span><span class="h">HOST</span><span>STATE</span><span class="hint">COMMAND / HINT</span><span class="ago">LAST</span><span class="bar">ACT</span></div>';
  show.forEach(p=>{const g=typeof groupOf==='function'?groupOf(p.who,p.where):null;
    const hint=p.st==='work'&&p.hint?p.hint:(p.hint&&p.live?p.hint+' · ':'')+(p.title||'');
    h+='<div class="hx-tr '+p.st+(p.ended?' ended':'')+'" data-hxo="'+esc(p.name)+'" data-h="'+esc(p.host)+'" role="button" tabindex="0" title="Open '+esc(p.name)+(p.ask?': '+esc(p.ask):'')+'">'+
      '<span><i class="led"></i></span><span class="id">'+esc(p.name)+'</span><span class="u">'+esc(userOf(p.who))+'</span>'+
      '<span class="grp-c">'+(g?'<span class="grp">'+esc(g.short)+'</span>':'')+'</span><span class="h">'+(/^TEAMS-/.test(p.name)?(hxTeamsLocal()?'LOCAL':'REMOTE'):SINGLE?'LOCAL':p.host==='phone'?'PHONE':'LAPTOP')+'</span>'+
      '<span class="stt">'+HX_W[p.st]+'</span><span class="hint">'+esc(hint)+'</span><span class="ago" title="last activity '+esc(p.t?HX_DM.format(new Date(p.t*1000))+' '+nptTime(p.t)+' '+TZ_LABEL:'?')+'">'+hxWhen(p)+'</span>'+bar(p)+'</div>';});
  $('hxProcs').innerHTML=h;
}

/* ---------- event stream (2026-12-07: newest ~8 lines at once, no typewriter; a brand-new line fades in once) ---------- */
function hxEvents(a){
  const ev=[];
  (a.workers||[]).forEach(w=>{const st=hxSt(w), t=hxT(w), id=w.name+'@'+(w.host||'');if(!t)return;
    if(HX.wst[id]===st)return; HX.wst[id]=st;  // one line per state change, not per refresh
    const cls=st==='wait'?'wait':st==='done'?'done':st==='work'?'order':w.kind==='session'?'sess':'order';
    ev.push({k:'w|'+id+'|'+st+'|'+t,t,cls,tag:w.kind==='session'?'SESSION':'ORDER',
      m:w.name+' '+HX_W[st].toLowerCase()+(w.hint&&w.live?' ('+w.hint+')':'')+' · '+(w.kind==='session'&&!w.label?OWNER:personOf(w))+(w.ask||w.question?': '+shortTitle(w.ask?w:{ask:w.question}):'')+' @'+(w.host||HOST)});});
  (a.sessions||[]).forEach(x=>{if(!x.act)return;const id='s:'+x.name+'@'+x.host, st=x.working?'w':'i';if(HX.wst[id]===st)return;HX.wst[id]=st;
    ev.push({k:'s|'+x.name+'|'+x.host+'|'+x.act+'|'+x.working,t:x.act,cls:'sess',tag:'SESSION',m:x.name+' '+(x.working?'working':'idle')+(x.hint?' · '+x.hint:'')+' @'+x.host});});
  (a.instr||[]).forEach(x=>{const k=x.bot||x.name||'bot';ev.push({k:'i|'+x.t+'|'+x.text,t:x.t,cls:/reject|fail|error/i.test(x.text)?'err':'instr',tag:'BOT',m:botLabel(k)+': '+x.text});});
  (a.alerts||[]).forEach(x=>ev.push({k:'a|'+x.t+'|'+x.text,t:x.t,cls:'alert',tag:'ALARM',m:botLabel('alert-watcher')+': '+x.text}));
  (a.gchat||[]).forEach(x=>ev.push({k:'g|'+x.id+'|'+x.t,t:x.t,cls:'cc',tag:'CMD',m:botLabel('gchat-bridge')+': '+x.name+' <- '+(x.who||'')+': '+(x.ask||'')}));
  return ev;
}
function hxPush(list){
  const first=!HX.ev.size; let newest=null;
  list.forEach(e=>{if(HX.ev.has(e.k))return;HX.ev.set(e.k,e);if(!first&&(!newest||e.t>=newest.t))newest=e;});
  if(HX.ev.size>300)[...HX.ev.values()].sort((p,q)=>p.t-q.t).slice(0,HX.ev.size-300).forEach(e=>HX.ev.delete(e.k));
  if(newest)HX.fresh=newest.k;
  hxLog();
}
function hxLog(){
  const box=$('hxLog'); if(!box)return;
  const all=[...HX.ev.values()].sort((p,q)=>p.t-q.t), N=HX.logMore?120:8, show=all.slice(-N);
  const anim=HX.on&&!document.hidden&&!HXRM.matches;
  box.classList.toggle('cmp',!HX.logMore);
  box.innerHTML=show.map(e=>'<div class="hx-ln '+e.cls+(anim&&e.k===HX.fresh?' nw':'')+'" title="'+esc(e.m||'')+'"><span class="t">'+hxClock(e.t)+'</span> <span class="tg">['+esc(e.tag)+']</span> <span class="m">'+esc(e.m||'')+'</span></div>').join('')||
    '<div class="hx-dim">no events yet</div>';
  if(anim)HX.fresh=null;  // animate a new line once, never again on the next refresh
  box.scrollTop=box.scrollHeight;
  $('hxLogMore').textContent=HX.logMore?'show less':'show more';
  $('hxLogMore').hidden=all.length<=8&&!HX.logMore;
  $('hxLogN').textContent=HX.logMore?all.length+' lines':show.length+' of '+all.length;
}
$('hxLogMore').addEventListener('click',()=>{HX.logMore=!HX.logMore;hxLog();});
function hxSysEvents(){
  const S=hxS(); if(!S)return;
  const out=[], now=Math.floor(Date.now()/1000);
  if(SINGLE)HX.prevLease=S.active;
  if(HX.prevLease!==S.active){out.push({k:'L|'+S.active+'|'+now,t:now,cls:'sys',tag:'LEASE',m:(HX.prevLease?'handover '+HX.prevLease+' -> ':'')+'ACTIVE='+(S.active||'?')+' seq '+S.seq+' · last beat '+hxDur(S.beat)+' ago'});HX.prevLease=S.active;}
  const cur={}; HX_BOTS.forEach(b=>{cur[b[0]]=hxBot(b,S).c;});
  if(!HX.prevBots){const up=Object.values(cur).filter(c=>c==='run'||c==='remote').length;
    out.push({k:'B0|'+now,t:now,cls:'sys',tag:'BOTS',m:up+'/'+HX_BOTS.length+' bots online ('+Object.entries(cur).map(([k,v])=>botLabel(k)+':'+v).join(', ')+')'});}
  else Object.keys(cur).forEach(k=>{if(HX.prevBots[k]!==cur[k])out.push({k:'B|'+k+'|'+cur[k]+'|'+now,t:now,cls:cur[k]==='down'?'err':'sys',tag:'BOT',m:botLabel(k)+' ['+k+'] '+HX.prevBots[k]+' -> '+cur[k]});});
  HX.prevBots=cur;
  if(out.length)hxPush(out);
}

/* ---------- whose logins (2026-12-07 ui2) ----------
   The radar, the verdict pill and the logins panel show the ACTIVE host's logins: on the standby host they come from
   GET /api/groups?peer=1 (the other host's view through the existing cross-host ssh call; 60 s cache on both sides,
   fetched only while Home is shown, on the existing 30 s refresh). The standby host's own expired logins are a grey note. */
HX.pg=null; HX.pgAt=0;
function hxPeerOn(){const S=hxS();return !!(S&&S.active&&S.active!==HOST);}
function hxG(){return hxPeerOn()&&HX.pg&&!HX.pg.error&&HX.pg.groups?HX.pg:grpData;}
async function hxPeerGroups(){
  if(!hxPeerOn()){HX.pg=null;return;}
  if(HX.pgBusy||(HX.pg&&Date.now()-HX.pgAt<60000))return;
  HX.pgBusy=true; HX.pgAt=Date.now();
  try{const r=await fetch(api('/api/groups?peer=1'),{headers:{'X-Dash':'1'}});HX.pg=await r.json();}catch(e){HX.pg={error:''+e};}
  HX.pgBusy=false;
  if(HX.on){hxRadar();hxTag();hxAccess();}
}
function hxOwnStale(){  // this (standby) host's own expired AWS logins, for the grey note
  if(!hxPeerOn()||hxG()===grpData||!grpData)return [];
  const a=((grpData.groups||[])[0]||{}).access||{};
  return (a.aws||[]).filter(x=>!hxAwsOk(x)).map(x=>x.key||x.login);
}
/* open the page that shows a login, with its row highlighted (Groups > Access) */
function hxOpenLogin(key){
  const g=(grpData&&grpData.groups||[])[0];
  if(g){grpSel=g.id;grpTab='access';}
  go('groups');
  const hl=()=>{const el=document.querySelector('#grpView [data-login="'+CSS.escape(key)+'"]');if(!el)return false;
    document.querySelectorAll('#grpView .hl').forEach(x=>x.classList.remove('hl'));
    el.classList.add('hl');el.scrollIntoView({block:'center',behavior:HXRM.matches?'auto':'smooth'});return true;};
  let n=0; const t=setInterval(()=>{if(hl()||++n>20)clearInterval(t);},150);
}

/* ---------- access ---------- */
/* 2026-12-10: a connector marked Not needed or never set up is grey text, never FAIL / down */
function hxConnQ(c){return c&&c.status==='not_needed'?'not needed':c&&c.status==='not_set_up'?'not set up':'';}
function hxAccess(){
  if(!grpData||!grpData.connections){return;}
  const row=(s,cls,n,v)=>'<div class="hx-ac"><span class="s '+cls+'">['+s+']</span><span class="n">'+esc(n)+'</span><span class="v">'+v+'</span></div>';
  let h='';
  grpData.connections.forEach(c=>{
    const q=hxConnQ(c); if(q){if(c.id!=='teams')h+=row(q==='not needed'?' -- ':' .. ','na',c.id==='gchat'?'google-chat':c.id,'<small>'+esc(q)+'</small>');return;}
    if(c.id==='gchat')h+=row(c.connected?' OK ':'FAIL',c.connected?'ok':'bad','google-chat',esc(c.account||'')+(c.last_refresh_ago?' <small>· renewed '+esc(c.last_refresh_ago)+'</small>':''));
    else if(c.id==='teams'){}  // 2026-12-07: not built yet, not shown
    else h+=row(c.connected?' OK ':'FAIL',c.connected?'ok':'bad',c.id,'<small>'+esc(c.state||'')+'</small>');});
  const GG=hxG()||grpData, g=(GG.groups||[])[0], A=g&&g.access||{};
  if(A.claude){const u=(A.claude.accounts||[]).find(x=>x.slot===A.claude.used)||{};
    h+='<div class="hx-acsep"></div>'+row(u.live?' OK ':'FAIL',u.live?'ok':'bad','claude','acct '+esc(A.claude.used||'?')+' · '+esc(u.login||'?')+' <small>(order '+esc((A.claude.order||[]).join(' > '))+')</small>');}
  if(A.aws&&A.aws.length){h+='<div class="hx-acsep"></div>';
    A.aws.forEach(x=>{const ok=hxAwsOk(x), l=hxAwsLeft(x);
      h+=row(x.rejected?'REJCT':ok?'VALID':'EXPRD',ok?'ok':x.rejected?'bad':'warn','aws-sso',esc(x.org)+' <small>('+esc(x.login)+(ok?' · '+hxDurS(l)+' left':'')+')</small>');});}
  if(A.github)h+='<div class="hx-acsep"></div>'+A.github.map(x=>row(x.active?' ON ':' -- ',x.active?'ok':'na','github',esc(x.name)+(x.active?' <small>(active)</small>':''))).join('');
  if(A.gcloud)h+=row(' ON ','ok','gcloud',esc(A.gcloud));
  $('hxAcc').innerHTML=h;
  const ok=(A.aws||[]).filter(hxAwsOk).length;
  $('hxAccS').textContent='sso '+ok+'/'+(A.aws||[]).length+' valid · '+(GG===grpData?HOST:(hxS()||{}).active);
  $('hxAccS').title='logins of the '+(GG===grpData?HOST:(hxS()||{}).active+' (active computer)')+' · read '+(GG.built_local||'');
}

/* ---------- code rain (canvas, ~20 fps desktop / 12 phone, DPR 1) ---------- */
function hxLight(){return document.documentElement.classList.contains('th-light');}  // light Home = no rain
const HX_GL='アイウエオカキクケコサシスセソタチツテトナニヌネノ'+'01234'+'56789'+'ABCDEF<>/{}$#=+*';
function hxRainInit(){
  const c=$('hxRain'), w=c.clientWidth||innerWidth, h=c.clientHeight||innerHeight;
  c.width=w; c.height=h;  // devicePixelRatio deliberately 1: soft glyphs, cheap
  const fs=narrow.matches?13:15, cols=Math.ceil(w/fs);
  HX.drops=Array.from({length:cols},()=>({y:Math.random()*-h/fs,v:0.35+Math.random()*0.65,w:null,i:0}));
  HX.fs=fs; const x=c.getContext('2d'); x.fillStyle='#03060b'; x.fillRect(0,0,w,h);
}
function hxRainFrame(ts){
  HX.raf=requestAnimationFrame(hxRainFrame);
  const fps=narrow.matches?8:20; if(ts-HX.last<1000/fps)return; HX.last=ts;
  hxPackets(ts);
  if(narrow.matches||hxLight())return;  // 2026-12-07 ui2: no code rain on phones (battery, clutter); none in light
  const c=$('hxRain'), x=c.getContext('2d'), fs=HX.fs, H=c.height;
  if(!HX.drops||c.width!==c.clientWidth||c.height!==c.clientHeight){hxRainInit();return;}
  x.fillStyle='rgba(3,6,11,0.13)'; x.fillRect(0,0,c.width,H);
  x.font=fs+'px ui-monospace,Menlo,Consolas,monospace';
  HX.drops.forEach((d,i)=>{
    if(d.y<0){d.y+=d.v;return;}
    let ch;
    if(d.w){ch=d.w[d.i++]||' ';if(d.i>=d.w.length)d.w=null;}else ch=HX_GL[(Math.random()*HX_GL.length)|0];
    const y=d.y*fs;
    x.fillStyle=d.w?'#8b8cff':(Math.random()<0.04?'#eafff6':'#1fbf8a'); x.fillText(ch,i*fs,y);
    d.y+=d.v;
    if(y>H&&Math.random()>0.975){d.y=0;d.i=0;d.w=HX.words.length&&Math.random()<0.18?HX.words[(Math.random()*HX.words.length)|0]:null;}
  });
}
function hxAnim(run){
  cancelAnimationFrame(HX.raf); HX.raf=0;
  if(run&&!HXRM.matches){if(!HX.drops&&!narrow.matches&&!hxLight())hxRainInit();if(!narrow.matches||(HX.pk||[]).length)HX.raf=requestAnimationFrame(hxRainFrame);}
  clearInterval(HX.clk); HX.clk=0;
  if(run)HX.clk=setInterval(()=>{hxHero();},1000);
}

/* ---------- shell (client-side navigation only; nothing runs on a computer) ---------- */
const HX_CMDS={
  help:'list commands', status:'lease, bots, workers', ps:'workers (like htop)', open:'open <ORDER-id|session>: open that chat',
  needs:'what waits on you', chats:'chat list', home:'this screen', bots:'Settings > Bots', groups:'Settings > Groups', conn:'Settings > Connections',
  lease:'Settings > Active computer', logs:'logs [service]', new:'new [text]: New task page (pre-filled, not started)', sso:'AWS SSO sessions',
  whoami:'accounts in use', theme:'cycle theme (Light = light Home; Dimmed/Neon = dark Home)', date:'your local time', clear:'clear this screen'};
function hxOut(html,cls){const o=$('hxOut'), d=document.createElement('div');if(cls)d.className=cls;d.innerHTML=html;o.appendChild(d);
  while(o.children.length>200)o.firstChild.remove();o.scrollTop=o.scrollHeight;}
function hxFind(q){
  q=(q||'').trim().toLowerCase(); if(!q)return null;
  const all=hxProcs();
  return all.find(p=>p.name.toLowerCase()===q)||all.find(p=>p.name.toLowerCase()==='order-'+q)||all.find(p=>p.name.toLowerCase().includes(q))||null;
}
function hxRun(line){
  const raw=line.trim(); if(!raw)return;
  HX.hist.push(raw); HX.hi=HX.hist.length;
  hxOut('<span class="p">you@command-center:~$</span> '+esc(raw));
  const [cmd,...rest]=raw.split(/\s+/), arg=rest.join(' '), c=cmd.toLowerCase();
  const S=hxS(), P=hxProcs();
  switch(c){
    case 'help':case '?':
      hxOut(Object.entries(HX_CMDS).map(([k,v])=>'  <span class="c">'+k.padEnd(8)+'</span> '+esc(v)).join('\n')+'\n<span class="p">  Tab completes, ↑/↓ history. Navigation only: no command runs on any computer.</span>');break;
    case 'status':{
      const bots=S?HX_BOTS.map(b=>[b[0],hxBot(b,S)]):[];
      hxOut('<span class="ok">lease</span>   ACTIVE='+esc((S&&S.active||'?').toUpperCase())+' seq '+esc(S&&S.seq)+' · beat '+hxDur(S&&S.beat)+' ago (failover '+(S?S.failover:'-')+' s)\n'+
        '<span class="ok">host</span>    '+HOST+' up '+hxDur(S&&S.up)+' · load '+esc(S&&S.load||'-')+'\n'+
        '<span class="ok">bots</span>    '+bots.map(([n,s])=>'<span class="'+(s.c==='down'?'e':s.c==='run'||s.c==='remote'?'ok':'p')+'">'+n+'</span>').join(' ')+'\n'+
        '<span class="ok">workers</span> '+P.filter(p=>p.st==='work').length+' running, '+P.filter(p=>p.st==='wait').length+' waiting, '+P.filter(p=>p.live).length+' live');break;}
    case 'ps':case 'top':case 'htop':case 'ls':
      hxOut(P.length?P.slice(0,15).map(p=>'  <a data-hxo="'+esc(p.name)+'" data-h="'+esc(p.host)+'">'+esc(p.name.padEnd(12))+'</a> '+
        '<span class="'+(p.st==='work'?'ok':p.st==='wait'?'a':'p')+'">'+HX_W[p.st].padEnd(8)+'</span> '+esc(userOf(p.who).padEnd(8))+' '+(p.host||'').padEnd(7)+' '+hxAgo(p.t).padStart(4)).join('\n'):'<span class="p">no workers</span>');break;
    case 'open':case 'cd':case 'attach':{
      const p=hxFind(arg); if(!p){hxOut('open: no such chat: '+esc(arg||'(empty)')+'. Try <span class="c">ps</span>.','e');break;}
      hxOut('<span class="ok">opening '+esc(p.name)+' on '+esc(p.host||HOST)+'...</span>'); setTimeout(()=>chatOpen(p.name,p.host),250);break;}
    case 'needs':case 'chats':case 'home':case 'bots':case 'groups':case 'conn':case 'lease':case 'settings':case 'replies':
      hxOut('<span class="ok">-> '+c+'</span>'); if(c!=='home')setTimeout(()=>go(c),200);break;
    case 'logs':hxOut('<span class="ok">-> logs'+(arg?' '+esc(arg):'')+'</span>');setTimeout(()=>{go('logs');if(arg)loadLog(arg);},200);break;
    case 'new':hxOut('<span class="ok">-> new task'+(arg?' (pre-filled; press Start yourself)':'')+'</span>');setTimeout(()=>{go('new');if(arg){$('ntText').value=arg;$('ntText').oninput();}},200);break;
    case 'sso':case 'aws':{const GG=hxG(), A=GG&&GG.groups&&GG.groups[0]&&GG.groups[0].access;
      hxOut(A&&A.aws?A.aws.map(x=>'  '+(hxAwsOk(x)?'<span class="ok">VALID  </span>':x.rejected?'<span class="a">REJECTD</span>':'<span class="a">EXPIRED</span>')+' '+esc(x.login.padEnd(8))+' '+esc(x.org)+(hxAwsOk(x)?' ('+hxDurS(hxAwsLeft(x))+' left)':'')).join('\n'):'<span class="p">not loaded yet</span>');break;}
    case 'whoami':{const g=grpData&&grpData.groups&&grpData.groups[0], A=g&&g.access||{}, gc=grpData&&grpData.connections.find(x=>x.id==='gchat');
      const u=A.claude?(A.claude.accounts||[]).find(x=>x.slot===A.claude.used)||{}:{};
      hxOut(esc(OWNER)+' · viewing from '+HOST+'\n  claude  acct '+esc(A.claude?A.claude.used:'?')+' '+esc(u.login||'')+'\n  chat    '+esc(gc?gc.account:'?')+'\n  github  '+esc((A.github||[]).filter(x=>x.active).map(x=>x.name).join(', ')||'?'));break;}
    case 'theme':$('themeBtn').click();hxOut('<span class="p">theme: '+esc(theme||'auto')+' (Home: '+(hxLight()?'light':'dark')+')</span>');break;
    case 'date':case 'time':hxOut(HX_D.format(new Date())+' '+hxClock()+' '+TZ_LABEL);break;
    case 'clear':case 'cls':$('hxOut').innerHTML='';break;
    case 'sudo':hxOut('you are not in the sudoers file. This incident will be reported. (navigation only)','a');break;
    case 'rm':case 'kill':case 'pkill':case 'shutdown':case 'reboot':hxOut(esc(c)+': refused. This shell only navigates; use the buttons in Settings.','e');break;
    case 'exit':case 'logout':hxOut('<span class="ok">-> chats</span>');setTimeout(()=>go('chats'),200);break;
    default:hxOut(esc(c)+': command not found. Type <span class="c">help</span>.','e');
  }
}
$('hxCli').addEventListener('submit',e=>{e.preventDefault();const i=$('hxCmd');hxRun(i.value);i.value='';});
$('hxCmd').addEventListener('keydown',e=>{const i=e.target;
  if(e.key==='ArrowUp'){if(HX.hi>0){HX.hi--;i.value=HX.hist[HX.hi]||'';}e.preventDefault();}
  else if(e.key==='ArrowDown'){if(HX.hi<HX.hist.length){HX.hi++;i.value=HX.hist[HX.hi]||'';}e.preventDefault();}
  else if(e.key==='Tab'){e.preventDefault();const v=i.value, m=/^(\S*)(?:\s+(\S*))?$/.exec(v);if(!m)return;
    if(m[2]===undefined){const hit=Object.keys(HX_CMDS).filter(k=>k.startsWith(m[1].toLowerCase()));if(hit.length===1)i.value=hit[0]+' ';else if(hit.length)hxOut('<span class="p">'+hit.join('  ')+'</span>');}
    else{const hit=hxProcs().map(p=>p.name).filter(n=>n.toLowerCase().startsWith(m[2].toLowerCase()));if(hit.length===1)i.value=m[1]+' '+hit[0];else if(hit.length)hxOut('<span class="p">'+hit.join('  ')+'</span>');}}});
$('hxOut').addEventListener('click',()=>{});
document.querySelector('.hx').addEventListener('click',e=>{
  const o=e.target.closest('[data-hxo]'); if(o){e.preventDefault();chatOpen(o.dataset.hxo,o.dataset.h||'');return;}
  const rb=e.target.closest('#hxRadSvg .bp[data-rk],.hx-ri[data-rk]');
  if(rb){const k=rb.dataset.rk,n=rb.dataset.n;if(k==='o')chatOpen(n,rb.dataset.h||'');else if(k==='log'){go('logs');loadLog(n);}else if(k==='login')hxOpenLogin(n);else go(n);return;}
  const n=e.target.closest('#hxTopo .nd[data-k]'); if(n){const k=n.dataset.k;if(k==='o')chatOpen(n.dataset.n,n.dataset.h||'');else go(k);return;}
  if(e.target.closest('.hx-term')&&!e.target.closest('a,button')&&!getSelection().toString())$('hxCmd').focus();
});
document.querySelector('.hx').addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ')&&e.target.matches('.hx-tr[data-hxo],[role=button][data-go],#hxRadSvg .bp')){e.preventDefault();e.target.click();}});
document.addEventListener('keydown',e=>{if(!HX.on||e.key!=='/'||/INPUT|TEXTAREA|SELECT/.test((document.activeElement||{}).tagName||''))return;e.preventDefault();$('hxCmd').focus();});

$('hxVerdict').addEventListener('click',()=>{const n=$('hxVerdict').dataset.nav;
  if(!n){document.querySelector('.hx-rad').scrollIntoView({behavior:HXRM.matches?'auto':'smooth',block:'start'});return;}
  if(n==='needs')return go('needs');
  try{const x=JSON.parse(n);if(x.o)return chatOpen(x.o,x.h||'');if(x.log){go('logs');return loadLog(x.log);}if(x.login)return hxOpenLogin(x.login);if(x.go)return go(x.go);}catch(e){}
  document.querySelector('.hx-rad').scrollIntoView({block:'start'});});
/* ---------- shell panel: collapsed by default on phones, tap to open (2026-12-07 ui2) ---------- */
HX.termOpen=null;
function hxTermSet(open){HX.termOpen=open;$('hxTerm').classList.toggle('closed',!open);$('hxTermT').setAttribute('aria-expanded',String(open));
  $('hxTermT').textContent=open?'hide':'open shell';}
function hxTermInit(){if(HX.termOpen===null||HX.termUser!==true)hxTermSet(!narrow.matches);}
$('hxTermT').addEventListener('click',e=>{e.stopPropagation();HX.termUser=true;hxTermSet(!HX.termOpen);if(HX.termOpen&&!narrow.matches)$('hxCmd').focus();});
document.querySelector('#hxTerm .hx-ph').addEventListener('click',e=>{if(e.target.closest('button'))return;if(!HX.termOpen){HX.termUser=true;hxTermSet(true);}});
hxTermInit();

/* ---------- hooks called from ui.py ---------- */
function hxRender(){if(!HX.on)return;hxHero();hxTag();hxAlert();hxTopo();hxRadar();hxHtop();hxAccess();
  $('hxFoot').textContent='data: /api/status + /api/activity every 30 s, /api/groups cached · read '+new Date().toLocaleTimeString([],{hour:'2-digit',minute:'2-digit',second:'2-digit'})+' · nothing on this screen is simulated';}
function homeStatus(d){HX.st=d;HX.stAt=Date.now();hxSysEvents();if(HX.on){hxHero();hxTag();hxTopo();hxRadar();hxHtop();hxPeerGroups();}}
function homeActivity(d){HX.act=d;HX.words=hxProcs().map(p=>p.name).concat((d.alerts||[]).map(a=>(a.text||'').split(' ')[0])).filter(Boolean).slice(0,20);
  hxPush(hxEvents(d));if(HX.on)hxRender();}
function homeGroups(){if(HX.on){hxAccess();hxTopo();hxRadar();hxTag();}}
let hxResizeT=0;
addEventListener('resize',()=>{if(!HX.on)return;clearTimeout(hxResizeT);hxResizeT=setTimeout(()=>{hxTopo();hxRadar();hxHtop();hxTermInit();if(HX.drops&&!narrow.matches)hxRainInit();hxAnim(document.visibilityState==='visible');},200);});
function homeVis(on){
  const was=HX.on; HX.on=on;
  if(on){if(!was){HX.sw0=performance.now();hxType();if(!$('hxOut').children.length)hxOut('<span class="ok">command-center</span> shell on '+HOST+' · type <span class="c">help</span> (navigation only)');
      if(typeof loadGroups==='function')loadGroups();  // cached 60 s: at most one call
      hxRender();hxPeerGroups();}
    hxAnim(document.visibilityState==='visible');}
  else if(was)hxAnim(false);
}
document.addEventListener('visibilitychange',()=>{if(HX.on)hxAnim(document.visibilityState==='visible');});
HXRM.addEventListener&&HXRM.addEventListener('change',()=>{if(HX.on)hxAnim(document.visibilityState==='visible');});
"""

# ===== Home light theme =====
# Home follows the theme button: Light (or Auto by day) = the "light terminal" below; Dimmed / Neon / Auto at night = the
# dark command center exactly as before (themes.thEff maps them to neon on Home). Every rule here is scoped to
# :root.th-light, so the dark Home is byte-for-byte the same CSS as before. Text colours are WCAG AA (>= 4.5:1) on the
# paper background and on white panels; status fills (--hx-*f) are brighter so green / amber / red stay distinct.
# No glow, no code rain (canvas hidden + not drawn), no scanlines; the radar sweep stays, faint (multiply instead of screen).
_LIGHT = r"""
LT .hx{--hx-bg:#f5f3ec;--hx-p:#ffffff;--hx-b:rgba(8,116,79,.22);--hx-line:rgba(8,116,79,.22);--hx-t:#1c2a27;--hx-d:#566661;--hx-g:#08744f;
  --hx-c:#0a6680;--hx-i:#4a44c2;--hx-a:#8a5800;--hx-r:#b3213f;--hx-m:#9c2490;--hx-gf:#16a06c;--hx-cf:#1491b5;--hx-af:#e09a00;--hx-rf:#d7324f;
  background:var(--hx-bg);color:var(--hx-t);color-scheme:light}
LT body[data-sec=home] .rail{background:#eceae2;border-right-color:#d9d6cc}
LT body[data-sec=home] .rail .rb{color:#566661}
LT body[data-sec=home] .rail .rb.on,LT body[data-sec=home] .rail .rb:hover{color:#08744f;background:rgba(8,116,79,.09)}
LT body[data-sec=home] .rlogo{box-shadow:0 0 0 2px rgba(8,116,79,.35)}
LT .hx-rain{display:none!important}
LT .hx-beatdot,LT .hx-hchip.ok .hx-beatdot{animation:none!important;box-shadow:none!important}
/* alert */
LT .hx-alert{border-color:rgba(179,33,63,.55);background:linear-gradient(90deg,#fbe3e8,#fdf3f5);box-shadow:none;animation:none}
LT .hx-al-b{color:var(--hx-r)}LT .hx-al-b b{background:var(--hx-rf);color:#fff}
LT .hx-siren{background:var(--hx-rf);box-shadow:none}
LT .hx-tick-in a{color:#6d1426}LT .hx-tick-in a b{color:#4a0d1a}
LT .hx-btn{background:rgba(8,116,79,.07)}LT .hx-btn.red{border-color:rgba(179,33,63,.6);background:#fbe3e8;color:var(--hx-r)}
LT .hx-btn:hover{filter:brightness(.95)}
/* panels */
LT .hx-p{box-shadow:0 1px 2px rgba(40,50,45,.07),0 6px 18px -14px rgba(40,50,45,.25)}
LT .hx-p::before{opacity:.5}
LT .hx-ph{color:var(--hx-t)!important}
LT .hx-ph i{background:#cfd6d3}LT .hx-ph i:first-child{background:#ec6a5e}LT .hx-ph i:nth-child(2){background:#e0a92a}LT .hx-ph i:nth-child(3){background:#3fae50}
/* topology */
LT #hxTopo .eg.on{stroke:rgba(8,116,79,.45)}
LT #hxTopo .eg.busy{stroke:rgba(8,116,79,.9);filter:none}
LT #hxTopo .eg.rm{stroke:rgba(10,102,128,.55)}
LT #hxTopo .eg.wt{stroke:rgba(160,100,0,.7)}
LT #hxTopo .eg.idle{stroke:rgba(86,102,97,.35)}
LT #hxTopo .eg.down{stroke:rgba(179,33,63,.6)}
LT #hxTopo .eg.off{stroke:rgba(86,102,97,.3)}
LT #hxTopo .eg.rt{stroke:rgba(160,100,0,.6)}
LT #hxTopo .pk{fill:var(--hx-gf);filter:none}LT #hxTopo .pk.c{fill:var(--hx-cf);filter:none}LT #hxTopo .pk.a{fill:var(--hx-af);filter:none}
LT #hxTopo .nd rect{fill:#ffffff;stroke:rgba(86,102,97,.5)}
LT #hxTopo .nd text{fill:var(--hx-t)}LT #hxTopo .nd text.s{fill:var(--hx-d)}LT #hxTopo .nd .led{fill:#8a9894}
LT #hxTopo .nd.run rect{stroke:var(--hx-gf)}LT #hxTopo .nd.run .led{fill:var(--hx-gf)}
LT #hxTopo .nd.remote rect{stroke:var(--hx-cf)}LT #hxTopo .nd.remote .led{fill:var(--hx-cf)}
LT #hxTopo .nd.wait rect{stroke:var(--hx-af)}LT #hxTopo .nd.wait .led{fill:var(--hx-af)}
LT #hxTopo .nd.down rect{stroke:var(--hx-rf)}LT #hxTopo .nd.down .led{fill:var(--hx-rf)}LT #hxTopo .nd.down text{fill:var(--hx-r)}
LT #hxTopo .nd.off text{fill:var(--hx-d)}
LT #hxTopo .elb{fill:#6b4500;stroke:#ffffff}
LT #hxTopo .nd.shared rect{stroke:#c77d00;fill:#fffaf0;filter:none}LT #hxTopo .nd.shared text.s{fill:#6b4500}
LT #hxTopo .nd.hub rect{fill:#f1f0ff;stroke:rgba(74,68,194,.8)}LT #hxTopo .nd.hub text{fill:#2e2a8a}
LT #hxTopo .nd.act rect{filter:none}
LT #hxTopo .nd[data-k]:hover rect{fill:#eaf5ef}
LT #hxTopo .ln.work rect{fill:rgba(8,140,80,.05);stroke:rgba(8,116,79,.35)}
LT #hxTopo .ln.client rect{fill:rgba(200,130,0,.06);stroke:rgba(160,100,0,.4)}
LT #hxTopo .ln.core rect{fill:rgba(86,102,97,.04);stroke:rgba(86,102,97,.35)}
LT #hxTopo .ln.ctl rect{fill:rgba(74,68,194,.05);stroke:rgba(74,68,194,.45)}
LT #hxTopo .ln.work .lnl{fill:#08744f}LT #hxTopo .ln.client .lnl{fill:#8a5800}LT #hxTopo .ln.core .lnl{fill:#566661}LT #hxTopo .ln.ctl .lnl{fill:#4a44c2}
LT #hxTopo .col{fill:var(--hx-d)}
LT .hx-legend .run::before{background:var(--hx-gf)}LT .hx-legend .remote::before{background:var(--hx-cf)}LT .hx-legend .wait::before{background:var(--hx-af)}
LT .hx-legend .idle::before{background:#8a9894}LT .hx-legend .down::before{background:var(--hx-rf)}
/* attention radar: sweep stays, faint */
LT .rd-sweep{--sw:8,116,79;mix-blend-mode:multiply;filter:none;
  background:conic-gradient(from 0deg,transparent 0deg 300deg,rgba(var(--sw),.01) 305deg,rgba(var(--sw),.05) 335deg,rgba(var(--sw),.14) 360deg)}
LT .rd-sweep::after{background:linear-gradient(to top,rgba(var(--sw),.08),rgba(var(--sw),.5));box-shadow:none}
LT .hx-radar.hot .rd-sweep{--sw:179,33,63}
LT #hxRadSvg .bp circle.d{animation-name:hxblipL}
@keyframes hxblipL{0%{transform:scale(1.7)}10%{transform:scale(1.15)}22%,100%{transform:none}}
LT #hxRadSvg .rg{stroke:rgba(8,116,79,.22)}LT #hxRadSvg .rg.o{stroke:rgba(8,116,79,.45)}LT #hxRadSvg .rx{stroke:rgba(8,116,79,.22)}
LT #hxRadSvg .bg{fill:#fbfcfa}
LT #hxRadSvg .core{fill:rgba(8,116,79,.1);stroke:rgba(8,116,79,.45)}
LT #hxRadSvg .core.a{fill:rgba(224,154,0,.14);stroke:rgba(160,100,0,.6)}LT #hxRadSvg .core.r{fill:rgba(215,50,79,.12);stroke:rgba(179,33,63,.7)}
LT #hxRadSvg .sl{fill:var(--hx-d)}LT #hxRadSvg .sl.a{fill:var(--hx-a)}LT #hxRadSvg .sl.r{fill:var(--hx-r)}
LT #hxRadSvg .clr{fill:var(--hx-g);filter:none}LT #hxRadSvg .clr2{fill:var(--hx-d)}
LT #hxRadSvg .bp circle.d{stroke:#ffffff}
LT #hxRadSvg .bp.g circle.d{fill:var(--hx-gf)}LT #hxRadSvg .bp.a circle.d{fill:var(--hx-af)}LT #hxRadSvg .bp.r circle.d{fill:var(--hx-rf)}
LT #hxRadSvg .bp text{fill:var(--hx-t);stroke:#ffffff}LT #hxRadSvg .bp.g text{fill:var(--hx-d)}LT #hxRadSvg .bp.r text{fill:var(--hx-r)}
LT #hxRadSvg .bp.r circle.p{stroke:var(--hx-rf)}
LT #hxRadSvg .bp:hover circle.d,LT #hxRadSvg .bp:focus circle.d{stroke:var(--hx-t)}
LT #hxRadSvg text.lb{fill:var(--hx-t);stroke:#ffffff}
LT #hxRadSvg text.lb.g,LT #hxRadSvg text.lb.m{fill:var(--hx-d)}LT #hxRadSvg text.lb.a{fill:var(--hx-a)}LT #hxRadSvg text.lb.r{fill:var(--hx-r)}
LT #hxRadSvg text.lbp{stroke:#ffffff}LT #hxRadSvg text.lbp.g,LT #hxRadSvg text.lbp.m{fill:var(--hx-d)}
LT #hxRadSvg .ldr{stroke:rgba(28,42,39,.35)}LT #hxRadSvg .ldr.g,LT #hxRadSvg .ldr.m{stroke:rgba(86,102,97,.4)}
LT #hxRadSvg .ldr.r{stroke:rgba(179,33,63,.55)}LT #hxRadSvg .ldr.a{stroke:rgba(160,100,0,.55)}
LT #hxRadSvg .bp.soft circle.d{fill:#4f9c8a}LT #hxRadSvg .bp.y circle.d{fill:#b8a200}LT #hxRadSvg text.lb.y{fill:#6e6200}LT #hxRadSvg .ldr.y{stroke:rgba(140,125,0,.5)}
LT .hx-ri.y{border-color:rgba(140,125,0,.5)}LT .hx-ri.y i{background:#b8a200}
LT .hx-verdict.soft{border-color:rgba(140,125,0,.55);background:#fbf8dc;color:#5e5400}
LT .hx-kt.warn{border-color:var(--hx-af)}LT .hx-kt.warn b{color:var(--hx-a)}
LT .gg{background:rgba(8,116,79,.04);border-color:rgba(8,116,79,.15)}
LT .gg .tr{stroke:rgba(86,102,97,.2)}LT .gg .vl{filter:none}LT .gg text{fill:var(--hx-t)}
/* htop */
LT .hx-tr{border-bottom-color:rgba(8,116,79,.1)}
LT .hx-tr.hd{background:#dcebe4;color:#12332a}
LT .hx-tr:not(.hd):hover{background:rgba(8,116,79,.06)}
LT .hx-tr .id{color:var(--hx-t)}
LT .hx-tr .grp{color:#08744f;border-color:rgba(8,116,79,.5)}
LT .hx-tr .led{background:#8a9894}
LT .hx-tr.work .led{background:var(--hx-gf);box-shadow:none}LT .hx-tr.work{background:linear-gradient(90deg,rgba(8,116,79,.07),transparent 60%)}
LT .hx-tr.wait .led{background:var(--hx-af);box-shadow:none}LT .hx-tr.wait{background:linear-gradient(90deg,rgba(224,154,0,.12),transparent 60%)}
LT .hx-tr.ready .led{background:var(--hx-cf)}
LT .hx-tr.done .stt,LT .hx-wc.done .stt{color:#1f6b51}LT .hx-tr.exit .stt,LT .hx-wc.exit .stt{color:#5d6b70}
LT .hx-tr.done,LT .hx-tr.exit{opacity:.8}LT .hx-tr.ended{opacity:.7}LT .hx-wc.ended{opacity:.78}  /* faded rows stay readable on paper */
LT .hx-bar i{background:rgba(86,102,97,.18)}LT .hx-bar i.on{background:var(--hx-gf)}LT .hx-bar i.on.y{background:var(--hx-af)}LT .hx-bar i.on.r{background:var(--hx-rf)}
/* log, logins, shell */
LT .hx-logb,LT .hx-out{scrollbar-color:#b9cbc4 transparent}
LT .hx-ln .t{color:#5f6e6a}
LT .hx-ln.instr .tg{color:#08744f}LT .hx-ln.dtf .tg{color:#8a5800}LT .hx-ln.sess .tg{color:#0a5f8f}LT .hx-ln.err .m{color:#8f1a33}
@keyframes hxnewL{0%{opacity:0;transform:translateY(5px);background:rgba(8,116,79,.14)}25%{opacity:1;transform:none}100%{background:transparent}}
LT .hx-ln.nw{animation-name:hxnewL}
LT .hx-logft{border-top-color:rgba(8,116,79,.12)}LT .hx-logft a:hover{color:var(--hx-t)}
LT .hx-acsep{background:rgba(8,116,79,.12)}
LT .hx-cli input{color:var(--hx-t)}LT .hx-cli input::placeholder{color:#8a9894}
LT .hx-foot{color:var(--hx-d)}
/* navbar */
LT .hx-nav{background:rgba(250,249,245,.97);border-bottom-color:rgba(8,116,79,.25);box-shadow:0 1px 3px rgba(40,50,45,.06)}
LT .hx-nb svg.mk{filter:none}
LT .hx-nw b{color:var(--hx-t)}LT .hx-nw small{color:var(--hx-d)}
LT .hx-hchip{border-color:rgba(8,116,79,.5);background:#e8f4ee;color:#0f3d2e}
LT .hx-hchip b{color:#0b3326}LT .hx-hchip .bt{color:#2f5f50}
LT .hx-hchip.warn{border-color:var(--hx-af);background:#fdf3dc}LT .hx-hchip.warn b,LT .hx-hchip.warn .bt{color:#6b4500}
LT .hx-hchip.bad{border-color:var(--hx-rf);background:#fde6ea;box-shadow:none}LT .hx-hchip.bad b,LT .hx-hchip.bad .bt{color:#8f1a33}
LT .hx-verdict{border-color:rgba(8,116,79,.45);background:#eaf5ef;color:#08744f}
LT .hx-verdict.warn{border-color:var(--hx-af);background:#fdf3dc;color:#6b4500;box-shadow:none}
LT .hx-verdict.bad{border-color:var(--hx-rf);background:#fde6ea;color:#8f1a33;box-shadow:none}
LT .hx-hchip:hover,LT .hx-verdict:hover{box-shadow:0 0 0 3px rgba(8,116,79,.15)}
LT .hx-clock b{color:var(--hx-t)}LT .hx-clock small{color:var(--hx-d)}
/* radar list rows, phone worker cards */
LT .hx-ri{background:rgba(8,116,79,.03)}LT .hx-ri i{background:var(--hx-af)}
LT .hx-ri.r i{background:var(--hx-rf);box-shadow:none}LT .hx-ri.a{border-color:rgba(160,100,0,.55)}LT .hx-ri.r{border-color:rgba(179,33,63,.6);background:#fdeef1}
LT .hx-sbn{color:var(--hx-d)}
LT .hx-wc{background:#ffffff}LT .hx-wc .t{color:var(--hx-t)}
LT .hx-wc.work{border-left-color:var(--hx-gf)}LT .hx-wc.wait{border-left-color:var(--hx-af);background:#fdf6e6}LT .hx-wc.ready{border-left-color:var(--hx-cf)}
LT .hx-wc:hover{border-color:rgba(8,116,79,.45)}
@media (max-width:759px){
  LT body[data-sec=home] .tabs{background:rgba(255,255,255,.96);border-top-color:#d9dfdc}
  LT body[data-sec=home] .tabs button{color:#566661}LT body[data-sec=home] .tabs button.on{color:#08744f}
  LT body[data-sec=home] .tabs button.on svg{background:rgba(8,116,79,.1)}
}
"""
CSS += _LIGHT.replace("LT ", ":root.th-light ")
