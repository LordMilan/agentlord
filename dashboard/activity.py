"""Activity + Needs-you panel for both bot dashboards (laptop_server.py and the phone's server.py), 2026-12-02.

What work the bots are doing and for whom. Owner rule (battery/CPU): the compact list is cheap (JSON + log
tails + one `tmux list-sessions`, no pane capture); details (full ask, order files, last 60 pane lines) load
ONLY when the owner clicks an item. Standard library only.

cfg = {"host": "laptop"|"phone", "bot_dir": ..., "log_dir": ..., "tmux": ["tmux"] or ["tmux", "-S", sock]}
"""
import ast
import calendar
import glob
import html as _html
import hashlib
import json
import shlex
import shutil
import os
import re
import subprocess
import stuck  # 2026-12-10: any interactive screen a worker waits on (dashboard/stuck.py)
import startprog  # 2026-12-10: start progress of a new worker (dashboard/startprog.py)
import sys
import time
import threading
try:  # 2026-12-10: bot-typed prompts -> real message + folded instructions
    import promptfold as _promptfold
except ImportError:  # imported from another dir (tests, peers)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import promptfold as _promptfold

_CORE = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "core")
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)
import config  # noqa: E402  owner name + timezone (config/owner.json)


def _own():
    """The owner's display name: the label written for the owner's own messages and read back below."""
    return config.owner_name()


def _dash_prefix():
    return _own() + " (from the dashboard): "


def _dash_header():
    return _own() + "'s answer (sent from the dashboard):"


_OWN_RX = re.escape(config.owner_name().lower())  # used in the ask/note regexes below (compiled once)

WORKING_S = 90  # tmux activity newer than this = "working"
SAFE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
DATED = re.compile(r"^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2}) (.*)$")
TIMED = re.compile(r"^(\d{2}:\d{2}:\d{2}) (.*)$")


def _tail(path, n):
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size, data = f.tell(), b""
            while size > 0 and data.count(b"\n") <= n:
                step = min(32768, size)
                size -= step
                f.seek(size)
                data = f.read(step) + data
        return data.decode("utf-8", "replace").splitlines()[-n:]
    except OSError:
        return []


def _epoch(day, hms):
    try:
        return int(time.mktime(time.strptime(day + " " + hms, "%Y-%m-%d %H:%M:%S")))
    except ValueError:
        return None


def _iso_epoch(s):
    try:
        import calendar
        return calendar.timegm(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S"))
    except Exception:
        return None


def _lines(path, n):
    """(epoch, text) per log line; lines with only HH:MM:SS take the day of the last dated line."""
    out, day = [], None
    for l in _tail(path, n):
        m = DATED.match(l)
        if m:
            day = m.group(1)
            out.append((_epoch(day, m.group(2)), m.group(3)))
            continue
        m = TIMED.match(l)
        if m and day:
            out.append((_epoch(day, m.group(1)), m.group(2)))
        else:
            out.append((None, l))
    return out


def _co_names(bot_dir):
    names = {}
    try:
        tree = ast.parse(open(os.path.join(bot_dir, "bots", "chat_orders.py")).read())
        v = {}
        for n in tree.body:
            if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") in ("SPACES", "SENDERS", "DMS"):
                v[n.targets[0].id] = ast.literal_eval(n.value)
        names.update(v.get("SPACES", {}))
        for sp, uid in v.get("DMS", {}).items():
            names[sp] = "DM with " + v.get("SENDERS", {}).get(uid, uid)
    except Exception:
        pass
    try:  # the owner's notes space (gchat-bridge commands), if configured in config/people.json "owner"
        pj = config.load_json("people", {}) or {}
        ow = pj.get("owner") or {}
        ns = ow.get("notes_space") or (pj.get("chat_orders") or {}).get("notes_space")
        if ns:
            names.setdefault(ns, ow.get("notes_name") or "Notes · Claude")
    except Exception:
        pass
    return names


def _tmux(cfg, *args, timeout=10):
    try:
        r = subprocess.run(cfg["tmux"] + list(args), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           timeout=timeout)
        return r.returncode, r.stdout
    except Exception as e:
        return 1, str(e)


_live_last = {}


def tmux_live(cfg):
    if cfg.get("peer"):  # 2026-12-07: the other host's synced copy: none of its sessions run here
        return {}
    rc, out = _tmux(cfg, "list-sessions", "-F", "#{session_name}|#{session_activity}")
    if rc != 0 and "no server running" not in out and time.time() - _live_last.get("t", 0) < 60:
        return dict(_live_last.get("live") or {})  # a slow/timed-out tmux read must not look like "everything ended"
    live = {}
    for l in out.splitlines() if rc == 0 else []:
        name, _, act = l.partition("|")
        if act.isdigit():
            live[name] = int(act)
    if rc == 0:
        _live_last.update(t=time.time(), live=live)
    return live


_STATE_CFG = {}
_pstate = {}  # name -> (checked_at, state, hint)
SPIN_RE = re.compile(r"^\s*[✻✽✶✢·*]\s+\S.*…\s*\(\d+")
# 2026-12-05: a real per-session background shell/task in the footer ("1 shell", "2 background tasks", "shells
# still running"). NOT "← 2 agents": that footer item is navigation to other sessions/agents, on every pane.
BG_RE = re.compile(r"\b\d+ (?:background )?shells?\b|shells? still running|\b\d+ background (?:agents?|tasks?)\b|"
                   r"\b\d+ (?:tasks?|agents?) running\b|\b\d+ (?:background )?tasks?\b")
NAV_RE = re.compile(r"←\s*\d+\s+(?:agents?|sessions?)")
SEP_RE = re.compile(r"^\s*─{20,}\s*$")


def pane_state(text):
    """Read a Claude Code pane (plain capture). Returns {state: working|None, hint, fg}.
    fg = a turn is running in the foreground (spinner / "esc to interrupt" in the status area or footer).
    Only the status area (a few lines above the input box) and the footer below it are read, so a message that
    merely quotes "esc to interrupt" or "2 agents" never counts, and the grey prompt suggestion after "❯" is
    ignored entirely (nobody typed it)."""
    lines = [l for l in (text or "").rstrip("\n").splitlines() if l.strip()]
    seps = [i for i, l in enumerate(lines) if SEP_RE.match(l)]
    box = None  # index of the input box's top separator: "───" then "❯ ..." then "───"
    for i in reversed(seps):
        if i + 1 < len(lines) and lines[i + 1].lstrip().startswith("❯"):
            box = i
            break
    if box is not None:
        bottom = next((j for j in seps if j > box), box + 1)
        status = lines[max(0, box - 12):box]
        footer = lines[bottom + 1:]
    else:  # no input box (a full-screen dialog or not Claude): the last lines
        status, footer = lines[-14:], []
    fg = any(SPIN_RE.match(l) for l in status) or \
        any("esc to int" in l and (SPIN_RE.match(l) or l.lstrip()[:1] in "✻✽✶✢·*") for l in status) or \
        any("esc to int" in l for l in footer)
    if fg:
        return {"state": "working", "hint": "", "fg": True}
    ft = NAV_RE.sub("", "\n".join(footer))
    m = BG_RE.search(ft)
    if m:
        return {"state": "working", "hint": "background " + ("shell" if "shell" in m.group(0) else "task") + " running",
                "fg": False}
    # 2026-12-07: background subagents are listed under the footer ("● main", "◯ general-purpose  <what>"):
    # any row besides "main" = a subagent still running for this session
    for l in footer:
        m = AGENT_ROW_RE.match(l)
        if m and m.group(1) != "main":
            return {"state": "working", "hint": "background agent: " + m.group(2).strip()[:60], "fg": False}
    return {"state": None, "hint": "", "fg": False}


AGENT_ROW_RE = re.compile(r"^\s*[◯●◉○◐◑◒◓]\s+(\S+)\s*(.*)$")


def pane_activity(cfg, name):
    """(state, hint) from the pane: working (a turn running or a background shell/task) or None."""
    rc, out = _cap_plain(cfg, "-p", "-t", "=" + name + ":")
    r = pane_state(out if rc == 0 else "")
    return r["state"], r["hint"]


# ---- transcript state (2026-12-05): the transcript is the primary truth, the pane the secondary ----
_txs_cache = {}  # path -> (size, mtime, status)
TXS_BYTES = 256 * 1024
TURN_END = ("turn_duration", "stop_hook_summary")
_TXL_RE = re.compile(r'"type":\s*"(?:user|assistant|system)"')


def _local_hm(t):
    """HH:MM in the owner's timezone (config/owner.json)."""
    return config.local_dt(t).strftime("%H:%M") if t else ""


def tx_status_lines(raw):
    """Pure: transcript JSONL lines -> {t: last real activity (user/assistant, compaction and idle notes NOT
    counted), pending: name of a tool_use with no tool_result yet, last: user|tool_result|assistant|None,
    end: the turn finished (end_turn / text-only answer / a turn_duration line after it), fin_t}."""
    st = {"t": 0, "pending": None, "last": None, "end": False, "fin_t": 0}
    pend = {}
    for l in raw:
        if not _TXL_RE.search(l):
            continue
        try:
            x = json.loads(l)
        except ValueError:
            continue
        typ = x.get("type")
        if x.get("isSidechain"):
            continue
        t = _iso_epoch(x.get("timestamp") or "") or 0
        if typ == "system":
            if x.get("subtype") in TURN_END and st["last"] in ("assistant", "tool_result", "user"):
                st["end"] = True
                st["fin_t"] = st["fin_t"] or st["t"]
            continue
        if x.get("isCompactSummary") or x.get("isMeta") or x.get("isVisibleInTranscriptOnly"):
            continue
        cont = (x.get("message") or {}).get("content")
        if typ == "user":
            blocks = cont if isinstance(cont, list) else []
            res = [b for b in blocks if isinstance(b, dict) and b.get("type") == "tool_result"]
            if res:
                for b in res:
                    pend.pop(b.get("tool_use_id"), None)
                st.update(last="tool_result", end=False, fin_t=0)
            else:
                txt = _content_text(cont).strip()
                if not txt or txt.startswith(("<local-command", "<command-name>", "<system-reminder>")):
                    continue
                if txt.startswith("[Request interrupted"):
                    pend.clear()
                    st.update(last="assistant", end=True, fin_t=t)
                    st["t"] = max(st["t"], t)
                    continue
                st.update(last="user", end=False, fin_t=0)
            st["t"] = max(st["t"], t)
            continue
        # assistant
        msg = x.get("message") or {}
        blocks = cont if isinstance(cont, list) else []
        uses = [b for b in blocks if isinstance(b, dict) and b.get("type") == "tool_use"]
        for b in uses:
            pend[b.get("id")] = b.get("name") or "tool"
        st["t"] = max(st["t"], t)
        st["last"] = "assistant"
        if uses:
            st.update(end=False, fin_t=0)
        elif msg.get("stop_reason") in ("end_turn", "stop_sequence") or \
                any(isinstance(b, dict) and b.get("type") == "text" for b in blocks):
            st.update(end=not pend, fin_t=t if not pend else 0)
    st["pending"] = list(pend.values())[-1] if pend else None
    return st


def tx_status(path):
    try:
        s = os.stat(path)
    except (OSError, TypeError):
        return None
    c = _txs_cache.get(path)
    if c and c[0] == s.st_size and c[1] == s.st_mtime:
        return c[2]
    with open(path, "rb") as f:
        f.seek(max(0, s.st_size - TXS_BYTES))
        raw = f.read().decode("utf-8", "replace").splitlines()
    if s.st_size > TXS_BYTES:
        raw = raw[1:]
    r = tx_status_lines(raw)
    _txs_cache[path] = (s.st_size, s.st_mtime, r)
    if len(_txs_cache) > 300:  # 2026-12-07: ended orders read it too (last real activity)
        _txs_cache.pop(next(iter(_txs_cache)))
    return r


PENDING_MAX_S = 6 * 3600   # a tool_use older than this with nothing on screen is not "running"
THINK_MAX_S = 15 * 60      # after a prompt / tool result, the model call is in flight for at most this long


def decide_state(ps, tx, now, act=None):
    """Pure: pane_state() result + tx_status() (or None) -> (state, hint). act = tmux activity (fallback only).
    Working only when the pane shows a running turn or a real background shell/task, or the transcript has a
    tool_use without its result (or a prompt/tool result the model is still answering); otherwise idle."""
    ps = ps or {}
    if ps.get("fg"):
        if tx and tx.get("pending"):
            return "working", "running: " + tx["pending"]
        return "working", "thinking"
    if tx and tx.get("pending") and now - (tx.get("t") or 0) < PENDING_MAX_S:
        return "working", "running: " + tx["pending"]
    if ps.get("state") == "working":
        return "working", ps.get("hint") or "background job running"
    if tx and tx.get("t"):
        if not tx.get("end") and tx.get("last") in ("user", "tool_result") and now - tx["t"] < THINK_MAX_S:
            return "working", "thinking"
        ft = tx.get("fin_t") or tx["t"]
        return "idle", ("finished " if tx.get("end") else "last activity ") + _local_hm(ft)
    if act is not None and now - act < 20:  # no transcript: fall back to recent screen output
        return "working", ""
    return "idle", ""


def session_state(cfg, name, now=None, act=None):
    """(state, hint) for a live Claude session: pane footer + transcript, pane read at most every 10 s."""
    now = now or time.time()
    c = _pstate.get(name)
    if c and now - c[0] <= 10:
        return c[1], c[2]
    rc, out = _cap_plain(cfg, "-p", "-t", "=" + name + ":")
    ps = pane_state(out if rc == 0 else "")
    try:
        tx = tx_status(find_transcript(cfg, name))
    except Exception:
        tx = None
    st, hint = decide_state(ps, tx, now, act)
    _pstate[name] = (now, st, hint)
    return st, hint


def eff_act(cfg, name, act):
    """The session's last REAL activity: the transcript's last user/assistant entry when there is one (idle
    auto-compaction, prompt suggestions and footer redraws bump tmux activity but are not work), else tmux."""
    if name in NOT_CLAUDE:
        return act
    try:
        tx = tx_status(find_transcript(cfg, name))
    except Exception:
        tx = None
    if tx and tx.get("t"):
        return max(act or 0, int(tx["t"]))  # tmux session_activity = input/attach only; the transcript = work
    return act


def eff_live(cfg, live):
    return {n: eff_act(cfg, n, a) for n, a in live.items()}


def _state(name, live, now):
    """2026-12-05: transcript first, pane second (see decide_state); None when the session is not live."""
    if name not in live:
        return None
    cfg = _STATE_CFG.get("cfg")
    if cfg and name not in NOT_CLAUDE:
        return session_state(cfg, name, now, live[name])[0]
    return "working" if now - live[name] < 20 else "idle"


def state_hint(name):
    c = _pstate.get(name)
    return c[2] if c else ""


def _log(cfg, name):
    return os.path.join(cfg["log_dir"], name)


# ---------------------------------------------------------------------------
# "Needs you" (2026-12-02 attn): which Claude sessions wait for the owner, and the one-line question.
# Cheap: a pane is captured only for a session that is idle (no tmux activity for IDLE_S) and only when its
# activity stamp changed since the last capture (cached per stamp), at most MAX_CAPTURES per refresh.
# ---------------------------------------------------------------------------

IDLE_S = 20
MAX_CAPTURES = 15
PANE_LINES = 50
NOT_CLAUDE = {"KEEPER", "CREDSYNC"}
# 2026-12-08: bare "reply" matched explanations ("goes away as soon as you reply"); only a request to reply counts
ASK_RE = re.compile(r"\b(?:please |just )?reply (?:with|yes|no|ok|here|1|2)\b|^reply\b|your call|question for you|\bok\?|should i\b|do you want|shall i\b|would you like|"
                    r"let me know|can you confirm|please confirm|confirm (?:which|whether|if)|which (?:one|email|option|"
                    r"address|env)|waiting (?:on|for) (?:you|the owner|" + _OWN_RX + r")|"
                    r"tell me (?:which|whether|if)|up to you", re.I)
# "approve" / "your OK" are often Claude's own plan ("I'll approve it", "prod only with your OK"): they count only
# in a sentence that asks (ends in "?" or needs / waits for / asks the owner).
WEAK_ASK_RE = re.compile(r"\bapprove\b|\byour (?:ok|go|approval|decision|answer)\b", re.I)
ASKING_RE = re.compile(r"\?\s*$|\b(?:need|needs|waiting|please|can you|could you|before i|until you|once you|if you)\b", re.I)


def is_ask(p):
    """Pure: does this paragraph ask the owner for something?"""
    if ASK_RE.search(p) or p.rstrip().endswith("?"):
        return True
    for snt in re.split(r"(?<=[.!?])\s+", p):
        if WEAK_ASK_RE.search(snt) and ASKING_RE.search(snt):
            return True
    return False
NOTE_RE = re.compile(r"waiting (?:on|for) (?:" + _OWN_RX + r"|the owner|owner|you)\b|needs? (?:" + _OWN_RX + r"|the owner|owner|you)\b|"
                     r"ask(?:ed|ing)? (?:" + _OWN_RX + r"|the owner)|(?:" + _OWN_RX + r"|the owner) to (?:confirm|decide|reply|approve|answer|choose|pick)|"
                     r"owner'?s? (?:ok|approval|decision|answer)|blocked on (?:" + _OWN_RX + r"|owner|you)|(?:after|once|until) (?:" + _OWN_RX + r"'?s?|"
                     r"the owner'?s?|your|my own) (?:ok|go|approval)|once (?:it'?s|it is) ok'?d", re.I)
DIALOG_RE = re.compile(r"Do you want to (?:proceed|make this edit|create|run|allow)|Enter to (?:confirm|select)|"
                       r"Esc to cancel", re.M)
OPT_RE = re.compile(r"^\s*❯\s*\d+\.\s")


def _dialog(lines):
    """A choice/permission dialog in these (last) pane lines? A "❯ 1. ..." option line counts only when it is
    not the input box (the box sits between two ─── separators; a prompt suggestion there is not a dialog)
    and another numbered option follows or precedes it."""
    if DIALOG_RE.search("\n".join(lines)):
        return True
    for i, l in enumerate(lines):
        if OPT_RE.match(l):
            boxed = i > 0 and SEP_RE.match(lines[i - 1]) and i + 1 < len(lines) and SEP_RE.match(lines[i + 1])
            others = any(re.match(r"^\s+\d+\.\s", x) for x in lines if x is not l)
            if not boxed and others:
                return True
    return False
TOOL_RE = re.compile(r"^●\s+\S+\(|\(MCP\)\(")
COMPACT_RE = re.compile(r"^●\s+(?:Compacted|Conversation compacted)")
TG_RE = re.compile(r"tgsend(?:\.py)?\s+(?:--prefix\s+\S+\s+)?\"(.{10,1500}?)\"", re.S)
_pane_cache = {}  # session -> (activity stamp, parsed result)


def _sentences_tail(p, n=320):
    p = " ".join(p.split())
    if len(p) <= n:
        return p
    t = p[-n:]
    k = t.find(". ")
    return "... " + (t[k + 2:] if 0 <= k < 160 else t)


def parse_pane(text):
    """Read a Claude Code pane: busy?, a dialog open?, the last assistant message, a Telegram ask."""
    lines = text.rstrip("\n").splitlines()
    res = {"claude": False, "busy": False, "dialog": False, "prompt": False, "question": "", "context": "",
           "src": "", "ask": False, "tg_ask": ""}
    joined = "\n".join(lines)
    res["busy"] = pane_state(text)["fg"]  # 2026-12-05: status area/footer only, not any quoted "esc to interrupt"
    res["claude"] = res["busy"] or "bypass permissions" in joined or "? for shortcuts" in joined or \
        any(l.startswith("●") for l in lines) or any(l.lstrip().startswith("❯") for l in lines)
    st = stuck.detect(text)  # 2026-12-10: every stuck screen (permission, trust, login, limits, pickers ...)
    if st and not res["busy"]:
        res.update(dialog=True, stuck=st, src="dialog", ask=True, claude=True,
                   question=st["title"] + (((" " if st["title"][-1:] in "?:" else ": ") + " ".join(st["text"].split())[:220])
                                             if st["text"] else "") +
                   ((" [" + " / ".join(o["label"][:40] for o in st["options"][:4]) + "]") if st["options"] else ""),
                   options=[o["key"] for o in st["options"] if re.fullmatch(r"[1-9]", str(o.get("key") or ""))])
    elif _dialog(lines[-25:]) and not res["busy"] and stuck._box([stuck.strip(l).rstrip() for l in lines[-70:]]) is None:
        # (2026-12-10: a dialog replaces the input box; with the box on screen the words are only quoted in a message)
        res["dialog"] = True
        q = [l.strip() for l in lines[-25:] if l.strip().endswith("?") and not l.lstrip().startswith("❯")]
        opts = [l.strip().lstrip("❯").strip() for l in lines[-25:] if re.match(r"^\s*❯?\s*\d+\.\s", l)]
        res["question"] = (q[-1] if q else "A choice/permission dialog is open") + \
            ((" [" + " / ".join(o[:40] for o in opts[:4]) + "]") if opts else "")
        res["options"] = [re.match(r"(\d+)", o).group(1) for o in opts[:9] if re.match(r"\d+", o)]
        res["src"] = "dialog"
        res["ask"] = True
    # the prompt box: a line that starts with ❯ below the last separator
    res["prompt"] = any(l.lstrip().startswith("❯") for l in lines[-8:])
    # last assistant text message: the last "●" line that is not a tool call, up to the status/separator
    start = None
    for i in range(len(lines) - 1, -1, -1):
        l = lines[i]
        if COMPACT_RE.match(l):  # Claude Code's own note, not a message
            continue
        if l.startswith("●") and not TOOL_RE.match(l):
            start = i
            break
        if l.startswith("●"):  # a tool call came after any text: no message to read
            break
    if start is not None and not res["dialog"]:
        body = []
        for l in lines[start:]:
            s = l.strip()
            if s.startswith(("✻", "✽", "✶", "─", "❯", "⎿")) or re.match(r"^\d+ tokens$", s):
                break
            body.append(s.lstrip("●").strip())
        paras = [p for p in "\n".join(body).split("\n\n") if p.strip()]
        # 2026-12-08: only the last two paragraphs: an ask sits at the end of a message, not in the middle of a report
        for k in range(len(paras) - 1, max(-1, len(paras) - 3), -1):
            p = " ".join(paras[k].split())
            if is_ask(p):
                res["question"] = _sentences_tail(p)
                res["context"] = _sentences_tail(paras[k - 1], 260) if k > 0 else ""
                res["src"] = "last message"
                res["ask"] = True
                break
    m = list(TG_RE.finditer(joined))
    # 2026-12-04: a Telegram ask counts only while nothing happened after it: a later tool call or a user
    # message ("> ...") means the worker moved on or the owner answered, so the old tgsend is history.
    after = joined[m[-1].end():].splitlines()[1:] if m else []
    if m and any(TOOL_RE.match(l) or l.startswith("> ") for l in after):
        m = []
    if m:
        t = " ".join(m[-1].group(1).split())
        if is_ask(t):
            res["tg_ask"] = _sentences_tail(re.sub(r"^\[[A-Z0-9-]+\]\s*", "", t), 300)
    return res


def _cap_plain(cfg, *args):
    """tmux capture-pane with escapes (-e), returned as plain text without Claude Code's grey prompt suggestion
    (2026-12-10: "❯ yes, check the current state" is a suggestion, not the owner's unsent input)."""
    rc, out = _tmux(cfg, "capture-pane", "-e", *args)
    return rc, stuck.strip(out) if rc == 0 else out


def _capture(cfg, name, n=PANE_LINES):
    rc, out = _cap_plain(cfg, "-p", "-J", "-t", "=" + name + ":", "-S", "-%d" % n)
    return out if rc == 0 else ""


def attention(cfg, live, now, board, elive=None):
    """name -> parsed pane info for idle Claude sessions (ORDER-* + main sessions), cached per activity stamp.
    2026-12-07 (ORDER-1400 never showed): tmux session_activity changes on input/attach only, so a pane captured
    while the worker was still busy stayed cached as "busy" after it finished and asked for approval. The stamp is
    now the transcript's last real activity (elive), and a cached busy read is retaken after IDLE_S."""
    out, budget = {}, MAX_CAPTURES
    elive = elive or {}
    for name, act0 in sorted(live.items(), key=lambda x: -x[1]):
        act = max(act0 or 0, elive.get(name) or 0)
        if name in NOT_CLAUDE or now - act < IDLE_S:  # working right now: no capture
            continue
        c = _pane_cache.get(name)
        if c and c[0] == act and not ((c[1] or {}).get("busy") and now - (c[2] if len(c) > 2 else 0) > IDLE_S):
            out[name] = c[1]
            continue
        if budget <= 0:
            continue
        budget -= 1
        r = parse_pane(_capture(cfg, name))
        _pane_cache[name] = (act, r, now)
        out[name] = r
    for n in list(_pane_cache):
        if n not in live:
            _pane_cache.pop(n, None)
    return out


NOTE_STALE_S = 600  # a waiting note older than the worker's last activity by this much is superseded


def latest_note(b):
    """The newest order-board line: the result once the worker set one (written at completion), else the last
    note. Only this line counts; an older "waiting on <owner>" note is superseded by anything after it."""
    b = b or {}
    last = str((b.get("notes") or [""])[-1] or "")
    # The result may be written first, then the worker keeps going and notes "waiting on <owner>". The last note is the newest line when it was the board's last write (its HH:MMZ = updated).
    m = re.match(r"(\d\d:\d\d)Z", last)
    if b.get("result") and m and str(b.get("updated") or "")[11:16] == m.group(1):
        return last
    return str(b.get("result") or last)


def needs_from(name, info, b, live_s, act=None):
    """Decide needs-you for one session; returns (needs, question, context, source).
    act = the session's tmux activity epoch (to tell a stale board note from a fresh one)."""
    note = latest_note(b)
    waiting = bool(NOTE_RE.search(note))
    done = (b or {}).get("status") == "done"
    # a done order whose newest line does not wait on the owner is finished: never needs you,
    # even if the last pane message ends with a question ("Handed over", "result: ..." supersede a waiting note).
    if done and not waiting:
        return False, "", "", ""
    # A worker may mark itself done while its last note still says "waiting on <owner> for prod",
    # which left Needs you empty. A waiting note on a live worker counts even when the status says done.
    note_hit = waiting and (not done or live_s is not None)
    # ...but not when the worker kept working long after writing it (the owner answered elsewhere, it moved on)
    upd = _iso_epoch((b or {}).get("updated") or "")
    if note_hit and act and upd and act - upd > NOTE_STALE_S:
        note_hit = False
    # 2026-12-07 (ORDER-1400): a worker that asked for approval and went on with the other parts (busy, or no pane
    # read because it is working) still waits on the owner: the fresh board note alone makes it Needs you.
    if not info or not info.get("claude") or info.get("busy"):
        if note_hit and live_s is not None:
            return True, re.sub(r"^\d\d:\d\dZ\s*", "", note)[:300], "", "order-board note"
        return False, "", "", ""
    if info.get("dialog"):
        return True, info["question"], "", "dialog"
    if not info.get("prompt"):
        return False, "", "", ""
    if info.get("ask"):
        return True, info["question"], info.get("tg_ask") or info.get("context") or "", info["src"]
    if info.get("tg_ask"):
        return True, info["tg_ask"], "", "Telegram to you"
    # The worker is idle at its prompt and its newest
    # message (not an ask) came after the note: that message is its last word, the note is history.
    ne = _note_epoch(note, (b or {}).get("updated"))
    if note_hit and act and ne and act - ne > 60:
        note_hit = False
    if note_hit:
        return True, re.sub(r"^\d\d:\d\dZ\s*", "", note)[:300], "", "order-board note"
    return False, "", "", ""


def _note_epoch(note, updated):
    """Epoch of a board line "HH:MMZ ..." (date taken from the board's updated stamp; a later time = the day before)."""
    m = re.match(r"(\d\d):(\d\d)Z", str(note or ""))
    u = _iso_epoch(updated or "")
    if not m or not u:
        return 0
    d = time.gmtime(u)
    e = calendar.timegm((d.tm_year, d.tm_mon, d.tm_mday, int(m.group(1)), int(m.group(2)), 0))
    return e - 86400 if e > u + 120 else e


SLASH_PANEL = re.compile(r"(?i)esc to (?:cancel|close|exit|go back)|enter to (?:select|confirm)|\u2191\u2193|tab to (?:toggle|cycle)")


def slash_command(cfg, name, target, cmd):
    """A /command typed in the dashboard box (e.g. /usage, /goal) runs
    as a real Claude Code command (not "<owner> (from the dashboard): /usage", which Claude would only read as text). The
    screen it shows comes back as msg "screen:\n..."; a panel (/usage, /status, /model, /context ...) is closed again
    with Escape so the chat stays usable. Commands that start a turn (/compact, /goal ..., /review) just run."""
    _tmux(cfg, "send-keys", "-t", target, "C-u")
    rc, out = _tmux(cfg, "send-keys", "-t", target, "-l", cmd)
    if rc:
        return False, out.strip()[:200]
    time.sleep(0.4)
    _tmux(cfg, "send-keys", "-t", target, "Enter")
    mark_answered(name)
    pane = ""
    prev = None
    for _ in range(8):  # panels draw within a few seconds (/usage fetches the limits): wait until the screen settles
        time.sleep(1.5)
        _, pane = _cap_plain(cfg, "-p", "-t", target)
        if pane == prev and not re.search(r"(?i)loading|scanning", pane):
            break
        prev = pane
    lines = [l.rstrip() for l in pane.splitlines()]
    while lines and not lines[-1].strip():
        lines.pop()
    snap = "\n".join(lines[-45:])
    def has_box(pn):  # the normal input box: a ❯ line in the last lines, above the mode footer
        ls = [l for l in pn.splitlines() if l.strip()][-6:]
        return any(l.lstrip().startswith("\u276f") for l in ls)
    panel = False
    for _ in range(3):  # a panel (/usage, /status, /model ...) hides the input box: Escape until it is back
        _, pn = _cap_plain(cfg, "-p", "-t", target)
        if has_box(pn) or re.search(r"(?i)esc to interrupt", pn):
            break
        panel = True
        _tmux(cfg, "send-keys", "-t", target, "Escape")
        time.sleep(0.8)
    return True, "screen:\n" + snap + ("\n\n(panel closed again, the chat is usable)" if panel else "")


def answer_stuck(cfg, name, choice):
    """2026-12-10: answer the stuck screen a worker shows. choice = {label} (one of the card's buttons) or {text} (free
    text). The screen is read AGAIN here and the keys come from this fresh read, never from the browser, so a stale
    card can only fail ("the screen changed"), never press a key into something else."""
    target = "=" + name + ":"
    st = stuck.detect(_capture(cfg, name, 60))
    if not st:
        return False, "Claude is not waiting on a screen any more (it already changed)"
    if choice.get("sig") and choice["sig"] != st["sig"]:
        # same kind and the option still there = the same question redrawn (cursor moved, spinner): fine
        if choice.get("kind") and choice["kind"] != st["kind"]:
            return False, "the screen changed: look at the new one"

    def keys(seq):
        if not stuck.valid_keys(seq):
            return False
        for t in str(seq).split():
            _tmux(cfg, "send-keys", "-t", target, t)
            time.sleep(0.18)
        return True

    def typed(line):
        _tmux(cfg, "send-keys", "-t", target, "C-u")
        _tmux(cfg, "send-keys", "-t", target, "-l", line)
        time.sleep(0.3)
        _tmux(cfg, "send-keys", "-t", target, "Enter")
    lab, txt = choice.get("label"), " ".join(str(choice.get("text") or "").split())
    if lab is not None:
        o = next((x for x in st["options"] if x["label"] == lab), None)
        if not o:
            return False, "that option is not on the screen any more"
        if o.get("text"):
            if o["text"] not in stuck.TEXTS:
                return False, "bad option"
            typed(o["text"])
            what = "typed " + o["text"]
        elif not keys(o.get("key")):
            return False, "bad key"
        else:
            what = "picked \"%s\" (%s)" % (lab[:60], o["key"])
    elif txt:
        if not st.get("free_text"):
            return False, "this screen takes no typed answer"
        if len(txt) > 3000:
            return False, "too long (max 3000 chars)"
        mode = (st.get("free") or {}).get("mode")
        if mode == "row":
            if not keys((st["free"] or {}).get("key")):
                return False, "bad key"
            time.sleep(0.4)
            _tmux(cfg, "send-keys", "-t", target, "-l", txt)
            time.sleep(0.3)
            _tmux(cfg, "send-keys", "-t", target, "Enter")
            what = "typed an answer"
        elif mode == "esc":  # permission: say no, then tell Claude what to do instead (a normal message)
            _tmux(cfg, "send-keys", "-t", target, "Escape")
            time.sleep(1.2)
            return send_to_session(cfg, name, text=txt)
        else:
            return send_to_session(cfg, name, text=txt)
    else:
        return False, "nothing to send"
    mark_answered(name)
    if moved(cfg, name, st):
        return True, what
    if lab is not None and not o.get("text"):
        # 2026-12-10: the screen did not change (keys sent while Claude was still drawing it, or this screen wants the
        # other kind of key). Read it again and press ONE more time: the fresh key for the same row when the cursor
        # moved meanwhile, else the alternative (digit <-> arrows).
        tried = [o.get("key")]
        for _ in range(2):  # at most two more presses: the fresh/same key once, then the alternative once
            now = stuck.detect(_capture(cfg, name, 60))
            o2 = next((x for x in (now or {}).get("options") or [] if x["label"] == lab), None)
            if not (now and o2 and now["kind"] == st["kind"]):
                return True, what
            k2 = o2.get("key") if o2.get("key") not in tried[1:] else None
            if not k2 or (k2 == tried[0] and len(tried) > 1):
                k2 = next((k for k in (o2.get("alt"), o.get("alt")) if k and k not in tried), None)
            if not k2 or not keys(k2):
                break
            tried.append(k2)
            if moved(cfg, name, now):
                return True, what + "; the screen did not change, pressed %s again" % k2 if k2 == tried[0] else \
                    what + "; the screen did not change, pressed %s instead" % k2
        return True, what + " (the screen still shows the same question: check it)"
    return True, what + " (the screen still shows the same question: check it)"


def moved(cfg, name, st, tries=6, gap=0.5):
    """True once the pane no longer shows the stuck screen `st` (gone, or another screen)."""
    for _ in range(tries):
        time.sleep(gap)
        now = stuck.detect(_capture(cfg, name, 60))
        if not now or now["sig"] != st["sig"]:
            return True
    return False


def send_to_session(cfg, name, text=None, key=None, ask=None, stuck_choice=None):
    """Type the owner's answer into a Claude session the same way bridge.submit does (text, Enter, then keep
    pressing Enter while the box still holds it or a "[Pasted text" box, up to 60 s). key = one menu digit."""
    if str(name).startswith("LOGIN-TEAMS-"):  # 2026-12-08: OK on the Teams login item = start the sign-in now
        tl = teams_login(cfg)
        if not tl:
            return False, "Teams is signed in again"
        open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "run", "teams-signin-go"), "w").write(
            str(int(time.time())))
        return True, "starting the Teams sign-in; the Authenticator number follows in Needs you"
    if str(name).startswith("TEAMS-"):  # a Teams ask -> its executor session (local or remote)
        import teams_view
        return teams_view.send(name, str(text or "")) if text else (False, "text only for Teams asks")
    if not SAFE.match(name or "") or name in NOT_CLAUDE:
        return False, "bad session name"
    if name not in tmux_live(cfg):
        return False, name + " is not running on this host"
    if str(name).startswith("ORDER-") and claude_alive(cfg, name) is False:
        # 2026-12-10: only a shell is left in the pane: typing there would run the text as a shell command
        return False, "Claude is not running in %s any more: press Start again (or Resume)" % name
    if ask:  # 2026-12-10 interview mode
        return answer_ask(cfg, name, ask)
    if stuck_choice:  # 2026-12-10 stuck-screen card
        return answer_stuck(cfg, name, stuck_choice)
    target = "=" + name + ":"
    if key in ("Undo", "Interrupt"):  # 2026-12-08: Undo = take back the message just sent (interrupt, clear the box
        # Claude refills, hide it); Interrupt = stop Claude before a new message (Ctrl + Enter): same, nothing hidden
        _tmux(cfg, "send-keys", "-t", target, "Escape")
        sent = " ".join(str(text or "").split())
        for _ in range(6):
            time.sleep(0.7)
            _, pane = _cap_plain(cfg, "-p", "-t", target)
            box = [l for l in pane.splitlines() if l.lstrip().startswith("❯")]
            cur = box[-1].lstrip()[1:].strip() if box else ""
            if cur and ("from the dashboard" in cur or "-dash-" in cur or (sent and sent[:15] in cur)):
                _tmux(cfg, "send-keys", "-t", target, "C-u")  # Claude Code: clear the input line
                continue
            if _ > 1:
                break
        if sent and key == "Undo":
            h = _hidden()
            h.setdefault("_undo", {}).setdefault(str(name), []).append({"t": time.time(), "text": sent[:2000]})
            h["_undo"][str(name)] = h["_undo"][str(name)][-20:]
            with open(HIDDEN + ".tmp", "w") as f:
                json.dump(h, f)
            os.replace(HIDDEN + ".tmp", HIDDEN)
        return True, "cancelled" if key == "Undo" else "interrupted"
    if key is not None:
        if not re.match(r"^(?:[1-9]|Escape)$", str(key)):
            return False, "bad key"
        mark_answered(name)
        rc, out = _tmux(cfg, "send-keys", "-t", target, str(key))
        return rc == 0, ("pressed %s" % key) if rc == 0 else out.strip()[:200]
    raw = str(text or "").strip()
    text = " ".join(raw.split())  # one line: a newline would submit half of it
    if not text:
        return False, "empty"
    if re.match(r"^/[a-zA-Z][\w:-]*(?: .*)?$", raw) and "\n" not in raw and len(raw) < 300:
        return slash_command(cfg, name, target, raw)
    if len(raw) > 8000:
        return False, "too long (max 8000 chars)"
    if len(text) > 600 or "\n" in raw:  # long or multi-line text goes through a file, so it never becomes a paste box
        text = raw
        d = os.path.join(cfg["bot_dir"], "orders")
        os.makedirs(d, exist_ok=True)
        f = os.path.join(d, "%s-dash-%s.md" % (name, time.strftime("%H%M%S")))
        with open(f, "w") as fh:
            fh.write(_dash_header() + "\n\n" + text + "\n")
        text = "Read %s : %s's answer from the dashboard." % (f, _own())
    else:
        text = _dash_prefix() + text
    mark_answered(name)
    rc, out = _tmux(cfg, "send-keys", "-t", target, "-l", text)
    if rc:
        return False, out.strip()[:200]
    time.sleep(0.3)
    _tmux(cfg, "send-keys", "-t", target, "Enter")
    probe = text[:20]
    for _ in range(30):
        time.sleep(2)
        _, pane = _cap_plain(cfg, "-p", "-t", target)
        box = [l for l in pane.splitlines() if l.lstrip().startswith("❯")]
        if not box:
            return True, "sent"
        last = box[-1]
        if "[Pasted text" not in last and probe not in last:
            return True, "sent"
        _tmux(cfg, "send-keys", "-t", target, "C-m")
    return False, "typed, but still sitting unsent in the input box after 60 s (open the session and press Enter)"


