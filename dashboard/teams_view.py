"""Teams chats (client workspace) in the dashboard (2026-12-07). Laptop only: reads run/teams-mediator.json written by
bots/teams_mediator.py and the Teams thread through the msteams CLI. One card per Teams ask: TEAMS-<ask id>.
Needs you = run/teams-needs.json (a worker's .need question). Replies: "Claude" = typed into the person's worker
session on the executor (deploy/workspace/worker-agent.sh send; remote-agent.sh over ssh when tasks run remotely), "Teams as <owner>" = msteams send_message into that chat."""
import base64
import shlex, html, json, os, re, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import sys  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "core"))
import teams_quote  # noqa: E402
import config  # noqa: E402
STATE = os.path.join(ROOT, "run", "teams-mediator.json")
NEEDS = os.path.join(ROOT, "run", "teams-needs.json")
REOPEN = os.path.join(ROOT, "run", "teams-reopen")
MSTEAMS = os.path.expanduser("~/.local/bin/msteams")
import threading
_busy = set()
_busy_lock = threading.Lock()


def _remote():
    """(ssh host, remote dir) of the client workspace's executor (config/workspaces.json "remote")."""
    import remote  # core/remote.py (Settings > Connections > Remote machine)
    r = remote.load()
    return str(r.get("host") or "localhost"), remote.agent_dir()


def _local():
    return str(config.workspace("client").get("executor") or "local") != "remote"


def _script(name):
    """Path of a deploy/workspace script: installed in the remote dir on a remote executor, run from the repo locally."""
    if _local():  # tasks run on this computer: the neutral name of the same script (worker-agent.sh -> remote-agent.sh)
        name = "worker-agent.sh" if name == "remote-agent.sh" else name
        return shlex.quote(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "deploy", "workspace", name))
    return _remote()[1] + "/" + name


def _env():
    """Which Claude config dir the Teams workers use (core/remote.py worker_env)."""
    import remote
    return remote.worker_env(_local())


def _ctl(key=None):
    """deploy/workspace/worker-agent.sh (this computer) or remote-agent.sh (remote machine) with the agent dir, the owner's name (used in the worker rules), the Claude
    config dir and the person's permission mode (safety profile made stricter by their level; never bypass unless
    the owner chose it in Settings > Safety)."""
    import access
    import safety
    mode = access.clamp(safety.profile("teammate" if _local() else "remote")["permission"],
                        access.level("client", key) if key else "read-only")
    return "AGENT_DIR=%s AGENTLORD_OWNER=%s AGENT_PERMISSION=%s %sbash %s" % (
        _remote()[1], shlex.quote(config.owner_name()), mode, _env(), _script("remote-agent.sh"))


def _remote_cmd(cmd, connect_timeout=None):
    """argv running `cmd` on the executor: over ssh when the workspace is remote, else a local shell."""
    if _local():
        return ["bash", "-lc", cmd]
    import remote
    return remote.ssh_base(connect_timeout or 30) + [cmd]


def _swr(cache, key, ttl, fetch):
    """2026-12-08: a cached copy is served at once, also when stale; a stale
    one is refreshed in the background (one fetch per key at a time). Only a cold key waits for the fetch."""
    hit = cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    # 2026-12-09: a copy hours old hid Claude's replies until the background refresh landed. Older than 2 min =
    # fetch now (the remote ssh is ~1 s with ControlMaster).
    # Single-flight for the waiting paths too: an open chat polls every 3 s and a remote fetch can take 10-25 s
    # (slow links, small hosts), so cold/old keys used to start several fetches at once. While one fetch for a
    # key runs, other requests get the copy they have (or nothing) at once.
    if not hit or time.time() - hit[0] > 120:
        with _busy_lock:
            if key in _busy:
                return hit[1] if hit else []
            _busy.add(key)
        try:
            v = fetch()
            cache[key] = (time.time(), v)
            return v
        except Exception:
            if hit:
                return hit[1]
            raise
        finally:
            _busy.discard(key)
    if hit:
        with _busy_lock:
            first = key not in _busy
            if first:
                _busy.add(key)
        if first:
            def bg():
                try:
                    cache[key] = (time.time(), fetch())
                except Exception:
                    pass
                finally:
                    _busy.discard(key)
            threading.Thread(target=bg, daemon=True).start()
        return hit[1]
    return []  # unreachable: a cold key is fetched above
