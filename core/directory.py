#!/usr/bin/env python3
"""Directory block for workers: the people and workspaces the owner has configured, and how to reach them, so
"send this to Jordan" from the owner reaches Jordan in Jordan's normal channel.

Built at worker start from live config, never cached:
  config/people.json                 Google Chat people (key -> name, user id, DM space)
  config/workspaces.json             workspaces (labels) and, per Teams workspace, its people (allowlist: name, email, mri)
  run/teams-mediator.json            known 1:1 Teams conversation ids ("conv") + last Teams message per person
  chat-orders-replies.json           the dashboard's reply switches per person
  orders/board.json + archive.json   last order per sender (recency, most recent first)

block(profile) -> text appended to the worker prompt of chat_orders workers ("owner" / "teammate"). A sandboxed
profile gets nothing (it answers only in its own thread).
teams_block(out_dir, ask_id) -> the Teams workspace's people only, for Teams workers (they may run on a remote machine
and cannot send themselves): a message to someone other than the asker is written to <ask>.to-<key>-<n>.md and the
Teams bot holds it for the owner as a draft (bots/teams_mediator.py to_files), unless the owner asked.
CLI: python3 core/directory.py [owner|teammate|teams]   prints the block.
"""
import json
import os
import re
import sys
import time

_HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(_HERE)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import config  # noqa: E402

CAP = 60  # max lines of the whole block


def _p(*a):
    return os.path.join(ROOT, *a)


def _jload(p, d):
    try:
        with open(p) as f:
            return json.load(f)
    except (OSError, ValueError):
        return d


def _norm(n):
    return re.sub(r"\s+", " ", (n or "").strip().lower())