def pane(cfg, name, n=40):
    if not SAFE.match(name or ""):
        return {"error": "bad name"}
    live = tmux_live(cfg)
    if name not in live:
        return {"error": name + " is not running on this host"}
    t = _capture(cfg, name, n)
    return {"name": name, "text": "\n".join(t.rstrip("\n").splitlines()[-n:]), "live_s": int(time.time() - live[name])}


HIST_RE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) UTC  (\S+)\s+sent (?:text: (.*?)|key (\d))\s+(?:laptop )?dashboard"
                     r" (?:needs-you|reply)\s*$")
_answered = {}  # session -> the question that was showing when the owner answered (in memory)


def owner_replies(cfg):
    """The owner's own dashboard answers, from the history log the servers already write (no Chat call).
    {session: [(epoch, text)]}, oldest first."""
    import calendar
    out = {}
    path = cfg.get("history")
    if not path:
        return out
    for l in _tail(path, 400):
        m = HIST_RE.match(l)
        if not m:
            continue
        try:
            t = calendar.timegm(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"))
        except ValueError:
            continue
        out.setdefault(m.group(2), []).append((t, (m.group(3) or "").strip() or "pressed " + (m.group(4) or "?")))
    return out


def mark_answered(name):
    c = _pane_cache.get(name)
    if c:
        _answered[name] = (c[1] or {}).get("question") or ""


def _one(t, n=160):
    t = " ".join(str(t or "").split())
    return t if len(t) <= n else t[:n - 1] + "…"


def _short_where(who, where):
    first = (who or "?").split()[0]
    if not where or where.startswith("DM with"):
        return first + " · DM"
    return first + " · " + where


def _followups(cfg, name):
    """Follow-up / related messages chat-orders handed to a worker: orders/<name>-HHMMSS.md after the first
    (task prompt) file. Returns [(mtime, sender, text)], oldest first."""
    files = sorted(f for f in glob.glob(os.path.join(cfg["bot_dir"], "orders", name + "-*.md")) if "-dash-" not in f)
    out = []
    for f in files[1:]:
        try:
            with open(f, errors="replace") as fh:
                t = fh.read(1500)
            mt = os.path.getmtime(f)
        except OSError:
            continue
        m = re.match(r"(?:Follow-up|Related message) from ([^:\n]+?)(?: in [^:\n]*)?:\s*\n?(.*)", t, re.S)
        if m:
            body = m.group(2)
            if t.startswith("Related"):
                body = body.split(":\n", 1)[-1]
            f = _promptfold.fold(t)  # 2026-12-10: drop the "(Reply in thread ...)" wrapper from the preview
            if f and f["text"]:
                body = f["text"]
            out.append((mt, m.group(1).strip(), body.strip()))
    return out


def _card(cfg, name, b, status, live, now, host, mine=None):
    who, where = b.get("sender") or "?", b.get("where") or ""
    note = str(b.get("result") or ((b.get("notes") or [""])[-1]) or "")
    did = re.sub(r"^\d\d:\d\dZ\s*", "", note)
    fu = _followups(cfg, name) if b else []
    upd = _iso_epoch(b.get("updated") or "") or 0
    last_fu = fu[-1] if fu else None
    return {"id": "order:" + name, "kind": "order", "name": name, "who": who, "where": where,
            "short": _short_where(who, where), "ask": _one(_promptfold.clean_ask(b.get("ask")), 200), "ask_full": _promptfold.clean_ask(b.get("ask"))[:600],
            "did": _one(did, 220),
            "followup": ({"from": last_fu[1], "text": _one(last_fu[2], 200), "t": int(last_fu[0])}
                         if last_fu and last_fu[0] > upd - 5 else None),
            "mine": [{"t": t, "text": _one(x, 200)} for t, x in (mine or [])[-3:]],
            "n_followups": len(fu), "t": _iso_epoch(b.get("started") or "") or (live.get(name)),
            "status": status, "host": host, "live": name in live,
            "live_s": int(now - live[name]) if name in live else None}


def chat_thread(cfg, name):
    """Click-only: ONE Chat API GET for the worker's thread (space thread) or DM (messages since the order
    started), through the bots' gchat helper. Returns [{who, t, text}] in chat order."""
    import sys
    b = _board_entry(cfg, name)
    thread = b.get("thread") or ""
    m = re.match(r"^(spaces/[^/]+)(?:/threads/\S+)?$", thread)
    if not m:
        return None, "no Chat thread on the order board"
    space = m.group(1)
    if os.path.join(cfg["bot_dir"], "core") not in sys.path:  # shared modules live in core/ (reorg 2026-12-07)
        sys.path.insert(0, os.path.join(cfg["bot_dir"], "core"))
    import gchat  # the bots' helper (token refresh on 401); never prints the token
    started = _iso_epoch(b.get("started") or "") or (time.time() - 86400)
    since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(started - 600))
    is_dm = (b.get("where") or "").startswith("DM")
    flt = 'createTime > "%s"' % since
    if "/threads/" in thread and not is_dm:
        flt += ' AND thread.name = "%s"' % thread
    try:
        r = gchat.api("GET", space + "/messages", params={"filter": flt, "pageSize": 60, "orderBy": "createTime asc"})
    except Exception as e:
        return None, "Chat read failed: %s" % str(e)[:200]
    names = {}
    try:
        tree = ast.parse(open(os.path.join(cfg["bot_dir"], "bots", "chat_orders.py")).read())
        for n in tree.body:
            if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "SENDERS":
                names = ast.literal_eval(n.value)
    except Exception:
        pass
    owner = getattr(gchat, "OWNER", "")
    out = []
    for msg in r.get("messages", []):
        if msg.get("deletionMetadata") or msg.get("deleteTime"):  # 2026-12-08: deleted (e.g. from the dashboard)
            continue
        uid = (msg.get("sender") or {}).get("name", "")
        who = (_own() + " / bot") if uid == owner else names.get(uid) or (msg.get("sender") or {}).get("displayName") or uid
        out.append({"who": who, "me": uid == owner, "t": _iso_epoch(msg.get("createTime") or ""), "name": msg.get("name"),
                    "text": (msg.get("text") or msg.get("formattedText") or "(attachment / card)")[:4000]})
    return out, None


def _dismissed_path(cfg):
    return cfg.get("dismissed") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "needs-dismissed.json")


def load_dismissed(cfg):
    try:
        with open(_dismissed_path(cfg)) as f:
            d = json.load(f)
        return {k: int(v) for k, v in d.items() if isinstance(v, (int, float))}
    except Exception:
        return {}


def dismiss(cfg, name):
    """The owner's Clear (✓) on a Needs-you item: remember the session's tmux activity stamp. The item comes back
    only once the session has newer activity and asks again. Entries for ended sessions are dropped."""
    if not SAFE.match(name or "") or name in NOT_CLAUDE:
        return False, "bad session name"
    live = tmux_live(cfg)
    keep = lambda k: k in live or (k.startswith("ALARM-") and time.time() - int(k[6:] or 0) < 2 * ALARM_NEED_S) or \
        (k.startswith("LOGIN-TEAMS-") and time.time() - int(k[12:] or 0) < 2 * 86400) or \
        (k.startswith("TEAMS-t") and time.time() - int(k[7:] or 0) < 14 * 86400)
    if (name.startswith("ALARM-") and name[6:].isdigit()) or (name.startswith("LOGIN-TEAMS-") and name[12:].isdigit()) or \
            (name.startswith("TEAMS-t") and name[7:].isdigit()):  # 2026-12-07: an alarm item, not a session
        d = {k: v for k, v in load_dismissed(cfg).items() if keep(k)}
        d[name] = int(time.time())
        p = _dismissed_path(cfg)
        with open(p + ".tmp", "w") as f:
            json.dump(d, f)
        os.replace(p + ".tmp", p)
        return True, "cleared " + name
    if name not in live:
        return False, name + " is not running on this host"
    d = {k: v for k, v in load_dismissed(cfg).items() if keep(k)}
    d[name] = eff_act(cfg, name, live[name])  # 2026-12-05: compaction etc. must not bring it back
    try:  # also remember the question itself, so the same question never returns
        board = {}
        try:
            board = json.load(open(os.path.join(cfg["bot_dir"], "orders", "board.json")))
        except Exception:
            pass
        el = {name: d[name]}
        att = attention(cfg, {name: live[name]}, time.time(), board, el)
        _nd, q, _c, _s = needs_from(name, att.get(name), board.get(name), int(time.time() - live[name]), d[name])
        dismiss_q(cfg, name, q)
    except Exception:
        pass
    p = _dismissed_path(cfg)
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f)
    os.replace(tmp, p)
    return True, "cleared " + name


ALARM_NEED_S = 6 * 3600


def alarm_log(cfg):
    """alert-watcher.log -> [{t, alarm, verdict, summary, thread}] (oldest first). 2026-12-07: + summary/thread lines,
    logged for "Needs attention" verdicts."""
    alerts, cur, last = [], None, None
    for t, l in _lines(_log(cfg, "alert-watcher.log"), 600):
        m = re.match(r"alarm (\S+) (\S+)", l)
        if m:
            cur = {"t": t, "alarm": m.group(1), "verdict": "investigating", "summary": "", "thread": ""}
            alerts.append(cur)
            last = cur
        elif cur and l.startswith("  -> "):
            cur["verdict"] = l[5:].strip()
            cur = None
        elif cur and "already handled" in l:
            cur["verdict"] = "already handled (other host)"
            cur = None
        elif last and l.startswith("  summary: "):
            last["summary"] = l[11:].strip()
        elif last and l.startswith("  thread: "):
            last["thread"] = l[10:].strip()
    return alerts


def teams_login(cfg):
    """run/teams-login.json while the Teams login needs the owner (written by bots/teams_keeper.py), else None."""
    try:
        d = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "run", "teams-login.json")))
    except Exception:
        return None
    if d.get("state") not in ("needs_login", "expiring"):  # expiring = phone copy runs out soon (2026-12-07)
        return None
    try:  # 2026-12-08: the phone keeper is lease-gated, so its file is stale (and not its business) while the phone is standby
        import lease
        if lease.HOST == "phone" and not lease.is_active():
            return None
    except Exception:
        pass
    return d


def teams_login_state(name):
    """2026-12-10 ("I clicked it and nothing happened"): the live sign-in step for the LOGIN-TEAMS-<since> card,
    straight from run/teams-login.json (also once it is ok again, which teams_login() hides).
    -> {phase: waiting|starting|page|approve|checking|signed_in|failed|old, label, number}"""
    try:
        d = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "run", "teams-login.json")))
    except Exception:
        return {"phase": "old", "label": ""}
    since = int(d.get("since") or 0)
    step = str(d.get("step") or "")
    mine = name == "LOGIN-TEAMS-%d" % since
    if d.get("state") == "ok":
        if int(d.get("ok_since") or d.get("t") or 0) >= since - 5:
            return {"phase": "signed_in", "label": "Signed in \u2713"}
        return {"phase": "old", "label": "Teams is signed in."}
    if not mine:
        return {"phase": "old", "label": "This request is old; a newer one is in Waiting for you."}
    if step.startswith("waiting for you:"):
        w = step[len("waiting for you:"):].strip()
        m = re.search(r"did not stick(?:\s*\(([^)]*)\))?|page timed out", w)
        if m:
            why = m.group(1) or ("the page timed out" if "timed out" in w else "status still signed out")
            return {"phase": "failed", "label": "Didn't stick: " + why}
        return {"phase": "waiting", "label": w}
    if d.get("number"):
        return {"phase": "approve", "label": "Approve %s in Authenticator" % d["number"], "number": d["number"]}
    if step == "signed in":
        return {"phase": "checking", "label": "Signed in on the page, checking it sticks\u2026"}
    if step in ("", "starting", "sign-in page starting"):
        return {"phase": "starting", "label": "Starting sign-in\u2026"}
    return {"phase": "page", "label": "Sign-in page open" + ((": " + step) if step not in ("waiting",) else "")}