_cache = {}


def _j(p):
    try:
        return json.load(open(p))
    except Exception:
        return {}


def asks():
    """{ask_id: ask} open + finished (60 days), each with live/status."""
    st = _j(STATE)
    out = {}
    for k, a in (st.get("done") or {}).items():
        out[k] = dict(a, live=False)
    for k, a in (st.get("asks") or {}).items():
        out[k] = dict(a, live=True, status="active")
    return out


def chains(A=None):
    """2026-12-08 (replies were missing on a card): follow-up asks in the same Teams chat that go to the same
    worker session are ONE conversation. -> {ask id: [ids of its chain, oldest first]}. A chain breaks when the
    session changes or the next ask came > 2 h after the previous one ended."""
    A = asks() if A is None else A
    out, by = {}, {}
    for k, a in sorted(A.items(), key=lambda x: int(x[0][1:]) if x[0][1:].isdigit() else 0):  # ask id = arrival time
        by.setdefault(a.get("conv") or k, []).append(k)
    for conv, ks in by.items():
        cur = []
        for k in ks:
            a = A[k]
            if cur:
                p = A[cur[-1]]
                end = time.time() if p.get("live") else (p.get("ended") or p.get("t") or 0)
                if p.get("session") != a.get("session") or not a.get("session") or (a.get("t") or 0) - end > 7200:
                    cur = []
            cur.append(k)
            for x in cur:
                out[x] = cur
    return out


def needs():
    return _j(NEEDS)


def _title(text):
    try:
        from activity import short_title  # 2026-12-08: same short titles as order cards (Jira link -> key)
        return short_title(text) or re.sub(r"\s+", " ", text)[:60]
    except Exception:
        return re.sub(r"\s+", " ", text)[:60]