def _epoch(s):
    if not s:
        return 0
    if isinstance(s, (int, float)):
        return float(s) / (1000 if s > 1e11 else 1)
    m = re.match(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)", str(s))
    if not m:
        return 0
    try:
        import calendar
        return calendar.timegm(time.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        return 0


def is_sandboxed(profile):
    return profile == "sandboxed"


def _labels():
    """workspace id -> (label, connection) from config/workspaces.json (defaults: work/gchat, client/teams, me)."""
    out = {}
    for k, v in config.workspaces().items():
        out[k] = (str(v.get("label") or k.upper()), str(v.get("connection") or ""))
    return out


def _gchat_label():
    for k, (lab, conn) in _labels().items():
        if conn == "gchat":
            return lab
    return "WORK"


def _teams_workspaces():
    return [(k, v) for k, v in config.workspaces().items() if (v.get("connection") or "") == "teams"]


def _recency():
    """normalised sender name -> last order time (epoch)."""
    out = {}
    for src in (_jload(_p("orders", "archive.json"), {}), _jload(_p("orders", "board.json"), {})):
        for v in (src.values() if isinstance(src, dict) else []):
            if not isinstance(v, dict):
                continue
            n = _norm(v.get("sender"))
            t = max(_epoch(v.get(k)) for k in ("last", "updated", "ended", "started"))
            if n and t > out.get(n, 0):
                out[n] = t
    return out


def people():
    """[{key, name, group, chat_dm, chat_user, teams_conv, teams_id, replies, last}] most recent first."""
    try:
        pj = config.load_json("people", {}) or {}
    except Exception:
        pj = {}
    rep = _jload(_p("chat-orders-replies.json"), {}).get("people") or {}
    rec = _recency()
    glab = _gchat_label()
    by = {}

    def entry(name):
        n = _norm(name)
        return by.setdefault(n, {"name": name, "key": "", "group": "", "chat_dm": "", "chat_user": "",
                                 "teams_conv": "", "teams_id": "", "replies": "", "last": rec.get(n, 0)})

    for k, v in (pj.get("people") or {}).items():
        if not isinstance(v, dict) or not v.get("name"):
            continue
        e = entry(v["name"])
        e.update(key=k, chat_dm=v.get("dm") or "", chat_user=v.get("user") or "", group=glab)
        r = rep.get(v["name"])
        if isinstance(r, dict):
            e["replies"] = "DM %s, spaces %s" % ("on" if r.get("dm", True) else "off", "on" if r.get("group", True) else "off")

    tst = _jload(_p("run", "teams-mediator.json"), {})
    conv, lastmsg = tst.get("conv") or {}, tst.get("lastmsg") or {}
    for wid, ws in _teams_workspaces():
        lab = str(ws.get("label") or wid.upper())
        for k, v in (ws.get("people") or {}).items():
            v = v if isinstance(v, dict) else {"email": v}
            c = conv.get(k) or v.get("conv") or ""
            ident = v.get("email") or v.get("mri") or ""
            if not (c or ident):
                continue
            e = entry(v.get("name") or k)
            e["key"] = e["key"] or k
            e["group"] = e["group"] or lab
            e.update(teams_conv=c, teams_id=ident)
            if not e["replies"]:
                e["replies"] = "Teams asks watched"
            e["last"] = max(e["last"], _epoch(lastmsg.get(k)))
    return sorted(by.values(), key=lambda e: (-e["last"], e["name"].lower()))


def _line(e):
    chat = ("%s %s" % (e["chat_dm"], e["chat_user"])).strip() or "-"
    teams = e["teams_conv"] or ("not known yet (%s)" % e["teams_id"] if e["teams_id"] else "-")
    return "- %s | %s | Chat: %s | Teams: %s | %s" % (e["name"], e["group"] or "-", chat, teams, e["replies"] or "-")


def _groups_lines():
    names = {"gchat": "Google Chat", "teams": "Microsoft Teams", "telegram": "Telegram"}
    out = []
    for k, (lab, conn) in _labels().items():
        if conn == "telegram" or k == "me":
            continue
        out.append("- %s (%s): teammates whose asks arrive there." % (lab, names.get(conn, conn or "local")))
    if len(out) > 1:
        out.append("- Keep workspaces apart: never put one workspace's details in another workspace's chat.")
    return out


def _msteams():
    try:
        import teams_id
        return teams_id.msteams_bin()
    except Exception:
        return "msteams"


def block(profile="teammate", now=None):
    if is_sandboxed(profile):
        return ""
    if profile == "teams":
        return teams_block()
    owner = config.owner_name()
    ppl = people()
    if not ppl:
        return ""
    head = ["", "DIRECTORY (people and workspaces %s has configured; generated %s UTC from config/people.json, "
                "config/workspaces.json and the Teams state)" % (owner, time.strftime("%Y-%m-%d %H:%M", time.gmtime(now))),
            "Workspaces:"] + _groups_lines()
    ms = _msteams()
    how = [
        "How to send (always as %s, in the person's normal channel):" % owner,
        "- Google Chat: python3 -c \"import sys; sys.path.insert(0,'%s'); import gchat; "
        "gchat.api('POST','<DM space>/messages',{'text':'...'})\" (a new message in their DM; tag with <users/ID>)."
        % _HERE,
        "- Teams: %s send_message --content \"...\" --conversationId \"<conversationId>\" --json. On \"fetch failed\" "
        "or a timeout, read the chat first (%s thread --conversationId <id> --limit 3 --json) and resend only if your "
        "text is not there (never double-send)." % (ms, ms),
        "- Teams id not known: %s people \"<name or email>\" --json -> results[0].id, then %s chat --userId <id> "
        "--json -> conversationId." % (ms, ms),
    ]
    rules = [
        "Rules:",
        "- %s explicitly says \"send/tell/ask X ...\" (\"%s (from the dashboard): ...\", or text typed straight into "
        "this session): send it to X in X's normal channel without asking again, then report \"sent to X in "
        "<channel>\"." % (owner, owner),
        "- A TEAMMATE asks you to message someone else: show %s the draft first (ask %s, as your rules say) and send "
        "only after their OK." % (owner, owner),
        "- Never message anyone who is not in this directory without asking %s first." % owner,
    ]
    room = max(1, CAP - len(head) - len(how) - len(rules) - 1)
    plist = ["People (most recent first): name | workspace | Chat DM space + user id | Teams 1:1 conversationId | "
             "reply switches"]
    if len(ppl) <= room:
        plist += [_line(e) for e in ppl]
    else:
        plist += [_line(e) for e in ppl[:room - 1]]
        plist.append("- (+%d more: python3 %s)" % (len(ppl) - room + 1, os.path.join(_HERE, "directory.py")))
    return "\n".join(head + plist + how + rules) + "\n"


def teams_block(out_dir="<out>", ask_id="<ask>"):
    """Teams people only, for Teams workers (local or on the remote machine). They do not send themselves: the Teams
    bot posts <ask>.to-<key>-<n>.md files. A teammate's ask: held and sent to the owner as a draft."""
    owner = config.owner_name()
    labs = {str(ws.get("label") or wid.upper()) for wid, ws in _teams_workspaces()}
    ppl = [e for e in people() if e["group"] in labs and e["key"] and (e["teams_conv"] or e["teams_id"])]
    if not ppl:
        return ""
    lines = ["DIRECTORY (%s's Teams contacts; key in brackets):" % owner]
    lines += ["- %s [%s]%s" % (e["name"], e["key"], "" if e["teams_conv"] else " (no 1:1 chat known yet)")
              for e in ppl[:CAP - 6]]
    lines += [
        "Messaging someone OTHER than the person who asked: write the message to %s/%s.to-<key>-<n>.md (n = 1, 2, "
        "...). In a teammate's ask it is NOT sent: %s gets it as a draft and decides. Only when %s themselves tells "
        "you to send it is it posted in that person's 1:1 Teams chat; then say \"sent to <name> in Teams\"."
        % (out_dir, ask_id, owner, owner),
        "Never message anyone not in this list.",
    ]
    return "\n".join(lines[:CAP]) + "\n"


if __name__ == "__main__":
    print(block(sys.argv[1] if len(sys.argv) > 1 else "teammate"))