def login_chat(cfg, name):
    tl = teams_login(cfg) or {}
    if not tl or "LOGIN-TEAMS-%d" % int(tl.get("since") or 0) != name:
        txt = "Teams is signed in again (or this request is old)."
    elif str(tl.get("step", "")).startswith("waiting"):
        txt = ("%s.\n\nNothing is sent to Authenticator until you are here. Tap OK (Needs you row or the notification), "
               "or send anything here: the sign-in starts and the number to approve shows up in Needs you within a minute."
               % tl["step"][len("waiting for you: "):])
    elif tl.get("state") == "expiring" or "on the phone" in str(tl.get("step", "")):
        txt = ("Teams on the phone: %s.\n\nSign in on the phone: open %s in Chrome on the phone. The page fills in your email; "
               "approve the number%s in Microsoft Authenticator. A new session lasts about 24 h. (Or start the laptop: its "
               "keeper signs in and sends the phone a fresh session.)" % (tl.get("step") or tl.get("state"), tl.get("url"),
                                                                           (" " + tl["number"]) if tl.get("number") else ""))
    else:
        txt = (("Approve %s in Microsoft Authenticator.\n\n" % tl["number"]) if tl.get("number") else "") + \
              "Sign-in page (phone or laptop): %s\nStep: %s\n\nIf Authenticator shows nothing, open the page and tap " \
              "'Send another request'. The page closes by itself once you are signed in." % (tl.get("url"), tl.get("step"))
    act = None
    if tl and "LOGIN-TEAMS-%d" % int(tl.get("since") or 0) == name:
        act = {"label": "Start Teams sign-in now", "hint": "Only when you can approve in Authenticator in the next few minutes."} \
            if str(tl.get("step", "")).startswith("waiting") else \
            ({"label": "Send a new sign-in request", "hint": "Approve %s in Authenticator." % tl["number"]} if tl.get("number") else None)
    return {"name": name, "host": cfg.get("host") or "", "live": False, "busy": False, "dialog": None, "transcript": False, "ts": time.time(),
            "order": None, "hint": "", "reset": True, "more": False, "alarm": True, "login_action": act,
            "login_state": teams_login_state(name),
            "items": [{"id": name + ".0", "t": int(tl.get("t") or time.time()), "role": "note", "party": "system",
                       "src": "login", "label": "Teams Login Keeper", "text": txt}]}


def alarm_chat(cfg, name):
    """chat() for an ALARM-<epoch> Needs-you item: one system row with Alarm Triage's verdict."""
    a = next((x for x in alarm_log(cfg) if x["t"] and "ALARM-%d" % int(x["t"]) == name), None)
    if not a:
        return {"name": name, "alarm": True, "error": "alarm not found in the alert-watcher log (older than the log tail)"}
    txt = (a.get("summary") or "(no summary logged)") + "\n\nAlarm: %s\nVerdict: %s%s" % (
        a["alarm"], a["verdict"], ("\nChat thread: " + a["thread"]) if a.get("thread") else "")
    return {"name": name, "host": "", "live": False, "busy": False, "dialog": None, "transcript": False, "ts": time.time(),
            "order": None, "hint": "", "reset": True, "more": False, "alarm": True,
            "items": [{"id": name + ".0", "t": a["t"], "role": "note", "party": "system", "src": "alarm",
                       "label": "Alarm Triage: needs attention", "text": txt}]}


def is_dismissed(name, dismissed, live):
    s = dismissed.get(name)
    return s is not None and name in live and live[name] <= s


# Clear also remembers WHICH question was cleared (a short hash). The same question never comes back, whatever
# activity the session has since (a statusline refresh, a compaction or a resize moves the activity stamp).
SESSION_ASK_MAX_S = 24 * 3600  # an owner session's question older than this is not "waiting on you" any more


def _qkey(q):
    return hashlib.sha1(" ".join(str(q or "").split()).encode()).hexdigest()[:16]


def _dq_path(cfg):
    return _dismissed_path(cfg).replace(".json", "-q.json")


def load_dismissed_q(cfg):
    try:
        with open(_dq_path(cfg)) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def dismiss_q(cfg, name, q):
    if not q:
        return
    d = load_dismissed_q(cfg)
    d[name] = sorted(set((d.get(name) or [])[-19:] + [_qkey(q)]))
    if len(d) > 400:
        d = dict(list(d.items())[-400:])
    p = _dq_path(cfg)
    with open(p + ".tmp", "w") as f:
        json.dump(d, f)
    os.replace(p + ".tmp", p)


def q_dismissed(name, q, dq):
    return bool(q) and _qkey(q) in (dq.get(name) or [])


# ---------------------------------------------------------------------------
# Owner-started workers (2026-12-04): "Continue" on an ended card / "New task". The dashboard only writes a
# request file; chat-orders.py (on the host holding the lease) starts the worker with its own start path.
# ---------------------------------------------------------------------------
REQ_MAX = 8000
REQ_GAP_S = 10


# 2026-12-07 ui2: read state of the chat list ("name@host" -> newest message time seen), kept on BOTH hosts
# (seen_mark is mirrored to the other host by the server), so the phone and laptop pages agree.
def _seen_path(cfg):
    return cfg.get("seen") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "chat-seen.json")


def load_seen(cfg):
    try:
        with open(_seen_path(cfg)) as f:
            d = json.load(f)
        return {k: int(v) for k, v in d.items() if isinstance(v, (int, float))}
    except Exception:
        return {}


_seen_lock = threading.Lock()


def seen_mark(cfg, items):
    """Merge {"name@host": t} (max wins), drop stamps older than 40 days. Returns (ok, msg)."""
    if not isinstance(items, dict):
        return False, "items must be an object"
    with _seen_lock:
        d = load_seen(cfg)
        n = 0
        for k, v in list(items.items())[:400]:
            try:
                v = int(v)
            except (TypeError, ValueError):
                continue
            if isinstance(k, str) and len(k) < 120 and v > d.get(k, 0):
                d[k] = v
                n += 1
        cut = time.time() - 40 * 86400
        d = {k: v for k, v in d.items() if v > cut}
        p = _seen_path(cfg)
        tmp = p + ".tmp"
        with open(tmp, "w") as f:
            json.dump(d, f)
        os.replace(tmp, p)
    return True, "%d marked" % n


def _req_dir(cfg):
    return os.path.join(cfg["bot_dir"], "orders", "requests")


def worker_context(cfg, old):
    """Everything a new worker needs about an earlier order (embedded in the request, so it also works when the
    request runs on the other host): board entry, the full original ask, follow-up files."""
    if not SAFE.match(old or ""):
        return None
    b = _board_entry(cfg, old)
    files = sorted(f for f in glob.glob(os.path.join(cfg["bot_dir"], "orders", old + "-*.md")) if "-dash-" not in f)
    full = ""
    if files:
        try:
            t = open(files[0], errors="replace").read()
            m = re.search(r"\nMessage:\n(.*?)(?:\nCoordination with the other workers|\Z)", t, re.S)
            full = (m.group(1) if m else "").strip()
        except OSError:
            pass
    fus = []
    for f in files[1:]:
        try:
            fus.append([os.path.basename(f), open(f, errors="replace").read(3000)])
        except OSError:
            pass
    if not b and not files:
        return None
    return {"order": old, "sender": b.get("sender"), "where": b.get("where"), "thread": b.get("thread") or "",
            "ask": b.get("ask"), "ask_full": full[:6000], "notes": (b.get("notes") or [])[-12:],
            "result": b.get("result") or "", "started": b.get("started"), "followups": fus[-8:]}


def _pending(cfg):
    """Request files not yet picked up + those started in the last 10 min: [(name, req, picked)]."""
    out, d = [], _req_dir(cfg)
    for path, picked in [(p, False) for p in glob.glob(os.path.join(d, "*.json"))] + \
                        [(p, True) for p in glob.glob(os.path.join(d, "done", "*.json"))
                         if time.time() - os.path.getmtime(p) < 600]:
        try:
            r = json.load(open(path))
        except Exception:
            continue
        nm = r.get("worker") or r.get("name")
        if nm:
            out.append((nm, r, picked))
    return out


def _sched_marker(cfg, name):
    """orders/<ORDER>-scheduled.json written by core/schedules.py when a schedule started this order (x-suffix tolerant)."""
    n = name
    while n.startswith("ORDER-"):
        p = os.path.join(cfg["bot_dir"], "orders", n + "-scheduled.json")
        if os.path.exists(p):
            try:
                return json.load(open(p))
            except Exception:
                return None
        if not n.endswith("x"):
            return None
        n = n[:-1]
    return None


def worker_request(cfg, body, trust_context=False):
    """Validate + queue a request file. Returns (ok, msg, name)."""
    text = str(body.get("text") or "").strip()
    if not text:
        return False, "empty text", None
    if len(text) > REQ_MAX:
        return False, "too long (max %d chars)" % REQ_MAX, None
    old = str(body.get("from") or "")
    if old and not SAFE.match(old):
        return False, "bad order name", None
    d = _req_dir(cfg)
    os.makedirs(d, exist_ok=True)
    last = max([os.path.getmtime(p) for p in glob.glob(os.path.join(d, "*.json")) +
                glob.glob(os.path.join(d, "done", "*.json"))] or [0])
    if time.time() - last < REQ_GAP_S:
        return False, "one request per %d s: wait a moment" % REQ_GAP_S, None
    ctx = None
    if old:
        ctx = body.get("context") if trust_context and isinstance(body.get("context"), dict) else worker_context(cfg, old)
        if not ctx:
            return False, old + " is not on this host's order board", None
    # the name is chosen now so the card can show at once; chat-orders adds an x if it is taken by then
    try:
        brd = json.load(open(os.path.join(cfg["bot_dir"], "orders", "board.json")))
    except Exception:
        brd = {}
    taken = set(tmux_live(cfg)) | {n for n, _, _ in _pending(cfg)} | \
        {n for n, o in brd.items() if time.time() - (_iso_epoch(o.get("started") or "") or 0) < 86400}
    try:  # 2026-12-09: a recurring schedule's home chat keeps its ORDER name for good (core/schedules.py)
        import schedules as _sch
        taken |= _sch.reserved()
    except Exception:
        pass
    try:  # never reuse a name an earlier worker left files under (core/order_names.py)
        import order_names
        name = order_names.pick(taken, os.path.join(cfg["bot_dir"], "orders"))
    except Exception:
        name = time.strftime("ORDER-%H%M")
        while name in taken:
            name += "x"
    cr = body.get("chat_reply")
    lab = clean_label(body.get("label"))
    req = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "name": name, "text": text,
           "chat_reply": None if (old and cr is None) else bool(cr), "context": ctx or {}, "by": "dashboard " + cfg["host"]}
    if body.get("cwd") == "app":  # 2026-12-10: settings / setup / update chats start IN the app folder
        req["cwd"] = "app"
    if body.get("sched") and SAFE.match(str(body.get("sched"))):  # 2026-12-11: started by this schedule (its home)
        req["sched"] = str(body["sched"])
    if lab:  # names2: kept by the dashboard (orders/<ORDER>-name.txt); chat-orders ignores the extra key
        req["label"] = lab
        try:
            set_label(cfg, name, lab)
        except OSError:
            pass
    p = os.path.join(d, "%s-%s.json" % (time.strftime("%Y%m%d%H%M%S"), name))
    with open(p + ".tmp", "w") as f:
        json.dump(req, f, indent=1)
    os.replace(p + ".tmp", p)
    return True, "starting %s" % name, name


def _links(cfg):
    try:
        return json.load(open(os.path.join(cfg["bot_dir"], "orders", "continued.json")))
    except Exception:
        return {}


def _replied(name, q, mine, live):
    """True when the owner answered after the session last did anything, or answered this same question."""
    last = (mine.get(name) or [(0, "")])[-1][0]
    if last and live.get(name) and last >= live[name] - 5:
        return True
    return bool(q) and _answered.get(name) == q


def drop_need(d, name):
    """2026-12-07: patch a CACHED activity payload after needs_clear, so the next page refresh already shows the item
    gone (the forwarded cache would otherwise keep it for 20-60 s). The next real build replaces this anyway."""
    if not isinstance(d, dict):
        return d
    d["needs"] = [n for n in (d.get("needs") or []) if n != name]
    ws = []
    for w in d.get("workers") or []:
        if w.get("name") == name and w.get("status") == "needs you":
            if w.get("kind") == "session":
                continue  # session cards exist only while they wait on the owner
            w["status"] = "idle" if w.get("live") else "ended"
        ws.append(w)
    d["workers"] = ws
    return d


def patch_stuck(d, name, chat):
    """2026-12-10: a fresh /api/chat answer of a live session corrects a CACHED activity payload of the other host, so a
    stuck card answered (from either device) or gone from the pane leaves the list at once, not after the 20-60 s cache."""
    if not isinstance(d, dict) or not isinstance(chat, dict) or not chat.get("live") or chat.get("error"):
        return d
    for w in d.get("workers") or []:
        if w.get("name") != name or not w.get("live"):
            continue
        w["stuck"] = chat.get("stuck") or None
        if not chat.get("stuck") and not chat.get("dialog") and w.get("status") == "needs you" and w.get("src") == "dialog":
            w["status"] = "working" if chat.get("busy") else "idle"
            w["question"] = ""
            d["needs"] = [n for n in (d.get("needs") or []) if n != name]
    return d


def build(cfg):
    now = time.time()
    _STATE_CFG["cfg"] = cfg
    live = tmux_live(cfg)
    elive = eff_live(cfg, live)  # 2026-12-05: last REAL activity (transcript), not compaction/footer redraws
    host = cfg["host"]
    names = _co_names(cfg["bot_dir"])

    # 1. chat-orders conversations: one card per ORDER worker (board, 24 h) + live ORDER-* not on it.
    #    Cheap: board.json + a stat/glob of orders/<name>-*.md (follow-ups) per card; no Chat call here.
    board = {}
    try:
        board = json.load(open(os.path.join(cfg["bot_dir"], "orders", "board.json")))
    except Exception:
        pass
    workers = []
    mine = owner_replies(cfg)
    # 2026-12-07: the board keeps 24 h; ended orders of the last WINDOW_DAYS (60) days come from orders/archive.json
    if board:
        try:
            _arch_mod(cfg).upsert({n: o for n, o in board.items() if n.startswith("ORDER-")})
        except Exception:
            pass
    arch = archive(cfg)
    # a live ORDER session started after its board entry was closed (resumed / restarted by hand): active again
    stale = [n for n, b in board.items() if n in live and b.get("status") in ("done", "ended")]
    if stale:
        made = _created(cfg)
        for n in stale:
            if made.get(n, 0) > (_iso_epoch(board[n].get("updated") or "") or 0) + 5:
                if board_reactivate(cfg, n, "session is running again: board set back to active"):
                    board[n]["status"] = "active"
    for name, b in board.items():
        if not name.startswith("ORDER-"):
            continue
        st = _state(name, live, now) or ("done" if b.get("status") == "done" else "ended")
        c = _card(cfg, name, b, st, elive, now, host, mine.get(name))
        c["upd"] = _iso_epoch(b.get("updated") or "") or 0  # 2026-12-07: board updated time (Home workers table)
        if name in elive:
            c["act"] = int(elive[name] or 0)  # last REAL activity (transcript), see eff_act
        if name not in live:  # 2026-12-04 Resume: the conversation still exists?
            # stopped without finishing: still "active", or "ended" by order-board without a result
            lt, c["resumable"] = _last_t(cfg, name, b)
            # 2026-12-07 (radar): last real activity of an ended worker = its transcript's last user/assistant
            # message (_last_t); never the transcript mtime or a cleanup's board update
            c["act"] = int(lt or 0)
            c["stop"] = stop_kind(cfg, name, b, lt)
            c["crashed"] = c["stop"] == "crash"
            try:
                c["resumed"] = json.load(open(os.path.join(cfg["bot_dir"], "orders", name + "-resumed.json")))["t"]
            except Exception:
                pass
        else:
            try:
                c["resumed"] = json.load(open(os.path.join(cfg["bot_dir"], "orders", name + "-resumed.json")))["t"]
            except Exception:
                pass
        workers.append(c)
    pend = {n: (r, picked) for n, r, picked in _pending(cfg)}
    # 2026-12-07 (radar): archive records without "last" get it once from their transcript (stored in the archive)
    todo = [n for n, a in arch.items() if not a.get("last") and n not in board and n not in live
            and a.get("status") != "active" and n.startswith("ORDER-")]
    if todo:
        try:
            got = _arch_mod(cfg).fill_last(todo)
            for n, v in got.items():
                arch[n] = dict(arch[n], last=v)
        except Exception:
            pass
    for name, a in arch.items():  # light cards: no transcript lookup, no pane, short reply
        if name in board or name in live or name in pend or not name.startswith("ORDER-"):
            continue
        st = "done" if a.get("status") == "done" else "ended"
        c = _card(cfg, name, a, st, elive, now, host, mine.get(name))
        c["upd"] = _iso_epoch(a.get("updated") or "") or 0
        # last real message (archive "last"); ended/updated only for records without a transcript
        c["act"] = _iso_epoch(a.get("last") or "") or _iso_epoch(a.get("ended") or a.get("updated") or "") or c["upd"]
        c["arch"] = True
        c["resumable"] = os.path.exists(os.path.join(cfg["bot_dir"], "orders", name + "-session.json"))
        c["stop"] = "finished" if st == "done" or a.get("result") else "stopped"
        c["crashed"] = False
        c["has_thread"] = bool(a.get("thread"))
        workers.append(c)
    for name, act in live.items():
        if name.startswith("ORDER-") and name not in board:
            # 2026-12-10 (ORDER-2255): "starting" only until its task reached Claude (a transcript exists); a live
            # order that already talks is a normal conversation, also inside the request's 10 min window and with no
            # board entry
            starting = name in pend and not find_transcript(cfg, name)
            c = _card(cfg, name, arch.get(name) or {}, "starting" if starting else _state(name, live, now), elive, now,
                      host, mine.get(name))
            if name in pend:
                c.update(who=_own(), short=_own() + " · dashboard", ask=_one(_promptfold.clean_ask(pend[name][0].get("text")), 200))
            c["act"] = int(elive.get(name) or 0)
            workers.append(c)
    for name, (r, picked) in pend.items():  # 2026-12-04: queued, not yet a tmux session
        if name in live or name in board or str(r.get("result", "")).startswith("failed"):
            continue
        if picked and r.get("at") and now - (_iso_epoch(r["at"]) or now) > 90 and not find_transcript(cfg, name):
            continue  # 2026-12-10: picked up, but its tmux session is gone and nothing was saved: a "could not start"
            #           card below, not "starting" for the rest of the 10 min window
        c = _card(cfg, name, {}, "starting", live, now, host)
        c.update(who=_own(), short=_own() + " · dashboard", ask=_one(_promptfold.clean_ask(r.get("text")), 200),
                 t=_iso_epoch(r.get("ts") or "") or int(now))
        workers.append(c)
    # 2026-12-10: a dashboard order whose Claude exited before it wrote anything (no board entry, no transcript, no
    # tmux session) stays visible for 24 h as an ended card with its request text, so it can be started again,
    # archived or deleted (it used to vanish 10 min after the request, or show as an empty person card)
    have = {w["name"] for w in workers}
    for p in glob.glob(os.path.join(_req_dir(cfg), "done", "*.json")):
        try:
            if now - os.path.getmtime(p) > 86400:
                continue
            r = json.load(open(p))
        except Exception:
            continue
        name = r.get("worker") or r.get("name") or ""
        if not str(name).startswith("ORDER-") or name in have or name in live or name in board or name in arch:
            continue
        if find_transcript(cfg, name):
            continue
        c = _card(cfg, name, {}, "ended", live, now, host)
        c.update(who=_own(), short=_own() + " · dashboard", ask=_one(_promptfold.clean_ask(r.get("text")), 200),
                 t=_iso_epoch(r.get("ts") or "") or int(now), resumable=False, stop="stopped", crashed=False,
                 nostart=True, startp="Could not start: Claude had not saved anything yet")
        c["act"] = c["t"]
        have.add(name)
        workers.append(c)
    for w in workers:  # 2026-12-10: the step a starting worker is on, for the chat list row
        if w.get("name") in pend and w.get("status") in ("starting", "working", "idle"):
            sp = start_progress(cfg, w["name"], live, light=w["status"] == "starting")
            if sp and (sp["active"] or sp.get("fail")):
                w["startp"] = startprog.short(sp)
    links = _links(cfg)
    back = {v: k for k, v in links.items()}
    for w in workers:
        ctx = (pend.get(w["name"]) or [{}])[0].get("context") or {}
        w["from"] = links.get(w["name"]) or ctx.get("order")
        w["next"] = back.get(w["name"]) or next((n for n, (r, _) in pend.items()
                                                 if (r.get("context") or {}).get("order") == w["name"]), None)
    # needs-you: idle Claude sessions waiting for the owner (pane read only when idle + changed)
    att = attention(cfg, live, now, board, elive)
    dis = load_dismissed(cfg)
    dq = load_dismissed_q(cfg)
    needs = []
    for w in workers:
        if w["status"] not in ("working", "idle"):
            continue
        b = board.get(w["name"])
        nd, q, ctx, src = needs_from(w["name"], att.get(w["name"]), b, w["live_s"], elive.get(w["name"]))
        if nd and (is_dismissed(w["name"], dis, elive) or q_dismissed(w["name"], q, dq)):  # the owner pressed Clear and nothing happened since
            nd = False
            w["cleared"] = True
        # 2026-12-08 (ORDER-1846): a board-note ask is answered when the owner replied after the note was written,
        # also while the worker is busy (its activity is always newer than the reply, so _replied alone never fires)
        if nd and src == "order-board note":
            ne = _note_epoch(latest_note(b), (b or {}).get("updated"))
            last = (mine.get(w["name"]) or [(0, "")])[-1][0]
            if ne and last and last >= ne - 30:
                nd = False
                w["answered"] = True
        if nd and _replied(w["name"], q, mine, elive):
            # the owner already answered this question: not waiting any more. 2026-12-05: keep the real state
            # (transcript/pane), never a made-up "working": an answered worker that is idle is idle.
            nd = False
            w["status"] = "done" if (b or {}).get("status") == "done" and w["status"] != "working" else w["status"]
            w["answered"] = True
        if nd:
            w.update(status="needs you", question=q, context=ctx, src=src,
                     options=(att.get(w["name"]) or {}).get("options") or [],
                     stuck=(att.get(w["name"]) or {}).get("stuck") if src == "dialog" else None)
            needs.append(w["name"])
        elif w["status"] == "idle" and b and b.get("status") == "done":
            w["status"] = "done"
    for name, info in att.items():
        if name.startswith("ORDER-") or not info.get("claude"):
            continue
        nd, q, ctx, src = needs_from(name, info, None, int(now - elive[name]), elive[name])
        if nd and now - elive[name] > SESSION_ASK_MAX_S:
            nd = False
        if nd and not _replied(name, q, mine, elive) and not is_dismissed(name, dis, elive) and not q_dismissed(name, q, dq):
            c = _card(cfg, name, {}, "needs you", elive, now, host, mine.get(name))
            c.update(kind="session", who=_own(), short=_own() + " · " + name, ask="", did="", question=q, context=ctx,
                     src=src, options=info.get("options") or [], stuck=info.get("stuck") if src == "dialog" else None,
                     t=elive[name])
            workers.append(c)
            needs.append(name)
    for w in workers:  # 2026-12-04: the worker's last reply (cached per activity stamp)
        if w["kind"] in ("order", "session") and w["status"] != "starting":
            try:
                r = last_reply(cfg, w["name"], live, elive)
            except Exception:
                r = None
            if r:
                last_mine = max([m["t"] for m in w.get("mine") or []] or [0])
                rt = r.get("t") or 0
                w["reply"] = dict(r, new=bool(rt and (rt > last_mine if last_mine else now - rt < 7200)))
                if w.get("arch"):
                    w["reply"].update(text=_one(r.get("text"), 400), new=False)
    for w in workers:
        b = board.get(w["name"]) or {}
        fin = _iso_epoch(b.get("updated") or "") or w["t"] or now
        # 2026-12-04: a done order goes under "Show older" 2 h after its last board update
        w["old"] = (not w.get("live")) and (w["status"] == "ended" and not w.get("crashed")) or \
            (not w.get("live")) and (now - (w["t"] or now)) > 86400 or \
            (not w.get("live")) and (w["status"] != "needs you" and b.get("status") == "done" and now - fin > 7200)
    for w in workers:  # an owner-started continuation belongs to the teammate it is about
        if w["kind"] == "order":
            b = board.get(w["name"]) or arch.get(w["name"]) or {}
            ab = _about(dict(b, **({"about": (arch.get(w["name"]) or {}).get("about")} if arch.get(w["name"]) else {})))
            if ab:
                w["about"] = ab
            w["has_thread"] = bool(b.get("thread"))
    for w in workers:  # 2026-12-05: why working / when it finished, for every live session
        if w.get("live") and w["status"] in ("working", "idle", "done"):
            w["hint"] = state_hint(w["name"])
    for w in workers:  # 2026-12-07: short title for lists (full ask stays in "ask" for tooltips/details)
        w["title"] = custom_title(cfg, w["name"]) or short_title(w.get("ask_full") or w.get("ask")) or w["name"]
        w.pop("ask_full", None)
    sn = _sess_names(cfg)
    plab = {n: clean_label(r.get("label")) for n, (r, _) in pend.items() if r.get("label")}
    for w in workers:  # 2026-12-07 scheduled orders: clock icon (marker orders/<ORDER>-scheduled.json, core/schedules.py)
        if w.get("kind") == "order" and str(w.get("name", "")).startswith("ORDER-"):
            try:
                mk = _sched_marker(cfg, w["name"])
            except Exception:
                mk = None
            if mk:
                w["sched"] = mk.get("title") or mk.get("id") or "scheduled"
    for w in workers:  # names2: the name the owner gave this task/session -> shown as "<owner> (Name)"
        if w["kind"] in ("order", "session"):
            # a queued request carries its name until the worker exists (chat-orders may add an x to the ORDER name)
            w["label"] = order_label(cfg, w["name"], sn) or plab.get(w["name"], "")
            if w["label"] and w["name"] in plab and not os.path.exists(os.path.join(cfg["bot_dir"], "orders", w["name"] + "-name.txt")):
                try:  # chat-orders started it under another name (ORDER-1830x): keep the name with the real order
                    set_label(cfg, w["name"], w["label"])
                except OSError:
                    pass
    order = {"needs you": 0, "starting": 1, "working": 1, "idle": 1, "done": 2, "ended": 3}
    workers.sort(key=lambda w: (order.get(w["status"], 5), -(w["t"] or 0)))

    # 2. gchat-bridge: owner's "cc"/"/" messages from the notes space typed into a named Claude session
    gchat = []
    for t, l in _lines(_log(cfg, "gchat-bridge.log"), 400):
        m = re.match(r"gchat msg (.+?) -> (\S+)$", l)
        if m and not l.startswith("gchat msg already"):
            sess = m.group(2)
            gchat.append({"id": "session:%s:%s" % (sess, t), "kind": "session", "name": sess,
                          "who": _own() + " (notes)", "where": "notes space", "ask": m.group(1).strip("'\"")[:120],
                          "t": t, "status": _state(sess, live, now) or "ended", "host": host})
    gchat = gchat[-10:][::-1]

    # 3. instruction-space bots: generic log rows (the key stays "instr" for older clients / remote merge).
    #    Any bot listed in config/bot-host.json "instr_logs" ({"<bot>": "<file>.log"}) shows its last lines here.
    instr, ws = [], {}
    try:
        il = (config.load_json("bot-host", {}) or {}).get("instr_logs") or {}
    except Exception:
        il = {}
    for bot, fn in il.items():
        for t, l in _lines(_log(cfg, fn), 600):
            instr.append({"t": t, "bot": bot, "text": l[:140]})
    instr.sort(key=lambda i: i["t"] or 0)
    instr = [dict(i, id="log:%s:%d" % (i["bot"], n), kind="log", name=i["bot"], host=host)
             for n, i in enumerate(instr[-10:][::-1])]

    # 4. alert-watcher: alarms and the verdict line that follows each one
    alerts = alarm_log(cfg)
    # An alarm Alarm Triage tagged the owner on ("Needs attention", verdict serious) is a Needs-you item
    # for 6 h, until it is cleared. Card name ALARM-<epoch>; its chat shows the summary (chat()).
    for a in alerts:
        if a["verdict"] != "serious" or not a["t"] or now - a["t"] > ALARM_NEED_S:
            continue
        nm = "ALARM-%d" % int(a["t"])
        if nm in dis:
            continue
        c = _card(cfg, nm, {}, "needs you", {}, now, host)
        q = a.get("summary") or (a["alarm"] + " needs attention")
        c.update(id="alarm:" + nm, kind="alarm", who="Alarm Triage", short="Alarm Triage · " + a["alarm"], where="alarm space",
                 ask=a["alarm"], title="Alarm: " + a["alarm"], question=q, context="", src="alarm", t=a["t"], act=a["t"],
                 live=False, live_s=int(now - a["t"]))
        workers.append(c)
        needs.append(nm)
    # Teams Login Keeper (bots/teams_keeper.py) says the Teams login is out
    tl = teams_login(cfg)
    if tl:
        nm = "LOGIN-TEAMS-%d" % int(tl.get("since") or 0)
        if nm not in dis:
            q = ("Teams signed out%s. Tap OK when you can approve in Authenticator: I start the sign-in then." % (
                    " on the phone" if tl.get("state") == "expiring" or "on the phone" in str(tl.get("step", "")) else "")) \
                if str(tl.get("step", "")).startswith("waiting") else \
                ("Teams on the phone: approve %s in Microsoft Authenticator" % tl["number"]) if tl.get("number") and \
                "on the phone" in str(tl.get("step", "")) else \
                ("Teams on the phone %s" % tl.get("step")) if tl.get("state") == "expiring" or "on the phone" in str(tl.get("step", "")) else \
                ("Teams signed out: approve %s in Microsoft Authenticator" % tl["number"]) if tl.get("number") else \
                "Teams signed out: open the sign-in page (%s)" % (tl.get("step") or "starting")
            c = _card(cfg, nm, {}, "needs you", {}, now, host)
            t0 = int(tl.get("t") or tl.get("since") or now)
            c.update(id="login:" + nm, kind="alarm", who="Teams Login Keeper", short="Teams Login Keeper · sign in",
                     where=host, ask="Teams sign-in", title=("Teams on the phone: sign in" if tl.get("state") == "expiring" or "on the phone" in str(tl.get("step", "")) else "Teams: sign in again"), question=q, context="",
                     src="login", t=t0, act=t0, live=False, live_s=int(now - t0))
            workers.append(c)
            needs.append(nm)
    # A worker could not start: Claude is not logged in for its config dir (core/claude_login.py)
    try:
        _safety()
        import claude_login
        for k, e in sorted(claude_login.needs().items()):
            nm = "LOGIN-CLAUDE-%d" % int(e.get("since") or 0)
            if nm in dis:
                continue
            waiting = ", ".join(e.get("waiting") or [])
            q = e.get("hint") or "Claude is not logged in"
            c = _card(cfg, nm, {}, "needs you", {}, now, host)
            t0 = int(e.get("t") or e.get("since") or now)
            c.update(id="login:" + nm, kind="alarm", who="Claude login", short="Claude login · " + str(e.get("where")),
                     where=str(e.get("where") or host), ask="Claude login", title="Claude is not logged in",
                     question=q + ((" Waiting: " + waiting + ".") if waiting else ""), context="",
                     src="login", t=t0, act=t0, live=False, live_s=int(now - t0))
            workers.append(c)
            needs.append(nm)
    except Exception:
        pass
    # Teams asks (bots/teams_mediator.py) are order cards like Chat ones
    try:
        import teams_view
        tc, tn = teams_view.cards(now, host, dis)
        workers.extend(tc)
        needs.extend(tn)
    except Exception:
        pass
    alerts = [{"id": "log:alert:%d" % n, "kind": "log", "name": "alert", "host": host, "t": a["t"],
               "text": "%s -> %s" % (a["alarm"], a["verdict"])} for n, a in enumerate(alerts[-10:][::-1])]

    sessions = [{"name": n, "host": host, "act": elive.get(n, a), "working": _state(n, live, now) == "working", "hint": state_hint(n),
                 "label": order_label(cfg, n, sn)}
                for n, a in sorted(live.items()) if n not in NOT_CLAUDE]
    workers, needs, archived = split_archived(cfg, workers, needs)
    return {"host": host, "needs": needs, "workers": workers, "gchat": gchat, "instr": instr, "ws": ws, "alerts": alerts,
            "sessions": sessions, "ts": int(now), "seen": load_seen(cfg), "archived": archived}