def ws_state(a, now=None):
    """2026-12-08: the worker Claude's real state from its transcript:
    (busy, hint). Busy = a tool call without its result, or a message to Claude not answered yet (both < 15 min).
    Never waits: no cached transcript yet = fetch in the background and say busy (old behaviour) for now."""
    now = now or time.time()
    since = int(a.get("first") or a["t"] - 600) - 5
    key = (a.get("session"), since // 60)
    if not a.get("session"):
        return True, ""
    if key not in _txc:
        if key not in _busy:
            _busy.add(key)
            def bg():
                try:
                    ws_tx(a.get("session"), since)
                finally:
                    _busy.discard(key)
            threading.Thread(target=bg, daemon=True).start()
        return True, ""
    xs = ws_tx(a.get("session"), since)  # cached: returns at once, refreshes in the background
    if not xs:
        return False, "idle"
    x = xs[-1]
    age = now - x["t"]
    if x["k"] == "t" and not x.get("output") and age < 900:
        return True, "running: " + str(x.get("name") or "tool")
    if x["k"] == "u" and age < 900:
        return True, "thinking"
    return False, "finished " + time.strftime("%H:%M", time.localtime(x["t"]))


def cards(now, host, dismissed):
    """-> (cards, needs names) in the activity card shape (kind "order", src "teams")."""
    A, N = asks(), needs()
    CH = chains(A)
    cs, nd = [], []
    for k, a in sorted(A.items(), key=lambda x: x[1].get("t", 0)):
        ch = CH.get(k) or [k]
        if ch[-1] != k:  # an older ask of a chain: its newest ask's card shows the whole conversation
            continue
        first = A[ch[0]]
        a = dict(a, live=any(A[x].get("live") for x in ch), first=first.get("first") or first.get("t"), text=first.get("text", ""))
        if a["live"]:
            a.pop("ended", None)
        name = "TEAMS-" + k
        need = next((N[x] for x in reversed(ch) if x in N and A[x].get("live")), None) if a.get("live") else None
        busy, hint = ws_state(a, now) if a.get("live") else (False, "")
        status = "needs you" if need and name not in dismissed else (("working" if busy else "idle") if a.get("live") else "done")
        t0 = int(a.get("t") or now)
        last = int(a.get("ended") or now if not a.get("live") else now)
        where = "Teams group %s" % a["space"] if a.get("space") else "Teams DM with %s" % a.get("who")
        c = {"id": "teams:" + name, "kind": "order", "name": name, "who": a.get("who") or "?", "where": where,
             "short": "%s · Teams%s" % (a.get("who"), " (test)" if a.get("sim") else ""), "ask": a.get("text", "")[:200], "ask_full": a.get("text", "")[:600],
             "title": _title(a.get("text", "")), "did": "", "followup": None, "mine": [],
             "n_followups": 0, "t": t0, "act": last if not a.get("live") else t0, "upd": last, "status": status,
             "host": host, "live": bool(a.get("live")), "live_s": int(now - t0) if a.get("live") else None,
             "src": "teams", "platform": "teams", "has_thread": bool(a.get("conv")), "about": a.get("who"),
             "session": a.get("session"), "hint": hint, "state": "working" if busy else None}
        if need and status == "needs you":
            c.update(question=need.get("q", ""), context="")
            nd.append(name)
        cs.append(c)
    return cs, nd


def _ask(name):
    k = name[len("TEAMS-"):]
    return k, asks().get(k)


def _strip(t):
    t = re.sub(r"<br\s*/?>|</p>|</div>", "\n", t or "")
    return html.unescape(re.sub(r"<[^>]+>", "", t)).strip()


def thread(conv, since, until=None):
    """Teams messages of a chat between since and until (epoch), oldest first; cached 30 s."""
    key = (conv, since // 60)
    def fetch():
        r = subprocess.run([MSTEAMS, "thread", "--conversationId", conv, "--limit", "50", "--json",
                            "--since", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(since - 60))],
                           capture_output=True, text=True, timeout=60)
        return json.loads(r.stdout).get("messages") or []
    ms = _swr(_cache, key, 30, fetch)
    out, prev = [], []
    import teams_id  # the owner by MRI / email (config/owner.json "teams"), display name last
    _me = teams_id.owner()
    for m in sorted(ms, key=lambda m: int(m.get("id") or 0)):
        t = int(m.get("id") or 0) / 1000.0
        s = m.get("sender")
        who = s.get("displayName") if isinstance(s, dict) else (s or "")
        me = bool(m.get("isFromMe")) or teams_id.is_owner(s if isinstance(s, dict) else who, _me)
        txt = _strip(m.get("content") or m.get("text") or "")
        earlier = [(config.owner_name() if x["me"] else x["who"], x["text"]) for x in prev]
        reply, qt, qa = teams_quote.split(txt, earlier)
        o = {"t": t, "who": who, "text": reply if qt else txt, "me": me, "id": str(m.get("id"))}
        if qt:
            o["quote"] = {"who": qa, "text": qt[:400]}
        prev.append({"me": me, "who": who, "text": txt})
        if not (o["text"] or "").strip() and not qt:  # empty (image/card only) messages
            continue
        if (until and t > until) or t < since:
            continue
        out.append(o)
    return sorted(out, key=lambda x: x["t"])


def _tnorm(t):
    return re.sub(r"\W+", " ", t or "").strip().lower()[:200]


def _bot_posts():
    try:
        st = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "run", "teams-mediator.json")))
        return {x[1] for x in st.get("bot_posts") or [] if x[1]}
    except (OSError, ValueError):
        return set()


_txc = {}


