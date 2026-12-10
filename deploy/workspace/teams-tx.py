#!/usr/bin/env python3
"""Executor side: print a Teams session's Claude conversation as JSON for the dashboard.
Usage: teams-tx.py <tmux session> <since epoch>. The owner's dashboard messages, the task hand-offs and Claude's text
replies, plus tool calls (k "t" with name/input/output, short).
Env: AGENT_DIR (default ~/agentlord-remote), AGENT_CLAUDE_CONFIG / CLAUDE_CONFIG_DIR (default ~/.claude)."""
import glob, json, os, sys, calendar, time
S, since = sys.argv[1], float(sys.argv[2])
D = os.path.join(os.environ.get("AGENT_DIR") or os.path.expanduser("~/agentlord-remote"), "teams-sid", S)
try:
    sid = open(D).read().strip()
except OSError:
    print("[]"); sys.exit()
CC = os.environ.get("AGENT_CLAUDE_CONFIG") or os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
fs = glob.glob(os.path.join(os.path.expanduser(CC), "projects", "*", "%s.jsonl" % sid))
out = []
tools = {}
def ts(x):
    try:
        return calendar.timegm(time.strptime(x[:19], "%Y-%m-%dT%H:%M:%S")) + float("0." + x[20:23] if len(x) > 22 else 0)
    except Exception:
        return 0
for f in fs:
    for ln in open(f, errors="replace"):
        try:
            e = json.loads(ln)
        except ValueError:
            continue
        t = ts(e.get("timestamp") or "")
        if t < since or e.get("isMeta") or e.get("isCompactSummary"):
            continue
        m = e.get("message") or {}
        if e.get("type") == "user":
            c = m.get("content")
            for b in c if isinstance(c, list) else []:  # tool results -> output of the matching tool call
                if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("tool_use_id") in tools:
                    r = b.get("content")
                    if isinstance(r, list):
                        r = "\n".join(x.get("text", "") for x in r if isinstance(x, dict) and x.get("type") == "text")
                    tools[b["tool_use_id"]]["output"] = str(r or "")[:1500]
            if isinstance(c, list):
                c = " ".join(x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text")
            if isinstance(c, str) and c.strip() and not c.startswith("<"):
                out.append({"t": t, "k": "u", "text": c[:6000], "uuid": e.get("uuid")})
        elif e.get("type") == "assistant":
            txt = " ".join(x.get("text", "") for x in m.get("content") or [] if isinstance(x, dict) and x.get("type") == "text")
            if txt.strip():
                out.append({"t": t, "k": "a", "text": txt[:8000], "uuid": e.get("uuid")})
            for i, b in enumerate(m.get("content") or []):
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    it = {"t": t, "k": "t", "name": b.get("name") or "?", "input": b.get("input") or {},
                          "output": "", "uuid": "%s.%d" % (e.get("uuid"), i)}
                    if len(json.dumps(it["input"])) > 2000:
                        it["input"] = {k: (str(v)[:600] if isinstance(v, str) else v) for k, v in it["input"].items()} \
                            if isinstance(it["input"], dict) else {}
                    tools[b.get("id")] = it
                    out.append(it)
        elif e.get("type") == "attachment" and (e.get("attachment") or {}).get("type") == "queued_command":
            p = (e["attachment"].get("prompt") or "")
            if isinstance(p, str) and p.strip():
                out.append({"t": t, "k": "u", "text": p[:6000], "uuid": e.get("uuid")})
print(json.dumps(out[-300:]))