# ---------------------------------------------------------------------------
# 2026-12-10: Archive / Delete a chat (the chat's ... menu, the chat list row, a person-view card, a multiview pane)
# Archive = hidden from Chats, Needs you and Home, everything kept; "Archived (N)" at the bottom of the chat list
# restores it. Stored per host in orders/archived.json {name: epoch}.
# Delete = the tmux session is closed, the order leaves the board + archive lists, its orders/<O>-* files (+ run
# script, requests) move to orders/trash/<epoch>-<O>/ (kept 7 days, restorable by moving them back), the Claude
# transcript stays unless the owner ticked "also delete the transcript". Only ORDER-* chats; never the owner's main
# sessions (MAIN, KEEPER, GLOBAL*, LAPTOP and every other named session).
# ---------------------------------------------------------------------------
TRASH_DAYS = 7
PROTECTED_RE = re.compile(r"^(?:GLOBAL\d*|LAPTOP|KEEPER|MAIN)$")  # named sessions never start with ORDER- anyway


def _archived_path(cfg):
    return os.path.join(cfg["bot_dir"], "orders", "archived.json")


def load_archived(cfg):
    try:
        d = json.load(open(_archived_path(cfg)))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save_archived(cfg, d):
    p = _archived_path(cfg)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp", "w") as f:
        json.dump(d, f)
    os.replace(p + ".tmp", p)


def can_remove(name):
    """Archive/Delete are for ORDER-* chats only, never a main session."""
    return bool(SAFE.match(name or "")) and str(name).startswith("ORDER-") and not PROTECTED_RE.match(name)


def split_archived(cfg, workers, needs):
    """(workers, needs, archived cards) with every archived ORDER taken out of workers + needs."""
    arc = load_archived(cfg)
    if not arc:
        return workers, needs, []
    keep, out = [], []
    for w in workers:
        if w.get("name") in arc and str(w.get("name")).startswith("ORDER-"):
            out.append(dict(w, archived_at=arc[w["name"]]))
        else:
            keep.append(w)
    gone = {w["name"] for w in out}
    return keep, [n for n in needs if n not in gone], out


def archive_order(cfg, name, on=True):
    if not can_remove(name):
        return False, "only ORDER chats can be archived"
    d = load_archived(cfg)
    if on:
        d[name] = int(time.time())
    else:
        d.pop(name, None)
    _save_archived(cfg, d)
    return True, ("archived " if on else "restored ") + name


def _busy_now(cfg, name):
    try:
        return pane_state(_capture(cfg, name, 40)).get("state") == "working"
    except Exception:
        return False


def _purge_trash(cfg):
    t = os.path.join(cfg["bot_dir"], "orders", "trash")
    for d in glob.glob(os.path.join(t, "*")):
        try:
            if time.time() - os.path.getmtime(d) > TRASH_DAYS * 86400:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass


def delete_order(cfg, name, transcript=False, force=False):
    """Returns (ok, msg, extra). extra = {"confirm": "working"} when the session is busy and force is not set."""
    if not can_remove(name):
        return False, "only ORDER chats can be deleted (never a main session)", {}
    od = os.path.join(cfg["bot_dir"], "orders")
    live = name in tmux_live(cfg)
    if live and not force and _busy_now(cfg, name):
        return False, "%s is working right now: confirm again to stop it and delete" % name, {"confirm": "working"}
    tx = find_transcript(cfg, name) if transcript else None
    if live:
        _tmux(cfg, "kill-session", "-t", "=" + name)
    stamp = "%d-%s" % (int(time.time()), name)
    dest = os.path.join(od, "trash", stamp)
    moved = 0
    files = glob.glob(os.path.join(od, name + "-*")) + glob.glob(os.path.join(od, name + ".*")) + \
        [os.path.join(cfg["bot_dir"], "run-%s.sh" % name)] + \
        [p for p in glob.glob(os.path.join(_req_dir(cfg), "*-%s.json" % name)) +
         glob.glob(os.path.join(_req_dir(cfg), "done", "*-%s.json" % name))]
    for f in files:
        # ORDER-1234x is another order: only "<name>-..." / "<name>." files and exact request names
        if not os.path.isfile(f):
            continue
        os.makedirs(dest, exist_ok=True)
        rel = os.path.relpath(f, cfg["bot_dir"]).replace(os.sep, "__")
        os.replace(f, os.path.join(dest, rel))
        moved += 1
    for j in ("board.json", "archive.json"):
        p = os.path.join(od, j)
        if os.path.exists(p):
            try:  # in place, under the same flock order-board.py takes on board.json (never a rename: a writer
                # waiting on the old inode would write the order back)
                import fcntl
                with open(p, "r+") as lk:
                    fcntl.flock(lk, fcntl.LOCK_EX)
                    d = json.loads(lk.read() or "{}")
                    if isinstance(d, dict) and d.pop(name, None) is not None:
                        lk.seek(0)
                        lk.truncate()
                        lk.write(json.dumps(d, indent=1))
            except Exception:
                pass
    arc = load_archived(cfg)
    if arc.pop(name, None) is not None:
        _save_archived(cfg, arc)
    gone_tx = False
    if tx and os.path.isfile(tx):
        try:
            os.remove(tx)
            gone_tx = True
        except OSError:
            pass
    _tx_cache.pop((cfg["bot_dir"], name), None)
    _purge_trash(cfg)
    msg = "deleted %s (%d file%s in orders/trash/%s for %d days%s)" % (
        name, moved, "" if moved == 1 else "s", stamp, TRASH_DAYS, "; transcript deleted" if gone_tx else "")
    return True, msg, {"trash": stamp}


# ---------------------------------------------------------------------------
# Transcripts, last reply, chat view (2026-12-04 phase 4). A tmux session -> its Claude Code transcript JSONL:
#  1. orders/<S>-session.json written by chat-orders at start (claude --session-id),
#  2. the Claude process under the pane: <config>/sessions/<pid>.json has sessionId + cwd (main sessions too),
#  3. ORDER-* only: the newest transcript whose FIRST user message points at orders/<S>-*.md.
# All reads are cached (per activity stamp / file size+mtime), so an idle session costs nothing.
# ---------------------------------------------------------------------------
HOME = os.path.expanduser("~")
_tx_cache = {}      # name -> (path or None, checked_at)
_parse_cache = {}   # path -> (size, mtime, items)
_reply_cache = {}   # name -> (stamp, reply)
TAIL_BYTES = 900 * 1024


def _config_dirs():
    """Claude config dirs to search for transcripts: config/owner.json claude_config_dirs (else CLAUDE_CONFIG_DIR or
    ~/.claude), plus ~/.claude if it exists."""
    out = []
    for d in config.claude_dirs() + [os.path.join(HOME, ".claude")]:
        if d not in out and os.path.isdir(d):
            out.append(d)
    return out


def _enc(cwd):
    return re.sub(r"[^A-Za-z0-9]", "-", cwd)


def _tx_path(cdir, sid, cwd=None):
    if cwd:
        p = os.path.join(cdir, "projects", _enc(cwd), sid + ".jsonl")
        if os.path.exists(p):
            return p
    g = glob.glob(os.path.join(cdir, "projects", "*", sid + ".jsonl"))
    return g[0] if g else None


def _descendants(root):
    kids = {}
    for st in glob.glob("/proc/[0-9]*/stat"):
        try:
            with open(st) as f:
                t = f.read()
            pid, ppid = int(st.split("/")[2]), int(t[t.rindex(")") + 2:].split()[1])
            kids.setdefault(ppid, []).append(pid)
        except (OSError, ValueError, IndexError):
            continue
    out, todo = [], [root]
    while todo and len(out) < 400:
        p = todo.pop()
        out.append(p)
        todo += kids.get(p, [])
    return out


def _first_user_text(path, limit=200):
    try:
        with open(path, errors="replace") as f:
            for i, l in enumerate(f):
                if i > limit:
                    break
                if '"type":"user"' not in l and '"type": "user"' not in l:
                    continue
                try:
                    x = json.loads(l)
                except ValueError:
                    continue
                if x.get("type") == "user" and not x.get("isMeta"):
                    return _content_text((x.get("message") or {}).get("content"))
    except OSError:
        pass
    return ""


def find_transcript(cfg, name):
    if not SAFE.match(name or ""):
        return None
    ck = (cfg["bot_dir"], name)  # 2026-12-07: a synced peer copy may share the name with a local order
    c = _tx_cache.get(ck)
    if c and time.time() - c[1] < (300 if c[0] and os.path.exists(c[0]) else (c[2] if len(c) > 2 else 120)):
        return c[0]
    path, fresh = None, False
    try:  # 1. recorded at start
        sj = os.path.join(cfg["bot_dir"], "orders", name + "-session.json")
        r = json.load(open(sj))
        path = _tx_path(r["config_dir"], r["session_id"], r.get("cwd"))
        # fable2: a worker that has just started has its session recorded but NO transcript file until its first
        # message is in. Caching that "none" for 120 s hid the first message(s) for up to 2 minutes (and a reload
        # in that window dropped the optimistic bubble). Look again after 4 s while the record is young.
        fresh = not path and time.time() - max(float(r.get("started") or 0), os.path.getmtime(sj)) < 900
    except Exception:
        pass
    if not path and cfg.get("peer"):  # synced copy: only its recorded session counts
        _tx_cache[ck] = (None, time.time())
        return None
    if not path and name.startswith("ORDER-") and not fresh and \
            glob.glob(os.path.join(_req_dir(cfg), "*-" + name + ".json")) + \
            [q for q in glob.glob(os.path.join(_req_dir(cfg), "done", "*-" + name + ".json"))
             if time.time() - os.path.getmtime(q) < 600]:
        # 2026-12-10: a worker that is still starting (request queued / just picked, no session record yet): no
        # costly discovery, and never cache "none" for 120 s (that hid its first messages for up to 2 minutes)
        _tx_cache[ck] = (None, time.time(), 2)
        return None
    if not path:  # 2. the Claude process in the pane
        rc, out = _tmux(cfg, "list-panes", "-t", "=" + name + ":", "-F", "#{pane_pid}")
        if rc == 0 and out.strip().split()[0:1] and out.strip().split()[0].isdigit():
            pids = _descendants(int(out.split()[0]))
            for cdir in _config_dirs():
                for pid in pids:
                    sf = os.path.join(cdir, "sessions", "%d.json" % pid)
                    if os.path.exists(sf):
                        try:
                            r = json.load(open(sf))
                            path = _tx_path(cdir, r["sessionId"], r.get("cwd"))
                        except Exception:
                            path = None
                        if path:
                            break
                if path:
                    break
    if not path and fresh:  # its own transcript appears with the first message: no costly discovery, short memory
        _tx_cache[ck] = (None, time.time(), 4)
        return None
    if not path and name.startswith("ORDER-"):  # 3. discovery by the task-prompt pointer
        cands = []
        for cdir in _config_dirs():
            cands += glob.glob(os.path.join(cdir, "projects", "*", "*.jsonl"))
        cands = [p for p in cands if time.time() - os.path.getmtime(p) < 3 * 86400]
        for p in sorted(cands, key=os.path.getmtime, reverse=True)[:150]:
            if "orders/" + name + "-" in _first_user_text(p):
                path = p
                break
    _tx_cache[ck] = (path, time.time())
    if path and not cfg.get("peer"):
        _remember_session(cfg, name, path)
    return path


def _tx_cwd(path):
    """The cwd a transcript was recorded in (first line that carries one)."""
    try:
        with open(path, errors="replace") as f:
            for i, l in enumerate(f):
                if i > 400:
                    break
                m = re.search(r'"cwd":"([^"]+)"', l)
                if m:
                    return m.group(1)
    except OSError:
        pass
    return None


def _remember_session(cfg, name, path):
    """2026-12-04 Resume: keep orders/<S>-session.json for every session whose transcript we found (main sessions
    too), so a session killed by a crash can be resumed later with the same conversation."""
    f = os.path.join(cfg["bot_dir"], "orders", name + "-session.json")
    sid = os.path.basename(path)[:-6]
    cdir = os.path.dirname(os.path.dirname(os.path.dirname(path)))
    try:
        r = json.load(open(f))
        if r.get("session_id") == sid:
            return
    except Exception:
        pass
    try:
        with open(f + ".tmp", "w") as fh:
            json.dump({"session_id": sid, "config_dir": cdir, "cwd": _tx_cwd(path) or HOME, "found": int(time.time())}, fh)
        os.replace(f + ".tmp", f)
    except OSError:
        pass


_resume_rate = {}


def board_reactivate(cfg, name, note=None):
    """Set an order's board entry back to status "active" (notes kept, result stays a string) under the same flock
    order-board.py uses, so a resumed/restarted worker shows as live again."""
    import fcntl
    path = os.path.join(cfg["bot_dir"], "orders", "board.json")
    try:
        with open(path, "a+") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            f.seek(0)
            raw = f.read()
            d = json.loads(raw) if raw.strip() else {}
            o = d.get(name)
            ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            if not o:  # 2026-12-09: the board keeps 24 h; a resumed older order (e.g. a schedule's home chat) is rebuilt from the archive
                try:
                    a = (json.load(open(os.path.join(cfg["bot_dir"], "orders", "archive.json"))) or {}).get(name)
                except Exception:
                    a = None
                if not a:
                    return False
                o = d[name] = {"sender": a.get("sender") or "?", "where": a.get("where") or "?", "thread": a.get("thread") or "",
                               "ask": a.get("ask") or "", "status": "active", "keys": [], "notes": [], "result": "",
                               "started": a.get("started") or ts, "updated": ts}
            o["status"] = "active"
            o["result"] = str(o.get("result") or "")
            o.setdefault("notes", [])
            if note:
                o["notes"].append(ts[11:16] + "Z " + note)
            o["updated"] = ts
            f.seek(0)
            f.truncate()
            json.dump(d, f, indent=1)
        return True
    except Exception:
        return False


def _created(cfg):
    rc, out = _tmux(cfg, "list-sessions", "-F", "#{session_name} #{session_created}")
    res = {}
    for l in out.splitlines() if rc == 0 else []:
        p = l.split()
        if len(p) == 2 and p[1].isdigit():
            res[p[0]] = int(p[1])
    return res


def _safety():
    """core/safety.py (the servers put core/ on sys.path; tests may not)."""
    try:
        import safety
    except ImportError:
        sys.path.insert(1, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "core"))
        import safety
    return safety


def resume_profile(cfg, name):
    """Safety profile of a session: the one recorded in orders/<name>-session.json, else ORDER-* = "teammate"
    unless the owner started it from the dashboard (board/archive sender = the owner), anything else = "owner"."""
    try:
        p = json.load(open(os.path.join(cfg["bot_dir"], "orders", name + "-session.json"))).get("profile")
        if p in ("owner", "teammate", "remote"):
            return p
    except Exception:
        pass
    if not (name or "").startswith("ORDER-"):
        return "owner"
    try:
        if (_board_entry(cfg, name) or {}).get("sender") == _own():
            return "owner"
    except Exception:
        pass
    return "teammate"


def resume_info(cfg, name):
    """(session_id, config_dir, cwd, transcript) of a session that can be resumed, or None."""
    if not SAFE.match(name or "") or name in NOT_CLAUDE:
        return None
    path = find_transcript(cfg, name)
    if not path:
        return None
    try:
        r = json.load(open(os.path.join(cfg["bot_dir"], "orders", name + "-session.json")))
    except Exception:
        return None
    return r["session_id"], r["config_dir"], r.get("cwd") or _tx_cwd(path) or HOME, path


def _boot_time():
    try:
        for l in open("/proc/stat"):
            if l.startswith("btime "):
                return int(l.split()[1])
    except OSError:
        pass
    return 0


def stop_kind(cfg, name, b, last_t):
    """How a session that is not running ended: "finished" (board done), "crash" (it was still active and the
    host rebooted after its last activity, less than 6 h ago) or "stopped" (anything else)."""
    st = (b or {}).get("status")
    if st == "done" or (st == "ended" and (b or {}).get("result")):
        return "finished"
    if st == "active" and last_t and time.time() - last_t < 6 * 3600 and _boot_time() > last_t:
        return "crash"
    return "stopped"


def tx_last(path):
    """Epoch of the transcript's last REAL user/assistant message (0 if none). 2026-12-07: never the file mtime: a
    cleanup close makes Claude append cost-state / api-request-route lines, which moves the mtime days later.
    Cached per (size, mtime) by tx_status()."""
    try:
        tx = tx_status(path)
    except Exception:
        tx = None
    t = int((tx or {}).get("t") or 0)
    if not t and path:  # the 256 KB tail had no message: the archive helper reads further back
        try:
            t = int(_arch_mod(_STATE_CFG["cfg"]).last_real(path) or 0)
        except Exception:
            pass
    return t


def _last_t(cfg, name, b):
    """(last real activity, resumable) of a worker that is not running: the transcript's last user/assistant
    message; the board's updated time only when there is no transcript (a cleanup close also writes it)."""
    info = resume_info(cfg, name)
    t = tx_last(info[3]) if info else 0
    return (t or _iso_epoch((b or {}).get("updated") or "") or 0), bool(info)


# ---- short titles: "Release v3.7.0 for staging -- Custom fields, ..." -> "Release v3.7.0 for staging" ----
_PR_RE = re.compile(r"https?://github\.com/[^/\s]+/([^/\s]+)/pull/(\d+)\S*")
_URL_RE = re.compile(r"https?://(?:www\.)?([^/\s]+)\S*")
_LEAD_RE = re.compile(r"^(?:(?:@[A-Z][\w.]*(?: [A-Z][\w.]*)?|@all)[\s,:]*)+", re.I)
_HI_RE = re.compile(r"^(?:hi|hello|hey|dear|namaste)\b[^,.!?:\n]{0,24}[,.!:]\s*", re.I)
_CUTS = (" -- ", " — ", " – ", " - ")