def ws_tx(session, since):
    """The worker Claude transcript of a Teams session since `since` (deploy/workspace/teams-tx.py), cached 20 s."""
    if not session:
        return []
    key = (session, int(since) // 60)
    def fetch():
        r = subprocess.run(_remote_cmd("%spython3 %s %s %d" % (_env(), _script("teams-tx.py"), session, since), 8),
                           capture_output=True, text=True, timeout=25)
        return json.loads(r.stdout or "[]")
    try:
        return _swr(_txc, key, 20, fetch)
    except Exception:
        hit = _txc.get(key)
        return hit[1] if hit else []


def chat(name):
    k, a = _ask(name)
    if not a:
        return {"name": name, "error": "Teams ask not found"}
    A = asks()
    ch = chains(A).get(k) or [k]  # 2026-12-08: the whole conversation (follow-up asks to the same session)
    a0, an = A[ch[0]], A[ch[-1]]
    a = dict(an, first=a0.get("first") or a0.get("t"), t=a0["t"], text=a0.get("text", ""),
             live=any(A[x].get("live") for x in ch), replies=sum((A[x].get("replies") or [] for x in ch), []))
    later = sorted(v.get("t", 0) for kk, v in A.items() if v.get("conv") == a.get("conv") and v.get("t", 0) > an["t"] and kk not in ch)
    _wsr = {}  # 2026-12-08: worker transcript (ssh when remote) in parallel with the Teams thread (msteams)
    _wst = threading.Thread(target=lambda: _wsr.update(v=ws_tx(a.get("session"), int(a.get("first") or a["t"] - 600) - 5)), daemon=True)
    _wst.start()
    if a.get("sim") or not a.get("conv"):  # test ask: no Teams chat, replies kept on the ask
        ms = [{"t": a.get("first") or a["t"], "who": a.get("who"), "text": a.get("text", ""), "me": False, "id": "ask"}] + \
             [{"t": r["t"], "who": config.owner_name(), "text": r["text"], "me": True, "id": "r%d" % i} for i, r in enumerate(a.get("replies") or [])]
        err = None
    else:
      try:
        ms = thread(a["conv"], int(a.get("first") or a["t"] - 600) - 5, later[0] - 1 if later else None)
        err = None
      except Exception as e:
        ms, err = [], str(e)[:200]
    said = _bot_posts()
    def party(m):  # 2026-12-07: what the bot (Claude via Teams Requests) posted as the owner = "bot", like Google Chat
        if not m["me"]:
            return "teammate"
        n = _tnorm(m["text"])
        return "bot" if n and (n in said or any(len(n) >= 40 and (x.startswith(n[:120]) or n.startswith(x[:120])) for x in said)) else "owner"
    items = [{"id": "%s.%s" % (name, m["id"]), "t": m["t"], "role": "assistant" if m["me"] else "user",
              "party": party(m), "who": m["who"] if not m["me"] else ("Bot as " + config.owner_name() if party(m) == "bot" else config.owner_name()), "src": "teams",
              "label": "Teams", "text": m["text"], "quote": m.get("quote")} for m in ms]
    # 2026-12-07: the worker Claude conversation of this ask, like an
    # order's transcript: the owner's dashboard messages, the hand-off, Claude's replies (one ssh, cached 20 s)
    t0 = int(a.get("first") or a["t"] - 600) - 5
    t1 = later[0] - 1 if later else None
    _wst.join(30)
    for x in _wsr.get("v") or []:
        tx, mk = x.get("text") or "", re.match(re.escape(config.owner_name()) + r" \(from the dashboard\) about ask (t\d+): ", x.get("text") or "")
        if mk and mk.group(1) not in ch:
            continue
        if not mk and t1 and x["t"] > t1:
            continue
        if x["k"] == "t":  # 2026-12-08: tool calls -> grey "worked: ran N commands" rows, like order chats
            try:
                from activity import _tool_summary
                summ = _tool_summary(x.get("name"), x.get("input"))
            except Exception:
                summ = str((x.get("input") or {}).get("description") or "")[:120]
            items.append({"id": "%s.w%s" % (name, x.get("uuid")), "t": x["t"], "role": "tool", "party": "tool", "src": "claude",
                          "name": x.get("name") or "?", "summary": summ, "output": x.get("output") or "",
                          "input": json.dumps(x.get("input") or {}, indent=1)[:1500]})
        elif x["k"] == "u" and mk:
            items.append({"id": "%s.w%s" % (name, x.get("uuid")), "t": x["t"], "role": "user", "party": "owner", "who": config.owner_name(),
                          "src": "claude", "label": "To Claude", "text": tx[mk.end():]})
        elif x["k"] == "u":
            items.append({"id": "%s.w%s" % (name, x.get("uuid")), "t": x["t"], "role": "note", "party": "system", "src": "claude",
                          "kind": "sys", "label": "handed to Claude", "text": "Teams message handed to the worker Claude",
                          "instr": tx[:12000]})  # the full prompt, folded ("Instructions sent to Claude")
        else:
            items.append({"id": "%s.w%s" % (name, x.get("uuid")), "t": x["t"], "role": "assistant", "party": "claude",
                          "who": "Claude", "src": "claude", "text": tx})
    try:  # 2026-12-08: durable one-time schedules for this conversation (core/schedules.py), shown like CronCreate rows
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"))
        import schedules as _sch
        for x in ch:
            items.extend(dict(i, id=name + "." + i["id"].split(".", 1)[1]) for i in _sch.for_chat("TEAMS-" + x))
    except Exception:
        pass
    items.sort(key=lambda i: i["t"])
    N = needs()
    n = next((N[x] for x in reversed(ch) if x in N and A[x].get("live")), None)
    if n and a.get("live"):
        items.append({"id": name + ".need", "t": n.get("t", time.time()), "role": "note", "party": "system", "src": "teams",
                      "kind": "need", "label": "Needs you", "text": n.get("q", "")})
    order = {"has_thread": bool(a.get("conv")), "who": a.get("who"), "where": "Teams DM with %s" % a.get("who"),
             "about": a.get("who"), "status": "active" if a.get("live") else "done", "platform": "teams",
             "ask": a.get("text", "")}
    need = n if (n and a.get("live")) else None
    wbusy, whint = ws_state(a) if a.get("live") else (False, "")
    return {"name": name, "host": "laptop", "live": bool(a.get("live")), "busy": bool(a.get("live")) and not need and wbusy,
            "dialog": {"question": need.get("q", ""), "options": []} if need else None,
            "resumable": bool(a.get("session")), "stop": "finished",
            "transcript": False, "ts": time.time(), "order": order, "hint": whint or ("worker session " + str(a.get("session"))),
            "reset": True, "more": False, "items": items, "chat_error": err}


def send(name, text):
    """The owner's message to the worker Claude handling this ask."""
    k, a = _ask(name)
    if a:  # 2026-12-08: a card shows a whole chain; the owner's message goes to its newest ask
        ch = chains().get(k) or [k]
        k = ch[-1]
        a = asks().get(k) or a
    if not a or not a.get("session"):
        return False, "no worker session for this ask"
    msg = "%s (from the dashboard) about ask %s: %s" % (config.owner_name(), k, text)
    if not a.get("live"):  # 2026-12-07: an ended ask can be revived any time: the mediator reopens it
        os.makedirs(REOPEN, exist_ok=True)
        open(os.path.join(REOPEN, k), "w").write(str(int(time.time())))
    b64 = base64.b64encode(msg.encode()).decode()
    r = subprocess.run(_remote_cmd("D=%s; mkdir" % _remote()[1] + " -p $D/teams-allow $D/teams-sid && touch $D/teams-allow/{S} && "
                        "(tmux has-session -t ={S} 2>/dev/null || touch $D/teams-sid/{S}.resume) && "
                        "{C} -s {S} send {B}".format(C=_ctl(a.get("key")), S=a["session"], B=b64)),
                       capture_output=True, text=True, timeout=300)
    if "NOLOGIN" in r.stdout:
        return False, "Claude is not logged in on the executor (%s): log in there first" % r.stdout.split("NOLOGIN", 1)[1].strip()[:120]
    ok = r.returncode == 0 and "OK" in r.stdout
    if ok:
        N = needs()
        if N.pop(k, None) is not None:
            with open(NEEDS + ".tmp", "w") as f:
                json.dump(N, f)
            os.replace(NEEDS + ".tmp", NEEDS)
    return ok, ("sent" if ok else (r.stdout + r.stderr)[-200:])


def post(name, text):
    """The owner's own message into the Teams chat (Claude does not see it)."""
    k, a = _ask(name)
    if not a or not a.get("conv"):
        return False, "no Teams chat for this ask"
    r = subprocess.run([MSTEAMS, "send_message", str(text)[:20000], "--conversationId", a["conv"]],
                       capture_output=True, text=True, timeout=120)
    _cache.clear()
    return r.returncode == 0, ("posted" if r.returncode == 0 else (r.stdout + r.stderr)[-200:])