def short_title(ask, n=60):
    """Pure: a short title from an ask: the first line / sentence, cut at " -- " / " — " / ": " where the head is
    long enough to mean something, leading @mentions and greetings dropped, PR links as repo#N, max ~n chars."""
    t = str(ask or "").strip()
    if not t:
        return ""
    t = _PR_RE.sub(lambda m: "%s#%s" % (m.group(1), m.group(2)), t)
    # 2026-12-08: a Jira link -> its key; a first line that is only a link/key becomes a prefix of the next line
    t = re.sub(r"https?://[^\s/]+\.atlassian\.net/\S*?/([A-Z][A-Z0-9]+-\d+)\S*", r"\1", t)
    lines = [l.strip() for l in t.split("\n") if l.strip()]
    if len(lines) > 1 and re.fullmatch(r"(?:[A-Z][A-Z0-9]+-\d+|\S+#\d+|https?://\S+)", lines[0]):
        rest = short_title("\n".join(lines[1:]), n - len(lines[0]) - 3) if not lines[0].startswith("http") else ""
        if rest:
            return lines[0] + " · " + rest
        if lines[0].startswith("http"):
            t = "\n".join(lines[1:])
    t = _URL_RE.sub(lambda m: m.group(1), t)
    for _ in range(2):
        t2 = _HI_RE.sub("", _LEAD_RE.sub("", t)).strip()
        if len(t2) < 4:
            break
        t = t2
    t = t.split("\n", 1)[0].strip()
    t = " ".join(t.split())
    m = re.search(r"[.!?](?:\s|$)", t)
    if m and m.start() >= 8:
        t = t[:m.start() + (1 if t[m.start()] == "?" else 0)]
    for sep in _CUTS:
        i = t.find(sep)
        if i >= 12:
            t = t[:i]
            break
    i = t.find(": ")
    if i >= 16 and len(t) > n:
        t = t[:i]
    t = t.strip(" ,;:-")
    if len(t) > n:
        cut = t[:n - 1]
        sp = cut.rfind(" ")
        t = (cut[:sp] if sp >= n // 2 else cut).rstrip(" ,;:-") + "…"
    w = t.split(" ", 1)[0]
    return t[:1].upper() + t[1:] if w.isalpha() and w.islower() else t


BYPASS_NOTE = ("(Restarted by {own} with every permission allowed for this chat (bypass mode). The command you were "
               "asking about was NOT run: run it now if it is still needed, then carry on where you stopped.)")


def bypass_ok(cfg, name):
    """2026-12-10: "Allow everything for this chat" is offered only on the owner's OWN sessions (never a teammate's or
    a group worker), and only when the conversation can be resumed."""
    return resume_profile(cfg, name) == "owner" and bool(resume_info(cfg, name))


def _set_bypass(cfg, name):
    p = os.path.join(cfg["bot_dir"], "orders", name + "-session.json")
    d = json.load(open(p))
    d["bypass"] = True
    d["bypass_at"] = int(time.time())
    with open(p + ".tmp", "w") as f:
        json.dump(d, f)
    os.replace(p + ".tmp", p)


def resume(cfg, name, text=None, bypass=False):
    """Recreate the tmux session <name> and resume its Claude conversation (claude --resume <id>, same
    CLAUDE_CONFIG_DIR and cwd). Only for a session that is NOT running. Never automatic: the owner presses Resume.
    bypass (2026-12-10, the permission stuck card's "Allow everything for this chat"): only for the owner's own
    sessions; a running one is ended first, then resumed with --dangerously-skip-permissions (kept for later resumes)."""
    if (name or "").startswith("TEAMS-t"):  # Teams asks live on their executor; send revives them
        import teams_view
        return teams_view.send(name, str(text or (_own() + " revived this ask; wait for my next message.")))
    if not SAFE.match(name or "") or name in NOT_CLAUDE:
        return False, "bad session name"
    if bypass:
        if not bypass_ok(cfg, name):
            return False, "bypass is only offered for your own chats with a saved conversation"
        try:
            _set_bypass(cfg, name)
        except Exception as e:
            return False, "could not record bypass for %s: %s" % (name, e)
        if name in tmux_live(cfg):
            _tmux(cfg, "kill-session", "-t", name)
            for _ in range(20):
                if name not in tmux_live(cfg):
                    break
                time.sleep(0.25)
        _resume_rate.pop(name, None)
        text = text or BYPASS_NOTE.format(own=_own())
    if name in tmux_live(cfg):
        if claude_alive(cfg, name) is not False:
            return False, name + " is already running"
        # 2026-12-10: the tmux session is there but Claude is not (it exited, e.g. "No, exit" on the bypass warning):
        # the pane is only our run script's shell. Close it and restart.
        _tmux(cfg, "kill-session", "-t", "=" + name)
        for _ in range(20):
            if name not in tmux_live(cfg):
                break
            time.sleep(0.25)
        _resume_rate.pop(name, None)
    if time.time() - _resume_rate.get(name, 0) < 30:
        return False, "resume already requested, wait 30 s"
    info = resume_info(cfg, name)
    if not info:
        # 2026-12-10: Claude never wrote a transcript (it exited before the first message): start the same order again
        return restart_fresh(cfg, name, text)
    sid, cdir, cwd, path = info
    if not re.match(r"^[0-9a-f-]{36}$", sid) or not os.path.isdir(cdir) or not os.path.isdir(cwd):
        return False, "saved session record looks wrong"
    claude = os.path.join(HOME, ".local", "bin", "claude")
    if not os.path.exists(claude):
        claude = "claude"
    script = os.path.join(cfg["bot_dir"], "orders", name + "-resume.sh")
    prof = resume_profile(cfg, name)  # worker safety: same profile as when it started
    sf = _safety()
    import claude_login  # core/ is on sys.path after _safety()
    ok, why = claude_login.guard(cdir, who=name)
    if not ok:
        return False, why
    p = dict(sf.profile(prof))
    if prof != "owner":  # a teammate's worker keeps the person's level (core/access.py): never looser than at start
        try:
            import access
            lv = json.load(open(os.path.join(cfg["bot_dir"], "orders", name + "-session.json"))).get("level") or "read-only"
        except Exception:
            lv = "read-only"
        p["permission"] = access.clamp(p["permission"], lv)
    else:
        try:  # the owner chose "Allow everything for this chat" earlier: keep it on every resume
            if json.load(open(os.path.join(cfg["bot_dir"], "orders", name + "-session.json"))).get("bypass"):
                p["permission"] = "bypass"
        except Exception:
            pass
    line = sf.launch_line(prof, cwd, cdir, extra=["--resume", sid] + sf.own_task_allow(name, cfg.get("bot_dir")),
                          claude=claude, prof=p)
    with open(script, "w") as f:
        f.write("#!/bin/bash -l\ncd %s\n%s\nexport AGENT_PROFILE=%s AGENT_SESSION=%s\n%s\n"
                'echo "Claude exited ($?)."\nexec bash -l\n' % (shlex.quote(cwd), claude_login.env_line(cdir), prof, name, line))
    os.chmod(script, 0o700)
    _resume_rate[name] = time.time()
    rc, out = _tmux(cfg, "new-session", "-d", "-s", name, "-x", "200", "-y", "50", script)
    if rc:
        return False, "tmux: " + out.strip()[:200]
    try:
        with open(os.path.join(cfg["bot_dir"], "orders", name + "-resumed.json"), "w") as f:
            json.dump({"t": int(time.time()), "session_id": sid}, f)
    except OSError:
        pass
    board_reactivate(cfg, name, "resumed from the dashboard (same conversation)")
    _tx_cache.pop((cfg["bot_dir"], name), None)
    if text:  # deliver the owner's message once Claude's prompt is up (background thread, max 120 s)
        import threading

        def _deliver():
            # wait for the resumed UI to settle (footer up, screen unchanged for 3 s), type, then check it landed
            t0, prev = time.time(), None
            time.sleep(6)
            while time.time() - t0 < 120:
                pane = _capture(cfg, name, 40)
                if "bypass permissions" in pane and pane == prev:
                    break
                prev = pane
                time.sleep(3)
            probe = " ".join(text.split())[:30]
            short = len(" ".join(text.split())) <= 600 and "\n" not in text.strip()
            for _ in range(2 if short else 1):
                send_to_session(cfg, name, text=text)
                time.sleep(10)
                if probe in " ".join(_capture(cfg, name, 120).split()):
                    return
        threading.Thread(target=_deliver, daemon=True).start()
        return True, "restarted " + name + "; your message follows when it is ready"
    return True, "resumed " + name + " (same conversation)"


CLAUDE_COMMS = ("claude", "node", "bwrap")


def _proc_table():
    """{pid: (ppid, comm, args)} of every process (ps works on Linux and macOS)."""
    try:
        out = subprocess.run(["ps", "-A", "-o", "pid=,ppid=,comm=,args="], capture_output=True, text=True,
                             timeout=10).stdout
    except Exception:
        return {}
    t = {}
    for l in out.splitlines():
        p = l.split(None, 3)
        if len(p) >= 3 and p[0].isdigit() and p[1].isdigit():
            t[int(p[0])] = (int(p[1]), os.path.basename(p[2]), p[3] if len(p) > 3 else "")
    return t


def claude_alive(cfg, name, grace=15, procs=None):
    """2026-12-10: is Claude really running in tmux session <name>? True / False / None (unknown: no such session).
    A tmux session alone says nothing: after Claude exits, our run scripts leave a plain shell in the pane. The pane's
    command or any process below the pane's shell must be Claude (claude / node / bwrap). A session younger than
    `grace` seconds counts as running (the script has not started Claude yet)."""
    rc, out = _tmux(cfg, "list-panes", "-t", "=" + name + ":", "-F", "#{pane_pid}|#{pane_current_command}|#{session_created}")
    if rc or not out.strip():
        return None
    for line in out.strip().splitlines():
        pid, cmd, created = (line.split("|") + ["", "", ""])[:3]
        if os.path.basename(cmd) in CLAUDE_COMMS:
            return True
        if created.isdigit() and time.time() - int(created) < grace:
            return True
        t = procs if procs is not None else _proc_table()
        if not t:
            return None
        kids, todo = {}, [int(pid)] if pid.isdigit() else []
        for p, (pp, _, _) in t.items():
            kids.setdefault(pp, []).append(p)
        seen = set()
        while todo:
            x = todo.pop()
            if x in seen:
                continue
            seen.add(x)
            pp, comm, args = t.get(x, (0, "", ""))
            if comm in CLAUDE_COMMS or re.search(r"(^|/)claude(\s|$)", args):
                return True
            todo += kids.get(x, [])
    return False


START_AGAIN = "Started again (Claude had not saved anything yet)"


def restart_fresh(cfg, name, text=None):
    """2026-12-10: an order whose Claude never wrote a transcript (it exited at a start screen) cannot be resumed.
    Start the SAME order again instead:
      1. a dashboard order: re-queue its saved request (orders/requests/done/*-<name>.json) under the same name;
      2. else (a Chat ask): rerun its start script run-<name>.sh in a new tmux session and hand it its task file
         again (orders/<name>-HHMMSS.md, the file the bot gave it the first time).
    The session must not be running (resume() closes a shell-only one first). Returns (ok, msg)."""
    if not str(name).startswith("ORDER-") or not SAFE.match(name):
        return False, "no saved conversation found for " + name
    if name in tmux_live(cfg):
        return False, name + " is already running"
    od = os.path.join(cfg["bot_dir"], "orders")
    rd = _req_dir(cfg)
    reqs = []
    for p in glob.glob(os.path.join(rd, "done", "*.json")):
        try:
            r = json.load(open(p))
        except Exception:
            continue
        if (r.get("worker") or r.get("name")) == name:
            reqs.append((os.path.getmtime(p), r))
    for f in ("start.json", "resumed.json"):  # the strip starts from zero
        try:
            os.remove(os.path.join(od, name + "-" + f))
        except OSError:
            pass
    _ui_seen.pop(name, None)
    _tx_cache.pop((cfg["bot_dir"], name), None)
    _resume_rate[name] = time.time()
    if reqs:
        r = dict(sorted(reqs, key=lambda x: x[0])[-1][1])
        for k in ("result", "worker", "at"):
            r.pop(k, None)
        r.update(name=name, ts=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), again=True)
        if text:
            r["text"] = (str(r.get("text") or "") + "\n\n" + _own() + " (from the dashboard): " + text).strip()
        os.makedirs(rd, exist_ok=True)
        p = os.path.join(rd, "%s-%s.json" % (time.strftime("%Y%m%d%H%M%S"), name))
        with open(p + ".tmp", "w") as f:
            json.dump(r, f, indent=1)
        os.replace(p + ".tmp", p)
        board_reactivate(cfg, name, "started again from the dashboard (Claude had not saved anything yet)")
        return True, START_AGAIN
    script = os.path.join(cfg["bot_dir"], "run-%s.sh" % name)
    tasks = sorted(f for f in glob.glob(os.path.join(od, name + "-*.md")) if re.search(r"-\d{6}\.md$", f))
    if not os.path.exists(script) or not tasks:
        return False, "nothing saved to start %s again from (no request, no task file)" % name
    try:  # an owner bypass start: never stop at the one-time bypass warning again
        sj = json.load(open(os.path.join(od, name + "-session.json")))
        if sj.get("profile") == "owner" and "--dangerously-skip-permissions" in open(script).read():
            _safety().accept_bypass(sj.get("config_dir"))
    except Exception:
        pass
    rc, out = _tmux(cfg, "new-session", "-d", "-s", name, "-x", "200", "-y", "50", script)
    if rc:
        return False, "tmux: " + out.strip()[:200]
    try:
        with open(os.path.join(od, name + "-resumed.json"), "w") as f:
            json.dump({"t": int(time.time()), "again": True}, f)
    except OSError:
        pass
    board_reactivate(cfg, name, "started again from the dashboard (Claude had not saved anything yet)")
    line = "Read %s now and follow it exactly (it is your task/message from chat-orders)." % tasks[0]
    if text:
        line += " Then: " + " ".join(str(text).split())[:600]
    import threading

    def _deliver():
        t0 = time.time()
        time.sleep(4)
        while time.time() - t0 < 120:  # Claude's prompt box is up and no start screen waits
            pane = _capture(cfg, name, 40)
            if any(l.lstrip().startswith("\u276f") for l in stuck.strip(pane).splitlines()[-8:]) and not stuck.detect(pane):
                break
            time.sleep(2)
        send_to_session(cfg, name, text=line)
    threading.Thread(target=_deliver, daemon=True).start()
    return True, START_AGAIN


def _content_text(c):
    if isinstance(c, str):
        return c
    out = []
    for b in c or []:
        if isinstance(b, dict) and b.get("type") == "text":
            out.append(b.get("text") or "")
    return "\n".join(out)


def _tool_summary(name, inp):
    inp = inp or {}
    for k in ("description", "command", "file_path", "pattern", "url", "query", "prompt", "skill"):
        if inp.get(k):
            return " ".join(str(inp[k]).split())[:140]
    return " ".join(json.dumps(inp)[:140].split())


def _result_text(c):
    if isinstance(c, str):
        return c
    out = []
    for b in c or []:
        if isinstance(b, dict):
            out.append(b.get("text") or ("[%s]" % b.get("type")))
    return "\n".join(out)


def _queued_item(x):
    """A message typed while Claude is busy is NOT a type:"user"
    line; Claude Code records it as an attachment {type: queued_command, prompt} when the turn absorbs it. Return
    it as a user chat item (time = when it was sent), else None."""
    a = x.get("attachment") or {}
    if x.get("type") != "attachment" or a.get("type") != "queued_command" or x.get("isSidechain"):
        return None
    txt = a.get("prompt")
    if isinstance(txt, list):
        txt = _content_text(txt)
    txt = str(txt or "").strip()
    if not txt or txt.startswith(("<local-command", "<command-name>", "<system-reminder>")):
        return None
    return {"id": (x.get("uuid") or "")[:36], "t": _iso_epoch(a.get("timestamp") or x.get("timestamp") or ""),
            "role": "user", "text": txt[:6000]}


def parse_transcript(path):
    """Chat items from the tail of a transcript: {id, t, role: user|claude|tool, ...}. Cached by size+mtime."""
    try:
        st = os.stat(path)
    except OSError:
        return []
    c = _parse_cache.get(path)
    if c and c[0] == st.st_size and c[1] == st.st_mtime:
        return c[2]
    with open(path, "rb") as f:
        f.seek(max(0, st.st_size - TAIL_BYTES))
        raw = f.read().decode("utf-8", "replace").splitlines()
    if st.st_size > TAIL_BYTES:
        raw = raw[1:]  # first line is cut
    items, tools, posted = [], {}, []
    queued = []  # sent while busy and still waiting in Claude's queue (enqueue line without its remove yet)
    lt = 0  # newest timestamp seen so far in file order (see _note_t)
    for l in raw:
        if '"compact_boundary"' in l and '"type":"system"' in l:
            lt = max(lt, _boundary_t(l))
            continue
        if '"type":"user"' not in l and '"type":"assistant"' not in l and '"type": "' not in l \
                and '"type":"attachment"' not in l and '"type":"queue-operation"' not in l:
            continue
        try:
            x = json.loads(l)
        except ValueError:
            continue
        typ = x.get("type")
        if typ == "attachment":
            q = _queued_item(x)
            if q:
                items.append(q)
            continue
        if typ == "queue-operation":
            qc = x.get("content")
            if isinstance(qc, str) and qc.strip():
                if x.get("operation") == "enqueue":
                    q = {"id": "q" + re.sub(r"\D", "", x.get("timestamp") or ""), "t": _iso_epoch(x.get("timestamp") or ""),
                         "role": "user", "text": qc.strip()[:6000], "queued": True}
                    queued.append(q)
                    items.append(q)
                else:  # remove / dequeue: it now is (or is about to be) a real line of the transcript
                    q = next((i for i in queued if i["text"] == qc.strip()[:6000]), None)
                    if q:
                        queued.remove(q)
                        items[:] = [i for i in items if i is not q]
            continue
        if typ not in ("user", "assistant") or x.get("isSidechain") or x.get("isMeta"):
            continue
        m = x.get("message") or {}
        cont = m.get("content")
        t = _iso_epoch(x.get("timestamp") or "")
        uid = (x.get("uuid") or "")[:36]
        if x.get("isCompactSummary"):
            t = max(t or 0, lt)  # the summary line keeps the time it was PRE-computed (minutes before the compaction)
        lt = max(lt, t or 0)
        if typ == "user":
            if isinstance(cont, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in cont):
                for b in cont:
                    if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("tool_use_id") in tools:
                        tools[b["tool_use_id"]]["output"] = _result_text(b.get("content"))[:1500]
                continue
            txt = _content_text(cont).strip()
            if not txt or txt.startswith(("<local-command", "<command-name>", "<system-reminder>")):
                continue
            if x.get("isCompactSummary"):  # Claude Code's summary, not a message from the owner
                items.append({"id": uid, "t": t, "role": "note", "label": "Conversation compacted",
                              "text": txt[:3000]})
                continue
            items.append({"id": uid, "t": t, "role": "user", "text": txt[:30000 if _promptfold._PROMPT.match(txt) else 6000]})
            continue
        for i, b in enumerate(cont if isinstance(cont, list) else []):
            if not isinstance(b, dict):
                continue
            if b.get("type") == "text" and (b.get("text") or "").strip():
                items.append({"id": "%s.%d" % (uid, i), "t": t, "role": "claude", "text": b["text"][:20000]})
            elif b.get("type") == "tool_use":
                it = {"id": "%s.%d" % (uid, i), "t": t, "role": "tool", "name": b.get("name") or "?",
                      "summary": _tool_summary(b.get("name"), b.get("input")),
                      "input": json.dumps(b.get("input") or {}, indent=1)[:1500], "output": ""}
                tools[b.get("id")] = it
                items.append(it)
                raw_in = json.dumps(b.get("input") or {})
                if "gchat" in raw_in or "chat.googleapis" in raw_in:
                    posted.append(_norm(raw_in.encode().decode("unicode_escape", "replace")))
    _posted[path] = " ".join(posted)[-400000:]
    if st.st_size > TAIL_BYTES:  # 2026-12-07: keep the whole conversation, not only the tail
        try:
            early = _early_msgs(path, st.st_size - TAIL_BYTES)
            have = {i["id"] for i in items}
            items = [i for i in early if i["id"] not in have] + items
        except Exception:
            pass
    # 2026-12-07: a forked conversation (same transcript written on both hosts): the other host's copy kept by the
    # order sync as <file>.peer-<host>; merge its messages so nothing the owner typed on either side disappears.
    # fable2: compare against THIS file's whole conversation (early part + tail), not only its tail: before, every
    # message the two copies share from before the tail was taken from the peer copy, tagged as a fork and put
    # after this file's newer messages (ORDER-1357: 156 rows up to 4 h out of order).
    for side in sorted(glob.glob(path + ".peer-*")):
        try:
            have = {i["id"] for i in items}
            extra = [dict(i, fork=side.rsplit("-", 1)[-1]) for i in parse_transcript(side) if i["id"] not in have]
            if extra:
                items = _merge_by_time(items, extra)
        except Exception:
            pass
    _parse_cache[path] = (st.st_size, st.st_mtime, items)
    if len(_parse_cache) > 30:
        _parse_cache.pop(next(iter(_parse_cache)))
    return items


def _boundary_t(line):
    """Time of a {type: system, subtype: compact_boundary} transcript line, else 0."""
    try:
        x = json.loads(line)
    except ValueError:
        return 0
    if x.get("type") == "system" and x.get("subtype") == "compact_boundary":
        return _iso_epoch(x.get("timestamp") or "") or 0
    return 0


def _merge_by_time(items, extra):
    """Pure: two chat item lists, each already in conversation order, as one list by time (stable; an item
    without a time stays right after its predecessor)."""
    def keyed(lst):
        out, last = [], 0
        for i in lst:
            last = max(last, i.get("t") or 0)
            out.append((last, i))
        return out
    a, b = keyed(items), keyed(extra)
    return [i for _, i in sorted(a + b, key=lambda p: p[0])]


_posted = {}  # transcript path -> normalized text of everything the worker sent through gchat
_early_cache = {}  # transcript path -> (bytes scanned, items, newest timestamp seen)


def _early_msgs(path, upto):
    """Lost-messages fix: a worker that takes
    screenshots writes MBs of tool output, so the 900 KB tail held only the last hour. Messages before the tail:
    The owner's typed messages + Claude's text replies only (no tool rows), scanned once and then incrementally."""
    done, items, lt = _early_cache.get(path, (0, [], 0))
    if upto <= done:
        return items
    items = list(items)  # lt: newest timestamp seen so far in file order (a compaction note never sorts before it)
    with open(path, "rb") as f:
        f.seek(done)
        pos = done
        while pos < upto:
            l = f.readline()
            if not l:
                break
            pos += len(l)
            if b'"compact_boundary"' in l and b'"type":"system"' in l:
                lt = max(lt, _boundary_t(l.decode("utf-8", "replace")))
                continue
            if b'"queued_command"' in l and b'"type":"attachment"' in l:  # sent while Claude was busy
                try:
                    q = _queued_item(json.loads(l))
                except ValueError:
                    q = None
                if q:
                    items.append(q)
                continue
            if b'"tool_result"' in l and b'"type":"assistant"' not in l:
                continue
            if b'"type":"user"' not in l and not (b'"type":"assistant"' in l and b'"type":"text"' in l):
                continue
            try:
                x = json.loads(l)
            except ValueError:
                continue
            if x.get("isSidechain") or x.get("isMeta"):
                continue
            m, t, uid = x.get("message") or {}, _iso_epoch(x.get("timestamp") or ""), (x.get("uuid") or "")[:36]
            cont = m.get("content")
            if x.get("isCompactSummary"):
                t = max(t or 0, lt)
            lt = max(lt, t or 0)
            if x.get("type") == "user":
                if isinstance(cont, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in cont):
                    continue
                txt = _content_text(cont).strip()
                if not txt or txt.startswith(("<local-command", "<command-name>", "<system-reminder>")):
                    continue
                if x.get("isCompactSummary"):
                    items.append({"id": uid, "t": t, "role": "note", "label": "Conversation compacted", "text": txt[:3000]})
                else:
                    items.append({"id": uid, "t": t, "role": "user", "text": txt[:30000 if _promptfold._PROMPT.match(txt) else 6000]})
            elif x.get("type") == "assistant":
                for i, b in enumerate(cont if isinstance(cont, list) else []):
                    if isinstance(b, dict) and b.get("type") == "text" and (b.get("text") or "").strip():
                        items.append({"id": "%s.%d" % (uid, i), "t": t, "role": "claude", "text": b["text"][:20000]})
    _early_cache[path] = (pos, items, lt)
    if len(_early_cache) > 30:
        _early_cache.pop(next(iter(_early_cache)))
    return items


def _norm(t):
    return re.sub(r"[^a-z0-9]+", "", str(t).lower().replace("\\n", " "))


def _board_entry(cfg, name):
    """The order's board entry; 2026-12-07: else its archive record (orders/archive.json), so ended orders keep
    sender / where / thread (Chat thread view, chat_post, Continue) after the board drops them (24 h)."""
    try:
        b = json.load(open(os.path.join(cfg["bot_dir"], "orders", "board.json"))).get(name)
        if b:
            return b
    except Exception:
        pass
    if cfg.get("peer"):  # the synced copy: its board.json holds board + archive records of that host
        return {}
    return dict(archive(cfg, days=30).get(name) or {})


def _arch_mod(cfg):
    import sys
    if os.path.join(cfg["bot_dir"], "core") not in sys.path:  # shared modules live in core/ (reorg 2026-12-07)
        sys.path.insert(0, os.path.join(cfg["bot_dir"], "core"))
    import order_archive
    return order_archive


def archive(cfg, days=None):
    """{name: record} of ended orders kept by order_archive.py (last 60 days by default). Never raises."""
    try:
        m = _arch_mod(cfg)
        return m.load(days or m.WINDOW_DAYS)
    except Exception:
        return {}


def _about(b):
    """The teammate an owner-started continuation is about (archive field, else 'dashboard, re DM with X')."""
    if b.get("about"):
        return b["about"]
    if str(b.get("sender") or "").startswith(_own()):
        m = re.search(r"re DM with ([^,]+)$", b.get("where") or "")
        if m:
            return m.group(1).strip()
    return None


def _chat_link(b):
    m = re.match(r"^spaces/([^/]+)", b.get("thread") or "")
    if not m:
        return None
    kind = "dm" if (b.get("where") or "").startswith("DM") or ", re DM" in (b.get("where") or "") else "space"
    return "https://mail.google.com/chat/u/0/#chat/%s/%s" % (kind, m.group(1))


_thr_cache = {}  # name -> (t, result): one Chat GET per order per 60 s, however many tabs/polls ask


def chat_thread_cached(cfg, name, since=0, ttl=60):
    c = _thr_cache.get((name, since))
    if c and time.time() - c[0] < ttl:
        return c[1]
    r = chat_thread_items(cfg, name, since)
    if not r.get("error") or "no Chat thread" in r.get("error", ""):
        _thr_cache[(name, since)] = (time.time(), r)
    return r


PERSON_ITEM = re.compile(r"^([A-Za-z0-9_.-]{1,40})(?:@(laptop|phone)?)?(?::([A-Za-z0-9.-]{0,80}))?$")


def parse_person_items(raw):
    out = []
    for it in (raw or "").split(",")[:8]:
        m = PERSON_ITEM.match(it.strip())
        if m and SAFE.match(m.group(1)):
            out.append((m.group(1), m.group(2) or "", m.group(3) or ""))
    return out


def person(cfg, items, thread=False, limit=40):
    """2026-12-04 batched person view: the chats (newest `limit` items, or deltas after the given id) and,
    when asked, the Chat threads of several sessions of THIS host in one call, fetched in parallel."""
    from concurrent.futures import ThreadPoolExecutor

    def one(it):
        name, _, after = it
        d = {"chat": chat(cfg, name, after or None, limit=limit)}
        if thread:
            d["thread"] = chat_thread_cached(cfg, name, 0)
        return name, d
    with ThreadPoolExecutor(max_workers=4) as ex:
        return {"items": dict(ex.map(one, items))}


def chat_thread_items(cfg, name, since=0):
    """The order's Google Chat thread/DM as timeline items (one Chat GET; the browser calls it on open and every
    30 s while the panel is open). party: teammate | bot (posted by the worker / chat-orders as the owner) | owner."""
    msgs, err = chat_thread(cfg, name)
    if msgs is None:
        return {"items": [], "error": err}
    path = find_transcript(cfg, name)
    if path:
        parse_transcript(path)
    blob = _posted.get(path or "", "")
    posted = {}
    for fn in glob.glob(os.path.join(cfg["bot_dir"], "chat-posted-*.jsonl")):
        try:
            for ln in open(fn):
                try:
                    r = json.loads(ln)
                    if r.get("name"):
                        posted[r["name"]] = r
                except ValueError:
                    pass
        except OSError:
            pass
    out = []
    for i, m in enumerate(msgs):
        t, text = m.get("t") or 0, m.get("text") or ""
        if since and t and t <= since:
            continue
        if not m.get("me"):
            party = "teammate"
        else:
            rec = posted.get(m.get("name") or "")
            if rec:
                party = "owner" if rec.get("by") == "owner" else "bot"
            else:
                n = _norm(text)[:50]
                bot = text.startswith(("Checking, I'll update", "\U0001f916")) or (len(n) >= 12 and n in blob)
                party = "bot" if bot else "owner"
        rec = posted.get(m.get("name") or "") if m.get("me") else None
        out.append({"id": "c%d.%d" % (t, i), "t": t, "party": party, "who": m.get("who"), "text": text[:8000],
                    "src": "Chat", "host": (rec or {}).get("host", ""), "msg": m.get("name") if m.get("me") else None})
    return {"items": out, "error": None}


def post_to_chat(cfg, name, text):
    """The owner's own message into the order's Chat thread/DM, as the owner (confirmed in the browser first)."""
    import sys
    if str(name).startswith("TEAMS-"):  # a Teams chat, as the owner
        import teams_view
        return teams_view.post(name, str(text or "").strip())
    text = str(text or "").strip()
    if not text or len(text) > 4000:
        return False, "empty or too long (max 4000)"
    b = _board_entry(cfg, name)
    m = re.match(r"^(spaces/[^/]+)", b.get("thread") or "")
    if not m:
        return False, "this order has no Chat thread"
    last = _post_rate.get("t", 0)
    if time.time() - last < 10:
        return False, "one Chat post per 10 s"
    _post_rate["t"] = time.time()
    if os.path.join(cfg["bot_dir"], "core") not in sys.path:  # shared modules live in core/ (reorg 2026-12-07)
        sys.path.insert(0, os.path.join(cfg["bot_dir"], "core"))
    import gchat
    body = {"text": text}
    if "/threads/" in b["thread"]:
        body["thread"] = {"name": b["thread"]}
    gchat.api("POST", m.group(1) + "/messages", body,
              params={"messageReplyOption": "REPLY_MESSAGE_FALLBACK_TO_NEW_THREAD"}, poster="owner")
    for k in [k for k in _thr_cache if k[0] == name]:  # 2026-12-07: the next thread read shows the post at once
        _thr_cache.pop(k, None)
    return True, "posted in Chat"


_post_rate = {}


def pane_reply(text):
    """Fallback: the last "● " message (not a tool call) in a pane capture, 2-space indent removed."""
    lines = text.rstrip("\n").splitlines()
    start = None
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].startswith("● ") and not TOOL_RE.match(lines[i]) and not COMPACT_RE.match(lines[i]):
            start = i
            break
    if start is None:
        return ""
    body = [lines[start][2:]]
    for l in lines[start + 1:]:
        s = l.strip()
        if s.startswith(("✻", "✽", "✶", "✢", "·", "─", "❯", "●")) or re.match(r"^\d+ tokens$", s):
            break
        body.append(l[2:] if l.startswith("  ") else l)
    return "\n".join(body).strip()


def _reply_file(cfg, name):
    return os.path.join(cfg["bot_dir"], "orders", name + "-last-reply.md")


def save_reply(cfg, name, r):
    if not r or not r.get("text"):
        return
    p = _reply_file(cfg, name)
    body = "<!-- t=%d src=%s -->\n%s\n" % (int(r.get("t") or 0), r.get("src") or "?", r["text"])
    try:
        if os.path.exists(p) and open(p, errors="replace").read() == body:
            return
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p + ".tmp", "w") as f:
            f.write(body)
        os.replace(p + ".tmp", p)
    except OSError:
        pass


def _tx_last_claude(path):
    for it in reversed(parse_transcript(path)):
        if it["role"] == "claude":
            return {"text": it["text"][:8000], "t": it["t"], "src": "transcript"}
    return None


def last_reply(cfg, name, live, elive=None):
    """The worker's last assistant message: transcript, else pane, else the saved copy (ended sessions).
    Cached per activity stamp; a live session's reply is also saved to orders/<S>-last-reply.md.
    2026-12-11: the stamp of a live session includes its transcript activity (elive): tmux session_activity changes
    on input/attach only, so a reply written later (after a resume, an answered card, "Allow everything") stayed
    hidden behind the first one. An ended session reads its transcript before the saved pane copy (which could be a
    tool line such as "Reading 1 file…")."""
    if not SAFE.match(name or ""):
        return None
    p = _reply_file(cfg, name)
    path = None
    if name in live:
        stamp = (live.get(name), (elive or {}).get(name))
    else:
        path = find_transcript(cfg, name)
        try:
            stamp = ("f", os.path.getmtime(path) if path else 0, os.path.getmtime(p) if os.path.exists(p) else 0)
        except OSError:
            stamp = ("f", 0, 0)
    c = _reply_cache.get((cfg["bot_dir"], name))
    if c and c[0] == stamp:
        return c[1]
    r = None
    if name in live:
        path = find_transcript(cfg, name)
        if path:
            r = _tx_last_claude(path)
        if not r:
            txt = pane_reply(_capture(cfg, name, 200))
            if txt:
                r = {"text": txt[:8000], "t": live[name], "src": "screen"}
        if r:
            save_reply(cfg, name, r)
    elif path:
        r = _tx_last_claude(path)
    if not r:
        try:
            raw = open(p, errors="replace").read()
            m = re.match(r"<!-- t=(\d+) src=(\S+) -->\n", raw)
            r = {"text": raw[m.end():].strip() if m else raw.strip(), "t": int(m.group(1)) if m else None,
                 "src": "saved"}
        except OSError:
            r = None
    _reply_cache[(cfg["bot_dir"], name)] = (stamp, r)
    return r


_READ_RE = re.compile(r"^Read (/\S+?\.md)\s*(?::|now\b)")  # 2026-12-10: also "Read <note> now (a coordination note"


def _order_file(cfg, path, cap=6000):
    """Text of an orders/*.md file the worker was pointed at (only inside <bot_dir>/orders)."""
    od = os.path.realpath(os.path.join(cfg["bot_dir"], "orders")) + os.sep
    rp = os.path.realpath(path)
    if cfg.get("peer") and cfg.get("local_dir"):  # synced copy: the worker was pointed at the origin's orders/
        lo = os.path.realpath(os.path.join(cfg["local_dir"], "orders")) + os.sep
        if rp.startswith(lo) and os.sep not in rp[len(lo):]:
            rp = os.path.join(od, rp[len(lo):])
    if not rp.startswith(od):
        return None
    try:
        with open(rp, errors="replace") as f:
            return f.read(cap)
    except OSError:
        return None


def task_note_label(t):
    """<task-notification> blob -> one short line: 'background job finished: <summary>'."""
    def tag(k):
        m = re.search(r"<%s>(.*?)</%s>" % (k, k), t, re.S)
        return _html.unescape(" ".join(m.group(1).split())) if m else ""  # the blob is XML-escaped (&amp;)
    summ, status = tag("summary"), tag("status")
    m = re.match(r'^(Background command|Agent)\s+(".*?"|\S+)\s+(completed|failed|was stopped|stopped)\s*(?:\(exit code (\d+)\))?', summ)
    if m:
        kind = "background agent" if m.group(1) == "Agent" else "background job"
        verb = "finished" if m.group(3) == "completed" else m.group(3)
        return ("%s %s: %s%s" % (kind, verb, m.group(2), ", exit %s" % m.group(4) if m.group(4) else ""))[:200]
    if summ:
        return ("background job: " + summ)[:200]
    return "background job " + (status or "update")


def _classify(cfg, it):
    """Transcript user turn -> party (owner | system) + source tag for the chat timeline."""
    it = dict(it)
    t = it.get("text") or ""
    if it["role"] == "note":
        it.update(party="system", src="session", small=True)
        return it
    if t.startswith("<task-notification>"):  # 2026-12-05: a background job/agent finished: a system row
        it.update(party="system", src="session", small=True, label=task_note_label(t))
        return it
    if it["role"] != "user":
        it["party"] = "claude" if it["role"] == "claude" else "tool"
        it["src"] = "session"
        return it
    m = _READ_RE.match(t)
    if t.startswith(_dash_prefix()):
        it.update(party="owner", src="dashboard", text=t[len(_dash_prefix()):])
    elif m and "-dash-" in m.group(1):
        body = _order_file(cfg, m.group(1))
        body = re.sub(r"^" + re.escape(_dash_header()) + r"\s*", "", body or "") or t
        it.update(party="owner", src="dashboard", text=body.strip())
    elif m:
        body = _order_file(cfg, m.group(1))
        fu = (body or "").startswith("Follow-up from")
        it.update(party="system", src="chat-orders", label="Follow-up handed to Claude" if fu else "Task handed to Claude",
                  text=(body or t).strip())
        f = _promptfold.fold(body) if body else None
        if f and f["kind"] != "task":  # the sender's real message, the wrapper folded under it
            _fold_into(it, f, "chat-orders")
    elif t.startswith("[Request interrupted"):
        it.update(party="system", src="session", label="Interrupted (Esc)")
    else:
        f = _promptfold.fold(t)  # a prompt a bot typed in (task rules, Teams mediator, follow-up)
        if f:
            _fold_into(it, f, "chat-orders" if f["kind"] in ("followup", "related", "note", "task") else "session")
            if f["kind"] == "task":
                it["fold_task"] = True
        elif t.startswith(("[chat-orders]", "[ORDER-")):
            it.update(party="system", src="chat-orders", label="Message handed to Claude")
        else:
            it.update(party="owner", src="session / Telegram")
    return it


def _fold_into(it, f, src):
    """A bot-typed prompt -> the real sender's message + the folded wrapper (promptfold.fold result)."""
    if f["kind"] == "note":  # a peer worker's coordination note stays a system row, without the boilerplate
        it.update(party="system", src="chat-orders", label="Note from " + f["who"], text=f["text"], instr=f["instr"])
    elif not f["text"]:  # only instructions: one folded row
        it.update(party="system", src=src, label="Instructions sent to Claude", text=f["instr"], instr_only=True)
    else:
        who = f["who"]
        it.update(party="teammate" if who else "owner", who=who or _own(), src=src, text=f["text"], instr=f["instr"],
                  fold_kind=f["kind"])


def order_ask(cfg, name, bo=None):
    """2026-12-07 ui2: the order's FULL original ask as a chat item: from the task file (Message section, or the
    dashboard instruction), else the board/archive ask. None when unknown."""
    if not (name or "").startswith("ORDER-") or not SAFE.match(name):
        return None
    bo = bo if bo is not None else (_board_entry(cfg, name) or {})
    files = sorted(f for f in glob.glob(os.path.join(cfg["bot_dir"], "orders", name + "-[0-9]*.md")))
    text, frm, t = "", "", ""
    if files:
        try:
            t = open(files[0], errors="replace").read(60000)
            m = re.search(r"\n" + re.escape(_own()) + r"'s instruction \(from the dashboard\):\n(?:" + re.escape(_dash_prefix()) + r")?(.*?)"
                          r"(?:\n\nCoordination with the other workers|\n\nOrder board \(|\Z)", t, re.S)
            if m:
                text, frm = m.group(1).strip(), _own()
            else:
                m = re.search(r"\nMessage:\n(.*?)(?:\n\nCoordination with the other workers|\n\nOrder board \(|\Z)", t, re.S)
                if m:
                    text = m.group(1).strip()
                f = re.search(r"^From: (.+?)(?: in .*)?$", t, re.M)
                frm = f.group(1).strip() if f else ""
        except OSError:
            pass
    # 2026-12-10: the Message section ends before the Permissions / Lessons blocks that newer task files add after it
    text = _promptfold.clean_ask(re.split(r"\n\n(?:Permissions for |Lessons learned|Learning \(|Time now: )", text)[0])
    if not text:
        text = _promptfold.clean_ask(bo.get("ask") or "")
    if not text:
        return None
    who = frm or bo.get("sender") or ""
    t0 = 0
    try:
        t0 = int(calendar.timegm(time.strptime(bo.get("started") or "", "%Y-%m-%dT%H:%M:%SZ")))
    except (ValueError, TypeError):
        t0 = int(os.path.getmtime(files[0])) if files else 0
    me = not who or who.startswith(_own())
    out = {"id": "ask", "t": t0, "role": "user", "text": text[:20000], "party": "owner" if me else "teammate",
           "who": _own() if me else who, "src": "ask", "ask": True}
    if files and t:  # the rules the worker got with it, folded under the ask
        out["instr"] = _promptfold._cap(t)
    return out


HIDDEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "chat-hidden.json")  # 2026-12-08 deleted messages


def _hidden():
    try:
        return json.load(open(HIDDEN))
    except Exception:
        return {}


def chat(cfg, name, after=None, limit=80):
    """chat() minus the messages the owner deleted from the dashboard (chat-hidden.json)."""
    d = _chat_raw(cfg, name, after, limit)
    # 2026-12-08: durable one-time schedules this order set (core/schedules.py), shown as schedule rows
    if isinstance(d, dict) and isinstance(d.get("items"), list) and (d.get("reset") or not after) and str(name).startswith("ORDER-"):
        try:
            import schedules as _sch
            d["items"] = d["items"] + _sch.for_chat(str(name))
            d["items"].sort(key=lambda i: i.get("t") or 0)
        except Exception:
            pass
    H = _hidden()
    h = set(H.get(str(name), []))
    und = (H.get("_undo") or {}).get(str(name)) or []
    norm = lambda t: " ".join(re.sub(r"^" + re.escape(_dash_prefix().rstrip()) + r"\s*", "", str(t or "")).split())
    def undone(x):  # a message taken back with Undo (same text, sent within 2 min before the Undo)
        if not und or x.get("party") not in ("owner", None) or x.get("kind") not in (None, "msg", "text"):
            return False
        tx, t = norm(x.get("text")), x.get("t") or 0
        return any(tx and tx == norm(u["text"]) and u["t"] - 120 <= t <= u["t"] + 30 for u in und)
    if (h or und) and isinstance(d, dict) and d.get("items"):
        d["items"] = [x for x in d["items"] if x.get("id") not in h and not undone(x)]
    return d


def delete_message(cfg, name, body):
    """Delete one of the owner's messages. A Google Chat message they (or the bot as them) posted is deleted in
    Chat (the teammate no longer sees it). A message already typed into a Claude session cannot be taken back: it is
    hidden in the dashboard and, if the worker is running, Claude is told to ignore it."""
    msg, mid, text = str(body.get("msg") or ""), str(body.get("id") or ""), str(body.get("text") or "")
    if msg:
        b = _board_entry(cfg, name)
        space = (re.match(r"^(spaces/[^/]+)", b.get("thread") or "") or [None, ""])[1] if isinstance(b, dict) else ""
        if not re.match(r"^spaces/[^/]+/messages/[A-Za-z0-9._-]+$", msg) or not space or not msg.startswith(space + "/"):
            return False, "that message is not in this order's Chat thread"
        if os.path.join(cfg["bot_dir"], "core") not in sys.path:
            sys.path.insert(0, os.path.join(cfg["bot_dir"], "core"))
        import gchat
        try:
            gchat.api("DELETE", msg)
        except Exception as e:
            if "404" not in str(e):
                return False, "Chat delete failed: %s" % str(e)[:160]
        for k in [k for k in _thr_cache if k[0] == name]:
            _thr_cache.pop(k, None)
        return True, "deleted in Google Chat"
    if mid.startswith(str(name) + ":"):  # person-view id prefix
        mid = mid[len(str(name)) + 1:]
    if not mid or len(mid) > 300 or re.search(r"[\x00-\x1f]", mid):
        return False, "bad message id (%r)" % mid[:60]
    h = _hidden()
    h.setdefault(str(name), [])
    if mid not in h[name]:
        h[name].append(mid)
    with open(HIDDEN + ".tmp", "w") as f:
        json.dump(h, f)
    os.replace(HIDDEN + ".tmp", HIDDEN)
    told = ""
    if name in tmux_live(cfg) and text.strip():
        ok, _ = send_to_session(cfg, name, text="(" + _own() + " deleted an earlier message: \"%s\". Ignore it and do not act on it; "
                                "if you already did something because of it, tell him what.)" % " ".join(text.split())[:300])
        told = "; Claude was told to ignore it" if ok else "; could not tell Claude"
    return True, "removed from the dashboard (Claude already had it)" + told


_ui_seen = {}  # name -> epoch the pane first showed Claude's prompt box (when chat-orders wrote no marker)


def start_signals(cfg, name, live, path=None, items=None, pane=None, info=None, light=False):
    """Real signals for startprog.progress() of an ORDER started from the dashboard, or None when it is not starting
    (no request in the last 10 min and no resume in the last 10 min, or older than that). light = no pane read and no
    transcript parse (chat list rows)."""
    if not str(name).startswith("ORDER-") or cfg.get("peer"):
        return None
    now = time.time()
    req = next(((r, picked) for n, r, picked in _pending(cfg) if n == name), None)
    od = os.path.join(cfg["bot_dir"], "orders")
    try:
        mk = json.load(open(os.path.join(od, name + "-start.json")))
    except Exception:
        mk = {}
    try:
        res_t = json.load(open(os.path.join(od, name + "-resumed.json")))["t"]
    except Exception:
        res_t = 0
    if not req and not (res_t and now - res_t < 600):
        return None
    sig = {"live": name in live}
    if req:
        r, picked = req
        sig["req_t"] = _iso_epoch(r.get("ts") or "") or 0
        if now - (sig["req_t"] or now) > 600:
            return None
        if str(r.get("result", "")).startswith("failed"):
            sig["failed"] = str(r["result"])[8:].strip()
        if picked or mk.get("picked"):
            sig["picked_t"] = mk.get("picked") or _iso_epoch(r.get("at") or "") or None
    else:
        sig["resumed_t"] = res_t
    try:
        sj = json.load(open(os.path.join(od, name + "-session.json")))
        if sj.get("started") and sj["started"] >= (sig.get("req_t") or sig.get("resumed_t") or 0) - 5:
            sig["tmux_t"] = int(sj["started"])
    except Exception:
        pass
    if res_t and not req:
        sig["tmux_t"] = res_t
    if mk.get("tmux"):
        sig["tmux_t"] = mk["tmux"]
    if sig["live"] and not sig.get("tmux_t"):
        sig["tmux_t"] = sig.get("picked_t") or now
    if mk.get("ready"):
        sig["ui_t"] = mk["ready"]
    if mk.get("sent"):
        sig["sent_t"] = mk["sent"]
    if sig["live"] and not light:
        if pane is None:
            pane = _capture(cfg, name, 60)
        sk = stuck.detect(pane)
        if sk:
            sig["stuck"] = sk
            sig["login"] = sk.get("kind") == "login"
        plain = stuck.strip(pane)
        if "Claude exited (" in plain:
            sig["exited"] = True
        ready = "Enter to confirm" not in plain and any(l.lstrip().startswith("\u276f") for l in plain.splitlines()) \
            and not sk
        if ready and not sig.get("ui_t"):
            sig["ui_t"] = _ui_seen.setdefault(name, int(now))
    if not light:
        if path is None:
            path = find_transcript(cfg, name)
        if path and os.path.exists(path):
            try:
                sig["tx_t"] = int(os.path.getctime(path))
            except OSError:
                pass
            if items is None:
                items = parse_transcript(path)
            t_from = (sig.get("resumed_t") or 0) if not req else 0
            sig["tools"] = sum(1 for i in items if i.get("role") == "tool" and (i.get("t") or 0) >= t_from)
            sig["replied"] = any(i.get("role") == "claude" and str(i.get("text") or "").strip()
                                 and (i.get("t") or 0) >= t_from for i in items)
            if sig.get("tools") and not sig.get("ui_t"):
                sig["ui_t"] = sig.get("sent_t") or sig["tx_t"]
    elif name in _ui_seen and not sig.get("ui_t"):
        sig["ui_t"] = _ui_seen[name]
    return sig


def start_progress(cfg, name, live, **kw):
    """startprog.progress() of a starting worker, else None."""
    try:
        sig = start_signals(cfg, name, live, **kw)
    except Exception:
        return None
    if not sig:
        return None
    p = startprog.progress(sig, time.time())
    p["t"] = int(time.time())
    return p


def _chat_raw(cfg, name, after=None, limit=80):
    """The chat view of one session: transcript items (only those after `after` when the browser has it),
    plus the live pane state (working, dialog + options)."""
    if str(name).startswith("ALARM-"):  # 2026-12-07: alarm Needs-you item
        return alarm_chat(cfg, name)
    if str(name).startswith("LOGIN-TEAMS-"):
        return login_chat(cfg, name)
    if str(name).startswith("TEAMS-"):
        import teams_view
        return teams_view.chat(name)
    if not SAFE.match(name or "") or name in NOT_CLAUDE:
        return {"error": "bad name"}
    live = tmux_live(cfg)
    path = find_transcript(cfg, name)
    items = parse_transcript(path) if path else []
    out = {"name": name, "host": cfg["host"], "live": name in live, "busy": False, "dialog": None,
           "transcript": bool(path), "ts": int(time.time())}
    if name not in live:
        bb = _board_entry(cfg, name) if name.startswith("ORDER-") else {}
        lt, out["resumable"] = _last_t(cfg, name, bb)
        out["stop"] = stop_kind(cfg, name, bb, lt)
    try:
        out["resumed"] = json.load(open(os.path.join(cfg["bot_dir"], "orders", name + "-resumed.json")))["t"]
    except Exception:
        pass
    bo = _board_entry(cfg, name)
    if bo:
        out["order"] = {"who": bo.get("sender"), "where": bo.get("where"), "status": bo.get("status"),
                        "ask": (bo.get("ask") or "")[:300], "has_thread": bool(bo.get("thread")), "link": _chat_link(bo)}
    out["label"] = order_label(cfg, name)  # names2: "<owner> (Name)" in the chat header
    if name in live:
        info = parse_pane(_capture(cfg, name, 60))
        st, hint = session_state(cfg, name, None, live[name])
        out["busy"] = info["busy"] or st == "working"
        out["hint"] = hint
        if info.get("dialog"):
            out["dialog"] = {"question": info["question"], "options": info.get("options") or []}
        if info.get("stuck"):
            out["stuck"] = info["stuck"]
            if info["stuck"].get("kind") == "permission":  # 2026-12-10: owner's own chats can switch to bypass
                try:
                    out["stuck"] = dict(out["stuck"], bypass=bypass_ok(cfg, name))
                except Exception:
                    pass
        if "to navigate" in "\n".join(_capture(cfg, name, 12).splitlines()[-12:]):
            out["ask"] = pending_ask(path)
        if not path:
            out["screen"] = "\n".join(_capture(cfg, name, 120).rstrip("\n").splitlines()[-120:])
    elif not path:
        r = last_reply(cfg, name, live)
        if r:
            items = [{"id": "saved", "t": r.get("t"), "role": "claude", "text": r["text"]}]
    sp = start_progress(cfg, name, live, path=path, items=items) if str(name).startswith("ORDER-") else None
    if sp and (sp["active"] or sp.get("fail")):
        out["start"] = sp  # 2026-12-10: the chat shows the start-progress strip until the first reply
    ids = [i["id"] for i in items]
    if after and after in ids:
        sel, reset = items[ids.index(after) + 1:], False
    else:
        sel, reset = items[-limit:], True
    sel = [_classify(cfg, i) for i in sel]
    # 2026-12-07 ui2: the full original ask is always the first bubble; the "Task handed to Claude" row it came in as goes
    sel = [i for i in sel if i.get("label") != "Task handed to Claude"]
    a = order_ask(cfg, name, bo or {}) if reset or any(i.get("fold_task") for i in sel) else None
    if a:  # 2026-12-10: an inline task prompt (rules + ask) is the same ask: the ask bubble carries its instructions
        tp = next((i for i in sel if i.get("fold_task")), None)
        if tp and not a.get("instr"):
            a["instr"] = tp.get("instr")
        sel = [i for i in sel if not i.get("fold_task")]
        if reset:
            sel = [a] + sel
    out.update(items=sel, reset=reset, more=reset and len(items) > limit)
    out["queued"] = [i["id"] for i in items[-200:] if i.get("queued")]  # still waiting in Claude's queue
    return out


def combine(primary, standby, meta):
    """2026-12-04: one list on both dashboards = the active host's build() + the standby host's still-live
    workers/sessions (each card already carries its host). meta: remote, remote_role, remote_ts, remote_error."""
    out = json.loads(json.dumps(primary or {"workers": [], "needs": [], "gchat": [], "instr": [], "alerts": []}))
    # 2026-12-07: also the standby host's ENDED orders (board + archive, 60 days), so a person's chat groups the
    # orders of both hosts; they carry their host, so actions/chat reads go to the host that owns them
    sw = (standby or {}).get("workers", [])
    seen = {(w.get("host"), w["name"]) for w in out["workers"]}
    pn0 = {w["name"] for w in out["workers"]}
    # A Teams ask lives on its executor, not on a host (it once showed twice in the topology);
    # both hosts build its card from the (synced) mediator state; the primary's Teams Requests is the truth, so the
    # standby's Teams cards are never added (they can be stale or use an older card grouping)
    extra = [w for w in sw if w.get("live") and (w.get("host"), w["name"]) not in seen
             and not str(w["name"]).startswith("TEAMS-")]
    # 2026-12-07 (ORDER-1357 twice): an ENDED copy on the standby host of an order the active host also has is the
    # same order (a resume moved it, or a fork was closed): show one card, the active host's
    pnames = {w["name"] for w in out["workers"]}
    ended = [w for w in sw if not w.get("live") and w.get("kind") == "order" and (w.get("host"), w["name"]) not in seen
             and not str(w["name"]).startswith("TEAMS-")
             and w["name"] not in pnames]
    out["workers"] = extra + out["workers"] + ended
    out["needs"] = [w["name"] for w in extra if w.get("status") == "needs you"] + out.get("needs", [])
    out["standby_n"] = len(extra)
    have = {(x.get("host"), x.get("name")) for x in out.get("sessions", [])}
    out["sessions"] = out.get("sessions", []) + [x for x in (standby or {}).get("sessions", [])
                                                 if (x.get("host"), x.get("name")) not in have]
    sn = dict((standby or {}).get("seen") or {})
    for k, v in (out.get("seen") or {}).items():
        sn[k] = max(v, sn.get(k, 0))
    out["seen"] = sn
    ah = {(x.get("host"), x.get("name")) for x in out.get("archived") or []}
    out["archived"] = (out.get("archived") or []) + [x for x in (standby or {}).get("archived") or []
                                                      if (x.get("host"), x.get("name")) not in ah]
    out.update(meta)
    return out


def detail(cfg, kind, name):
    """Click-only: full ask, order files and the last 60 lines of the worker's tmux pane."""
    if not SAFE.match(name or ""):
        return {"error": "bad name"}
    out = {"kind": kind, "name": name, "sections": []}
    sec = out["sections"]
    if kind == "order":
        out["thread"], out["thread_error"] = chat_thread(cfg, name)  # the one Chat GET, click-only
        b = _board_entry(cfg, name) or None
        if b:
            sec.append(["Ask (" + (b.get("sender") or "?") + ", " + (b.get("where") or "") + ")", b.get("ask") or "", True])
            meta = "status: %s\nstarted: %s  updated: %s\nthread: %s" % (b.get("status"), b.get("started"),
                                                                         b.get("updated"), b.get("thread"))
            if b.get("keys"):
                meta += "\nholds: " + ", ".join(b["keys"])
            if b.get("prs"):
                meta += "\nPRs: " + ", ".join(b["prs"])
            if b.get("notes"):
                meta += "\nnotes:\n  " + "\n  ".join(str(n) for n in b["notes"][-10:])
            if b.get("result"):
                meta += "\nresult: " + b["result"]
            sec.append(["Order board", meta])
        files = sorted(glob.glob(os.path.join(cfg["bot_dir"], "orders", name + "-*.md")))
        for i, f in enumerate(files):
            try:
                t = open(f, errors="replace").read()
            except OSError:
                continue
            cap = 3000 if i == 0 and len(files) > 1 else 8000  # the first file is the long rules prompt
            if len(t) > cap:
                t = t[:cap] + "\n... (%d more chars in %s)" % (len(t) - cap, f)
            sec.append([os.path.basename(f) + (" (task prompt)" if i == 0 else " (follow-up)"), t, True])
        lines = [l for l in _tail(_log(cfg, "chat-orders.log"), 3000) if name in l][-20:]
        if lines:
            sec.append(["chat-orders.log", "\n".join(lines)])
        return out  # the screen is behind "Open screen" (last 40 lines)
    elif kind == "session":
        lines = [l for l in _tail(_log(cfg, "gchat-bridge.log"), 1500) if "-> " + name in l][-20:]
        sec.append(["Messages typed into " + name + " (gchat-bridge.log)", "\n".join(lines) or "(none in the log tail)"])
    elif kind == "log":
        try:
            il = (config.load_json("bot-host", {}) or {}).get("instr_logs") or {}
        except Exception:
            il = {}
        f = dict({"alert": "alert-watcher.log"}, **il).get(name)
        if not f:
            return {"error": "unknown log"}
        lines = [l for l in _tail(_log(cfg, f), 400) if "[lease]" not in l and " alive; cursors" not in l][-60:]
        sec.append([f + " (last 60 lines, lease/alive lines left out)", "\n".join(lines)])
        return out
    else:
        return {"error": "unknown kind"}
    live = tmux_live(cfg)
    if name in live:
        rc, pane = _cap_plain(cfg, "-p", "-J", "-t", "=" + name + ":", "-S", "-60")
        pane = "\n".join(pane.rstrip("\n").splitlines()[-60:])
        sec.append(["tmux pane %s (last 60 lines, activity %ds ago)" % (name, int(time.time() - live[name])),
                    pane if rc == 0 else "(capture failed: %s)" % pane.strip()])
    else:
        sec.append(["tmux pane", "%s is not running on this host" % name])
    return out


# ---------------------------------------------------------------------------
# 2026-12-07: synced copies of the OTHER host's orders (core/order_sync.py). They live in
# orders/sync/peer/<host>/orders/ (task files, session.json, last reply, board.json = its board + archive records),
# its transcripts at the same path as there. Used when that host is offline: its ended orders stay in the list,
# their chats open read-only from the copy, and Resume can move an order here (order_sync.adopt).
# ---------------------------------------------------------------------------

def peer_cfg(cfg, peer):
    return dict(cfg, bot_dir=os.path.join(cfg["bot_dir"], "orders", "sync", "peer", peer), host=peer, peer=True,
                local_dir=cfg["bot_dir"])


def person_split(cfg, peer, items, peer_data=None):
    """2026-12-07 ui2: which of the other host's person items can be answered from the synced copy (no ssh):
    ENDED orders whose task file or transcript is in orders/sync/peer/<host>/. Returns (synced_items, forward_items)."""
    pc = peer_cfg(cfg, peer)
    try:
        b = json.load(open(os.path.join(pc["bot_dir"], "orders", "board.json")))
    except Exception:
        b = {}
    b = b.get("orders", b) if isinstance(b, dict) else {}
    live = {w.get("name") for w in (peer_data or {}).get("workers", []) if w.get("live")}
    syn, fwd = [], []
    for it in items:
        n = it[0]
        e = b.get(n) if isinstance(b, dict) else None
        ended = n not in live and (e or {}).get("status") in ("done", "ended")
        have = glob.glob(os.path.join(pc["bot_dir"], "orders", n + "-*.md")) or (ended and find_transcript(pc, n))
        (syn if ended and have else fwd).append(it)
    return syn, fwd


def custom_title(cfg, name):
    """A chat renamed by the owner: orders/<ORDER>-title.txt (one line; synced to the other host with the
    order's files). Empty/missing = the short title of the ask."""
    if not str(name).startswith("ORDER-") or not SAFE.match(name):
        return ""
    try:
        with open(os.path.join(cfg["bot_dir"], "orders", name + "-title.txt")) as f:
            return " ".join(f.read().split())[:80]
    except OSError:
        return ""


NAME_MAX = 40


def clean_label(t):
    """A task name as the owner typed it: one line, no brackets (it is shown as "<owner> (Name)"), max NAME_MAX chars."""
    t = " ".join(str(t or "").split())
    t = re.sub(r"[()\[\]<>]", "", t).strip()
    return t[:NAME_MAX].strip()


def _sess_names_path(cfg):
    return os.path.join(cfg["bot_dir"], "orders", "session-names.json")


def _sess_names(cfg):
    try:
        d = json.load(open(_sess_names_path(cfg)))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def order_label(cfg, name, sess=None):
    """names2: the name the owner gave a task ("<owner> (Name)"). ORDER-*: orders/<ORDER>-name.txt (one line,
    synced to the other host with the order's files; an EMPTY file = name removed, so a removal syncs too).
    Other Claude sessions (the owner's named sessions): orders/session-names.json on the host that runs them."""
    name = str(name or "")
    if not SAFE.match(name):
        return ""
    if not name.startswith("ORDER-"):
        return clean_label((sess if sess is not None else _sess_names(cfg)).get(name))
    try:
        with open(os.path.join(cfg["bot_dir"], "orders", name + "-name.txt")) as f:
            return clean_label(f.read(400))
    except OSError:
        return ""


def set_label(cfg, name, title):
    """Rename (title) or un-name (empty title) an order or a session of THIS host. Returns (ok, msg, label)."""
    name = str(name or "")
    if not SAFE.match(name) or name.startswith(("ALARM-", "LOGIN-", "person:")):
        return False, "bad name", ""
    lab = clean_label(title)
    if str(title or "").strip() and not lab:
        return False, "that name has no usable characters", ""
    od = os.path.join(cfg["bot_dir"], "orders")
    os.makedirs(od, exist_ok=True)
    if name.startswith("ORDER-"):
        p = os.path.join(od, name + "-name.txt")
        if not lab and not os.path.exists(p):
            return True, "no name set", ""
        with open(p + ".tmp", "w") as f:
            f.write(lab + ("\n" if lab else ""))
        os.replace(p + ".tmp", p)
    else:
        d = _sess_names(cfg)
        if lab:
            d[name] = lab
        else:
            d.pop(name, None)
        p = _sess_names_path(cfg)
        with open(p + ".tmp", "w") as f:
            json.dump(d, f, indent=1)
        os.replace(p + ".tmp", p)
    return True, ("named: " + lab) if lab else "name removed", lab


def set_label_cached(d, name, host, lab):
    """Patch a cached /api/activity copy after a rename (so the forwarding host shows it before its cache expires)."""
    for w in (d or {}).get("workers", []) + (d or {}).get("sessions", []):
        if w.get("name") == name and (not host or w.get("host") == host):
            w["label"] = lab


def peer_cards(cfg, peer, days=14):
    """The other host's orders from the synced copy, as light ended cards (host = that host)."""
    pc = peer_cfg(cfg, peer)
    try:
        board = json.load(open(os.path.join(pc["bot_dir"], "orders", "board.json")))
    except Exception:
        board = {}
    now = time.time()
    out = []
    for name, b in board.items():
        if not name.startswith("ORDER-") or not isinstance(b, dict):
            continue
        upd = _iso_epoch(b.get("updated") or "") or 0
        if upd and now - upd > days * 86400:
            continue
        st = "done" if b.get("status") == "done" else "ended"
        c = _card(pc, name, b, st, {}, now, peer)
        c["upd"] = upd
        c["act"] = _iso_epoch(b.get("last") or "") or upd
        c["arch"] = True
        c["synced"] = True
        c["resumable"] = os.path.exists(os.path.join(pc["bot_dir"], "orders", name + "-session.json"))
        c["stop"] = "finished" if st == "done" or b.get("result") else "stopped"
        c["crashed"] = False
        c["has_thread"] = bool(b.get("thread"))
        c["title"] = custom_title(pc, name) or short_title(c.get("ask_full") or c.get("ask")) or name
        c["label"] = order_label(pc, name)
        c.pop("ask_full", None)
        c["old"] = now - (c["act"] or upd or now) > 86400
        try:
            r = last_reply(pc, name, {})
            if r:
                c["reply"] = dict(r, text=_one(r.get("text"), 400), new=False)
        except Exception:
            pass
        out.append(c)
    out.sort(key=lambda w: -(w.get("act") or 0))
    return {"host": peer, "needs": [], "workers": out, "gchat": [], "instr": [], "alerts": [], "sessions": [],
            "ts": int(now), "synced": True}


_fetch_rate = {}


def ensure_local(cfg, peer, name, timeout=60):
    """Before serving the other host's order from the synced copy: fetch its files + transcript on demand when the
    transcript is not here yet (mobile data defers ended transcripts). Rate-limited per order."""
    if not SAFE.match(name or "") or time.time() - _fetch_rate.get(name, 0) < 60:
        return None
    pc = peer_cfg(cfg, peer)
    have = os.path.exists(os.path.join(pc["bot_dir"], "orders", name + "-session.json")) and find_transcript(pc, name)
    if have:
        return None
    _fetch_rate[name] = time.time()
    try:
        import sys
        if os.path.join(cfg["bot_dir"], "core") not in sys.path:
            sys.path.insert(0, os.path.join(cfg["bot_dir"], "core"))
        import order_sync
        ok, msg = order_sync.fetch([name], timeout=timeout)
        _tx_cache.pop((pc["bot_dir"], name), None)
        return msg
    except Exception as e:
        return "fetch failed: %s" % e


def chat_synced(cfg, peer, name, after=None):
    """Chat view of the other host's order from the synced copy (that host did not answer)."""
    note = ensure_local(cfg, peer, name)
    out = chat(peer_cfg(cfg, peer), name, after)
    out["synced"] = True
    out["note"] = "%s unreachable: showing the synced copy%s" % (peer, (" (" + note + ")") if note else "")
    return out


def resume_synced(cfg, peer, name, text=None):
    """Resume pressed on the other host's order while that host is unreachable: move it here (adopt the synced
    copy: order files + board record), then resume it like a local session."""
    ensure_local(cfg, peer, name)
    try:
        import sys
        if os.path.join(cfg["bot_dir"], "core") not in sys.path:
            sys.path.insert(0, os.path.join(cfg["bot_dir"], "core"))
        import order_sync
        ok, msg = order_sync.adopt(name)
    except Exception as e:
        ok, msg = False, str(e)
    if not ok:
        return False, msg
    _tx_cache.pop((cfg["bot_dir"], name), None)
    ok, msg2 = resume(cfg, name, text)
    return ok, ("%s unreachable: %s; %s" % (peer, msg, msg2)) if ok else msg2


CSS = r"""
.act-grp{font-size:10.5px;text-transform:uppercase;letter-spacing:.04em;color:var(--faint);margin:12px 0 4px;font-weight:650}
.act-row{display:flex;gap:8px;align-items:baseline;padding:7px 6px;border-bottom:1px solid var(--border);cursor:pointer;
  font-size:13px;flex-wrap:wrap;border-radius:8px}
.act-row:hover{background:var(--surface-2)}
.act-row.static{cursor:pointer}
.act-row b{font-weight:650}
.act-ask{color:var(--muted);flex:1 1 260px;min-width:0;overflow-wrap:anywhere}
.act-st{font-size:10.5px;font-weight:650;text-transform:uppercase;padding:1px 7px;border-radius:99px;
  background:var(--stop-weak);color:var(--stop);white-space:nowrap}
.act-st.working{background:var(--run-weak);color:var(--run)}
.act-st.idle{color:var(--warn);background:color-mix(in srgb,var(--warn) 14%,transparent)}
.act-st.needs{color:#fff;background:var(--danger,#dc2626)}
.act-when{color:var(--faint);font-size:11.5px;white-space:nowrap}
.act-det{margin:4px 0 10px;padding:8px;border:1px solid var(--border);border-radius:10px;background:var(--surface-2)}
.act-det h4{margin:8px 0 4px;font-size:11.5px;color:var(--muted)}
.act-det summary{margin:8px 0 4px;font-size:11.5px;color:var(--muted);cursor:pointer;font-weight:650}
.act-det pre.apre{display:block;margin:0;max-height:420px;overflow:auto;white-space:pre-wrap;font-family:var(--mono,monospace);
  font-size:11.5px;background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:8px}
.act-det .act-tools{display:flex;gap:8px;justify-content:flex-end;font-size:12px}
.act-det .act-tools a{cursor:pointer;color:var(--accent)}
.pill.bad{color:var(--danger);background:var(--danger-weak)}
.cv{border:1px solid var(--border);border-radius:12px;padding:10px 12px;margin:8px 0;background:var(--surface)}
.cv.needs{border:2px solid var(--danger,#dc2626)}
.cv-h{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap;font-size:13.5px}
.cv-h b{font-size:14.5px}
.cv-h .sp{margin-left:auto}
.cv-h a{cursor:pointer;color:var(--accent);font-size:12.5px;font-weight:600}
.cv-l{display:flex;gap:8px;font-size:13px;margin-top:4px;line-height:1.35}
.cv-l .k{flex:0 0 72px;font-size:10.5px;text-transform:uppercase;letter-spacing:.03em;color:var(--faint);font-weight:650;padding-top:2px}
.cv-l .v{flex:1;min-width:0;overflow-wrap:anywhere}
.cv-l.q .v{font-weight:650;font-size:14px}
.cv-l.me .v{color:var(--run)}
.cv-ok{font-size:12px;font-weight:650;color:var(--run);margin-left:6px}
.cv-more{margin-top:8px}
.tl{border-left:2px solid var(--border);margin:6px 0 6px 4px;padding-left:10px}
.tl-m{margin:6px 0}
.tl-m .who{font-size:11.5px;font-weight:650;color:var(--muted)}
.tl-m.me .who{color:var(--accent)}
.tl-m .tx{white-space:pre-wrap;font-size:12.5px;overflow-wrap:anywhere;max-height:220px;overflow:auto}
.cv-sub{font-size:12px;color:var(--faint);margin:6px 0}
details.fold>summary{cursor:pointer;font-size:12px;font-weight:650;color:var(--muted);margin:8px 0 4px}
.xc{float:right;cursor:pointer;font-size:18px;line-height:1;padding:0 4px;color:var(--muted);font-weight:700}
.xc:hover{color:var(--danger,#dc2626)}
.rmt{font-weight:650;color:var(--accent)}
.rmt.bad{color:var(--danger,#dc2626)}
.older{display:block;margin:10px 0;cursor:pointer;color:var(--accent);font-size:12.5px;font-weight:600}
#needs{border:2px solid var(--danger,#dc2626)}
#needs.none{border:1px solid var(--border)}
.nd-badge{display:inline-block;min-width:22px;text-align:center;font-weight:750;font-size:13px;padding:2px 8px;border-radius:99px;
  color:#fff;background:var(--danger,#dc2626)}
.nd-badge.zero{background:var(--stop-weak);color:var(--stop)}
.nd-row{padding:10px 6px;border-bottom:1px solid var(--border)}
.nd-row:last-child{border-bottom:0}
.nd-head{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap;font-size:13px}
.nd-head b{font-size:14px}
.nd-who{color:var(--muted)}
.nd-src{font-size:10.5px;text-transform:uppercase;letter-spacing:.03em;padding:1px 7px;border-radius:99px;
  color:var(--warn);background:color-mix(in srgb,var(--warn) 16%,transparent)}
.nd-q{margin:6px 0 2px;font-size:14.5px;font-weight:600;overflow-wrap:anywhere}
.nd-ctx{color:var(--muted);font-size:12.5px;overflow-wrap:anywhere}
.nd-form{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}
.nd-form input{flex:1 1 220px;min-width:0;font:inherit;font-size:14px;padding:7px 10px;border-radius:9px;
  border:1px solid var(--border);background:var(--surface);color:var(--text,inherit)}
.nd-form button{font:inherit;font-size:13px;font-weight:600;padding:7px 12px;border-radius:9px;border:1px solid var(--border);
  background:var(--surface-2);color:inherit;cursor:pointer}
.nd-form button.send{background:var(--accent,#2563eb);color:#fff;border-color:transparent}
.nd-form button:disabled{opacity:.5;cursor:wait}
.nd-pane{margin-top:8px}
.nd-pane pre{display:block;margin:0;max-height:360px;overflow:auto;white-space:pre-wrap;font-family:var(--mono,monospace);
  font-size:11.5px;background:var(--surface-2);border:1px solid var(--border);border-radius:8px;padding:8px}
"""

# needs: api(path), esc(s), $(id), toast(m) from the page
JS = r"""
const cvDbg={}, cvDraft={}, cvMore={}, cvScreen={}, cvSent={}, cvBusy={}, actOpen={}, actHtml={}; let cvOlder=false, cvPending=null; const cvStack=[];
function cvPush(k){const i=cvStack.indexOf(k);if(i>=0)cvStack.splice(i,1);cvStack.push(k);}
function cvDrop(k){const i=cvStack.indexOf(k);if(i>=0)cvStack.splice(i,1);}
function hm(t){return t?new Date(t*1000).toLocaleTimeString([], Object.assign({hour:'2-digit',minute:'2-digit'},typeof TZ_OPT!=='undefined'?TZ_OPT:{})):'';}
function actAgo(s){s=Math.floor(Math.max(0,+s||0));return s<60?s+'s':s<3600?Math.floor(s/60)+'m':s<86400?Math.floor(s/3600)+'h '+Math.floor(s%3600/60)+'m':Math.floor(s/86400)+'d';}
function actWhen(t){return t?hm(t)+' ('+actAgo(Date.now()/1000-t)+' ago)':'';}
async function actPost(body){
  const f=async()=>{const r=await fetch(api('/api/action'),{method:'POST',headers:{'Content-Type':'application/json','X-Dash':'1'},body:JSON.stringify(body)});
    return r.json();};
  return typeof uiBusy==='function'?uiBusy(f):f();  // 2026-12-07 ui2: the clicked button is disabled while it runs
}
function line(k,v,cls){return v?'<div class="cv-l '+(cls||'')+'"><span class="k">'+k+'</span><span class="v">'+v+'</span></div>':'';}
function cvCard(w){
  const st=w.status, cls=st==='needs you'?'needs':st;
  let h='<div class="cv'+(st==='needs you'?' needs':'')+'" data-name="'+esc(w.name)+'" data-host="'+esc(w.host||'')+'">'+
    '<div class="cv-h"><b>'+esc(w.short||w.who)+'</b><span class="act-st '+esc(cls)+'">'+esc(st==='needs you'?'waiting on you':st)+'</span>'+
    '<span class="act-when">'+(w.t?actAgo(Date.now()/1000-w.t)+' ago':'')+' &middot; '+esc(w.name)+' &middot; '+esc(w.host)+'</span>'+
    '<button type="button" class="btn sm sp open-chat" data-a="chat">Open chat</button><button type="button" class="btn sm ghost" data-a="more" aria-expanded="'+(!!cvMore[w.name])+'">'+(cvMore[w.name]?'Less':'More')+'</button></div>';
  h+=line('Ask',esc(w.ask));
  if(st==='needs you'){h+=line('Asks you',esc(w.question),'q');}
  else h+=line('Bot did',esc(w.did));
  if(w.from)h+=line('Continues',esc(w.from));
  if(w.next)h+=line('Continued','in '+esc(w.next),'me');
  if(w.followup)h+=line('Follow-up',esc(w.followup.from.split(' ')[0])+' ('+hm(w.followup.t)+'): '+esc(w.followup.text));
  const m=(w.mine||[]).slice(-1)[0];
  if(m)h+=line('You','(dashboard, '+hm(m.t)+'): '+esc(m.text)+' <span class="cv-ok">&#10003;</span>','me');
  h+=replyBlock(w);
  h+='<div class="nd-form">';
  if(st==='starting')h+='<span class="cdesc">starting a worker...</span>';
  else if(!w.live)h+=w.kind==='order'&&!w.next?'<input type="text" maxlength="8000" data-cont="1" placeholder="Start a new worker with this (session ended)" value="'+esc(cvDraft[w.name]||'')+'">'+
    '<button class="send btn sm primary" data-a="cont">Start worker</button>':'<input type="text" disabled placeholder="session ended">';
  else if(w.stuck&&(w.stuck.options||[]).length)h+=w.stuck.options.map(o=>'<button class="btn sm'+(o.key==='Escape'?' ghost':'')+'" data-sl="'+esc(o.label)+'" title="'+esc(o.desc||'')+'">'+esc(o.label)+'</button>').join('');  // 2026-12-10 stuck screens
  else if((w.options||[]).length)h+=w.options.map(o=>'<button class="btn sm" data-key="'+esc(o)+'" title="press '+esc(o)+' in the menu">'+esc(o)+'</button>').join('');
  else h+='<input type="text" maxlength="3000" placeholder="Reply to '+esc(w.name)+'" value="'+esc(cvDraft[w.name]||'')+'">'+
    '<button class="send btn sm primary" data-a="send">Send</button><button class="btn sm" data-a="ok">OK</button>';
  if(w.live&&st==='needs you')h+='<button class="btn sm warn" data-a="clear" title="Clear: take it off Needs you (it comes back only if the session asks again)">Clear &#10003;</button>';
  h+=(cvSent[w.name]?'<span class="cv-ok">'+esc(cvSent[w.name])+'</span>':'')+'</div>';
  let more=cvMore[w.name]||'';
  if(more&&cvDbg[w.name])more=more.replace('<details class="fold dbg">','<details class="fold dbg" open>');
  if(more&&cvScreen[w.name])more=more.replace('<div class="cv-scr"></div>','<div class="cv-scr">'+cvScreen[w.name]+'</div>').replace('data-a="screen">Open screen','data-a="screen">Close screen');
  h+='<div class="cv-more">'+more+'</div></div>';
  return h;
}
function cvWire(root,byName){
  root.querySelectorAll('.cv').forEach(c=>{
    const name=c.dataset.name, w=byName[name], inp=c.querySelector('input:not([disabled])');
    if(inp){inp.oninput=()=>{cvDraft[name]=inp.value;};inp.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();inp.dataset.cont?cvCont(c,name,inp.value):cvSend(c,name,inp.value);}};
      inp.onblur=()=>setTimeout(()=>{if(cvPending&&!cvFocus())renderActivity(cvPending);},300);}
    c.querySelectorAll('[data-a],[data-key],[data-sl]').forEach(b=>{if(b.dataset.a==='chat'||b.dataset.a==='rpfold')return;b.onclick=()=>{
      const a=b.dataset.a;
      if(a==='cont')cvCont(c,name,inp?inp.value:'');
      else if(a==='send')cvSend(c,name,inp?inp.value:'');
      else if(a==='ok')cvSend(c,name,'OK');
      else if(a==='clear')cvClear(c,name);
      else if(a==='more')cvToggleMore(c,w);
      else if(a==='screen')cvScreenLoad(c,name);
      else if(b.dataset.key)cvSend(c,name,null,b.dataset.key);
      else if(b.dataset.sl!=null)cvStuck(c,name,b.dataset.sl,w);
    };});
    const d=c.querySelector('details.dbg'); if(d)d.ontoggle=()=>{cvDbg[name]=d.open;d.open?cvPush('dbg:'+name):cvDrop('dbg:'+name);};
    c.querySelectorAll('[data-x]').forEach(x=>x.onclick=e=>{e.preventDefault();e.stopPropagation();cvCloseKey(x.dataset.x+':'+name);});
  });
}
function cvFocus(){const a=document.activeElement;return !!(a&&a.tagName==='INPUT'&&a.closest&&a.closest('#nlist,#alist,#aolder'));}
async function cvSend(c,name,text,key){
  if(key==null&&!(text||'').trim()){toast('Type a reply first');return;}
  const what=key!=null?'press '+key:'"'+text.trim().slice(0,80)+'"';
  if(!confirm('Send '+what+' to '+name+'?'))return;
  cvBusy[name]=1; c.querySelectorAll('button,input').forEach(e=>e.disabled=true); toast('sending to '+name+'...');
  const host=c.dataset.host||'';
  try{const j=await actPost(key!=null?{action:'session_send',name,key,host}:{action:'session_send',name,text,host});
    if(j.ok){delete cvDraft[name];cvSent[name]='Sent ✓ '+new Date().toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'});}
    else cvSent[name]='Not sent: '+(j.msg||'failed');
    toast(name+': '+(j.msg||(j.ok?'sent':'failed')));}
  catch(e){cvSent[name]='Not sent: '+e;toast(''+e);}
  delete cvBusy[name]; c.querySelectorAll('button,input').forEach(e=>e.disabled=false);
  const f=c.querySelector('.nd-form'); let s=f.querySelector('.cv-ok'); if(!s){s=document.createElement('span');s.className='cv-ok';f.appendChild(s);} s.textContent=cvSent[name];
  const i=c.querySelector('input:not([disabled])'); if(i&&cvSent[name].startsWith('Sent'))i.value='';
  setTimeout(loadActivity,1500);
}
async function cvStuck(c,name,label,w){  // 2026-12-10: a button of a stuck-screen item (the server re-reads the screen)
  cvBusy[name]=1; c.querySelectorAll('button,input').forEach(e=>e.disabled=true); toast('sending to '+name+'...');
  try{const j=await actPost({action:'session_send',name,host:c.dataset.host||'',stuck:{label,sig:(w&&w.stuck||{}).sig,kind:(w&&w.stuck||{}).kind}});
    cvSent[name]=(j.ok?'Sent ✓ ':'Not sent: ')+(j.msg||'');toast(name+': '+(j.msg||(j.ok?'sent':'failed')));}
  catch(e){cvSent[name]='Not sent: '+e;toast(''+e);}
  delete cvBusy[name]; c.querySelectorAll('button,input').forEach(e=>e.disabled=false);
  setTimeout(loadActivity,1500);
}
async function cvCont(c,name,text){
  if(!(text||'').trim()){toast('Type the new instruction first');return;}
  if(!confirm('Start a NEW worker that continues '+name+' with:\n\n'+text.trim().slice(0,300)))return;
  c.querySelectorAll('button,input').forEach(e=>e.disabled=true);
  try{const j=await actPost({action:'worker_request',from:name,text:text.trim(),host:c.dataset.host||''});
    toast(j.msg||(j.ok?'queued':'failed')); if(j.ok)delete cvDraft[name];}
  catch(e){toast(''+e);}
  c.querySelectorAll('button,input').forEach(e=>e.disabled=false);
  setTimeout(loadActivity,800);
}
async function cvClear(c,name){
  c.querySelectorAll('button').forEach(e=>e.disabled=true);
  try{const j=await actPost({action:'needs_clear',name,host:c.dataset.host||''}); toast(name+': '+(j.msg||(j.ok?'cleared':'failed')));}
  catch(e){toast(''+e);}
  setTimeout(loadActivity,300);
}
function hostQ(h){return h?'&host='+encodeURIComponent(h):'';}
async function cvToggleMore(c,w){
  const slot=c.querySelector('.cv-more'), a=c.querySelector('[data-a="more"]');
  if(cvMore[w.name]){delete cvMore[w.name];delete cvScreen[w.name];delete cvDbg[w.name];slot.innerHTML='';a.textContent='More';
    ['more','screen','dbg'].forEach(k=>cvDrop(k+':'+w.name));return;}
  a.textContent='Less'; cvPush('more:'+w.name); slot.innerHTML='<div class="cv-sub">loading the Chat thread...</div>';
  let h='';
  try{const r=await fetch(api('/api/activity/detail?kind='+encodeURIComponent(w.kind==='session'?'session':'order')+'&name='+encodeURIComponent(w.name)+hostQ(w.host)));const d=await r.json();
    if(d.error)h='<div class="cv-sub">'+esc(d.error)+'</div>';
    else{
      let ev=(d.thread||[]).map(m=>({t:m.t,who:m.who,me:m.me,text:m.text}));
      (w.mine||[]).forEach(m=>ev.push({t:m.t,who:'You (dashboard)',me:true,text:m.text}));
      ev.sort((a,b)=>(a.t||0)-(b.t||0));
      h+='<div class="cv-sub">'+(d.thread_error?esc(d.thread_error):'Chat thread, read '+new Date().toLocaleTimeString()+' (Less + More to re-read)')+'</div>';
      if(ev.length)h+='<div class="tl">'+ev.map(m=>'<div class="tl-m'+(m.me?' me':'')+'"><div class="who">'+esc(m.who)+' &middot; '+hm(m.t)+'</div><div class="tx">'+esc(m.text)+'</div></div>').join('')+'</div>';
      h+='<div class="nd-form"><button class="btn sm ghost" data-a="screen">Open screen</button></div><div class="cv-scr"></div>';
      if((d.sections||[]).length)h+='<details class="fold dbg"><summary>Debug (task prompt, order files, board, log)</summary><span class="xc" data-x="dbg" title="Close (Esc)">&times;</span>'+
        d.sections.map(s=>'<h4>'+esc(s[0])+'</h4><pre class="apre">'+esc(s[1])+'</pre>').join('')+'</details>';
      h='<div class="act-det"><span class="xc" data-x="more" title="Close (Esc)">&times;</span>'+h+'</div>';
    }
  }catch(e){h='<div class="cv-sub">'+esc(''+e)+'</div>';}
  cvMore[w.name]=h; slot.innerHTML=h;
  const b=slot.querySelector('[data-a="screen"]'); if(b)b.onclick=()=>cvScreenLoad(c,w.name);
  slot.querySelectorAll('[data-x]').forEach(x=>x.onclick=e=>{e.preventDefault();e.stopPropagation();cvCloseKey(x.dataset.x+':'+w.name);});
  const d=slot.querySelector('details.dbg'); if(d)d.ontoggle=()=>{cvDbg[w.name]=d.open;d.open?cvPush('dbg:'+w.name):cvDrop('dbg:'+w.name);};
}
async function cvScreenLoad(c,name){
  const slot=c.querySelector('.cv-scr'); if(!slot)return;
  const btn=c.querySelector('[data-a="screen"]');
  if(cvScreen[name]){delete cvScreen[name];slot.innerHTML='';if(btn)btn.textContent='Open screen';cvDrop('screen:'+name);return;}
  if(btn)btn.textContent='Close screen'; cvPush('screen:'+name);
  slot.innerHTML='<div class="cv-sub">loading...</div>';
  try{const r=await fetch(api('/api/activity/pane?name='+encodeURIComponent(name)+hostQ(c.dataset.host)));const d=await r.json();
    slot.innerHTML=d.error?'<div class="cv-sub">'+esc(d.error)+'</div>':'<div class="nd-pane"><span class="xc" data-x="screen" title="Close screen (Esc)">&times;</span><pre>'+esc(d.text)+'</pre></div><div class="cv-sub">last 40 lines, '+new Date().toLocaleTimeString()+'</div>';}
  catch(e){slot.innerHTML='<div class="cv-sub">'+esc(''+e)+'</div>';}
  cvScreen[name]=slot.innerHTML;
  slot.querySelectorAll('[data-x]').forEach(x=>x.onclick=e=>{e.preventDefault();e.stopPropagation();cvCloseKey('screen:'+name);});
  const p=slot.querySelector('pre'); if(p)p.scrollTop=p.scrollHeight;
}
function actRow(it,main){
  const st=it.status?'<span class="act-st '+esc(it.status)+'">'+esc(it.status)+'</span>':'';
  return '<div class="act-row" data-id="'+esc(it.id)+'" data-kind="'+esc(it.kind)+'" data-name="'+esc(it.name)+'" data-host="'+esc(it.host||'')+'">'+st+main+
    '<span class="act-when">'+actWhen(it.t)+'</span></div>'+
    '<div class="act-slot" data-slot="'+esc(it.id)+'">'+(actOpen[it.id]?(actHtml[it.id]||''):'')+'</div>';
}
// phone dashboard while the LAPTOP holds the lease: the cards are the laptop's (fetched over ssh on refresh)
function remoteNote(d){
  if(!d.remote)return '';
  if(d.remote_error)return '<div class="cv-sub rmt bad">'+esc(d.remote_error)+'</div>';
  const other=d.remote==='laptop'?'phone':'laptop';
  if(d.remote_role==='active')return '<div class="cv-sub rmt">from '+esc(d.remote)+' (active, read '+hm(d.remote_ts)+')'+(d.standby_n?' + '+d.standby_n+' live '+other+' session(s)':'')+'</div>';
  return d.standby_n?'<div class="cv-sub rmt">+ '+d.standby_n+' live '+esc(d.remote)+' session(s) (standby, read '+hm(d.remote_ts)+')</div>':'';
}
function renderActivity(d){
  if(!d||d.error){$('clist').innerHTML='<div class="cl-empty">'+esc(d&&d.error||'no data')+'</div>';return;}
  lastAct=d;
  const needs=d.workers.filter(w=>w.status==='needs you'||(w.crashed&&w.resumable));
  renderList(d);
  // other bot events (Settings > Bots)
  const n=d.gchat.length+d.instr.length+d.alerts.length;
  $('aothers').textContent='Other bot events ('+n+'): notes-space commands, instruction bots, alarms';
  let h='<div class="act-grp">Notes space &rarr; Claude sessions (cc / commands)</div>';
  h+=d.gchat.length?d.gchat.map(g=>actRow(g,'<b>'+esc(g.name)+'</b><span class="act-ask">'+esc(g.ask)+'</span>')).join(''):'<div class="cdesc">none</div>';
  h+='<div class="act-grp">Instruction bots'+(d.ws&&d.ws.state?' · remote state '+esc(d.ws.state):'')+'</div>';
  h+=d.instr.length?d.instr.map(i=>actRow(i,'<span class="act-ask">'+esc(i.text)+'</span>')).join(''):'<div class="cdesc">none</div>';
  h+='<div class="act-grp">alert-watcher (recent alarms)</div>';
  h+=d.alerts.length?d.alerts.map(a=>actRow(a,'<span class="act-ask">'+esc(a.text)+'</span>')).join(''):'<div class="cdesc">none</div>';
  $('aotherlist').innerHTML=h;
  $('aotherlist').querySelectorAll('.act-row').forEach(r=>r.onclick=()=>actDetail(r.dataset.id,r.dataset.kind,r.dataset.name,r.dataset.host));
  try{document.title=(needs.length?'('+needs.length+') ':'')+document.title.replace(/^\(\d+\) /,'');}catch(e){}
  if(typeof onActivity==='function')onActivity(d,needs.length);
}
function actClose(id){cvDrop('act:'+id);delete actOpen[id];delete actHtml[id];const s=document.querySelector('.act-slot[data-slot="'+CSS.escape(id)+'"]');if(s)s.innerHTML='';}
async function actDetail(id,kind,name,host){
  const slot=document.querySelector('.act-slot[data-slot="'+CSS.escape(id)+'"]'); if(!slot)return;
  if(actOpen[id]){actClose(id);return;}
  actOpen[id]=1; slot.innerHTML='<div class="act-det">Loading&hellip;</div>';
  let h;
  try{const r=await fetch(api('/api/activity/detail?kind='+encodeURIComponent(kind)+'&name='+encodeURIComponent(name)+hostQ(host)));const d=await r.json();
    h=d.error?'<div class="act-det">'+esc(d.error)+'</div>':'<div class="act-det"><span class="xc" data-x="act" title="Close (Esc)">&times;</span>'+d.sections.map(s=>'<h4>'+esc(s[0])+'</h4><pre class="apre">'+esc(s[1])+'</pre>').join('')+'</div>';
  }catch(e){h='<div class="act-det">'+esc(''+e)+'</div>';}
  actHtml[id]=h; slot.innerHTML=h; cvPush('act:'+id);
  const x=slot.querySelector('[data-x]'); if(x)x.onclick=e=>{e.stopPropagation();cvCloseKey('act:'+id);};
}
function cvCloseKey(k){
  const i=k.indexOf(':'), kind=k.slice(0,i), name=k.slice(i+1);
  cvDrop(k);
  if(kind==='act')return actClose(name);
  if(kind==='other'){const o=$('aother');if(o)o.open=false;return;}
  const c=document.querySelector('.cv[data-name="'+CSS.escape(name)+'"]');
  if(kind==='screen'){delete cvScreen[name];if(c){const s=c.querySelector('.cv-scr');if(s)s.innerHTML='';const b=c.querySelector('[data-a="screen"]');if(b)b.textContent='Open screen';}}
  else if(kind==='dbg'){cvDbg[name]=false;if(c){const d=c.querySelector('details.dbg');if(d)d.open=false;}}
  else if(kind==='more'){['more','screen','dbg'].forEach(x=>cvDrop(x+':'+name));delete cvMore[name];delete cvScreen[name];delete cvDbg[name];
    if(c){c.querySelector('.cv-more').innerHTML='';const a=c.querySelector('[data-a="more"]');if(a)a.textContent='More';}}
}
document.addEventListener('keydown',e=>{
  if(e.key!=='Escape'||!cvStack.length)return;
  const a=document.activeElement; if(a&&a.tagName==='INPUT'&&a.value)return;  // Esc in a typed reply box does nothing
  e.preventDefault(); cvCloseKey(cvStack[cvStack.length-1]);
});
(function(){const o=document.getElementById('aother');if(o)o.addEventListener('toggle',()=>{o.open?cvPush('other:x'):cvDrop('other:x');});})();
async function loadActivity(){
  try{const r=await fetch(api('/api/activity')); if(r.ok)renderActivity(await r.json());}catch(e){}
}
"""


# ===== interview mode: Claude's AskUserQuestion picker, answered from the dashboard =====
_IV_ROW = re.compile(r"^\s*(❯)?\s*(\d+)\.\s+(?:\[([ ✔])\]\s+)?(.*?)\s*$")
_IV_NEXT = re.compile(r"^\s*(❯)?\s+Next\s*$")


def pending_ask(path):
    """The newest AskUserQuestion tool_use in a transcript that has no tool_result yet: {id, questions} or None."""
    if not path:
        return None
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 600000))
            lines = f.read().decode("utf-8", "replace").splitlines()[1:]
    except Exception:
        return None
    pend = {}
    for l in lines:
        if "AskUserQuestion" not in l and "tool_result" not in l:
            continue
        try:
            d = json.loads(l)
        except Exception:
            continue
        c = (d.get("message") or {}).get("content")
        if not isinstance(c, list):
            continue
        for b in c:
            if b.get("type") == "tool_use" and b.get("name") == "AskUserQuestion":
                qs = (b.get("input") or {}).get("questions") or []
                if qs:
                    pend[b.get("id")] = qs
            elif b.get("type") == "tool_result":
                pend.pop(b.get("tool_use_id"), None)
    if not pend:
        return None
    k = list(pend)[-1]
    return {"id": k, "questions": pend[k]}


def _iv_state(cfg, name):
    """Parse the picker on screen: (text lines, rows {n: (checked, label)}, cursor n|'next'|None, hint line)."""
    lines = _capture(cfg, name, 60).rstrip("\n").splitlines()
    hint = next((l for l in reversed(lines) if "to navigate" in l), "")
    rows, cur = {}, None
    hi = max([i for i, l in enumerate(lines) if "to navigate" in l] or [len(lines)])
    lo = max([i for i, l in enumerate(lines[:hi]) if l.startswith("──")] or [0])
    for l in lines[lo:hi]:
        m = _IV_ROW.match(l)
        if m:
            n = int(m.group(2))
            rows[n] = (m.group(3) == "✔", m.group(4))
            if m.group(1):
                cur = n
        elif _IV_NEXT.match(l) and _IV_NEXT.match(l).group(1):
            cur = "next"
    return lines[lo:hi], rows, cur, hint


def answer_ask(cfg, name, ask):
    """Drive Claude Code's question picker to the chosen answers, reading the screen after every key.
    ask = {id, answers: [{sel: [labels], other: text}]} in question order. Returns (ok, msg)."""
    path = find_transcript(cfg, name)
    pa = pending_ask(path)
    if not pa or pa["id"] != ask.get("id"):
        return False, "that question is no longer open"
    qs, ans = pa["questions"], ask.get("answers") or []
    if len(ans) != len(qs):
        return False, "answer every question"
    target = "=" + name + ":"

    def key(*k, lit=False):
        if lit:
            _tmux(cfg, "send-keys", "-t", target, "-l", k[0])
        else:
            _tmux(cfg, "send-keys", "-t", target, *k)
        time.sleep(0.25)

    def move(to, n_opts):
        for _ in range(n_opts + 6):
            _, _, cur, _ = _iv_state(cfg, name)
            if cur == to:
                return True
            curn = n_opts + 2 if cur == "next" else (cur or 0)
            ton = n_opts + 2 if to == "next" else to
            key("Down" if curn < ton else "Up")
        return _iv_state(cfg, name)[2] == to

    def showing(q):
        return any(q["question"].strip()[:60] in l for l in _iv_state(cfg, name)[0])

    # start from the first question (never press Left/Right while the text row has the cursor: it edits the text)
    for _ in range(len(qs) + 2):
        if showing(qs[0]):
            break
        _, rows, cur, _ = _iv_state(cfg, name)
        if cur and rows and cur == max(rows):
            key("Up")
        key("Left")
    for qi, q in enumerate(qs):
        a = ans[qi] or {}
        sel, other = [str(s) for s in (a.get("sel") or [])], " ".join(str(a.get("other") or "").split())
        labels = [o.get("label", "") for o in q.get("options") or []]
        n, orow = len(labels), len(labels) + 1
        for _ in range(len(qs) + 2):
            if showing(q):
                break
            _, rows, cur, _ = _iv_state(cfg, name)
            if cur == orow:
                key("Up")
            key("Right")
        if not showing(q):
            return False, "could not reach question %d on screen" % (qi + 1)
        if not q.get("multiSelect"):
            if other:
                if not move(orow, n):
                    return False, "could not reach the text option"
                key("C-u")
                key(other[:500], lit=True)
            elif sel and sel[0] in labels:
                if not move(labels.index(sel[0]) + 1, n):
                    return False, "could not reach option " + sel[0]
            else:
                return False, "question %d has no answer" % (qi + 1)
            key("Enter")
        else:
            for i, lab in enumerate(labels, 1):
                _, rows, _, _ = _iv_state(cfg, name)
                if rows.get(i, (False,))[0] != (lab in sel):
                    if not move(i, n):
                        return False, "could not reach option " + lab
                    key("Space")
            if other:
                if not move(orow, n):
                    return False, "could not reach the text option"
                key(other[:500], lit=True)
            if not move("next", n):
                return False, "could not reach Next"
            key("Enter")
    for _ in range(4):  # the Submit tab
        txt, rows, cur, _ = _iv_state(cfg, name)
        sub = [k for k, v in rows.items() if v[1].startswith("Submit answers")]
        if sub:
            if not move(sub[0], len(rows)):
                return False, "could not reach Submit"
            key("Enter")
            break
        time.sleep(0.4)
    else:
        return False, "the Submit step did not appear"
    for _ in range(10):
        time.sleep(0.4)
        if pending_ask(path) is None or "to navigate" not in _iv_state(cfg, name)[3]:
            mark_answered(name)
            return True, "answered"
    return False, "sent, but the picker is still open: check the screen"


# The list ships metadata + a short preview for finished chats; the full text comes from /api/chat when one is opened
# (about a third of the payload). Search (chatui wKey) reads person/where/ask/title/name, which stay.
SLIM_CUT = 100


def _cut(s, n=SLIM_CUT):
    s = s or ""
    return s if len(s) <= n else s[:n - 1].rstrip() + "\u2026"


def slim(d):
    """Shrink finished workers in an /api/activity reply in place (idempotent). Returns d."""
    try:
        for w in (d or {}).get("workers") or []:
            if not isinstance(w, dict) or w.get("live") or w.get("status") not in ("done", "ended", "stopped", "idle"):
                continue
            w.pop("ask_full", None)
            if isinstance(w.get("ask"), str):
                w["ask"] = _cut(w["ask"], 120)
            if isinstance(w.get("reply"), dict) and w["reply"].get("text"):
                w["reply"] = dict(w["reply"], text=_cut(w["reply"]["text"]))
            if isinstance(w.get("did"), str):
                w["did"] = _cut(w["did"])
            if isinstance(w.get("last_in"), dict) and w["last_in"].get("text"):
                w["last_in"] = dict(w["last_in"], text=_cut(w["last_in"]["text"]))
            if isinstance(w.get("mine"), list):
                w["mine"] = [dict(m, text=_cut(m.get("text"), 80)) if isinstance(m, dict) else m for m in w["mine"][-3:]]
    except Exception:
        pass
    return d
